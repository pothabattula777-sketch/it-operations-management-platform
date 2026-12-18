# API reference: Milestone 2 additions (interactive docs at http://localhost:8000/docs)

Roles: **A** Administrator, **PM** Project Manager, **TL** Team Lead, **OM** Operations Manager. All endpoints need a JWT.
Errors: 401 not signed in, 403 role not allowed, 404 record missing, 409 conflict/protected, 422 validation.

| Method & path | Who may write | Purpose |
|---|---|---|
| GET /api/projects?status&q&manager_id&include_archived | all read | List projects |
| POST /api/projects | A, PM | Create (always is_demo=false) |
| GET /api/projects/{id} | all read | Detail: milestones, members, contributors, tasks (`task_items`) |
| PUT /api/projects/{id} | A, PM | Partial edit (status, priority, manager, dates...). Completed blocked while tasks are open |
| POST /api/projects/{id}/archive, /restore | A, PM | Soft delete / restore |
| DELETE /api/projects/{id} | A | Only user-created projects with no tasks/milestones |
| POST /api/projects/{id}/members, DELETE .../members/{employee_id} | A, PM | Project team |
| GET /api/tasks (filters: status, priority, project_id, assignee_id, unassigned, overdue, q, include_archived) | all read | Task list (changed: more fields) |
| GET /api/tasks/summary | all read | Pending/blocked/overdue/unassigned/completed counts |
| POST /api/tasks | A, PM | Create task; response may include `warnings` (overload) |
| GET /api/tasks/{id} | all read | Detail + status, stage, work-log, rework history, allowed transitions |
| PUT /api/tasks/{id} | A, PM | Edit details |
| POST /api/tasks/{id}/status | A, PM, TL | Validated transition; writes status + stage history |
| PUT /api/tasks/{id}/assignee | A, PM, TL (own team only) | Assign / unassign; overload warning |
| POST /api/tasks/{id}/worklogs | A, PM, TL | Log effort; actual_hours = sum of logs |
| POST /api/tasks/{id}/archive, /restore | A, PM | Soft delete / restore |
| DELETE /api/tasks/{id} | A | Only user-created tasks with no history |
| GET /api/employees?team_id&active&q (changed: filters, is_active, team_id) | all read | List |
| POST /api/employees, PUT /api/employees/{id} | A | Create/edit/activate/deactivate (deactivation blocked while owning open work) |
| GET /api/employees/{id} | all read | Assignments and allocated effort (no productivity score) |
| GET /api/teams | all read | Teams with active member counts |
| POST /api/teams, PUT /api/teams/{id} | A | Manage teams |
| GET /api/workload?weeks&team_id&overloaded_above&underutilised_below | all read | Capacity utilisation, team totals, unassigned work |
| GET /api/overview (changed) | all read | KPIs now exclude archived records; adds `data_composition` |

Task status transitions: Not Started -> In Progress; In Progress -> Blocked | Completed; Blocked -> In Progress; Completed -> In Progress (reopen).
