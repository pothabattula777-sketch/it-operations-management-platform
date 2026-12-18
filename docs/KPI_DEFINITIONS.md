# KPI definitions (implemented in Milestone 1: `backend/app/kpis.py`)

| KPI | Formula | Source | Exclusions / limitations |
|---|---|---|---|
| Total / Active / Completed projects | COUNT(projects) by status | projects | - |
| Total / Completed / Blocked tasks | COUNT(tasks) by status | tasks | - |
| Pending tasks | COUNT(tasks WHERE status <> Completed) | tasks | Includes Not Started, In Progress, Blocked |
| Overdue tasks | COUNT(tasks WHERE status <> Completed AND due_date < today) | tasks | Tasks without a due date excluded; as of today |
| On-time completion rate | Completed tasks with completed_at <= due_date / completed tasks having both dates | tasks | Schedule adherence only; tasks missing dates excluded and reported; returns n/a if denominator is 0 |

Planned for later milestones: cycle time, waiting time, rework rate, capacity utilisation, backlog.
Stage timing definitions (already stored): waiting = work_started_at - entered_at; elapsed = exited_at - entered_at;
active = sum of work_logs hours. Rows with NULL timestamps are never given invented values.

## Process Analysis metrics (Milestone 3)
Defined in full in `docs/PROCESS_ANALYSIS.md`: waiting time, working span, active time, cycle time, waiting share of cycle, queue/WIP
per stage, blocked days, delayed handoffs, rework rate and rework by stage/project/task, bottleneck score. Each response carries the
sample size `n`; averages are suppressed below 3 observations; missing timestamps are counted separately from zero-length durations.
