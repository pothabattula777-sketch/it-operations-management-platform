from datetime import date, datetime, time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models as m
from ..common import active_employee_or_422, get_or_404
from ..database import get_db
from ..deps import ADMIN_ONLY, ADMIN_PM, TASK_OPERATORS, get_current_user
from ..schemas import AssigneeChange, StatusChange, TaskCreate, TaskUpdate, WorkLogCreate
from ..workload import employee_warning, live_task_filters, remaining

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

TRANSITIONS = {
    "Not Started": {"In Progress"},
    "In Progress": {"Blocked", "Completed"},
    "Blocked": {"In Progress"},
    "Completed": {"In Progress"},  # reopen
}


def task_row(t: m.Task, today: Optional[date] = None) -> dict:
    today = today or date.today()
    return dict(id=t.id, project_id=t.project_id, project=t.project.code, project_name=t.project.name,
                title=t.title, description=t.description, status=t.status, priority=t.priority,
                assignee_id=t.assignee_id, assignee=t.assignee.name if t.assignee else None,
                stage=t.current_stage.name if t.current_stage else None, estimated_hours=t.estimated_hours,
                actual_hours=t.actual_hours, remaining_hours=round(remaining(t), 1),
                planned_start_date=t.planned_start_date, due_date=t.due_date, started_at=t.started_at,
                completed_at=t.completed_at,
                overdue=bool(t.status != "Completed" and t.due_date and t.due_date < today),
                is_archived=t.is_archived, is_demo=t.is_demo)


def _writable(t: m.Task):
    if t.is_archived:
        raise HTTPException(409, "Task is archived. Restore it before changing it.")
    if t.project.is_archived:
        raise HTTPException(409, "The task's project is archived.")


def _lead_team_id(db: Session, user: m.User) -> int:
    emp = db.get(m.Employee, user.employee_id) if user.employee_id else None
    if not emp:
        raise HTTPException(403, "Your account is not linked to an employee/team, so you cannot assign tasks.")
    return emp.team_id


def _check_assign_rights(db: Session, user: m.User, task: m.Task, new_assignee: Optional[m.Employee]):
    if user.role in ("Administrator", "Project Manager"):
        return
    team = _lead_team_id(db, user)           # Team Lead: only within own team
    cur = db.get(m.Employee, task.assignee_id) if task.assignee_id else None
    if cur and cur.team_id != team:
        raise HTTPException(403, "Team Leads can only change ownership of tasks held by their own team or unassigned.")
    if new_assignee and new_assignee.team_id != team:
        raise HTTPException(403, "Team Leads can only assign tasks to members of their own team.")


def _check_lead_scope(db: Session, user: m.User, task: m.Task):
    """Team Leads may only operate on tasks owned by members of their own team (admins/PMs are unrestricted)."""
    if user.role != "Team Lead":
        return
    team = _lead_team_id(db, user)
    owner = db.get(m.Employee, task.assignee_id) if task.assignee_id else None
    if owner is None or owner.team_id != team:
        raise HTTPException(403, "Team Leads can only update tasks owned by members of their own team. "
                                 "Unassigned tasks must be assigned first.")


def _add_status(db, task_id, frm, to, when, user):
    db.add(m.TaskStatusHistory(task_id=task_id, from_status=frm, to_status=to, changed_at=when,
                               changed_by_user_id=user.id, is_demo=False))


@router.get("/summary", dependencies=[Depends(get_current_user)])
def summary(db: Session = Depends(get_db)):
    today = date.today(); T = m.Task; L = live_task_filters()
    c = lambda *f: db.query(func.count(T.id)).filter(*L, *f).scalar() or 0
    return dict(total=c(), pending=c(T.status != "Completed"), completed=c(T.status == "Completed"),
                blocked=c(T.status == "Blocked"), unassigned=c(T.assignee_id.is_(None), T.status != "Completed"),
                overdue=c(T.status != "Completed", T.due_date.isnot(None), T.due_date < today))


@router.get("", dependencies=[Depends(get_current_user)])
def list_tasks(db: Session = Depends(get_db), status: Optional[str] = None, priority: Optional[str] = None,
               project_id: Optional[int] = None, assignee_id: Optional[int] = None, unassigned: bool = False,
               overdue: bool = False, q: Optional[str] = None, include_archived: bool = False,
               limit: int = Query(500, le=2000), offset: int = 0):
    T = m.Task
    query = db.query(T)
    if not include_archived:
        query = query.filter(*live_task_filters())
    if status:
        query = query.filter(T.status == status)
    if priority:
        query = query.filter(T.priority == priority)
    if project_id:
        query = query.filter(T.project_id == project_id)
    if assignee_id:
        query = query.filter(T.assignee_id == assignee_id)
    if unassigned:
        query = query.filter(T.assignee_id.is_(None), T.status != "Completed")
    if overdue:
        query = query.filter(T.status != "Completed", T.due_date.isnot(None), T.due_date < date.today())
    if q:
        query = query.filter(func.lower(T.title).like(f"%{q.lower()}%"))
    today = date.today()
    return [task_row(t, today) for t in query.order_by(T.id).offset(offset).limit(limit)]


@router.post("", status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    proj = db.get(m.Project, body.project_id)
    if not proj:
        raise HTTPException(422, f"project_id: project {body.project_id} does not exist")
    if proj.is_archived:
        raise HTTPException(409, "Cannot add tasks to an archived project.")
    if body.assignee_id is not None:
        active_employee_or_422(db, body.assignee_id, "assignee_id")
    now = datetime.now().replace(microsecond=0)
    t = m.Task(**body.model_dump(), status="Not Started", actual_hours=0.0, is_demo=False, created_at=now)
    db.add(t); db.flush()
    _add_status(db, t.id, None, "Not Started", now, user)
    db.commit()
    out = task_row(t)
    w = employee_warning(db, t.assignee_id) if t.assignee_id else None
    return dict(out, warnings=[w] if w else [])


@router.get("/{tid}", dependencies=[Depends(get_current_user)])
def task_detail(tid: int, db: Session = Depends(get_db)):
    t = get_or_404(db, m.Task, tid, "Task")
    users = {u.id: u.full_name for u in db.query(m.User)}
    stages = {s.id: s.name for s in db.query(m.WorkflowStage)}
    emps = {e.id: e.name for e in db.query(m.Employee)}
    sh = db.query(m.TaskStatusHistory).filter_by(task_id=tid).order_by(m.TaskStatusHistory.changed_at, m.TaskStatusHistory.id)
    gh = db.query(m.TaskStageHistory).filter_by(task_id=tid).order_by(m.TaskStageHistory.entered_at, m.TaskStageHistory.id)
    wl = db.query(m.WorkLog).filter_by(task_id=tid).order_by(m.WorkLog.log_date.desc(), m.WorkLog.id.desc())
    rw = db.query(m.ReworkRecord).filter_by(task_id=tid).order_by(m.ReworkRecord.reported_at)
    blocked_since = None
    if t.status == "Blocked":
        last = sh.filter(m.TaskStatusHistory.to_status == "Blocked").order_by(None) \
            .order_by(m.TaskStatusHistory.changed_at.desc()).first()
        blocked_since = last.changed_at if last else None
    return dict(task_row(t), blocked_since=blocked_since,
                allowed_transitions=sorted(TRANSITIONS[t.status]),
                status_history=[dict(from_status=h.from_status, to_status=h.to_status, changed_at=h.changed_at,
                                     changed_by=users.get(h.changed_by_user_id)) for h in sh],
                stage_history=[dict(stage=stages.get(h.stage_id), assignee=emps.get(h.assignee_id),
                                    entered_at=h.entered_at, work_started_at=h.work_started_at,
                                    exited_at=h.exited_at, is_rework=h.is_rework) for h in gh],
                work_logs=[dict(id=w.id, log_date=w.log_date, hours=w.hours, employee=emps.get(w.employee_id),
                                stage=stages.get(w.stage_id)) for w in wl],
                rework=[dict(reported_at=r.reported_at, resolved_at=r.resolved_at, reason=r.reason_category,
                             rework_hours=r.rework_hours, from_stage=stages.get(r.from_stage_id),
                             to_stage=stages.get(r.to_stage_id)) for r in rw])


@router.put("/{tid}")
def update_task(tid: int, body: TaskUpdate, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    t = get_or_404(db, m.Task, tid, "Task")
    _writable(t)
    data = body.model_dump(exclude_unset=True)
    for req in ("title", "priority", "estimated_hours", "project_id"):
        if req in data and data[req] is None:
            raise HTTPException(422, f"{req} cannot be empty")
    if "project_id" in data and data["project_id"] != t.project_id:
        p = db.get(m.Project, data["project_id"])
        if not p:
            raise HTTPException(422, f"project_id: project {data['project_id']} does not exist")
        if p.is_archived:
            raise HTTPException(409, "Cannot move a task into an archived project.")
    start = data.get("planned_start_date", t.planned_start_date); due = data.get("due_date", t.due_date)
    if start and due and due < start:
        raise HTTPException(422, "due_date must be on or after planned_start_date")
    for k, v in data.items():
        setattr(t, k, v)
    db.commit()
    return task_row(t)


@router.post("/{tid}/status")
def change_status(tid: int, body: StatusChange, db: Session = Depends(get_db), user: m.User = Depends(TASK_OPERATORS)):
    t = get_or_404(db, m.Task, tid, "Task")
    _writable(t)
    _check_lead_scope(db, user, t)
    old, new = t.status, body.status
    if new == old:
        raise HTTPException(409, f"Task is already '{old}'")
    if new not in TRANSITIONS[old]:
        raise HTTPException(409, f"Invalid transition '{old}' -> '{new}'. Allowed: {', '.join(sorted(TRANSITIONS[old]))}")
    now = datetime.now().replace(microsecond=0)
    open_row = db.query(m.TaskStageHistory).filter(m.TaskStageHistory.task_id == tid,
                                                   m.TaskStageHistory.exited_at.is_(None)).first()
    if old == "Not Started":
        first = db.query(m.WorkflowStage).filter_by(is_active=True).order_by(m.WorkflowStage.sequence).first()
        t.started_at = now
        if first:
            t.current_stage_id = first.id
            db.add(m.TaskStageHistory(task_id=tid, stage_id=first.id, assignee_id=t.assignee_id, entered_at=now,
                                      is_demo=False))
    elif new == "Completed":
        t.completed_at = now
        if open_row:
            open_row.exited_at = now
    elif old == "Completed":   # reopen: history is kept, a new visit to the current stage starts
        t.completed_at = None
        if t.current_stage_id:
            db.add(m.TaskStageHistory(task_id=tid, stage_id=t.current_stage_id, assignee_id=t.assignee_id,
                                      entered_at=now, is_demo=False))
    t.status = new
    _add_status(db, tid, old, new, now, user)
    db.commit()
    return task_row(t)


@router.put("/{tid}/assignee")
def change_assignee(tid: int, body: AssigneeChange, db: Session = Depends(get_db),
                    user: m.User = Depends(TASK_OPERATORS)):
    t = get_or_404(db, m.Task, tid, "Task")
    _writable(t)
    if t.status == "Completed":
        raise HTTPException(409, "Completed tasks cannot be reassigned. Reopen the task first.")
    new = active_employee_or_422(db, body.assignee_id, "assignee_id") if body.assignee_id is not None else None
    _check_assign_rights(db, user, t, new)
    t.assignee_id = new.id if new else None
    db.commit()
    w = employee_warning(db, new.id) if new else None
    return dict(task_row(t), warnings=[w] if w else [])


@router.post("/{tid}/worklogs", status_code=201)
def log_effort(tid: int, body: WorkLogCreate, db: Session = Depends(get_db), user: m.User = Depends(TASK_OPERATORS)):
    t = get_or_404(db, m.Task, tid, "Task")
    _writable(t)
    _check_lead_scope(db, user, t)
    if t.status == "Not Started":
        raise HTTPException(409, "Start the task (In Progress) before logging effort.")
    if body.log_date > date.today():
        raise HTTPException(422, "log_date cannot be in the future")
    emp_id = body.employee_id or t.assignee_id
    if emp_id is None:
        raise HTTPException(422, "employee_id is required because the task has no assignee")
    emp = active_employee_or_422(db, emp_id, "employee_id")
    db.add(m.WorkLog(task_id=tid, employee_id=emp.id, stage_id=t.current_stage_id, log_date=body.log_date,
                     hours=body.hours, is_demo=False))
    db.flush()
    t.actual_hours = round(db.query(func.coalesce(func.sum(m.WorkLog.hours), 0)).filter_by(task_id=tid).scalar(), 2)
    open_row = db.query(m.TaskStageHistory).filter(m.TaskStageHistory.task_id == tid,
                                                   m.TaskStageHistory.exited_at.is_(None)).first()
    if open_row and open_row.work_started_at is None:   # first real work in this stage ends its waiting period
        open_row.work_started_at = max(open_row.entered_at, datetime.combine(body.log_date, time(9, 0)))
    db.commit()
    return task_row(t)


@router.post("/{tid}/archive")
def archive_task(tid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    t = get_or_404(db, m.Task, tid, "Task")
    t.is_archived = True; db.commit()
    return task_row(t)


@router.post("/{tid}/restore")
def restore_task(tid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    t = get_or_404(db, m.Task, tid, "Task")
    if t.project.is_archived:
        raise HTTPException(409, "The task's project is archived. Restore the project first.")
    t.is_archived = False; db.commit()
    return task_row(t)


@router.delete("/{tid}", status_code=204)
def delete_task(tid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_ONLY)):
    t = get_or_404(db, m.Task, tid, "Task")
    if t.is_demo:
        raise HTTPException(409, "Demonstration tasks cannot be deleted. Archive it instead.")
    has_history = (db.query(func.count(m.WorkLog.id)).filter_by(task_id=tid).scalar()
                   or db.query(func.count(m.TaskStageHistory.id)).filter_by(task_id=tid).scalar()
                   or db.query(func.count(m.ReworkRecord.id)).filter_by(task_id=tid).scalar()
                   or db.query(func.count(m.TaskStatusHistory.id)).filter_by(task_id=tid).scalar() > 1)
    if has_history:
        raise HTTPException(409, "Task has work, stage or status history. Archive it instead to protect history.")
    db.query(m.TaskStatusHistory).filter_by(task_id=tid).delete()
    db.delete(t); db.commit()
