import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import ProcessAnalysis from "./ProcessAnalysis";
import * as F from "./process/processFixtures";

// jsdom has no layout, so give charts a fixed size and let them really render.
vi.mock("recharts", async (orig) => {
  const mod = await orig<typeof import("recharts")>();
  return { ...mod, ResponsiveContainer: ({ children }: { children: React.ReactElement }) => React.cloneElement(children, { width: 640, height: 300 } as object) };
});

const base = (over: Record<string, unknown> = {}): Handler => (m, p) => {
  const name = p.split("?")[0].replace("/process/", "");
  if (m !== "GET" || !p.startsWith("/process/")) return undefined;
  if (over[name] !== undefined) return over[name] as { status?: number; json?: unknown };
  const data: Record<string, unknown> = { filters: F.options, overview: F.overview, durations: F.durations, bottlenecks: F.bottlenecks, rework: F.rework, flow: F.flow, framework: F.framework };
  return { json: data[name] };
};
const show = async (role = "opsmanager", over: Record<string, unknown> = {}) => {
  const calls = mount(role, <ProcessAnalysis />, base(over), "/process");
  await screen.findByText("Fix tax engine");
  await screen.findByText("Rework analysis");
  await screen.findByLabelText("Stage Testing");
  await screen.findByLabelText("Lean Waiting");
  return calls;
};
const section = (title: string) => within(screen.getByText(title).closest("section") as HTMLElement);
const gets = (calls: { method: string; path: string }[], name: string) => calls.filter((c) => c.method === "GET" && c.path.startsWith(`/process/${name}`));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Process Analysis page", () => {
  it("renders every section from the API, with the demonstration-data label", async () => {
    await show();
    for (const t of ["Process overview", "Waiting time, active time and cycle time", "Bottleneck identification", "Rework analysis", "Task movement across stages", "Lean and DMAIC view"])
      expect(screen.getByText(t)).toBeTruthy();
    expect(screen.getByText(/Demonstration data/)).toBeTruthy();
    expect(screen.getByText(/50 task\(s\) in scope: 50 demonstration \+ 0 user-entered/)).toBeTruthy();
    const ov = section("Process overview");
    expect(ov.getByText("Not started").nextSibling?.textContent).toBe("13");
    expect(ov.getAllByText("Testing").length).toBeGreaterThan(0);
    expect(ov.getByText("19 days")).toBeTruthy();                       // blocked duration
    expect(ov.getByText("Over threshold")).toBeTruthy();
    expect(ov.getByText("unknown (no timestamp)")).toBeTruthy();        // missing blocked_since is not shown as a number
  });

  it("charts really render (stage distribution, waiting vs active, ranking, Pareto, rework by stage)", async () => {
    await show();
    for (const label of ["Stage distribution chart", "Waiting versus active time chart", "Bottleneck ranking chart", "Rework Pareto chart", "Rework by stage chart"])
      expect(screen.getByLabelText(label).querySelector("svg"), label).toBeTruthy();
    expect(screen.getByLabelText("Rework Pareto chart").querySelectorAll(".recharts-bar-rectangle").length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Bottleneck ranking chart").querySelectorAll(".recharts-bar-rectangle").length).toBeGreaterThan(0);
  });

  it("separates missing timestamps from zero-length and insufficient data", async () => {
    await show();
    const t = section("Waiting time, active time and cycle time");
    const row = (name: string) => t.getAllByText(name).map((e) => e.closest("tr")).find(Boolean) as HTMLElement;
    const ra = within(row("Requirement Analysis"));
    expect(ra.getByText("0 h", { selector: "td" })).toBeTruthy();       // a recorded zero is a value
    expect(ra.getByText("2 missing")).toBeTruthy();                      // missing timestamps are counted separately
    expect(within(row("Development")).getAllByText("n=2: insufficient").length).toBeGreaterThan(0);
    expect(within(row("Development")).getByText("no data")).toBeTruthy(); // active time: no logs at all
    expect(within(row("Deployment")).getAllByText("no data").length).toBeGreaterThan(2);
    expect(within(row("Testing")).getByText("96.5 h")).toBeTruthy();
    const dq = screen.getByLabelText("Data quality").textContent!;
    expect(dq).toContain("2 with no recorded work start (excluded, not treated as zero)");
    expect(dq).toContain("3 recorded zero-length wait(s) (included as real values)");
    expect(dq).toContain("7.5 h of work logs could not be matched");
    expect(t.getByText("15 days")).toBeTruthy();                         // median cycle time
    expect(t.getByText("66.4%")).toBeTruthy();                           // waiting share of cycle
  });

  it("switching to Average changes the statistics shown", async () => {
    await show();
    const t = section("Waiting time, active time and cycle time");
    expect(t.getAllByText("96.5 h").length).toBeGreaterThan(0);
    fireEvent.change(t.getByLabelText("Statistic"), { target: { value: "mean" } });
    expect(t.getAllByText("100.2 h").length).toBeGreaterThan(0);
    expect(t.queryAllByText("96.5 h").length).toBe(0);
  });

  it("explains why a stage is flagged and why others are not", async () => {
    await show();
    const testing = within(screen.getByLabelText("Stage Testing"));
    expect(testing.getByText("Flagged")).toBeTruthy();
    expect(testing.getByText(/4\.8x the all-stage median of 20 h \(n=28 completed visits\)/)).toBeTruthy();
    expect(testing.getByText(/blocked longer than 5 days \(longest 19 days\)/)).toBeTruthy();
    expect(testing.getByText(/Oldest queued: 117 h/)).toBeTruthy();
    const dev = within(screen.getByLabelText("Stage Development"));
    expect(dev.getByText("No threshold crossed")).toBeTruthy();
    expect(dev.getByText(/only 2 completed visit/)).toBeTruthy();
    const b = section("Bottleneck identification");
    expect(b.getByText(/transparent heuristic, not a statistical test/)).toBeTruthy();
    expect(b.getByText(/Weights: Waiting time 0\.3/)).toBeTruthy();
    expect(b.getByText("130.5 h")).toBeTruthy();                         // delayed handoff wait
    const order = b.getAllByText(/^#\d (Testing|Development|Requirement Analysis)$/).map((e) => e.textContent);
    expect(order.slice(-3)).toEqual(["#1 Testing", "#2 Development", "#3 Requirement Analysis"]);
  });

  it("shows the Pareto when supported and a clear message when the data cannot support one", async () => {
    await show();
    const r = section("Rework analysis");
    expect(r.getAllByText("Vital few").length).toBe(2);
    expect(r.getByText("27.3%")).toBeTruthy();
    expect(r.getByText(/6 of 22 completed tasks/)).toBeTruthy();
    cleanup();
    const weak = { ...F.rework, pareto: { supported: false, unsupported_reason: "Not enough data for a Pareto chart: 3 rework record(s) in 1 category (need at least 5 records in 2 or more categories).", cutoff_pct: 80, rows: [] } };
    await show("pm", { rework: { json: weak } });
    const msg = screen.getByText(/Not enough data for a Pareto chart: 3 rework record/);
    expect(msg.getAttribute("role")).toBe("status");                    // announced to assistive technology
    expect(screen.queryByLabelText("Rework Pareto chart")).toBeNull();
    expect(screen.queryByText("Vital few")).toBeNull();
  });

  it("task movement shows forward and rework links with counts", async () => {
    await show();
    const svg = screen.getByLabelText("Task movement across workflow stages");
    expect(within(svg).getByLabelText("Testing to Development rework: 7")).toBeTruthy();
    expect(within(svg).getByLabelText("Development to Testing forward: 28")).toBeTruthy();
    expect(within(svg).getByText("Testing")).toBeTruthy();
    const f = section("Task movement across stages");
    expect(f.getByText(/37 task\(s\) started, 22 completed/)).toBeTruthy();
    expect(f.getAllByText("rework").length).toBe(2);
  });

  it("applies filters to every section's request and can clear them", async () => {
    const calls = await show();
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "2" } });
    await waitFor(() => expect(gets(calls, "framework").some((c) => c.path.includes("project_id=2"))).toBe(true));
    for (const n of ["overview", "durations", "bottlenecks", "rework", "flow", "framework"]) expect(gets(calls, n).some((c) => c.path.includes("project_id=2")), n).toBe(true);
    fireEvent.change(screen.getByLabelText("Team"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Employee"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-03-01" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-03-31" } });
    fireEvent.change(screen.getByLabelText("Blocked after (days)"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Delayed handoff (h)"), { target: { value: "24" } });
    await waitFor(() => expect(gets(calls, "bottlenecks").some((c) => c.path.includes("handoff_hours=24"))).toBe(true));
    const last = gets(calls, "bottlenecks").pop()!.path;
    for (const part of ["project_id=2", "team_id=3", "employee_id=10", "date_from=2026-03-01", "date_to=2026-03-31", "blocked_days=3", "handoff_hours=24"]) expect(last).toContain(part);
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(gets(calls, "overview").pop()!.path).toBe("/process/overview"));
  });

  it("changing the team clears a now-mismatched employee and narrows the employee list", async () => {
    await show();
    fireEvent.change(screen.getByLabelText("Employee"), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText("Team"), { target: { value: "3" } });
    expect((screen.getByLabelText("Employee") as HTMLSelectElement).value).toBe("");
    const names = within(screen.getByLabelText("Employee")).getAllByRole("option").map((o) => o.textContent);
    expect(names).toEqual(["All employees", "Vikram Singh"]);
  });

  it("rejects an inverted date range without querying", async () => {
    const calls = await show();
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-05-10" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-05-01" } });
    expect((await screen.findByRole("alert")).textContent).toContain("From date must be on or before the To date");
    expect(screen.queryByText("Process overview")).toBeNull();
    expect(calls.some((c) => c.path.includes("date_from=2026-05-10") && c.path.includes("date_to=2026-05-01"))).toBe(false);
  });

  it("Lean waste indicators and the DMAIC phases are shown, without claiming validated improvement", async () => {
    await show();
    for (const w of ["Waiting", "Unnecessary handoffs", "Rework", "Process delays", "Work accumulation"]) expect(screen.getByLabelText(`Lean ${w}`)).toBeTruthy();
    expect(within(screen.getByLabelText("Lean Process delays")).getByText("no signal")).toBeTruthy();
    expect(within(screen.getByLabelText("Lean Work accumulation")).getByText("insufficient data")).toBeTruthy();
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabs).toEqual(["Define", "Measure", "Analyse", "Improve", "Control"]);
    expect(within(screen.getByRole("tabpanel")).getByText(/Task delivery workflow: Requirement Analysis/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Measure" }));
    expect(within(screen.getByRole("tabpanel")).getByText("completed_at - started_at")).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Analyse" }));
    const an = within(screen.getByRole("tabpanel"));
    expect(an.getByText(/Highest-ranked flagged stage: Testing/)).toBeTruthy();
    expect(an.getByText(/Planned utilisation counts only tasks OWNED/)).toBeTruthy();       // caveat travels with the evidence
    expect(an.getByText(/hypotheses to verify/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Improve" }));
    const imp = within(screen.getByRole("tabpanel"));
    expect(imp.getByText("Hypothesis: not implemented, not measured, not validated")).toBeTruthy();
    expect(imp.getByText(/No improvement has been implemented, measured or validated/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Control" }));
    expect(within(screen.getByRole("tabpanel")).getByText(/Only a baseline is established/)).toBeTruthy();
    expect(screen.getByText(/No Six Sigma improvement is claimed/)).toBeTruthy();
  });

  it.each(["admin", "pm", "teamlead", "opsmanager"])("%s can view the page and it offers no write actions", async (role) => {
    await show(role);
    for (const name of [/^Edit/, /^Delete/, /^Archive/, /^New /, /^Add /, /^Restore/, /^Save/]) expect(screen.queryByRole("button", { name })).toBeNull();
    expect(screen.getByText(/This page is read-only/)).toBeTruthy();
  });

  it("a failing endpoint shows an error in its own section while the rest still render", async () => {
    mount("pm", <ProcessAnalysis />, base({ bottlenecks: { status: 500, json: { detail: "calculation failed" } } }), "/process");
    expect(await screen.findByText(/Bottleneck identification: calculation failed/)).toBeTruthy();
    expect(await screen.findByText("Fix tax engine")).toBeTruthy();
    expect(await screen.findByText("Rework analysis")).toBeTruthy();
  });

  it("handles an empty scope gracefully", async () => {
    const empty = { ...F.overview, tasks_in_scope: 0, blocked_tasks: [], totals: { not_started: 0, waiting: 0, in_progress: 0, blocked: 0, completed: 0, untracked: 0 } };
    mount("pm", <ProcessAnalysis />, base({ overview: { json: empty }, flow: { json: { ...F.flow, links: [], started_tasks: 0, completed_tasks: 0 } } }), "/process");
    expect(await screen.findByText("No blocked tasks in scope.")).toBeTruthy();
    expect(await screen.findByText("No stage-to-stage movement recorded in this scope.")).toBeTruthy();
  });
});
