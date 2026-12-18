import { describe, expect, it } from "vitest";
import { analytics } from "../fixtures4";
import { cell, effortRows, hasAny, trendRows } from "./prep";

describe("analytics chart data", () => {
  it("keeps missing values null and real zeros as zeros", () => {
    const rows = trendRows(analytics.trends);
    expect(rows[0].on_time).toBeNull();                      // no completed tasks: a gap, not 0%
    expect(rows[0].completed).toBe(0);                       // zero completions really happened
    expect(rows[0].cycle).toBeNull();
    expect(rows[1].on_time).toBe(50);
  });
  it("carries the sample size and the low-sample flag for every metric", () => {
    const r = trendRows(analytics.trends)[1];
    expect([r.on_time_n, r.on_time_low, r.cycle_n, r.cycle_low, r.wait_n, r.wait_low, r.rework_rate_n, r.rework_rate_low]).toEqual([2, true, 2, true, 1, true, 2, true]);
    expect(trendRows(analytics.trends)[2].on_time_low).toBe(false);
  });
  it("capacity weeks without records have null capacity and utilisation", () => {
    const e = effortRows(analytics.capacity.effort_vs_capacity.points);
    expect(e[0]).toMatchObject({ capacity: 70, util: 22.9, has: true, people: "2 of 2" });
    expect(e[1]).toMatchObject({ capacity: null, util: null, has: false, logged: 0 });
  });
  it("hasAny and cell treat null as missing but 0 as data", () => {
    expect(hasAny([{ a: null }, { a: undefined }], ["a"])).toBe(false);
    expect(hasAny([{ a: null }, { a: 0 }], ["a"])).toBe(true);
    expect(cell(null)).toBe("missing"); expect(cell(0)).toBe("0"); expect(cell(0, "%")).toBe("0%");
  });
});
