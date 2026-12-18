// Display rules for process metrics. The key rule: "missing" (not recorded) is never shown as a number,
// and a recorded zero is shown as a real value ("0 h").
export interface Stat {
  n: number; sufficient: boolean; mean: number | null; median: number | null; min: number | null; max: number | null;
  zero_duration?: number; missing?: number;
}

export function statText(s: Stat, which: "mean" | "median" = "median", unit = "h"): string {
  if (s.n === 0) return "no data";
  if (!s.sufficient) return `n=${s.n}: insufficient`;
  const v = s[which];
  return v === null ? "no data" : `${v} ${unit}`;
}

export const statValue = (s: Stat, which: "mean" | "median"): number | null => (s.sufficient ? s[which] : null);
export const numText = (v: number | null | undefined, unit = ""): string => (v === null || v === undefined ? "n/a" : `${v}${unit ? " " + unit : ""}`);
export const pctText = (v: number | null | undefined): string => (v === null || v === undefined ? "n/a" : `${v}%`);

export function buildQuery(f: Record<string, string>): string {
  const q = new URLSearchParams();
  Object.entries(f).forEach(([k, v]) => v && q.set(k, v));
  const s = q.toString();
  return s ? `?${s}` : "";
}
