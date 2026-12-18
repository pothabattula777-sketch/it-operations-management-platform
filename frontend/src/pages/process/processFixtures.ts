// Test-only fixtures (never imported by application code).
import { Stat } from "../../lib/format";
import { Bottlenecks, Durations, Flow, Framework, FilterOptions, Overview, Rework } from "./types";

export const st = (n: number, mean: number | null, median: number | null, extra: Partial<Stat> = {}): Stat =>
  ({ n, sufficient: n >= 3, mean: n >= 3 ? mean : null, median: n >= 3 ? median : null, min: mean, max: mean, ...extra });

const meta = (demo = 50, user = 0) => ({ as_of: "2026-11-20T10:00:00", min_sample: 3, units: "hours", filter_semantics: [],
  data_composition: { demo_tasks: demo, user_entered_tasks: user, note: "n" } });
const NAMES = ["Requirement Analysis", "Development", "Testing", "Deployment"];

export const options: FilterOptions = {
  projects: [{ id: 1, code: "PRJ-001", name: "Alpha" }, { id: 2, code: "PRJ-002", name: "Beta" }],
  teams: [{ id: 1, name: "Business Analysis" }, { id: 3, name: "Quality Assurance" }],
  employees: [{ id: 4, name: "Karthik Reddy", team_id: 2, is_active: true }, { id: 10, name: "Vikram Singh", team_id: 3, is_active: true }],
};

export const overview: Overview = {
  meta: meta(), tasks_in_scope: 50,
  totals: { not_started: 13, waiting: 2, in_progress: 8, blocked: 5, completed: 22, untracked: 0 },
  stages: NAMES.map((stage, i) => ({ stage_id: i + 1, stage, sequence: i + 1, is_active: true, waiting: i === 2 ? 2 : 0, in_progress: i === 1 ? 4 : i === 2 ? 4 : 0,
    blocked: i === 2 ? 3 : 0, in_stage: i === 1 ? 4 : i === 2 ? 9 : 0, visits_completed: 20, visits_total: 24 })),
  blocked_tasks: [{ task_id: 7, title: "Fix tax engine", project: "PRJ-002", stage: "Testing", assignee: "Arjun Mehta", blocked_since: "2026-11-01T09:00:00", blocked_days: 19, over_threshold: true },
    { task_id: 8, title: "Billing load test", project: "PRJ-002", stage: null, assignee: null, blocked_since: null, blocked_days: null, over_threshold: false }],
};

export const durations: Durations = {
  meta: meta(),
  stages: [
    { stage_id: 1, stage: "Requirement Analysis", sequence: 1, visits_total: 5, visits_completed: 5, visits_open: 0, waiting: st(3, 0, 0, { zero_duration: 3, missing: 2 }),
      working_span: st(3, 8, 8), elapsed: st(5, 9, 9), active: st(3, 3, 3), waiting_share_of_elapsed_pct: 0, open_waiting: 0, open_working: 0 },
    { stage_id: 2, stage: "Development", sequence: 2, visits_total: 3, visits_completed: 2, visits_open: 1, waiting: st(2, 12, 12, { zero_duration: 0, missing: 0 }),
      working_span: st(2, 30, 30), elapsed: st(2, 42, 42), active: st(0, null, null), waiting_share_of_elapsed_pct: 28.6, open_waiting: 0, open_working: 1 },
    { stage_id: 3, stage: "Testing", sequence: 3, visits_total: 30, visits_completed: 28, visits_open: 2, waiting: st(28, 100.2, 96.5, { zero_duration: 0, missing: 0 }),
      working_span: st(28, 9.1, 8.5), elapsed: st(28, 109, 105), active: st(28, 3.1, 3), waiting_share_of_elapsed_pct: 91.3, open_waiting: 1, open_working: 1 },
    { stage_id: 4, stage: "Deployment", sequence: 4, visits_total: 0, visits_completed: 0, visits_open: 0, waiting: st(0, null, null, { zero_duration: 0, missing: 0 }),
      working_span: st(0, null, null), elapsed: st(0, null, null), active: st(0, null, null), waiting_share_of_elapsed_pct: null, open_waiting: 0, open_working: 0 },
  ],
  all_stages_waiting: st(33, 80, 20),
  cycle_time: { ...st(22, 380, 360), completed_missing_timestamps: 1, invalid_sequence: 0, partial_stage_history: 2, mean_days: 15.8, median_days: 15 },
  cycle_breakdown: { n: 20, sufficient: true, mean_waiting_hours: 250.1, mean_active_hours: 55.2, mean_waiting_share_pct: 66.4, excluded_incomplete_history: 3 },
  data_quality: { visits_in_scope: 141, completed_visits: 127, completed_visits_missing_work_start: 2, completed_visits_without_work_logs: 4, zero_length_waits: 3, open_visits_waiting: 1, unattributed_log_hours: 7.5 },
  definitions: { limitation: "Waiting and working span are calendar hours; active is effort hours." },
};

export const bottlenecks: Bottlenecks = {
  meta: meta(), flagged_stages: ["Testing"], blocked_tasks: overview.blocked_tasks,
  ranking: [
    { stage_id: 3, stage: "Testing", rank: 1, score: 0.62, flagged: true, data_note: null,
      reasons: [{ kind: "high_waiting", text: "Median waiting time is 96.5 h, 4.8x the all-stage median of 20 h (n=28 completed visits)." },
        { kind: "blocked", text: "1 task(s) blocked longer than 5 days (longest 19 days)." }],
      score_breakdown: { waiting: 0.3, accumulation: 0.2, blocked: 0.12, handoffs: 0, rework: 0 },
      indicators: { median_wait_hours: 96.5, wait_n: 28, wait_ratio_to_all_stage_median: 4.83, wip: 9, waiting_now: 2, in_progress_now: 4, blocked_now: 3,
        oldest_waiting_hours: 117, blocked_over_threshold: 1, handoffs_in: 27, delayed_handoffs: 20, rework_raised: 5 } },
    { stage_id: 2, stage: "Development", rank: 2, score: 0.1, flagged: false, data_note: "Waiting-time comparison skipped: only 2 completed visit(s) (minimum 3).",
      reasons: [], score_breakdown: { waiting: 0, accumulation: 0.1, blocked: 0, handoffs: 0, rework: 0 },
      indicators: { median_wait_hours: null, wait_n: 2, wait_ratio_to_all_stage_median: null, wip: 4, waiting_now: 0, in_progress_now: 4, blocked_now: 0,
        oldest_waiting_hours: null, blocked_over_threshold: 0, handoffs_in: 3, delayed_handoffs: 0, rework_raised: 1 } },
    { stage_id: 1, stage: "Requirement Analysis", rank: 3, score: 0, flagged: false, data_note: null, reasons: [],
      score_breakdown: { waiting: 0, accumulation: 0, blocked: 0, handoffs: 0, rework: 0 },
      indicators: { median_wait_hours: 0, wait_n: 3, wait_ratio_to_all_stage_median: 0, wip: 0, waiting_now: 0, in_progress_now: 0, blocked_now: 0,
        oldest_waiting_hours: null, blocked_over_threshold: 0, handoffs_in: 0, delayed_handoffs: 0, rework_raised: 0 } },
  ],
  delayed_handoffs: [{ task_id: 11, title: "Invoice PDF", from_stage: "Development", to_stage: "Testing", from_team: "Application Development", to_team: "Quality Assurance",
    wait_hours: 130.5, ongoing_wait_hours: null, is_rework_return: false }],
  handoff_summary: { total: 104, delayed: 20, rework_returns: 7, unknown_team: 0 },
  method: { weights: { waiting: 0.3, accumulation: 0.25, blocked: 0.15, handoffs: 0.15, rework: 0.15 },
    thresholds: { wait_ratio: 1.5, wip_min: 3, wip_share: 0.4, blocked_days: 5, handoff_hours: 48, min_sample: 3 },
    explanation: "The score ranks stages relative to each other. It is a transparent heuristic, not a statistical test." },
};

export const rework: Rework = {
  meta: meta(),
  totals: { records: 7, tasks_with_rework: 7, completed_tasks: 22, completed_tasks_with_rework: 6, rework_rate_pct: 27.3, rework_hours_total: 19.5,
    rework_hours: st(7, 2.8, 2.5), resolution_hours: { ...st(7, 60, 55), unresolved: 0 } },
  by_project: [{ project_id: 2, code: "PRJ-002", name: "Beta", records: 4, tasks_with_rework: 4, completed_tasks: 6, rate_pct: 50, rework_hours: 10 }],
  by_task: [{ task_id: 11, title: "Invoice PDF", project: "PRJ-002", records: 2, rework_hours: 6, reasons: ["Coding defect"], repeated: true }],
  by_stage: NAMES.map((stage, i) => ({ stage_id: i + 1, stage, raised: i === 2 ? 7 : 0, returned_to: i === 1 ? 7 : 0, completed_visits: 20,
    raised_per_100_completed_visits: i === 2 ? 23.3 : 0, recurring: i === 2 })),
  recurring_stages: ["Testing"], repeated_tasks: [11],
  pareto: { supported: true, unsupported_reason: null, cutoff_pct: 80, rows: [
    { reason: "Coding defect", count: 3, share_pct: 42.9, cumulative_pct: 42.9, vital_few: true },
    { reason: "Design flaw", count: 2, share_pct: 28.6, cumulative_pct: 71.4, vital_few: true },
    { reason: "Environment issue", count: 2, share_pct: 28.6, cumulative_pct: 100, vital_few: false }] },
};

export const flow: Flow = {
  meta: meta(), started_tasks: 37, completed_tasks: 22, definition: "Each link counts consecutive stage visits of the same task.",
  nodes: NAMES.map((stage, i) => ({ stage_id: i + 1, stage, sequence: i + 1, visits: 30 - i })),
  links: [
    { from_stage_id: 1, to_stage_id: 2, from_stage: NAMES[0], to_stage: NAMES[1], kind: "forward", count: 30 },
    { from_stage_id: 2, to_stage_id: 3, from_stage: NAMES[1], to_stage: NAMES[2], kind: "forward", count: 28 },
    { from_stage_id: 3, to_stage_id: 4, from_stage: NAMES[2], to_stage: NAMES[3], kind: "forward", count: 22 },
    { from_stage_id: 3, to_stage_id: 2, from_stage: NAMES[2], to_stage: NAMES[1], kind: "rework", count: 7 },
    { from_stage_id: 2, to_stage_id: 3, from_stage: NAMES[1], to_stage: NAMES[2], kind: "rework", count: 7 }],
};

export const framework: Framework = {
  meta: meta(),
  six_sigma_statement: "No Six Sigma improvement is claimed. Demonstrating one needs before/after data after an implemented change.",
  lean: [
    { waste: "Waiting", metric: "Median waiting time per stage visit (all stages)", value: 20, unit: "h", status: "signal", evidence: "Longest median wait: 96.5 h" },
    { waste: "Unnecessary handoffs", metric: "Cross-team handoffs / delayed handoffs", value: 104, unit: "handoffs", status: "signal", evidence: "20 of 104 handoffs waited over 48 h" },
    { waste: "Rework", metric: "Rework rate (completed tasks with rework)", value: 27.3, unit: "%", status: "signal", evidence: "6 of 22 completed tasks" },
    { waste: "Process delays", metric: "Open tasks past due date / blocked beyond threshold", value: 9, unit: "tasks", status: "no signal", evidence: "9 open task(s) are past their due date" },
    { waste: "Work accumulation", metric: "Open stage records (work in progress)", value: 13, unit: "records", status: "insufficient data", evidence: "Testing: 9" }],
  dmaic: {
    define: { process: "Task delivery workflow: Requirement Analysis -> Development -> Testing -> Deployment", scope: "50 non-archived task(s)", problem_statement: "Identify where work waits.",
      data_basis: { demo_tasks: 50, user_entered_tasks: 0 } },
    measure: { metrics: [{ metric: "Cycle time (median)", value: 15, unit: "days", n: 22, sufficient: true, formula: "completed_at - started_at" },
      { metric: "Rework rate", value: 27.3, unit: "%", n: 22, sufficient: true, formula: "completed tasks with rework / completed tasks" }] },
    analyse: { flagged_stages: ["Testing"], note: "Root causes are hypotheses to verify: this analysis shows where and how much, not why.",
      top_bottleneck: { stage: "Testing", score: 0.62, reasons: [{ kind: "high_waiting", text: "Median waiting time is 96.5 h." }] },
      root_cause_evidence: { stage: "Testing", team: "Quality Assurance", distinct_handlers: 3, open_records: 9, open_records_per_handler: 3, team_planned_utilisation_pct: 0,
        caveat: "Planned utilisation counts only tasks OWNED by team members." }, rework_pareto: [{ reason: "Coding defect", count: 3, share_pct: 42.9 }] },
    improve: { note: "No improvement has been implemented, measured or validated.",
      opportunities: [{ area: "Testing", opportunity: "Review capacity and queue policy for Testing.", trigger: "Median waiting time is 96.5 h.", status: "Hypothesis: not implemented, not measured, not validated" }] },
    control: { note: "Only a baseline is established.", monitor: [{ metric: "Rework rate", baseline: 27.3, unit: "%", watch: "Any increase versus the baseline" }] } },
};
