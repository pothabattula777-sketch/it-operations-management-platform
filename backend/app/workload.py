"""Workload & capacity utilisation.

Utilisation (%) = assigned workload hours / available capacity hours x 100, both over the SAME window
[today, today + weeks*7 days]:
  assigned workload = remaining hours (max(estimated - actual, 0)) of open tasks assigned to the employee
                      whose due date falls on or before the window end (overdue tasks are included).
  available capacity = weekly_capacity_hours x weeks.
Limitations: remaining hours of a task are counted in full (not phased across days); open tasks without a due date
are NOT counted (reported separately). Utilisation measures planned load, NOT productivity.
"""
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m


def live_task_filters():
    return [m.Task.is_archived.is_(False),
            m.Task.project_id.in_(select(m.Project.id).where(m.Project.is_archived.is_(False)))]


def remaining(t: m.Task) -> float:
    return max((t.estimated_hours or 0) - (t.actual_hours or 0), 0.0)


def compute_workload(db: Session, weeks: int = 4, today: Optional[date] = None, over: float = 100.0,
                     under: float = 50.0, team_id: Optional[int] = None, project_id: Optional[int] = None) -> dict:
    today = today or date.today()
    end = today + timedelta(days=7 * weeks)
    q = db.query(m.Employee).filter(m.Employee.is_active.is_(True))
    if team_id:
        q = q.filter(m.Employee.team_id == team_id)
    emps = q.order_by(m.Employee.employee_code).all()
    tq = db.query(m.Task).filter(*live_task_filters(), m.Task.status != "Completed")
    if project_id:
        tq = tq.filter(m.Task.project_id == project_id)
    open_tasks = tq.all()
    by_emp: dict = {}
    unassigned = []
    for t in open_tasks:
        (by_emp.setdefault(t.assignee_id, []) if t.assignee_id else unassigned).append(t)

    rows = []
    for e in emps:
        ts = by_emp.get(e.id, [])
        in_win = [t for t in ts if t.due_date is not None and t.due_date <= end]
        assigned = round(sum(remaining(t) for t in in_win), 1)
        capacity = round(e.weekly_capacity_hours * weeks, 1)
        util = round(assigned / capacity * 100, 1) if capacity > 0 else None
        status = "No data" if util is None else "Overloaded" if util > over else \
            "Underutilised" if util < under else "Balanced"
        rows.append(dict(employee_id=e.id, code=e.employee_code, name=e.name, team_id=e.team_id,
                         team=e.team.name, designation=e.designation, capacity_hours=capacity,
                         assigned_hours=assigned, utilisation_pct=util, status=status,
                         open_tasks=len(ts), tasks_in_window=len(in_win),
                         overdue_tasks=sum(1 for t in ts if t.due_date and t.due_date < today),
                         blocked_tasks=sum(1 for t in ts if t.status == "Blocked"),
                         undated_tasks=sum(1 for t in ts if t.due_date is None)))
    teams: dict = {}
    for r in rows:
        tm = teams.setdefault(r["team_id"], dict(team_id=r["team_id"], team=r["team"], capacity_hours=0.0,
                                                 assigned_hours=0.0, members=0))
        tm["capacity_hours"] += r["capacity_hours"]; tm["assigned_hours"] += r["assigned_hours"]; tm["members"] += 1
    team_rows = [dict(t, capacity_hours=round(t["capacity_hours"], 1), assigned_hours=round(t["assigned_hours"], 1),
                      utilisation_pct=round(t["assigned_hours"] / t["capacity_hours"] * 100, 1)
                      if t["capacity_hours"] > 0 else None) for t in teams.values()]
    return dict(
        as_of=today.isoformat(), weeks=weeks, window_end=end.isoformat(),
        thresholds=dict(overloaded_above_pct=over, underutilised_below_pct=under),
        employees=rows, teams=team_rows,
        unassigned=dict(tasks=len(unassigned), remaining_hours=round(sum(remaining(t) for t in unassigned), 1),
                        task_ids=[t.id for t in unassigned]),
        definition=dict(
            formula="Utilisation % = assigned remaining hours (open tasks due by window end) / (weekly capacity x weeks) x 100",
            source="tasks, employees",
            limitations="Remaining hours are not phased over time; open tasks without a due date are excluded; "
                        "this is planned load, not a measure of productivity."))


def employee_warning(db: Session, employee_id: int, weeks: int = 4) -> Optional[str]:
    """Advisory message if the employee is over the overload threshold. Never blocks an assignment."""
    emp = db.get(m.Employee, employee_id)
    if not emp:
        return None
    for r in compute_workload(db, weeks=weeks, team_id=emp.team_id)["employees"]:
        if r["employee_id"] == employee_id and r["status"] == "Overloaded":
            return (f"{r['name']} is now at {r['utilisation_pct']}% planned utilisation over the next {weeks} weeks "
                    f"({r['assigned_hours']}h assigned vs {r['capacity_hours']}h capacity). Review the allocation.")
    return None
