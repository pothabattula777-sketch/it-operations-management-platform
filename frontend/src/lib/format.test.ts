import { describe, expect, it } from "vitest";
import { buildQuery, numText, pctText, statText, statValue } from "./format";

const s = (n: number, mean: number | null, median: number | null) => ({ n, sufficient: n >= 3, mean: n >= 3 ? mean : null, median: n >= 3 ? median : null, min: null, max: null });

describe("process display rules", () => {
  it("shows a recorded zero as a real value, not as missing", () => {
    expect(statText(s(3, 0, 0))).toBe("0 h");
    expect(numText(0, "h")).toBe("0 h");
    expect(pctText(0)).toBe("0%");
    expect(pctText(66.4)).toBe("66.4%");
    expect(pctText(null)).toBe("n/a");
  });
  it("distinguishes no data, insufficient data and a value", () => {
    expect(statText(s(0, null, null))).toBe("no data");
    expect(statText(s(2, 9, 9))).toBe("n=2: insufficient");
    expect(statText(s(5, 12.5, 10), "mean")).toBe("12.5 h");
    expect(statText(s(5, 12.5, 10), "median")).toBe("10 h");
  });
  it("never charts an insufficient statistic", () => {
    expect(statValue(s(2, 9, 9), "mean")).toBeNull();
    expect(statValue(s(3, 0, 0), "median")).toBe(0);
  });
  it("treats missing numbers as n/a", () => {
    expect(numText(null)).toBe("n/a");
    expect(numText(undefined, "h")).toBe("n/a");
  });
  it("builds a query string from non-empty filters only", () => {
    expect(buildQuery({ project_id: "1", team_id: "", date_from: "2026-01-01" })).toBe("?project_id=1&date_from=2026-01-01");
    expect(buildQuery({ a: "", b: "" })).toBe("");
  });
});
