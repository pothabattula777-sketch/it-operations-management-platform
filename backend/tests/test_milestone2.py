"""Milestone 2 API tests. Run: pytest -q  (in-memory SQLite; your PostgreSQL data is never touched)."""
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models as m
from app.database import Base, get_db
from app.main import app
from app.seed import seed

PW = "Demo@1234"
TODAY = date.today()


@pytest.fixture()
def env():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng, expire_on_commit=False)
    s = Session(); seed(s); s.close()

    def _db():
        d = Session()
        try:
            yield d
        finally:
            d.close()
    app.dependency_overrides[get_db] = _db
    c = TestClient(app)
    c.session_factory = Session
    yield c
    app.dependency_overrides.clear()


def H(c, user):
    r = c.post("/api/auth/login", data={"username": user, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def new_project(c, h, **kw):
    body = dict(code="NEW-1", name="New project", start_date=str(TODAY), expected_end_date=str(TODAY + timedelta(days=30)))
    body.update(kw)
    return c.post("/api/projects", json=body, headers=h)


def new_task(c, h, pid, **kw):
    body = dict(project_id=pid, title="Write tests", estimated_hours=10)
    body.update(kw)
    return c.post("/api/tasks", json=body, headers=h)


def kpi(c, h, key):
    d = c.get("/api/overview", headers=h).json()
    return next(k["value"] for k in d["kpis"] if k["key"] == key)


# ---------------- authentication & roles ----------------
def test_auth_required_and_bad_login(env):
    assert env.get("/api/projects").status_code == 401
    assert env.get("/api/tasks").status_code == 401
    assert env.post("/api/auth/login", data={"username": "pm", "password": "wrong"}).status_code == 400
    assert env.get("/api/projects", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_no_password_in_responses(env):
    r = env.get("/api/users", headers=H(env, "admin"))
    assert r.status_code == 200 and "password" not in r.text.lower() and "hash" not in r.text.lower()
    assert "password" not in env.get("/api/auth/me", headers=H(env, "pm")).text.lower()


def test_role_matrix(env):
    ops, lead, pm, admin = (H(env, u) for u in ("opsmanager", "teamlead", "pm", "admin"))
    assert new_project(env, ops).status_code == 403
    assert new_project(env, lead).status_code == 403
    assert env.post("/api/employees", json={}, headers=pm).status_code == 403
    assert env.post("/api/teams", json={"name": "X"}, headers=pm).status_code == 403
    assert env.post("/api/tasks/1/status", json={"status": "Blocked"}, headers=ops).status_code == 403
    assert env.put("/api/tasks/1", json={"title": "x"}, headers=lead).status_code == 403
    assert new_project(env, pm).status_code == 201
    assert env.post("/api/teams", json={"name": "Platform"}, headers=admin).status_code == 201


# ---------------- projects ----------------
def test_project_crud_and_non_demo(env):
    pm = H(env, "pm")
    r = new_project(env, pm, manager_id=14, description="d")
    assert r.status_code == 201 and r.json()["is_demo"] is False and r.json()["manager_id"] == 14
    pid = r.json()["id"]
    assert env.get(f"/api/projects/{pid}", headers=pm).json()["description"] == "d"
    r = env.put(f"/api/projects/{pid}", json={"status": "Active", "priority": "High", "name": "Renamed"}, headers=pm)
    assert r.status_code == 200 and (r.json()["status"], r.json()["priority"], r.json()["name"]) == ("Active", "High", "Renamed")
    assert env.get("/api/projects/9999", headers=pm).status_code == 404


def test_project_validation(env):
    pm = H(env, "pm")
    assert env.post("/api/projects", json={"name": "x"}, headers=pm).status_code == 422          # required fields
    assert new_project(env, pm, expected_end_date=str(TODAY - timedelta(days=1))).status_code == 422
    assert new_project(env, pm, status="Bogus").status_code == 422
    assert new_project(env, pm, is_demo=True).status_code == 422                                  # cannot inject flags
    assert new_project(env, pm, manager_id=9999).status_code == 422
    assert new_project(env, pm, code="prj-001").status_code == 409                                # case-insensitive duplicate
    pid = new_project(env, pm).json()["id"]
    assert env.put(f"/api/projects/{pid}", json={"expected_end_date": str(TODAY - timedelta(days=5))}, headers=pm).status_code == 422
    assert env.put(f"/api/projects/{pid}", json={"name": None}, headers=pm).status_code == 422


def test_inactive_manager_rejected(env):
    admin, pm = H(env, "admin"), H(env, "pm")
    eid = env.post("/api/employees", json=dict(employee_code="E100", name="Idle", designation="Dev", team_id=2,
                                               is_active=False), headers=admin).json()["id"]
    assert new_project(env, pm, manager_id=eid).status_code == 422


def test_project_completion_blocked_by_open_tasks(env):
    pm = H(env, "pm")
    r = env.put("/api/projects/2", json={"status": "Completed"}, headers=pm)   # PRJ-002 has open tasks
    assert r.status_code == 409


def test_project_archive_restore_and_kpis(env):
    pm = H(env, "pm")
    before_p, before_t = kpi(env, pm, "total_projects"), kpi(env, pm, "total_tasks")
    n = env.get("/api/projects/2", headers=pm).json()["tasks"]
    assert env.post("/api/projects/2/archive", headers=pm).status_code == 200
    assert all(p["id"] != 2 for p in env.get("/api/projects", headers=pm).json())
    assert any(p["id"] == 2 for p in env.get("/api/projects?include_archived=true", headers=pm).json())
    assert kpi(env, pm, "total_projects") == before_p - 1 and kpi(env, pm, "total_tasks") == before_t - n
    assert env.put("/api/projects/2", json={"name": "x"}, headers=pm).status_code == 409   # archived = read only
    assert new_task(env, pm, 2).status_code == 409
    env.post("/api/projects/2/restore", headers=pm)
    assert kpi(env, pm, "total_tasks") == before_t


def test_project_delete_rules(env):
    pm, admin = H(env, "pm"), H(env, "admin")
    assert env.delete("/api/projects/1", headers=admin).status_code == 409                 # demo protected
    pid = new_project(env, pm).json()["id"]
    assert env.delete(f"/api/projects/{pid}", headers=pm).status_code == 403               # admin only
    new_task(env, pm, pid)
    assert env.delete(f"/api/projects/{pid}", headers=admin).status_code == 409            # has tasks
    pid2 = new_project(env, pm, code="EMPTY").json()["id"]
    assert env.delete(f"/api/projects/{pid2}", headers=admin).status_code == 204
    assert env.get(f"/api/projects/{pid2}", headers=pm).status_code == 404


def test_project_members(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    assert env.post(f"/api/projects/{pid}/members", json={"employee_id": 5}, headers=pm).status_code == 201
    assert env.post(f"/api/projects/{pid}/members", json={"employee_id": 5}, headers=pm).status_code == 409
    assert env.post(f"/api/projects/{pid}/members", json={"employee_id": 999}, headers=pm).status_code == 422
    new_task(env, pm, pid, assignee_id=5)
    assert env.delete(f"/api/projects/{pid}/members/5", headers=pm).status_code == 409    # owns open task
    assert env.delete(f"/api/projects/{pid}/members/6", headers=pm).status_code == 404
    assert [x["id"] for x in env.get(f"/api/projects/{pid}", headers=pm).json()["members"]] == [5]


# ---------------- tasks ----------------
def test_task_create_validation_and_history(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    r = new_task(env, pm, pid, assignee_id=5)
    assert r.status_code == 201 and r.json()["is_demo"] is False and r.json()["status"] == "Not Started"
    d = env.get(f"/api/tasks/{r.json()['id']}", headers=pm).json()
    assert len(d["status_history"]) == 1 and d["status_history"][0]["to_status"] == "Not Started"
    assert new_task(env, pm, 9999).status_code == 422
    assert new_task(env, pm, pid, title="").status_code == 422
    assert new_task(env, pm, pid, estimated_hours=-1).status_code == 422
    assert new_task(env, pm, pid, planned_start_date="2026-05-10", due_date="2026-05-01").status_code == 422
    assert new_task(env, pm, pid, assignee_id=999).status_code == 422
    assert env.get("/api/tasks/99999", headers=pm).status_code == 404


def test_status_workflow_and_history(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    tid = new_task(env, pm, pid, assignee_id=5).json()["id"]
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Completed"}, headers=pm).status_code == 409
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Blocked"}, headers=pm).status_code == 409
    assert env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 2, "log_date": str(TODAY)}, headers=pm).status_code == 409
    r = env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm).json()
    assert r["started_at"] and r["stage"] == "Requirement Analysis"
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm).status_code == 409
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Blocked"}, headers=pm).status_code == 200
    d = env.get(f"/api/tasks/{tid}", headers=pm).json()
    assert d["blocked_since"] and d["allowed_transitions"] == ["In Progress"]
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Completed"}, headers=pm).status_code == 409
    env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm)
    r = env.post(f"/api/tasks/{tid}/status", json={"status": "Completed"}, headers=pm).json()
    assert r["completed_at"] and r["completed_at"] >= r["started_at"]
    d = env.get(f"/api/tasks/{tid}", headers=pm).json()
    assert [(h["from_status"], h["to_status"]) for h in d["status_history"]] == [
        (None, "Not Started"), ("Not Started", "In Progress"), ("In Progress", "Blocked"),
        ("Blocked", "In Progress"), ("In Progress", "Completed")]
    assert all(h["exited_at"] for h in d["stage_history"])                 # open stage closed on completion
    r = env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm).json()   # reopen
    assert r["completed_at"] is None
    assert len(env.get(f"/api/tasks/{tid}", headers=pm).json()["status_history"]) == 6   # history preserved


def test_log_effort(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    tid = new_task(env, pm, pid, assignee_id=5, estimated_hours=10).json()["id"]
    env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm)
    r = env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 3.5, "log_date": str(TODAY)}, headers=pm)
    assert r.status_code == 201 and r.json()["actual_hours"] == 3.5 and r.json()["remaining_hours"] == 6.5
    env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 1.5, "log_date": str(TODAY)}, headers=pm)
    d = env.get(f"/api/tasks/{tid}", headers=pm).json()
    assert d["actual_hours"] == 5.0 and sum(w["hours"] for w in d["work_logs"]) == 5.0
    assert d["stage_history"][0]["work_started_at"] is not None          # waiting ended at first real work
    assert env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 0, "log_date": str(TODAY)}, headers=pm).status_code == 422
    assert env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 30, "log_date": str(TODAY)}, headers=pm).status_code == 422
    fut = str(TODAY + timedelta(days=2))
    assert env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 1, "log_date": fut}, headers=pm).status_code == 422


def test_task_update_archive_delete(env):
    pm, admin = H(env, "pm"), H(env, "admin")
    pid = new_project(env, pm).json()["id"]
    tid = new_task(env, pm, pid).json()["id"]
    r = env.put(f"/api/tasks/{tid}", json={"priority": "Critical", "estimated_hours": 22, "due_date": str(TODAY + timedelta(days=9))}, headers=pm)
    assert r.status_code == 200 and r.json()["priority"] == "Critical" and r.json()["estimated_hours"] == 22
    assert env.put(f"/api/tasks/{tid}", json={"project_id": 9999}, headers=pm).status_code == 422
    before = kpi(env, pm, "total_tasks")
    env.post(f"/api/tasks/{tid}/archive", headers=pm)
    assert kpi(env, pm, "total_tasks") == before - 1
    assert all(t["id"] != tid for t in env.get("/api/tasks", headers=pm).json())
    assert env.put(f"/api/tasks/{tid}", json={"title": "x"}, headers=pm).status_code == 409
    env.post(f"/api/tasks/{tid}/restore", headers=pm)
    assert env.delete(f"/api/tasks/{tid}", headers=pm).status_code == 403
    assert env.delete(f"/api/tasks/{tid}", headers=admin).status_code == 204
    assert env.get(f"/api/tasks/{tid}", headers=pm).status_code == 404
    t2 = new_task(env, pm, pid).json()["id"]
    env.post(f"/api/tasks/{t2}/status", json={"status": "In Progress"}, headers=pm)
    assert env.delete(f"/api/tasks/{t2}", headers=admin).status_code == 409     # has history
    demo_open = next(t for t in env.get("/api/tasks", headers=pm).json() if t["is_demo"] and t["status"] == "Not Started")
    assert env.delete(f"/api/tasks/{demo_open['id']}", headers=admin).status_code == 409   # demo protected


def test_task_filters_and_summary(env):
    pm = H(env, "pm")
    s = env.get("/api/tasks/summary", headers=pm).json()
    assert s["total"] == 50 and s["pending"] + s["completed"] == 50 and s["blocked"] == 5 and s["unassigned"] == 2
    assert len(env.get("/api/tasks?unassigned=true", headers=pm).json()) == 2
    assert len(env.get("/api/tasks?status=Blocked", headers=pm).json()) == 5
    assert len(env.get("/api/tasks?overdue=true", headers=pm).json()) == s["overdue"]
    assert all(t["overdue"] for t in env.get("/api/tasks?overdue=true", headers=pm).json())
    assert all(t["project_id"] == 3 for t in env.get("/api/tasks?project_id=3", headers=pm).json())


# ---------------- assignment ----------------
def test_assignment_rules(env):
    pm, lead = H(env, "pm"), H(env, "teamlead")           # lead = Karthik, team "Application Development" (id 2)
    pid = new_project(env, pm).json()["id"]
    tid = new_task(env, pm, pid).json()["id"]
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 9999}, headers=pm).status_code == 422
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 6}, headers=pm).json()["assignee"] == "Arjun Mehta"
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 7}, headers=lead).status_code == 200    # same team
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 10}, headers=lead).status_code == 403   # QA member
    env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 10}, headers=pm)                                # PM may
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 6}, headers=lead).status_code == 403    # task held by QA
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": None}, headers=pm).json()["assignee"] is None
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 6}, headers=H(env, "opsmanager")).status_code == 403


def test_cannot_reassign_completed_or_to_inactive(env):
    pm, admin = H(env, "pm"), H(env, "admin")
    done = next(t for t in env.get("/api/tasks?status=Completed", headers=pm).json())
    assert env.put(f"/api/tasks/{done['id']}/assignee", json={"assignee_id": 6}, headers=pm).status_code == 409
    eid = env.post("/api/employees", json=dict(employee_code="E200", name="Leaver", designation="Dev", team_id=2),
                   headers=admin).json()["id"]
    env.put(f"/api/employees/{eid}", json={"is_active": False}, headers=admin)
    pid = new_project(env, pm).json()["id"]
    tid = new_task(env, pm, pid).json()["id"]
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": eid}, headers=pm).status_code == 422


def test_overload_detected_and_warned(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    r = env.post("/api/employees", json=dict(employee_code="E300", name="Loaded", designation="Dev", team_id=2,
                                             weekly_capacity_hours=10), headers=H(env, "admin"))
    eid = r.json()["id"]
    due = str(TODAY + timedelta(days=7))
    res = new_task(env, pm, pid, assignee_id=eid, estimated_hours=60, due_date=due).json()   # 60h vs 10h*4 = 40h
    assert any("Loaded" in w for w in res["warnings"])
    wl = env.get("/api/workload?weeks=4", headers=pm).json()
    row = next(e for e in wl["employees"] if e["employee_id"] == eid)
    assert row["assigned_hours"] == 60 and row["capacity_hours"] == 40 and row["utilisation_pct"] == 150.0
    assert row["status"] == "Overloaded"
    assert wl["unassigned"]["tasks"] == env.get("/api/tasks/summary", headers=pm).json()["unassigned"]
    assert "productivity" in wl["definition"]["limitations"]


def test_workload_window_and_exclusions(env):
    pm = H(env, "pm")
    pid = new_project(env, pm).json()["id"]
    eid = env.post("/api/employees", json=dict(employee_code="E301", name="Window", designation="Dev", team_id=2,
                                               weekly_capacity_hours=40), headers=H(env, "admin")).json()["id"]
    new_task(env, pm, pid, assignee_id=eid, estimated_hours=20, due_date=str(TODAY + timedelta(days=3)))     # in window
    new_task(env, pm, pid, assignee_id=eid, estimated_hours=50, due_date=str(TODAY + timedelta(days=90)))    # outside
    new_task(env, pm, pid, assignee_id=eid, estimated_hours=30)                                              # undated
    row = next(e for e in env.get("/api/workload?weeks=2", headers=pm).json()["employees"] if e["employee_id"] == eid)
    assert row["assigned_hours"] == 20 and row["capacity_hours"] == 80 and row["utilisation_pct"] == 25.0
    assert row["undated_tasks"] == 1 and row["status"] == "Underutilised"


# ---------------- workforce ----------------
def test_employee_crud_and_validation(env):
    admin = H(env, "admin")
    body = dict(employee_code="E400", name="New Hire", designation="QA", team_id=3, skills="Selenium",
                weekly_capacity_hours=36)
    r = env.post("/api/employees", json=body, headers=admin)
    assert r.status_code == 201 and r.json()["is_demo"] is False and r.json()["team"] == "Quality Assurance"
    eid = r.json()["id"]
    assert env.post("/api/employees", json=body, headers=admin).status_code == 409                   # duplicate code
    assert env.post("/api/employees", json=dict(body, employee_code="E401", team_id=99), headers=admin).status_code == 404
    assert env.post("/api/employees", json=dict(body, employee_code="E402", weekly_capacity_hours=0), headers=admin).status_code == 422
    assert env.post("/api/employees", json=dict(body, employee_code="E403", weekly_capacity_hours=120), headers=admin).status_code == 422
    assert env.post("/api/employees", json={"name": "x"}, headers=admin).status_code == 422
    r = env.put(f"/api/employees/{eid}", json={"team_id": 2, "weekly_capacity_hours": 30, "skills": "Python"}, headers=admin)
    assert r.json()["team"] == "Application Development" and r.json()["weekly_capacity_hours"] == 30
    assert env.put(f"/api/employees/{eid}", json={"employee_code": "EMP001"}, headers=admin).status_code == 409
    assert env.put("/api/employees/9999", json={"name": "x"}, headers=admin).status_code == 404


def test_deactivation_protection(env):
    admin = H(env, "admin")
    busy = next(e for e in env.get("/api/workload", headers=admin).json()["employees"] if e["open_tasks"] > 0)
    assert env.put(f"/api/employees/{busy['employee_id']}", json={"is_active": False}, headers=admin).status_code == 409
    free = env.post("/api/employees", json=dict(employee_code="E500", name="Free", designation="Dev", team_id=2),
                    headers=admin).json()["id"]
    assert env.put(f"/api/employees/{free}", json={"is_active": False}, headers=admin).json()["is_active"] is False
    assert all(e["employee_id"] != free for e in env.get("/api/workload", headers=admin).json()["employees"])
    assert env.put(f"/api/employees/{free}", json={"is_active": True}, headers=admin).json()["is_active"] is True


def test_employee_detail_no_productivity_score(env):
    d = env.get("/api/employees/5", headers=H(env, "teamlead")).json()
    assert d["allocated"]["open_tasks"] == len(d["open_tasks"])
    flat = str(d).lower()
    assert "productivity_score" not in flat and "score" not in flat
    assert "work_logs" not in d                      # no per-person effort surveillance


def test_teams(env):
    admin = H(env, "admin")
    assert env.post("/api/teams", json={"name": "Data"}, headers=admin).json()["is_demo"] is False
    assert env.post("/api/teams", json={"name": "data"}, headers=admin).status_code == 409
    assert len(env.get("/api/teams", headers=admin).json()) == 6


# ---------------- demo vs user-entered, integrity ----------------
def test_demo_vs_user_records_and_kpis(env):
    pm = H(env, "pm")
    c0 = env.get("/api/overview", headers=pm).json()["data_composition"]
    assert c0["user_entered_tasks"] == 0 and c0["demo_tasks"] == 50
    pid = new_project(env, pm).json()["id"]
    new_task(env, pm, pid, due_date=str(TODAY - timedelta(days=2)))     # overdue user task
    d = env.get("/api/overview", headers=pm).json()
    assert d["data_composition"] == dict(c0, user_entered_tasks=1)
    assert kpi(env, pm, "total_tasks") == 51 and kpi(env, pm, "total_projects") == 6
    assert all(p["is_demo"] is False for p in env.get("/api/projects", headers=pm).json() if p["id"] == pid)
    S = env.session_factory()
    assert S.query(m.Task).filter(m.Task.is_demo.is_(False)).count() == 1
    assert S.query(m.TaskStatusHistory).filter(m.TaskStatusHistory.is_demo.is_(False)).count() == 1
    S.close()


def test_status_history_integrity_after_edits(env):
    pm = H(env, "pm")
    t = next(t for t in env.get("/api/tasks?status=Completed", headers=pm).json())
    before = env.get(f"/api/tasks/{t['id']}", headers=pm).json()
    env.put(f"/api/tasks/{t['id']}", json={"title": "Edited title", "priority": "Low"}, headers=pm)
    after = env.get(f"/api/tasks/{t['id']}", headers=pm).json()
    assert after["status_history"] == before["status_history"] and after["stage_history"] == before["stage_history"]
    assert after["actual_hours"] == before["actual_hours"] and after["title"] == "Edited title"
