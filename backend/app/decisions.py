"""Decision Support (Milestone 4): an explainable, rule-based recommendation engine.

* Every rule is a plain threshold on measured records. There is no machine learning and no prediction.
* Rules reuse the same calculations as the dashboards: Process Analysis (`process.py`) for waiting, accumulation, handoffs and
  rework, `workload.py` for planned utilisation, and `kpis.py` for the overdue definition.
* Each recommendation carries its issue, supporting evidence (with the KPI and its formula), why it matters, a suggested action,
  a severity, the related entity and the records it was derived from.
* Nothing here changes operational data. Running the analysis only writes to `recommendations` / `decision_scans`; a person must
  review each item (Acknowledge / Actioned / Dismiss), and who did so, when and why is recorded.
"""
import json
import re
from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from . import models as m
from . import process as P
from .kpis import is_overdue
from .workload import compute_workload

SEVERITIES = ("Low", "Medium", "High", "Critical")
REVIEW_STATUSES = ("Open", "Acknowledged", "Actioned", "Dismissed")
ACTIVE_STATUSES = ("Open", "Acknowledged", "Actioned", "Dismissed")      # 'Resolved' = the condition has cleared (set by the system)


@dataclass
class DParams:
    blocked_days: float = 5.0            # a task blocked longer than this is flagged
    handoff_hours: float = 48.0          # a cross-team handoff waiting longer than this is delayed
    overdue_min_days: int = 1            # tasks overdue by at least this many days are listed
    overload_pct: float = 100.0          # planned utilisation above this = over capacity
    underutilised_pct: float = 50.0      # planned utilisation below this = under-utilised
    weeks: int = 4                       # planning window for planned utilisation
    progress_gap_pts: float = 25.0       # delivery risk: progress lags the share of planned time elapsed by more than this
    overdue_share_pct: float = 25.0      # delivery risk: share of open tasks that are overdue
    milestone_overdue_days: int = 1      # delivery risk: milestone overdue by at least this many days
    min_project_tasks: int = 4           # delivery risk: minimum tasks before progress-vs-time is assessed
    rework_reason_share_pct: float = 40.0  # one reason category accounting for at least this share of rework


RULES = [
    dict(code="DELIVERY_RISK", name="Project at delivery risk", category="Delivery risk",
         when="A project that is not completed shows one or more of: target date passed with open tasks; overdue milestones; "
              "25% or more of open tasks overdue (at least 2); progress behind the share of planned time elapsed by more than 25 points "
              "(at least 4 tasks); 2 or more blocked tasks, or any blocked beyond the threshold.",
         severity="1 indicator = Medium, 2 = High, 3 or more = Critical; a passed target date is at least High.",
         thresholds=["overdue_share_pct", "progress_gap_pts", "milestone_overdue_days", "min_project_tasks", "blocked_days"]),
    dict(code="TASK_OVERDUE", name="Overdue task", category="Overdue tasks",
         when="An open task whose due date is at least the minimum number of days in the past.",
         severity="Low under 7 days, Medium from 7, High from 14; one level higher for High/Critical priority tasks.",
         thresholds=["overdue_min_days"]),
    dict(code="TASK_BLOCKED", name="Task blocked beyond threshold", category="Blocked tasks",
         when="A task has been in Blocked status for longer than the threshold (from the latest status change).",
         severity="Medium; High at twice the threshold; one level higher for High/Critical priority tasks.", thresholds=["blocked_days"]),
    dict(code="STAGE_WAITING", name="Excessive waiting time at a stage", category="Excessive waiting",
         when="A stage's median waiting time is at least 1.5x the all-stage median (at least 3 completed visits).",
         severity="Medium; High at 3x or more.", thresholds=[]),
    dict(code="STAGE_ACCUMULATION", name="Work accumulating at a stage", category="Excessive waiting",
         when="A stage holds at least 3 open stage records and at least 40% of all open records.",
         severity="Medium; High at 60% or more.", thresholds=[]),
    dict(code="HANDOFF_DELAY", name="Delayed handoffs into a stage", category="Delayed handoffs",
         when="At least 2 cross-team handoffs into a stage waited longer than the threshold, and at least 50% of its handoffs.",
         severity="Medium; High when 75% or more of handoffs are delayed.", thresholds=["handoff_hours"]),
    dict(code="CAPACITY_OVERLOAD", name="Employee over planned capacity", category="Capacity",
         when="An employee's planned utilisation (remaining hours of owned open tasks due within the window / capacity) exceeds the overload threshold.",
         severity="Medium; High at +25 points; Critical at +50 points above the threshold.", thresholds=["overload_pct", "weeks"]),
    dict(code="CAPACITY_IMBALANCE", name="Capacity imbalance", category="Resource allocation",
         when="A team has an over-capacity member while a teammate, or another team, is under-utilised. Only people and teams that own open tasks are compared.",
         severity="Medium; High when the overloaded person is 25 points or more above the threshold.", thresholds=["overload_pct", "underutilised_pct", "weeks"]),
    dict(code="UNOWNED_WORK", name="Open tasks without an owner", category="Resource allocation",
         when="A project has open tasks with no assignee.", severity="Medium; High if any is overdue.", thresholds=[]),
    dict(code="REWORK_STAGE", name="Recurring rework raised from a stage", category="Recurring rework",
         when="2 or more rework records were raised from the same stage.", severity="Medium; High at 5 or more.", thresholds=[]),
    dict(code="REWORK_TASK", name="Repeated rework on a task", category="Recurring rework",
         when="A task has 2 or more rework records.", severity="Medium.", thresholds=[]),
    dict(code="REWORK_REASON", name="Dominant rework reason", category="Recurring rework",
         when="One reason category accounts for the threshold share of rework records (at least 5 records in 2 or more categories).",
         severity="Medium.", thresholds=["rework_reason_share_pct"]),
]
RULE_BY_CODE = {r["code"]: r for r in RULES}


def bump(sev: str, by: int = 1) -> str:
    return SEVERITIES[min(SEVERITIES.index(sev) + by, len(SEVERITIES) - 1)]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def _rec(rule, severity, etype, eid, label, issue, evidence, implication, action, kpi, records, thresholds, project_id=None,
         team_id=None, data_note=None, demo_only=True, key=None):
    return dict(
        fingerprint=f"{rule}:{etype}:{eid if eid is not None else key}", rule_code=rule, rule_name=RULE_BY_CODE[rule]["name"],
        category=RULE_BY_CODE[rule]["category"], severity=severity, entity_type=etype, entity_id=eid, entity_label=label[:200],
        project_id=project_id, team_id=team_id, issue=issue, evidence=evidence, implication=implication, suggested_action=action,
        kpi=kpi, records=records, thresholds=thresholds, data_note=data_note, demo_only=demo_only)


def _rt(t, c):
    return dict(type="task", id=t.id, label=f"#{t.id} {t.title}", demo=bool(t.is_demo))


def _rp(p):
    return dict(type="project", id=p.id, label=f"{p.code} {p.name}", demo=bool(p.is_demo))


def _re(e):
    return dict(type="employee", id=e.id, label=e.name, demo=bool(e.is_demo))


def _demo(records, default=True):
    return all(r["demo"] for r in records) if records else default


def _prio_bump(sev, t):
    return bump(sev) if t.priority in ("High", "Critical") else sev


def evaluate(db: Session, p: DParams, now: Optional[datetime] = None) -> dict:
    now = (now or datetime.now()).replace(microsecond=0)
    today = now.date()
    c = P.build_context(db, P.Filters(), now)
    pp = P.Params(blocked_days=p.blocked_days, handoff_hours=p.handoff_hours)
    tasks = c.base_tasks
    all_demo = all(t.is_demo for t in tasks)
    recs, skipped = [], []
    stage_name = lambda sid: c.stage_by_id[sid].name
    owner_name = lambda t: c.emp[t.assignee_id].name if t.assignee_id in c.emp else "unassigned"
    team_of = lambda t: P.team_of(c, t.assignee_id)

    def current_stage(t):
        ov = P.open_visit(c, t.id)
        return stage_name(ov.stage_id) if ov else None

    # ---- TASK_OVERDUE
    for t in tasks:
        if not is_overdue(t, today):
            continue
        days = (today - t.due_date).days
        if days < p.overdue_min_days:
            continue
        sev = _prio_bump("High" if days >= 14 else "Medium" if days >= 7 else "Low", t)
        proj = c.projects[t.project_id]
        rem = round(max((t.estimated_hours or 0) - (t.actual_hours or 0), 0), 1)
        recs.append(_rec("TASK_OVERDUE", sev, "task", t.id, f"#{t.id} {t.title}", f"Task #{t.id} is {days} day(s) past its due date",
            [f"Due {t.due_date}; {days} day(s) overdue as of {today}.", f"Status: {t.status}" + (f", stage: {current_stage(t)}" if current_stage(t) else "") + f"; priority {t.priority}.",
             f"Owner: {owner_name(t)}; estimated {t.estimated_hours} h, logged {t.actual_hours} h, about {rem} h remaining.", f"Project: {proj.code} {proj.name}."],
            "Overdue work delays whatever depends on it and, the longer it stays open, the harder the slip is to recover.",
            "Review with the task owner: confirm the real status, agree a revised due date or clear the blocker. Reassign or re-plan only after that review.",
            dict(name="Days overdue", value=days, unit="days", formula="today - due_date, for open tasks (the dashboard 'overdue tasks' definition)"),
            [_rt(t, c), _rp(proj)], dict(overdue_min_days=p.overdue_min_days), project_id=t.project_id, team_id=team_of(t), demo_only=bool(t.is_demo) and bool(proj.is_demo)))

    # ---- TASK_BLOCKED
    ov = P.overview(c, pp)
    tmap = {t.id: t for t in tasks}
    for b in ov["blocked_tasks"]:
        t = tmap.get(b["task_id"])
        if t is None:
            continue
        if b["blocked_days"] is None:
            skipped.append(f"Task #{t.id} is Blocked but has no status-change timestamp, so its blocked duration cannot be assessed.")
            continue
        if not b["over_threshold"]:
            continue
        sev = _prio_bump("High" if b["blocked_days"] >= 2 * p.blocked_days else "Medium", t)
        proj = c.projects[t.project_id]
        recs.append(_rec("TASK_BLOCKED", sev, "task", t.id, f"#{t.id} {t.title}", f"Task #{t.id} has been blocked for {b['blocked_days']} days",
            [f"Blocked since {b['blocked_since'][:10]}; {b['blocked_days']} days against a threshold of {p.blocked_days:g}.",
             f"Stage: {b['stage'] or 'no stage record'}; owner: {owner_name(t)}; priority {t.priority}.", f"Project: {proj.code} {proj.name}."],
            "Blocked work makes no progress while the people waiting on it and the project schedule keep moving.",
            "Identify what is blocking the task and who can remove it; escalate if unresolved. Record the reason when the block is lifted.",
            dict(name="Days blocked", value=b["blocked_days"], unit="days", formula="now - latest status change to Blocked"),
            [_rt(t, c), _rp(proj)], dict(blocked_days=p.blocked_days), project_id=t.project_id, team_id=team_of(t), demo_only=bool(t.is_demo)))

    # ---- stage rules from Process Analysis (bottlenecks)
    bn = P.bottlenecks(c, pp)
    rw_all = P.scoped_rework(c)
    handlers: dict = {}
    for _t, v in P.scoped_visits(c):
        tm = P.team_of(c, v.assignee_id)
        if tm is not None:
            handlers.setdefault(v.stage_id, {}).setdefault(tm, 0)
            handlers[v.stage_id][tm] += 1
    for r in bn["ranking"]:
        sid, name, ind = r["stage_id"], r["stage"], r["indicators"]
        if r["data_note"]:
            skipped.append(f"{name}: {r['data_note']}")
        steam = max(handlers.get(sid, {}), key=handlers[sid].get) if handlers.get(sid) else None
        stage_open = [t for t in c.tasks if (lambda o: o is not None and o.stage_id == sid and t.status in ("In Progress", "Blocked"))(P.open_visit(c, t.id))]
        trecs = [_rt(t, c) for t in stage_open[:10]]
        for reason in r["reasons"]:
            k = reason["kind"]
            if k == "high_waiting":
                ratio = ind["wait_ratio_to_all_stage_median"]
                recs.append(_rec("STAGE_WAITING", "High" if ratio >= 3 else "Medium", "stage", sid, name, f"Work waits unusually long before {name} starts",
                    [reason["text"], f"Currently {ind['waiting_now']} waiting and {ind['in_progress_now']} in progress; oldest queued item {ind['oldest_waiting_hours'] if ind['oldest_waiting_hours'] is not None else 'n/a'} h."],
                    "Long queues add elapsed time without adding value and delay every task that has to pass through this stage.",
                    "Check whether the stage is short of capacity or whether intake is uneven; consider a work-in-progress limit or scheduled intake. Verify with the team before changing allocation.",
                    dict(name="Median waiting time", value=ind["median_wait_hours"], unit="h", formula="median(work_started_at - entered_at) over completed visits; compared with the all-stage median",
                         ratio=ratio, n=ind["wait_n"]),
                    [dict(type="stage", id=sid, label=name, demo=True)] + trecs, dict(wait_ratio=P.WAIT_RATIO_FLAG, min_sample=P.MIN_SAMPLE), team_id=steam, demo_only=all_demo))
            elif k == "accumulation":
                recs.append(_rec("STAGE_ACCUMULATION", "High" if (ind["wip_share_pct"] or 0) >= 60 else "Medium", "stage", sid, name, f"Work is accumulating at {name}",
                    [reason["text"]], "A stage holding a large share of all open work is a likely constraint on overall flow.",
                    "Look at arrival versus completion rate for the stage and at who is available to work it; consider limiting new work entering until the queue reduces.",
                    dict(name="Open stage records", value=ind["wip"], unit="records", formula="COUNT(open task_stage_history rows for tasks In Progress or Blocked)", share_pct=ind["wip_share_pct"]),
                    [dict(type="stage", id=sid, label=name, demo=True)] + trecs, dict(wip_min=P.WIP_MIN, wip_share=P.WIP_SHARE_FLAG), team_id=steam, demo_only=all_demo))
            elif k == "delayed_handoffs":
                delayed = [h for h in bn["delayed_handoffs"] if h["to_stage"] == name][:10]
                share = ind["delayed_handoffs"] / ind["handoffs_in"] if ind["handoffs_in"] else 0
                recs.append(_rec("HANDOFF_DELAY", "High" if share >= 0.75 else "Medium", "stage", sid, name, f"Handoffs into {name} are delayed",
                    [reason["text"]] + [f"Task #{h['task_id']}: {h['from_team']} to {h['to_team']}, waited {h['wait_hours'] if h['wait_hours'] is not None else str(h['ongoing_wait_hours']) + ' so far'} h." for h in delayed[:5]],
                    "Delays at a team boundary usually mean the receiving team was not ready or not told, and they add idle time to the task.",
                    "Review the hand-over into this stage: how the receiving team is notified, what must be ready, and an agreed response time.",
                    dict(name="Delayed handoffs", value=ind["delayed_handoffs"], unit="handoffs", formula=f"cross-team handoffs into the stage with a wait over {p.handoff_hours:g} h", of=ind["handoffs_in"]),
                    [dict(type="stage", id=sid, label=name, demo=True)] + [dict(type="task", id=h["task_id"], label=f"#{h['task_id']} {h['title']}", demo=bool(tmap[h["task_id"]].is_demo) if h["task_id"] in tmap else True) for h in delayed],
                    dict(handoff_hours=p.handoff_hours, handoff_min=P.HANDOFF_MIN, handoff_share=P.HANDOFF_SHARE_FLAG), team_id=steam, demo_only=all_demo))
            elif k == "recurring_rework":
                rr = [x for x in rw_all if x.from_stage_id == sid]
                recs.append(_rec("REWORK_STAGE", "High" if len(rr) >= 5 else "Medium", "stage", sid, name, f"Rework is repeatedly raised from {name}",
                    [reason["text"], "Reasons recorded: " + ", ".join(f"{k2} ({n})" for k2, n in sorted({q: sum(1 for x in rr if x.reason_category == q) for q in {x.reason_category for x in rr}}.items(), key=lambda kv: -kv[1]))],
                    "Recurring rework consumes effort twice and sends work back through earlier stages, extending cycle time.",
                    "Review the recorded reasons with the stage owners and look for a common cause; agree an early check where the problem could be caught sooner.",
                    dict(name="Rework records raised", value=len(rr), unit="records", formula="COUNT(rework_records WHERE from_stage = stage)"),
                    [dict(type="stage", id=sid, label=name, demo=True)] + [dict(type="task", id=x.task_id, label=f"#{x.task_id} {tmap[x.task_id].title}", demo=bool(tmap[x.task_id].is_demo)) for x in rr if x.task_id in tmap][:10],
                    dict(recurring_rework=P.RECURRING_MIN), team_id=steam, demo_only=all_demo))

    # ---- rework by task and by reason
    rw = P.rework(c, pp)
    for bt in rw["by_task"]:
        if bt["repeated"] and bt["task_id"] in tmap:
            t = tmap[bt["task_id"]]
            recs.append(_rec("REWORK_TASK", "Medium", "task", t.id, f"#{t.id} {t.title}", f"Task #{t.id} has needed rework {bt['records']} times",
                [f"{bt['records']} rework records, {bt['rework_hours']} rework hours; reasons: {', '.join(bt['reasons'])}.", f"Project {bt['project']}."],
                "Repeated rework on one item suggests unclear requirements or a persistent defect rather than a one-off slip.",
                "Review the task with its owner and reviewers; check the requirements and acceptance criteria before more work is done.",
                dict(name="Rework records", value=bt["records"], unit="records", formula="COUNT(rework_records for the task)"), [_rt(t, c)], dict(recurring_rework=P.RECURRING_MIN),
                project_id=t.project_id, team_id=team_of(t), demo_only=bool(t.is_demo)))
    par = rw["pareto"]
    if par["supported"] and par["rows"] and par["rows"][0]["share_pct"] >= p.rework_reason_share_pct:
        top = par["rows"][0]
        rr = [x for x in rw_all if x.reason_category == top["reason"]]
        recs.append(_rec("REWORK_REASON", "Medium", "rework_reason", None, top["reason"], f"'{top['reason']}' is the dominant cause of rework",
            [f"{top['count']} of {rw['totals']['records']} rework records ({top['share_pct']}%) cite this reason."],
            "When one cause dominates, addressing it removes the largest share of repeated work.",
            "Investigate this reason first: look at the affected tasks together and agree one preventive change to test.",
            dict(name="Share of rework records", value=top["share_pct"], unit="%", formula="records with this reason / all rework records", n=rw["totals"]["records"]),
            [dict(type="task", id=x.task_id, label=f"#{x.task_id} {tmap[x.task_id].title}", demo=bool(tmap[x.task_id].is_demo)) for x in rr if x.task_id in tmap][:10],
            dict(rework_reason_share_pct=p.rework_reason_share_pct, pareto_min_records=P.PARETO_MIN_RECORDS), key=_slug(top["reason"]), demo_only=all_demo))
    elif not par["supported"] and rw["totals"]["records"]:
        skipped.append(f"Rework reason rule skipped: {par['unsupported_reason']}")

    # ---- capacity rules (planned utilisation, from Milestone 2)
    wl = compute_workload(db, weeks=p.weeks, over=p.overload_pct, under=p.underutilised_pct, today=today)
    end = wl["window_end"]
    emp_rows = wl["employees"]
    by_team: dict = {}
    for e in emp_rows:
        by_team.setdefault(e["team_id"], []).append(e)
    owners_team = {tid: any(x["open_tasks"] > 0 for x in rows) for tid, rows in by_team.items()}
    for e in emp_rows:
        if e["status"] != "Overloaded":
            continue
        u = e["utilisation_pct"]
        sev = "Critical" if u >= p.overload_pct + 50 else "High" if u >= p.overload_pct + 25 else "Medium"
        eo = c.emp[e["employee_id"]]
        owned = [t for t in tasks if t.assignee_id == e["employee_id"] and t.status != "Completed" and t.due_date is not None and t.due_date.isoformat() <= end]
        recs.append(_rec("CAPACITY_OVERLOAD", sev, "employee", e["employee_id"], e["name"], f"{e['name']} is planned at {u}% of capacity",
            [f"{e['assigned_hours']} h of remaining work due by {end} against {e['capacity_hours']} h of capacity over {p.weeks} weeks ({u}%).",
             f"{e['open_tasks']} open task(s) owned, {e['overdue_tasks']} overdue, {e['blocked_tasks']} blocked."]
            + [f"#{t.id} {t.title}: {round(max((t.estimated_hours or 0) - (t.actual_hours or 0), 0), 1)} h remaining, due {t.due_date}" for t in owned[:5]],
            "Planned work above available hours usually leads to overdue tasks, overtime or quality problems.",
            "Review the person's workload with their team lead: check the estimates, then consider rebalancing, re-scoping or moving due dates. Planned load is not a measure of productivity.",
            dict(name="Planned utilisation", value=u, unit="%", formula=wl["definition"]["formula"]),
            [_re(eo)] + [_rt(t, c) for t in owned[:10]], dict(overload_pct=p.overload_pct, weeks=p.weeks), team_id=eo.team_id, demo_only=bool(eo.is_demo) and all(t.is_demo for t in owned)))
    # imbalance: overloaded member + under-utilised comparator (within the team or in another team). Only people/teams that own
    # open tasks are compared: stage handlers who own nothing would otherwise look falsely idle.
    for tid, rows in by_team.items():
        over = [x for x in rows if x["status"] == "Overloaded"]
        if not over:
            continue
        under_in = [x for x in rows if x["status"] == "Underutilised" and owners_team.get(tid)]
        under_other = []
        for tid2, rows2 in by_team.items():
            if tid2 == tid:
                continue
            if not owners_team.get(tid2):
                skipped.append(f"Team {rows2[0]['team']} not used as a capacity comparator: no member owns an open task, so its planned load cannot be assessed (people may handle stages without owning tasks).")
                continue
            team_u = next((q for q in wl["teams"] if q["team_id"] == tid2), None)
            if team_u and team_u["utilisation_pct"] is not None and team_u["utilisation_pct"] < p.underutilised_pct:
                under_other.append(team_u)
        if not under_in and not under_other:
            continue
        worst = max(x["utilisation_pct"] for x in over)
        tname = over[0]["team"]
        lines = [f"Over capacity in {tname}: " + ", ".join(f"{x['name']} {x['utilisation_pct']}%" for x in over) + "."]
        if under_in:
            lines.append(f"Under-utilised teammates (below {p.underutilised_pct:g}%): " + ", ".join(f"{x['name']} {x['utilisation_pct']}%" for x in under_in) + ".")
        if under_other:
            lines.append("Under-utilised teams: " + ", ".join(f"{x['team']} {x['utilisation_pct']}%" for x in under_other) + ".")
        lines.append("Planned load counts task owners only, and skills are not interchangeable: treat this as a prompt to review, not as spare capacity.")
        recs_emp = [c.emp[x["employee_id"]] for x in over + under_in]
        recs.append(_rec("CAPACITY_IMBALANCE", "High" if worst >= p.overload_pct + 25 else "Medium", "team", tid, tname, f"Workload is unevenly spread around {tname}", lines,
            "Uneven allocation leaves some people overloaded while others have room, which risks delays that rebalancing could avoid.",
            "Review the allocation with the team lead(s): check whether any of the work could reasonably move, given skills and context, before changing any assignment.",
            dict(name="Highest planned utilisation", value=worst, unit="%", formula=wl["definition"]["formula"]), [_re(e) for e in recs_emp],
            dict(overload_pct=p.overload_pct, underutilised_pct=p.underutilised_pct, weeks=p.weeks), team_id=tid, demo_only=all(e.is_demo for e in recs_emp)))

    # ---- UNOWNED_WORK
    by_proj: dict = {}
    for t in tasks:
        if t.status != "Completed" and t.assignee_id is None:
            by_proj.setdefault(t.project_id, []).append(t)
    for pid, ts in by_proj.items():
        proj = c.projects[pid]
        od = [t for t in ts if is_overdue(t, today)]
        recs.append(_rec("UNOWNED_WORK", "High" if od else "Medium", "project", pid, f"{proj.code} {proj.name}", f"{len(ts)} open task(s) in {proj.code} have no owner",
            [f"{len(ts)} open task(s) unassigned, {len(od)} of them overdue."] + [f"#{t.id} {t.title} (due {t.due_date or 'not set'})" for t in ts[:5]],
            "Work nobody owns tends not to start, and its dates slip unnoticed.", "Decide who should own each task and assign them. Nothing is assigned automatically.",
            dict(name="Unassigned open tasks", value=len(ts), unit="tasks", formula="COUNT(open tasks with no assignee) per project"),
            [_rp(proj)] + [_rt(t, c) for t in ts[:10]], {}, project_id=pid, demo_only=bool(proj.is_demo) and all(t.is_demo for t in ts)))

    # ---- DELIVERY_RISK
    pr_tasks: dict = {}
    for t in tasks:
        pr_tasks.setdefault(t.project_id, []).append(t)
    blocked_over_ids = {b["task_id"] for b in ov["blocked_tasks"] if b["over_threshold"]}
    for pid, proj in c.projects.items():
        if proj.is_archived or proj.status == "Completed":
            continue
        ts = pr_tasks.get(pid, [])
        open_ts = [t for t in ts if t.status != "Completed"]
        if not open_ts:
            continue
        ind, lines, recs_r = [], [], [_rp(proj)]
        if proj.expected_end_date < today:
            ind.append("past_target")
            lines.append(f"Target completion {proj.expected_end_date} passed {(today - proj.expected_end_date).days} day(s) ago with {len(open_ts)} open task(s).")
        ms = [x for x in proj.milestones if x.completed_date is None and (today - x.due_date).days >= p.milestone_overdue_days]
        if ms:
            ind.append("overdue_milestones")
            lines.append("Overdue milestone(s): " + ", ".join(f"{x.name} (due {x.due_date}, {(today - x.due_date).days} days)" for x in ms) + ".")
            recs_r += [dict(type="milestone", id=x.id, label=f"{x.name} (due {x.due_date})", demo=bool(x.is_demo)) for x in ms]
        od = [t for t in open_ts if is_overdue(t, today)]
        share = len(od) / len(open_ts) * 100
        if len(od) >= 2 and share >= p.overdue_share_pct:
            ind.append("overdue_tasks")
            lines.append(f"{len(od)} of {len(open_ts)} open tasks ({round(share)}%) are overdue.")
            recs_r += [_rt(t, c) for t in od[:5]]
        done = sum(1 for t in ts if t.status == "Completed")
        span = (proj.expected_end_date - proj.start_date).days
        if len(ts) >= p.min_project_tasks and span > 0 and proj.start_date <= today:
            elapsed = min(max((today - proj.start_date).days / span * 100, 0), 100)
            prog = done / len(ts) * 100
            if elapsed - prog > p.progress_gap_pts:
                ind.append("progress_lag")
                lines.append(f"Progress is {round(prog)}% of tasks complete while {round(elapsed)}% of the planned time has elapsed (gap {round(elapsed - prog)} points).")
        bl = [t for t in open_ts if t.status == "Blocked"]
        if len(bl) >= 2 or any(t.id in blocked_over_ids for t in bl):
            ind.append("blocked_tasks")
            lines.append(f"{len(bl)} task(s) blocked, {sum(1 for t in bl if t.id in blocked_over_ids)} beyond {p.blocked_days:g} days.")
            recs_r += [_rt(t, c) for t in bl[:5]]
        if not ind:
            continue
        sev = "Critical" if len(ind) >= 3 else "High" if len(ind) == 2 else "Medium"
        if "past_target" in ind:
            sev = max(sev, "High", key=SEVERITIES.index)
        recs.append(_rec("DELIVERY_RISK", sev, "project", pid, f"{proj.code} {proj.name}", f"{proj.code} shows {len(ind)} delivery-risk indicator(s)", lines,
            "These warning signs together make it less likely the project finishes by its planned date without intervention. They are rule-based signals, not a forecast.",
            "Review the plan with the project manager: confirm scope and dates, clear blockers, and rebalance resources. Change dates only through a documented decision.",
            dict(name="Delivery-risk indicators", value=len(ind), unit="of 5", formula="count of: target passed, overdue milestone, overdue task share, progress lag, blocked tasks", indicators=ind),
            recs_r, dict(overdue_share_pct=p.overdue_share_pct, progress_gap_pts=p.progress_gap_pts, milestone_overdue_days=p.milestone_overdue_days,
                         min_project_tasks=p.min_project_tasks, blocked_days=p.blocked_days),
            project_id=pid, demo_only=_demo([r for r in recs_r if r["type"] != "milestone"] or recs_r)))

    recs.sort(key=lambda r: (-SEVERITIES.index(r["severity"]), r["category"], r["entity_label"]))
    skipped = list(dict.fromkeys(skipped))
    return dict(recs=recs, skipped=skipped, params=asdict(p), evaluated_at=now.isoformat())


# ------------------------------------------------------------------ persistence and review
def _apply(row: m.Recommendation, r: dict):
    row.rule_code, row.category, row.severity = r["rule_code"], r["category"], r["severity"]
    row.entity_type, row.entity_id, row.entity_label = r["entity_type"], r["entity_id"], r["entity_label"]
    row.project_id, row.team_id = r["project_id"], r["team_id"]
    row.issue, row.evidence = r["issue"], "\n".join(r["evidence"])
    row.implication, row.suggested_action = r["implication"], r["suggested_action"]
    row.evidence_json = json.dumps(dict(lines=r["evidence"], kpi=r["kpi"], records=r["records"], thresholds=r["thresholds"], data_note=r["data_note"]))
    row.is_demo = bool(r["demo_only"])


def run_scan(db: Session, p: DParams, user: Optional[m.User], now: Optional[datetime] = None) -> dict:
    now = (now or datetime.now()).replace(microsecond=0)
    ev = evaluate(db, p, now)
    existing = {x.fingerprint: x for x in db.query(m.Recommendation).filter(m.Recommendation.fingerprint.isnot(None))}
    seen, created, updated, reopened = set(), 0, 0, 0
    for r in ev["recs"]:
        fp = r["fingerprint"]
        seen.add(fp)
        row = existing.get(fp)
        if row is None:
            row = m.Recommendation(fingerprint=fp, status="Open", detected_at=now, last_seen_at=now, alert_id=None)
            _apply(row, r); db.add(row); created += 1
        elif row.status == "Resolved":          # the condition came back: a new episode
            row.status, row.detected_at, row.last_seen_at, row.resolved_at = "Open", now, now, None
            row.reviewed_by_user_id = row.reviewed_at = row.review_note = None
            _apply(row, r); reopened += 1
        else:                                   # still present: refresh the evidence, keep the person's review decision
            row.last_seen_at = now
            _apply(row, r); updated += 1
    resolved = 0
    for fp, row in existing.items():
        if fp not in seen and row.status != "Resolved":
            row.status, row.resolved_at = "Resolved", now
            resolved += 1
    db.flush()
    total_open = db.query(m.Recommendation).filter(m.Recommendation.status.in_(("Open", "Acknowledged"))).count()
    scan = m.DecisionScan(run_at=now, run_by_user_id=user.id if user else None, params_json=json.dumps(ev["params"]), created=created,
                          updated=updated + reopened, resolved=resolved, total_open=total_open, skipped_json=json.dumps(ev["skipped"]))
    db.add(scan); db.commit()
    return dict(scan_id=scan.id, run_at=now.isoformat(), created=created, updated=updated, reopened=reopened, resolved=resolved,
                total_found=len(ev["recs"]), total_open=total_open, skipped=ev["skipped"], params=ev["params"])


class ReviewError(ValueError):
    pass


def review(db: Session, rec: m.Recommendation, status: str, note: Optional[str], user: m.User, now: Optional[datetime] = None) -> m.Recommendation:
    if status not in REVIEW_STATUSES:
        raise ReviewError(f"status must be one of {', '.join(REVIEW_STATUSES)}")
    if rec.status == "Resolved":
        raise ReviewError("This recommendation is resolved: the condition no longer holds, so there is nothing to review.")
    note = (note or "").strip() or None
    if status == "Dismissed" and (note is None or len(note) < 3):
        raise ReviewError("A note explaining why is required to dismiss a recommendation.")
    rec.status, rec.review_note = status, note
    rec.reviewed_by_user_id, rec.reviewed_at = user.id, (now or datetime.now()).replace(microsecond=0)
    db.commit()
    return rec


def to_dict(rec: m.Recommendation, users: dict) -> dict:
    ev = json.loads(rec.evidence_json) if rec.evidence_json else dict(lines=[rec.evidence], kpi=None, records=[], thresholds={}, data_note=None)
    rule = RULE_BY_CODE.get(rec.rule_code or "", {})
    return dict(
        id=rec.id, fingerprint=rec.fingerprint, rule_code=rec.rule_code, rule_name=rule.get("name", rec.rule_code), category=rec.category,
        severity=rec.severity, status=rec.status, entity=dict(type=rec.entity_type, id=rec.entity_id, label=rec.entity_label),
        project_id=rec.project_id, team_id=rec.team_id, issue=rec.issue, evidence=ev["lines"], kpi=ev["kpi"], records=ev["records"],
        thresholds=ev["thresholds"], data_note=ev["data_note"], implication=rec.implication, suggested_action=rec.suggested_action,
        detected_at=rec.detected_at.isoformat(), last_seen_at=rec.last_seen_at.isoformat() if rec.last_seen_at else None,
        resolved_at=rec.resolved_at.isoformat() if rec.resolved_at else None,
        review=dict(by=users.get(rec.reviewed_by_user_id), at=rec.reviewed_at.isoformat() if rec.reviewed_at else None, note=rec.review_note),
        is_demo=rec.is_demo)
