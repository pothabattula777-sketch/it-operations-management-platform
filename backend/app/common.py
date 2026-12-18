from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import models as m


def get_or_404(db: Session, model, obj_id: int, label: str):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{label} {obj_id} not found")
    return obj


def active_employee_or_422(db: Session, emp_id: int, field: str) -> m.Employee:
    emp = db.get(m.Employee, emp_id)
    if emp is None:
        raise HTTPException(422, f"{field}: employee {emp_id} does not exist")
    if not emp.is_active:
        raise HTTPException(422, f"{field}: employee {emp.name} is inactive and cannot be assigned")
    return emp


def blank_to_none(v):
    return v if v not in ("",) else None
