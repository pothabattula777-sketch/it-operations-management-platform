import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import AnalyticsPage from "./Analytics";
import { analytics } from "./fixtures4";
import { options } from "./process/processFixtures";

vi.mock("recharts", async (orig) => {
  const mod = await orig<typeof import("recharts")>();
  return { ...mod, ResponsiveContainer: ({ children }: { children: React.ReactElement }) => React.cloneElement(children, { width: 640, height: 300 } as object) };
});

const api = (data: unknown = analytics, over: Handler = () => undefined): Handler => (m, p, b) => {
  const r = over(m, p, b); if (r) return r;
  if (p.startsWith("/process/filters")) return { json: options };
  if (p.startsWith("/analytics")) return { json: data };
};
const open = async (role = "opsmanager", data: unknown = analytics, over?: Handler, url = "/analytics") => {
  const calls = mount(role, <AnalyticsPage />, api(data, over), url);
  await screen.findByLabelText("Tasks completed");
  return calls;
};
const gets = (calls: { method: string; path: string }[]) => calls.filter((c) => c.method === "GET" && c.path.startsWith("/analytics"));
const card = (name: string) => within(screen.getByLabelText(name));
const table = (chartLabel: string) => within((screen.getByLabelText(chartLabel).closest("section") as HTMLElement).querySelector("details") as HTMLElement);

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Analytics page", () => {
  it("shows KPI cards with their basis, sample size and notes; missing values are n/a, never 0", async () => {
    await open();
    const ot = card("On-time completion rate");
    expect(ot.getByText("66.7%")).toBeTruthy(); expect(ot.getByText("2 of 3")).toBeTruthy(); expect(ot.getByText(/lack a due date or completion time/)).toBeTruthy();
    const cy = card("Median cycle time");
    expect(cy.getByText("n/a")).toBeTruthy(); expect(cy.getByText(/Insufficient data: 2 observation/)).toBeTruthy(); expect(cy.queryByText("0")).toBeNull();
    expect(card("Backlog (open tasks)").getByText("as of 2026-03-31 (current)")).toBeTruthy();
    expect(card("Tasks completed").getByText(/in period 2026-01-10 to 2026-03-31/)).toBeTruthy();
    expect(screen.getByLabelText("Overdue tasks").getAttribute("title")).toContain("Formula: Overdue tasks formula");
    expect(card("Planned capacity utilisation").getByText(/Planned load is not productivity/)).toBeTruthy();
  });

  it("labels demonstration data and lists coverage limitations", async () => {
    await open();
    expect(screen.getByText(/Demonstration data/)).toBeTruthy();
    expect(screen.getByText(/7 demonstration \+ 1 user-entered task\(s\) in scope/)).toBeTruthy();
    expect(screen.getByText("Data coverage and limitations")).toBeTruthy();
    expect(screen.getByText(/Periods before it are shown as missing, not zero/)).toBeTruthy();
  });

  it("renders every chart for real, with hollow markers for low-sample points", async () => {
    await open();
    for (const l of ["Task completion trend chart", "Backlog trend chart", "Cycle and waiting time chart", "Rework trend chart", "Project progress trend chart", "Logged effort chart", "Planned utilisation chart", "Workload distribution chart"])
      expect(screen.getByLabelText(l).querySelector("svg"), l).toBeTruthy();
    expect(document.querySelectorAll('circle[fill="#fff"]').length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Task completion trend chart").querySelectorAll(".recharts-bar-rectangle").length).toBeGreaterThan(0);
  });

  it("data tables spell out missing versus zero and low samples", async () => {
    const missing = { ...analytics, trends: [{ ...analytics.trends[0], has_records: false, created: 0, backlog: null, overdue: null, blocked: null }, ...analytics.trends.slice(1)] };
    await open("pm", missing);
    const bl = table("Backlog trend chart");
    const row = bl.getByText("2026-01").closest("tr") as HTMLElement;
    expect(within(row).getAllByText("missing").length).toBe(3);                          // before the first record: unknown
    const comp = table("Task completion trend chart");
    const row2 = comp.getByText("2026-01").closest("tr") as HTMLElement;
    expect(within(row2).getAllByText("0").length).toBeGreaterThan(0);                    // created 0 / completed 0 are real zeros
    expect(within(row2).getByText("missing")).toBeTruthy();                              // on-time rate with no completions
    expect(comp.getByText(/50%.*low sample|50% \(low sample\)/)).toBeTruthy();
    expect(comp.getByText("2026-03 (partial)")).toBeTruthy();
    const eff = table("Logged effort chart");
    expect(within(eff.getByText("2026-03-16").closest("tr") as HTMLElement).getAllByText("missing").length).toBe(2);   // week without capacity records
  });

  it("shows clear empty states instead of empty charts", async () => {
    const quiet = { ...analytics, trends: analytics.trends.map((t) => ({ ...t, created: 0, completed: 0, rework_records: 0, rework_rate: { value: null, n: 0, low_sample: false } })), project_trends: [] };
    await open("pm", quiet);
    expect(screen.getByText("No tasks were created or completed in this period.")).toBeTruthy();
    expect(screen.getByText("No rework recorded in this period.")).toBeTruthy();
    expect(screen.getByText("No projects with tasks in scope.", { selector: "p[role=status]" })).toBeTruthy();
    expect(screen.queryByLabelText("Task completion trend chart")).toBeNull();
  });

  it("project and team comparison tables flag low samples and unknowns", async () => {
    await open();
    const teams = within(screen.getByText("Team comparison (by task owner's team)").closest("section") as HTMLElement);
    const alpha = within(teams.getByText("Alpha").closest("tr") as HTMLElement);
    expect(alpha.getByText("50% *")).toBeTruthy(); expect(alpha.getByText("20")).toBeTruthy();
    const un = within(teams.getByText("Unassigned (no owner)").closest("tr") as HTMLElement);
    expect(un.getAllByText("n/a").length).toBeGreaterThan(2);
    const proj = within(screen.getByText("Project comparison").closest("section") as HTMLElement);
    expect(proj.getByRole("link", { name: "P1" }).getAttribute("href")).toBe("/projects/1");
    expect(proj.getByText(/fewer than 3 observations/)).toBeTruthy();
  });

  it("sends every filter to the API and can clear them", async () => {
    const calls = await open();
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "2" } });
    await waitFor(() => expect(gets(calls).some((c) => c.path.includes("project_id=2"))).toBe(true));
    fireEvent.change(screen.getByLabelText("Team"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Employee"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-02-01" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-03-01" } });
    fireEvent.change(screen.getByLabelText("Group by"), { target: { value: "month" } });
    await waitFor(() => expect(gets(calls).some((c) => c.path.includes("granularity=month") && c.path.includes("date_to=2026-03-01"))).toBe(true));
    const last = gets(calls).pop()!.path;
    for (const p of ["project_id=2", "team_id=3", "employee_id=10", "date_from=2026-02-01", "date_to=2026-03-01", "granularity=month"]) expect(last).toContain(p);
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    await waitFor(() => expect(gets(calls).pop()!.path).toBe("/analytics"));
  });

  it("quick ranges set a date window and an inverted range is rejected without a request", async () => {
    const calls = await open();
    fireEvent.click(screen.getByRole("button", { name: "Last 30 days" }));
    await waitFor(() => expect(gets(calls).pop()!.path).toMatch(/date_from=\d{4}-\d{2}-\d{2}&date_to=\d{4}-\d{2}-\d{2}/));
    fireEvent.click(screen.getByRole("button", { name: "All time" }));
    await waitFor(() => expect(gets(calls).pop()!.path).toBe("/analytics"));
    const n = gets(calls).length;
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-05-10" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-05-01" } });
    expect((await screen.findByRole("alert")).textContent).toContain("From date must be on or before the To date");
    expect(gets(calls).some((c) => c.path.includes("date_to=2026-05-01"))).toBe(false);      // the inverted pair is never sent
    expect(gets(calls).length).toBe(n + 1);                                                   // only the valid From-date-alone request went out
    expect(screen.queryByLabelText("Tasks completed")).toBeNull();
  });

  it("starts from filters in the URL", async () => {
    const calls = await open("pm", analytics, undefined, "/analytics?project_id=1&granularity=month");
    expect(gets(calls)[0].path).toBe("/analytics?project_id=1&granularity=month");
    expect((screen.getByLabelText("Group by") as HTMLSelectElement).value).toBe("month");
  });

  it("shows the server's message when the request fails", async () => {
    mount("pm", <AnalyticsPage />, api(analytics, (m, p) => (p.startsWith("/analytics") ? { status: 422, json: { detail: "The date range gives more than 104 weekly periods. Shorten the range or use monthly." } } : undefined)), "/analytics");
    expect(await screen.findByText(/more than 104 weekly periods/)).toBeTruthy();
  });

  it.each(["admin", "pm", "teamlead", "opsmanager"])("%s can view it and it offers no write actions", async (role) => {
    await open(role);
    for (const n of [/^Edit/, /^Delete/, /^Archive/, /^New /, /^Add /, /^Save/, /^Export/]) expect(screen.queryByRole("button", { name: n })).toBeNull();
  });
});
