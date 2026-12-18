export interface Rec {
  id: number; fingerprint: string; rule_code: string; rule_name: string; category: string; severity: "Low" | "Medium" | "High" | "Critical";
  status: "Open" | "Acknowledged" | "Actioned" | "Dismissed" | "Resolved"; entity: { type: string; id: number | null; label: string };
  project_id: number | null; team_id: number | null; issue: string; evidence: string[];
  kpi: { name: string; value: number | null; unit: string; formula: string } | null;
  records: { type: string; id: number; label: string; demo: boolean }[]; thresholds: Record<string, unknown>; data_note: string | null;
  implication: string; suggested_action: string; detected_at: string; last_seen_at: string | null; resolved_at: string | null;
  review: { by: string | null; at: string | null; note: string | null }; is_demo: boolean;
}
export interface Scan { id: number; run_at: string; run_by: string | null; created: number; updated: number; resolved: number; total_open: number;
  params: Record<string, number>; skipped: string[] }
export interface DecisionList { items: Rec[]; summary: { total: number; by_severity: Record<string, number>; by_status: Record<string, number>; by_category: Record<string, number> }; last_scan: Scan | null }
export interface RulesInfo { rules: { code: string; name: string; category: string; when: string; severity: string; thresholds: string[] }[]; defaults: Record<string, number>; principles: string[] }
export const SEVERITIES = ["Critical", "High", "Medium", "Low"] as const;
export const THRESHOLD_LABELS: Record<string, string> = {
  blocked_days: "Blocked after (days)", handoff_hours: "Delayed handoff (hours)", overdue_min_days: "Overdue by at least (days)", overload_pct: "Over capacity above (%)",
  underutilised_pct: "Under-utilised below (%)", weeks: "Planning window (weeks)", progress_gap_pts: "Progress lag (points)", overdue_share_pct: "Overdue task share (%)",
  milestone_overdue_days: "Milestone overdue (days)", min_project_tasks: "Min. tasks to assess progress", rework_reason_share_pct: "Dominant rework reason (%)",
};
