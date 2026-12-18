"""Process analysis (Milestone 3): read-only calculations over workflow_stages, task_stage_history, work_logs,
rework_records and tasks. Nothing here writes to the database and nothing is estimated or invented.

Definitions (all durations in hours, calendar time, naive timestamps):
  visit            one row of task_stage_history (a task's stay in a stage)
  waiting time     work_started_at - entered_at              (queue time before work begins)
  working span     exited_at - work_started_at               (calendar time from first work to leaving the stage)
  elapsed time     exited_at - entered_at
  active time      sum of work_log hours attributed to the visit (effort, NOT calendar time)
  cycle time       tasks.completed_at - tasks.started_at     (completed tasks only)
Missing vs zero: a NULL timestamp means "not recorded" and is excluded and counted separately; a recorded
work_started_at equal to entered_at is a genuine zero-length wait and IS included.
Open visits (exited_at NULL) are never mixed into completed-duration statistics; they are reported as current WIP.
"""
from dataclasses import dataclass
from datetime import date, datetime, time
from statistics import mean, median
from typing import Optional

from sqlalchemy.orm import Session

from . import models as m
from .workload import compute_workload, live_task_filters

MIN_SAMPLE = 3            # minimum observations before a mean/median is shown
WAIT_RATIO_FLAG = 1.5     # stage median wait >= 1.5 x all-stage median wait
WIP_MIN, WIP_SHARE_FLAG = 3, 0.40
HANDOFF_MIN, HANDOFF_SHARE_FLAG = 2, 0.50
RECURRING_MIN = 2
PARETO_MIN_RECORDS, PARETO_MIN_CATEGORIES, PARETO_CUTOFF = 5, 2, 80.0
WEIGHTS = {"waiting": 0.30, "accumulation": 0.25, "blocked": 0.15, "handoffs": 0.15, "rework": 0.15}


@dataclass
class Filters:
    project_id: Optional[int] = None
    team_id: Optional[int] = None
    employee_id: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None


@dataclass
class Params:
    blocked_days: float = 5.0       # blocked longer than this is flagged
    handoff_hours: float = 48.0     # a cross-team handoff waiting longer than this is "delayed"


def _h(td) -> float:
    return td.total_seconds() / 3600.0


def _r(x, n=1):
    return None if x is None else round(x, n)


def stat(values: list[float]) -> dict:
    """Mean/median only when there are enough observations; n is always reported."""
    n = len(values)
    ok = n >= MIN_SAMPLE
    return dict(n=n, sufficient=ok, mean=_r(mean(values)) if ok else None, median=_r(median(values)) if ok else None,
                min=_r(min(values)) if n else None, max=_r(max(values)) if n else None)


# --------------------------------------------------------------------------- context
class Ctx:
    pass


def build_context(db: Session, f: Filters, now: Optional[datetime] = None) -> Ctx:
    c = Ctx()
    c.f = f
    c.now = (now or datetime.now()).replace(microsecond=0)
    c.dt_from = datetime.combine(f.date_from, time.min) if f.date_from else None
    c.dt_to = datetime.combine(f.date_to, time.max) if f.date_to else None
    c.stages = db.query(m.WorkflowStage).order_by(m.WorkflowStage.sequence).all()
    c.stage_by_id = {s.id: s for s in c.stages}
    c.emp = {e.id: e for e in db.query(m.Employee)}
    c.team_names = {t.id: t.name for t in db.query(m.Team)}
    c.allowed = None
    if f.employee_id:
        c.allowed = {f.employee_id}
    elif f.team_id:
        c.allowed = {e.id for e in c.emp.values() if e.team_id == f.team_id}
    q = db.query(m.Task).filter(*live_task_filters())
    if f.project_id:
        q = q.filter(m.Task.project_id == f.project_id)
    all_tasks = q.all()
    ids = [t.id for t in all_tasks] or [0]
    c.visits_by_task: dict = {}
    for v in db.query(m.TaskStageHistory).filter(m.TaskStageHistory.task_id.in_(ids)) \
            .order_by(m.TaskStageHistory.entered_at, m.TaskStageHistory.id):
        c.visits_by_task.setdefault(v.task_id, []).append(v)
    c.logs_by_task: dict = {}
    for w in db.query(m.WorkLog).filter(m.WorkLog.task_id.in_(ids)):
        c.logs_by_task.setdefault(w.task_id, []).append(w)
    c.rework_all = db.query(m.ReworkRecord).filter(m.ReworkRecord.task_id.in_(ids)).all()
    c.projects = {p.id: p for p in db.query(m.Project)}
    c.blocked_since = {}
    for t in all_tasks:
        if t.status == "Blocked":
            h = db.query(m.TaskStatusHistory).filter_by(task_id=t.id, to_status="Blocked") \
                .order_by(m.TaskStatusHistory.changed_at.desc()).first()
            c.blocked_since[t.id] = h.changed_at if h else None
    c.base_tasks = [t for t in all_tasks if _involved(c, t)]          # project + employee/team filters, no date window
    c.base_by_id = {t.id: t for t in c.base_tasks}
    c.tasks = [t for t in all_tasks if _task_in_scope(c, t)]            # also requires the lifetime to overlap the window
    c.task_ids = {t.id for t in c.tasks}
    return c


def _completed_in_window(self, t) -> bool:
    if t.completed_at is None:
        return not (self.dt_from or self.dt_to)
    return not ((self.dt_from and t.completed_at < self.dt_from) or (self.dt_to and t.completed_at > self.dt_to))


Ctx.completed_in_window = _completed_in_window


def _involved(c: Ctx, t: m.Task) -> bool:
    """Employee/team filter: the person (or team) handled any stage visit of the task; tasks with no stage history
    fall back to the task owner."""
    if c.allowed is None:
        return True
    vs = c.visits_by_task.get(t.id, [])
    if vs:
        return any(v.assignee_id in c.allowed for v in vs)
    return t.assignee_id in c.allowed


def _task_in_scope(c: Ctx, t: m.Task) -> bool:
    if not _involved(c, t):
        return False
    start = t.started_at or t.created_at
    if c.dt_to and start and start > c.dt_to:
        return False
    if c.dt_from and t.completed_at and t.completed_at < c.dt_from:   # lifetime must overlap the window
        return False
    return True


def visit_in_scope(c: Ctx, v: m.TaskStageHistory) -> bool:
    if c.allowed is not None and v.assignee_id not in c.allowed:
        return False
    if c.dt_from and v.entered_at < c.dt_from:
        return False
    if c.dt_to and v.entered_at > c.dt_to:
        return False
    return True


def scoped_visits(c: Ctx):
    for t in c.tasks:
        for v in c.visits_by_task.get(t.id, []):
            if visit_in_scope(c, v):
                yield t, v


def open_visit(c: Ctx, task_id: int):
    for v in reversed(c.visits_by_task.get(task_id, [])):
        if v.exited_at is None:
            return v
    return None


def attribute_logs(c: Ctx, task_id: int):
    """Assign each work log to the visit (same task and stage) whose work window contains the log date.
    Returns ({visit_id: hours}, unattributed_hours)."""
    vs = c.visits_by_task.get(task_id, [])
    out: dict = {}
    lost = 0.0
    for w in c.logs_by_task.get(task_id, []):
        cands = [v for v in vs if v.stage_id == w.stage_id and v.work_started_at is not None
                 and v.work_started_at.date() <= w.log_date <= (v.exited_at or c.now).date()]
        if cands:
            v = max(cands, key=lambda x: x.work_started_at)
            out[v.id] = out.get(v.id, 0.0) + w.hours
        else:
            lost += w.hours
    return out, lost


def composition(c: Ctx) -> dict:
    d = sum(1 for t in c.tasks if t.is_demo)
    return dict(demo_tasks=d, user_entered_tasks=len(c.tasks) - d,
                note="Demonstration records are synthetic; user-entered records are real entries in this system.")


def meta(c: Ctx, p: Optional[Params] = None) -> dict:
    return dict(as_of=c.now.isoformat(), min_sample=MIN_SAMPLE, units="hours (calendar time) unless stated",
                data_composition=composition(c),
                filters=dict(project_id=c.f.project_id, team_id=c.f.team_id, employee_id=c.f.employee_id,
                             date_from=c.f.date_from.isoformat() if c.f.date_from else None,
                             date_to=c.f.date_to.isoformat() if c.f.date_to else None),
                filter_semantics=[
                    "Project: tasks belonging to the project.",
                    "Employee/Team: tasks whose stage visits were handled by that employee/team (tasks with no stage "
                    "history fall back to the task owner). Stage statistics then include only the visits they handled.",
                    "Date range: visits that entered a stage in the range; cycle time and rework-rate denominator for tasks "
                    "completed in the range; rework records reported in the range; status snapshot for tasks whose lifetime overlaps the range "
                    "(status as of today).",
                    "Archived tasks and projects are excluded."],
                params=None if p is None else dict(blocked_days=p.blocked_days, handoff_hours=p.handoff_hours))


# --------------------------------------------------------------------------- overview
def overview(c: Ctx, p: Params) -> dict:
    stage_rows = {s.id: dict(stage_id=s.id, stage=s.name, sequence=s.sequence, is_active=s.is_active, waiting=0,
                             in_progress=0, blocked=0, visits_completed=0, visits_total=0) for s in c.stages}
    totals = dict(not_started=0, waiting=0, in_progress=0, blocked=0, completed=0, untracked=0)
    blocked_list = []
    for t in c.tasks:
        ov = open_visit(c, t.id)
        in_handler_scope = ov is not None and (c.allowed is None or ov.assignee_id in c.allowed)
        if t.status == "Completed":
            totals["completed"] += 1
        elif t.status == "Not Started":
            totals["not_started"] += 1
        elif ov is None:
            totals["untracked"] += 1               # open task but no open stage record: data gap, not guessed
            if t.status == "Blocked":
                totals["blocked"] += 1
        else:
            if t.status == "Blocked":
                state = "blocked"
            else:
                state = "waiting" if ov.work_started_at is None else "in_progress"
            totals[state] += 1
            if in_handler_scope and ov.stage_id in stage_rows:
                stage_rows[ov.stage_id][state] += 1
        if t.status == "Blocked":
            since = c.blocked_since.get(t.id)
            days = _r(_h(c.now - since) / 24.0) if since else None
            blocked_list.append(dict(task_id=t.id, title=t.title, project=c.projects[t.project_id].code,
                                     stage=c.stage_by_id[ov.stage_id].name if ov else None,
                                     assignee=c.emp[t.assignee_id].name if t.assignee_id in c.emp else None,
                                     blocked_since=since.isoformat() if since else None, blocked_days=days,
                                     over_threshold=bool(days is not None and days > p.blocked_days)))
    for t, v in scoped_visits(c):
        if v.stage_id in stage_rows:
            stage_rows[v.stage_id]["visits_total"] += 1
            if v.exited_at is not None:
                stage_rows[v.stage_id]["visits_completed"] += 1
    for r in stage_rows.values():
        r["in_stage"] = r["waiting"] + r["in_progress"] + r["blocked"]
    blocked_list.sort(key=lambda x: -(x["blocked_days"] or 0))
    return dict(meta=meta(c, p), tasks_in_scope=len(c.tasks), totals=totals,
                stages=[stage_rows[s.id] for s in c.stages], blocked_tasks=blocked_list[:50],
                definitions=dict(
                    waiting="Task has an open stage visit and work has not started (queued).",
                    in_progress="Open stage visit with work started and task status In Progress.",
                    blocked="Task status is Blocked.",
                    untracked="Open task with no open stage record (not counted in any stage).",
                    completed="Task status Completed; visits_completed counts stage passes recorded, not tasks."))


# --------------------------------------------------------------------------- durations
def _visit_metrics(c: Ctx):
    """Yield per-visit derived values for in-scope visits."""
    attributed: dict = {}
    lost = 0.0
    for t in c.tasks:
        a, l = attribute_logs(c, t.id)
        attributed.update(a); lost += l
    rows = []
    for t, v in scoped_visits(c):
        done = v.exited_at is not None
        wait = _h(v.work_started_at - v.entered_at) if v.work_started_at else None
        span = _h(v.exited_at - v.work_started_at) if (done and v.work_started_at) else None
        elapsed = _h(v.exited_at - v.entered_at) if done else None
        active = attributed.get(v.id)
        rows.append(dict(t=t, v=v, done=done, wait=wait, span=span, elapsed=elapsed, active=active))
    return rows, round(lost, 2)


def _metric(vals: list[float], missing: int) -> dict:
    s = stat(vals)
    s["zero_duration"] = sum(1 for x in vals if x == 0)
    s["missing"] = missing
    return s


def durations(c: Ctx, p: Params) -> dict:
    rows, lost = _visit_metrics(c)
    per_stage = []
    pooled_wait = []
    for s in c.stages:
        sv = [r for r in rows if r["v"].stage_id == s.id]
        done = [r for r in sv if r["done"]]
        waits = [r["wait"] for r in done if r["wait"] is not None]
        pooled_wait += waits
        open_ = [r for r in sv if not r["done"]]
        per_stage.append(dict(
            stage_id=s.id, stage=s.name, sequence=s.sequence,
            visits_total=len(sv), visits_completed=len(done), visits_open=len(open_),
            waiting=_metric(waits, sum(1 for r in done if r["wait"] is None)),
            working_span=_metric([r["span"] for r in done if r["span"] is not None], sum(1 for r in done if r["span"] is None)),
            elapsed=_metric([r["elapsed"] for r in done], 0),
            active=_metric([r["active"] for r in done if r["active"] is not None], sum(1 for r in done if r["active"] is None)),
            waiting_share_of_elapsed_pct=_r(sum(waits) / sum(r["elapsed"] for r in done if r["wait"] is not None) * 100)
            if waits and sum(r["elapsed"] for r in done if r["wait"] is not None) > 0 else None,
            open_waiting=sum(1 for r in open_ if r["v"].work_started_at is None),
            open_working=sum(1 for r in open_ if r["v"].work_started_at is not None)))
    # cycle time
    cyc, invalid, missing = [], 0, 0
    breakdown, excluded = [], 0
    partial_history = 0
    for t in c.tasks:
        if t.status != "Completed":
            continue
        if c.dt_from and (t.completed_at is None or t.completed_at < c.dt_from):
            continue
        if c.dt_to and (t.completed_at is None or t.completed_at > c.dt_to):
            continue
        if t.started_at is None or t.completed_at is None:
            missing += 1
            continue
        if t.completed_at < t.started_at:
            invalid += 1
            continue
        ch = _h(t.completed_at - t.started_at)
        cyc.append(ch)
        vs = c.visits_by_task.get(t.id, [])
        covers_all = {s.id for s in c.stages if s.is_active} <= {v.stage_id for v in vs}
        if not covers_all:
            partial_history += 1
        a, _ = attribute_logs(c, t.id)
        # the waiting/active breakdown needs every stage recorded, every visit closed with a work start and work logs;
        # otherwise waiting would be understated against the full cycle time
        complete = covers_all and bool(vs) and all(v.exited_at and v.work_started_at and v.id in a for v in vs)
        if complete and ch > 0:
            wt = sum(_h(v.work_started_at - v.entered_at) for v in vs)
            ac = sum(a[v.id] for v in vs)
            breakdown.append(dict(cycle=ch, waiting=wt, active=ac, share=wt / ch * 100))
        else:
            excluded += 1
    bd = dict(n=len(breakdown), sufficient=len(breakdown) >= MIN_SAMPLE,
              mean_waiting_hours=_r(mean(b["waiting"] for b in breakdown)) if len(breakdown) >= MIN_SAMPLE else None,
              mean_active_hours=_r(mean(b["active"] for b in breakdown)) if len(breakdown) >= MIN_SAMPLE else None,
              mean_waiting_share_pct=_r(mean(b["share"] for b in breakdown)) if len(breakdown) >= MIN_SAMPLE else None,
              excluded_incomplete_history=excluded)
    all_done = [r for r in rows if r["done"]]
    open_w = [r for r in rows if not r["done"] and r["v"].work_started_at is None]
    return dict(meta=meta(c, p), stages=per_stage,
                all_stages_waiting=stat(pooled_wait),
                cycle_time=dict(stat(cyc), completed_missing_timestamps=missing, invalid_sequence=invalid,
                                partial_stage_history=partial_history,
                                mean_days=_r(mean(cyc) / 24, 2) if len(cyc) >= MIN_SAMPLE else None,
                                median_days=_r(median(cyc) / 24, 2) if len(cyc) >= MIN_SAMPLE else None),
                cycle_breakdown=bd,
                data_quality=dict(
                    visits_in_scope=len(rows), completed_visits=len(all_done),
                    completed_visits_missing_work_start=sum(1 for r in all_done if r["wait"] is None),
                    completed_visits_without_work_logs=sum(1 for r in all_done if r["active"] is None),
                    zero_length_waits=sum(1 for r in all_done if r["wait"] == 0),
                    open_visits_waiting=len(open_w), unattributed_log_hours=lost),
                definitions=dict(
                    waiting="work_started_at - entered_at, completed visits only.",
                    active="Sum of work-log hours attributed to the visit by task, stage and date: effort hours, not calendar time.",
                    working_span="exited_at - work_started_at (calendar time; includes idle time).",
                    cycle="completed_at - started_at for Completed tasks with both timestamps.",
                    missing_vs_zero="Missing = timestamp not recorded (excluded, counted). Zero = recorded and equal (included).",
                    limitation="Waiting and working span are calendar hours (nights/weekends included); active is effort hours, "
                               "so the two are not directly comparable as a ratio."))


# --------------------------------------------------------------------------- handoffs / rework helpers
def team_of(c: Ctx, emp_id):
    e = c.emp.get(emp_id) if emp_id else None
    return e.team_id if e else None


def handoffs(c: Ctx, p: Params):
    """A handoff = consecutive visits of one task handled by employees of different teams."""
    out = []
    unknown = 0
    for t in c.tasks:
        vs = c.visits_by_task.get(t.id, [])
        for a, b in zip(vs, vs[1:]):
            if not visit_in_scope(c, b):
                continue
            ta, tb = team_of(c, a.assignee_id), team_of(c, b.assignee_id)
            if ta is None or tb is None:
                unknown += 1
                continue
            if ta == tb:
                continue
            wait = _h(b.work_started_at - b.entered_at) if b.work_started_at else None
            ongoing = None
            if wait is None and b.exited_at is None:
                ongoing = _h(c.now - b.entered_at)
            eff = wait if wait is not None else ongoing
            out.append(dict(task_id=t.id, title=t.title, to_stage_id=b.stage_id, from_stage_id=a.stage_id,
                            from_team=c.team_names.get(ta), to_team=c.team_names.get(tb), wait_hours=_r(wait),
                            ongoing_wait_hours=_r(ongoing), is_rework_return=bool(b.is_rework),
                            delayed=bool(eff is not None and eff > p.handoff_hours)))
    return out, unknown


def scoped_rework(c: Ctx):
    out = []
    for r in c.rework_all:
        if r.task_id not in c.base_by_id:        # rework is filtered by its own reported date, not by task lifetime
            continue
        if c.dt_from and r.reported_at < c.dt_from:
            continue
        if c.dt_to and r.reported_at > c.dt_to:
            continue
        out.append(r)
    return out


# --------------------------------------------------------------------------- bottlenecks
def bottlenecks(c: Ctx, p: Params) -> dict:
    dur = durations(c, p)
    ov = overview(c, p)
    hos, unknown_team = handoffs(c, p)
    rw = scoped_rework(c)
    pooled = dur["all_stages_waiting"]
    pooled_median = pooled["median"]
    ov_by = {r["stage_id"]: r for r in ov["stages"]}
    du_by = {r["stage_id"]: r for r in dur["stages"]}
    total_wip = sum(r["in_stage"] for r in ov["stages"])
    rows = []
    for s in c.stages:
        o, d = ov_by[s.id], du_by[s.id]
        wip = o["in_stage"]
        wmed = d["waiting"]["median"]
        ratio = _r(wmed / pooled_median, 2) if (wmed is not None and pooled_median) else None
        blocked_here = [b for b in ov["blocked_tasks"] if b["stage"] == s.name]
        over = [b for b in blocked_here if b["over_threshold"]]
        waiting_ages = [_h(c.now - v.entered_at) for t in c.tasks for v in [open_visit(c, t.id)]
                        if v is not None and v.stage_id == s.id and v.work_started_at is None and t.status != "Blocked"
                        and (c.allowed is None or v.assignee_id in c.allowed)]
        sh = [h for h in hos if h["to_stage_id"] == s.id]
        delayed = [h for h in sh if h["delayed"]]
        rw_here = [r for r in rw if r.from_stage_id == s.id]
        share = (wip / total_wip) if total_wip else None
        reasons = []
        if d["waiting"]["sufficient"] and ratio is not None and ratio >= WAIT_RATIO_FLAG:
            reasons.append(dict(kind="high_waiting", text=(
                f"Median waiting time is {wmed} h, {ratio}x the all-stage median of {pooled_median} h "
                f"(n={d['waiting']['n']} completed visits).")))
        if wip >= WIP_MIN and share is not None and share >= WIP_SHARE_FLAG:
            reasons.append(dict(kind="accumulation", text=(
                f"{wip} of {total_wip} open stage records ({round(share * 100)}%) are in this stage "
                f"({o['waiting']} waiting, {o['in_progress']} in progress, {o['blocked']} blocked).")))
        if over:
            reasons.append(dict(kind="blocked", text=(
                f"{len(over)} task(s) blocked longer than {p.blocked_days:g} days (longest "
                f"{max(b['blocked_days'] for b in over)} days).")))
        if len(delayed) >= HANDOFF_MIN and sh and len(delayed) / len(sh) >= HANDOFF_SHARE_FLAG:
            reasons.append(dict(kind="delayed_handoffs", text=(
                f"{len(delayed)} of {len(sh)} cross-team handoffs into this stage waited more than {p.handoff_hours:g} h "
                f"before work started.")))
        if len(rw_here) >= RECURRING_MIN:
            reasons.append(dict(kind="recurring_rework", text=(
                f"{len(rw_here)} rework records were raised from this stage (recurring: {RECURRING_MIN} or more).")))
        rows.append(dict(
            stage_id=s.id, stage=s.name, sequence=s.sequence,
            indicators=dict(
                median_wait_hours=wmed, mean_wait_hours=d["waiting"]["mean"], wait_n=d["waiting"]["n"],
                wait_ratio_to_all_stage_median=ratio, wip=wip, wip_share_pct=_r(share * 100) if share is not None else None,
                waiting_now=o["waiting"], in_progress_now=o["in_progress"], blocked_now=o["blocked"],
                oldest_waiting_hours=_r(max(waiting_ages)) if waiting_ages else None,
                blocked_over_threshold=len(over), longest_blocked_days=max((b["blocked_days"] or 0) for b in blocked_here) if blocked_here else None,
                handoffs_in=len(sh), delayed_handoffs=len(delayed), rework_raised=len(rw_here)),
            reasons=reasons, flagged=bool(reasons),
            data_note=None if (d["waiting"]["sufficient"] or d["visits_total"] == 0) else
            f"Waiting-time comparison skipped: only {d['waiting']['n']} completed visit(s) (minimum {MIN_SAMPLE}).",
            _raw=dict(waiting=wmed or 0.0, accumulation=wip, blocked=o["blocked"], handoffs=len(delayed), rework=len(rw_here))))
    maxima = {k: max((r["_raw"][k] for r in rows), default=0) for k in WEIGHTS}
    for r in rows:
        br = {k: round(WEIGHTS[k] * (r["_raw"][k] / maxima[k] if maxima[k] else 0.0), 3) for k in WEIGHTS}
        r["score"] = round(sum(br.values()), 3)
        r["score_breakdown"] = br
        del r["_raw"]
    ranking = sorted(rows, key=lambda r: (-r["score"], r["sequence"]))
    for i, r in enumerate(ranking, 1):
        r["rank"] = i
    return dict(
        meta=meta(c, p), ranking=ranking, flagged_stages=[r["stage"] for r in ranking if r["flagged"]],
        blocked_tasks=ov["blocked_tasks"],
        delayed_handoffs=[dict(h, from_stage=c.stage_by_id[h["from_stage_id"]].name, to_stage=c.stage_by_id[h["to_stage_id"]].name)
                          for h in hos if h["delayed"]][:25],
        handoff_summary=dict(total=len(hos), delayed=sum(1 for h in hos if h["delayed"]),
                             rework_returns=sum(1 for h in hos if h["is_rework_return"]), unknown_team=unknown_team),
        method=dict(
            weights=WEIGHTS,
            thresholds=dict(wait_ratio=WAIT_RATIO_FLAG, wip_min=WIP_MIN, wip_share=WIP_SHARE_FLAG, blocked_days=p.blocked_days,
                            handoff_hours=p.handoff_hours, handoff_min=HANDOFF_MIN, handoff_share=HANDOFF_SHARE_FLAG,
                            recurring_rework=RECURRING_MIN, min_sample=MIN_SAMPLE),
            explanation=("Each indicator is scaled 0-1 against the largest value across stages and combined with the weights "
                         "above. The score ranks stages relative to each other. It is a transparent heuristic, not a "
                         "statistical test; a stage is only flagged when a stated threshold is crossed, and every flag lists "
                         "its evidence.")))


# --------------------------------------------------------------------------- rework
def rework(c: Ctx, p: Params) -> dict:
    rw = scoped_rework(c)
    completed = [t for t in c.base_tasks if t.status == "Completed" and c.completed_in_window(t)]
    with_rw_ids = {r.task_id for r in rw}
    num = sum(1 for t in completed if t.id in with_rw_ids)
    rate = _r(num / len(completed) * 100) if completed else None
    by_task: dict = {}
    for r in rw:
        by_task.setdefault(r.task_id, []).append(r)
    tmap = c.base_by_id
    by_project = []
    for pid in sorted({tmap[i].project_id for i in by_task}):
        recs = [r for r in rw if tmap[r.task_id].project_id == pid]
        comp = [t for t in completed if t.project_id == pid]
        by_project.append(dict(project_id=pid, code=c.projects[pid].code, name=c.projects[pid].name, records=len(recs),
                               tasks_with_rework=len({r.task_id for r in recs}), completed_tasks=len(comp),
                               rate_pct=_r(len({r.task_id for r in recs if tmap[r.task_id].status == 'Completed'}) / len(comp) * 100) if comp else None,
                               rework_hours=_r(sum(r.rework_hours for r in recs))))
    by_task_rows = sorted([dict(task_id=i, title=tmap[i].title, project=c.projects[tmap[i].project_id].code, records=len(rs),
                                rework_hours=_r(sum(r.rework_hours for r in rs)), reasons=sorted({r.reason_category for r in rs}),
                                repeated=len(rs) >= RECURRING_MIN) for i, rs in by_task.items()],
                          key=lambda x: (-x["records"], -x["rework_hours"]))
    # per stage: where rework was raised (from) and sent back to (to)
    done_visits = {}
    for t, v in scoped_visits(c):
        if v.exited_at is not None and not v.is_rework:
            done_visits[v.stage_id] = done_visits.get(v.stage_id, 0) + 1
    by_stage = []
    for s in c.stages:
        raised = [r for r in rw if r.from_stage_id == s.id]
        back = [r for r in rw if r.to_stage_id == s.id]
        by_stage.append(dict(stage_id=s.id, stage=s.name, raised=len(raised), returned_to=len(back),
                             rework_hours_returned_to=_r(sum(r.rework_hours for r in back)),
                             completed_visits=done_visits.get(s.id, 0),
                             raised_per_100_completed_visits=_r(len(raised) / done_visits[s.id] * 100) if done_visits.get(s.id) else None,
                             recurring=len(raised) >= RECURRING_MIN))
    reasons: dict = {}
    for r in rw:
        reasons[r.reason_category] = reasons.get(r.reason_category, 0) + 1
    ordered = sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))
    total = len(rw)
    cum, pareto_rows = 0, []
    for name, cnt in ordered:
        before = cum
        cum += cnt
        pareto_rows.append(dict(reason=name, count=cnt, share_pct=_r(cnt / total * 100), cumulative_pct=_r(cum / total * 100),
                                vital_few=bool(before / total * 100 < PARETO_CUTOFF)))
    supported = total >= PARETO_MIN_RECORDS and len(ordered) >= PARETO_MIN_CATEGORIES
    why = None if supported else (f"Not enough data for a Pareto chart: {total} rework record(s) in {len(ordered)} categor"
                                  f"{'y' if len(ordered) == 1 else 'ies'} (need at least {PARETO_MIN_RECORDS} records in "
                                  f"{PARETO_MIN_CATEGORIES} or more categories).")
    resolved = [_h(r.resolved_at - r.reported_at) for r in rw if r.resolved_at and r.resolved_at >= r.reported_at]
    return dict(
        meta=meta(c, p),
        totals=dict(records=total, tasks_with_rework=len(with_rw_ids), completed_tasks=len(completed),
                    completed_tasks_with_rework=num, rework_rate_pct=rate,
                    rework_hours_total=_r(sum(r.rework_hours for r in rw)),
                    rework_hours=stat([r.rework_hours for r in rw]),
                    resolution_hours=dict(stat(resolved), unresolved=sum(1 for r in rw if r.resolved_at is None))),
        by_project=sorted(by_project, key=lambda x: -x["records"]), by_task=by_task_rows[:50], by_stage=by_stage,
        recurring_stages=[s["stage"] for s in by_stage if s["recurring"]],
        repeated_tasks=[t["task_id"] for t in by_task_rows if t["repeated"]],
        pareto=dict(supported=supported, unsupported_reason=why, rows=pareto_rows if supported else [],
                    cutoff_pct=PARETO_CUTOFF),
        definitions=dict(
            rate="Rework rate % = completed tasks with at least one rework record / completed tasks (same filters; with a date "
                 "range, tasks completed in the range and rework reported in the range). Null when there are no completed tasks.",
            raised="Stage where the problem was found (from_stage); returned_to is the stage sent back to.",
            recurring=f"A stage with {RECURRING_MIN} or more rework records raised; a task with {RECURRING_MIN} or more records."))


# --------------------------------------------------------------------------- flow
def flow(c: Ctx, p: Params) -> dict:
    seq = {s.id: s.sequence for s in c.stages}
    links: dict = {}
    entries = {s.id: 0 for s in c.stages}
    for t in c.tasks:
        vs = c.visits_by_task.get(t.id, [])
        for v in vs:
            if visit_in_scope(c, v):
                entries[v.stage_id] = entries.get(v.stage_id, 0) + 1
        for a, b in zip(vs, vs[1:]):
            if not visit_in_scope(c, b):
                continue
            back = b.is_rework or seq[b.stage_id] < seq[a.stage_id]
            k = (a.stage_id, b.stage_id, "rework" if back else "forward")
            links[k] = links.get(k, 0) + 1
    started = sum(1 for t in c.tasks if t.started_at)
    completed = sum(1 for t in c.tasks if t.status == "Completed")
    return dict(
        meta=meta(c, p),
        nodes=[dict(stage_id=s.id, stage=s.name, sequence=s.sequence, visits=entries[s.id]) for s in c.stages],
        links=[dict(from_stage_id=a, to_stage_id=b, from_stage=c.stage_by_id[a].name, to_stage=c.stage_by_id[b].name,
                    kind=k, count=n) for (a, b, k), n in sorted(links.items(), key=lambda kv: (seq[kv[0][0]], seq[kv[0][1]], kv[0][2]))],
        started_tasks=started, completed_tasks=completed,
        definition="Each link counts consecutive stage visits of the same task. 'rework' = a return to an earlier stage or a "
                   "visit flagged as rework; 'forward' = any other move.")


# --------------------------------------------------------------------------- framework (Lean + DMAIC)
def framework(db: Session, c: Ctx, p: Params) -> dict:
    ov, du, bn, rw, fl = overview(c, p), durations(c, p), bottlenecks(c, p), rework(c, p), flow(c, p)
    cyc, pooled, bd = du["cycle_time"], du["all_stages_waiting"], du["cycle_breakdown"]
    top = next((r for r in bn["ranking"] if r["flagged"]), None)
    hs = bn["handoff_summary"]
    completed_n = rw["totals"]["completed_tasks"]
    total_wip = sum(s["in_stage"] for s in ov["stages"])
    overdue = sum(1 for t in c.tasks if t.status != "Completed" and t.due_date and t.due_date < c.now.date())
    blocked_over = sum(1 for b in ov["blocked_tasks"] if b["over_threshold"])
    sig = lambda cond, ok: "signal" if cond else ("no signal" if ok else "insufficient data")
    lean = [
        dict(waste="Waiting", metric="Median waiting time per stage visit (all stages)", value=pooled["median"], unit="h",
             status=sig(any(r["kind"] == "high_waiting" for b in bn["ranking"] for r in b["reasons"]), pooled["sufficient"]),
             evidence=(f"Longest median wait: {max((s['waiting']['median'] for s in du['stages'] if s['waiting']['median'] is not None), default=None)} h; "
                       f"waiting is {bd['mean_waiting_share_pct']}% of cycle time on average" if bd["sufficient"] else
                       "Not enough completed tasks with full stage history to express waiting as a share of cycle time.")),
        dict(waste="Unnecessary handoffs", metric="Cross-team handoffs / delayed handoffs", value=hs["total"], unit="handoffs",
             status=sig(hs["delayed"] > 0, hs["total"] > 0),
             evidence=f"{hs['delayed']} of {hs['total']} handoffs waited over {p.handoff_hours:g} h; {hs['rework_returns']} were returns for rework."),
        dict(waste="Rework", metric="Rework rate (completed tasks with rework)", value=rw["totals"]["rework_rate_pct"], unit="%",
             status=sig((rw["totals"]["rework_rate_pct"] or 0) > 0, completed_n > 0),
             evidence=f"{rw['totals']['completed_tasks_with_rework']} of {completed_n} completed tasks; {rw['totals']['rework_hours_total']} rework hours recorded."),
        dict(waste="Process delays", metric="Open tasks past due date / blocked beyond threshold", value=overdue, unit="tasks",
             status=sig(overdue > 0 or blocked_over > 0, len(c.tasks) > 0),
             evidence=f"{overdue} open task(s) are past their due date; {blocked_over} blocked longer than {p.blocked_days:g} days."),
        dict(waste="Work accumulation", metric="Open stage records (work in progress)", value=total_wip, unit="records",
             status=sig(any(r["kind"] == "accumulation" for b in bn["ranking"] for r in b["reasons"]), total_wip > 0),
             evidence="; ".join(f"{s['stage']}: {s['in_stage']}" for s in ov["stages"]) or "No open work."),
    ]
    # root-cause evidence for the top flagged stage. Stage handlers come from the stage visits themselves; the planned
    # utilisation figure (Milestone 2) is based on task OWNERS, so it understates people who only handle a stage.
    cause = None
    if top:
        sid = top["stage_id"]
        teams: dict = {}
        handlers: set = set()
        for t, v in scoped_visits(c):
            tm = team_of(c, v.assignee_id)
            if v.stage_id == sid and tm is not None:
                teams[tm] = teams.get(tm, 0) + 1
                handlers.add(v.assignee_id)
        if teams:
            tid = max(teams, key=teams.get)
            wl = compute_workload(db, weeks=4, team_id=tid)
            tr = next((x for x in wl["teams"] if x["team_id"] == tid), None)
            wip = top["indicators"]["wip"]
            cause = dict(stage=top["stage"], team=c.team_names.get(tid), distinct_handlers=len(handlers),
                         open_records=wip, open_records_per_handler=_r(wip / len(handlers), 1) if handlers else None,
                         team_planned_utilisation_pct=tr["utilisation_pct"] if tr else None,
                         caveat="Planned utilisation counts only tasks OWNED by team members. People who handle a stage without "
                                "owning the task are not counted, so a low figure does not show spare capacity. Verify capacity "
                                "with the team before drawing conclusions.")
    improve = []
    for r in bn["ranking"]:
        for rs in r["reasons"]:
            if rs["kind"] == "high_waiting":
                improve.append(dict(area=r["stage"], opportunity=f"Review capacity and queue policy for {r['stage']} (for example a work-in-progress limit or "
                                    "scheduled intake) and check whether the responsible team is over-allocated.", trigger=rs["text"]))
            if rs["kind"] == "accumulation":
                improve.append(dict(area=r["stage"], opportunity=f"Examine why work accumulates in {r['stage']}: arrival rate versus completion rate "
                                    "and the availability of the people assigned.", trigger=rs["text"]))
            if rs["kind"] == "blocked":
                improve.append(dict(area=r["stage"], opportunity="Agree an escalation rule for tasks blocked beyond the threshold and record the blocking reason.", trigger=rs["text"]))
            if rs["kind"] == "delayed_handoffs":
                improve.append(dict(area=r["stage"], opportunity=f"Review the handoff into {r['stage']} (notification, agreed hand-over time, readiness criteria).", trigger=rs["text"]))
            if rs["kind"] == "recurring_rework":
                improve.append(dict(area=r["stage"], opportunity=f"Investigate recurring rework raised from {r['stage']} with the recorded reason categories.", trigger=rs["text"]))
    if rw["pareto"]["supported"] and rw["pareto"]["rows"]:
        t0 = rw["pareto"]["rows"][0]
        improve.append(dict(area="Rework", opportunity=f"Focus root-cause work on '{t0['reason']}' (largest recorded rework category, {t0['share_pct']}% of records).",
                            trigger=f"{t0['count']} of {rw['totals']['records']} rework records."))
    for i in improve:
        i["status"] = "Hypothesis: not implemented, not measured, not validated"
    ctrl = [
        dict(metric="Median waiting time per stage", baseline=pooled["median"], unit="h", watch=f"Stage median >= {WAIT_RATIO_FLAG}x all-stage median"),
        dict(metric="Open stage records per stage (WIP)", baseline=total_wip, unit="records", watch=f"Stage holds >= {WIP_MIN} records and >= {int(WIP_SHARE_FLAG * 100)}% of all"),
        dict(metric="Blocked tasks beyond threshold", baseline=blocked_over, unit="tasks", watch=f"Any task blocked > {p.blocked_days:g} days"),
        dict(metric="Delayed cross-team handoffs", baseline=hs["delayed"], unit="handoffs", watch=f"Handoff wait > {p.handoff_hours:g} h"),
        dict(metric="Rework rate", baseline=rw["totals"]["rework_rate_pct"], unit="%", watch="Any increase versus the baseline"),
        dict(metric="Median cycle time", baseline=cyc["median_days"], unit="days", watch="Increase versus the baseline"),
    ]
    return dict(
        meta=meta(c, p), lean=lean,
        dmaic=dict(
            define=dict(process="Task delivery workflow: " + " -> ".join(s.name for s in c.stages),
                        scope=f"{len(c.tasks)} non-archived task(s) in the current filter; {fl['nodes'] and sum(n['visits'] for n in fl['nodes'])} stage visits.",
                        data_basis=composition(c),
                        problem_statement="Identify where work waits, accumulates, is handed off or sent back, using recorded timestamps only."),
            measure=dict(metrics=[
                dict(metric="Cycle time (median)", value=cyc["median_days"], unit="days", n=cyc["n"], sufficient=cyc["sufficient"], formula="completed_at - started_at"),
                dict(metric="Waiting time (median, all stages)", value=pooled["median"], unit="h", n=pooled["n"], sufficient=pooled["sufficient"], formula="work_started_at - entered_at"),
                dict(metric="Waiting share of cycle time (mean)", value=bd["mean_waiting_share_pct"], unit="%", n=bd["n"], sufficient=bd["sufficient"], formula="sum(waiting) / cycle time"),
                dict(metric="Rework rate", value=rw["totals"]["rework_rate_pct"], unit="%", n=completed_n, sufficient=completed_n > 0, formula="completed tasks with rework / completed tasks"),
                dict(metric="Open stage records (WIP)", value=total_wip, unit="records", n=total_wip, sufficient=True, formula="open task_stage_history rows"),
            ], data_quality=du["data_quality"]),
            analyse=dict(flagged_stages=bn["flagged_stages"],
                         top_bottleneck=None if not top else dict(stage=top["stage"], score=top["score"], reasons=top["reasons"]),
                         root_cause_evidence=cause,
                         rework_pareto=rw["pareto"]["rows"][:3] if rw["pareto"]["supported"] else None,
                         note="Root causes are hypotheses to verify: this analysis shows where and how much, not why."),
            improve=dict(opportunities=improve,
                         note="Opportunities are suggestions derived from the measured signals. No improvement has been implemented, "
                              "measured or validated."),
            control=dict(monitor=ctrl,
                         note="Only a baseline is established. Control charts and sustained-improvement claims need repeated "
                              "measurements over time.")),
        six_sigma_statement="No Six Sigma improvement is claimed. Demonstrating one needs before/after data after an implemented change.")


# --------------------------------------------------------------------------- filter options
def filter_options(db: Session) -> dict:
    return dict(
        projects=[dict(id=p.id, code=p.code, name=p.name) for p in db.query(m.Project).filter(m.Project.is_archived.is_(False)).order_by(m.Project.code)],
        teams=[dict(id=t.id, name=t.name) for t in db.query(m.Team).order_by(m.Team.name)],
        employees=[dict(id=e.id, name=e.name, team_id=e.team_id, is_active=e.is_active) for e in db.query(m.Employee).order_by(m.Employee.name)],
        stages=[dict(id=s.id, name=s.name, sequence=s.sequence, is_active=s.is_active) for s in db.query(m.WorkflowStage).order_by(m.WorkflowStage.sequence)])
