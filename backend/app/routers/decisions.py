"""Decision Support (Milestone 4).
Read: any signed-in role. Run analysis and review: Administrator, Project Manager, Operations Manager.
Nothing here changes assignments, task statuses or project data."""
import json
from dataclasses import asdict
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .. import decisions as D
from .. import models as m
from ..database import get_db
from ..deps import get_current_user, require_roles

router = APIRouter(prefix="/api/decisions", tags=["decisions"], dependencies=[Depends(get_current_user)])
REVIEWERS = require_roles("Administrator", "Project Manager", "Operations Manager")


class ScanBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    blocked_days: float = Field(5.0, gt=0, le=365)
    handoff_hours: float = Field(48.0, gt=0, le=2000)
    overdue_min_days: int = Field(1, ge=0, le=365)
    overload_pct: float = Field(100.0, ge=50, le=500)
    underutilised_pct: float = Field(50.0, ge=0, le=100)
    weeks: int = Field(4, ge=1, le=26)
    progress_gap_pts: float = Field(25.0, ge=0, le=100)
    overdue_share_pct: float = Field(25.0, ge=0, le=100)
    milestone_overdue_days: int = Field(1, ge=0, le=365)
    min_project_tasks: int = Field(4, ge=1, le=1000)
    rework_reason_share_pct: float = Field(40.0, ge=1, le=100)

    @model_validator(mode="after")
    def _order(self):
        if self.underutilised_pct >= self.overload_pct:
            raise ValueError("underutilised_pct must be below overload_pct")
        return self


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["Open", "Acknowledged", "Actioned", "Dismissed"]
    note: Optional[str] = Field(None, max_length=1000)


def _users(db: Session) -> dict:
    return {u.id: u.full_name for u in db.query(m.User)}


def _last_scan(db: Session, users: dict) -> Optional[dict]:
    s = db.query(m.DecisionScan).order_by(m.DecisionScan.run_at.desc(), m.DecisionScan.id.desc()).first()
    if not s:
        return None
    return dict(id=s.id, run_at=s.run_at.isoformat(), run_by=users.get(s.run_by_user_id), created=s.created, updated=s.updated,
                resolved=s.resolved, total_open=s.total_open, params=json.loads(s.params_json), skipped=json.loads(s.skipped_json or "[]"))


@router.get("/rules")
def rules():
    return dict(rules=D.RULES, defaults=asdict(D.DParams()),
                principles=["Every rule is a stated threshold on recorded data; there is no machine learning or prediction.",
                            "Recommendations are advisory. Nothing is changed automatically; a person reviews each one.",
                            "Each recommendation lists its evidence, the KPI and formula, and the records it was derived from."])


@router.get("")
def list_recommendations(db: Session = Depends(get_db), status: Optional[str] = None, severity: Optional[str] = None,
                         rule_code: Optional[str] = None, category: Optional[str] = None, project_id: Optional[int] = None,
                         team_id: Optional[int] = None, entity_type: Optional[str] = None, q: Optional[str] = None,
                         include_resolved: bool = False):
    query = db.query(m.Recommendation).filter(m.Recommendation.fingerprint.isnot(None))
    if status:
        wanted = [x.strip() for x in status.split(",")]
        bad = [x for x in wanted if x not in m.RECOMMENDATION_STATUSES]
        if bad:
            raise HTTPException(422, f"unknown status: {', '.join(bad)}")
        query = query.filter(m.Recommendation.status.in_(wanted))
    elif not include_resolved:
        query = query.filter(m.Recommendation.status != "Resolved")
    if severity:
        if severity not in D.SEVERITIES:
            raise HTTPException(422, f"severity must be one of {', '.join(D.SEVERITIES)}")
        query = query.filter(m.Recommendation.severity == severity)
    for col, val in ((m.Recommendation.rule_code, rule_code), (m.Recommendation.category, category), (m.Recommendation.project_id, project_id),
                     (m.Recommendation.team_id, team_id), (m.Recommendation.entity_type, entity_type)):
        if val is not None:
            query = query.filter(col == val)
    if q:
        like = f"%{q.lower()}%"
        from sqlalchemy import func
        query = query.filter(or_(func.lower(m.Recommendation.issue).like(like), func.lower(m.Recommendation.entity_label).like(like)))
    rows = query.all()
    order = {"Open": 0, "Acknowledged": 1, "Actioned": 2, "Dismissed": 3, "Resolved": 4}
    rows.sort(key=lambda r: (-D.SEVERITIES.index(r.severity), order.get(r.status, 9), r.id))
    users = _users(db)
    items = [D.to_dict(r, users) for r in rows]
    count = lambda key: {k: sum(1 for i in items if i[key] == k) for k in sorted({i[key] for i in items})}
    return dict(items=items, summary=dict(total=len(items), by_severity=count("severity"), by_status=count("status"), by_category=count("category")),
                last_scan=_last_scan(db, users))


@router.post("/scan")
def scan(body: Optional[ScanBody] = None, db: Session = Depends(get_db), user: m.User = Depends(REVIEWERS)):
    p = D.DParams(**(body or ScanBody()).model_dump())
    return D.run_scan(db, p, user)


@router.get("/{rec_id}")
def get_one(rec_id: int, db: Session = Depends(get_db)):
    rec = db.get(m.Recommendation, rec_id)
    if rec is None or rec.fingerprint is None:
        raise HTTPException(404, f"Recommendation {rec_id} not found")
    return D.to_dict(rec, _users(db))


@router.post("/{rec_id}/review")
def review(rec_id: int, body: ReviewBody, db: Session = Depends(get_db), user: m.User = Depends(REVIEWERS)):
    rec = db.get(m.Recommendation, rec_id)
    if rec is None or rec.fingerprint is None:
        raise HTTPException(404, f"Recommendation {rec_id} not found")
    try:
        D.review(db, rec, body.status, body.note, user)
    except D.ReviewError as e:
        raise HTTPException(409 if rec.status == "Resolved" else 422, str(e))
    return D.to_dict(rec, _users(db))
