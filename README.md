# IT Operations Management & Analytics Platform: Milestones 1-4 (foundation, CRUD, Process Analysis, Analytics, Decision Support, Reports)

Extends Milestone 1 (kept untouched in your original folder as the rollback). All seeded records are synthetic demonstration data (`is_demo = true`); everything created in the app is `is_demo = false`.

## Milestone 4: Analytics, Decision Support and Reports
- **Analytics**: trends (completion, on-time, backlog/overdue/blocked, cycle and waiting time, rework), capacity and workload, project and team comparison, with date/project/team/employee filters. Missing data is shown as missing, never as zero.
- **Decision Support**: explainable rule-based recommendations with evidence, KPI, why it matters, suggested action and severity. Advisory only: nothing is changed automatically and a person reviews each item. Run analysis / review: Administrator, Project Manager, Operations Manager.
- **Reports**: eight reports with on-screen preview, CSV and PDF export.
- **Database**: one additive migration (`alembic upgrade head` gives `0003_m4`); `pip install -r requirements.txt` now also installs ReportLab (PDF export).
Details, definitions and limitations: `docs/ANALYTICS_DECISIONS_REPORTS.md`.

**Upgrading from Milestone 3** (PowerShell, from the project folder):
```
cd backend
.venv\Scripts\Activate.ps1
pip install -r requirements.txt      # adds ReportLab
alembic upgrade head                 # applies 0003_m4 only (additive)
alembic current                      # expect: 0003_m4 (head)
pytest -q                            # expect: 185 passed
uvicorn app.main:app --reload
```
Then in `frontend`: `npm test` (expect 107 passed) and `npm run dev`. Back up first with `pg_dump` if you want a restore point; the migration only adds columns and one table.

## Milestone 3: Process Analysis
Open **Process Analysis** in the sidebar (any role can view; it is read-only). It shows stage distribution, waiting vs active time, cycle time, bottleneck ranking with reasons, rework analysis (Pareto), task movement across stages and a Lean/DMAIC view, filterable by project, team, employee and date range. No database migration is needed. Definitions, thresholds and limitations: `docs/PROCESS_ANALYSIS.md`.

## What's new in Milestone 2
- Projects: create, view, edit, status/priority, manager, dates, archive/restore, safe delete, project team.
- Tasks: create, edit, validated status workflow (with status + stage history), assignment, effort logging, filters, archive/restore, safe delete.
- Workforce: add/edit employees, teams, skills, weekly capacity, activate/deactivate, assignments, workload and capacity utilisation (overload/underutilisation flags).
- Role-based permissions on every write; Alembic migrations; archived records excluded from KPIs.
Endpoint list: `docs/API_M2.md`. Schema: `docs/ER_DIAGRAM.md`. KPI definitions: `docs/KPI_DEFINITIONS.md`.

## Windows PowerShell: upgrade your existing Milestone 1 setup
Your M1 folder is the rollback; this is a separate folder. **Do not run `python -m app.seed --reset`**: it wipes the database (it now asks you to type RESET).

**0. Back up your database (recommended)**
```
pg_dump -U postgres -F c -f ops_platform_backup.dump ops_platform
```
Restore if ever needed: `pg_restore -U postgres -c -d ops_platform ops_platform_backup.dump`

**1. Unzip `ops-platform-m2.zip` next to your M1 folder, then configure the backend**
```
cd ops-platform-m2\backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy ..\..\ops-platform\backend\.env .env     # reuse your M1 settings (adjust the path if needed)
```

**2. Upgrade the existing database (adds is_archived columns and the project_members table; no data is removed)**
```
alembic stamp 0001_baseline     # tells Alembic your M1 tables already exist
alembic upgrade head            # applies 0002_m2 and 0003_m4
alembic current                 # should print: 0003_m4 (head)
```
Fresh empty database instead? Skip the stamp: `alembic upgrade head` then `python -m app.seed`.
Undo the upgrade: `alembic downgrade 0001_baseline` (drops only the M2 additions).

**3. Test and run the backend**
```
pytest -q                       # expect 185 passed (in-memory SQLite, does not touch PostgreSQL)
uvicorn app.main:app --reload
```

**4. Frontend (new terminal)**
```
cd ops-platform-m2\frontend
npm install
npm run dev                     # http://localhost:5173
npm test                        # expect 107 passed (UI tests in jsdom; no browser or database needed)
```
Project controls only appear for the **Project Manager** (`pm`) and **Administrator** (`admin`) roles. **Delete** is Administrator-only. Other roles see a read-only notice. Your role is shown at the bottom of the sidebar.
Sign in as `pm` / `Demo@1234` for most work. `admin` manages employees and deletes; `teamlead` (Karthik Reddy) changes status/effort and assigns within his team; `opsmanager` is read-only.

## Manual verification (please do these in the browser; I have not run a browser)
1. As `pm`: Projects > New project (leave a field empty, then set end before start: both rejected with messages) > create it > Edit > change status/priority from the dropdowns.
2. In that project: Add task, open it, Start, Log 3 hours, Mark blocked, Unblock, Complete (confirm dialog), Reopen. Check Status history lists every step.
3. Assign the task to an employee; assign a lot of work to one person (for example a 200 h task due within 4 weeks) and confirm an amber overload warning, then check Workforce > Workload and capacity shows Overloaded.
4. Tasks page: click Unassigned and Overdue chips; use search and filters; the filters are kept in the URL.
5. Archive the project (confirm dialog); the Overview KPI totals drop and the project disappears; tick "Show archived", Restore it.
6. As `admin`: Workforce > Add employee, edit, Deactivate someone who owns open tasks (expect a refusal message), Add team. Delete your empty test project; try deleting a demo project (refused).
7. As `opsmanager` and `teamlead`: confirm write buttons are hidden/limited, and as `teamlead` that assigning to a QA person is refused.
8. Overview: the banner shows demonstration vs user-entered task counts.

## Known limitations
- Tasks created in the app enter only the first workflow stage; moving a task between stages is not implemented yet. Timing analysis of the recorded stages is on the Process Analysis page. Tasks completed this way have partial stage history (handled, never invented).
- Utilisation counts the full remaining hours of open tasks due within the window (not time-phased); open tasks without a due date are listed but not counted. It measures planned load, not productivity.
- No user-account management or workflow-stage configuration yet (Settings is a placeholder).
- Employees and users are separate: a login is not auto-created for a new employee. Team Leads need a linked employee record to assign work.
- Demonstration records can be edited and archived but not hard-deleted, and stay flagged as demo.
- Seed data is only for fresh databases; the app does not merge demo and real data automatically.
