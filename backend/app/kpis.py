"""KPI calculations. Every KPI carries its formula, numerator, denominator, source table and limitations.
A KPI whose denominator is zero returns value = None (never a misleading 0)."""
from datetime import date
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m
from .workload import live_task_filters


def _kpi(key, label, value, unit, formula, source, numerator=None, denominator=None, limitations="", note=None):
    return dict(key=key, label=label, value=value, unit=unit, formula=formula, numerator=numerator,
                denominator=denominator, source=source, limitations=limitations, note=note)


def on_time_split(tasks) -> tuple[int, int, int]:
    """Shared on-time definition: (on_time, eligible, excluded). Eligible = completed tasks with both a due date and a
    completion timestamp; on time = completed_at date <= due_date. Used by the overview KPI and by Analytics."""
    done = [t for t in tasks if t.status == "Completed"]
    eligible = [t for t in done if t.due_date is not None and t.completed_at is not None]
    return sum(1 for t in eligible if t.completed_at.date() <= t.due_date), len(eligible), len(done) - len(eligible)


def is_overdue(t, today: date) -> bool:
    """Shared overdue definition: not completed, has a due date, due date before today."""
    return t.status != "Completed" and t.due_date is not None and t.due_date < today


def _count(db: Session, model, *conds) -> int:
    return db.query(func.count(model.id)).filter(*conds).scalar() or 0


def compute_overview(db: Session, today: Optional[date] = None) -> dict:
    today = today or date.today()
    T = m.Task
    P = m.Project
    live_p = P.is_archived.is_(False)          # archived projects/tasks are excluded from every KPI
    L = live_task_filters()
    total_p = _count(db, P, live_p)
    active_p = _count(db, P, live_p, P.status == "Active")
    done_p = _count(db, P, live_p, P.status == "Completed")
    total_t = _count(db, T, *L)
    done_t = _count(db, T, *L, T.status == "Completed")
    pending_t = _count(db, T, *L, T.status != "Completed")
    blocked_t = _count(db, T, *L, T.status == "Blocked")
    overdue_t = _count(db, T, *L, T.status != "Completed", T.due_date.isnot(None), T.due_date < today)

    completed = db.query(T).filter(*L, T.status == "Completed").all()
    on_time, n_eligible, excluded = on_time_split(completed)
    otr = round(on_time / n_eligible * 100, 1) if n_eligible else None

    kpis = [
        _kpi("total_projects", "Total projects", total_p, "count", "COUNT(projects)", "projects"),
        _kpi("active_projects", "Active projects", active_p, "count", "COUNT(projects WHERE status = 'Active')", "projects"),
        _kpi("completed_projects", "Completed projects", done_p, "count", "COUNT(projects WHERE status = 'Completed')", "projects"),
        _kpi("total_tasks", "Total tasks", total_t, "count", "COUNT(tasks)", "tasks"),
        _kpi("completed_tasks", "Completed tasks", done_t, "count", "COUNT(tasks WHERE status = 'Completed')", "tasks"),
        _kpi("pending_tasks", "Pending tasks", pending_t, "count",
             "COUNT(tasks WHERE status <> 'Completed')", "tasks",
             limitations="Includes Not Started, In Progress and Blocked."),
        _kpi("overdue_tasks", "Overdue tasks", overdue_t, "count",
             "COUNT(tasks WHERE status <> 'Completed' AND due_date < today)", "tasks",
             limitations="Tasks with no due date are excluded; evaluated as of today."),
        _kpi("blocked_tasks", "Blocked tasks", blocked_t, "count", "COUNT(tasks WHERE status = 'Blocked')", "tasks"),
        _kpi("on_time_rate", "On-time completion rate", otr, "%",
             "Completed tasks with completed_at <= due_date / Completed tasks with due_date and completed_at",
             "tasks", numerator=on_time, denominator=n_eligible,
             limitations="Measures schedule adherence only. Completed tasks missing a due date or completion "
                         "timestamp are excluded.",
             note=(f"{excluded} completed task(s) excluded for missing dates." if excluded else
                   ("Not enough data: no eligible completed tasks." if not n_eligible else None))),
    ]
    status_counts = [{"status": s, "count": _count(db, T, *L, T.status == s)} for s in m.TASK_STATUSES]
    proj_counts = [{"status": s, "count": _count(db, P, live_p, P.status == s)} for s in m.PROJECT_STATUSES]
    demo_t = _count(db, T, *L, T.is_demo.is_(True))
    user_t = _count(db, T, *L, T.is_demo.is_(False))
    return dict(as_of=today.isoformat(), demo_data=demo_t > 0, kpis=kpis, task_status_counts=status_counts,
                project_status_counts=proj_counts,
                data_composition=dict(demo_tasks=demo_t, user_entered_tasks=user_t,
                                      note="KPIs combine demonstration and user-entered records. "
                                           "Demonstration records are synthetic."))
