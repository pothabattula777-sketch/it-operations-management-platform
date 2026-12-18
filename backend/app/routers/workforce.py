from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from .. import models as m
from ..common import get_or_404
from ..database import get_db
from ..deps import ADMIN_ONLY, get_current_user
from ..schemas import EmployeeCreate, EmployeeUpdate, TeamBody
from ..workload import compute_workload, live_task_filters, remaining

router = APIRouter(prefix="/api", tags=["workforce"])


def employee_row(e: m.Employee) -> dict:
    return dict(id=e.id, code=e.employee_code, name=e.name, designation=e.designation, team_id=e.team_id,
                team=e.team.name, skills=e.skills, weekly_capacity_hours=e.weekly_capacity_hours,
                is_active=e.is_active, is_demo=e.is_demo)


def _unique_code(db, code, exclude_id=None):
    q = db.query(m.Employee).filter(func.lower(m.Employee.employee_code) == code.lower())
    if exclude_id:
        q = q.filter(m.Employee.id != exclude_id)
    if q.first():
        raise HTTPException(409, f"Employee ID '{code}' already exists")


@router.get("/teams", dependencies=[Depends(get_current_user)])
def list_teams(db: Session = Depends(get_db)):
    out = []
    for t in db.query(m.Team).order_by(m.Team.name):
        n = db.query(func.count(m.Employee.id)).filter_by(team_id=t.id, is_active=True).scalar()
        out.append(dict(id=t.id, name=t.name, description=t.description, active_members=n, is_demo=t.is_demo))
    return out


@router.post("/teams", status_code=201)
def create_team(body: TeamBody, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_ONLY)):
    if db.query(m.Team).filter(func.lower(m.Team.name) == body.name.lower()).first():
        raise HTTPException(409, f"Team '{body.name}' already exists")
    t = m.Team(name=body.name, description=body.description, is_demo=False)
    db.add(t); db.commit()
    return dict(id=t.id, name=t.name, description=t.description, active_members=0, is_demo=False)


@router.put("/teams/{tid}")
def update_team(tid: int, body: TeamBody, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_ONLY)):
    t = get_or_404(db, m.Team, tid, "Team")
    dup = db.query(m.Team).filter(func.lower(m.Team.name) == body.name.lower(), m.Team.id != tid).first()
    if dup:
        raise HTTPException(409, f"Team '{body.name}' already exists")
    t.name, t.description = body.name, body.description
    db.commit()
    return dict(id=t.id, name=t.name, description=t.description)


@router.get("/employees", dependencies=[Depends(get_current_user)])
def list_employees(db: Session = Depends(get_db), team_id: Optional[int] = None, active: Optional[bool] = None,
                   q: Optional[str] = None):
    query = db.query(m.Employee)
    if team_id:
        query = query.filter(m.Employee.team_id == team_id)
    if active is not None:
        query = query.filter(m.Employee.is_active.is_(active))
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(m.Employee.name).like(like), func.lower(m.Employee.skills).like(like),
                                 func.lower(m.Employee.designation).like(like)))
    return [employee_row(e) for e in query.order_by(m.Employee.employee_code)]


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeCreate, db: Session = Depends(get_db), user: m.User = Depends(ADMIN_ONLY)):
    _unique_code(db, body.employee_code)
    get_or_404(db, m.Team, body.team_id, "Team")
    e = m.Employee(**body.model_dump(), is_demo=False)
    db.add(e); db.commit()
    return employee_row(e)


@router.get("/employees/{eid}", dependencies=[Depends(get_current_user)])
def employee_detail(eid: int, db: Session = Depends(get_db)):
    """Assignments and allocated (planned) effort only. Deliberately no per-person productivity score."""
    e = get_or_404(db, m.Employee, eid, "Employee")
    today = date.today()
    tasks = db.query(m.Task).filter(*live_task_filters(), m.Task.assignee_id == eid,
                                    m.Task.status != "Completed").order_by(m.Task.due_date).all()
    managed = db.query(m.Project).filter(m.Project.manager_id == eid, m.Project.is_archived.is_(False)).all()
    member = db.query(m.Project).join(m.ProjectMember, m.ProjectMember.project_id == m.Project.id) \
        .filter(m.ProjectMember.employee_id == eid, m.Project.is_archived.is_(False)).all()
    pids = {t.project_id for t in tasks}
    task_projects = db.query(m.Project).filter(m.Project.id.in_(pids or [0])).all()
    projects = {p.id: dict(id=p.id, code=p.code, name=p.name, status=p.status) for p in managed + member + task_projects}
    wl = next((r for r in compute_workload(db, weeks=4, team_id=e.team_id)["employees"] if r["employee_id"] == eid), None)
    return dict(employee_row(e), projects=list(projects.values()),
                managed_project_ids=[p.id for p in managed],
                open_tasks=[dict(id=t.id, title=t.title, project=t.project.code, status=t.status, priority=t.priority,
                                 due_date=t.due_date, estimated_hours=t.estimated_hours,
                                 remaining_hours=round(remaining(t), 1),
                                 overdue=bool(t.due_date and t.due_date < today)) for t in tasks],
                allocated=dict(open_tasks=len(tasks), estimated_hours=round(sum(t.estimated_hours for t in tasks), 1),
                               remaining_hours=round(sum(remaining(t) for t in tasks), 1)),
                workload_4w=wl)


@router.put("/employees/{eid}")
def update_employee(eid: int, body: EmployeeUpdate, db: Session = Depends(get_db),
                    user: m.User = Depends(ADMIN_ONLY)):
    e = get_or_404(db, m.Employee, eid, "Employee")
    data = body.model_dump(exclude_unset=True)
    for req in ("employee_code", "name", "designation", "team_id", "weekly_capacity_hours", "is_active"):
        if req in data and data[req] is None:
            raise HTTPException(422, f"{req} cannot be empty")
    if "employee_code" in data:
        _unique_code(db, data["employee_code"], eid)
    if "team_id" in data:
        get_or_404(db, m.Team, data["team_id"], "Team")
    if data.get("is_active") is False and e.is_active:
        open_n = db.query(func.count(m.Task.id)).filter(*live_task_filters(), m.Task.assignee_id == eid,
                                                         m.Task.status != "Completed").scalar()
        proj_n = db.query(func.count(m.Project.id)).filter(m.Project.manager_id == eid, m.Project.is_archived.is_(False),
                                                            m.Project.status != "Completed").scalar()
        if open_n or proj_n:
            raise HTTPException(409, f"Cannot deactivate: employee owns {open_n} open task(s) and manages "
                                     f"{proj_n} unfinished project(s). Reassign them first.")
    for k, v in data.items():
        setattr(e, k, v)
    db.commit()
    return employee_row(e)


@router.get("/workload", dependencies=[Depends(get_current_user)])
def workload(db: Session = Depends(get_db), weeks: int = Query(4, ge=1, le=26), team_id: Optional[int] = None,
             overloaded_above: float = Query(100, gt=0, le=500), underutilised_below: float = Query(50, ge=0, le=100)):
    return compute_workload(db, weeks=weeks, team_id=team_id, over=overloaded_above, under=underutilised_below)
