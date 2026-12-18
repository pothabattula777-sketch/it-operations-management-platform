"""Synthetic DEMONSTRATION data (deterministic, seed=42). Every row has is_demo = True.
Usage:  python -m app.seed --reset
"""
import argparse
import math
import random
from datetime import datetime, timedelta

from sqlalchemy import inspect, text

from . import models as m
from .database import Base, SessionLocal, engine
from .security import hash_password

STAGES = ["Requirement Analysis", "Development", "Testing", "Deployment"]
SHARE = [0.15, 0.50, 0.25, 0.10]          # share of effort per stage
QUEUE_WAIT_DAYS = [0.5, 1.0, 3.5, 1.0]    # mean queue wait before work starts (Testing = deliberate bottleneck)
REASONS = ["Requirement ambiguity", "Coding defect", "Incomplete unit testing", "Environment issue", "Design flaw"]

TEAMS = ["Business Analysis", "Application Development", "Quality Assurance", "DevOps & Release",
         "Project Management Office"]
# code, name, designation, team index, skills, weekly capacity
EMPLOYEES = [
    ("EMP001", "Priya Nair", "Senior Business Analyst", 0, "Requirements,Process Mapping", 40),
    ("EMP002", "Rohit Sharma", "Business Analyst", 0, "Requirements,SQL", 40),
    ("EMP003", "Ananya Iyer", "Business Analyst", 0, "Requirements,UAT", 40),
    ("EMP004", "Karthik Reddy", "Development Team Lead", 1, "Python,FastAPI,Architecture", 40),
    ("EMP005", "Sneha Kulkarni", "Senior Developer", 1, "React,TypeScript", 40),
    ("EMP006", "Arjun Mehta", "Developer", 1, "Python,SQL", 40),
    ("EMP007", "Divya Rao", "Developer", 1, "Java,Spring", 40),
    ("EMP008", "Imran Shaikh", "Developer", 1, "React,Node.js", 40),
    ("EMP009", "Meera Joshi", "QA Lead", 2, "Test Strategy,Selenium", 40),
    ("EMP010", "Vikram Singh", "QA Engineer", 2, "Automation,API Testing", 40),
    ("EMP011", "Neha Gupta", "QA Engineer", 2, "Manual Testing,Regression", 32),
    ("EMP012", "Sanjay Patel", "DevOps Lead", 3, "CI/CD,Kubernetes", 40),
    ("EMP013", "Lakshmi Menon", "DevOps Engineer", 3, "Docker,Monitoring", 40),
    ("EMP014", "Aditya Verma", "Project Manager", 4, "Planning,Stakeholder Mgmt", 40),
    ("EMP015", "Kavita Desai", "Project Manager", 4, "Agile,Risk Mgmt", 40),
]
STAGE_TEAM = [0, 1, 2, 3]  # team index responsible per stage

PROJECTS = [
    ("PRJ-001", "Customer Portal Revamp", "Completed", "High", 13,
     ["Gather portal requirements", "Design login flow", "Build profile page", "Build dashboard widgets",
      "Integrate SSO", "Implement notifications", "Accessibility fixes", "Performance tuning",
      "Migrate legacy accounts", "Portal go-live checklist"],
     ["C"] * 10),
    ("PRJ-002", "Billing System Upgrade", "Active", "Critical", 13,
     ["Invoice schema redesign", "Tax rule engine", "Payment gateway adapter", "Invoice PDF generator",
      "Billing API v2", "Refund workflow", "Reconciliation report", "Audit trail module",
      "Billing load test", "Billing cutover plan"],
     ["C"] * 6 + ["P", "P", "B", "N"]),
    ("PRJ-003", "Data Warehouse Migration", "Active", "High", 14,
     ["Source system inventory", "Staging layer ETL", "Dimension model build", "Fact table loaders",
      "Data quality rules", "BI semantic layer", "Historical backfill", "Access control model",
      "Cutover rehearsal", "Warehouse monitoring"],
     ["C"] * 4 + ["P", "P", "P", "B", "N", "N"]),
    ("PRJ-004", "Mobile App Release 3.0", "Active", "Medium", 13,
     ["Release scope definition", "Offline mode", "Push notification service", "Biometric login",
      "In-app analytics", "UI refresh", "App store compliance", "Crash reporting",
      "Beta programme setup", "Release candidate build"],
     ["C"] * 3 + ["P", "P", "B", "B", "N", "N", "N"]),
    ("PRJ-005", "Cloud Cost Optimisation", "Active", "Medium", 14,
     ["Cloud spend baseline", "Idle resource scanner", "Rightsizing recommendations", "Tagging policy rollout",
      "Cost dashboard", "Reserved capacity plan", "Autoscaling policy", "Storage tiering",
      "FinOps runbook", "Savings validation"],
     ["P", "P", "B"] + ["N"] * 7),
]


def _round_half(x: float) -> float:
    return max(1.0, round(x * 2) / 2)


def _split(hours: float, n: int):
    base = round(hours / n, 2)
    parts = [base] * (n - 1) + [round(hours - base * (n - 1), 2)]
    return [p for p in parts if p > 0]


def seed(db, now: datetime | None = None) -> dict:
    rnd = random.Random(42)
    now = (now or datetime.now()).replace(microsecond=0)
    today = now.date()

    teams = [m.Team(name=n, description=f"{n} (demonstration team)", is_demo=True) for n in TEAMS]
    db.add_all(teams); db.flush()
    emps = []
    for code, name, des, ti, skills, cap in EMPLOYEES:
        emps.append(m.Employee(employee_code=code, name=name, designation=des, team_id=teams[ti].id,
                               skills=skills, weekly_capacity_hours=cap, is_demo=True))
    db.add_all(emps); db.flush()
    by_team = {i: [e for e, row in zip(emps, EMPLOYEES) if row[3] == i] for i in range(5)}

    stages = [m.WorkflowStage(name=n, sequence=i + 1) for i, n in enumerate(STAGES)]
    db.add_all(stages); db.flush()

    for u, name, role, emp_i in [("admin", "Demo Administrator", "Administrator", None),
                                 ("pm", "Aditya Verma", "Project Manager", 13),
                                 ("teamlead", "Karthik Reddy", "Team Lead", 3),
                                 ("opsmanager", "Demo Operations Manager", "Operations Manager", None)]:
        db.add(m.User(username=u, full_name=name, hashed_password=hash_password("Demo@1234"), role=role,
                      employee_id=emps[emp_i].id if emp_i is not None else None, is_demo=True))

    # capacity records: last 8 Mondays, occasional leave
    monday = today - timedelta(days=today.weekday())
    for e in emps:
        for w in range(8):
            leave = rnd.choice([0, 0, 0, 0, 0, 8, 16])
            db.add(m.CapacityRecord(employee_id=e.id, week_start=monday - timedelta(weeks=w),
                                    available_hours=max(0, e.weekly_capacity_hours - leave), is_demo=True))

    all_tasks = []  # (task, project_code)
    proj_rows = []
    dev_weights = [3, 3, 2, 1, 1]
    rework_budget = 7

    for p_idx, (code, pname, pstatus, prio, mgr_i, titles, statuses) in enumerate(PROJECTS):
        tasks_meta = []
        for t_idx, (title, st) in enumerate(zip(titles, statuses)):
            est = float(rnd.choice(range(16, 84, 4)))
            ratio = rnd.uniform(0.8, 1.5)
            owner = rnd.choices(by_team[1], weights=dev_weights)[0]
            task_prio = rnd.choices(m.PRIORITIES, weights=[15, 45, 30, 10])[0]
            tasks_meta.append(dict(title=title, st=st, est=est, ratio=ratio, owner=owner, prio=task_prio))
        # two unassigned not-started tasks to exercise "missing assignee" handling
        if p_idx == 3:
            ns = [t for t in tasks_meta if t["st"] == "N"]
            ns[0]["owner"] = None; ns[1]["owner"] = None

        for t in tasks_meta:
            st, est, ratio, owner = t["st"], t["est"], t["ratio"], t["owner"]
            act = [_round_half(est * ratio * SHARE[i] * rnd.uniform(0.85, 1.15)) for i in range(4)]
            wait = [rnd.uniform(0.5, 1.5) * QUEUE_WAIT_DAYS[i] for i in range(4)]
            span = [math.ceil(act[i] / 4) + rnd.randint(0, 2) for i in range(4)]
            has_rework = False
            if st == "C" and rework_budget > 0 and rnd.random() < 0.35:
                has_rework = True; rework_budget -= 1

            def visit(i, rework=False, scale=1.0):
                a = _round_half(act[i] * scale)
                return dict(stage=i, rework=rework, wait=wait[i] if not rework else rnd.uniform(0.5, 2.0),
                            active=a, span=math.ceil(a / 4) + rnd.randint(0, 1))

            blocked_at = None
            if st == "C":
                visits = [visit(0), visit(1), visit(2)]
                if has_rework:
                    visits += [visit(1, True, 0.25), visit(2, True, 0.4)]
                visits.append(visit(3))
                total = sum(v["wait"] + v["span"] for v in visits)
                started_at = (now - timedelta(days=rnd.uniform(2, 110) + total)).replace(microsecond=0)
                cur = None
            else:
                if st == "N":
                    visits, cur, started_at = [], None, None
                else:
                    cs = rnd.choices([0, 1, 2], weights=[1, 3, 5])[0]
                    visits = [visit(i) for i in range(cs)]
                    e = rnd.uniform(3, 14) if cs == 2 else rnd.uniform(1, 12)
                    cur = dict(stage=cs, wait=wait[cs], elapsed=e, planned=act[cs])
                    total = sum(v["wait"] + v["span"] for v in visits) + e
                    started_at = (now - timedelta(days=total)).replace(microsecond=0)

            task = m.Task(project_id=0, title=t["title"], description=f"{t['title']} (demonstration task)",
                          priority=t["prio"], assignee_id=owner.id if owner else None, estimated_hours=est,
                          actual_hours=0.0, status={"C": "Completed", "P": "In Progress", "B": "Blocked",
                                                    "N": "Not Started"}[st], is_demo=True)
            logs, stage_rows, status_rows = [], [], []
            created_at = (started_at - timedelta(days=rnd.randint(1, 5))) if started_at else \
                now - timedelta(days=rnd.randint(3, 30))
            status_rows.append((None, "Not Started", created_at))

            if started_at:
                tcur = started_at
                for v in visits:
                    ent = tcur
                    ws = (ent + timedelta(days=v["wait"])).replace(microsecond=0)
                    ex = (ws + timedelta(days=v["span"])).replace(microsecond=0)
                    assignee = owner if (v["stage"] == 1 and owner) else rnd.choice(by_team[STAGE_TEAM[v["stage"]]])
                    stage_rows.append(dict(stage=v["stage"], assignee=assignee, entered=ent, ws=ws, ex=ex,
                                           rework=v["rework"], hours=v["active"], span=v["span"]))
                    tcur = ex
                if cur:
                    ent = tcur
                    assignee = owner if (cur["stage"] == 1 and owner) else rnd.choice(by_team[STAGE_TEAM[cur["stage"]]])
                    ws, hrs = None, 0.0
                    if cur["elapsed"] > cur["wait"]:
                        ws = (ent + timedelta(days=cur["wait"])).replace(microsecond=0)
                        hrs = round(min((cur["elapsed"] - cur["wait"]) * 4, cur["planned"]) * 2) / 2
                        if hrs < 0.5:
                            ws, hrs = None, 0.0
                    stage_rows.append(dict(stage=cur["stage"], assignee=assignee, entered=ent, ws=ws, ex=None,
                                           rework=False, hours=hrs,
                                           span=max(1, math.ceil((cur["elapsed"] - cur["wait"])))))
                    task.current_stage_id = stages[cur["stage"]].id
                    tcur_end = None
                else:
                    tcur_end = tcur
                status_rows.append(("Not Started", "In Progress", started_at))
                task.started_at = started_at
                if st == "C":
                    task.completed_at = tcur_end
                    task.current_stage_id = stages[3].id
                    status_rows.append(("In Progress", "Completed", tcur_end))
                if st == "B":
                    blocked_at = max(started_at + timedelta(days=1), now - timedelta(days=rnd.uniform(2, 14))).replace(microsecond=0)
                    status_rows.append(("In Progress", "Blocked", blocked_at))
                if st == "C" and rnd.random() < 0.2:   # a resolved blocking episode in history
                    b0 = started_at + (tcur_end - started_at) * 0.3
                    b1 = started_at + (tcur_end - started_at) * 0.4
                    status_rows.insert(2, ("In Progress", "Blocked", b0.replace(microsecond=0)))
                    status_rows.insert(3, ("Blocked", "In Progress", b1.replace(microsecond=0)))

            # planned dates / due dates
            if st == "C":
                task.planned_start_date = started_at.date() - timedelta(days=rnd.randint(0, 3))
                delta = rnd.randint(0, 9) if rnd.random() < 0.65 else -rnd.randint(1, 9)
                task.due_date = max(task.completed_at.date() + timedelta(days=delta),
                                    task.planned_start_date + timedelta(days=3))
            elif st in ("P", "B"):
                task.planned_start_date = started_at.date() - timedelta(days=rnd.randint(0, 3))
                lo, hi = (-10, 20) if st == "P" else (-12, 8)
                task.due_date = max(today + timedelta(days=rnd.randint(lo, hi)),
                                    task.planned_start_date + timedelta(days=3))
            else:
                if p_idx == 3:  # late-starting backlog
                    task.planned_start_date = today - timedelta(days=40)
                    task.due_date = today - timedelta(days=8 + rnd.randint(0, 6))
                else:
                    task.planned_start_date = today + timedelta(days=rnd.randint(-3, 30))
                    task.due_date = task.planned_start_date + timedelta(days=rnd.randint(14, 30))
            task.created_at = created_at
            all_tasks.append((task, p_idx, stage_rows, status_rows))

        proj_rows.append((code, pname, pstatus, prio, mgr_i))

    # projects (dates derived from their tasks)
    projects = []
    for p_idx, (code, pname, pstatus, prio, mgr_i) in enumerate(proj_rows):
        ts = [t for t, pi, _, _ in all_tasks if pi == p_idx]
        start = min(t.planned_start_date for t in ts) - timedelta(days=2)
        end = max(t.due_date for t in ts)
        proj = m.Project(code=code, name=pname, status=pstatus, priority=prio, start_date=start,
                         expected_end_date=end, manager_id=emps[mgr_i].id, is_demo=True,
                         description=f"{pname} - demonstration project (synthetic data).",
                         objectives="Deliver scoped functionality on time with controlled rework.")
        db.add(proj); projects.append(proj)
    db.flush()

    rework_count = 0
    for task, p_idx, stage_rows, status_rows in all_tasks:
        task.project_id = projects[p_idx].id
        db.add(task); db.flush()
        total_logged = 0.0
        for r in stage_rows:
            db.add(m.TaskStageHistory(task_id=task.id, stage_id=stages[r["stage"]].id, assignee_id=r["assignee"].id,
                                      entered_at=r["entered"], work_started_at=r["ws"], exited_at=r["ex"],
                                      is_rework=r["rework"], is_demo=True))
            if r["ws"] and r["hours"] > 0:
                days = [r["ws"].date() + timedelta(days=j) for j in range(max(1, r["span"]))]
                days = [d for d in days if d <= today and (r["ex"] is None or d <= r["ex"].date())]
                wd = [d for d in days if d.weekday() < 5] or days[:1]
                for d, h in zip(wd, _split(r["hours"], len(wd))):
                    db.add(m.WorkLog(task_id=task.id, employee_id=r["assignee"].id, stage_id=stages[r["stage"]].id,
                                     log_date=d, hours=h, is_demo=True))
                    total_logged += h
        task.actual_hours = round(total_logged, 2)
        for frm, to, at in status_rows:
            db.add(m.TaskStatusHistory(task_id=task.id, from_status=frm, to_status=to, changed_at=at, is_demo=True))
        rw = [r for r in stage_rows if r["rework"] and r["stage"] == 1]
        if rw:
            first_test_exit = next(r["ex"] for r in stage_rows if r["stage"] == 2 and not r["rework"])
            db.add(m.ReworkRecord(task_id=task.id, from_stage_id=stages[2].id, to_stage_id=stages[1].id,
                                  reported_at=first_test_exit, resolved_at=rw[0]["ex"],
                                  reason_category=rnd.choice(REASONS), rework_hours=rw[0]["hours"],
                                  notes="Demonstration rework record", is_demo=True))
            rework_count += 1

    # milestones
    for p_idx, proj in enumerate(projects):
        span = (proj.expected_end_date - proj.start_date).days
        for k, name in enumerate(["Requirements sign-off", "UAT complete", "Go-live"], start=1):
            due = proj.start_date + timedelta(days=int(span * k / 3))
            if p_idx == 3 and k == 1:
                due = today - timedelta(days=40)
            if p_idx == 3 and k == 2:
                due = today - timedelta(days=9)
            if p_idx == 0 or (due < today and not (p_idx == 3 and k == 2)):
                done = min(due + timedelta(days=rnd.randint(-2, 5)), today)
            else:
                done = None
            db.add(m.Milestone(project_id=proj.id, name=name, due_date=due, completed_date=done, is_demo=True))
    db.commit()
    return {"teams": len(teams), "employees": len(emps), "projects": len(projects), "tasks": len(all_tasks),
            "rework_records": rework_count}


def _migrate():
    import os
    from alembic import command
    from alembic.config import Config
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "alembic"))
    command.upgrade(cfg, "head")


def main():
    ap = argparse.ArgumentParser(description="Load demonstration data. Never drops data unless --reset is confirmed.")
    ap.add_argument("--reset", action="store_true",
                    help="DESTRUCTIVE: drop ALL tables (including user-entered data), recreate, reseed")
    args = ap.parse_args()
    if args.reset:
        print("WARNING: --reset deletes ALL data in the configured database, including records you entered.")
        if input("Type RESET to continue: ").strip() != "RESET":
            print("Cancelled. Nothing was changed.")
            return
        Base.metadata.drop_all(engine)
        with engine.begin() as c:
            c.execute(text("DROP TABLE IF EXISTS alembic_version"))
    if not inspect(engine).has_table("projects"):
        _migrate()
    db = SessionLocal()
    try:
        if db.query(m.Project).count() > 0:
            print("Database already contains data; nothing was changed. (Use --reset only if you want to wipe it.)")
            return
        print("Seeded DEMONSTRATION data:", seed(db))
        print("Logins (password Demo@1234): admin, pm, teamlead, opsmanager")
    finally:
        db.close()


if __name__ == "__main__":
    main()
