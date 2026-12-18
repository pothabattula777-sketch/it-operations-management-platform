// Test-only fixtures for Milestone 4 pages (never imported by application code).
import { Analytics, Card, Metric } from "./analytics/types";
import { DecisionList, Rec, RulesInfo } from "./decisions/types";
import { CatalogueItem, Report } from "./reports/types";

export const mt = (value: number | null, n: number, low = false): Metric => ({ value, n, low_sample: low });
const card = (key: string, label: string, value: number | null, unit: string, basis: string, extra: Partial<Card> = {}): Card =>
  ({ key, label, value, unit, basis, n: null, sufficient: value !== null, formula: `${label} formula`, source: "tasks", ...extra });

export const analytics: Analytics = {
  meta: { as_of: "2026-03-31T12:00:00", min_sample: 3, period: { date_from: "2026-01-10", date_to: "2026-03-31", granularity: "month", periods: 3 },
    data_composition: { demo_tasks: 7, user_entered_tasks: 1, note: "n" } },
  kpis: [
    card("completed_tasks", "Tasks completed", 4, "tasks", "in period 2026-01-10 to 2026-03-31", { n: 4 }),
    card("on_time_rate", "On-time completion rate", 66.7, "%", "in period 2026-01-10 to 2026-03-31", { n: 3, numerator: 2, denominator: 3, note: "1 completed task(s) lack a due date or completion time and are excluded." }),
    card("median_cycle_days", "Median cycle time", null, "days", "in period 2026-01-10 to 2026-03-31", { n: 2, note: "Insufficient data: 2 observation(s), minimum 3." }),
    card("backlog", "Backlog (open tasks)", 3, "tasks", "as of 2026-03-31 (current)"),
    card("overdue_tasks", "Overdue tasks", 1, "tasks", "as of 2026-03-31 (current)"),
    card("planned_utilisation", "Planned capacity utilisation", 6.2, "%", "current, next 4 weeks", { n: 2, note: "Based on 2 of 2 employees. Planned load is not productivity." }),
  ],
  trends: [
    { period: "2026-01", start: "2026-01-01", end: "2026-01-31", partial: false, has_records: true, created: 2, completed: 0, on_time: mt(null, 0), cycle_days: mt(null, 0), wait_hours: mt(15, 2, true),
      rework_records: 1, rework_hours: 3, rework_tasks: 1, rework_rate: mt(null, 0), backlog: 2, overdue: 0, blocked: 0 },
    { period: "2026-02", start: "2026-02-01", end: "2026-02-28", partial: false, has_records: true, created: 3, completed: 2, on_time: { value: 50, n: 2, low_sample: true, numerator: 1 }, cycle_days: mt(27.02, 2, true),
      wait_hours: mt(30, 1, true), rework_records: 0, rework_hours: 0, rework_tasks: 0, rework_rate: mt(50, 2, true), backlog: 3, overdue: 0, blocked: 0 },
    { period: "2026-03", start: "2026-03-01", end: "2026-03-31", partial: true, has_records: true, created: 2, completed: 2, on_time: mt(100, 4), cycle_days: mt(19, 4), wait_hours: mt(null, 0),
      rework_records: 1, rework_hours: 5, rework_tasks: 1, rework_rate: mt(50, 4), backlog: 3, overdue: 1, blocked: 1 },
  ],
  project_trends: [{ project_id: 1, code: "P1", name: "Project 1", points: [{ period: "2026-01", created: 2, completed: 0, progress_pct: 0 }, { period: "2026-02", created: 3, completed: 2, progress_pct: 66.7 }, { period: "2026-03", created: 4, completed: 4, progress_pct: 100 }] },
    { project_id: 2, code: "P2", name: "Project 2", points: [{ period: "2026-01", created: 0, completed: 0, progress_pct: null }, { period: "2026-02", created: 2, completed: 0, progress_pct: 0 }, { period: "2026-03", created: 3, completed: 0, progress_pct: 0 }] }],
  capacity: {
    planned: { weeks: 4, thresholds: { overloaded_above_pct: 100, underutilised_below_pct: 50 }, definition: { formula: "Utilisation % = ...", limitations: "..." }, unassigned: { tasks: 0, remaining_hours: 0 },
      employees: [{ employee_id: 1, name: "Eve One", team: "Alpha", capacity_hours: 160, assigned_hours: 10, utilisation_pct: 6.3, status: "Underutilised", open_tasks: 1, overdue_tasks: 0, blocked_tasks: 0 },
        { employee_id: 2, name: "Bob Two", team: "Beta", capacity_hours: 160, assigned_hours: 10, utilisation_pct: 6.3, status: "Underutilised", open_tasks: 2, overdue_tasks: 1, blocked_tasks: 1 }],
      teams: [{ team_id: 1, team: "Alpha", members: 1, capacity_hours: 160, assigned_hours: 10, utilisation_pct: 6.3 }, { team_id: 2, team: "Beta", members: 1, capacity_hours: 160, assigned_hours: 10, utilisation_pct: 6.3 }] },
    effort_vs_capacity: { weeks_without_capacity: 1, notes: ["Logged effort is hours recorded against tasks; it measures recorded effort, not productivity."],
      points: [{ week_start: "2026-03-02", has_capacity_data: true, capacity_hours: 70, logged_hours: 16, logged_hours_matched: 16, employees_with_capacity: 2, employees_in_scope: 2, utilisation_pct: 22.9 },
        { week_start: "2026-03-16", has_capacity_data: false, capacity_hours: null, logged_hours: 0, logged_hours_matched: null, employees_with_capacity: 0, employees_in_scope: 2, utilisation_pct: null }] } },
  projects: [{ project_id: 1, code: "P1", name: "Project 1", status: "Active", priority: "Low", manager: "Eve One", is_demo: true, tasks: 4, completed: 4, open: 0, overdue: 0, blocked: 0,
    completed_in_period: 4, progress_pct: 100, on_time: mt(66.7, 3), cycle_days: mt(27, 4), rework_records: 2, rework_rate: mt(50, 4) },
    { project_id: 2, code: "P2", name: "Project 2", status: "Active", priority: "Low", manager: "Eve One", is_demo: true, tasks: 3, completed: 0, open: 3, overdue: 1, blocked: 1,
      completed_in_period: 0, progress_pct: 0, on_time: mt(null, 0), cycle_days: mt(null, 0), rework_records: 0, rework_rate: { ...mt(null, 0) } }],
  teams: [{ team_id: 1, team: "Alpha", tasks: 4, completed: 3, open: 1, overdue: 0, blocked: 0, completed_in_period: 3, progress_pct: 75, on_time: mt(50, 2, true), cycle_days: mt(null, 2, true), wait_hours: mt(20, 3), planned_utilisation_pct: 6.3, members: 1 },
    { team_id: null, team: "Unassigned (no owner)", tasks: 1, completed: 1, open: 0, overdue: 0, blocked: 0, completed_in_period: 1, progress_pct: 100, on_time: mt(null, 0), cycle_days: mt(null, 1, true), wait_hours: mt(null, 0), planned_utilisation_pct: null, members: null }],
  coverage: ["Earliest task record: 2026-01-10. Periods before it are shown as missing, not zero.", "Team attribution uses the task's current owner; past owners are not recorded."],
};

export const rec = (o: Partial<Rec> = {}): Rec => ({
  id: 1, fingerprint: "TASK_BLOCKED:task:28", rule_code: "TASK_BLOCKED", rule_name: "Task blocked beyond threshold", category: "Blocked tasks", severity: "Critical", status: "Open",
  entity: { type: "task", id: 28, label: "#28 Access control model" }, project_id: 3, team_id: 2, issue: "Task #28 has been blocked for 12.5 days",
  evidence: ["Blocked since 2026-11-08; 12.5 days against a threshold of 5.", "Stage: Testing; owner: Karthik Reddy."], kpi: { name: "Days blocked", value: 12.5, unit: "days", formula: "now - latest status change to Blocked" },
  records: [{ type: "task", id: 28, label: "#28 Access control model", demo: true }, { type: "project", id: 3, label: "PRJ-003 Data Warehouse", demo: true }], thresholds: { blocked_days: 5 }, data_note: null,
  implication: "Blocked work makes no progress while the project schedule keeps moving.", suggested_action: "Identify what is blocking the task and who can remove it.",
  detected_at: "2026-11-20T10:00:00", last_seen_at: "2026-11-20T10:00:00", resolved_at: null, review: { by: null, at: null, note: null }, is_demo: true, ...o });

export const decisionList = (items: Rec[] = [rec(), rec({ id: 2, severity: "High", status: "Acknowledged", rule_code: "STAGE_WAITING", category: "Excessive waiting", entity: { type: "stage", id: 3, label: "Testing" },
  issue: "Work waits unusually long before Testing starts", review: { by: "Aditya Verma", at: "2026-11-20T11:00:00", note: "Looking into it" } }),
  rec({ id: 3, severity: "Medium", rule_code: "UNOWNED_WORK", category: "Resource allocation", entity: { type: "project", id: 4, label: "PRJ-004 Mobile App" }, issue: "2 open task(s) in PRJ-004 have no owner" })], scanned = true): DecisionList => ({
  items, summary: { total: items.length, by_severity: Object.fromEntries(["Critical", "High", "Medium", "Low"].map((s) => [s, items.filter((i) => i.severity === s).length]).filter(([, n]) => n)),
    by_status: {}, by_category: Object.fromEntries([...new Set(items.map((i) => i.category))].map((c) => [c, items.filter((i) => i.category === c).length])) },
  last_scan: scanned ? { id: 1, run_at: "2026-11-20T10:00:00", run_by: "Aditya Verma", created: 3, updated: 0, resolved: 0, total_open: 3, params: { blocked_days: 5 },
    skipped: ["Team Quality Assurance not used as a capacity comparator: no member owns an open task."] } : null });

export const rules: RulesInfo = {
  rules: [{ code: "TASK_BLOCKED", name: "Task blocked beyond threshold", category: "Blocked tasks", when: "A task has been Blocked for longer than the threshold.", severity: "Medium; High at twice the threshold.", thresholds: ["blocked_days"] }],
  defaults: { blocked_days: 5, handoff_hours: 48, overload_pct: 100, underutilised_pct: 50, weeks: 4 },
  principles: ["Every rule is a stated threshold on recorded data; there is no machine learning or prediction.", "Recommendations are advisory."] };

export const catalogue: CatalogueItem[] = [
  { id: "project_performance", title: "Project performance report", description: "Progress and schedule adherence per project.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
  { id: "task_status", title: "Task status report", description: "Task counts and register.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
  { id: "workforce_capacity", title: "Workforce capacity report", description: "Planned utilisation.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id", "weeks"] },
  { id: "process_efficiency", title: "Process efficiency report", description: "Waiting and cycle time.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
  { id: "bottleneck", title: "Bottleneck report", description: "Stage ranking.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
  { id: "rework_analysis", title: "Rework analysis report", description: "Rework and Pareto.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
  { id: "operational_risk", title: "Operational risk report", description: "Recommendations by severity.", filters: ["project_id", "team_id"] },
  { id: "management_summary", title: "Management summary report", description: "One-page overview.", filters: ["date_from", "date_to", "project_id", "team_id", "employee_id"] },
];

export const report = (o: Partial<Report> = {}): Report => ({
  report_id: "task_status", title: "Task status report", generated_at: "2026-11-20T16:25:49", period: { label: "All recorded history", date_from: null, date_to: null }, filters: {}, ignored_filters: [],
  data_basis: { demo_tasks: 50, user_entered_tasks: 0, note: "n" },
  sections: [
    { key: "1-task-status-summary", kind: "table", title: "Task status summary", columns: [{ key: "metric", label: "Metric" }, { key: "value", label: "Value" }, { key: "note", label: "Basis / note" }],
      rows: [{ metric: "Tasks in scope", value: 50, note: null }, { metric: "Median resolution (h)", value: null, note: "minimum 3" }, { metric: "Open without an owner", value: 0, note: null }], note: null },
    { key: "2-empty-section", kind: "table", title: "Rework by project", columns: [{ key: "a", label: "A" }], rows: [], note: "Not enough data for a Pareto chart." },
  ],
  kpi_definitions: [{ name: "Overdue", formula: "status <> Completed AND due_date < today", source: "tasks" }], data_notes: ["Demonstration records are synthetic; user-entered records are real entries in this system."], ...o });
