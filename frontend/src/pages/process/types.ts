import { Stat } from "../../lib/format";

export interface Meta {
  as_of: string; min_sample: number; units: string; filter_semantics: string[];
  data_composition: { demo_tasks: number; user_entered_tasks: number; note: string };
}
export interface StageCounts { stage_id: number; stage: string; sequence: number; is_active: boolean; waiting: number; in_progress: number;
  blocked: number; in_stage: number; visits_completed: number; visits_total: number }
export interface BlockedTask { task_id: number; title: string; project: string; stage: string | null; assignee: string | null;
  blocked_since: string | null; blocked_days: number | null; over_threshold: boolean }
export interface Overview { meta: Meta; tasks_in_scope: number; stages: StageCounts[]; blocked_tasks: BlockedTask[];
  totals: { not_started: number; waiting: number; in_progress: number; blocked: number; completed: number; untracked: number } }

export interface StageDur { stage_id: number; stage: string; sequence: number; visits_total: number; visits_completed: number; visits_open: number;
  waiting: Stat; working_span: Stat; elapsed: Stat; active: Stat; waiting_share_of_elapsed_pct: number | null; open_waiting: number; open_working: number }
export interface Durations { meta: Meta; stages: StageDur[]; all_stages_waiting: Stat;
  cycle_time: Stat & { completed_missing_timestamps: number; invalid_sequence: number; partial_stage_history: number; mean_days: number | null; median_days: number | null };
  cycle_breakdown: { n: number; sufficient: boolean; mean_waiting_hours: number | null; mean_active_hours: number | null; mean_waiting_share_pct: number | null; excluded_incomplete_history: number };
  data_quality: { visits_in_scope: number; completed_visits: number; completed_visits_missing_work_start: number; completed_visits_without_work_logs: number;
    zero_length_waits: number; open_visits_waiting: number; unattributed_log_hours: number };
  definitions: Record<string, string> }

export interface Reason { kind: string; text: string }
export interface RankedStage { stage_id: number; stage: string; rank: number; score: number; flagged: boolean; reasons: Reason[]; data_note: string | null;
  score_breakdown: Record<string, number>;
  indicators: { median_wait_hours: number | null; wait_n: number; wait_ratio_to_all_stage_median: number | null; wip: number; waiting_now: number;
    in_progress_now: number; blocked_now: number; oldest_waiting_hours: number | null; blocked_over_threshold: number; handoffs_in: number;
    delayed_handoffs: number; rework_raised: number } }
export interface Bottlenecks { meta: Meta; ranking: RankedStage[]; flagged_stages: string[]; blocked_tasks: BlockedTask[];
  delayed_handoffs: { task_id: number; title: string; from_stage: string; to_stage: string; from_team: string | null; to_team: string | null;
    wait_hours: number | null; ongoing_wait_hours: number | null; is_rework_return: boolean }[];
  handoff_summary: { total: number; delayed: number; rework_returns: number; unknown_team: number };
  method: { weights: Record<string, number>; thresholds: Record<string, number>; explanation: string } }

export interface Rework { meta: Meta;
  totals: { records: number; tasks_with_rework: number; completed_tasks: number; completed_tasks_with_rework: number; rework_rate_pct: number | null;
    rework_hours_total: number | null; rework_hours: Stat; resolution_hours: Stat & { unresolved: number } };
  by_project: { project_id: number; code: string; name: string; records: number; tasks_with_rework: number; completed_tasks: number; rate_pct: number | null; rework_hours: number }[];
  by_task: { task_id: number; title: string; project: string; records: number; rework_hours: number; reasons: string[]; repeated: boolean }[];
  by_stage: { stage_id: number; stage: string; raised: number; returned_to: number; completed_visits: number; raised_per_100_completed_visits: number | null; recurring: boolean }[];
  recurring_stages: string[]; repeated_tasks: number[];
  pareto: { supported: boolean; unsupported_reason: string | null; cutoff_pct: number;
    rows: { reason: string; count: number; share_pct: number; cumulative_pct: number; vital_few: boolean }[] } }

export interface Flow { meta: Meta; nodes: { stage_id: number; stage: string; sequence: number; visits: number }[];
  links: { from_stage_id: number; to_stage_id: number; from_stage: string; to_stage: string; kind: "forward" | "rework"; count: number }[];
  started_tasks: number; completed_tasks: number; definition: string }

export interface Framework { meta: Meta; six_sigma_statement: string;
  lean: { waste: string; metric: string; value: number | null; unit: string; status: "signal" | "no signal" | "insufficient data"; evidence: string }[];
  dmaic: {
    define: { process: string; scope: string; problem_statement: string; data_basis: { demo_tasks: number; user_entered_tasks: number } };
    measure: { metrics: { metric: string; value: number | null; unit: string; n: number; sufficient: boolean; formula: string }[] };
    analyse: { flagged_stages: string[]; note: string; top_bottleneck: { stage: string; score: number; reasons: Reason[] } | null;
      root_cause_evidence: { stage: string; team: string | null; distinct_handlers: number; open_records: number; open_records_per_handler: number | null;
        team_planned_utilisation_pct: number | null; caveat: string } | null;
      rework_pareto: { reason: string; count: number; share_pct: number }[] | null };
    improve: { note: string; opportunities: { area: string; opportunity: string; trigger: string; status: string }[] };
    control: { note: string; monitor: { metric: string; baseline: number | null; unit: string; watch: string }[] } } }

export interface FilterOptions { projects: { id: number; code: string; name: string }[]; teams: { id: number; name: string }[];
  employees: { id: number; name: string; team_id: number; is_active: boolean }[] }
