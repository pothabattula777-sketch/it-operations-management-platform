export interface Metric { value: number | null; n: number; low_sample: boolean; numerator?: number }
export interface Trend { period: string; start: string; end: string; partial: boolean; has_records: boolean; created: number; completed: number;
  on_time: Metric; cycle_days: Metric; wait_hours: Metric; rework_records: number; rework_hours: number | null; rework_tasks: number; rework_rate: Metric;
  backlog: number | null; overdue: number | null; blocked: number | null }
export interface Card { key: string; label: string; value: number | null; unit: string; basis: string; n: number | null; sufficient: boolean; formula: string;
  source: string; note?: string | null; numerator?: number; denominator?: number }
export interface PlannedEmp { employee_id: number; name: string; team: string; capacity_hours: number; assigned_hours: number; utilisation_pct: number | null;
  status: string; open_tasks: number; overdue_tasks: number; blocked_tasks: number }
export interface PlannedTeam { team_id: number; team: string; members: number; capacity_hours: number; assigned_hours: number; utilisation_pct: number | null }
export interface EffortPoint { week_start: string; has_capacity_data: boolean; capacity_hours: number | null; logged_hours: number; logged_hours_matched: number | null;
  employees_with_capacity: number; employees_in_scope: number; utilisation_pct: number | null }
export interface ProjectRow { project_id: number; code: string; name: string; status: string; priority: string; manager: string | null; is_demo: boolean; tasks: number;
  completed: number; open: number; overdue: number; blocked: number; completed_in_period: number; progress_pct: number | null; on_time: Metric; cycle_days: Metric;
  rework_records: number; rework_rate: Metric }
export interface TeamRow { team_id: number | null; team: string; tasks: number; completed: number; open: number; overdue: number; blocked: number; completed_in_period: number;
  progress_pct: number | null; on_time: Metric; cycle_days: Metric; wait_hours: Metric; planned_utilisation_pct: number | null; members: number | null }
export interface Analytics {
  meta: { as_of: string; period: { date_from: string; date_to: string; granularity: string; periods: number }; min_sample: number;
    data_composition: { demo_tasks: number; user_entered_tasks: number; note: string } };
  kpis: Card[]; trends: Trend[];
  project_trends: { project_id: number; code: string; name: string; points: { period: string; created: number; completed: number; progress_pct: number | null }[] }[];
  capacity: { planned: { weeks: number; employees: PlannedEmp[]; teams: PlannedTeam[]; unassigned: { tasks: number; remaining_hours: number };
    thresholds: { overloaded_above_pct: number; underutilised_below_pct: number }; definition: { formula: string; limitations: string } };
    effort_vs_capacity: { points: EffortPoint[]; weeks_without_capacity: number; notes: string[] } };
  projects: ProjectRow[]; teams: TeamRow[]; coverage: string[];
}
