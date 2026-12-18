"""Admin-only user listing. Passwords/hashes are never returned."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import models as m
from ..database import get_db
from ..deps import require_roles

router = APIRouter(prefix="/api", tags=["users"])


@router.get("/users", dependencies=[Depends(require_roles("Administrator"))])
def users(db: Session = Depends(get_db)):
    return [dict(id=u.id, username=u.username, full_name=u.full_name, role=u.role, is_active=u.is_active)
            for u in db.query(m.User).order_by(m.User.id)]
