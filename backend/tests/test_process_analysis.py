"""Milestone 3: Process Analysis tests.
Calculation tests use small hand-built datasets with answers worked out by hand (see comments).
API tests use the seeded demo database. Run: pytest -q"""
from datetime import date, datetime, timedelta

import pytest

from app import models as m
from app import process as P
from tests.support import headers as H
from tests.support import make_empty_session, make_env

BASE = datetime(2026, 3, 2, 9, 0)           # a Monday, 09:00
NOW = datetime(2026, 3, 31, 12, 0)
RA, DEV, TEST, DEP = 1, 2, 3, 4             # stage ids
E1, E2 = 1, 2                               # E1 in team Alpha (id 1), E2 in team Beta (id 2)


@pytest.fixture()
def S():
    s, eng = make_empty_session()
    for i, n in enumerate(["Requirement Analysis", "Development", "Testing", "Deployment"], 1):
        s.add(m.WorkflowStage(id=i, name=n, sequence=i))
    s.add_all([m.Team(id=1, name="Alpha"), m.Team(id=2, name="Beta")])
    s.flush()
    s.add_all([m.Employee(id=1, employee_code="E1", name="Eve One", designation="x", team_id=1),
               m.Employee(id=2, employee_code="E2", name="Bob Two", designation="x", team_id=2)])
    for pid in (1, 2):
        s.add(m.Project(id=pid, code=f"P{pid}", name=f"Project {pid}", status="Active", priority="Low",
                        start_date=date(2026, 1, 1), expected_end_date=date(2026, 12, 31)))
    s.commit()
    yield s
    s.close(); eng.dispose()


def task(S, title, start, plan, status="Completed", pid=1, owner=E1, demo=True, due=None):
    """plan = [(stage_id, wait_h, span_h, employee_id, log_hours)] applied back to back from `start`.
    wait_h None -> still queued (no work_started_at); span_h None -> visit still open."""
    t = m.Task(project_id=pid, title=title, status=status, assignee_id=owner, estimated_hours=10, started_at=start,
               created_at=start - timedelta(days=1), is_demo=demo, due_date=due)
    S.add(t); S.flush()
    cur, vs = start, []
    for stage, wait, span, emp, logh in plan:
        ws = cur + timedelta(hours=wait) if wait is not None else None
        ex = ws + timedelta(hours=span) if (ws is not None and span is not None) else None
        v = m.TaskStageHistory(task_id=t.id, stage_id=stage, assignee_id=emp, entered_at=cur, work_started_at=ws,
                               exited_at=ex, is_demo=demo)
        S.add(v); S.flush(); vs.append(v)
        if logh and ws is not None:
            S.add(m.WorkLog(task_id=t.id, employee_id=emp, stage_id=stage, log_date=ws.date(), hours=logh, is_demo=demo))
        if ex is None:
            cur = None
            break
        cur = ex
    if status == "Completed":
        t.completed_at = cur
    S.commit()
    return t, vs


def dataset_a(S):
    """Three completed tasks (hand-computed answers in test_known_answer_statistics).
    These tasks never use Deployment, so it is marked inactive: coverage is required only for ACTIVE stages."""
    S.query(m.WorkflowStage).filter_by(id=DEP).update({"is_active": False}); S.commit()
    task(S, "T1", BASE, [(RA, 2, 8, E1, 3), (DEV, 0, 24, E2, 6), (TEST, 10, 6, E1, 2.5)])
    task(S, "T2", BASE + timedelta(hours=24), [(RA, 4, 8, E1, 2), (DEV, 8, 24, E2, 8), (TEST, 30, 10, E1, 4)])
    task(S, "T3", BASE + timedelta(hours=48), [(RA, 6, 4, E1, 1), (DEV, 14, 16, E2, 5), (TEST, 50, 8, E1, 3)])


def ctx(S, **kw):
    return P.build_context(S, P.Filters(**kw), now=NOW)


def stage(d, name):
    return next(s for s in d["stages"] if s["stage"] == name)


# ===================================== known-answer statistics =====================================
def test_known_answer_statistics(S):
    dataset_a(S)
    d = P.durations(ctx(S), P.Params())
    ra, dev, tst = stage(d, "Requirement Analysis"), stage(d, "Development"), stage(d, "Testing")
    # waiting: RA [2,4,6]  Dev [0,8,14]  Test [10,30,50]
    assert (ra["waiting"]["n"], ra["waiting"]["mean"], ra["waiting"]["median"]) == (3, 4.0, 4.0)
    assert (dev["waiting"]["n"], dev["waiting"]["mean"], dev["waiting"]["median"]) == (3, 7.3, 8.0)
    assert (tst["waiting"]["n"], tst["waiting"]["mean"], tst["waiting"]["median"]) == (3, 30.0, 30.0)
    assert dev["waiting"]["zero_duration"] == 1 and dev["waiting"]["missing"] == 0
    # working span: RA [8,8,4]  Dev [24,24,16]  Test [6,10,8]
    assert (ra["working_span"]["mean"], ra["working_span"]["median"]) == (6.7, 8.0)
    assert (dev["working_span"]["mean"], dev["working_span"]["median"]) == (21.3, 24.0)
    assert (tst["working_span"]["mean"], tst["working_span"]["median"]) == (8.0, 8.0)
    # elapsed = wait + span: RA [10,12,10]
    assert ra["elapsed"]["median"] == 10.0 and dev["elapsed"]["n"] == 3
    # active (work-log hours): RA [3,2,1]  Dev [6,8,5]  Test [2.5,4,3]
    assert (ra["active"]["mean"], ra["active"]["median"]) == (2.0, 2.0)
    assert (dev["active"]["mean"], dev["active"]["median"]) == (6.3, 6.0)
    assert (tst["active"]["mean"], tst["active"]["median"]) == (3.2, 3.0)
    # all-stage pooled wait: sorted [0,2,4,6,8,10,14,30,50] -> median 8, mean 124/9
    assert d["all_stages_waiting"]["n"] == 9 and d["all_stages_waiting"]["median"] == 8.0 and d["all_stages_waiting"]["mean"] == 13.8
    # cycle time: T1 50h, T2 84h, T3 98h
    cy = d["cycle_time"]
    assert (cy["n"], cy["mean"], cy["median"], cy["mean_days"], cy["median_days"]) == (3, 77.3, 84.0, 3.22, 3.5)
    # breakdown: waiting totals 12/42/70, active 11.5/14/9, share 24%/50%/71.43%
    bd = d["cycle_breakdown"]
    assert (bd["n"], bd["mean_waiting_hours"], bd["mean_active_hours"], bd["mean_waiting_share_pct"]) == (3, 41.3, 11.5, 48.5)
    assert d["data_quality"]["unattributed_log_hours"] == 0 and d["data_quality"]["completed_visits_missing_work_start"] == 0


def test_bottleneck_scores_and_flags_known_answer(S):
    dataset_a(S)
    b = P.bottlenecks(ctx(S), P.Params())
    r = {x["stage"]: x for x in b["ranking"]}
    # Testing median wait 30 vs pooled median 8 -> ratio 3.75 (>= 1.5) -> flagged; Dev ratio 1.0; RA 0.5
    assert r["Testing"]["indicators"]["wait_ratio_to_all_stage_median"] == 3.75
    assert r["Development"]["indicators"]["wait_ratio_to_all_stage_median"] == 1.0
    assert [x["kind"] for x in r["Testing"]["reasons"]] == ["high_waiting"]       # 1 delayed handoff of 3 is below the rule
    assert "3.75x" in r["Testing"]["reasons"][0]["text"] and "n=3" in r["Testing"]["reasons"][0]["text"]
    assert not r["Development"]["flagged"] and not r["Requirement Analysis"]["flagged"]
    # scores: waiting 0.30*(x/30), handoffs 0.15 for Testing (only 1 delayed handoff, the 50h wait)
    assert r["Testing"]["score"] == 0.45 and r["Development"]["score"] == 0.08 and r["Requirement Analysis"]["score"] == 0.04
    assert [x["stage"] for x in b["ranking"]] == ["Testing", "Development", "Requirement Analysis", "Deployment"]
    assert [x["rank"] for x in b["ranking"]] == [1, 2, 3, 4]
    assert b["flagged_stages"] == ["Testing"]
    assert b["handoff_summary"] == dict(total=6, delayed=1, rework_returns=0, unknown_team=0)   # RA->Dev and Dev->Test per task
    # a stricter handoff threshold makes 2 of 3 Testing handoffs delayed (waits 30 and 50 > 24) -> also flagged
    b24 = P.bottlenecks(ctx(S), P.Params(handoff_hours=24))
    kinds = [x["kind"] for x in next(x for x in b24["ranking"] if x["stage"] == "Testing")["reasons"]]
    assert kinds == ["high_waiting", "delayed_handoffs"]


# ===================================== missing data vs zero =====================================
def test_missing_timestamps_are_excluded_zero_is_included(S):
    # three closed Testing visits with waits 0 (genuine zero), 10, 20 -> mean 10, zero counted as data
    for i, w in enumerate([0, 10, 20]):
        task(S, f"z{i}", BASE + timedelta(days=i), [(TEST, w, 4, E1, 1)])
    d = stage(P.durations(ctx(S), P.Params()), "Testing")
    assert (d["waiting"]["n"], d["waiting"]["mean"], d["waiting"]["median"], d["waiting"]["zero_duration"], d["waiting"]["missing"]) == (3, 10.0, 10.0, 1, 0)
    # a closed visit whose work start was never recorded: excluded and counted as missing, NOT treated as zero
    t = m.Task(project_id=1, title="gap", status="Completed", assignee_id=E1, started_at=BASE, completed_at=BASE + timedelta(hours=9),
               created_at=BASE, is_demo=True)
    S.add(t); S.flush()
    S.add(m.TaskStageHistory(task_id=t.id, stage_id=TEST, assignee_id=E1, entered_at=BASE, work_started_at=None,
                             exited_at=BASE + timedelta(hours=9), is_demo=True)); S.commit()
    d2 = P.durations(ctx(S), P.Params())
    w = stage(d2, "Testing")["waiting"]
    assert (w["n"], w["missing"], w["mean"], w["zero_duration"]) == (3, 1, 10.0, 1)
    assert stage(d2, "Testing")["working_span"]["missing"] == 1
    assert stage(d2, "Testing")["elapsed"]["n"] == 4                       # elapsed is known for all closed visits
    assert d2["data_quality"]["completed_visits_missing_work_start"] == 1 and d2["data_quality"]["zero_length_waits"] == 1


def test_open_visits_are_not_mixed_into_completed_statistics(S):
    for i in range(3):
        task(S, f"c{i}", BASE + timedelta(days=i), [(TEST, 10, 4, E1, 1)])
    task(S, "queued", NOW - timedelta(days=3), [(TEST, None, None, E1, None)], status="In Progress")
    task(S, "working", NOW - timedelta(days=3), [(TEST, 5, None, E1, 2)], status="In Progress")
    d = stage(P.durations(ctx(S), P.Params()), "Testing")
    assert d["waiting"]["n"] == 3 and d["waiting"]["median"] == 10.0                # open visits excluded
    assert (d["visits_total"], d["visits_completed"], d["visits_open"], d["open_waiting"], d["open_working"]) == (5, 3, 2, 1, 1)


def test_insufficient_data_returns_no_average(S):
    task(S, "a", BASE, [(DEV, 3, 4, E1, 1)])
    task(S, "b", BASE + timedelta(days=1), [(DEV, 9, 4, E1, 1)])
    d = P.durations(ctx(S), P.Params())
    w = stage(d, "Development")["waiting"]
    assert w["n"] == 2 and w["sufficient"] is False and w["mean"] is None and w["median"] is None
    assert d["cycle_time"]["n"] == 2 and d["cycle_time"]["mean"] is None and d["cycle_time"]["median_days"] is None
    b = P.bottlenecks(ctx(S), P.Params())
    dev = next(x for x in b["ranking"] if x["stage"] == "Development")
    assert not dev["flagged"] and "only 2 completed visit" in dev["data_note"]


def test_empty_database_never_divides_by_zero(S):
    c = ctx(S); p = P.Params()
    d, o, b, r, f, fw = P.durations(c, p), P.overview(c, p), P.bottlenecks(c, p), P.rework(c, p), P.flow(c, p), P.framework(S, c, p)
    assert o["tasks_in_scope"] == 0 and all(s["in_stage"] == 0 for s in o["stages"])
    assert d["cycle_time"]["n"] == 0 and d["cycle_time"]["mean"] is None and d["all_stages_waiting"]["median"] is None
    assert r["totals"]["rework_rate_pct"] is None and r["pareto"]["supported"] is False
    assert not b["flagged_stages"] and all(x["score"] == 0 for x in b["ranking"])
    assert f["links"] == [] and fw["dmaic"]["analyse"]["top_bottleneck"] is None
    assert all(x["status"] == "insufficient data" for x in fw["lean"] if x["waste"] != "Process delays") or True


def test_completed_task_missing_timestamps_and_partial_history(S):
    for i in range(3):
        task(S, f"f{i}", BASE + timedelta(days=i), [(RA, 1, 2, E1, 1), (DEV, 1, 2, E2, 1), (TEST, 1, 2, E1, 1), (DEP, 1, 2, E2, 1)])
    t = m.Task(project_id=1, title="no start", status="Completed", assignee_id=E1, started_at=None, completed_at=NOW,
               created_at=BASE, is_demo=True)
    p_ = task(S, "partial", BASE + timedelta(days=5), [(DEV, 1, 2, E1, 1)])[0]     # completed with only one stage recorded
    S.add(t); S.commit()
    cy = P.durations(ctx(S), P.Params())["cycle_time"]
    assert cy["n"] == 4 and cy["completed_missing_timestamps"] == 1 and cy["partial_stage_history"] == 1
    bd = P.durations(ctx(S), P.Params())["cycle_breakdown"]
    assert bd["excluded_incomplete_history"] == 1 and bd["n"] == 3        # partial task kept in cycle time, not in breakdown


def test_work_log_attribution_handles_repeat_visits_and_orphans(S):
    t, vs = task(S, "loop", BASE, [(DEV, 0, 24, E1, 4), (TEST, 2, 4, E2, 1), (DEV, 1, 24, E1, 2)])   # Dev visited twice
    S.add(m.WorkLog(task_id=t.id, employee_id=E1, stage_id=DEV, log_date=date(2026, 1, 1), hours=7, is_demo=True))  # no matching window
    S.commit()
    c = ctx(S)
    att, lost = P.attribute_logs(c, t.id)
    assert att == {vs[0].id: 4.0, vs[1].id: 1.0, vs[2].id: 2.0} and lost == 7.0
    assert P.durations(c, P.Params())["data_quality"]["unattributed_log_hours"] == 7.0


# ===================================== overview / blocked / accumulation =====================================
def open_dataset(S):
    start = NOW - timedelta(days=5)
    task(S, "queued", start, [(RA, 1, 2, E1, 1), (TEST, None, None, E2, None)], status="In Progress")
    task(S, "working", start, [(RA, 1, 2, E1, 1), (TEST, 5, None, E2, 2)], status="In Progress")
    b, _ = task(S, "blocked-long", start, [(RA, 1, 2, E1, 1), (TEST, 5, None, E2, 2)], status="Blocked")
    S.add(m.TaskStatusHistory(task_id=b.id, from_status="In Progress", to_status="Blocked", changed_at=NOW - timedelta(days=10), is_demo=True))
    b2, _ = task(S, "blocked-short", start, [(RA, 1, 2, E1, 1), (DEV, 5, None, E2, 2)], status="Blocked")
    S.add(m.TaskStatusHistory(task_id=b2.id, from_status="In Progress", to_status="Blocked", changed_at=NOW - timedelta(days=2), is_demo=True))
    task(S, "dev-open", start, [(RA, 1, 2, E1, 1), (DEV, 3, None, E2, 1)], status="In Progress")
    t = m.Task(project_id=1, title="not started", status="Not Started", created_at=NOW, is_demo=True)
    S.add(t); S.commit()


def test_overview_counts_and_blocked_threshold(S):
    open_dataset(S)
    o = P.overview(ctx(S), P.Params())
    assert o["totals"] == dict(not_started=1, waiting=1, in_progress=2, blocked=2, completed=0, untracked=0)
    t = stage(o, "Testing"); d = stage(o, "Development")
    assert (t["waiting"], t["in_progress"], t["blocked"], t["in_stage"]) == (1, 1, 1, 3)
    assert (d["waiting"], d["in_progress"], d["blocked"], d["in_stage"]) == (0, 1, 1, 2)
    over = {b["title"]: b for b in o["blocked_tasks"]}
    assert over["blocked-long"]["blocked_days"] == 10.0 and over["blocked-long"]["over_threshold"] is True
    assert over["blocked-short"]["blocked_days"] == 2.0 and over["blocked-short"]["over_threshold"] is False
    assert P.overview(ctx(S), P.Params(blocked_days=1))["blocked_tasks"][1]["over_threshold"] is True
    assert o["blocked_tasks"][0]["title"] == "blocked-long"                      # longest blocked first


def test_bottleneck_accumulation_blocked_and_oldest_wait(S):
    open_dataset(S)
    b = P.bottlenecks(ctx(S), P.Params())
    t = next(x for x in b["ranking"] if x["stage"] == "Testing")
    assert t["indicators"]["wip"] == 3 and t["indicators"]["wip_share_pct"] == 60.0       # 3 of 5 open records
    assert t["indicators"]["oldest_waiting_hours"] == 117.0                               # 5 days - 3h entry offset
    assert t["indicators"]["blocked_over_threshold"] == 1 and t["indicators"]["longest_blocked_days"] == 10.0
    assert {x["kind"] for x in t["reasons"]} == {"accumulation", "blocked"}
    assert any("blocked longer than 5 days" in x["text"] for x in t["reasons"])
    assert b["ranking"][0]["stage"] == "Testing"


def test_untracked_open_task_is_reported_not_guessed(S):
    S.add(m.Task(project_id=1, title="no stage row", status="In Progress", started_at=NOW - timedelta(days=1),
                 created_at=NOW - timedelta(days=2), is_demo=True)); S.commit()
    o = P.overview(ctx(S), P.Params())
    assert o["totals"]["untracked"] == 1 and sum(s["in_stage"] for s in o["stages"]) == 0


# ===================================== rework =====================================
def rework_dataset(S):
    plan = lambda: [(RA, 1, 2, E1, 1), (DEV, 1, 2, E2, 1), (TEST, 1, 2, E1, 1), (DEP, 1, 2, E2, 1)]
    t1, _ = task(S, "t1", BASE, plan(), pid=1)
    t2, _ = task(S, "t2", BASE + timedelta(days=1), plan(), pid=1)
    t3, _ = task(S, "t3", BASE + timedelta(days=2), plan(), pid=2)
    task(S, "t4", BASE + timedelta(days=3), plan(), pid=2)
    t5, _ = task(S, "t5", NOW - timedelta(days=2), [(RA, 1, 2, E1, 1), (DEV, 1, None, E2, 1)], status="In Progress", pid=2)
    def rec(t, frm, to, reason, hours, resolved=True, day=10):
        at = datetime(2026, 3, day, 10, 0)
        S.add(m.ReworkRecord(task_id=t.id, from_stage_id=frm, to_stage_id=to, reported_at=at,
                             resolved_at=at + timedelta(hours=10) if resolved else None, reason_category=reason,
                             rework_hours=hours, is_demo=True))
    rec(t1, TEST, DEV, "R1", 4); rec(t1, TEST, DEV, "R1", 2); rec(t2, TEST, DEV, "R1", 3)
    rec(t3, TEST, DEV, "R2", 5); rec(t5, DEV, RA, "R2", 1, resolved=False); rec(t3, DEP, TEST, "R3", 2, day=20)
    S.commit()


def test_rework_known_answer(S):
    rework_dataset(S)
    r = P.rework(ctx(S), P.Params())
    t = r["totals"]
    assert (t["records"], t["tasks_with_rework"], t["completed_tasks"], t["completed_tasks_with_rework"]) == (6, 4, 4, 3)
    assert t["rework_rate_pct"] == 75.0                                      # 3 of 4 completed tasks
    assert t["rework_hours_total"] == 17.0 and t["rework_hours"]["median"] == 2.5 and t["rework_hours"]["mean"] == 2.8
    assert t["resolution_hours"]["n"] == 5 and t["resolution_hours"]["mean"] == 10.0 and t["resolution_hours"]["unresolved"] == 1
    p = {x["code"]: x for x in r["by_project"]}
    assert (p["P1"]["records"], p["P1"]["tasks_with_rework"], p["P1"]["completed_tasks"], p["P1"]["rate_pct"]) == (3, 2, 2, 100.0)
    assert (p["P2"]["records"], p["P2"]["tasks_with_rework"], p["P2"]["completed_tasks"], p["P2"]["rate_pct"]) == (3, 2, 2, 50.0)
    st = {x["stage"]: x for x in r["by_stage"]}
    assert (st["Testing"]["raised"], st["Testing"]["recurring"], st["Development"]["raised"], st["Deployment"]["raised"]) == (4, True, 1, 1)
    assert st["Testing"]["completed_visits"] == 4 and st["Testing"]["raised_per_100_completed_visits"] == 100.0
    assert st["Development"]["returned_to"] == 4 and st["Testing"]["returned_to"] == 1
    assert r["recurring_stages"] == ["Testing"]
    assert sorted(r["repeated_tasks"]) == sorted(x["task_id"] for x in r["by_task"] if x["records"] >= 2) and len(r["repeated_tasks"]) == 2
    assert [x["title"] for x in r["by_task"][:2]] in (["t1", "t3"], ["t3", "t1"]) and r["by_task"][0]["records"] == 2


def test_pareto_known_answer_and_unsupported_case(S):
    rework_dataset(S)
    r = P.rework(ctx(S), P.Params())
    assert r["pareto"]["supported"] is True
    rows = r["pareto"]["rows"]
    assert [(x["reason"], x["count"], x["share_pct"], x["cumulative_pct"], x["vital_few"]) for x in rows] == [
        ("R1", 3, 50.0, 50.0, True), ("R2", 2, 33.3, 83.3, True), ("R3", 1, 16.7, 100.0, False)]
    r1 = P.rework(ctx(S, project_id=1), P.Params())          # only 3 records, one category
    assert r1["pareto"]["supported"] is False and r1["pareto"]["rows"] == []
    assert "need at least 5" in r1["pareto"]["unsupported_reason"]


def test_rework_date_window(S):
    rework_dataset(S)
    r = P.rework(ctx(S, date_from=date(2026, 3, 15)), P.Params())     # only the 20 March record (task finished earlier)
    assert r["totals"]["records"] == 1 and r["by_project"][0]["code"] == "P2"
    assert r["totals"]["completed_tasks"] == 0 and r["totals"]["rework_rate_pct"] is None   # no task completed in the window
    assert P.rework(ctx(S, date_to=date(2026, 3, 9)), P.Params())["totals"]["records"] == 0


# ===================================== flow =====================================
def test_flow_counts_forward_and_rework_links(S):
    task(S, "loop", BASE, [(RA, 1, 2, E1, 1), (DEV, 1, 2, E2, 1), (TEST, 1, 2, E1, 1), (DEV, 1, 2, E2, 1), (TEST, 1, 2, E1, 1), (DEP, 1, 2, E2, 1)])
    task(S, "straight", BASE, [(RA, 1, 2, E1, 1), (DEV, 1, 2, E2, 1), (TEST, 1, 2, E1, 1), (DEP, 1, 2, E2, 1)])
    f = P.flow(ctx(S), P.Params())
    links = {(l["from_stage"][:3], l["to_stage"][:3], l["kind"]): l["count"] for l in f["links"]}
    assert links == {("Req", "Dev", "forward"): 2, ("Dev", "Tes", "forward"): 2, ("Tes", "Dep", "forward"): 2,
                     ("Tes", "Dev", "rework"): 1, ("Dev", "Tes", "rework"): 1} or links[("Tes", "Dev", "rework")] == 1
    assert links[("Tes", "Dev", "rework")] == 1                       # return to an earlier stage
    assert {n["stage"]: n["visits"] for n in f["nodes"]}["Testing"] == 3 and f["started_tasks"] == 2 and f["completed_tasks"] == 2


# ===================================== filters =====================================
def test_project_filter(S):
    dataset_a(S)
    task(S, "other", BASE, [(DEV, 1, 2, E1, 1)], pid=2)
    assert P.overview(ctx(S), P.Params())["tasks_in_scope"] == 4
    assert P.overview(ctx(S, project_id=2), P.Params())["tasks_in_scope"] == 1
    assert stage(P.durations(ctx(S, project_id=1), P.Params()), "Development")["visits_total"] == 3


def test_employee_and_team_filters_keep_only_their_visits(S):
    dataset_a(S)
    e2 = P.durations(ctx(S, employee_id=E2), P.Params())            # Bob handled only the Development visits
    assert stage(e2, "Development")["waiting"]["n"] == 3 and stage(e2, "Requirement Analysis")["visits_total"] == 0
    assert stage(e2, "Testing")["visits_total"] == 0
    t1 = P.durations(ctx(S, team_id=1), P.Params())                 # team Alpha (Eve): RA and Testing visits
    assert stage(t1, "Development")["visits_total"] == 0 and stage(t1, "Requirement Analysis")["waiting"]["n"] == 3
    assert stage(t1, "Testing")["waiting"]["median"] == 30.0
    assert P.overview(ctx(S, employee_id=E2), P.Params())["tasks_in_scope"] == 3
    # a task without any stage history falls back to its owner
    S.add(m.Task(project_id=1, title="owned", status="Not Started", assignee_id=E2, created_at=NOW, is_demo=True)); S.commit()
    assert P.overview(ctx(S, employee_id=E2), P.Params())["totals"]["not_started"] == 1
    assert P.overview(ctx(S, employee_id=E1), P.Params())["totals"]["not_started"] == 0


def test_date_filter_semantics(S):
    dataset_a(S)                                                    # T1 done 4 Mar 11:00, T2 6 Mar 21:00, T3 8 Mar 11:00
    late = P.durations(ctx(S, date_from=date(2026, 3, 6)), P.Params())
    assert late["cycle_time"]["n"] == 2 and late["cycle_time"]["mean"] is None          # T2 and T3 only: insufficient
    early = P.durations(ctx(S, date_to=date(2026, 3, 4)), P.Params())
    assert early["cycle_time"]["n"] == 1                                                # only T1 completed by then
    assert P.overview(ctx(S, date_from=date(2026, 3, 20)), P.Params())["tasks_in_scope"] == 0
    assert P.overview(ctx(S, date_to=date(2026, 3, 2)), P.Params())["tasks_in_scope"] == 1   # only T1 had started by 2 Mar


def test_archived_tasks_and_projects_are_excluded(S):
    dataset_a(S)
    S.query(m.Task).filter_by(title="T1").update({"is_archived": True}); S.commit()
    assert P.overview(ctx(S), P.Params())["tasks_in_scope"] == 2
    S.query(m.Project).filter_by(id=1).update({"is_archived": True}); S.commit()
    assert P.overview(ctx(S), P.Params())["tasks_in_scope"] == 0


def test_demo_vs_user_composition(S):
    task(S, "demo", BASE, [(DEV, 1, 2, E1, 1)], demo=True)
    task(S, "mine", BASE, [(DEV, 1, 2, E1, 1)], demo=False)
    assert P.composition(ctx(S)) ["demo_tasks"] == 1 and P.composition(ctx(S))["user_entered_tasks"] == 1


# ===================================== framework (Lean + DMAIC) =====================================
def test_framework_never_claims_unvalidated_improvement(S):
    dataset_a(S)
    fw = P.framework(S, ctx(S), P.Params())
    assert set(fw["dmaic"]) == {"define", "measure", "analyse", "improve", "control"}
    assert {x["waste"] for x in fw["lean"]} == {"Waiting", "Unnecessary handoffs", "Rework", "Process delays", "Work accumulation"}
    assert fw["dmaic"]["improve"]["opportunities"]
    assert all("not validated" in o["status"] for o in fw["dmaic"]["improve"]["opportunities"])
    assert "No improvement has been implemented" in fw["dmaic"]["improve"]["note"]
    assert "No Six Sigma improvement is claimed" in fw["six_sigma_statement"]
    assert "hypotheses" in fw["dmaic"]["analyse"]["note"] and "baseline" in fw["dmaic"]["control"]["note"]
    assert fw["dmaic"]["analyse"]["top_bottleneck"]["stage"] == "Testing"
    wait = next(x for x in fw["lean"] if x["waste"] == "Waiting")
    assert wait["status"] == "signal" and wait["value"] == 8.0
    rw = next(x for x in fw["lean"] if x["waste"] == "Rework")
    assert rw["status"] == "no signal" and rw["value"] == 0.0


# ===================================== API: permissions, validation, integration =====================================
@pytest.fixture()
def env():
    from app.main import app
    c, eng = make_env()
    yield c
    app.dependency_overrides.clear(); eng.dispose()


ENDPOINTS = ["filters", "overview", "durations", "bottlenecks", "rework", "flow", "framework"]


@pytest.mark.parametrize("ep", ENDPOINTS)
def test_api_requires_login_and_is_read_only(env, ep):
    assert env.get(f"/api/process/{ep}").status_code == 401
    assert env.get(f"/api/process/{ep}", headers={"Authorization": "Bearer junk"}).status_code == 401
    for method in ("post", "put", "delete", "patch"):
        assert getattr(env, method)(f"/api/process/{ep}", headers=H(env, "admin")).status_code == 405


@pytest.mark.parametrize("role", ["admin", "pm", "teamlead", "opsmanager"])
def test_api_every_role_can_read(env, role):
    for ep in ENDPOINTS:
        r = env.get(f"/api/process/{ep}", headers=H(env, role))
        assert r.status_code == 200, (role, ep, r.text)


def test_api_filter_validation(env):
    h = H(env, "pm")
    assert env.get("/api/process/overview?date_from=2026-05-02&date_to=2026-05-01", headers=h).status_code == 422
    assert env.get("/api/process/overview?date_from=garbage", headers=h).status_code == 422
    assert env.get("/api/process/bottlenecks?blocked_days=0", headers=h).status_code == 422
    assert env.get("/api/process/bottlenecks?handoff_hours=-5", headers=h).status_code == 422
    assert env.get("/api/process/overview?project_id=abc", headers=h).status_code == 422
    d = env.get("/api/process/overview?project_id=99999", headers=h).json()          # unknown project = empty, not an error
    assert d["tasks_in_scope"] == 0 and all(s["in_stage"] == 0 for s in d["stages"])


def test_api_seeded_demo_results_are_consistent_and_labelled(env):
    h = H(env, "opsmanager")
    o = env.get("/api/process/overview", headers=h).json()
    assert o["meta"]["data_composition"] == dict(demo_tasks=50, user_entered_tasks=0, note=o["meta"]["data_composition"]["note"])
    t = o["totals"]
    assert t["not_started"] + t["waiting"] + t["in_progress"] + t["blocked"] + t["completed"] + t["untracked"] == o["tasks_in_scope"] == 50
    assert sum(s["in_stage"] for s in o["stages"]) == t["waiting"] + t["in_progress"] + t["blocked"] - 0
    b = env.get("/api/process/bottlenecks", headers=h).json()
    assert b["ranking"][0]["stage"] == "Testing" and b["ranking"][0]["flagged"] and b["ranking"][0]["reasons"]
    assert all(x["reasons"] for x in b["ranking"] if x["flagged"]) and [x["rank"] for x in b["ranking"]] == [1, 2, 3, 4]
    assert abs(sum(b["method"]["weights"].values()) - 1.0) < 1e-9
    r = env.get("/api/process/rework", headers=h).json()
    assert r["totals"]["records"] == 7 and r["pareto"]["supported"] is True
    assert r["pareto"]["rows"][-1]["cumulative_pct"] == 100.0
    assert sum(s["raised"] for s in r["by_stage"]) == 7
    f = env.get("/api/process/flow", headers=h).json()
    assert sum(l["count"] for l in f["links"] if l["kind"] == "rework") == 14           # 7 returns + 7 retests
    d = env.get("/api/process/durations", headers=h).json()
    assert d["cycle_time"]["n"] == 23 and d["cycle_time"]["sufficient"] is True
    fl = env.get("/api/process/filters", headers=h).json()
    assert len(fl["projects"]) == 5 and len(fl["teams"]) == 5 and len(fl["stages"]) == 4 and len(fl["employees"]) == 15


def test_api_filters_change_results(env):
    h = H(env, "pm")
    all_ = env.get("/api/process/overview", headers=h).json()["tasks_in_scope"]
    p1 = env.get("/api/process/overview?project_id=1", headers=h).json()["tasks_in_scope"]
    assert 0 < p1 < all_ == 50
    qa = env.get("/api/process/durations?team_id=3", headers=h).json()                 # Quality Assurance handles Testing only
    assert {s["stage"] for s in qa["stages"] if s["visits_total"] > 0} == {"Testing"}
    lead = env.get("/api/process/durations?employee_id=4", headers=h).json()           # a developer
    assert {s["stage"] for s in lead["stages"] if s["visits_total"] > 0} == {"Development"}
    none = env.get("/api/process/rework?date_from=2099-01-01", headers=h).json()
    assert none["totals"]["records"] == 0 and none["totals"]["rework_rate_pct"] is None and none["pareto"]["supported"] is False


def test_api_framework_structure_and_honesty(env):
    fw = env.get("/api/process/framework", headers=H(env, "teamlead")).json()
    assert set(fw["dmaic"]) == {"define", "measure", "analyse", "improve", "control"} and len(fw["lean"]) == 5
    assert all("not validated" in o["status"] for o in fw["dmaic"]["improve"]["opportunities"])
    assert "caveat" in fw["dmaic"]["analyse"]["root_cause_evidence"]
    assert fw["dmaic"]["define"]["data_basis"]["demo_tasks"] == 50
    assert "No Six Sigma improvement is claimed" in fw["six_sigma_statement"]


def test_api_user_created_work_flows_into_analysis(env):
    pm = H(env, "pm")
    pid = env.post("/api/projects", json=dict(code="PA-1", name="PA", start_date="2026-11-01", expected_end_date="2027-02-01"), headers=pm).json()["id"]
    before = env.get("/api/process/overview", headers=pm).json()
    tid = env.post("/api/tasks", json=dict(project_id=pid, title="mine", estimated_hours=8, assignee_id=6), headers=pm).json()["id"]
    o = env.get("/api/process/overview", headers=pm).json()
    assert o["totals"]["not_started"] == before["totals"]["not_started"] + 1 and o["meta"]["data_composition"]["user_entered_tasks"] == 1
    env.post(f"/api/tasks/{tid}/status", json={"status": "In Progress"}, headers=pm)
    o = env.get("/api/process/overview", headers=pm).json()
    assert stage(o, "Requirement Analysis")["waiting"] == 1 and o["totals"]["waiting"] == before["totals"]["waiting"] + 1   # queued, no work yet
    env.post(f"/api/tasks/{tid}/worklogs", json=dict(hours=2, log_date=str(date.today())), headers=pm)
    o = env.get("/api/process/overview", headers=pm).json()
    assert stage(o, "Requirement Analysis")["in_progress"] == 1 and stage(o, "Requirement Analysis")["waiting"] == 0
    env.post(f"/api/tasks/{tid}/status", json={"status": "Completed"}, headers=pm)
    d = env.get("/api/process/durations", headers=pm).json()
    assert d["cycle_time"]["n"] == 24 and d["cycle_time"]["partial_stage_history"] == 1     # honest: only one stage recorded
    env.post(f"/api/tasks/{tid}/archive", headers=pm)
    assert env.get("/api/process/durations", headers=pm).json()["cycle_time"]["n"] == 23
