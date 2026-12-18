"""Milestone 4: Decision Support tests: every rule with a known-answer dataset, evidence and traceability, persistence/review
lifecycle, 'nothing changes automatically', and API permissions. Run: pytest -q"""
import json
from datetime import date, datetime, timedelta

import pytest

from app import decisions as D
from app import models as m
from app.database import Base
from tests.builders import NOW, E1, E2, P1, P2, RA, DEV, TEST, d, hist, mk_task, rework, visit, world
from tests.support import headers as H
from tests.support import make_empty_session, make_env

TODAY = NOW.date()


@pytest.fixture()
def S():
    s, eng = make_empty_session()
    world(s)
    yield s
    s.close(); eng.dispose()


def ev(S, **kw):
    return D.evaluate(S, D.DParams(**kw), now=NOW)


def of(r, code):
    return [x for x in r["recs"] if x["rule_code"] == code]


def due(days_ago):
    return TODAY - timedelta(days=days_ago)


# ============================== overdue ==============================
def test_overdue_rule_severity_and_evidence(S):
    mk_task(S, "late21", P1, E1, d(2026, 2, 1), due=due(21))                      # 21 days  -> High
    mk_task(S, "late11-prio", P1, E1, d(2026, 2, 1), due=due(11), priority="High")  # 11 days -> Medium, +1 for priority = High
    mk_task(S, "late4", P1, E1, d(2026, 2, 1), due=due(4))                        # 4 days   -> Low
    mk_task(S, "late1", P1, E1, d(2026, 2, 1), due=due(1))                        # 1 day    -> Low
    mk_task(S, "due-today", P1, E1, d(2026, 2, 1), due=TODAY)                     # not overdue
    mk_task(S, "done-late", P1, E1, d(2026, 2, 1), "Completed", d(2026, 2, 2), d(2026, 3, 29), due(10))   # completed: never overdue
    S.commit()
    r = {x["entity_label"].split(" ", 1)[1]: x for x in of(ev(S), "TASK_OVERDUE")}
    assert set(r) == {"late21", "late11-prio", "late4", "late1"}
    assert (r["late21"]["severity"], r["late11-prio"]["severity"], r["late4"]["severity"], r["late1"]["severity"]) == ("High", "High", "Low", "Low")
    x = r["late21"]
    assert x["kpi"]["value"] == 21 and x["kpi"]["unit"] == "days" and "due_date" in x["kpi"]["formula"]
    assert "21 day(s) overdue" in x["evidence"][0] and x["fingerprint"].startswith("TASK_OVERDUE:task:")
    assert {rec["type"] for rec in x["records"]} == {"task", "project"} and x["project_id"] == P1
    assert x["implication"] and x["suggested_action"] and x["entity_type"] == "task"
    assert {y["entity_label"].split(" ", 1)[1] for y in of(ev(S, overdue_min_days=5), "TASK_OVERDUE")} == {"late21", "late11-prio"}


# ============================== blocked ==============================
def test_blocked_rule_threshold_priority_and_missing_timestamp(S):
    def blocked(title, since, prio="Medium", with_hist=True):
        t = mk_task(S, title, P1, E1, d(2026, 3, 1), "Blocked", d(2026, 3, 2), priority=prio)
        if with_hist:
            hist(S, t, [("In Progress", "Blocked", since)])
        return t
    blocked("b11", NOW - timedelta(days=11))                                      # 11 days >= 2 x 5 -> High
    blocked("b7-crit", NOW - timedelta(days=7), "Critical")                       # 7 days -> Medium, +1 priority -> High
    blocked("b3", NOW - timedelta(days=3))                                        # below threshold
    blocked("b-nohist", NOW, with_hist=False)                                     # cannot be assessed
    S.commit()
    r = ev(S)
    got = {x["entity_label"].split(" ", 1)[1]: x["severity"] for x in of(r, "TASK_BLOCKED")}
    assert got == {"b11": "High", "b7-crit": "High"}
    assert any("b-nohist" not in s and "has no status-change timestamp" in s for s in r["skipped"]) or any("status-change timestamp" in s for s in r["skipped"])
    assert "11.0 days" in of(r, "TASK_BLOCKED")[0]["evidence"][0] or "days against a threshold of 5" in of(r, "TASK_BLOCKED")[0]["evidence"][0]
    assert {x["entity_label"].split(" ", 1)[1] for x in of(ev(S, blocked_days=2), "TASK_BLOCKED")} == {"b11", "b7-crit", "b3"}


# ============================== stage rules (from Process Analysis) ==============================
def stage_dataset(S, waits_test=30, n=3, open_test=0, open_dev=0):
    for i in range(n):          # completed tasks: RA (E1, team Alpha) -> DEV (E2, team Beta) -> TEST (E1, team Alpha)
        t = mk_task(S, f"c{i}", P1, E1, d(2026, 1, 1 + i), "Completed", d(2026, 1, 1 + i), d(2026, 2, 20))
        cur = d(2026, 1, 1 + i)
        v1 = visit(S, t, RA, cur, 2, 2, E1); v2 = visit(S, t, DEV, v1.exited_at, 2, 2, E2); visit(S, t, TEST, v2.exited_at, waits_test, 2, E1)
    for i in range(open_test):
        t = mk_task(S, f"ot{i}", P1, E1, NOW - timedelta(days=3), "In Progress", NOW - timedelta(days=3))
        visit(S, t, TEST, NOW - timedelta(days=2), 5, None, E1)
    for i in range(open_dev):
        t = mk_task(S, f"od{i}", P1, E1, NOW - timedelta(days=3), "In Progress", NOW - timedelta(days=3))
        visit(S, t, DEV, NOW - timedelta(days=2), 5, None, E2)
    S.commit()


def test_stage_waiting_rule_known_answer(S):
    stage_dataset(S)                                # waits RA 2 x3, DEV 2 x3, TEST 30 x3 -> pooled median 2, Testing median 30 (15x)
    r = ev(S)
    w = of(r, "STAGE_WAITING")
    assert len(w) == 1 and w[0]["entity_label"] == "Testing" and w[0]["severity"] == "High" and w[0]["entity_type"] == "stage"
    assert w[0]["kpi"]["value"] == 30.0 and w[0]["kpi"]["ratio"] == 15.0 and w[0]["kpi"]["n"] == 3
    assert "15.0x" in w[0]["evidence"][0] and "n=3" in w[0]["evidence"][0]
    assert w[0]["thresholds"]["wait_ratio"] == 1.5 and w[0]["records"][0]["type"] == "stage"


def test_stage_rules_skip_when_data_is_insufficient(S):
    stage_dataset(S, n=2)                           # only 2 completed visits per stage
    r = ev(S)
    assert of(r, "STAGE_WAITING") == []
    assert any("only 2 completed visit" in s for s in r["skipped"])


def test_accumulation_and_delayed_handoffs(S):
    stage_dataset(S, open_test=3, open_dev=1)       # 3 of 4 open records in Testing (75%)
    r = ev(S)
    a = of(r, "STAGE_ACCUMULATION")
    assert len(a) == 1 and a[0]["entity_label"] == "Testing" and a[0]["severity"] == "High" and "3 of 4 open stage records (75%)" in a[0]["evidence"][0]
    assert of(r, "HANDOFF_DELAY") == []                                    # Testing waits are 30 h, below the 48 h threshold
    h = of(ev(S, handoff_hours=24), "HANDOFF_DELAY")
    assert len(h) == 1 and h[0]["entity_label"] == "Testing" and h[0]["severity"] == "High" and h[0]["kpi"]["of"] == 3 and h[0]["kpi"]["value"] == 3
    assert h[0]["thresholds"]["handoff_hours"] == 24 and any(rec["type"] == "task" for rec in h[0]["records"])


# ============================== rework ==============================
def test_rework_rules_known_answer(S):
    a, b, c_, e, f = (mk_task(S, n, P1, E1, d(2026, 2, 1), "Completed", d(2026, 2, 2), d(2026, 3, 1)) for n in "abcef")
    rework(S, a, d(2026, 2, 10), 2, "R1"); rework(S, a, d(2026, 2, 12), 3, "R1"); rework(S, b, d(2026, 2, 14), 1, "R1")
    rework(S, c_, d(2026, 2, 16), 4, "R2"); rework(S, e, d(2026, 2, 18), 2, "R3"); S.commit()   # 5 records from Testing, R1 = 60%
    r = ev(S)
    st = of(r, "REWORK_STAGE")
    assert len(st) == 1 and st[0]["entity_label"] == "Testing" and st[0]["severity"] == "High" and st[0]["kpi"]["value"] == 5       # 5 or more -> High
    assert "R1 (3)" in st[0]["evidence"][1]
    tk = of(r, "REWORK_TASK")
    assert len(tk) == 1 and tk[0]["entity_label"].endswith(" a") and tk[0]["kpi"]["value"] == 2 and "R1" in tk[0]["evidence"][0]
    rs = of(r, "REWORK_REASON")
    assert len(rs) == 1 and rs[0]["entity_label"] == "R1" and rs[0]["kpi"]["value"] == 60.0 and rs[0]["kpi"]["n"] == 5
    assert rs[0]["fingerprint"] == "REWORK_REASON:rework_reason:r1"
    assert of(ev(S, rework_reason_share_pct=70), "REWORK_REASON") == []


def test_rework_reason_rule_needs_enough_data(S):
    a = mk_task(S, "a", P1, E1, d(2026, 2, 1), "Completed", d(2026, 2, 2), d(2026, 3, 1))
    for i in range(3):
        rework(S, a, d(2026, 2, 10 + i), 1, "R1")
    S.commit()
    r = ev(S)
    assert of(r, "REWORK_REASON") == [] and any("Not enough data for a Pareto" in s for s in r["skipped"])


# ============================== capacity ==============================
def cap_world(extra_e2_task=False):
    s, eng = make_empty_session()
    world(s, employees=[(1, "E1", "Eve", 1, 10), (2, "E2", "Bob", 2, 40), (3, "E3", "Cy", 1, 40)])
    mk_task(s, "big", P1, 1, d(2026, 3, 1), est=50, due=TODAY + timedelta(days=7))             # 50 h vs 10 h x 4 weeks = 125%
    mk_task(s, "small", P1, 3, d(2026, 3, 1), est=4, due=TODAY + timedelta(days=7))            # 4 h vs 160 h = 2.5%
    if extra_e2_task:
        mk_task(s, "e2small", P1, 2, d(2026, 3, 1), est=2, due=TODAY + timedelta(days=7))      # team Beta: 1.25%
    s.commit()
    return s, eng


def test_capacity_overload_and_imbalance_known_answer():
    s, eng = cap_world()
    try:
        r = ev(s)
        o = of(r, "CAPACITY_OVERLOAD")
        assert len(o) == 1 and o[0]["entity_label"] == "Eve" and o[0]["severity"] == "High" and o[0]["kpi"]["value"] == 125.0     # >= 100 + 25
        assert "50.0 h" in o[0]["evidence"][0] and "40.0 h" in o[0]["evidence"][0] and "not a measure of productivity" in o[0]["suggested_action"]
        i = of(r, "CAPACITY_IMBALANCE")
        assert len(i) == 1 and i[0]["entity_type"] == "team" and i[0]["entity_label"] == "Alpha" and i[0]["severity"] == "High"
        assert "Eve 125.0%" in i[0]["evidence"][0] and "Cy 2.5%" in i[0]["evidence"][1] and "skills are not interchangeable" in i[0]["evidence"][-1]
        assert any("Team Beta not used as a capacity comparator" in x for x in r["skipped"])             # owns no tasks: not treated as spare capacity
        assert not any("Beta" in l for l in i[0]["evidence"][:2])
        crit = ev(s, overload_pct=50)                                                                   # 125% is now +75 points: Critical
        assert of(crit, "CAPACITY_OVERLOAD")[0]["severity"] == "Critical"
    finally:
        s.close(); eng.dispose()


def test_cross_team_imbalance_uses_only_teams_that_own_tasks():
    s, eng = cap_world(extra_e2_task=True)
    try:
        i = of(ev(s), "CAPACITY_IMBALANCE")[0]
        assert any("Under-utilised teams: Beta" in l for l in i["evidence"])
    finally:
        s.close(); eng.dispose()


def test_no_imbalance_without_a_comparator():
    s, eng = make_empty_session()
    try:
        world(s, employees=[(1, "E1", "Eve", 1, 10), (2, "E2", "Bob", 2, 40)])
        mk_task(s, "big", P1, 1, d(2026, 3, 1), est=50, due=TODAY + timedelta(days=7)); s.commit()
        r = ev(s)
        assert len(of(r, "CAPACITY_OVERLOAD")) == 1 and of(r, "CAPACITY_IMBALANCE") == []
    finally:
        s.close(); eng.dispose()


# ============================== unowned work ==============================
def test_unowned_work(S):
    mk_task(S, "u1", P1, None, d(2026, 3, 1), due=TODAY + timedelta(days=9))
    mk_task(S, "u2", P2, None, d(2026, 3, 1), due=due(3))                         # overdue
    mk_task(S, "owned", P2, E1, d(2026, 3, 1))
    S.commit()
    u = {x["project_id"]: x for x in of(ev(S), "UNOWNED_WORK")}
    assert (u[P1]["severity"], u[P1]["kpi"]["value"]) == ("Medium", 1) and (u[P2]["severity"], u[P2]["kpi"]["value"]) == ("High", 1)
    assert "Nothing is assigned automatically" in u[P2]["suggested_action"]


# ============================== delivery risk ==============================
def risk_project(S, pid, end, tasks, milestone_due=None, start=date(2026, 1, 1), status="Active"):
    S.query(m.Project).filter_by(id=pid).update({"expected_end_date": end, "start_date": start, "status": status})
    for title, st, dd in tasks:
        mk_task(S, title, pid, E1, d(2026, 1, 5), st, d(2026, 1, 6), d(2026, 2, 1) if st == "Completed" else None, dd)
    if milestone_due:
        S.add(m.Milestone(project_id=pid, name="UAT", due_date=milestone_due, completed_date=None, is_demo=True))
    S.commit()


def test_delivery_risk_four_indicators_is_critical(S):
    risk_project(S, P2, date(2026, 3, 15), [("a", "Completed", None), ("b", "Completed", None), ("c", "In Progress", due(30)), ("d", "In Progress", due(26))],
                 milestone_due=date(2026, 3, 10))
    r = of(ev(S), "DELIVERY_RISK")
    x = next(i for i in r if i["project_id"] == P2)
    assert x["severity"] == "Critical" and x["kpi"]["value"] == 4
    assert set(x["kpi"]["indicators"]) == {"past_target", "overdue_milestones", "overdue_tasks", "progress_lag"}
    text = " ".join(x["evidence"])
    assert "passed 16 day(s) ago with 2 open task" in text and "UAT (due 2026-03-10, 21 days)" in text
    assert "2 of 2 open tasks (100%) are overdue" in text and "Progress is 50% of tasks complete while 100% of the planned time has elapsed" in text
    assert "not a forecast" in x["implication"] and {rec["type"] for rec in x["records"]} >= {"project", "milestone", "task"}


def test_delivery_risk_single_indicator_severity_levels(S):
    # only 'past target' (open tasks not overdue, not enough tasks to assess progress) -> at least High
    risk_project(S, P2, date(2026, 3, 15), [("a", "In Progress", TODAY + timedelta(days=5))])
    assert next(i for i in of(ev(S), "DELIVERY_RISK") if i["project_id"] == P2)["severity"] == "High"


def test_delivery_risk_progress_lag_only_is_medium_and_healthy_projects_are_quiet(S):
    # 5 tasks, 1 done (20%), 2026-01-01..2026-04-30: 89 of 119 days elapsed (75%) -> gap 55 points; nothing overdue, no milestone
    risk_project(S, P2, date(2026, 4, 30), [("a", "Completed", None)] + [(f"o{i}", "In Progress", TODAY + timedelta(days=20)) for i in range(4)])
    risk_project(S, P1, date(2026, 12, 31), [(f"h{i}", "Completed" if i < 4 else "In Progress", TODAY + timedelta(days=60)) for i in range(5)])
    r = of(ev(S), "DELIVERY_RISK")
    assert [(i["project_id"], i["severity"], i["kpi"]["indicators"]) for i in r] == [(P2, "Medium", ["progress_lag"])]
    assert of(ev(S, progress_gap_pts=60), "DELIVERY_RISK") == []


def test_delivery_risk_ignores_completed_and_archived_projects(S):
    risk_project(S, P2, date(2026, 3, 1), [("a", "In Progress", due(20))], status="Completed")
    assert of(ev(S), "DELIVERY_RISK") == []
    S.query(m.Project).filter_by(id=P2).update({"status": "Active", "is_archived": True}); S.commit()
    assert of(ev(S), "DELIVERY_RISK") == []


# ============================== persistence, review, traceability ==============================
def table_snapshot(S):
    skip = {"recommendations", "decision_scans"}
    out = {}
    for t in Base.metadata.sorted_tables:
        if t.name not in skip:
            out[t.name] = sorted(tuple(map(str, row)) for row in S.execute(t.select()))
    return out


def attention_dataset(S):
    mk_task(S, "late", P1, E1, d(2026, 2, 1), due=due(21))
    mk_task(S, "unowned", P1, None, d(2026, 2, 1), due=TODAY + timedelta(days=9))
    S.commit()


def user(S, role="Project Manager"):
    u = m.User(username=f"u-{role[:3]}", full_name=role, hashed_password="x", role=role, is_active=True)
    S.add(u); S.commit()
    return u


def test_scan_creates_updates_and_never_touches_operational_data(S):
    attention_dataset(S)
    u = user(S)
    before = table_snapshot(S)
    r1 = D.run_scan(S, D.DParams(), u, now=NOW)
    assert r1["created"] == 2 and r1["updated"] == 0 and r1["total_open"] == 2
    rows = S.query(m.Recommendation).all()
    assert {x.rule_code for x in rows} == {"TASK_OVERDUE", "UNOWNED_WORK"} and all(x.status == "Open" and x.detected_at == NOW for x in rows)
    assert all(x.is_demo is True for x in rows)                            # evidence is all demonstration data
    r2 = D.run_scan(S, D.DParams(), u, now=NOW + timedelta(hours=5))
    assert (r2["created"], r2["updated"], r2["resolved"]) == (0, 2, 0)
    assert all(x.detected_at == NOW and x.last_seen_at == NOW + timedelta(hours=5) for x in S.query(m.Recommendation))   # first-detected date is kept
    assert S.query(m.DecisionScan).count() == 2 and json.loads(S.query(m.DecisionScan).first().params_json)["blocked_days"] == 5
    assert table_snapshot(S) == before                                      # assignments, statuses, projects: all unchanged


def test_review_lifecycle_and_rules(S):
    attention_dataset(S)
    pm, ops = user(S), user(S, "Operations Manager")
    D.run_scan(S, D.DParams(), pm, now=NOW)
    rec = S.query(m.Recommendation).filter_by(rule_code="TASK_OVERDUE").one()
    D.review(S, rec, "Acknowledged", "Looking into it", ops, now=NOW + timedelta(hours=1))
    assert (rec.status, rec.reviewed_by_user_id, rec.review_note, rec.reviewed_at) == ("Acknowledged", ops.id, "Looking into it", NOW + timedelta(hours=1))
    D.run_scan(S, D.DParams(), pm, now=NOW + timedelta(days=1))
    S.refresh(rec)
    assert rec.status == "Acknowledged" and rec.review_note == "Looking into it" and rec.evidence                 # review survives a re-scan
    with pytest.raises(D.ReviewError, match="note explaining why"):
        D.review(S, rec, "Dismissed", "  ", pm)
    with pytest.raises(D.ReviewError):
        D.review(S, rec, "Resolved", "x", pm)
    D.review(S, rec, "Dismissed", "Customer agreed a later date", pm)
    D.run_scan(S, D.DParams(), pm, now=NOW + timedelta(days=2))
    S.refresh(rec); assert rec.status == "Dismissed"                          # a person's decision is respected while the condition holds
    # the condition clears (the task is completed) -> Resolved; it can no longer be reviewed
    S.query(m.Task).filter_by(title="late").update({"status": "Completed", "completed_at": NOW, "started_at": d(2026, 2, 2)}); S.commit()
    r = D.run_scan(S, D.DParams(), pm, now=NOW + timedelta(days=3))
    S.refresh(rec)
    assert r["resolved"] == 1 and rec.status == "Resolved" and rec.resolved_at == NOW + timedelta(days=3)
    with pytest.raises(D.ReviewError, match="resolved"):
        D.review(S, rec, "Acknowledged", None, pm)
    # it comes back -> a fresh episode: Open again, new detection date, previous review cleared
    S.query(m.Task).filter_by(title="late").update({"status": "In Progress", "completed_at": None}); S.commit()
    D.run_scan(S, D.DParams(), pm, now=NOW + timedelta(days=4))
    S.refresh(rec)
    assert rec.status == "Open" and rec.detected_at == NOW + timedelta(days=4) and rec.resolved_at is None and rec.review_note is None


def test_user_entered_evidence_marks_recommendation_as_not_demo(S):
    mk_task(S, "mine", P1, E1, d(2026, 2, 1), due=due(10), demo=False); S.query(m.Project).update({"is_demo": False}); S.commit()
    D.run_scan(S, D.DParams(), None, now=NOW)
    assert S.query(m.Recommendation).filter_by(rule_code="TASK_OVERDUE").one().is_demo is False


def test_every_record_in_the_evidence_exists_in_the_database():
    s, eng = make_empty_session()
    try:
        from app.seed import seed
        seed(s, now=NOW)
        ev_ = D.evaluate(s, D.DParams(), now=NOW)
        assert len(ev_["recs"]) > 5
        models = {"task": m.Task, "project": m.Project, "employee": m.Employee, "milestone": m.Milestone, "stage": m.WorkflowStage}
        for r in ev_["recs"]:
            assert r["issue"] and r["evidence"] and r["implication"] and r["suggested_action"] and r["kpi"]["formula"] and r["records"]
            assert r["severity"] in D.SEVERITIES and r["rule_code"] in D.RULE_BY_CODE
            for rec in r["records"]:
                assert s.get(models[rec["type"]], rec["id"]) is not None, rec
        assert len({r["fingerprint"] for r in ev_["recs"]}) == len(ev_["recs"])
    finally:
        s.close(); eng.dispose()


def test_empty_database_gives_no_recommendations(S):
    r = ev(S)
    assert r["recs"] == [] and isinstance(r["skipped"], list)
    assert D.run_scan(S, D.DParams(), None, now=NOW)["total_found"] == 0


# ============================== API ==============================
@pytest.fixture()
def env():
    from app.main import app
    c, eng = make_env()
    yield c
    app.dependency_overrides.clear(); eng.dispose()


def test_api_authentication_and_permissions(env):
    assert env.get("/api/decisions").status_code == 401
    assert env.post("/api/decisions/scan").status_code == 401
    for role in ("admin", "pm", "teamlead", "opsmanager"):
        assert env.get("/api/decisions", headers=H(env, role)).status_code == 200
        assert env.get("/api/decisions/rules", headers=H(env, role)).status_code == 200
    assert env.post("/api/decisions/scan", headers=H(env, "teamlead")).status_code == 403
    for role in ("admin", "pm", "opsmanager"):
        assert env.post("/api/decisions/scan", headers=H(env, role)).status_code == 200
    rid = env.get("/api/decisions", headers=H(env, "pm")).json()["items"][0]["id"]
    assert env.post(f"/api/decisions/{rid}/review", json={"status": "Acknowledged"}, headers=H(env, "teamlead")).status_code == 403
    assert env.post(f"/api/decisions/{rid}/review", json={"status": "Acknowledged"}).status_code == 401
    assert env.post(f"/api/decisions/{rid}/review", json={"status": "Acknowledged"}, headers=H(env, "opsmanager")).status_code == 200


def test_api_empty_before_first_scan_then_populated(env):
    h = H(env, "pm")
    first = env.get("/api/decisions", headers=h).json()
    assert first["items"] == [] and first["last_scan"] is None and first["summary"]["total"] == 0
    s = env.post("/api/decisions/scan", headers=h).json()
    assert s["created"] > 10 and s["resolved"] == 0 and s["skipped"]
    lst = env.get("/api/decisions", headers=h).json()
    assert lst["summary"]["total"] == s["created"] and lst["last_scan"]["run_by"] == "Aditya Verma" and lst["last_scan"]["id"] == s["scan_id"]
    sev = [i["severity"] for i in lst["items"]]
    assert sev == sorted(sev, key=lambda x: -D.SEVERITIES.index(x))                    # most severe first
    it = lst["items"][0]
    for key in ("issue", "evidence", "implication", "suggested_action", "severity", "entity", "kpi", "records", "detected_at", "thresholds", "category", "rule_name"):
        assert it[key], key
    assert it["is_demo"] is True and it["status"] == "Open"
    assert env.get(f"/api/decisions/{it['id']}", headers=h).json()["fingerprint"] == it["fingerprint"]
    assert env.get("/api/decisions/99999", headers=h).status_code == 404


def test_api_filters(env):
    h = H(env, "pm"); env.post("/api/decisions/scan", headers=h)
    allr = env.get("/api/decisions", headers=h).json()["items"]
    assert {i["rule_code"] for i in env.get("/api/decisions?rule_code=TASK_OVERDUE", headers=h).json()["items"]} == {"TASK_OVERDUE"}
    hi = env.get("/api/decisions?severity=Critical", headers=h).json()["items"]
    assert hi and all(i["severity"] == "Critical" for i in hi) and len(hi) < len(allr)
    pj = env.get("/api/decisions?project_id=4", headers=h).json()["items"]
    assert pj and all(i["project_id"] == 4 for i in pj)
    assert all("testing" in (i["entity"]["label"] + i["issue"]).lower() for i in env.get("/api/decisions?q=testing", headers=h).json()["items"])
    assert env.get("/api/decisions?severity=Huge", headers=h).status_code == 422
    assert env.get("/api/decisions?status=Bogus", headers=h).status_code == 422
    assert env.get("/api/decisions?status=Resolved", headers=h).json()["items"] == []


def test_api_review_flow_and_validation(env):
    h = H(env, "pm"); env.post("/api/decisions/scan", headers=h)
    it = env.get("/api/decisions", headers=h).json()["items"][0]
    rv = lambda body, rid=it["id"], hh=h: env.post(f"/api/decisions/{rid}/review", json=body, headers=hh)
    assert rv({"status": "Dismissed"}).status_code == 422 and rv({"status": "Dismissed", "note": "  "}).status_code == 422
    assert rv({"status": "Resolved"}).status_code == 422 and rv({"status": "nope"}).status_code == 422 and rv({"note": "x"}).status_code == 422
    assert rv({"status": "Acknowledged", "extra": 1}).status_code == 422
    assert rv({"status": "Acknowledged", "note": "x" * 1001}).status_code == 422
    assert rv({"status": "Acknowledged"}, rid=99999).status_code == 404
    ok = rv({"status": "Actioned", "note": "Reassigned in the planning meeting"}).json()
    assert ok["status"] == "Actioned" and ok["review"]["by"] == "Aditya Verma" and ok["review"]["note"].startswith("Reassigned") and ok["review"]["at"]
    env.post("/api/decisions/scan", headers=h)
    assert env.get(f"/api/decisions/{it['id']}", headers=h).json()["status"] == "Actioned"          # survives a re-scan
    assert rv({"status": "Dismissed", "note": "Not relevant this quarter"}, hh=H(env, "admin")).json()["review"]["by"] == "Demo Administrator"
    assert env.get("/api/decisions?status=Dismissed", headers=h).json()["summary"]["total"] == 1


def test_api_scan_parameters_and_rules_catalogue(env):
    h = H(env, "ops" if False else "opsmanager")
    for bad in ({"blocked_days": 0}, {"weeks": 99}, {"underutilised_pct": 120}, {"overload_pct": 60, "underutilised_pct": 70}, {"nonsense": 1}, {"handoff_hours": -1}):
        assert env.post("/api/decisions/scan", json=bad, headers=h).status_code == 422, bad
    loose = env.post("/api/decisions/scan", json={"blocked_days": 1, "overdue_min_days": 30}, headers=h).json()
    assert loose["params"]["blocked_days"] == 1 and loose["params"]["overdue_min_days"] == 30
    rules = env.get("/api/decisions/rules", headers=h).json()
    assert len(rules["rules"]) == 12 and rules["defaults"]["blocked_days"] == 5 and any("no machine learning" in p for p in rules["principles"])
    assert all(r["when"] and r["severity"] for r in rules["rules"])


def test_api_scan_changes_no_operational_data(env):
    S = env.session_factory()
    before = table_snapshot(S)
    env.post("/api/decisions/scan", headers=H(env, "pm"))
    it = env.get("/api/decisions", headers=H(env, "pm")).json()["items"][0]
    env.post(f"/api/decisions/{it['id']}/review", json={"status": "Acknowledged"}, headers=H(env, "pm"))
    S2 = env.session_factory()
    assert table_snapshot(S2) == before
    S.close(); S2.close()
