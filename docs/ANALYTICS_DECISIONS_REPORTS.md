# Operational Analytics, Decision Support and Reports (Milestone 4)

All three modules read the same recorded data as the rest of the application, reuse the earlier calculations (`kpis.py`, `workload.py`,
`process.py`) and are explicit about what the data cannot support. Seeded records are synthetic demonstration data; every page and
report states the demonstration / user-entered split.

## Database change (one additive migration, `0003_m4`)
- `recommendations`: new nullable columns (fingerprint, rule_code, category, entity_type/id/label, project_id, team_id, evidence_json,
  last_seen_at, resolved_at, reviewed_by_user_id, reviewed_at, review_note). The table was unused before, so no existing rows change.
- New table `decision_scans` (audit trail: who ran an analysis, when, with which thresholds, with what outcome).
- Nothing else changes. `alembic downgrade 0002_m2` removes only these additions.

## 1. Operational Analytics (`GET /api/analytics`)
Filters: `project_id`, `team_id`, `employee_id`, `date_from`, `date_to`, `granularity` (week|month), `weeks` (planning window).
Employee/team/project scoping is the same as Process Analysis, so figures agree between the pages.

| Series / KPI | How it is derived |
|---|---|
| Tasks created / completed | `created_at` / `completed_at` falling in the period |
| On-time rate | `kpis.on_time_split` (the dashboard definition) over tasks completed in the period |
| Median cycle time | `completed_at - started_at`, tasks completed in the period |
| Median waiting time | `work_started_at - entered_at`, completed stage visits entering a stage in the period |
| Rework trend | `rework_records.reported_at` in the period; rate = tasks completed in the period that have rework / tasks completed |
| Backlog / overdue / blocked | state at the end of each period, rebuilt from task and status-change timestamps (open = created and not yet completed; blocked = latest status change at that time was to Blocked) |
| Project performance over time | completed / created so far, per project |
| Logged effort vs capacity (weekly) | `work_logs` hours / `capacity_records` hours, only for weeks and people that have a capacity record |
| Planned utilisation, workload by team | `workload.py` (current plan; headline figure covers people who own an open task) |
| Project and team comparison | same measures grouped by project / by the task owner's team |

**Missing data is never zero.** A period before the first task shows blank backlog/overdue/blocked; a period without completions shows a
blank on-time rate; capacity weeks without records are blank. A point with fewer than 3 observations is flagged *low sample* (hollow marker,
asterisk). KPI cards state their basis ("in period ..." or "as of ...") and sample size.
**Not reconstructable, therefore not shown:** past task owners, archive dates, capacity before the first capacity record. A task that was
completed and then reopened counts as open throughout.

## 2. Decision Support (`/api/decisions`)
Advisory and rule-based. No machine learning, no prediction. Nothing is changed automatically; reviewing records a person's decision only.
- `GET /api/decisions/rules` rule catalogue with thresholds; `GET /api/decisions` list (filters: status, severity, rule_code, category,
  project_id, team_id, q, include_resolved); `GET /api/decisions/{id}`.
- `POST /api/decisions/scan` evaluates the rules and stores the results (Administrator, Project Manager, Operations Manager).
- `POST /api/decisions/{id}/review` status Acknowledged / Actioned / Dismissed (a note is required) / Open (same roles). Team Leads read only.

| Rule | Triggers when (defaults) |
|---|---|
| DELIVERY_RISK | project not completed with: target date passed with open tasks; overdue milestone; >=25% of open tasks overdue (>=2); progress behind elapsed planned time by >25 points (>=4 tasks); >=2 blocked tasks or one beyond the threshold. 1 indicator Medium, 2 High, 3+ Critical |
| TASK_OVERDUE | open task overdue by >=1 day (Low <7d, Medium from 7, High from 14; +1 for High/Critical priority) |
| TASK_BLOCKED | blocked longer than 5 days (High at 10; +1 for High/Critical priority) |
| STAGE_WAITING | stage median wait >=1.5x the all-stage median (>=3 visits); High at 3x |
| STAGE_ACCUMULATION | stage holds >=3 and >=40% of open stage records; High at 60% |
| HANDOFF_DELAY | >=2 cross-team handoffs into a stage waited >48 h and >=50% of its handoffs |
| CAPACITY_OVERLOAD | planned utilisation above 100% (High +25 points, Critical +50) |
| CAPACITY_IMBALANCE | over-capacity person plus an under-utilised (<50%) teammate or team. Only people/teams that own open tasks are compared |
| UNOWNED_WORK | project has open tasks with no owner (High if any overdue) |
| REWORK_STAGE / REWORK_TASK / REWORK_REASON | >=2 rework records from a stage (High at 5); a task with >=2; one reason is >=40% of records (needs >=5 records, 2+ categories) |

Each recommendation carries: issue, supporting evidence, the KPI with its formula, why it matters, a suggested action, severity, related
project/task/team/stage/employee, the records it was derived from, thresholds used, first-detected date, last-seen date and review status.
Lifecycle: **Open** -> Acknowledged / Actioned / Dismissed (by a named person). If the condition clears, the next analysis marks it
**Resolved**; if it returns it reopens as a new episode. A dismissal is respected while the condition holds.
Rules that lack suitable data are skipped and listed (for example a stage with fewer than 3 completed visits, a team that owns no tasks).

## 3. Reports (`/api/reports`)
`GET /api/reports` catalogue; `GET /api/reports/{id}` JSON preview; `GET /api/reports/{id}/export?format=csv|pdf[&section=...]`.
Filters per report are listed in the catalogue; unsupported filters are reported as ignored. Any signed-in role can preview and export.

Reports: project_performance, task_status, workforce_capacity, process_efficiency, bottleneck, rework_analysis, operational_risk,
management_summary. Each includes title, reporting period, filters, data basis, tables, KPI definitions and data notes.
Preview, CSV and PDF are rendered from one structure, built from the same functions as the dashboards.
- **CSV**: UTF-8 with BOM (opens correctly in Excel); metadata, then each table; blank = not available, 0 = recorded zero; text starting with
  `= + - @` is prefixed with `'` to prevent spreadsheet formula execution. `section=N` exports one clean table.
- **PDF** (ReportLab, landscape A4): tables repeat their header row across pages; tables are capped at 400 rows with a note (use CSV for all
  rows). The standard PDF font is Latin-1, so characters outside it appear as `?`; the CSV keeps every character.

## Known limitations
- Analytics history is limited to what is timestamped (see above); the planned-utilisation view is current-only.
- Decision Support evaluates on request (Run analysis); results reflect the data at that time and show when they were last refreshed.
- Delivery-risk and other rules are transparent thresholds, not forecasts; their defaults are judgement values for this prototype.
- Reports are generated synchronously; very large task registers are capped in the PDF (not in CSV).
