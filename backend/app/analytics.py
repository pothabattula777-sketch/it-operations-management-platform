"""Operational analytics (Milestone 4): trends, KPI cards, capacity and comparisons.

Everything is derived from existing timestamps; nothing is estimated. Reuses Milestone 3 (`process.py`: scoping, visit metrics,
rework), Milestone 2 (`workload.py`: planned utilisation) and the shared KPI definitions in `kpis.py`.

Trend reconstruction (what the data really supports):
  created / completed     tasks.created_at / tasks.completed_at falling in the period
  on-time rate            kpis.on_time_split() over tasks completed in the period
  cycle / waiting time    tasks completed in the period / completed stage visits that entered a stage in the period
  rework                  rework_records.reported_at in the period
  backlog / overdue       open at the end of the period = created_at <= end and (completed_at is NULL or > end)
  blocked                 latest task_status_history row at or before the end of the period is 'Blocked' (and the task is open)
  logged effort vs capacity  work_logs hours / capacity_records hours for the weeks that HAVE capacity records
Not reconstructable (so never shown): past task owners (reassignment overwrites tasks.assignee_id), archive dates, capacity
before the first capacity record. A period before the first task was created is reported as missing, not as zero.
A point built from fewer than MIN_SAMPLE observations is flagged `low_sample`.
"""
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from statistics import median
from typing import Optional

from sqlalchemy.orm import Session

from . import models as m
from . import process as P
from .kpis import is_overdue, on_time_split
from .workload import compute_workload, live_task_filters, remaining

MIN_SAMPLE = P.MIN_SAMPLE
MAX_BUCKETS = {"week": 104, "month": 60}


class AnalyticsError(ValueError):
    pass


@dataclass
class AFilters:
    project_id: Optional[int] = None
    team_id: Optional[int] = None
    employee_id: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    granularity: str = "week"
    weeks: int = 4           # planning window for the current planned-utilisation snapshot


def _r(x, n=1):
    return None if x is None else round(x, n)


def mval(vals: list[float], nd: int = 1) -> dict:
    n = len(vals)
    return dict(value=_r(median(vals), nd) if n else None, n=n, low_sample=0 < n < MIN_SAMPLE)


def rate(num: int, den: int) -> dict:
    return dict(value=_r(num / den * 100) if den else None, n=den, numerator=num, low_sample=0 < den < MIN_SAMPLE)


def _bucket_start(d: date, gran: str) -> date:
    return d - timedelta(days=d.weekday()) if gran == "week" else d.replace(day=1)


def _next_start(d: date, gran: str) -> date:
    if gran == "week":
        return d + timedelta(days=7)
    return date(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1, 1)


def _label(d: date, gran: str) -> str:
    return d.isoformat() if gran == "week" else d.strftime("%Y-%m")


def _dt(d: date) -> datetime:
    return datetime.combine(d, time.min)


def make_buckets(date_from: date, date_to: date, gran: str, now: datetime) -> list[dict]:
    out, cur = [], _bucket_start(date_from, gran)
    lo_limit, hi_limit = _dt(date_from), _dt(date_to + timedelta(days=1))
    while cur <= date_to:
        nxt = _next_start(cur, gran)
        lo, hi = max(_dt(cur), lo_limit), min(_dt(nxt), hi_limit)
        snap = min(hi - timedelta(seconds=1), now)
        out.append(dict(label=_label(cur, gran), start=cur, end=nxt - timedelta(days=1), lo=lo, hi=hi,
                        partial=lo > _dt(cur) or hi < _dt(nxt), snap=snap, current=snap >= now))
        if len(out) > MAX_BUCKETS[gran]:
            raise AnalyticsError(f"The date range gives more than {MAX_BUCKETS[gran]} {gran}ly periods. "
                                 f"Shorten the range or use {'monthly' if gran == 'week' else 'a shorter range'}.")
        cur = nxt
    return out


class State:
    """Pre-loaded data for one analytics request."""


def load(db: Session, f: AFilters, now: Optional[datetime] = None) -> State:
    if f.granularity not in MAX_BUCKETS:
        raise AnalyticsError("granularity must be 'week' or 'month'")
    s = State()
    s.f, s.now = f, (now or datetime.now()).replace(microsecond=0)
    s.c = P.build_context(db, P.Filters(f.project_id, f.team_id, f.employee_id, None, None), s.now)
    s.tasks = [t for t in s.c.base_tasks if t.created_at is not None]
    s.data_start = min((t.created_at for t in s.tasks), default=None)
    date_to = f.date_to or s.now.date()
    date_from = f.date_from or (s.data_start.date() if s.data_start else date_to)
    if date_from > date_to:
        raise AnalyticsError("date_from must be on or before date_to")
    s.date_from, s.date_to = date_from, date_to
    s.w_lo, s.w_hi = _dt(date_from), _dt(date_to + timedelta(days=1))
    s.as_of = min(s.w_hi - timedelta(seconds=1), s.now)
    s.as_of_current = s.as_of >= s.now
    s.buckets = make_buckets(date_from, date_to, f.granularity, s.now)
    ids = [t.id for t in s.tasks] or [0]
    s.hist: dict = {}
    for h in db.query(m.TaskStatusHistory).filter(m.TaskStatusHistory.task_id.in_(ids)).order_by(m.TaskStatusHistory.changed_at, m.TaskStatusHistory.id):
        s.hist.setdefault(h.task_id, []).append((h.changed_at, h.to_status))
    s.rework = P.scoped_rework(s.c)
    s.rework_task_ids = {r.task_id for r in s.rework}
    s.visit_rows, _ = P._visit_metrics(s.c)
    return s


# ------------------------------------------------------------------ point-in-time (stock) helpers
def open_at(t: m.Task, T: datetime, current: bool) -> bool:
    if current:
        return t.status != "Completed"
    return t.created_at <= T and (t.completed_at is None or t.completed_at > T)


def blocked_at(s: State, t: m.Task, T: datetime, current: bool) -> bool:
    if current:
        return t.status == "Blocked"
    if not open_at(t, T, False):
        return False
    h = s.hist.get(t.id, [])
    i = bisect_right([x[0] for x in h], T)
    return i > 0 and h[i - 1][1] == "Blocked"


def overdue_at(t: m.Task, T: datetime, current: bool) -> bool:
    if current:
        return is_overdue(t, T.date())
    return open_at(t, T, False) and t.due_date is not None and t.due_date < T.date()


def stock(s: State, tasks, T: datetime, current: bool) -> dict:
    return dict(backlog=sum(1 for t in tasks if open_at(t, T, current)),
                overdue=sum(1 for t in tasks if overdue_at(t, T, current)),
                blocked=sum(1 for t in tasks if blocked_at(s, t, T, current)))


def _in(ts: Optional[datetime], lo: datetime, hi: datetime) -> bool:
    return ts is not None and lo <= ts < hi


def cycle_hours(t: m.Task) -> Optional[float]:
    if t.status != "Completed" or t.started_at is None or t.completed_at is None or t.completed_at < t.started_at:
        return None
    return (t.completed_at - t.started_at).total_seconds() / 3600.0


# ------------------------------------------------------------------ trend buckets
def trends(s: State) -> list[dict]:
    out = []
    for b in s.buckets:
        lo, hi = b["lo"], b["hi"]
        done = [t for t in s.tasks if _in(t.completed_at, lo, hi) and t.status == "Completed"]
        created = [t for t in s.tasks if _in(t.created_at, lo, hi)]
        ot, elig, _ = on_time_split(done)
        cyc = [cycle_hours(t) / 24 for t in done if cycle_hours(t) is not None]
        waits = [r["wait"] for r in s.visit_rows if r["done"] and r["wait"] is not None and _in(r["v"].entered_at, lo, hi)]
        rw = [r for r in s.rework if _in(r.reported_at, lo, hi)]
        before = s.data_start is None or b["snap"] < s.data_start        # nothing existed yet: unknown, not zero
        st = {k: None for k in ("backlog", "overdue", "blocked")} if before else stock(s, s.tasks, b["snap"], b["current"])
        out.append(dict(
            period=b["label"], start=b["start"].isoformat(), end=b["end"].isoformat(), partial=b["partial"],
            has_records=not before, created=len(created), completed=len(done),
            on_time=rate(ot, elig), cycle_days=mval(cyc, 2), wait_hours=mval(waits, 1),
            rework_records=len(rw), rework_hours=_r(sum(r.rework_hours for r in rw)), rework_tasks=len({r.task_id for r in rw}),
            rework_rate=rate(sum(1 for t in done if t.id in s.rework_task_ids), len(done)),
            **st))
    return out


def project_trends(s: State) -> list[dict]:
    by: dict = {}
    for t in s.tasks:
        by.setdefault(t.project_id, []).append(t)
    rows = []
    for pid, ts in sorted(by.items(), key=lambda kv: -len(kv[1]))[:8]:
        p = s.c.projects[pid]
        pts = []
        for b in s.buckets:
            T = b["snap"]
            created = sum(1 for t in ts if t.created_at <= T)
            done = sum(1 for t in ts if t.completed_at is not None and t.completed_at <= T and t.status == "Completed")
            pts.append(dict(period=b["label"], created=created, completed=done,
                            progress_pct=_r(done / created * 100) if created else None))
        rows.append(dict(project_id=pid, code=p.code, name=p.name, points=pts))
    return rows


# ------------------------------------------------------------------ KPI cards
def kpi_cards(s: State, tr: list[dict], wl: dict) -> list[dict]:
    lo, hi = s.w_lo, s.w_hi
    done = [t for t in s.tasks if _in(t.completed_at, lo, hi) and t.status == "Completed"]
    created = [t for t in s.tasks if _in(t.created_at, lo, hi)]
    ot, elig, excl = on_time_split(done)
    cyc = [cycle_hours(t) / 24 for t in done if cycle_hours(t) is not None]
    waits = [r["wait"] for r in s.visit_rows if r["done"] and r["wait"] is not None and _in(r["v"].entered_at, lo, hi)]
    rw = [r for r in s.rework if _in(r.reported_at, lo, hi)]
    snap = stock(s, s.tasks, s.as_of, s.as_of_current)
    per = f"in period {s.date_from} to {s.date_to}"
    asof = f"as of {s.as_of.date()}" + (" (current)" if s.as_of_current else "")
    emp_rows = wl["employees"]
    owners = [e for e in emp_rows if e["open_tasks"] > 0]       # people who own no open task cannot be assessed (stage handlers are not owners)
    cap, asg = sum(e["capacity_hours"] for e in owners), sum(e["assigned_hours"] for e in owners)
    sufficient = lambda n: n >= MIN_SAMPLE
    cards = [
        dict(key="completed_tasks", label="Tasks completed", value=len(done), unit="tasks", basis=per, n=len(done), sufficient=True,
             formula="COUNT(tasks WHERE status = 'Completed' AND completed_at in period)", source="tasks"),
        dict(key="created_tasks", label="Tasks created", value=len(created), unit="tasks", basis=per, n=len(created), sufficient=True,
             formula="COUNT(tasks WHERE created_at in period)", source="tasks"),
        dict(key="on_time_rate", label="On-time completion rate", value=_r(ot / elig * 100) if elig else None, unit="%", basis=per, n=elig,
             sufficient=elig > 0, numerator=ot, denominator=elig,
             formula="Completed tasks with completed_at <= due_date / completed tasks with due_date and completed_at (same definition as the dashboard KPI)",
             source="tasks", note=(f"{excl} completed task(s) lack a due date or completion time and are excluded." if excl else ("No completed tasks with a due date in this period." if not elig else None))),
        dict(key="median_cycle_days", label="Median cycle time", value=_r(median(cyc), 1) if sufficient(len(cyc)) else None, unit="days", basis=per, n=len(cyc),
             sufficient=sufficient(len(cyc)), formula="median(completed_at - started_at) for tasks completed in the period", source="tasks",
             note=None if sufficient(len(cyc)) else f"Insufficient data: {len(cyc)} observation(s), minimum {MIN_SAMPLE}."),
        dict(key="median_wait_hours", label="Median waiting time per stage visit", value=_r(median(waits), 1) if sufficient(len(waits)) else None, unit="h", basis=per,
             n=len(waits), sufficient=sufficient(len(waits)), formula="median(work_started_at - entered_at) for completed stage visits that entered a stage in the period",
             source="task_stage_history", note=None if sufficient(len(waits)) else f"Insufficient data: {len(waits)} observation(s), minimum {MIN_SAMPLE}."),
        dict(key="backlog", label="Backlog (open tasks)", value=None if (s.data_start is None or s.as_of < s.data_start) else snap["backlog"], unit="tasks", basis=asof, n=None,
             sufficient=True, formula="COUNT(tasks open at the date: created_at <= date and not completed by then)", source="tasks"),
        dict(key="overdue_tasks", label="Overdue tasks", value=None if (s.data_start is None or s.as_of < s.data_start) else snap["overdue"], unit="tasks", basis=asof, n=None,
             sufficient=True, formula="COUNT(open tasks with due_date before the date) (same definition as the dashboard KPI)", source="tasks"),
        dict(key="blocked_tasks", label="Blocked tasks", value=None if (s.data_start is None or s.as_of < s.data_start) else snap["blocked"], unit="tasks", basis=asof, n=None,
             sufficient=True, formula="COUNT(open tasks whose latest status change at the date was to Blocked)", source="task_status_history"),
        dict(key="rework_records", label="Rework records", value=len(rw), unit="records", basis=per, n=len(rw), sufficient=True,
             formula="COUNT(rework_records WHERE reported_at in period)", source="rework_records"),
        dict(key="rework_rate", label="Rework rate", value=_r(sum(1 for t in done if t.id in s.rework_task_ids) / len(done) * 100) if done else None, unit="%", basis=per, n=len(done),
             sufficient=len(done) > 0, formula="Tasks completed in the period that have at least one rework record / tasks completed in the period", source="rework_records, tasks"),
        dict(key="planned_utilisation", label="Planned capacity utilisation", value=_r(asg / cap * 100) if cap else None, unit="%", basis=f"current, next {s.f.weeks} weeks",
             n=len(owners), sufficient=cap > 0, formula=wl["definition"]["formula"] + ", over employees who own at least one open task", source="tasks, employees",
             note=f"Based on {len(owners)} of {len(emp_rows)} employees: the others own no open task, so their planned load cannot be assessed (they may still handle stages). "
                  "Planned load is not productivity, and no historical series exists because past owners are not recorded."),
        dict(key="overloaded_employees", label="Employees over capacity", value=sum(1 for e in emp_rows if e["status"] == "Overloaded"), unit="people", basis=f"current, next {s.f.weeks} weeks",
             n=len(owners), sufficient=True, formula="COUNT(employees with planned utilisation above the overload threshold)", source="tasks, employees"),
    ]
    return cards


# ------------------------------------------------------------------ capacity
def effort_vs_capacity(db: Session, s: State) -> dict:
    """Weekly logged effort against capacity_records, only for weeks and employees that have a capacity record."""
    f = s.f
    emps = [e for e in s.c.emp.values() if (f.employee_id is None or e.id == f.employee_id) and (f.team_id is None or e.team_id == f.team_id)]
    ids = {e.id for e in emps}
    # effort is attributed to the person who logged it, on any live task (the employee/team filter applies to the person,
    # not to task involvement); only the project filter narrows which tasks count
    tq = db.query(m.Task.id).filter(*live_task_filters())
    if f.project_id:
        tq = tq.filter(m.Task.project_id == f.project_id)
    task_ids = {r[0] for r in tq}
    wk0 = _bucket_start(s.date_from, "week")
    weeks = []
    cur = wk0
    while cur <= s.date_to:
        weeks.append(cur)
        cur += timedelta(days=7)
        if len(weeks) > MAX_BUCKETS["week"]:
            raise AnalyticsError(f"The date range gives more than {MAX_BUCKETS['week']} weeks. Shorten the range.")
    caps: dict = {}
    for r in db.query(m.CapacityRecord).filter(m.CapacityRecord.week_start >= wk0, m.CapacityRecord.week_start <= s.date_to):
        if r.employee_id in ids:
            caps[(r.employee_id, r.week_start)] = r.available_hours
    logged: dict = {}
    for w in db.query(m.WorkLog).filter(m.WorkLog.log_date >= wk0, m.WorkLog.log_date <= s.date_to):
        if w.employee_id in ids and w.task_id in task_ids:
            wkey = w.log_date - timedelta(days=w.log_date.weekday())
            logged[(w.employee_id, wkey)] = logged.get((w.employee_id, wkey), 0.0) + w.hours
    project_filtered = f.project_id is not None
    pts = []
    for wk in weeks:
        with_cap = [e for e in ids if (e, wk) in caps]
        cap = sum(caps[(e, wk)] for e in with_cap)
        lg_matched = sum(logged.get((e, wk), 0.0) for e in with_cap)
        lg_all = sum(logged.get((e, wk), 0.0) for e in ids)
        has = bool(with_cap)
        pts.append(dict(week_start=wk.isoformat(), has_capacity_data=has, capacity_hours=_r(cap) if has else None,
                        logged_hours=_r(lg_all), logged_hours_matched=_r(lg_matched) if has else None,
                        employees_with_capacity=len(with_cap), employees_in_scope=len(ids),
                        utilisation_pct=_r(lg_matched / cap * 100) if (has and cap > 0 and not project_filtered) else None))
    notes = ["Logged effort is hours recorded against tasks; it measures recorded effort, not productivity."]
    if project_filtered:
        notes.append("Capacity is not project-specific, so logged utilisation is not shown while a project filter is applied; logged hours still are.")
    missing = [p["week_start"] for p in pts if not p["has_capacity_data"]]
    if missing:
        notes.append(f"{len(missing)} week(s) have no capacity records and are shown as missing, not zero (first: {missing[0]}, last: {missing[-1]}).")
    return dict(points=pts, weeks_without_capacity=len(missing), notes=notes)


def comparisons(s: State, wl: dict) -> tuple[list[dict], list[dict]]:
    lo, hi = s.w_lo, s.w_hi
    by_p: dict = {}
    by_t: dict = {}
    for t in s.tasks:
        by_p.setdefault(t.project_id, []).append(t)
        by_t.setdefault(P.team_of(s.c, t.assignee_id), []).append(t)

    def row(ts, with_rework: bool):
        done = [t for t in ts if _in(t.completed_at, lo, hi) and t.status == "Completed"]
        ot, elig, _ = on_time_split(done)
        cyc = [cycle_hours(t) / 24 for t in done if cycle_hours(t) is not None]
        stk = stock(s, ts, s.as_of, s.as_of_current)
        ids = {t.id for t in ts}
        r = dict(tasks=len(ts), completed=sum(1 for t in ts if t.status == "Completed"), open=stk["backlog"], overdue=stk["overdue"], blocked=stk["blocked"],
                 completed_in_period=len(done), on_time=rate(ot, elig), cycle_days=dict(mval(cyc, 1), value=_r(median(cyc), 1) if len(cyc) >= MIN_SAMPLE else None))
        r["progress_pct"] = _r(r["completed"] / len(ts) * 100) if ts else None
        if with_rework:
            rw = [x for x in s.rework if x.task_id in ids and _in(x.reported_at, lo, hi)]
            r["rework_records"] = len(rw)
            r["rework_rate"] = rate(sum(1 for t in done if t.id in s.rework_task_ids), len(done))
        return r

    prow = []
    for pid, ts in sorted(by_p.items(), key=lambda kv: s.c.projects[kv[0]].code):
        p = s.c.projects[pid]
        mgr = s.c.emp.get(p.manager_id)
        prow.append(dict(project_id=pid, code=p.code, name=p.name, status=p.status, priority=p.priority, manager=mgr.name if mgr else None,
                         is_demo=p.is_demo, **row(ts, True)))
    util = {t["team_id"]: t for t in wl["teams"]}
    trow = []
    for tid, ts in sorted(by_t.items(), key=lambda kv: (kv[0] is None, s.c.team_names.get(kv[0], ""))):
        waits = [r["wait"] for r in s.visit_rows if r["done"] and r["wait"] is not None and P.team_of(s.c, r["v"].assignee_id) == tid and _in(r["v"].entered_at, lo, hi)]
        u = util.get(tid)
        trow.append(dict(team_id=tid, team=s.c.team_names.get(tid, "Unassigned (no owner)"), wait_hours=dict(mval(waits, 1), value=_r(median(waits), 1) if len(waits) >= MIN_SAMPLE else None),
                         planned_utilisation_pct=u["utilisation_pct"] if u else None, members=u["members"] if u else None, **row(ts, False)))
    return prow, trow


# ------------------------------------------------------------------ public entry point
def analytics(db: Session, f: AFilters, now: Optional[datetime] = None) -> dict:
    s = load(db, f, now)
    wl = compute_workload(db, weeks=f.weeks, team_id=f.team_id, project_id=f.project_id, today=s.now.date())
    if f.employee_id:
        wl["employees"] = [e for e in wl["employees"] if e["employee_id"] == f.employee_id]
    tr = trends(s)
    prow, trow = comparisons(s, wl)
    demo = sum(1 for t in s.tasks if t.is_demo)
    no_due = sum(1 for t in s.tasks if t.due_date is None)
    comp_no_ts = sum(1 for t in s.tasks if t.status == "Completed" and (t.started_at is None or t.completed_at is None))
    no_hist = sum(1 for t in s.tasks if t.id not in s.hist)
    eff = effort_vs_capacity(db, s)
    coverage = [
        f"Earliest task record: {s.data_start.date() if s.data_start else 'none'}. Periods before it are shown as missing, not zero.",
        "Backlog, overdue and blocked trends are reconstructed from created_at, completed_at and status-change timestamps. A task that was completed, then reopened, shows as open throughout.",
        "Team attribution uses the task's current owner; past owners are not recorded. Archive dates are not recorded, so archived tasks are excluded everywhere.",
        f"{no_due} task(s) have no due date (excluded from on-time and overdue). {comp_no_ts} completed task(s) lack a start or completion time (excluded from cycle time). {no_hist} task(s) have no status history (excluded from blocked trend).",
        f"Points built from fewer than {MIN_SAMPLE} observations are flagged low sample; an empty period is shown as missing, not zero.",
    ] + eff["notes"]
    return dict(
        meta=dict(as_of=s.now.isoformat(), period=dict(date_from=s.date_from.isoformat(), date_to=s.date_to.isoformat(), granularity=f.granularity,
                                                       periods=len(s.buckets)),
                  filters=dict(project_id=f.project_id, team_id=f.team_id, employee_id=f.employee_id, weeks=f.weeks), min_sample=MIN_SAMPLE,
                  data_composition=dict(demo_tasks=demo, user_entered_tasks=len(s.tasks) - demo,
                                        note="Demonstration records are synthetic; user-entered records are real entries in this system.")),
        kpis=kpi_cards(s, tr, wl), trends=tr, project_trends=project_trends(s),
        capacity=dict(planned=dict(weeks=f.weeks, employees=wl["employees"], teams=wl["teams"], unassigned=wl["unassigned"], thresholds=wl["thresholds"],
                                   definition=wl["definition"]),
                      effort_vs_capacity=eff),
        projects=prow, teams=trow, coverage=coverage)
