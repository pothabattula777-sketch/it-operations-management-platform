# Process Analysis (Milestone 3)

Read-only analysis of how work flows through the workflow stages. It calculates from `workflow_stages`, `task_stage_history`,
`work_logs`, `rework_records`, `tasks` and `task_status_history`. It writes nothing, needs **no database migration**, and invents no data.
Seeded records are synthetic demonstration data; every response and the page itself state how many demonstration vs user-entered
tasks are included.

## Endpoints (all GET, any signed-in role; 401 without a token, 405 for any write method)
`/api/process/filters | overview | durations | bottlenecks | rework | flow | framework`
Common query parameters: `project_id`, `team_id`, `employee_id`, `date_from`, `date_to` (422 if from > to),
`blocked_days` (default 5), `handoff_hours` (default 48).

## Definitions (hours, calendar time)
| Term | Formula | Notes |
|---|---|---|
| Visit | one `task_stage_history` row | a stay in a stage; a stage can be visited again after rework |
| Waiting time | `work_started_at - entered_at` | completed visits only |
| Working span | `exited_at - work_started_at` | calendar time, includes idle time |
| Elapsed | `exited_at - entered_at` | |
| Active time | sum of work-log hours attributed to the visit | effort hours, not calendar time. A log belongs to the visit with the same task and stage whose work window contains the log date; unmatched hours are reported, never forced |
| Cycle time | `completed_at - started_at` | Completed tasks with both timestamps |
| Waiting share of cycle | `sum(waiting) / cycle time` | only tasks with every active stage recorded, every visit closed with a work start and logs |
| Rework rate | completed tasks with >= 1 rework record / completed tasks | null when no completed tasks |

**Missing vs zero.** A NULL timestamp is *not recorded*: it is excluded and counted (`missing`). A recorded `work_started_at`
equal to `entered_at` is a real zero-length wait: it is included and counted (`zero_duration`).
**Open visits** (still in the stage) are never mixed into completed-duration statistics; they appear as current queue / WIP.
**Sufficient data.** Mean and median are returned only with at least 3 observations; otherwise `null` with `n` reported.
**Waiting vs active.** Waiting and working span are calendar hours; active time is logged effort hours. They are shown side by
side but are not a like-for-like ratio.

## Filter semantics
- Project: tasks of that project.
- Employee / Team: tasks whose stage visits were handled by that person/team (tasks with no stage history fall back to the owner);
  stage statistics then include only the visits they handled.
- Date range: visits that entered a stage in the range; cycle time and the rework-rate denominator use tasks completed in the range;
  rework records reported in the range; the status snapshot covers tasks whose lifetime overlaps the range (status as of today).
- Archived tasks/projects are always excluded (same as the KPIs).

## Bottleneck rules (all thresholds are shown on the page)
A stage is flagged, with a plain-language reason, when any of these holds:
1. **High waiting**: stage median wait >= 1.5 x the all-stage median wait, with at least 3 completed visits.
2. **Work accumulation**: at least 3 open records and >= 40% of all open stage records.
3. **Blocked**: a blocked task has been blocked longer than `blocked_days` (from the latest "to Blocked" status change).
4. **Delayed handoffs**: at least 2 cross-team handoffs into the stage waited more than `handoff_hours`, and >= 50% of its handoffs.
   A handoff is two consecutive visits of one task handled by employees of different teams.
5. **Recurring rework**: at least 2 rework records raised from the stage.

**Ranking** = weighted sum of indicators, each scaled 0-1 against the largest stage value: waiting 0.30, accumulation 0.25,
blocked 0.15, delayed handoffs 0.15, rework 0.15. It orders stages relative to each other. The weights are a transparent heuristic
chosen for this prototype, **not** a statistically derived or validated model.

## Lean and DMAIC mapping
| Concept | Where in the application |
|---|---|
| Waiting | waiting time per stage, waiting share of cycle, queue age |
| Unnecessary handoffs | cross-team handoffs, delayed handoffs, returns for rework |
| Rework | rework analysis, Pareto, rework by stage/project/task |
| Process delays | open tasks past due date, tasks blocked beyond the threshold |
| Work accumulation | open records per stage (WIP), accumulation flag |
| Define / Measure / Analyse / Improve / Control | the DMAIC tabs: scope and data basis; metric table with n and formulas; bottleneck reasons and evidence; **untested** improvement hypotheses; baseline metrics and watch thresholds |

Root causes are presented as hypotheses to verify. Improvement opportunities are labelled "not implemented, not measured, not
validated". No Six Sigma improvement is claimed: that would need before/after data after an implemented change. Control shows a
baseline only; control charts need repeated measurements over time.

## Known limitations
- Tasks created in the app enter only the first stage, so they have partial stage history. They count in cycle time but are excluded
  from the waiting-share breakdown and are counted under "partial stage history".
- Planned utilisation (used as supporting evidence) counts task *owners*; people who only handle a stage are understated. The page
  says so next to the evidence.
- A work log is attributed by date, so two visits of the same stage on the same day could be ambiguous; the later-starting visit wins.
- Statistics are descriptive. There are no significance tests, forecasts or predictions.
