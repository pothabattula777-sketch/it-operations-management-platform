"""Reports (Milestone 4): preview as JSON, export as CSV or PDF. Read-only; any signed-in role."""
from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .. import reports as R
from ..database import get_db
from ..deps import get_current_user

router = APIRouter(prefix="/api/reports", tags=["reports"], dependencies=[Depends(get_current_user)])


def rfilters(project_id: Optional[int] = None, team_id: Optional[int] = None, employee_id: Optional[int] = None,
             date_from: Optional[date] = None, date_to: Optional[date] = None, weeks: int = Query(4, ge=1, le=26)) -> R.RFilters:
    return R.RFilters(project_id, team_id, employee_id, date_from, date_to, weeks)


def _build(db: Session, rid: str, f: R.RFilters) -> dict:
    try:
        return R.build_report(db, rid, f)
    except KeyError:
        raise HTTPException(404, f"Unknown report '{rid}'")
    except R.ReportError as e:
        raise HTTPException(422, str(e))


@router.get("")
def catalogue():
    return dict(reports=R.CATALOGUE)


@router.get("/{rid}")
def preview(rid: str, db: Session = Depends(get_db), f: R.RFilters = Depends(rfilters)):
    rep = _build(db, rid, f)
    rep["sections"] = [dict(s, key=R.section_key(i, s)) for i, s in enumerate(rep["sections"])]
    return rep


@router.get("/{rid}/export")
def export(rid: str, format: Literal["csv", "pdf"] = "csv", section: Optional[str] = None, db: Session = Depends(get_db),
           f: R.RFilters = Depends(rfilters)):
    rep = _build(db, rid, f)
    stamp = datetime.fromisoformat(rep["generated_at"]).strftime("%Y%m%d")
    if format == "pdf":
        if section:
            raise HTTPException(422, "section applies to CSV export only")
        return Response(R.to_pdf(rep), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{rid}_{stamp}.pdf"'})
    try:
        data = R.to_csv(rep, section)
    except R.ReportError as e:
        raise HTTPException(422, str(e))
    name = f"{rid}_{section}_{stamp}.csv" if section else f"{rid}_{stamp}.csv"
    return Response(data, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})
