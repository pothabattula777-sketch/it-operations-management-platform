"""Milestone 4: Operational Analytics tests. Known-answer datasets (answers worked out by hand in the comments) plus API tests.
Run: pytest -q"""
from datetime import date, datetime

import pytest

from app import analytics as A
from app import kpis, models as m
from tests.builders import *            # noqa: F401,F403
from tests.builders import NOW, E1, E2, P1, P2, DEV, TEST, d, hist, log, cap, mk_task, rework, visit, world
from tests.support import headers as H
from tests.support import make_empty_session, make_env


@pytest.fixture()
def S():
    s, eng = make_empty_session()
    world(s)
    yield s
    s.close(); eng.dispose()


def dataset(S):
    """Seven tasks (see per-task comments). Monthly buckets: Jan, Feb, Mar 2026; NOW = 31 Mar 12:00."""
    a = mk_task(S, "A", P1, E1, d(2026, 1, 10, 10), "Completed", d(2026, 1, 12), d(2026, 2, 5, 10), date(2026, 2, 10))      # on time, cycle 24.04 d
    b = mk_task(S, "B", P1, E1, d(2026, 1, 20), "Completed", d(2026, 1, 21), d(2026, 2, 20), date(2026, 2, 15))            # late, cycle 30 d
    c = mk_task(S, "C", P1, E1, d(2026, 2, 3), "Completed", d(2026, 2, 4), d(2026, 3, 10), date(2026, 3, 12))              # on time, cycle 34 d
    dd = mk_task(S, "D", P2, E2, d(2026, 2, 10), "Blocked", d(2026, 2, 11), None, date(2026, 3, 1))                        # overdue + blocked now
    e = mk_task(S, "E", P2, E2, d(2026, 3, 5), "Not Started", None, None, date(2026, 4, 30))
    f = mk_task(S, "F", P1, None, d(2026, 3, 15), "Completed", d(2026, 3, 16), d(2026, 3, 20), None)                       # no due date, cycle 4 d
    g = mk_task(S, "G", P2, E1, d(2026, 2, 1), "In Progress", d(2026, 2, 2), None, date(2026, 4, 1))                       # blocked 12-20 Feb only
    hist(S, dd, [(None, "Not Started", d(2026, 2, 10)), ("Not Started", "In Progress", d(2026, 2, 11)), ("In Progress", "Blocked", d(2026, 3, 5, 10))])
    hist(S, g, [(None, "Not Started", d(2026, 2, 1)), ("Not Started", "In Progress", d(2026, 2, 2)), ("In Progress", "Blocked", d(2026, 2, 12)),
                ("Blocked", "In Progress", d(2026, 2, 20))])
    visit(S, a, DEV, d(2026, 1, 13), 10, 4, E1); visit(S, b, DEV, d(2026, 1, 22), 20, 4, E1); visit(S, c, DEV, d(2026, 2, 5), 30, 4, E1)
    rework(S, a, d(2026, 1, 25), 3); rework(S, c, d(2026, 3, 1), 5)
    S.commit()


def run(S, **kw):
    kw.setdefault("granularity", "month")
    return A.analytics(S, A.AFilters(**kw), now=NOW)


def tr(d_, label):
    return next(t for t in d_["trends"] if t["period"] == label)


def card(d_, key):
    return next(k for k in d_["kpis"] if k["key"] == key)


# ================================== trends: known answers ==================================
def test_monthly_trends_known_answer(S):
    dataset(S)
    r = run(S)
    assert [t["period"] for t in r["trends"]] == ["2026-01", "2026-02", "2026-03"]
    jan, feb, mar = (tr(r, x) for x in ("2026-01", "2026-02", "2026-03"))
    assert (jan["created"], feb["created"], mar["created"]) == (2, 3, 2)               # A,B | C,D,G | E,F
    assert (jan["completed"], feb["completed"], mar["completed"]) == (0, 2, 2)         # none | A,B | C,F
    # on-time (shared definition): Feb A on time, B late -> 50% of 2; Mar C on time, F has no due date -> 100% of 1
    assert (feb["on_time"]["value"], feb["on_time"]["n"], feb["on_time"]["numerator"]) == (50.0, 2, 1)
    assert (mar["on_time"]["value"], mar["on_time"]["n"]) == (100.0, 1)
    # cycle days: Feb [24.04, 30.0] -> 27.02 ; Mar [34.0, 4.0] -> 19.0
    assert feb["cycle_days"]["value"] == 27.02 and feb["cycle_days"]["n"] == 2 and mar["cycle_days"]["value"] == 19.0
    # waiting hours by entry month: Jan [10, 20] -> 15 ; Feb [30]
    assert (jan["wait_hours"]["value"], jan["wait_hours"]["n"]) == (15.0, 2) and (feb["wait_hours"]["value"], feb["wait_hours"]["n"]) == (30.0, 1)
    # rework by report month: A in Jan (3 h), C in Mar (5 h); rate = completed-in-period tasks with rework
    assert (jan["rework_records"], jan["rework_hours"], feb["rework_records"], mar["rework_records"], mar["rework_hours"]) == (1, 3.0, 0, 1, 5.0)
    assert (feb["rework_rate"]["value"], feb["rework_rate"]["n"]) == (50.0, 2) and (mar["rework_rate"]["value"], mar["rework_rate"]["n"]) == (50.0, 2)
    # stock at month end: Jan {A,B} open; Feb {C,D,G} open, none overdue (D due 1 Mar), none blocked (G unblocked 20 Feb);
    # Mar (current): {D,E,G} open, D overdue and blocked
    assert (jan["backlog"], jan["overdue"], jan["blocked"]) == (2, 0, 0)
    assert (feb["backlog"], feb["overdue"], feb["blocked"]) == (3, 0, 0)
    assert (mar["backlog"], mar["overdue"], mar["blocked"]) == (3, 1, 1)


def test_missing_periods_are_not_zero_and_low_samples_are_flagged(S):
    dataset(S)
    r = run(S, date_from=date(2025, 12, 1))
    dec = tr(r, "2025-12")
    assert dec["has_records"] is False and (dec["backlog"], dec["overdue"], dec["blocked"]) == (None, None, None)   # unknown, not 0
    assert dec["created"] == 0 and dec["completed"] == 0                                                           # events genuinely did not happen
    jan = tr(r, "2026-01")
    assert jan["has_records"] is True and jan["backlog"] == 2
    assert jan["on_time"]["value"] is None and jan["on_time"]["n"] == 0 and jan["on_time"]["low_sample"] is False  # no data: null, not 0
    assert jan["cycle_days"]["value"] is None and jan["cycle_days"]["n"] == 0
    assert tr(r, "2026-02")["on_time"]["low_sample"] is True and jan["wait_hours"]["low_sample"] is True          # n < 3
    assert tr(r, "2026-03")["rework_rate"]["low_sample"] is True


def test_kpi_cards_known_answer(S):
    dataset(S)
    r = run(S)
    assert (card(r, "completed_tasks")["value"], card(r, "created_tasks")["value"]) == (4, 7)
    ot = card(r, "on_time_rate")
    assert (ot["value"], ot["n"], ot["numerator"], ot["denominator"]) == (66.7, 3, 2, 3)          # A, C on time of A, B, C
    assert "1 completed task" in ot["note"]                                                       # F excluded, and the card says so
    cy = card(r, "median_cycle_days")
    assert (cy["value"], cy["n"], cy["sufficient"]) == (27.0, 4, True)                            # median of [4, 24.04, 30, 34]
    assert (card(r, "median_wait_hours")["value"], card(r, "median_wait_hours")["n"]) == (20.0, 3)
    assert (card(r, "backlog")["value"], card(r, "overdue_tasks")["value"], card(r, "blocked_tasks")["value"]) == (3, 1, 1)
    assert "current" in card(r, "backlog")["basis"] and "in period" in card(r, "completed_tasks")["basis"]
    assert (card(r, "rework_records")["value"], card(r, "rework_rate")["value"]) == (2, 50.0)
    u = card(r, "planned_utilisation")                                   # E1 owns G (10 h, due 1 Apr), E2 owns D (10 h, overdue); E due 30 Apr is outside 4 weeks
    assert abs(u["value"] - 6.25) < 0.06 and u["n"] == 2 and "Planned load is not productivity" in u["note"]
    assert card(r, "overloaded_employees")["value"] == 0


def test_insufficient_data_cards_return_no_value(S):
    dataset(S)
    r = run(S, date_from=date(2026, 3, 1))                # Mar only: 2 completed tasks, no completed visits
    cy, w = card(r, "median_cycle_days"), card(r, "median_wait_hours")
    assert cy["value"] is None and cy["sufficient"] is False and cy["n"] == 2 and "Insufficient data" in cy["note"]
    assert w["value"] is None and w["n"] == 0 and w["sufficient"] is False


def test_as_of_a_past_date_reconstructs_the_stock(S):
    dataset(S)
    r = run(S, date_to=date(2026, 2, 28))
    assert (card(r, "backlog")["value"], card(r, "overdue_tasks")["value"], card(r, "blocked_tasks")["value"]) == (3, 0, 0)
    assert "2026-02-28" in card(r, "backlog")["basis"] and "current" not in card(r, "backlog")["basis"]
    r2 = run(S, date_to=date(2026, 2, 16))                # G is blocked on 16 Feb; B (due 15 Feb, completed 20 Feb) was overdue; D (due 1 Mar) not yet
    assert (card(r2, "blocked_tasks")["value"], card(r2, "overdue_tasks")["value"]) == (1, 1)
    r3 = run(S, date_to=date(2026, 3, 8))                 # D blocked since 5 Mar and overdue since 2 Mar
    assert (card(r3, "blocked_tasks")["value"], card(r3, "overdue_tasks")["value"]) == (1, 1)


def test_weekly_buckets_partial_periods_and_blocked_reconstruction(S):
    dataset(S)
    r = run(S, granularity="week")
    assert len(r["trends"]) == 13 and r["trends"][0]["period"] == "2026-01-05" and r["trends"][0]["partial"] is True
    assert r["trends"][-1]["period"] == "2026-03-30" and r["trends"][-1]["partial"] is True
    assert tr(r, "2026-02-09")["blocked"] == 1             # G blocked on 12 Feb, still blocked at the end of that week
    assert tr(r, "2026-02-16")["blocked"] == 0             # unblocked on 20 Feb
    assert tr(r, "2026-03-02")["blocked"] == 1 and tr(r, "2026-03-02")["overdue"] == 1   # D from 5 Mar; overdue (due 1 Mar)
    r2 = run(S, date_from=date(2026, 2, 15))
    feb = tr(r2, "2026-02")
    assert feb["partial"] is True and feb["completed"] == 1 and feb["created"] == 0       # only B (20 Feb) falls inside the window


def test_matches_dashboard_kpis_and_process_analysis(S):
    dataset(S)
    r = run(S)
    ov = {k["key"]: k["value"] for k in kpis.compute_overview(S, today=NOW.date())["kpis"]}
    assert card(r, "on_time_rate")["value"] == ov["on_time_rate"] == 66.7
    assert card(r, "overdue_tasks")["value"] == ov["overdue_tasks"] == 1
    assert card(r, "blocked_tasks")["value"] == ov["blocked_tasks"] == 1
    assert card(r, "backlog")["value"] == ov["pending_tasks"] == 3
    from app import process as P
    c = P.build_context(S, P.Filters(), now=NOW)
    du, rw = P.durations(c, P.Params()), P.rework(c, P.Params())
    assert card(r, "median_wait_hours")["value"] == du["all_stages_waiting"]["median"]
    assert card(r, "median_cycle_days")["value"] == round(du["cycle_time"]["median"] / 24, 1)
    assert card(r, "rework_rate")["value"] == rw["totals"]["rework_rate_pct"] and card(r, "rework_records")["value"] == rw["totals"]["records"]


# ================================== capacity ==================================
def test_effort_vs_capacity_uses_only_weeks_and_people_with_capacity_records(S):
    x = mk_task(S, "X", P1, E1, d(2026, 3, 1), "In Progress", d(2026, 3, 2), None, None)
    for emp, day, h in ((E1, date(2026, 3, 3), 10), (E1, date(2026, 3, 10), 20), (E2, date(2026, 3, 4), 6), (E2, date(2026, 3, 11), 8)):
        log(S, x, emp, day, h)
    cap(S, E1, date(2026, 3, 2), 40); cap(S, E2, date(2026, 3, 2), 30); cap(S, E1, date(2026, 3, 9), 40)      # no E2 record for 9 Mar, none for 16 Mar
    S.commit()
    r = run(S, date_from=date(2026, 3, 2), date_to=date(2026, 3, 22))
    w = {p["week_start"]: p for p in r["capacity"]["effort_vs_capacity"]["points"]}
    assert (w["2026-03-02"]["capacity_hours"], w["2026-03-02"]["logged_hours"], w["2026-03-02"]["utilisation_pct"], w["2026-03-02"]["employees_with_capacity"]) == (70.0, 16.0, 22.9, 2)
    assert (w["2026-03-09"]["capacity_hours"], w["2026-03-09"]["logged_hours_matched"], w["2026-03-09"]["utilisation_pct"], w["2026-03-09"]["employees_with_capacity"]) == (40.0, 20.0, 50.0, 1)
    assert w["2026-03-09"]["logged_hours"] == 28.0                      # E2's 8 h are real effort but have no capacity to compare with
    mis = w["2026-03-16"]
    assert (mis["has_capacity_data"], mis["capacity_hours"], mis["utilisation_pct"], mis["logged_hours"]) == (False, None, None, 0.0)   # missing, not 0%
    e = r["capacity"]["effort_vs_capacity"]
    assert e["weeks_without_capacity"] == 1 and any("no capacity records" in n for n in e["notes"])
    only2 = {p["week_start"]: p for p in run(S, date_from=date(2026, 3, 2), date_to=date(2026, 3, 22), employee_id=E2)["capacity"]["effort_vs_capacity"]["points"]}
    assert only2["2026-03-02"]["utilisation_pct"] == 20.0 and only2["2026-03-09"]["has_capacity_data"] is False
    proj = run(S, date_from=date(2026, 3, 2), date_to=date(2026, 3, 22), project_id=P1)["capacity"]["effort_vs_capacity"]
    assert all(p["utilisation_pct"] is None for p in proj["points"]) and any("project filter" in n for n in proj["notes"])
    assert proj["points"][0]["logged_hours"] == 16.0


def test_effort_is_attributed_to_the_person_who_logged_it_even_on_tasks_they_do_not_own(S):
    x = mk_task(S, "X", P1, E1, d(2026, 3, 1), "In Progress", d(2026, 3, 2), None, None)       # owned by E1; no stage history
    log(S, x, E2, date(2026, 3, 4), 6); cap(S, E2, date(2026, 3, 2), 30); S.commit()
    pts = run(S, date_from=date(2026, 3, 2), date_to=date(2026, 3, 8), employee_id=E2)["capacity"]["effort_vs_capacity"]["points"]
    assert pts[0]["logged_hours"] == 6.0 and pts[0]["utilisation_pct"] == 20.0
    assert run(S, date_from=date(2026, 3, 2), date_to=date(2026, 3, 8), team_id=2)["capacity"]["effort_vs_capacity"]["points"][0]["utilisation_pct"] == 20.0


def test_workload_distribution_and_planned_utilisation_snapshot(S):
    dataset(S)
    r = run(S)
    pl = r["capacity"]["planned"]
    emp = {e["employee_id"]: e for e in pl["employees"]}
    assert emp[E1]["assigned_hours"] == 10.0 and emp[E2]["assigned_hours"] == 10.0 and emp[E2]["overdue_tasks"] == 1
    assert pl["unassigned"]["tasks"] == 0 and {t["team"] for t in pl["teams"]} == {"Alpha", "Beta"}
    assert [e["employee_id"] for e in run(S, employee_id=E2)["capacity"]["planned"]["employees"]] == [E2]


# ================================== comparisons and project trends ==================================
def test_project_and_team_comparisons_and_project_progress_trend(S):
    dataset(S)
    r = run(S)
    p = {x["code"]: x for x in r["projects"]}
    assert (p["P1"]["tasks"], p["P1"]["completed"], p["P1"]["progress_pct"], p["P1"]["overdue"], p["P1"]["blocked"]) == (4, 4, 100.0, 0, 0)   # A,B,C,F
    assert (p["P2"]["tasks"], p["P2"]["completed"], p["P2"]["progress_pct"], p["P2"]["overdue"], p["P2"]["blocked"], p["P2"]["open"]) == (3, 0, 0.0, 1, 1, 3)
    assert (p["P1"]["on_time"]["value"], p["P1"]["on_time"]["n"], p["P1"]["rework_records"]) == (66.7, 3, 2)
    assert p["P1"]["cycle_days"]["value"] == 27.0 and p["P2"]["cycle_days"]["value"] is None
    t = {x["team"]: x for x in r["teams"]}
    assert (t["Alpha"]["tasks"], t["Alpha"]["completed"]) == (4, 3) and (t["Beta"]["tasks"], t["Beta"]["overdue"], t["Beta"]["blocked"]) == (2, 1, 1)
    assert t["Unassigned (no owner)"]["tasks"] == 1 and t["Unassigned (no owner)"]["planned_utilisation_pct"] is None
    assert t["Alpha"]["wait_hours"]["n"] == 3 and t["Alpha"]["wait_hours"]["value"] == 20.0         # exactly the 3-visit minimum for a median
    assert t["Beta"]["wait_hours"]["n"] == 0 and t["Beta"]["wait_hours"]["value"] is None          # no visits handled: missing, not 0
    pt = {x["code"]: [q["progress_pct"] for q in x["points"]] for x in r["project_trends"]}
    assert pt["P1"] == [0.0, 66.7, 100.0]                  # Jan: 0 of 2 | Feb: 2 of 3 | Mar: 4 of 4
    assert pt["P2"] == [None, 0.0, 0.0]                    # no P2 task existed in January: missing, not 0%


# ================================== filters ==================================
def test_project_team_employee_filters(S):
    dataset(S)
    assert run(S, project_id=P2)["kpis"][1]["value"] == 3                                    # created in P2: D, E, G
    t1 = run(S, team_id=1)                                                                  # handled by Alpha: A, B, C (visits) + G (owner fallback)
    assert card(t1, "created_tasks")["value"] == 4 and [p["code"] for p in t1["projects"]] == ["P1", "P2"]
    assert run(S, employee_id=E2)["kpis"][1]["value"] == 2                                   # D, E (no stage history -> owner fallback)
    assert run(S, project_id=P1, team_id=2)["kpis"][1]["value"] == 0


def test_date_window_limits_flow_but_not_stock_history(S):
    dataset(S)
    r = run(S, date_from=date(2026, 2, 1), date_to=date(2026, 2, 28))
    assert card(r, "completed_tasks")["value"] == 2 and card(r, "created_tasks")["value"] == 3
    assert card(r, "backlog")["value"] == 3                  # includes C, D, G, which were open at the end of Feb
    assert [t["period"] for t in r["trends"]] == ["2026-02"]


# ================================== empty / invalid ==================================
def test_empty_database_is_handled(S):
    s2, e2 = make_empty_session()
    try:
        world(s2)
        r = A.analytics(s2, A.AFilters(granularity="month"), now=NOW)
        assert len(r["trends"]) == 1 and r["trends"][0]["has_records"] is False and r["trends"][0]["backlog"] is None
        assert card(r, "completed_tasks")["value"] == 0 and card(r, "on_time_rate")["value"] is None and card(r, "backlog")["value"] is None
        assert r["projects"] == [] and r["teams"] == [] and r["meta"]["data_composition"]["demo_tasks"] == 0
        assert any("Earliest task record: none" in c for c in r["coverage"])
    finally:
        s2.close(); e2.dispose()


def test_validation_errors(S):
    dataset(S)
    with pytest.raises(A.AnalyticsError, match="date_from"):
        run(S, date_from=date(2026, 3, 5), date_to=date(2026, 3, 1))
    with pytest.raises(A.AnalyticsError, match="granularity"):
        A.analytics(S, A.AFilters(granularity="day"), now=NOW)
    with pytest.raises(A.AnalyticsError, match="more than 104"):
        run(S, granularity="week", date_from=date(2023, 1, 1))
    with pytest.raises(A.AnalyticsError, match="more than 60"):
        run(S, granularity="month", date_from=date(2020, 1, 1))


def test_archived_tasks_and_projects_are_excluded(S):
    dataset(S)
    S.query(m.Task).filter_by(title="A").update({"is_archived": True}); S.commit()
    r = run(S)
    assert card(r, "created_tasks")["value"] == 6 and card(r, "completed_tasks")["value"] == 3
    S.query(m.Project).filter_by(id=P2).update({"is_archived": True}); S.commit()
    assert [p["code"] for p in run(S)["projects"]] == ["P1"]


def test_demo_vs_user_composition_and_coverage_notes(S):
    dataset(S)
    mk_task(S, "mine", P1, E1, d(2026, 3, 20), "In Progress", d(2026, 3, 21), None, None, demo=False); S.commit()
    r = run(S)
    assert r["meta"]["data_composition"]["user_entered_tasks"] == 1 and r["meta"]["data_composition"]["demo_tasks"] == 7
    cov = " ".join(r["coverage"])
    assert "Earliest task record: 2026-01-10" in cov and "reopened" in cov and "current owner" in cov and "low sample" in cov
    assert "1 task(s) have no due date" in " ".join(r["coverage"]) or "2 task(s) have no due date" in cov


# ================================== API ==================================
@pytest.fixture()
def env():
    from app.main import app
    c, eng = make_env()
    yield c
    app.dependency_overrides.clear(); eng.dispose()


def test_api_requires_login_validates_and_is_read_only(env):
    assert env.get("/api/analytics").status_code == 401
    assert env.get("/api/analytics", headers={"Authorization": "Bearer junk"}).status_code == 401
    h = H(env, "pm")
    for q in ("granularity=day", "weeks=0", "weeks=99", "project_id=abc", "date_from=garbage"):
        assert env.get(f"/api/analytics?{q}", headers=h).status_code == 422, q
    assert env.get("/api/analytics?date_from=2026-05-02&date_to=2026-05-01", headers=h).status_code == 422
    assert env.get("/api/analytics?granularity=week&date_from=2020-01-01", headers=h).status_code == 422
    for method in ("post", "put", "delete", "patch"):
        assert getattr(env, method)("/api/analytics", headers=H(env, "admin")).status_code == 405


@pytest.mark.parametrize("role", ["admin", "pm", "teamlead", "opsmanager"])
def test_api_every_role_can_read(env, role):
    r = env.get("/api/analytics?granularity=month", headers=H(env, role))
    assert r.status_code == 200
    assert {"meta", "kpis", "trends", "project_trends", "capacity", "projects", "teams", "coverage"} <= set(r.json())


def test_api_seeded_results_agree_with_dashboard_and_process_analysis(env):
    h = H(env, "opsmanager")
    a = env.get("/api/analytics?granularity=month", headers=h).json()
    ov = {k["key"]: k["value"] for k in env.get("/api/overview", headers=h).json()["kpis"]}
    du = env.get("/api/process/durations", headers=h).json()
    rw = env.get("/api/process/rework", headers=h).json()
    kp = {k["key"]: k for k in a["kpis"]}
    assert kp["on_time_rate"]["value"] == ov["on_time_rate"] and kp["overdue_tasks"]["value"] == ov["overdue_tasks"] and kp["blocked_tasks"]["value"] == ov["blocked_tasks"]
    assert kp["backlog"]["value"] == ov["pending_tasks"] and kp["completed_tasks"]["value"] == ov["completed_tasks"]
    assert kp["median_wait_hours"]["value"] == du["all_stages_waiting"]["median"] and kp["rework_records"]["value"] == rw["totals"]["records"] == 7
    assert a["meta"]["data_composition"] == dict(demo_tasks=50, user_entered_tasks=0, note=a["meta"]["data_composition"]["note"])
    assert sum(t["created"] for t in a["trends"]) == 50 and sum(t["completed"] for t in a["trends"]) == ov["completed_tasks"]
    assert a["trends"][0]["has_records"] is True and len(a["projects"]) == 5
    assert a["capacity"]["effort_vs_capacity"]["weeks_without_capacity"] > 0 and sum(p["has_capacity_data"] for p in a["capacity"]["effort_vs_capacity"]["points"]) == 8
    assert not any(p["capacity_hours"] for p in a["capacity"]["effort_vs_capacity"]["points"] if not p["has_capacity_data"])


def test_api_filters_and_user_created_work(env):
    h = H(env, "pm")
    full = env.get("/api/analytics?granularity=month", headers=h).json()
    p1 = env.get("/api/analytics?granularity=month&project_id=1", headers=h).json()
    assert 0 < sum(t["created"] for t in p1["trends"]) < sum(t["created"] for t in full["trends"])
    assert [p["code"] for p in p1["projects"]] == ["PRJ-001"]
    pid = env.post("/api/projects", json=dict(code="AN-1", name="AN", start_date="2026-11-01", expected_end_date="2027-02-01"), headers=h).json()["id"]
    tid = env.post("/api/tasks", json=dict(project_id=pid, title="mine", estimated_hours=8, assignee_id=6), headers=h).json()["id"]
    mine = env.get(f"/api/analytics?granularity=month&project_id={pid}", headers=h).json()
    assert mine["meta"]["data_composition"]["user_entered_tasks"] == 1 and mine["projects"][0]["tasks"] == 1
    env.post(f"/api/tasks/{tid}/archive", headers=h)
    assert env.get(f"/api/analytics?granularity=month&project_id={pid}", headers=h).json()["projects"] == []
