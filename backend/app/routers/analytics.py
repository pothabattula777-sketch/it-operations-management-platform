"""Operational Analytics (Milestone 4). Read-only; any signed-in role."""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import analytics as A
from ..database import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)])


def afilters(project_id: Optional[int] = None, team_id: Optional[int] = None, employee_id: Optional[int] = None,
             date_from: Optional[date] = None, date_to: Optional[date] = None,
             granularity: Literal["week", "month"] = "week", weeks: int = Query(4, ge=1, le=26)) -> A.AFilters:
    return A.AFilters(project_id, team_id, employee_id, date_from, date_to, granularity, weeks)


@router.get("")
def get_analytics(db: Session = Depends(get_db), f: A.AFilters = Depends(afilters)):
    try:
        return A.analytics(db, f)
    except A.AnalyticsError as e:
        raise HTTPException(422, str(e))
