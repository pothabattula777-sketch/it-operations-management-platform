"""Reports (Milestone 4). Eight reports built from the SAME functions as the dashboards:
analytics.py (trends, KPI cards, comparisons), process.py (waiting, cycle, bottlenecks, rework), workload.py (planned utilisation),
decisions.py (rule engine) and kpis.py (shared definitions). A report is one JSON structure; the on-screen preview, the CSV and
the PDF are all rendered from it, so they cannot disagree.

Report = {report_id, title, generated_at, period, filters, data_basis, sections[], kpi_definitions[], data_notes[], ignored_filters[]}
Section = {kind: 'table', title, columns:[{key,label}], rows:[{key: scalar|None}], note?}
A None cell means "not available" (missing data or insufficient sample); 0 is a recorded zero.
"""
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional
from xml.sax.saxutils import escape

from sqlalchemy.orm import Session

from . import analytics as A
from . import decisions as D
from . import models as m
from . import process as P
from .kpis import is_overdue
from .workload import compute_workload, remaining

TASK_REGISTER_CAP = 5000
PDF_ROW_CAP = 400

CATALOGUE = [
    dict(id="project_performance", title="Project performance report", description="Progress, schedule adherence, cycle time and rework for each project, with milestone status.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
    dict(id="task_status", title="Task status report", description="Task counts by status and priority, plus the full task register with overdue and unassigned flags.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
    dict(id="workforce_capacity", title="Workforce capacity report", description="Planned utilisation by employee and team, unassigned work, and weekly logged effort against capacity records.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id", "weeks"]),
    dict(id="process_efficiency", title="Process efficiency report", description="Waiting, working and active time by workflow stage, cycle time, and data quality.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
    dict(id="bottleneck", title="Bottleneck report", description="Stage ranking with the reasons each stage is flagged, blocked tasks and delayed handoffs.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
    dict(id="rework_analysis", title="Rework analysis report", description="Rework rate, Pareto of reasons, and rework by stage, project and task.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
    dict(id="operational_risk", title="Operational risk report", description="Current rule-based recommendations by severity with evidence, suggested actions and review status. Reflects current data; the date range does not apply.",
         filters=["project_id", "team_id"]),
    dict(id="management_summary", title="Management summary report", description="One-page overview: headline KPIs, process signal, capacity, rework and the top risks.",
         filters=["date_from", "date_to", "project_id", "team_id", "employee_id"]),
]
BY_ID = {r["id"]: r for r in CATALOGUE}


class ReportError(ValueError):
    pass


@dataclass
class RFilters:
    project_id: Optional[int] = None
    team_id: Optional[int] = None
    employee_id: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    weeks: int = 4


def _t(title, cols, rows, note=None):
    return dict(kind="table", title=title, columns=[dict(key=k, label=l) for k, l in cols], rows=rows, note=note)


def _kv(title, items, note=None):
    return _t(title, [("metric", "Metric"), ("value", "Value"), ("note", "Basis / note")], [dict(metric=a, value=b, note=c) for a, b, c in items], note)


def _stat(s, which="median"):
    return s[which] if s["sufficient"] else None


def _yn(b):
    return "Yes" if b else "No"


def _cards_table(cards, keys=None, title="Key performance indicators"):
    rows = [dict(metric=k["label"], value=k["value"], unit=k["unit"], basis=k["basis"], n=k["n"], note=k.get("note")) for k in cards if keys is None or k["key"] in keys]
    return _t(title, [("metric", "KPI"), ("value", "Value"), ("unit", "Unit"), ("basis", "Basis"), ("n", "Observations"), ("note", "Note")], rows)


def _defs_from_cards(cards, keys=None):
    return [dict(name=k["label"], formula=k["formula"], source=k["source"]) for k in cards if keys is None or k["key"] in keys]


# ------------------------------------------------------------------ shared plumbing
def _afilters(f: RFilters) -> A.AFilters:
    return A.AFilters(f.project_id, f.team_id, f.employee_id, f.date_from, f.date_to, "month", f.weeks)


def _pctx(db, f: RFilters, now) -> P.Ctx:
    return P.build_context(db, P.Filters(f.project_id, f.team_id, f.employee_id, f.date_from, f.date_to), now)


def _filter_desc(db, f: RFilters) -> dict:
    out = {}
    if f.project_id:
        p = db.get(m.Project, f.project_id)
        out["Project"] = f"{p.code} {p.name}" if p else f"id {f.project_id} (not found)"
    if f.team_id:
        t = db.get(m.Team, f.team_id)
        out["Team"] = t.name if t else f"id {f.team_id} (not found)"
    if f.employee_id:
        e = db.get(m.Employee, f.employee_id)
        out["Employee"] = e.name if e else f"id {f.employee_id} (not found)"
    return out


def _wrap(db, rid, f: RFilters, now, sections, defs, notes, composition, ignore=()):
    today = now.date()
    sup = set(BY_ID[rid]["filters"])
    given = {k for k in ("project_id", "team_id", "employee_id", "date_from", "date_to") if getattr(f, k)}
    ignored = sorted(given - sup)
    lab = "All recorded history" if not (f.date_from or f.date_to) else f"{f.date_from or 'start of records'} to {f.date_to or today}"
    if "date_from" not in sup:
        lab = f"Current data as of {today} (date range does not apply to this report)"
    return dict(
        report_id=rid, title=BY_ID[rid]["title"], generated_at=now.isoformat(),
        period=dict(date_from=f.date_from.isoformat() if f.date_from else None, date_to=f.date_to.isoformat() if f.date_to else None, label=lab),
        filters=_filter_desc(db, f), ignored_filters=ignored, data_basis=composition, sections=sections, kpi_definitions=defs,
        data_notes=notes + ([f"Filter(s) not applicable to this report and ignored: {', '.join(ignored)}."] if ignored else []) + [
            "Demonstration records are synthetic; user-entered records are real entries in this system.",
            "Archived tasks and projects are excluded. An empty cell means not available (missing data or too few observations); 0 is a recorded zero."])


def _comp(c_or_tasks):
    tasks = c_or_tasks
    d = sum(1 for t in tasks if t.is_demo)
    return dict(demo_tasks=d, user_entered_tasks=len(tasks) - d, note="Demonstration records are synthetic; user-entered records are real entries in this system.")


# ------------------------------------------------------------------ the eight reports
def project_performance(db, f, now):
    a = A.analytics(db, _afilters(f), now)
    keys = ["completed_tasks", "created_tasks", "on_time_rate", "median_cycle_days", "backlog", "overdue_tasks", "blocked_tasks", "rework_records", "rework_rate"]
    prow = [dict(code=p["code"], name=p["name"], status=p["status"], priority=p["priority"], manager=p["manager"], tasks=p["tasks"], completed=p["completed"],
                 progress=p["progress_pct"], open=p["open"], overdue=p["overdue"], blocked=p["blocked"], done_period=p["completed_in_period"],
                 on_time=p["on_time"]["value"], on_time_n=p["on_time"]["n"], cycle=p["cycle_days"]["value"], rework=p.get("rework_records"),
                 rework_rate=p["rework_rate"]["value"]) for p in a["projects"]]
    ids = [p["project_id"] for p in a["projects"]]
    today = now.date()
    ms = []
    for x in db.query(m.Milestone).filter(m.Milestone.project_id.in_(ids or [0])).order_by(m.Milestone.project_id, m.Milestone.due_date):
        late = x.completed_date is None and x.due_date < today
        ms.append(dict(project=db.get(m.Project, x.project_id).code, milestone=x.name, due=x.due_date.isoformat(), completed=x.completed_date.isoformat() if x.completed_date else None,
                       state="Completed" if x.completed_date else ("Overdue" if late else "Upcoming"), days_overdue=(today - x.due_date).days if late else None))
    secs = [_cards_table(a["kpis"], keys),
            _t("Project comparison", [("code", "Project"), ("name", "Name"), ("status", "Status"), ("priority", "Priority"), ("manager", "Manager"), ("tasks", "Tasks"),
                                      ("completed", "Completed"), ("progress", "Progress %"), ("open", "Open"), ("overdue", "Overdue"), ("blocked", "Blocked"),
                                      ("done_period", "Completed in period"), ("on_time", "On-time %"), ("on_time_n", "On-time n"), ("cycle", "Median cycle (days)"),
                                      ("rework", "Rework records"), ("rework_rate", "Rework rate %")], prow,
               "Progress = completed / all non-archived tasks. Stock columns (open, overdue, blocked) are as of the end of the period."),
            _t("Milestones", [("project", "Project"), ("milestone", "Milestone"), ("due", "Due"), ("completed", "Completed"), ("state", "State"), ("days_overdue", "Days overdue")], ms)]
    return _wrap(db, "project_performance", f, now, secs, _defs_from_cards(a["kpis"], keys), a["coverage"], a["meta"]["data_composition"])


def task_status(db, f, now):
    c = _pctx(db, f, now)
    today = now.date()
    tasks = sorted(c.tasks, key=lambda t: t.id)
    counts = {s: sum(1 for t in tasks if t.status == s) for s in m.TASK_STATUSES}
    overdue = sum(1 for t in tasks if is_overdue(t, today))
    unassigned = sum(1 for t in tasks if t.status != "Completed" and t.assignee_id is None)
    pri = [dict(priority=p, **{s.replace(" ", "_").lower(): sum(1 for t in tasks if t.priority == p and t.status == s) for s in m.TASK_STATUSES},
                total=sum(1 for t in tasks if t.priority == p)) for p in m.PRIORITIES]
    reg = []
    for t in tasks[:TASK_REGISTER_CAP]:
        ov = P.open_visit(c, t.id)
        reg.append(dict(id=t.id, project=c.projects[t.project_id].code, title=t.title, status=t.status, priority=t.priority,
                        assignee=c.emp[t.assignee_id].name if t.assignee_id in c.emp else None, stage=c.stage_by_id[ov.stage_id].name if ov else None,
                        est=t.estimated_hours, actual=t.actual_hours, remaining=round(remaining(t), 1), due=t.due_date.isoformat() if t.due_date else None,
                        overdue=_yn(is_overdue(t, today)), created=t.created_at.date().isoformat() if t.created_at else None,
                        completed=t.completed_at.date().isoformat() if t.completed_at else None, demo=_yn(t.is_demo)))
    secs = [_kv("Task status summary", [("Tasks in scope", len(tasks), "non-archived; lifetime overlaps the period; status as of today")] + [(s, counts[s], None) for s in m.TASK_STATUSES]
                + [("Overdue (open, past due date)", overdue, f"as of {today}"), ("Open without an owner", unassigned, None)]),
            _t("Priority by status", [("priority", "Priority"), ("not_started", "Not Started"), ("in_progress", "In Progress"), ("blocked", "Blocked"), ("completed", "Completed"), ("total", "Total")], pri),
            _t("Task register", [("id", "ID"), ("project", "Project"), ("title", "Task"), ("status", "Status"), ("priority", "Priority"), ("assignee", "Assignee"), ("stage", "Current stage"),
                                 ("est", "Estimated h"), ("actual", "Logged h"), ("remaining", "Remaining h"), ("due", "Due"), ("overdue", "Overdue"), ("created", "Created"),
                                 ("completed", "Completed"), ("demo", "Demo data")], reg,
               None if len(tasks) <= TASK_REGISTER_CAP else f"Showing the first {TASK_REGISTER_CAP} of {len(tasks)} tasks.")]
    defs = [dict(name="Overdue", formula="status <> Completed AND due_date < today (same as the dashboard KPI)", source="tasks"),
            dict(name="Remaining hours", formula="max(estimated - logged, 0)", source="tasks, work_logs")]
    return _wrap(db, "task_status", f, now, secs, defs, c and P.meta(c)["filter_semantics"], _comp(tasks))


def workforce_capacity(db, f, now):
    a = A.analytics(db, _afilters(f), now)
    wl = a["capacity"]["planned"]
    erows = [dict(code=db.get(m.Employee, e["employee_id"]).employee_code, name=e["name"], team=e["team"], designation=e["designation"], capacity=e["capacity_hours"],
                  assigned=e["assigned_hours"], util=e["utilisation_pct"], status=e["status"], open=e["open_tasks"], overdue=e["overdue_tasks"], blocked=e["blocked_tasks"],
                  undated=e["undated_tasks"]) for e in wl["employees"]]
    trows = [dict(team=t["team"], members=t["members"], capacity=t["capacity_hours"], assigned=t["assigned_hours"], util=t["utilisation_pct"]) for t in wl["teams"]]
    eff = [dict(week=p["week_start"], capacity=p["capacity_hours"], logged=p["logged_hours"], util=p["utilisation_pct"], with_cap=p["employees_with_capacity"],
                scope=p["employees_in_scope"], has=_yn(p["has_capacity_data"])) for p in a["capacity"]["effort_vs_capacity"]["points"]]
    keys = ["planned_utilisation", "overloaded_employees"]
    secs = [_cards_table(a["kpis"], keys, "Capacity indicators"),
            _kv("Unassigned work", [("Open tasks with no owner", wl["unassigned"]["tasks"], f"over the whole portfolio, not only the next {wl['weeks']} weeks"),
                                    ("Remaining hours on those tasks", wl["unassigned"]["remaining_hours"], None)]),
            _t(f"Planned utilisation by employee (next {wl['weeks']} weeks)", [("code", "ID"), ("name", "Employee"), ("team", "Team"), ("designation", "Designation"), ("capacity", "Capacity h"),
               ("assigned", "Assigned h"), ("util", "Utilisation %"), ("status", "Status"), ("open", "Open tasks"), ("overdue", "Overdue"), ("blocked", "Blocked"), ("undated", "No due date")], erows,
               "Planned load is not productivity. Employees who own no open task show 0%: they may still handle stages."),
            _t("Planned utilisation by team", [("team", "Team"), ("members", "Members"), ("capacity", "Capacity h"), ("assigned", "Assigned h"), ("util", "Utilisation %")], trows),
            _t("Weekly logged effort against capacity records", [("week", "Week starting"), ("capacity", "Capacity h"), ("logged", "Logged h"), ("util", "Logged / capacity %"),
               ("with_cap", "People with capacity record"), ("scope", "People in scope"), ("has", "Capacity data")], eff, "Only weeks with capacity records are compared; other weeks are blank, not zero.")]
    defs = [dict(name="Planned utilisation", formula=wl["definition"]["formula"], source=wl["definition"]["source"]),
            dict(name="Logged / capacity", formula="work_log hours of people with a capacity record that week / their capacity_records hours", source="work_logs, capacity_records")]
    return _wrap(db, "workforce_capacity", f, now, secs, defs, [wl["definition"]["limitations"]] + a["capacity"]["effort_vs_capacity"]["notes"], a["meta"]["data_composition"])


def process_efficiency(db, f, now):
    c = _pctx(db, f, now); p = P.Params()
    d = P.durations(c, p)
    cy, bd, q = d["cycle_time"], d["cycle_breakdown"], d["data_quality"]
    srows = [dict(stage=s["stage"], done=s["visits_completed"], open=s["visits_open"], wait_med=_stat(s["waiting"]), wait_mean=_stat(s["waiting"], "mean"), wait_n=s["waiting"]["n"],
                  zero=s["waiting"]["zero_duration"], missing=s["waiting"]["missing"], span_med=_stat(s["working_span"]), active_med=_stat(s["active"]), active_n=s["active"]["n"],
                  share=s["waiting_share_of_elapsed_pct"]) for s in d["stages"]]
    secs = [_kv("Cycle time", [("Completed tasks with both timestamps", cy["n"], f"minimum {P.MIN_SAMPLE} for a median"), ("Median cycle time (days)", cy["median_days"], None),
                               ("Average cycle time (days)", cy["mean_days"], None), ("Waiting share of cycle time (%)", bd["mean_waiting_share_pct"], f"{bd['n']} tasks with full stage history"),
                               ("Mean waiting hours per task", bd["mean_waiting_hours"], None), ("Mean logged effort hours per task", bd["mean_active_hours"], "effort, not calendar time"),
                               ("Completed tasks with missing timestamps", cy["completed_missing_timestamps"], "excluded"), ("Completed tasks with partial stage history", cy["partial_stage_history"], "kept in cycle time, excluded from the breakdown")]),
            _t("Timings by workflow stage (hours)", [("stage", "Stage"), ("done", "Visits completed"), ("open", "Visits open"), ("wait_med", "Waiting median"), ("wait_mean", "Waiting mean"),
               ("wait_n", "Waiting n"), ("zero", "Zero-length waits"), ("missing", "Missing timestamps"), ("span_med", "Working span median"), ("active_med", "Active median (effort)"),
               ("active_n", "Active n"), ("share", "Waiting share of elapsed %")], srows, "Statistics are blank when fewer than 3 observations exist. Waiting and working span are calendar hours; active time is effort hours."),
            _kv("Data quality", [("Stage visits in scope", q["visits_in_scope"], None), ("Completed visits with no recorded work start", q["completed_visits_missing_work_start"], "excluded, not treated as zero"),
                                 ("Zero-length waits", q["zero_length_waits"], "recorded zeros, included"), ("Completed visits without matching work logs", q["completed_visits_without_work_logs"], "excluded from active time"),
                                 ("Work-log hours not matched to a visit", q["unattributed_log_hours"], None), ("Open visits still waiting", q["open_visits_waiting"], "current queue, not in averages")])]
    defs = [dict(name=k.replace("_", " ").capitalize(), formula=v, source="task_stage_history, work_logs, tasks") for k, v in d["definitions"].items()]
    return _wrap(db, "process_efficiency", f, now, secs, defs, P.meta(c)["filter_semantics"], P.composition(c))


def bottleneck(db, f, now):
    c = _pctx(db, f, now); p = P.Params()
    b = P.bottlenecks(c, p)
    rows = [dict(rank=r["rank"], stage=r["stage"], score=r["score"], flagged=_yn(r["flagged"]), reasons=" | ".join(x["text"] for x in r["reasons"]) or "No threshold crossed",
                 med=r["indicators"]["median_wait_hours"], wait_n=r["indicators"]["wait_n"], wip=r["indicators"]["wip"], waiting=r["indicators"]["waiting_now"],
                 blocked=r["indicators"]["blocked_now"], over=r["indicators"]["blocked_over_threshold"], delayed=r["indicators"]["delayed_handoffs"],
                 handoffs=r["indicators"]["handoffs_in"], rework=r["indicators"]["rework_raised"], note=r["data_note"]) for r in b["ranking"]]
    blk = [dict(task=f"#{x['task_id']} {x['title']}", project=x["project"], stage=x["stage"], assignee=x["assignee"], since=(x["blocked_since"] or "")[:10] or None, days=x["blocked_days"],
                over=_yn(x["over_threshold"])) for x in b["blocked_tasks"]]
    dh = [dict(task=f"#{x['task_id']} {x['title']}", frm=x["from_stage"], to=x["to_stage"], teams=f"{x['from_team']} to {x['to_team']}", wait=x["wait_hours"] if x["wait_hours"] is not None else x["ongoing_wait_hours"],
               ongoing=_yn(x["wait_hours"] is None), rework=_yn(x["is_rework_return"])) for x in b["delayed_handoffs"]]
    hs = b["handoff_summary"]
    secs = [_t("Bottleneck ranking", [("rank", "Rank"), ("stage", "Stage"), ("score", "Score"), ("flagged", "Flagged"), ("reasons", "Why"), ("med", "Median wait h"), ("wait_n", "Wait n"), ("wip", "Open records"),
               ("waiting", "Waiting now"), ("blocked", "Blocked now"), ("over", "Blocked beyond threshold"), ("handoffs", "Handoffs in"), ("delayed", "Delayed handoffs"), ("rework", "Rework raised"), ("note", "Data note")], rows,
               b["method"]["explanation"]),
            _kv("Handoffs", [("Cross-team handoffs", hs["total"], None), ("Delayed handoffs", hs["delayed"], f"waited more than {b['method']['thresholds']['handoff_hours']:g} h"),
                             ("Returns for rework", hs["rework_returns"], None), ("Handoffs with unknown team", hs["unknown_team"], "excluded")]),
            _t("Blocked tasks", [("task", "Task"), ("project", "Project"), ("stage", "Stage"), ("assignee", "Assignee"), ("since", "Blocked since"), ("days", "Days blocked"), ("over", "Beyond threshold")], blk),
            _t("Delayed handoffs (up to 25)", [("task", "Task"), ("frm", "From stage"), ("to", "To stage"), ("teams", "Teams"), ("wait", "Wait h"), ("ongoing", "Still waiting"), ("rework", "Rework return")], dh),
            _kv("Method", [(f"Weight: {k}", v, None) for k, v in b["method"]["weights"].items()] + [(f"Threshold: {k}", v, None) for k, v in b["method"]["thresholds"].items()])]
    defs = [dict(name="Bottleneck score", formula="weighted sum of indicators scaled 0-1 against the largest stage value; a relative ranking and a heuristic, not a statistical test", source="process analysis")]
    return _wrap(db, "bottleneck", f, now, secs, defs, P.meta(c)["filter_semantics"], P.composition(c))


def rework_analysis(db, f, now):
    c = _pctx(db, f, now); p = P.Params()
    r = P.rework(c, p)
    t = r["totals"]
    secs = [_kv("Rework summary", [("Rework records", t["records"], None), ("Tasks with rework", t["tasks_with_rework"], None), ("Completed tasks", t["completed_tasks"], None),
                                   ("Completed tasks with rework", t["completed_tasks_with_rework"], None), ("Rework rate (%)", t["rework_rate_pct"], r["definitions"]["rate"]),
                                   ("Rework hours", t["rework_hours_total"], None), ("Median hours per record", _stat(t["rework_hours"]), f"minimum {P.MIN_SAMPLE} records"),
                                   ("Median resolution time (h)", _stat(t["resolution_hours"]), f"{t['resolution_hours']['unresolved']} unresolved")]),
            _t("Pareto of rework reasons", [("reason", "Reason"), ("count", "Records"), ("share", "Share %"), ("cum", "Cumulative %"), ("vital", "Within first 80%")],
               [dict(reason=x["reason"], count=x["count"], share=x["share_pct"], cum=x["cumulative_pct"], vital=_yn(x["vital_few"])) for x in r["pareto"]["rows"]],
               r["pareto"]["unsupported_reason"]),
            _t("Rework by workflow stage", [("stage", "Stage"), ("raised", "Raised from"), ("back", "Sent back to"), ("done", "Completed visits"), ("rate", "Raised per 100 completed visits"), ("rec", "Recurring")],
               [dict(stage=s["stage"], raised=s["raised"], back=s["returned_to"], done=s["completed_visits"], rate=s["raised_per_100_completed_visits"], rec=_yn(s["recurring"])) for s in r["by_stage"]]),
            _t("Rework by project", [("code", "Project"), ("name", "Name"), ("records", "Records"), ("tasks", "Tasks"), ("completed", "Completed tasks"), ("rate", "Rate %"), ("hours", "Rework h")],
               [dict(code=x["code"], name=x["name"], records=x["records"], tasks=x["tasks_with_rework"], completed=x["completed_tasks"], rate=x["rate_pct"], hours=x["rework_hours"]) for x in r["by_project"]]),
            _t("Rework by task", [("task", "Task"), ("project", "Project"), ("records", "Records"), ("hours", "Rework h"), ("reasons", "Reasons"), ("rep", "Repeated")],
               [dict(task=f"#{x['task_id']} {x['title']}", project=x["project"], records=x["records"], hours=x["rework_hours"], reasons=", ".join(x["reasons"]), rep=_yn(x["repeated"])) for x in r["by_task"]])]
    defs = [dict(name=k.capitalize(), formula=v, source="rework_records, tasks") for k, v in r["definitions"].items()]
    return _wrap(db, "rework_analysis", f, now, secs, defs, P.meta(c)["filter_semantics"], P.composition(c))


def _live_recs(db, f, now):
    ev = D.evaluate(db, D.DParams(), now)
    recs = [r for r in ev["recs"] if (not f.project_id or r["project_id"] == f.project_id) and (not f.team_id or r["team_id"] == f.team_id)]
    saved = {x.fingerprint: x for x in db.query(m.Recommendation).filter(m.Recommendation.fingerprint.isnot(None))}
    return recs, saved, ev


def operational_risk(db, f, now):
    recs, saved, ev = _live_recs(db, f, now)
    users = {u.id: u.full_name for u in db.query(m.User)}
    rows = []
    for r in recs:
        s = saved.get(r["fingerprint"])
        rows.append(dict(sev=r["severity"], cat=r["category"], entity=f"{r['entity_type']}: {r['entity_label']}", issue=r["issue"], evidence=" ".join(r["evidence"]), why=r["implication"], action=r["suggested_action"],
                         kpi=f"{r['kpi']['name']}: {r['kpi']['value']} {r['kpi']['unit']}", status=s.status if s else "Not yet reviewed (analysis not run)", detected=s.detected_at.date().isoformat() if s else None,
                         reviewer=users.get(s.reviewed_by_user_id) if s else None, note=s.review_note if s else None, demo=_yn(r["demo_only"])))
    sev = [dict(severity=k, count=sum(1 for r in recs if r["severity"] == k)) for k in reversed(D.SEVERITIES)]
    cat = {}
    for r in recs:
        cat[r["category"]] = cat.get(r["category"], 0) + 1
    secs = [_t("Recommendations by severity", [("severity", "Severity"), ("count", "Recommendations")], sev),
            _t("Recommendations by category", [("category", "Category"), ("count", "Recommendations")], [dict(category=k, count=v) for k, v in sorted(cat.items(), key=lambda kv: -kv[1])]),
            _t("Recommendations", [("sev", "Severity"), ("cat", "Category"), ("entity", "Related to"), ("issue", "Issue"), ("evidence", "Supporting evidence"), ("kpi", "KPI"), ("why", "Why it matters"),
               ("action", "Suggested action"), ("status", "Review status"), ("detected", "First detected"), ("reviewer", "Reviewed by"), ("note", "Review note"), ("demo", "Demo data")], rows,
               "Recommendations are advisory and require human review. Nothing is changed automatically.")]
    defs = [dict(name=r["name"], formula=r["when"], source=r["severity"]) for r in D.RULES]
    notes = ["Rules and thresholds use their defaults; see the Decision Support page for each rule's definition.", "Review status comes from the stored analysis; 'Not yet reviewed' means the analysis has not been run or reviewed for that item."] + ev["skipped"][:10]
    comp = dict(demo_tasks=sum(1 for r in recs if r["demo_only"]), user_entered_tasks=sum(1 for r in recs if not r["demo_only"]), note="Counts are recommendations, not tasks: demonstration = derived only from synthetic records.")
    return _wrap(db, "operational_risk", f, now, secs, defs, notes, comp)


def management_summary(db, f, now):
    a = A.analytics(db, _afilters(f), now)
    c = _pctx(db, f, now); p = P.Params()
    b = P.bottlenecks(c, p); rw = P.rework(c, p); du = P.durations(c, p)
    top = next((r for r in b["ranking"] if r["flagged"]), None)
    recs, _saved, ev = _live_recs(db, f, now)
    wl = a["capacity"]["planned"]
    over = [e for e in wl["employees"] if e["status"] == "Overloaded"]
    secs = [_cards_table(a["kpis"], None, "Headline KPIs"),
            _kv("Process signal", [("Highest-ranked flagged stage", top["stage"] if top else "None flagged", None)] + [(f"Why: {x['kind']}", x["text"], None) for x in (top["reasons"] if top else [])]
                + [("Median cycle time (days)", du["cycle_time"]["median_days"], f"{du['cycle_time']['n']} completed tasks"), ("Delayed handoffs", b["handoff_summary"]["delayed"], f"of {b['handoff_summary']['total']}")]),
            _kv("Capacity", [("Employees over planned capacity", len(over), ", ".join(e["name"] for e in over) or None), ("Open tasks with no owner", wl["unassigned"]["tasks"], None)]),
            _kv("Rework", [("Rework rate (%)", rw["totals"]["rework_rate_pct"], f"{rw['totals']['completed_tasks_with_rework']} of {rw['totals']['completed_tasks']} completed tasks"),
                           ("Largest rework reason", rw["pareto"]["rows"][0]["reason"] if rw["pareto"]["supported"] and rw["pareto"]["rows"] else None, rw["pareto"]["unsupported_reason"])]),
            _t("Top risks (up to 8)", [("sev", "Severity"), ("cat", "Category"), ("entity", "Related to"), ("issue", "Issue"), ("action", "Suggested action")],
               [dict(sev=r["severity"], cat=r["category"], entity=r["entity_label"], issue=r["issue"], action=r["suggested_action"]) for r in recs[:8]],
               f"{len(recs)} recommendation(s) in total; see the Operational risk report. Advisory only; human review required.")]
    return _wrap(db, "management_summary", f, now, secs, _defs_from_cards(a["kpis"]), a["coverage"], a["meta"]["data_composition"])


BUILDERS = dict(project_performance=project_performance, task_status=task_status, workforce_capacity=workforce_capacity, process_efficiency=process_efficiency,
                bottleneck=bottleneck, rework_analysis=rework_analysis, operational_risk=operational_risk, management_summary=management_summary)


def build_report(db: Session, rid: str, f: RFilters, now: Optional[datetime] = None) -> dict:
    if rid not in BUILDERS:
        raise KeyError(rid)
    if f.date_from and f.date_to and f.date_from > f.date_to:
        raise ReportError("date_from must be on or before date_to")
    now = (now or datetime.now()).replace(microsecond=0)
    try:
        return BUILDERS[rid](db, f, now)
    except A.AnalyticsError as e:
        raise ReportError(str(e))


# ------------------------------------------------------------------ CSV
def _csv_cell(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v                    # neutralise spreadsheet formulas in user-entered text
    return v


def section_key(i: int, s: dict) -> str:
    return f"{i + 1}-" + "".join(ch if ch.isalnum() else "-" for ch in s["title"].lower()).strip("-")[:40]


def to_csv(rep: dict, section: Optional[str] = None) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    tables = [(section_key(i, s), s) for i, s in enumerate(rep["sections"])]
    if section is not None:
        hit = next((s for k, s in tables if k == section or k.split("-", 1)[0] == section), None)
        if hit is None:
            raise ReportError(f"unknown section '{section}'. Available: {', '.join(k for k, _ in tables)}")
        w.writerow([c["label"] for c in hit["columns"]])
        for row in hit["rows"]:
            w.writerow([_csv_cell(row.get(c["key"])) for c in hit["columns"]])
        return buf.getvalue().encode("utf-8-sig")
    meta = [("Report", rep["title"]), ("Reporting period", rep["period"]["label"]), ("Generated", rep["generated_at"]),
            ("Filters", "; ".join(f"{k}: {v}" for k, v in rep["filters"].items()) or "none"),
            ("Data basis", f"{rep['data_basis'].get('demo_tasks', 0)} demonstration + {rep['data_basis'].get('user_entered_tasks', 0)} user-entered"),
            ("Conventions", "Empty cell = not available (missing data or too few observations); 0 = recorded zero")]
    for k, v in meta:
        w.writerow([k, _csv_cell(v)])
    for _k, s in tables:
        w.writerow([])
        w.writerow([s["title"]])
        w.writerow([c["label"] for c in s["columns"]])
        for row in s["rows"]:
            w.writerow([_csv_cell(row.get(c["key"])) for c in s["columns"]])
        if s.get("note"):
            w.writerow(["Note", _csv_cell(s["note"])])
    w.writerow([]); w.writerow(["KPI definitions"]); w.writerow(["Name", "Definition", "Source"])
    for d in rep["kpi_definitions"]:
        w.writerow([_csv_cell(d["name"]), _csv_cell(d["formula"]), _csv_cell(d["source"])])
    w.writerow([]); w.writerow(["Data notes"])
    for n in rep["data_notes"]:
        w.writerow([_csv_cell(n)])
    return buf.getvalue().encode("utf-8-sig")


# ------------------------------------------------------------------ PDF
def _pdf_text(v, limit=500) -> str:
    if v is None:
        return "n/a"
    s = "Yes" if v is True else "No" if v is False else str(v)
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.encode("latin-1", "replace").decode("latin-1")             # standard PDF fonts are Latin-1: other characters become '?'
    return escape(s if len(s) <= limit else s[:limit - 3] + "...")


def to_pdf(rep: dict, compress: bool = True) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=rep["title"], author="IT Operations Management Platform", pageCompression=1 if compress else 0, invariant=1)
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=17, alignment=0, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceBefore=10, spaceAfter=3, keepWithNext=1)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8.5, leading=10.5)
    small = ParagraphStyle("s", parent=body, fontSize=7.2, leading=8.8)
    cellh = ParagraphStyle("ch", parent=small, textColor=colors.white, fontName="Helvetica-Bold")
    width = landscape(A4)[0] - 28 * mm

    def footer(canvas, d):
        canvas.saveState(); canvas.setFont("Helvetica", 7.5)
        canvas.drawString(14 * mm, 8 * mm, _pdf_text(rep["title"], 80).replace("&amp;", "&"))
        canvas.drawRightString(landscape(A4)[0] - 14 * mm, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    el = [Paragraph(_pdf_text(rep["title"]), h1)]
    b = rep["data_basis"]
    for k, v in (("Reporting period", rep["period"]["label"]), ("Generated", rep["generated_at"].replace("T", " ")),
                 ("Filters", "; ".join(f"{a}: {c}" for a, c in rep["filters"].items()) or "none"),
                 ("Data basis", f"{b.get('demo_tasks', 0)} demonstration + {b.get('user_entered_tasks', 0)} user-entered (demonstration records are synthetic)")):
        el.append(Paragraph(f"<b>{k}:</b> {_pdf_text(v)}", body))
    for s in rep["sections"]:
        el.append(Paragraph(_pdf_text(s["title"]), h2))
        cols = s["columns"]
        rows = s["rows"][:PDF_ROW_CAP]
        if not rows:
            el.append(Paragraph("No data for this selection." if not s.get("note") else _pdf_text(s["note"]), body))
            continue
        lens = [max([len(c["label"])] + [min(len(_pdf_text(r.get(c["key"]), 60)), 60) for r in rows[:60]]) for c in cols]
        tot = sum(max(l, 5) for l in lens)
        widths = [max(width * max(l, 5) / tot, 18 * mm) for l in lens]
        sc = width / sum(widths); widths = [w * sc for w in widths]
        data = [[Paragraph(_pdf_text(c["label"], 60), cellh) for c in cols]] + [[Paragraph("" if (r.get(c["key"]) is None and c["key"] == "note") else _pdf_text(r.get(c["key"])), small) for c in cols] for r in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16263d")), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                               ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        el.append(t)
        if len(s["rows"]) > PDF_ROW_CAP:
            el.append(Paragraph(f"Showing the first {PDF_ROW_CAP} of {len(s['rows'])} rows. Export CSV for the full table.", small))
        if s.get("note"):
            el.append(Paragraph(_pdf_text(s["note"], 800), small))
    el.append(Paragraph("KPI definitions", h2))
    for d in rep["kpi_definitions"]:
        el.append(Paragraph(f"<b>{_pdf_text(d['name'], 120)}</b>: {_pdf_text(d['formula'], 600)} <i>(source: {_pdf_text(d['source'], 120)})</i>", small))
    el.append(Paragraph("Data notes", h2))
    for n in rep["data_notes"]:
        el.append(Paragraph("- " + _pdf_text(n, 700), small))
    el.append(Spacer(1, 4))
    el.append(Paragraph("PDF text uses a standard Latin-1 font: characters outside it are shown as '?'. The CSV export preserves all characters.", small))
    doc.build(el, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
