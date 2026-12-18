"""Process Analysis (Milestone 3). Read-only: every endpoint is GET and available to any signed-in role."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import process as P
from ..database import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/api/process", tags=["process"], dependencies=[Depends(get_current_user)])


def filters(project_id: Optional[int] = None, team_id: Optional[int] = None, employee_id: Optional[int] = None,
            date_from: Optional[date] = None, date_to: Optional[date] = None) -> P.Filters:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must be on or before date_to")
    return P.Filters(project_id, team_id, employee_id, date_from, date_to)


def params(blocked_days: float = Query(5, gt=0, le=365), handoff_hours: float = Query(48, gt=0, le=2000)) -> P.Params:
    return P.Params(blocked_days, handoff_hours)


def _ctx(db: Session, f: P.Filters) -> P.Ctx:
    return P.build_context(db, f)


@router.get("/filters")
def get_filters(db: Session = Depends(get_db)):
    return P.filter_options(db)


@router.get("/overview")
def get_overview(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.overview(_ctx(db, f), p)


@router.get("/durations")
def get_durations(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.durations(_ctx(db, f), p)


@router.get("/bottlenecks")
def get_bottlenecks(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.bottlenecks(_ctx(db, f), p)


@router.get("/rework")
def get_rework(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.rework(_ctx(db, f), p)


@router.get("/flow")
def get_flow(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.flow(_ctx(db, f), p)


@router.get("/framework")
def get_framework(db: Session = Depends(get_db), f: P.Filters = Depends(filters), p: P.Params = Depends(params)):
    return P.framework(db, _ctx(db, f), p)
