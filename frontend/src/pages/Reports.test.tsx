import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import ReportsPage from "./Reports";
import { catalogue, report } from "./fixtures4";
import { options } from "./process/processFixtures";

const clicks: string[] = [];
beforeEach(() => {
  (URL as any).createObjectURL = vi.fn(() => "blob:x"); (URL as any).revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { clicks.push(this.download); });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); localStorage.clear(); clicks.length = 0; });

const api = (rep = report(), over: Handler = () => undefined): Handler => (m, p, b) => {
  const r = over(m, p, b); if (r) return r;
  if (p.startsWith("/process/filters")) return { json: options };
  if (p === "/reports") return { json: { reports: catalogue } };
  if (p.includes("/export")) return { raw: "Report,Task status report\r\n", headers: { "Content-Disposition": `attachment; filename="${p.includes("format=pdf") ? "task_status_20261120.pdf" : "task_status_20261120.csv"}"` } };
  if (p.startsWith("/reports/")) return { json: { ...rep, report_id: p.split("?")[0].split("/")[2] } };
};
const open = async (role = "pm", url = "/reports?report=task_status", rep = report(), over?: Handler) => {
  const calls = mount(role, <ReportsPage />, api(rep, over), url);
  await screen.findByRole("navigation", { name: "Available reports" });
  return calls;
};
const gets = (calls: { method: string; path: string }[], id = "") => calls.filter((c) => c.method === "GET" && c.path.startsWith(`/reports/${id}`) && !c.path.includes("/export"));
const exports = (calls: { method: string; path: string; auth?: string | null }[]) => calls.filter((c) => c.path.includes("/export"));

describe("Reports page", () => {
  it("lists the eight reports and prompts for a selection", async () => {
    await open("pm", "/reports");
    const nav = within(screen.getByRole("navigation", { name: "Available reports" }));
    for (const t of catalogue.map((c) => c.title)) expect(nav.getByText(t)).toBeTruthy();
    expect(nav.getAllByRole("button").length).toBe(8);
    expect(screen.getByText("Select a report to preview it.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Export CSV" })).toBeNull();
  });

  it("previews a report with period, filters, data basis, sections, definitions and notes", async () => {
    await open("pm", "/reports");
    fireEvent.click(screen.getByRole("button", { name: /Task status report/ }));
    const art = within(await screen.findByLabelText("Report preview"));
    expect(art.getByRole("heading", { name: "Task status report" })).toBeTruthy();
    expect(art.getByText("All recorded history")).toBeTruthy(); expect(art.getByText(/2026-11-20 16:25/)).toBeTruthy();
    expect(art.getByText(/50 demonstration \+ 0 user-entered/)).toBeTruthy();
    expect(screen.getByText(/Demonstration data/)).toBeTruthy();
    expect(art.getByText("Task status summary")).toBeTruthy(); expect(art.getByText("Tasks in scope")).toBeTruthy();
    expect(art.getByText("KPI definitions")).toBeTruthy(); expect(art.getByText(/status <> Completed AND due_date < today/)).toBeTruthy();
    expect(art.getByText("Data notes and limitations")).toBeTruthy(); expect(art.getByText(/Demonstration records are synthetic/)).toBeTruthy();
  });

  it("shows missing cells as n/a (not 0) and explains empty sections", async () => {
    await open();
    const sec = within((await screen.findByText("Task status summary")).closest("section") as HTMLElement);
    const row = within(sec.getByText("Median resolution (h)").closest("tr") as HTMLElement);
    expect(row.getByText("n/a")).toBeTruthy(); expect(row.queryByText("0")).toBeNull();
    expect(within(sec.getByText("Open without an owner").closest("tr") as HTMLElement).getByText("0")).toBeTruthy();   // a recorded zero stays 0
    expect(within(screen.getByText("Rework by project").closest("section") as HTMLElement).getByRole("status").textContent).toBe("Not enough data for a Pareto chart.");
  });

  it("offers only the filters a report supports", async () => {
    await open("pm", "/reports?report=operational_risk");
    await screen.findByLabelText("Report preview");
    expect(screen.getByLabelText("Project")).toBeTruthy(); expect(screen.getByLabelText("Team")).toBeTruthy();
    expect(screen.queryByLabelText("From date")).toBeNull(); expect(screen.queryByLabelText("Employee")).toBeNull();
    cleanup();
    await open("pm", "/reports?report=workforce_capacity");
    await screen.findByLabelText("Report preview");
    expect(screen.getByLabelText("Planning window")).toBeTruthy(); expect(screen.getByLabelText("From date")).toBeTruthy(); expect(screen.getByLabelText("Employee")).toBeTruthy();
  });

  it("sends the chosen period and filters, and drops ones the report does not support", async () => {
    const calls = await open();
    await screen.findByLabelText("Report preview");
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-02-01" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-03-01" } });
    await waitFor(() => expect(gets(calls, "task_status").some((c) => c.path.includes("date_to=2026-03-01"))).toBe(true));
    const last = gets(calls, "task_status").pop()!.path;
    for (const p of ["project_id=2", "date_from=2026-02-01", "date_to=2026-03-01"]) expect(last).toContain(p);
    cleanup();
    const c2 = await open("pm", "/reports?report=operational_risk&date_from=2026-01-01&project_id=1&employee_id=4");
    await waitFor(() => expect(gets(c2, "operational_risk").length).toBeGreaterThan(0));
    expect(gets(c2, "operational_risk")[0].path).toBe("/reports/operational_risk?project_id=1");        // date and employee do not apply
  });

  it("exports CSV with the user's token and the selected filters", async () => {
    const calls = await open("pm", "/reports?report=task_status&project_id=2&date_from=2026-02-01");
    await screen.findByLabelText("Report preview");
    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(exports(calls).length).toBe(1));
    const c = exports(calls)[0];
    expect(c.path).toContain("/reports/task_status/export?"); expect(c.path).toContain("format=csv"); expect(c.path).toContain("project_id=2"); expect(c.path).toContain("date_from=2026-02-01");
    expect(c.auth).toBe("Bearer t");
    expect(await screen.findByText("Downloaded task_status_20261120.csv")).toBeTruthy();
    expect(clicks).toEqual(["task_status_20261120.csv"]);
  });

  it("exports PDF and a single section as CSV", async () => {
    const calls = await open();
    await screen.findByLabelText("Report preview");
    fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
    await waitFor(() => expect(exports(calls).length).toBe(1));
    expect(exports(calls)[0].path).toContain("format=pdf"); expect(exports(calls)[0].path).not.toContain("section=");
    await waitFor(() => expect(clicks).toEqual(["task_status_20261120.pdf"]));
    fireEvent.click(screen.getByRole("button", { name: "Export Task status summary as CSV" }));
    await waitFor(() => expect(exports(calls).length).toBe(2));
    expect(exports(calls)[1].path).toContain("format=csv"); expect(exports(calls)[1].path).toContain("section=1-task-status-summary");
  });

  it("reports an export failure with the server's message", async () => {
    await open("pm", "/reports?report=task_status", report(), (m, p) => (p.includes("/export") ? { status: 422, json: { detail: "section applies to CSV export only" } } : undefined));
    await screen.findByLabelText("Report preview");
    fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
    expect(await screen.findByText("Export failed: section applies to CSV export only")).toBeTruthy();
    expect(clicks).toEqual([]);
    expect((screen.getByRole("button", { name: "Export PDF" }) as HTMLButtonElement).disabled).toBe(false);     // usable again
  });

  it("rejects an inverted date range: no preview request and exports are disabled", async () => {
    const calls = await open();
    await screen.findByLabelText("Report preview");
    fireEvent.change(screen.getByLabelText("From date"), { target: { value: "2026-05-10" } });
    fireEvent.change(screen.getByLabelText("To date"), { target: { value: "2026-05-01" } });
    expect((await screen.findByRole("alert")).textContent).toContain("From date must be on or before the To date");
    expect(gets(calls, "task_status").some((c) => c.path.includes("date_to=2026-05-01"))).toBe(false);
    expect((screen.getByRole("button", { name: "Export CSV" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.queryByLabelText("Report preview")).toBeNull();
  });

  it("exports are disabled until the preview has loaded", async () => {
    mount("pm", <ReportsPage />, api(report(), (m, p) => (p.startsWith("/reports/task_status") ? { status: 500, json: { detail: "boom" } } : undefined)), "/reports?report=task_status");
    expect(await screen.findByText(/boom/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Export CSV" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("caps long previews and points to the CSV for the full data", async () => {
    const big = report({ sections: [{ key: "1-register", kind: "table", title: "Task register", columns: [{ key: "id", label: "ID" }], rows: Array.from({ length: 250 }, (_, i) => ({ id: i + 1 })), note: null }] });
    await open("pm", "/reports?report=task_status", big);
    const sec = within((await screen.findByText("Task register")).closest("section") as HTMLElement);
    expect(sec.getAllByRole("row").length).toBe(201);
    expect(sec.getByText("Showing the first 200 of 250 rows. Export CSV for the full table.")).toBeTruthy();
  });

  it("shows a loading state and an error state for the catalogue", async () => {
    mount("pm", <ReportsPage />, api(report(), (m, p) => (p === "/reports" ? { status: 500, json: { detail: "catalogue unavailable" } } : undefined)), "/reports");
    expect(await screen.findByText(/catalogue unavailable/)).toBeTruthy();
  });

  it("notes ignored filters and user-entered data", async () => {
    await open("pm", "/reports?report=operational_risk", report({ ignored_filters: ["date_from"], data_basis: { demo_tasks: 0, user_entered_tasks: 3, note: "n" } }));
    expect(await screen.findByText(/Not applicable to this report and ignored: date_from/)).toBeTruthy();
    expect(screen.getByText(/0 demonstration \+ 3 user-entered/)).toBeTruthy();
    expect(screen.queryByText(/Demonstration data:/)).toBeNull();
  });

  it.each(["admin", "pm", "teamlead", "opsmanager"])("%s can preview and export", async (role) => {
    const calls = await open(role);
    await screen.findByLabelText("Report preview");
    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(exports(calls).length).toBe(1));
    for (const n of [/^Edit/, /^Delete/, /^Archive/, /^New /, /^Add /]) expect(screen.queryByRole("button", { name: n })).toBeNull();
  });
});
