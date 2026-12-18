"""Tasks + Workforce CRUD tests (edit, archive/restore, assignment, employees, deactivate/reactivate, permissions,
validation, history preservation). Run: pytest -q"""
from datetime import date, timedelta

import pytest

from app import models as m
from tests.support import headers as H
from tests.support import make_env

TODAY = date.today()
D = lambda n: str(TODAY + timedelta(days=n))


@pytest.fixture()
def env():
    from app.main import app
    c, eng = make_env()
    yield c
    app.dependency_overrides.clear()
    eng.dispose()


def new_project(c, code="CRUD-1"):
    r = c.post("/api/projects", json=dict(code=code, name=f"P {code}", start_date=D(-5), expected_end_date=D(60)),
               headers=H(c, "pm"))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def new_task(c, pid, **kw):
    body = dict(project_id=pid, title="Task A", estimated_hours=10, priority="Medium")
    body.update(kw)
    r = c.post("/api/tasks", json=body, headers=H(c, "pm"))
    assert r.status_code == 201, r.text
    return r.json()["id"]


def new_emp(c, code="E900", **kw):
    body = dict(employee_code=code, name="Test Person", designation="Developer", team_id=2, skills="Python",
                weekly_capacity_hours=40)
    body.update(kw)
    return c.post("/api/employees", json=body, headers=H(c, "admin"))


def history(c, tid):
    d = c.get(f"/api/tasks/{tid}", headers=H(c, "pm")).json()
    return {k: d[k] for k in ("status_history", "stage_history", "work_logs", "rework", "actual_hours")}


def start(c, tid):
    assert c.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=H(c, "pm")).status_code == 200


# =============================== TASKS: EDIT ===============================
def test_task_edit_every_field_and_clear_dates(env):
    pid, pid2 = new_project(env), new_project(env, "CRUD-2")
    tid = new_task(env, pid, planned_start_date=D(0), due_date=D(10))
    r = env.put(f"/api/tasks/{tid}", headers=H(env, "pm"), json=dict(
        title="Renamed", description="New text", priority="Critical", estimated_hours=33.5,
        planned_start_date=D(1), due_date=D(20), project_id=pid2))
    assert r.status_code == 200, r.text
    d = env.get(f"/api/tasks/{tid}", headers=H(env, "admin")).json()
    assert (d["title"], d["description"], d["priority"], d["estimated_hours"], d["planned_start_date"], d["due_date"],
            d["project_id"]) == ("Renamed", "New text", "Critical", 33.5, D(1), D(20), pid2)
    r = env.put(f"/api/tasks/{tid}", json={"due_date": None, "planned_start_date": None, "description": None}, headers=H(env, "pm"))
    assert r.status_code == 200 and r.json()["due_date"] is None and r.json()["planned_start_date"] is None
    assert r.json()["title"] == "Renamed"                      # untouched fields stay


def test_task_edit_validation(env):
    pid = new_project(env); tid = new_task(env, pid, planned_start_date=D(5), due_date=D(15))
    pm = H(env, "pm"); put = lambda body: env.put(f"/api/tasks/{tid}", json=body, headers=pm)
    assert put({"title": ""}).status_code == 422
    assert put({"title": "   "}).status_code == 422
    assert put({"title": "x" * 201}).status_code == 422
    assert put({"estimated_hours": -1}).status_code == 422
    assert put({"estimated_hours": 10001}).status_code == 422
    assert put({"priority": "Urgent"}).status_code == 422
    assert put({"due_date": D(1)}).status_code == 422           # earlier than the EXISTING start date (merged check)
    assert put({"planned_start_date": D(30)}).status_code == 422  # later than existing due date
    assert put({"due_date": "not-a-date"}).status_code == 422
    assert put({"project_id": None}).status_code == 422
    assert put({"title": None}).status_code == 422
    assert put({"project_id": 9999}).status_code == 422
    assert put({"status": "Completed"}).status_code == 422      # status is not editable here (validated workflow only)
    assert put({"is_demo": True}).status_code == 422
    assert put({"assignee_id": 5}).status_code == 422           # ownership has its own endpoint
    assert env.put("/api/tasks/999999", json={"title": "x"}, headers=pm).status_code == 404
    assert env.put("/api/tasks/abc", json={"title": "x"}, headers=pm).status_code == 422
    d = env.get(f"/api/tasks/{tid}", headers=pm).json()
    assert d["title"] == "Task A" and d["due_date"] == D(15)    # nothing was half-applied


def test_task_edit_permissions(env):
    pid = new_project(env); tid = new_task(env, pid)
    body = {"title": "Changed by role"}
    assert env.put(f"/api/tasks/{tid}", json=body).status_code == 401
    assert env.put(f"/api/tasks/{tid}", json=body, headers=H(env, "opsmanager")).status_code == 403
    assert env.put(f"/api/tasks/{tid}", json=body, headers=H(env, "teamlead")).status_code == 403
    assert env.put(f"/api/tasks/{tid}", json=body, headers=H(env, "pm")).status_code == 200
    assert env.put(f"/api/tasks/{tid}", json={"title": "By admin"}, headers=H(env, "admin")).status_code == 200
    assert env.post("/api/tasks", json=dict(project_id=pid, title="x"), headers=H(env, "teamlead")).status_code == 403


def test_edit_never_touches_history_stage_or_worklogs(env):
    pm = H(env, "pm")
    # a demo task with stage history, work logs and a rework record
    rw = env.session_factory().query(m.ReworkRecord).first().task_id
    open_t = next(t for t in env.get("/api/tasks?status=In Progress", headers=pm).json() if t["actual_hours"] > 0)["id"]
    for tid in (rw, open_t):
        before = history(env, tid)
        assert before["work_logs"] and before["stage_history"] and before["status_history"]
        assert env.put(f"/api/tasks/{tid}", headers=pm, json=dict(title="Edited", priority="Low", estimated_hours=99,
                                                                  due_date=D(40))).status_code == 200
        assert history(env, tid) == before
        env.post(f"/api/tasks/{tid}/archive", headers=pm); env.post(f"/api/tasks/{tid}/restore", headers=pm)
        assert history(env, tid) == before


# =============================== TASKS: STATUS / ASSIGNMENT ===============================
def test_team_lead_status_scope(env):
    pm, lead = H(env, "pm"), H(env, "teamlead")           # Karthik: Application Development (team 2)
    pid = new_project(env)
    own = new_task(env, pid, assignee_id=6)                 # dev team
    other = new_task(env, pid, assignee_id=10)              # QA team
    free = new_task(env, pid)                               # unassigned
    for t in (own, other):
        start(env, t)
    assert env.post(f"/api/tasks/{own}/status", json={"status": "Blocked"}, headers=lead).status_code == 200
    assert env.post(f"/api/tasks/{own}/status", json={"status": "In Progress"}, headers=lead).status_code == 200
    assert env.post(f"/api/tasks/{own}/worklogs", json={"hours": 2, "log_date": str(TODAY)}, headers=lead).status_code == 201
    assert env.post(f"/api/tasks/{other}/status", json={"status": "Blocked"}, headers=lead).status_code == 403
    assert env.post(f"/api/tasks/{other}/worklogs", json={"hours": 2, "log_date": str(TODAY)}, headers=lead).status_code == 403
    assert env.post(f"/api/tasks/{free}/status", json={"status": "In Progress"}, headers=lead).status_code == 403
    assert env.post(f"/api/tasks/{other}/status", json={"status": "Blocked"}, headers=H(env, "opsmanager")).status_code == 403
    assert env.post(f"/api/tasks/{other}/status", json={"status": "Blocked"}, headers=pm).status_code == 200   # PM unrestricted
    assert env.post(f"/api/tasks/{own}/status", json={"status": "Blocked"}).status_code == 401


def test_assignment_edit_flow_keeps_history(env):
    pm, admin = H(env, "pm"), H(env, "admin")
    pid = new_project(env); tid = new_task(env, pid, assignee_id=5); start(env, tid)
    env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 3, "log_date": str(TODAY)}, headers=pm)
    before = history(env, tid)
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 6}, headers=pm).json()["assignee_id"] == 6
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 7}, headers=admin).json()["assignee_id"] == 7
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": None}, headers=pm).json()["assignee"] is None
    assert history(env, tid) == before                       # ownership change rewrites no history or logs
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 9999}, headers=pm).status_code == 422
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": "x"}, headers=pm).status_code == 422
    assert env.put("/api/tasks/999999/assignee", json={"assignee_id": 5}, headers=pm).status_code == 404
    env.post(f"/api/tasks/{tid}/archive", headers=pm)
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": 5}, headers=pm).status_code == 409


def test_status_change_by_role_and_validation(env):
    pid = new_project(env); tid = new_task(env, pid, assignee_id=6)
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Nonsense"}, headers=H(env, "pm")).status_code == 422
    assert env.post(f"/api/tasks/{tid}/status", json={}, headers=H(env, "pm")).status_code == 422
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=H(env, "opsmanager")).status_code == 403
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=H(env, "admin")).status_code == 200
    assert env.post("/api/tasks/999999/status", json={"status": "Blocked"}, headers=H(env, "pm")).status_code == 404


# =============================== TASKS: ARCHIVE / RESTORE ===============================
def test_archive_restore_lifecycle(env):
    pm = H(env, "pm")
    pid = new_project(env); tid = new_task(env, pid, assignee_id=6, estimated_hours=40, due_date=D(5)); start(env, tid)
    env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 4, "log_date": str(TODAY)}, headers=pm)
    wl = lambda: next(e for e in env.get("/api/workload?weeks=4", headers=pm).json()["employees"] if e["employee_id"] == 6)
    kpi_total = lambda: next(k["value"] for k in env.get("/api/overview", headers=pm).json()["kpis"] if k["key"] == "total_tasks")
    before_hist, before_assigned, before_total = history(env, tid), wl()["assigned_hours"], kpi_total()

    r = env.post(f"/api/tasks/{tid}/archive", headers=pm)
    assert r.status_code == 200 and r.json()["is_archived"] is True
    assert env.post(f"/api/tasks/{tid}/archive", headers=pm).status_code == 200            # idempotent
    assert all(t["id"] != tid for t in env.get("/api/tasks", headers=pm).json())
    assert any(t["id"] == tid for t in env.get("/api/tasks?include_archived=true", headers=pm).json())
    assert kpi_total() == before_total - 1 and wl()["assigned_hours"] == before_assigned - 36   # leaves KPIs + workload
    # archived tasks are read-only
    assert env.put(f"/api/tasks/{tid}", json={"title": "x"}, headers=pm).status_code == 409
    assert env.post(f"/api/tasks/{tid}/status", json={"status": "Blocked"}, headers=pm).status_code == 409
    assert env.post(f"/api/tasks/{tid}/worklogs", json={"hours": 1, "log_date": str(TODAY)}, headers=pm).status_code == 409
    assert history(env, tid) == before_hist

    r = env.post(f"/api/tasks/{tid}/restore", headers=pm)
    assert r.status_code == 200 and r.json()["is_archived"] is False
    assert kpi_total() == before_total and wl()["assigned_hours"] == before_assigned
    assert history(env, tid) == before_hist
    assert env.put(f"/api/tasks/{tid}", json={"title": "editable again"}, headers=pm).status_code == 200


def test_archive_restore_permissions_and_missing(env):
    pid = new_project(env); tid = new_task(env, pid)
    for act in ("archive", "restore"):
        assert env.post(f"/api/tasks/{tid}/{act}").status_code == 401
        assert env.post(f"/api/tasks/{tid}/{act}", headers=H(env, "teamlead")).status_code == 403
        assert env.post(f"/api/tasks/{tid}/{act}", headers=H(env, "opsmanager")).status_code == 403
        assert env.post(f"/api/tasks/999999/{act}", headers=H(env, "pm")).status_code == 404
    assert env.post(f"/api/tasks/{tid}/archive", headers=H(env, "admin")).status_code == 200
    assert env.post(f"/api/tasks/{tid}/restore", headers=H(env, "admin")).status_code == 200


def test_restore_blocked_while_project_archived(env):
    pm = H(env, "pm")
    pid = new_project(env); tid = new_task(env, pid)
    env.post(f"/api/tasks/{tid}/archive", headers=pm)
    env.post(f"/api/projects/{pid}/archive", headers=pm)
    r = env.post(f"/api/tasks/{tid}/restore", headers=pm)
    assert r.status_code == 409 and "project is archived" in r.json()["detail"]
    env.post(f"/api/projects/{pid}/restore", headers=pm)
    assert env.post(f"/api/tasks/{tid}/restore", headers=pm).status_code == 200


def test_archived_demo_task_stays_demo(env):
    pm = H(env, "pm")
    t = next(t for t in env.get("/api/tasks", headers=pm).json() if t["is_demo"])
    env.post(f"/api/tasks/{t['id']}/archive", headers=pm); env.post(f"/api/tasks/{t['id']}/restore", headers=pm)
    assert env.get(f"/api/tasks/{t['id']}", headers=pm).json()["is_demo"] is True


# =============================== WORKFORCE: CREATE ===============================
def test_employee_create_persists_and_is_non_demo(env):
    r = new_emp(env, "E901", name="  Asha Rao  ", designation="Analyst", team_id=1, skills="SQL, BI", weekly_capacity_hours=32.5)
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["code"], e["name"], e["designation"], e["team_id"], e["skills"], e["weekly_capacity_hours"], e["is_active"],
            e["is_demo"]) == ("E901", "Asha Rao", "Analyst", 1, "SQL, BI", 32.5, True, False)
    S = env.session_factory()
    row = S.get(m.Employee, e["id"])
    assert row.is_demo is False and row.name == "Asha Rao" and row.team.name == "Business Analysis"
    S.close()
    assert env.get(f"/api/employees/{e['id']}", headers=H(env, "pm")).json()["name"] == "Asha Rao"
    assert new_emp(env, "E902", skills=None).status_code == 201


def test_employee_create_validation(env):
    adm = H(env, "admin")
    assert env.post("/api/employees", json={}, headers=adm).status_code == 422
    assert new_emp(env, "E903", name="   ").status_code == 422
    assert new_emp(env, "E904", designation="").status_code == 422
    assert new_emp(env, "", ).status_code == 422
    assert new_emp(env, "E" * 21).status_code == 422
    for cap in (0, -5, 80.5, 500):
        assert new_emp(env, "E905", weekly_capacity_hours=cap).status_code == 422, cap
    assert new_emp(env, "E906", team_id=9999).status_code == 404
    assert new_emp(env, "E907", is_demo=True).status_code == 422
    assert new_emp(env, "E908", team_id="abc").status_code == 422
    assert new_emp(env, "E909").status_code == 201
    assert new_emp(env, "e909").status_code == 409              # duplicate ID, case-insensitive
    assert new_emp(env, "EMP001").status_code == 409            # clashes with a demo employee
    assert env.session_factory().query(m.Employee).filter(m.Employee.employee_code.in_(["E903", "E904", "E905"])).count() == 0


def test_employee_write_permissions(env):
    body = dict(employee_code="E910", name="X", designation="Y", team_id=2)
    assert env.post("/api/employees", json=body).status_code == 401
    for u in ("pm", "teamlead", "opsmanager"):
        assert env.post("/api/employees", json=body, headers=H(env, u)).status_code == 403, u
        assert env.put("/api/employees/5", json={"name": "Hacked"}, headers=H(env, u)).status_code == 403, u
        assert env.post("/api/teams", json={"name": "T-" + u}, headers=H(env, u)).status_code == 403, u
    assert env.post("/api/employees", json=body, headers=H(env, "admin")).status_code == 201
    assert env.get("/api/employees/5", headers=H(env, "opsmanager")).status_code == 200   # read is allowed


# =============================== WORKFORCE: EDIT ===============================
def test_employee_edit_all_fields(env):
    adm = H(env, "admin"); eid = new_emp(env, "E920").json()["id"]
    r = env.put(f"/api/employees/{eid}", headers=adm, json=dict(
        employee_code="E920X", name="Renamed Person", designation="Senior Developer", team_id=3,
        skills="Go, Rust", weekly_capacity_hours=24))
    assert r.status_code == 200, r.text
    e = env.get(f"/api/employees/{eid}", headers=adm).json()
    assert (e["code"], e["name"], e["designation"], e["team"], e["skills"], e["weekly_capacity_hours"], e["is_demo"]) == (
        "E920X", "Renamed Person", "Senior Developer", "Quality Assurance", "Go, Rust", 24, False)
    assert env.put(f"/api/employees/{eid}", json={"skills": None}, headers=adm).json()["skills"] is None
    assert env.put(f"/api/employees/{eid}", json={"name": "Only name"}, headers=adm).json()["weekly_capacity_hours"] == 24
    assert env.get("/api/employees/1", headers=adm).json()["is_demo"] is True
    assert env.put("/api/employees/1", json={"designation": "Lead BA"}, headers=adm).json()["is_demo"] is True


def test_employee_edit_validation(env):
    adm = H(env, "admin"); eid = new_emp(env, "E930").json()["id"]
    put = lambda b: env.put(f"/api/employees/{eid}", json=b, headers=adm)
    for bad in ({"name": ""}, {"name": None}, {"designation": "  "}, {"weekly_capacity_hours": 0}, {"weekly_capacity_hours": 81},
                {"weekly_capacity_hours": None}, {"team_id": None}, {"employee_code": ""}, {"is_demo": False}, {"id": 3}):
        assert put(bad).status_code == 422, bad
    assert put({"team_id": 9999}).status_code == 404
    assert put({"employee_code": "emp001"}).status_code == 409
    assert put({"employee_code": "E930"}).status_code == 200    # unchanged code is not a duplicate of itself
    assert env.put("/api/employees/999999", json={"name": "x"}, headers=adm).status_code == 404
    assert env.get(f"/api/employees/{eid}", headers=adm).json()["name"] == "Test Person"


# =============================== WORKFORCE: DEACTIVATE / REACTIVATE ===============================
def _counts(env, eid):
    S = env.session_factory()
    out = (S.query(m.WorkLog).filter_by(employee_id=eid).count(),
           round(sum(w.hours for w in S.query(m.WorkLog).filter_by(employee_id=eid)), 2),
           [(c.week_start, c.available_hours) for c in S.query(m.CapacityRecord).filter_by(employee_id=eid).order_by(m.CapacityRecord.week_start)],
           S.query(m.TaskStageHistory).filter_by(assignee_id=eid).count())
    S.close()
    return out


def test_deactivate_reactivate_preserves_history_and_capacity(env):
    adm, pm = H(env, "admin"), H(env, "pm")
    eid = 5                                                    # demo developer with logs, capacity records, tasks
    before = _counts(env, eid)
    assert before[0] > 0 and len(before[2]) == 8 and before[3] > 0
    open_tasks = [t for t in env.get(f"/api/tasks?assignee_id={eid}", headers=pm).json() if t["status"] != "Completed"]
    assert open_tasks
    assert env.put(f"/api/employees/{eid}", json={"is_active": False}, headers=adm).status_code == 409   # still owns open work
    assert env.get(f"/api/employees/{eid}", headers=adm).json()["is_active"] is True
    for t in open_tasks:
        assert env.put(f"/api/tasks/{t['id']}/assignee", json={"assignee_id": 6}, headers=pm).status_code == 200
    r = env.put(f"/api/employees/{eid}", json={"is_active": False}, headers=adm)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert _counts(env, eid) == before                          # logs, capacity records, stage history untouched
    assert all(e["employee_id"] != eid for e in env.get("/api/workload", headers=pm).json()["employees"])
    assert any(e["id"] == eid and not e["is_active"] for e in env.get("/api/employees?active=false", headers=pm).json())
    tid = new_task(env, new_project(env))
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": eid}, headers=pm).status_code == 422   # inactive
    assert env.put(f"/api/employees/{eid}", json={"weekly_capacity_hours": 20, "designation": "Moved while inactive"},
                   headers=adm).status_code == 200              # inactive records stay editable
    r = env.put(f"/api/employees/{eid}", json={"is_active": True}, headers=adm)
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert _counts(env, eid) == before
    assert any(e["employee_id"] == eid for e in env.get("/api/workload", headers=pm).json()["employees"])
    assert env.put(f"/api/tasks/{tid}/assignee", json={"assignee_id": eid}, headers=pm).status_code == 200


def test_capacity_edit_does_not_rewrite_capacity_records(env):
    adm = H(env, "admin"); before = _counts(env, 7)[2]
    assert env.put("/api/employees/7", json={"weekly_capacity_hours": 12}, headers=adm).status_code == 200
    assert _counts(env, 7)[2] == before
    row = next(e for e in env.get("/api/workload?weeks=4", headers=adm).json()["employees"] if e["employee_id"] == 7)
    assert row["capacity_hours"] == 48                          # new weekly capacity drives future planning


def test_cannot_deactivate_project_manager_of_unfinished_project(env):
    r = env.put("/api/employees/14", json={"is_active": False}, headers=H(env, "admin"))   # manages active demo projects
    assert r.status_code == 409 and "manages" in r.json()["detail"]


def test_employee_filters_and_team_edit(env):
    adm = H(env, "admin")
    eid = new_emp(env, "E940", skills="Zymurgy").json()["id"]
    assert [e["id"] for e in env.get("/api/employees?q=zymurgy", headers=adm).json()] == [eid]
    env.put(f"/api/employees/{eid}", json={"is_active": False}, headers=adm)
    assert [e["id"] for e in env.get("/api/employees?active=false", headers=adm).json()] == [eid]
    assert all(e["is_active"] for e in env.get("/api/employees?active=true", headers=adm).json())
    assert all(e["team_id"] == 2 for e in env.get("/api/employees?team_id=2", headers=adm).json())
    t = env.post("/api/teams", json={"name": "Data Eng"}, headers=adm).json()
    assert env.put(f"/api/teams/{t['id']}", json={"name": "Data Engineering"}, headers=adm).json()["name"] == "Data Engineering"
    assert env.put(f"/api/teams/{t['id']}", json={"name": "quality assurance"}, headers=adm).status_code == 409
    assert env.put("/api/teams/9999", json={"name": "x"}, headers=adm).status_code == 404
    assert env.put(f"/api/teams/{t['id']}", json={"name": "x"}, headers=H(env, "pm")).status_code == 403


def test_user_created_vs_demo_flags_end_to_end(env):
    S = env.session_factory()
    demo_before = S.query(m.Employee).filter(m.Employee.is_demo.is_(True)).count()
    S.close()
    eid = new_emp(env, "E950").json()["id"]
    tid = new_task(env, new_project(env, "FLAG-1"), assignee_id=eid)
    S = env.session_factory()
    assert S.query(m.Employee).filter(m.Employee.is_demo.is_(True)).count() == demo_before == 15
    assert S.get(m.Employee, eid).is_demo is False and S.get(m.Task, tid).is_demo is False
    assert S.get(m.Project, S.get(m.Task, tid).project_id).is_demo is False
    S.close()
