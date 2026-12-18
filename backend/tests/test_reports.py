"""Milestone 4: Reports tests. Known-answer datasets, 'same calculation as the dashboards' checks, CSV/PDF export behaviour,
filters, empty/invalid input, authentication and roles. Run: pytest -q"""
import csv
import io
from datetime import date

import pytest

from app import analytics as A
from app import decisions as D
from app import models as m
from app import process as P
from app import reports as R
from app.workload import compute_workload
from tests.builders import NOW, E1, E2, P1, P2, d, mk_task, world
from tests.support import headers as H
from tests.support import make_empty_session, make_env
from tests.test_analytics import dataset

IDS = [r["id"] for r in R.CATALOGUE]


@pytest.fixture()
def S():
    s, eng = make_empty_session()
    world(s)
    yield s
    s.close(); eng.dispose()


def rep(S, rid, **kw):
    return R.build_report(S, rid, R.RFilters(**kw), now=NOW)


def sec(r, title):
    return next(s for s in r["sections"] if s["title"] == title)


def kv(r, title):
    return {x["metric"]: x for x in sec(r, title)["rows"]}


# ================================ structure ================================
def test_catalogue_has_the_eight_required_reports():
    assert IDS == ["project_performance", "task_status", "workforce_capacity", "process_efficiency", "bottleneck", "rework_analysis", "operational_risk", "management_summary"]
    assert all(r["title"] and r["description"] and r["filters"] for r in R.CATALOGUE)


@pytest.mark.parametrize("rid", IDS)
def test_every_report_is_self_describing(S, rid):
    dataset(S)
    r = rep(S, rid)
    assert r["report_id"] == rid and r["title"] == R.BY_ID[rid]["title"] and r["generated_at"] == NOW.isoformat()
    assert r["period"]["label"] and r["kpi_definitions"] and r["data_notes"] and r["sections"]
    assert r["data_basis"]["note"] and "Demonstration records are synthetic" in " ".join(r["data_notes"])
    for s in r["sections"]:
        keys = [c["key"] for c in s["columns"]]
        assert s["kind"] == "table" and s["title"] and len(keys) == len(set(keys))
        for row in s["rows"]:
            assert set(row) <= set(keys), (rid, s["title"], set(row) - set(keys))
    for dfn in r["kpi_definitions"]:
        assert dfn["name"] and dfn["formula"] and dfn["source"]


@pytest.mark.parametrize("rid", IDS)
def test_every_report_handles_an_empty_database(S, rid):
    r = rep(S, rid)
    assert r["sections"] and r["data_basis"].get("demo_tasks", 0) == 0
    assert len(R.to_csv(r)) > 100 and R.to_pdf(r)[:4] == b"%PDF"


# ================================ known answers ================================
def test_task_status_known_answer(S):
    dataset(S)
    r = rep(S, "task_status")
    k = kv(r, "Task status summary")
    assert (k["Tasks in scope"]["value"], k["Not Started"]["value"], k["In Progress"]["value"], k["Blocked"]["value"], k["Completed"]["value"]) == (7, 1, 1, 1, 4)
    assert k["Overdue (open, past due date)"]["value"] == 1 and k["Open without an owner"]["value"] == 0
    pri = {x["priority"]: x for x in sec(r, "Priority by status")["rows"]}
    assert (pri["Medium"]["total"], pri["Medium"]["completed"], pri["Medium"]["blocked"], pri["High"]["total"]) == (7, 4, 1, 0)
    reg = sec(r, "Task register")["rows"]
    assert len(reg) == 7 and [x["id"] for x in reg] == sorted(x["id"] for x in reg)
    late = next(x for x in reg if x["title"] == "D")
    assert (late["overdue"], late["status"], late["assignee"], late["project"], late["demo"]) == ("Yes", "Blocked", "Bob Two", "P2", "Yes")
    assert next(x for x in reg if x["title"] == "F")["assignee"] is None            # unassigned: blank, not a made-up name


def test_project_performance_known_answer(S):
    dataset(S)
    r = rep(S, "project_performance")
    p = {x["code"]: x for x in sec(r, "Project comparison")["rows"]}
    assert (p["P1"]["tasks"], p["P1"]["completed"], p["P1"]["progress"], p["P1"]["overdue"], p["P1"]["on_time"], p["P1"]["on_time_n"], p["P1"]["cycle"], p["P1"]["rework"]) == (4, 4, 100.0, 0, 66.7, 3, 27.0, 2)
    assert (p["P2"]["tasks"], p["P2"]["progress"], p["P2"]["open"], p["P2"]["overdue"], p["P2"]["blocked"], p["P2"]["cycle"]) == (3, 0.0, 3, 1, 1, None)
    k = kv(r, "Key performance indicators")
    assert (k["Tasks completed"]["value"], k["On-time completion rate"]["value"], k["Backlog (open tasks)"]["value"]) == (4, 66.7, 3)
    assert sec(r, "Milestones")["rows"] == []


def test_milestone_states_are_reported(S):
    dataset(S)
    S.add_all([m.Milestone(project_id=P2, name="UAT", due_date=date(2026, 3, 20), completed_date=None, is_demo=True),
               m.Milestone(project_id=P2, name="Go-live", due_date=date(2026, 6, 1), completed_date=None, is_demo=True),
               m.Milestone(project_id=P1, name="Kick-off", due_date=date(2026, 1, 15), completed_date=date(2026, 1, 14), is_demo=True)]); S.commit()
    ms = {x["milestone"]: x for x in sec(rep(S, "project_performance"), "Milestones")["rows"]}
    assert (ms["UAT"]["state"], ms["UAT"]["days_overdue"]) == ("Overdue", 11) and ms["Go-live"]["state"] == "Upcoming" and ms["Kick-off"]["state"] == "Completed"


def test_workforce_capacity_known_answer(S):
    dataset(S)
    r = rep(S, "workforce_capacity")
    e = {x["name"]: x for x in sec(r, "Planned utilisation by employee (next 4 weeks)")["rows"]}
    assert e["Eve One"]["capacity"] == 160.0 and e["Eve One"]["assigned"] == 10.0 and abs(e["Eve One"]["util"] - 6.25) < 0.06 and e["Eve One"]["open"] == 1
    assert e["Bob Two"]["overdue"] == 1 and e["Bob Two"]["blocked"] == 1
    assert kv(r, "Unassigned work")["Open tasks with no owner"]["value"] == 0
    weeks = sec(r, "Weekly logged effort against capacity records")["rows"]
    assert weeks and all(w["has"] == "No" and w["capacity"] is None and w["util"] is None for w in weeks)      # no capacity records: blank, not 0%


def test_period_filters_and_labels(S):
    dataset(S)
    r = rep(S, "project_performance", date_from=date(2026, 2, 1), date_to=date(2026, 2, 28))
    assert r["period"]["label"] == "2026-02-01 to 2026-02-28" and r["period"]["date_from"] == "2026-02-01"
    assert kv(r, "Key performance indicators")["Tasks completed"]["value"] == 2
    assert rep(S, "project_performance")["period"]["label"] == "All recorded history"
    risk = rep(S, "operational_risk", date_from=date(2026, 2, 1), project_id=P2)
    assert "date_from" in risk["ignored_filters"] and "does not apply" in risk["period"]["label"] and any("not applicable" in n for n in risk["data_notes"])
    assert rep(S, "project_performance", project_id=P2)["filters"] == {"Project": "P2 Project 2"}
    assert [x["code"] for x in sec(rep(S, "project_performance", project_id=P2), "Project comparison")["rows"]] == ["P2"]
    assert len(sec(rep(S, "task_status", team_id=1), "Task register")["rows"]) == 4        # A, B, C (stage visits by Alpha) + G (owner)


def test_invalid_input(S):
    with pytest.raises(R.ReportError, match="date_from"):
        rep(S, "task_status", date_from=date(2026, 3, 5), date_to=date(2026, 3, 1))
    with pytest.raises(KeyError):
        rep(S, "no_such_report")
    with pytest.raises(R.ReportError, match="more than 60"):
        rep(S, "management_summary", date_from=date(2015, 1, 1))


def test_archived_tasks_are_excluded(S):
    dataset(S)
    S.query(m.Task).filter_by(title="A").update({"is_archived": True}); S.commit()
    assert len(sec(rep(S, "task_status"), "Task register")["rows"]) == 6


# ================================ same calculations as the dashboards ================================
@pytest.fixture()
def env():
    from app.main import app
    c, eng = make_env()
    yield c
    app.dependency_overrides.clear(); eng.dispose()


def test_reports_use_the_same_numbers_as_the_dashboards(env):
    S = env.session_factory()
    a = A.analytics(S, A.AFilters(granularity="month"))
    cards = {k["key"]: k for k in a["kpis"]}
    mgmt = rep_live(S, "management_summary")
    hk = {x["metric"]: x for x in sec(mgmt, "Headline KPIs")["rows"]}
    for key in ("completed_tasks", "on_time_rate", "median_cycle_days", "backlog", "overdue_tasks", "blocked_tasks", "rework_records"):
        assert hk[cards[key]["label"]]["value"] == cards[key]["value"], key
    # dashboard KPIs (existing Overview endpoint)
    ov = {k["key"]: k["value"] for k in env.get("/api/overview", headers=H(env, "pm")).json()["kpis"]}
    assert hk["On-time completion rate"]["value"] == ov["on_time_rate"] and hk["Overdue tasks"]["value"] == ov["overdue_tasks"] and hk["Blocked tasks"]["value"] == ov["blocked_tasks"]
    ts = kv(rep_live(S, "task_status"), "Task status summary")
    summ = env.get("/api/tasks/summary", headers=H(env, "pm")).json()
    assert (ts["Tasks in scope"]["value"], ts["Completed"]["value"], ts["Blocked"]["value"], ts["Overdue (open, past due date)"]["value"], ts["Open without an owner"]["value"]) == (summ["total"], summ["completed"], summ["blocked"], summ["overdue"], summ["unassigned"])
    c = P.build_context(S, P.Filters(), now=None); pr = P.Params()
    du, bn, rw = P.durations(c, pr), P.bottlenecks(c, pr), P.rework(c, pr)
    pe = rep_live(S, "process_efficiency")
    cyc = kv(pe, "Cycle time")
    assert cyc["Median cycle time (days)"]["value"] == du["cycle_time"]["median_days"] and cyc["Completed tasks with both timestamps"]["value"] == du["cycle_time"]["n"]
    stage = {x["stage"]: x for x in sec(pe, "Timings by workflow stage (hours)")["rows"]}
    assert stage["Testing"]["wait_med"] == next(s for s in du["stages"] if s["stage"] == "Testing")["waiting"]["median"]
    bt = {x["stage"]: x for x in sec(rep_live(S, "bottleneck"), "Bottleneck ranking")["rows"]}
    assert [x["stage"] for x in sorted(bt.values(), key=lambda x: x["rank"])] == [r["stage"] for r in bn["ranking"]] and bt["Testing"]["flagged"] == "Yes"
    rwr = rep_live(S, "rework_analysis")
    assert kv(rwr, "Rework summary")["Rework records"]["value"] == rw["totals"]["records"] == 7
    assert [x["count"] for x in sec(rwr, "Pareto of rework reasons")["rows"]] == [x["count"] for x in rw["pareto"]["rows"]]
    wl = compute_workload(S, weeks=4)
    cap = {x["name"]: x for x in sec(rep_live(S, "workforce_capacity"), "Planned utilisation by employee (next 4 weeks)")["rows"]}
    assert all(cap[e["name"]]["assigned"] == e["assigned_hours"] and cap[e["name"]]["util"] == e["utilisation_pct"] for e in wl["employees"])
    risk = sec(rep_live(S, "operational_risk"), "Recommendations")["rows"]
    assert len(risk) == len(D.evaluate(S, D.DParams())["recs"]) and risk[0]["sev"] in D.SEVERITIES
    S.close()


def rep_live(S, rid, **kw):
    return R.build_report(S, rid, R.RFilters(**kw))


def test_operational_risk_shows_the_review_decision(env):
    h = H(env, "pm")
    env.post("/api/decisions/scan", headers=h)
    first = env.get("/api/decisions", headers=h).json()["items"][0]
    env.post(f"/api/decisions/{first['id']}/review", json={"status": "Actioned", "note": "Discussed at planning"}, headers=h)
    rows = env.get("/api/reports/operational_risk", headers=h).json()["sections"][2]["rows"]
    hit = next(r for r in rows if r["issue"] == first["issue"])
    assert (hit["status"], hit["reviewer"], hit["note"]) == ("Actioned", "Aditya Verma", "Discussed at planning") and hit["detected"]
    assert {r["status"] for r in rows if r is not hit} == {"Open"}                      # everything not reviewed is shown as Open
    unscanned = make_env()
    try:
        rows2 = unscanned[0].get("/api/reports/operational_risk", headers=H(unscanned[0], "pm")).json()["sections"][2]["rows"]
        assert rows2 and all(r["status"].startswith("Not yet reviewed") and r["detected"] is None for r in rows2)   # before any analysis run
    finally:
        from app.main import app
        app.dependency_overrides.clear(); unscanned[1].dispose()


# ================================ CSV ================================
def parse(b):
    assert b[:3] == b"\xef\xbb\xbf"                       # UTF-8 BOM so Excel reads non-ASCII names correctly
    return list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))


def test_csv_structure_conventions_and_missing_vs_zero(S):
    dataset(S)
    r = rep(S, "project_performance")
    rows = parse(R.to_csv(r))
    assert rows[0] == ["Report", "Project performance report"] and rows[1][0] == "Reporting period" and rows[2][0] == "Generated" and rows[3][0] == "Filters"
    assert rows[4][0] == "Data basis" and "demonstration" in rows[4][1] and rows[5][0] == "Conventions" and "Empty cell = not available" in rows[5][1]
    flat = [x for row in rows for x in row]
    for title in ("Key performance indicators", "Project comparison", "Milestones", "KPI definitions", "Data notes"):
        assert title in flat
    i = rows.index(["Project comparison"])
    header, p1, p2 = rows[i + 1], rows[i + 2], rows[i + 3]
    assert header[0] == "Project" and header[-1] == "Rework rate %"
    col = header.index("Median cycle (days)")
    assert p1[col] == "27.0" and p2[col] == ""                                    # missing is blank ...
    assert p2[header.index("Progress %")] == "0.0" and p2[header.index("Completed")] == "0"   # ... a recorded zero stays 0
    assert len(rows[i + 2]) == len(header)


def test_csv_neutralises_spreadsheet_formulas_and_keeps_unicode(S):
    dataset(S)
    mk_task(S, "=HYPERLINK(\"http://x\",\"hi\")", P1, E1, d(2026, 3, 20), "In Progress", d(2026, 3, 21))
    mk_task(S, "-2+3 and @sum", P1, E1, d(2026, 3, 20), "In Progress", d(2026, 3, 21))
    mk_task(S, "Rāj Kumār – résumé ✓", P1, E1, d(2026, 3, 20), "In Progress", d(2026, 3, 21)); S.commit()
    rows = parse(R.to_csv(rep(S, "task_status")))
    flat = [x for row in rows for x in row]
    assert "'=HYPERLINK(\"http://x\",\"hi\")" in flat and "'-2+3 and @sum" in flat
    assert not any(x.startswith("=") for x in flat)
    assert "Rāj Kumār – résumé ✓" in flat                                          # CSV keeps every character
    assert rep(S, "task_status")["sections"][2]["rows"][-3]["title"].startswith("=")   # the on-screen data is untouched; only the export escapes


def test_csv_single_section_export(S):
    dataset(S)
    r = rep(S, "task_status")
    rows = parse(R.to_csv(r, section="3"))
    assert rows[0][:3] == ["ID", "Project", "Task"] and len(rows) == 1 + 7
    assert parse(R.to_csv(r, section="3-task-register")) == rows
    assert "Report" not in [x[0] for x in rows]                                    # no metadata: a clean machine-readable table
    with pytest.raises(R.ReportError, match="unknown section"):
        R.to_csv(r, section="nope")


# ================================ PDF ================================
def test_pdf_is_valid_contains_the_report_and_survives_odd_text(S):
    dataset(S)
    mk_task(S, "Rāj → ✓ <b>bold</b> & ‘quotes’", P1, E1, d(2026, 3, 20), "In Progress", d(2026, 3, 21)); S.commit()
    r = rep(S, "task_status")
    raw = R.to_pdf(r, compress=False)
    assert raw[:5] == b"%PDF-" and raw.rstrip().endswith(b"%%EOF") and b"/Type /Page" in raw
    for needle in (b"Task", b"Reporting", b"Priority", b"definitions", b"Page 1"):
        assert needle in raw, needle
    assert R.to_pdf(r)[:4] == b"%PDF" and len(R.to_pdf(r)) > 1500
    assert R._pdf_text("Rāj → ✓") == "R?j ? ?" or "?" in R._pdf_text("Rāj → ✓")
    assert R._pdf_text("a<b>&c") == "a&lt;b&gt;&amp;c" and R._pdf_text(None) == "n/a" and R._pdf_text(True) == "Yes"


def test_pdf_row_cap_is_disclosed(S, monkeypatch):
    dataset(S)
    monkeypatch.setattr(R, "PDF_ROW_CAP", 2)
    assert b"Showing the first 2 of 7 rows" in R.to_pdf(rep(S, "task_status"), compress=False)


# ================================ API ================================
@pytest.mark.parametrize("path", ["/api/reports", "/api/reports/task_status", "/api/reports/task_status/export?format=csv", "/api/reports/task_status/export?format=pdf"])
def test_api_requires_login(env, path):
    assert env.get(path).status_code == 401
    assert env.get(path, headers={"Authorization": "Bearer junk"}).status_code == 401


@pytest.mark.parametrize("role", ["admin", "pm", "teamlead", "opsmanager"])
def test_api_every_role_can_preview_and_export_every_report(env, role):
    h = H(env, role)
    assert [r["id"] for r in env.get("/api/reports", headers=h).json()["reports"]] == IDS
    for rid in IDS:
        j = env.get(f"/api/reports/{rid}", headers=h)
        assert j.status_code == 200 and j.json()["title"] == R.BY_ID[rid]["title"] and all(s["key"] for s in j.json()["sections"])
        c = env.get(f"/api/reports/{rid}/export?format=csv", headers=h)
        assert c.status_code == 200 and c.headers["content-type"].startswith("text/csv") and c.content[:3] == b"\xef\xbb\xbf"
        assert c.headers["content-disposition"].startswith(f'attachment; filename="{rid}_') and c.headers["content-disposition"].endswith('.csv"')
    p = env.get("/api/reports/management_summary/export?format=pdf", headers=h)
    assert p.status_code == 200 and p.headers["content-type"] == "application/pdf" and p.content[:4] == b"%PDF" and p.headers["content-disposition"].endswith('.pdf"')


def test_api_validation_and_errors(env):
    h = H(env, "pm")
    assert env.get("/api/reports/nope", headers=h).status_code == 404
    assert env.get("/api/reports/nope/export", headers=h).status_code == 404
    assert env.get("/api/reports/task_status?date_from=2026-05-02&date_to=2026-05-01", headers=h).status_code == 422
    assert env.get("/api/reports/task_status/export?date_from=2026-05-02&date_to=2026-05-01", headers=h).status_code == 422
    for q in ("date_from=garbage", "project_id=abc", "weeks=0", "weeks=99"):
        assert env.get(f"/api/reports/workforce_capacity?{q}", headers=h).status_code == 422, q
    assert env.get("/api/reports/task_status/export?format=xlsx", headers=h).status_code == 422
    assert env.get("/api/reports/task_status/export?format=pdf&section=1", headers=h).status_code == 422
    assert env.get("/api/reports/task_status/export?format=csv&section=zzz", headers=h).status_code == 422
    for method in ("post", "put", "delete", "patch"):
        assert getattr(env, method)("/api/reports/task_status", headers=H(env, "admin")).status_code == 405
        assert getattr(env, method)("/api/reports", headers=H(env, "admin")).status_code == 405


def test_api_csv_section_export_matches_the_preview(env):
    h = H(env, "opsmanager")
    j = env.get("/api/reports/project_performance", headers=h).json()
    sk = next(s for s in j["sections"] if s["title"] == "Project comparison")
    c = env.get(f"/api/reports/project_performance/export?format=csv&section={sk['key']}", headers=h)
    rows = parse(c.content)
    assert [x for x in rows[0]] == [col["label"] for col in sk["columns"]] and len(rows) == 1 + len(sk["rows"]) == 6
    assert sk["key"] in c.headers["content-disposition"]


def test_api_filters_and_user_entered_data_appear_in_reports(env):
    h = H(env, "pm")
    full = env.get("/api/reports/task_status", headers=h).json()
    one = env.get("/api/reports/task_status?project_id=1", headers=h).json()
    assert len(full["sections"][2]["rows"]) == 50 and 0 < len(one["sections"][2]["rows"]) < 50 and one["filters"] == {"Project": "PRJ-001 Customer Portal Revamp"}
    assert full["data_basis"]["demo_tasks"] == 50 and full["data_basis"]["user_entered_tasks"] == 0
    pid = env.post("/api/projects", json=dict(code="RP-1", name="RP", start_date="2026-11-01", expected_end_date="2027-02-01"), headers=h).json()["id"]
    tid = env.post("/api/tasks", json=dict(project_id=pid, title="=cmd|calc", estimated_hours=4, assignee_id=6), headers=h).json()["id"]
    mine = env.get(f"/api/reports/task_status?project_id={pid}", headers=h).json()
    reg = mine["sections"][2]["rows"]
    assert len(reg) == 1 and reg[0]["demo"] == "No" and mine["data_basis"] == dict(demo_tasks=0, user_entered_tasks=1, note=mine["data_basis"]["note"])
    csvtxt = env.get(f"/api/reports/task_status/export?format=csv&project_id={pid}", headers=h).content.decode("utf-8-sig")
    assert "'=cmd|calc" in csvtxt and ",=cmd|calc" not in csvtxt
    env.post(f"/api/tasks/{tid}/archive", headers=h)
    assert env.get(f"/api/reports/task_status?project_id={pid}", headers=h).json()["sections"][2]["rows"] == []
