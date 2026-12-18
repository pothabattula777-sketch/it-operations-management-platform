from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models as m
from ..common import active_employee_or_422, get_or_404
from ..database import get_db
from ..deps import ADMIN_ONLY, ADMIN_PM, get_current_user
from ..schemas import MemberAdd, ProjectCreate, ProjectUpdate
from ..workload import live_task_filters  # noqa: F401

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _counts(db: Session, pid: int):
    base = [m.Task.project_id == pid, m.Task.is_archived.is_(False)]
    total = db.query(func.count(m.Task.id)).filter(*base).scalar() or 0
    done = db.query(func.count(m.Task.id)).filter(*base, m.Task.status == "Completed").scalar() or 0
    return total, done


def project_row(db: Session, p: m.Project) -> dict:
    total, done = _counts(db, p.id)
    return dict(id=p.id, code=p.code, name=p.name, status=p.status, priority=p.priority, manager_id=p.manager_id,
                manager=p.manager.name if p.manager else None, start_date=p.start_date,
                expected_end_date=p.expected_end_date, tasks=total, completed_tasks=done,
                progress_pct=round(done / total * 100, 1) if total else None,
                is_archived=p.is_archived, is_demo=p.is_demo)


def _check_manager(db, manager_id):
    if manager_id is not None:
        active_employee_or_422(db, manager_id, "manager_id")


def _unique_code(db, code, exclude_id=None):
    q = db.query(m.Project).filter(func.lower(m.Project.code) == code.lower())
    if exclude_id:
        q = q.filter(m.Project.id != exclude_id)
    if q.first():
        raise HTTPException(409, f"Project code '{code}' already exists")


@router.get("", dependencies=[Depends(get_current_user)])
def list_projects(db: Session = Depends(get_db), status: Optional[str] = None, q: Optional[str] = None,
                  manager_id: Optional[int] = None, include_archived: bool = False):
    query = db.query(m.Project)
    if not include_archived:
        query = query.filter(m.Project.is_archived.is_(False))
    if status:
        query = query.filter(m.Project.status == status)
    if manager_id:
        query = query.filter(m.Project.manager_id == manager_id)
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(m.Project.name).like(like), func.lower(m.Project.code).like(like)))
    return [project_row(db, p) for p in query.order_by(m.Project.code)]


@router.post("", status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    _unique_code(db, body.code)
    _check_manager(db, body.manager_id)
    p = m.Project(**body.model_dump(), is_demo=False)
    db.add(p); db.commit()
    return project_row(db, p)


@router.get("/{pid}", dependencies=[Depends(get_current_user)])
def project_detail(pid: int, db: Session = Depends(get_db)):
    p = get_or_404(db, m.Project, pid, "Project")
    today = date.today()
    tasks = db.query(m.Task).filter(m.Task.project_id == pid, m.Task.is_archived.is_(False)).order_by(m.Task.id).all()
    members = db.query(m.Employee).join(m.ProjectMember, m.ProjectMember.employee_id == m.Employee.id) \
        .filter(m.ProjectMember.project_id == pid).order_by(m.Employee.name).all()
    contrib: dict = {}
    for t in tasks:
        if t.assignee_id and t.status != "Completed":
            contrib[t.assignee_id] = contrib.get(t.assignee_id, 0) + 1
    names = {e.id: e.name for e in db.query(m.Employee).filter(m.Employee.id.in_(contrib or [0]))}
    return dict(
        project_row(db, p), description=p.description, objectives=p.objectives,
        milestones=[dict(id=x.id, name=x.name, due_date=x.due_date, completed_date=x.completed_date,
                         overdue=x.completed_date is None and x.due_date < today) for x in
                    sorted(p.milestones, key=lambda x: x.due_date)],
        members=[dict(id=e.id, name=e.name, designation=e.designation, is_active=e.is_active) for e in members],
        contributors=[dict(employee_id=i, name=names.get(i), open_tasks=n) for i, n in contrib.items()],
        task_items=[dict(id=t.id, title=t.title, status=t.status, priority=t.priority,
                    assignee=t.assignee.name if t.assignee else None, due_date=t.due_date,
                    overdue=bool(t.status != "Completed" and t.due_date and t.due_date < today)) for t in tasks])


@router.put("/{pid}")
def update_project(pid: int, body: ProjectUpdate, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    p = get_or_404(db, m.Project, pid, "Project")
    if p.is_archived:
        raise HTTPException(409, "Project is archived. Restore it before editing.")
    data = body.model_dump(exclude_unset=True)
    for req in ("code", "name", "status", "priority", "start_date", "expected_end_date"):
        if req in data and data[req] is None:
            raise HTTPException(422, f"{req} cannot be empty")
    if "code" in data:
        _unique_code(db, data["code"], pid)
    if "manager_id" in data:
        _check_manager(db, data["manager_id"])
    start = data.get("start_date", p.start_date); end = data.get("expected_end_date", p.expected_end_date)
    if end < start:
        raise HTTPException(422, "expected_end_date must be on or after start_date")
    if data.get("status") == "Completed" and p.status != "Completed":
        open_n = db.query(func.count(m.Task.id)).filter(m.Task.project_id == pid, m.Task.is_archived.is_(False),
                                                         m.Task.status != "Completed").scalar()
        if open_n:
            raise HTTPException(409, f"Cannot mark project Completed: {open_n} task(s) are not completed.")
    for k, v in data.items():
        setattr(p, k, v)
    db.commit()
    return project_row(db, p)


@router.post("/{pid}/archive")
def archive_project(pid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    p = get_or_404(db, m.Project, pid, "Project")
    p.is_archived = True; db.commit()
    return project_row(db, p)


@router.post("/{pid}/restore")
def restore_project(pid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    p = get_or_404(db, m.Project, pid, "Project")
    p.is_archived = False; db.commit()
    return project_row(db, p)


@router.delete("/{pid}", status_code=204)
def delete_project(pid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_ONLY)):
    p = get_or_404(db, m.Project, pid, "Project")
    if p.is_demo:
        raise HTTPException(409, "Demonstration projects cannot be deleted. Archive it instead.")
    n_tasks = db.query(func.count(m.Task.id)).filter(m.Task.project_id == pid).scalar()
    if n_tasks or p.milestones:
        raise HTTPException(409, f"Project has {n_tasks} task(s) and {len(p.milestones)} milestone(s). "
                                 "Archive it instead to protect history.")
    db.query(m.ProjectMember).filter(m.ProjectMember.project_id == pid).delete()
    db.delete(p); db.commit()


@router.post("/{pid}/members", status_code=201)
def add_member(pid: int, body: MemberAdd, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    p = get_or_404(db, m.Project, pid, "Project")
    if p.is_archived:
        raise HTTPException(409, "Project is archived.")
    e = active_employee_or_422(db, body.employee_id, "employee_id")
    if db.query(m.ProjectMember).filter_by(project_id=pid, employee_id=e.id).first():
        raise HTTPException(409, f"{e.name} is already a member of this project")
    db.add(m.ProjectMember(project_id=pid, employee_id=e.id, is_demo=False)); db.commit()
    return dict(project_id=pid, employee_id=e.id, name=e.name)


@router.delete("/{pid}/members/{eid}", status_code=204)
def remove_member(pid: int, eid: int, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_PM)):
    get_or_404(db, m.Project, pid, "Project")
    mem = db.query(m.ProjectMember).filter_by(project_id=pid, employee_id=eid).first()
    if not mem:
        raise HTTPException(404, "Employee is not a member of this project")
    n = db.query(func.count(m.Task.id)).filter(m.Task.project_id == pid, m.Task.assignee_id == eid,
                                               m.Task.is_archived.is_(False), m.Task.status != "Completed").scalar()
    if n:
        raise HTTPException(409, f"Employee still owns {n} open task(s) in this project. Reassign them first.")
    db.delete(mem); db.commit()
