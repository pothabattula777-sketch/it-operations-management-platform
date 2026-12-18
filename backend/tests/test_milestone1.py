"""Run:  pytest -q   (uses an in-memory SQLite DB, never touches your PostgreSQL data)"""
from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models as m
from app.database import Base
from app.kpis import compute_overview
from app.seed import seed


def _session():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    return sessionmaker(bind=eng, expire_on_commit=False)()


@pytest.fixture(scope="module")
def db():
    s = _session()
    seed(s, now=datetime(2026, 11, 17, 12, 0, 0))
    yield s
    s.close()


def test_counts(db):
    assert db.query(m.Project).count() == 5
    assert db.query(m.Employee).count() == 15
    assert 40 <= db.query(m.Task).count() <= 60
    assert db.query(m.ReworkRecord).count() > 0
    assert db.query(m.Task).filter(m.Task.is_demo.is_(False)).count() == 0


def test_status_mix(db):
    kp = {k["key"]: k for k in compute_overview(db, today=date(2026, 11, 17))["kpis"]}
    assert kp["overdue_tasks"]["value"] > 0 and kp["blocked_tasks"]["value"] > 0
    assert kp["completed_tasks"]["value"] + kp["pending_tasks"]["value"] == kp["total_tasks"]["value"]


def test_stage_history_consistent(db):
    now = datetime(2026, 11, 17, 12, 0, 0)
    for h in db.query(m.TaskStageHistory):
        assert h.work_started_at is None or h.work_started_at >= h.entered_at
        assert h.exited_at is None or h.exited_at >= (h.work_started_at or h.entered_at)
        assert h.entered_at <= now and (h.exited_at or h.entered_at) <= now
    for t in db.query(m.Task).filter(m.Task.status == "Completed"):
        rows = db.query(m.TaskStageHistory).filter_by(task_id=t.id).order_by(m.TaskStageHistory.entered_at).all()
        assert {r.stage_id for r in rows} == {1, 2, 3, 4}
        for a, b in zip(rows, rows[1:]):
            assert a.exited_at is not None and b.entered_at == a.exited_at  # no gaps, no overlaps
        assert t.completed_at == rows[-1].exited_at


def test_worklogs_match_actual_hours(db):
    for t in db.query(m.Task):
        s = db.query(func.coalesce(func.sum(m.WorkLog.hours), 0)).filter(m.WorkLog.task_id == t.id).scalar()
        assert abs(s - t.actual_hours) < 0.05, t.title


def test_rework_has_matching_stage_rows(db):
    for r in db.query(m.ReworkRecord):
        assert db.query(m.TaskStageHistory).filter_by(task_id=r.task_id, is_rework=True).count() == 2


def test_kpi_known_records():
    """Hand-built records with a known answer: 2 of 3 completed tasks were on time -> 66.7%."""
    s = _session()
    s.add(m.Project(id=1, code="X", name="X", status="Active", priority="Low",
                    start_date=date(2026, 1, 1), expected_end_date=date(2026, 6, 1)))
    def task(i, status, due, done):
        s.add(m.Task(id=i, project_id=1, title=f"t{i}", status=status, due_date=due,
                     completed_at=done, started_at=datetime(2026, 1, 2) if done else None))
    task(1, "Completed", date(2026, 2, 10), datetime(2026, 2, 10, 17))   # on time (same day)
    task(2, "Completed", date(2026, 2, 10), datetime(2026, 2, 9))        # on time
    task(3, "Completed", date(2026, 2, 10), datetime(2026, 2, 12))       # late
    task(4, "Completed", None, datetime(2026, 2, 12))                    # no due date -> excluded
    task(5, "In Progress", date(2026, 3, 1), None)                       # overdue as of Mar 5
    task(6, "Blocked", date(2026, 4, 1), None)                           # not overdue
    s.commit()
    r = compute_overview(s, today=date(2026, 3, 5))
    k = {x["key"]: x for x in r["kpis"]}
    assert k["on_time_rate"]["value"] == 66.7 and k["on_time_rate"]["denominator"] == 3
    assert "excluded" in k["on_time_rate"]["note"]
    assert k["overdue_tasks"]["value"] == 1 and k["pending_tasks"]["value"] == 2


def test_kpi_division_by_zero():
    s = _session()
    r = compute_overview(s)
    k = {x["key"]: x for x in r["kpis"]}
    assert k["on_time_rate"]["value"] is None and k["total_tasks"]["value"] == 0
