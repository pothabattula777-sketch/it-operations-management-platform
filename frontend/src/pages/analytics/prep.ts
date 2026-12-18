// Chart data preparation. Rule: a missing value stays null (a gap in the chart), it is never turned into 0.
import { EffortPoint, Trend } from "./types";

export interface TrendRow { period: string; partial: boolean; created: number; completed: number; on_time: number | null; on_time_n: number; on_time_low: boolean;
  cycle: number | null; cycle_n: number; cycle_low: boolean; wait: number | null; wait_n: number; wait_low: boolean; rework: number; rework_rate: number | null;
  rework_rate_n: number; rework_rate_low: boolean; backlog: number | null; overdue: number | null; blocked: number | null; has_records: boolean }

export const trendRows = (t: Trend[]): TrendRow[] => t.map((x) => ({
  period: x.period, partial: x.partial, created: x.created, completed: x.completed,
  on_time: x.on_time.value, on_time_n: x.on_time.n, on_time_low: x.on_time.low_sample,
  cycle: x.cycle_days.value, cycle_n: x.cycle_days.n, cycle_low: x.cycle_days.low_sample,
  wait: x.wait_hours.value, wait_n: x.wait_hours.n, wait_low: x.wait_hours.low_sample,
  rework: x.rework_records, rework_rate: x.rework_rate.value, rework_rate_n: x.rework_rate.n, rework_rate_low: x.rework_rate.low_sample,
  backlog: x.backlog, overdue: x.overdue, blocked: x.blocked, has_records: x.has_records,
}));

export const effortRows = (p: EffortPoint[]) => p.map((x) => ({ week: x.week_start, capacity: x.capacity_hours, logged: x.logged_hours, util: x.utilisation_pct, has: x.has_capacity_data,
  people: `${x.employees_with_capacity} of ${x.employees_in_scope}` }));

export const hasAny = (rows: object[], keys: string[]) => rows.some((r) => keys.some((k) => { const v = (r as Record<string, unknown>)[k]; return v !== null && v !== undefined; }));
export const cell = (v: number | null | undefined, unit = "") => (v === null || v === undefined ? "missing" : `${v}${unit}`);
