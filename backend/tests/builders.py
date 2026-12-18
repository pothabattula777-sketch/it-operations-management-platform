"""Small hand-built datasets for Milestone 4 tests (analytics, decisions, reports)."""
from datetime import date, datetime, timedelta

from app import models as m

NOW = datetime(2026, 3, 31, 12, 0)
RA, DEV, TEST, DEP = 1, 2, 3, 4
E1, E2 = 1, 2                    # E1 in team Alpha (1), E2 in team Beta (2)
P1, P2 = 1, 2


def world(S, employees=None):
    for i, n in enumerate(["Requirement Analysis", "Development", "Testing", "Deployment"], 1):
        S.add(m.WorkflowStage(id=i, name=n, sequence=i))
    S.add_all([m.Team(id=1, name="Alpha", is_demo=True), m.Team(id=2, name="Beta", is_demo=True)]); S.flush()
    for eid, code, name, team, cap in (employees or [(1, "E1", "Eve One", 1, 40), (2, "E2", "Bob Two", 2, 40)]):
        S.add(m.Employee(id=eid, employee_code=code, name=name, designation="x", team_id=team, weekly_capacity_hours=cap, is_demo=True))
    for pid in (1, 2):
        S.add(m.Project(id=pid, code=f"P{pid}", name=f"Project {pid}", status="Active", priority="Low",
                        start_date=date(2026, 1, 1), expected_end_date=date(2026, 12, 31), manager_id=1, is_demo=True))
    S.commit()


def mk_task(S, title, pid, owner, created, status="In Progress", started=None, completed=None, due=None, demo=True, priority="Medium",
            est=10.0, actual=0.0, **kw):
    t = m.Task(project_id=pid, title=title, status=status, assignee_id=owner, created_at=created, started_at=started, completed_at=completed,
               due_date=due, is_demo=demo, priority=priority, estimated_hours=est, actual_hours=actual, **kw)
    S.add(t); S.flush()
    return t


def hist(S, t, rows):
    """rows = [(from_status, to_status, datetime)]"""
    for a, b, at in rows:
        S.add(m.TaskStatusHistory(task_id=t.id, from_status=a, to_status=b, changed_at=at, is_demo=t.is_demo))


def visit(S, t, stage, entered, wait_h, span_h, emp, rework=False):
    ws = entered + timedelta(hours=wait_h) if wait_h is not None else None
    ex = ws + timedelta(hours=span_h) if (ws is not None and span_h is not None) else None
    v = m.TaskStageHistory(task_id=t.id, stage_id=stage, assignee_id=emp, entered_at=entered, work_started_at=ws, exited_at=ex,
                           is_rework=rework, is_demo=t.is_demo)
    S.add(v); S.flush()
    return v


def log(S, t, emp, day, hours, stage=DEV):
    S.add(m.WorkLog(task_id=t.id, employee_id=emp, stage_id=stage, log_date=day, hours=hours, is_demo=t.is_demo))


def cap(S, emp, week_start, hours):
    S.add(m.CapacityRecord(employee_id=emp, week_start=week_start, available_hours=hours, is_demo=True))


def rework(S, t, reported, hours, reason="R1", frm=TEST, to=DEV, resolved=True):
    S.add(m.ReworkRecord(task_id=t.id, from_stage_id=frm, to_stage_id=to, reported_at=reported,
                         resolved_at=reported + timedelta(hours=10) if resolved else None, reason_category=reason,
                         rework_hours=hours, is_demo=t.is_demo))


def d(y, mo, da, h=9, mi=0):
    return datetime(y, mo, da, h, mi)
