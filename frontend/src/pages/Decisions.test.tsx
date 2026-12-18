import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import DecisionsPage from "./Decisions";
import { decisionList, rec, rules } from "./fixtures4";
import { options } from "./process/processFixtures";

const api = (list = decisionList(), over: Handler = () => undefined): Handler => (m, p, b) => {
  const r = over(m, p, b); if (r) return r;
  if (p.startsWith("/process/filters")) return { json: options };
  if (p === "/decisions/rules") return { json: rules };
  if (m === "GET" && p.startsWith("/decisions")) {
    const sev = new URLSearchParams(p.split("?")[1] ?? "").get("severity");
    return { json: sev ? { ...list, items: list.items.filter((i) => i.severity === sev) } : list };
  }
  if (m === "POST" && p === "/decisions/scan") return { json: { created: 1, updated: 2, reopened: 0, resolved: 1, total_found: 3 } };
  if (m === "POST" && p.endsWith("/review")) return { json: {} };
};
const open = async (role = "pm", list = decisionList(), over?: Handler) => {
  const calls = mount(role, <DecisionsPage />, api(list, over), "/decisions");
  await screen.findByLabelText("Recommendation 1").catch(() => screen.findByText(/analysis/i));
  return calls;
};
const post = (calls: { method: string; path: string; body?: unknown }[], suffix: string) => calls.filter((c) => c.method === "POST" && c.path.endsWith(suffix));
const dlg = () => within(screen.getByRole("dialog"));

afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Decision Support page", () => {
  it("every recommendation shows issue, evidence with KPI, why it matters, action, severity, related item and dates", async () => {
    await open();
    const c = within(screen.getByLabelText("Recommendation 1"));
    expect(c.getByText("Critical")).toBeTruthy();
    expect(c.getByText("Task #28 has been blocked for 12.5 days")).toBeTruthy();
    expect(c.getByText(/Blocked since 2026-11-08; 12.5 days against a threshold of 5/)).toBeTruthy();
    expect(c.getByText(/KPI: Days blocked/)).toBeTruthy(); expect(c.getByText(/now - latest status change to Blocked/)).toBeTruthy();
    expect(c.getByText("Why it matters")).toBeTruthy(); expect(c.getByText(/project schedule keeps moving/)).toBeTruthy();
    expect(c.getByText(/Suggested action \(for human review\)/)).toBeTruthy(); expect(c.getByText(/Identify what is blocking the task/)).toBeTruthy();
    expect(c.getByText(/Detected 2026-11-20/)).toBeTruthy(); expect(c.getByText("Demo")).toBeTruthy();
    expect(c.getAllByRole("link", { name: "#28 Access control model" })[0].getAttribute("href")).toBe("/tasks/28");
    expect(c.getByRole("link", { name: "PRJ-003 Data Warehouse" }).getAttribute("href")).toBe("/projects/3");
    expect(within(screen.getByLabelText("Recommendation 3")).getByRole("link", { name: "PRJ-004 Mobile App" }).getAttribute("href")).toBe("/projects/4");
    expect(within(screen.getByLabelText("Recommendation 2")).getByRole("link", { name: "Testing" }).getAttribute("href")).toBe("/process");
    expect(within(screen.getByLabelText("Recommendation 2")).getByText(/Reviewed by Aditya Verma on 2026-11-20: "Looking into it"/)).toBeTruthy();
  });

  it("states that it is advisory, rule-based and changes nothing automatically", async () => {
    await open();
    expect(screen.getByRole("note").textContent).toContain("Nothing is changed automatically");
    expect(screen.getByRole("note").textContent).toContain("no machine learning");
    expect(screen.getByText(/Rule catalogue \(1 rules\)/)).toBeTruthy();
    expect(screen.getAllByText(/no machine learning or prediction/).length).toBeGreaterThan(0);
  });

  it("summarises by severity and filters when a severity is clicked", async () => {
    const calls = await open();
    const sum = within(screen.getByLabelText("Severity summary"));
    expect(sum.getByRole("button", { name: /Critical\s*1/ })).toBeTruthy(); expect(sum.getByRole("button", { name: /Low\s*0/ })).toBeTruthy();
    fireEvent.click(sum.getByRole("button", { name: /Critical/ }));
    await waitFor(() => expect(calls.some((c) => c.path.includes("severity=Critical"))).toBe(true));
    await waitFor(() => expect(screen.queryByLabelText("Recommendation 3")).toBeNull());
    expect(screen.getByLabelText("Recommendation 1")).toBeTruthy();
  });

  it("filters are sent to the API", async () => {
    const calls = await open();
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "Dismissed" } });
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "Blocked tasks" } });
    fireEvent.change(screen.getByLabelText("Project"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Team"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Search recommendations"), { target: { value: "access" } });
    fireEvent.click(screen.getByLabelText("Include resolved"));
    await waitFor(() => expect(calls.filter((c) => c.method === "GET").pop()!.path).toContain("include_resolved=true"));
    const last = calls.filter((c) => c.method === "GET" && c.path.startsWith("/decisions?")).pop()!.path;
    for (const p of ["status=Dismissed", "category=Blocked+tasks", "project_id=2", "team_id=3", "q=access"]) expect(last).toContain(p);
  });

  it("reviewers get Run analysis and review buttons; Team Leads can read but not act", async () => {
    for (const role of ["pm", "admin", "opsmanager"]) {
      await open(role);
      expect(screen.getByRole("button", { name: "Run analysis" })).toBeTruthy();
      expect(screen.getByRole("button", { name: "Acknowledge 1" })).toBeTruthy(); expect(screen.getByRole("button", { name: "Dismiss 1" })).toBeTruthy();
      cleanup();
    }
    await open("teamlead");
    expect(screen.getByLabelText("Recommendation 1")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Run analysis" })).toBeNull(); expect(screen.queryByRole("button", { name: /Acknowledge|Dismiss|Mark actioned/ })).toBeNull();
    expect(screen.getByText(/Running the analysis needs the Administrator, Project Manager or Operations Manager role/)).toBeTruthy();
  });

  it("acknowledging asks for an optional note and POSTs the decision", async () => {
    const calls = await open();
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge 1" }));
    await screen.findByRole("dialog");
    expect(dlg().getByLabelText("Note (optional)")).toBeTruthy();
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(post(calls, "/1/review").length).toBe(1));
    expect(post(calls, "/1/review")[0].body).toEqual({ status: "Acknowledged", note: null });
    await waitFor(() => expect(calls.filter((c) => c.method === "GET" && c.path === "/decisions").length).toBeGreaterThan(1));   // list refreshed
  });

  it("dismissing requires a reason before anything is sent", async () => {
    const calls = await open();
    fireEvent.click(screen.getByRole("button", { name: "Dismiss 1" }));
    await screen.findByRole("dialog");
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Reason for dismissing is required");
    expect(post(calls, "/review").length).toBe(0);
    fireEvent.change(dlg().getByLabelText(/Reason for dismissing/), { target: { value: "Customer agreed a later date" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(post(calls, "/1/review").length).toBe(1));
    expect(post(calls, "/1/review")[0].body).toEqual({ status: "Dismissed", note: "Customer agreed a later date" });
  });

  it("mark actioned and reopen send the right status; resolved items offer no actions", async () => {
    const list = decisionList([rec(), rec({ id: 2, status: "Dismissed", review: { by: "x", at: "2026-11-20T00:00:00", note: "n" } }), rec({ id: 3, status: "Resolved" })]);
    const calls = await open("pm", list);
    fireEvent.click(screen.getByRole("button", { name: "Mark actioned 1" })); await screen.findByRole("dialog");
    fireEvent.change(dlg().getByLabelText("Note (optional)"), { target: { value: "Reassigned" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(post(calls, "/1/review").length).toBe(1));
    expect(post(calls, "/1/review")[0].body).toEqual({ status: "Actioned", note: "Reassigned" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Reopen 2" })); await screen.findByRole("dialog");
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    await waitFor(() => expect(post(calls, "/2/review").length).toBe(1));
    expect(post(calls, "/2/review")[0].body).toEqual({ status: "Open", note: null });
    expect(screen.queryByRole("button", { name: /Acknowledge 3|Dismiss 3|Reopen 3|Mark actioned 3/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Acknowledge 2" })).toBeNull();           // dismissed: only Reopen is offered
  });

  it("shows the server's reason when a review is refused", async () => {
    await open("pm", decisionList(), (m, p) => (p.endsWith("/review") ? { status: 409, json: { detail: "This recommendation is resolved: the condition no longer holds." } } : undefined));
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge 1" })); await screen.findByRole("dialog");
    fireEvent.click(dlg().getByRole("button", { name: "Save review" }));
    expect((await screen.findByRole("alert")).textContent).toContain("condition no longer holds");
  });

  it("Run analysis posts default thresholds, reports the outcome and lists skipped checks", async () => {
    const calls = await open();
    expect(screen.getByLabelText("Last analysis").textContent).toContain("Aditya Verma");
    fireEvent.click(screen.getByText(/1 check\(s\) skipped/));
    expect(screen.getByText(/Quality Assurance not used as a capacity comparator/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await waitFor(() => expect(post(calls, "/decisions/scan").length).toBe(1));
    expect(post(calls, "/decisions/scan")[0].body).toEqual({});
    expect(await screen.findByText(/Analysis complete: 3 found \(1 new, 2 refreshed, 0 reopened, 1 resolved\)/)).toBeTruthy();
  });

  it("custom thresholds are sent; invalid ones are rejected before any request", async () => {
    const calls = await open();
    fireEvent.change(screen.getByLabelText("Blocked after (days)"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    await waitFor(() => expect(post(calls, "/decisions/scan").length).toBe(1));
    expect(post(calls, "/decisions/scan")[0].body).toEqual({ blocked_days: 3 });
    fireEvent.change(screen.getByLabelText("Blocked after (days)"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    expect((await screen.findAllByRole("alert"))[0].textContent).toContain("must be a number greater than 0");
    fireEvent.change(screen.getByLabelText("Blocked after (days)"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Under-utilised below (%)"), { target: { value: "120" } });
    fireEvent.click(screen.getByRole("button", { name: "Run analysis" }));
    expect((await screen.findAllByRole("alert"))[0].textContent).toContain("Under-utilised must be below");
    expect(post(calls, "/decisions/scan").length).toBe(1);
  });

  it("explains each empty state", async () => {
    mount("pm", <DecisionsPage />, api(decisionList([], false)), "/decisions");
    expect(await screen.findByText(/No analysis has been run yet. Use Run analysis/)).toBeTruthy();
    cleanup();
    mount("teamlead", <DecisionsPage />, api(decisionList([], false)), "/decisions");
    expect(await screen.findByText(/Ask an Administrator, Project Manager or Operations Manager to run it/)).toBeTruthy();
    cleanup();
    mount("pm", <DecisionsPage />, api(decisionList([], true)), "/decisions");
    expect(await screen.findByText(/found nothing that crosses the thresholds/)).toBeTruthy();
    cleanup();
    mount("pm", <DecisionsPage />, api(decisionList()), "/decisions?q=zzz");
    await screen.findByLabelText("Recommendation 1");
    cleanup();
    mount("pm", <DecisionsPage />, api(decisionList(), (m, p) => (m === "GET" && p.startsWith("/decisions?") ? { json: { ...decisionList([]), items: [] } } : undefined)), "/decisions?q=zzz");
    expect(await screen.findByText("No recommendations match these filters.")).toBeTruthy();
  });

  it("shows an error when the list cannot be loaded", async () => {
    mount("pm", <DecisionsPage />, api(decisionList(), (m, p) => (m === "GET" && p === "/decisions" ? { status: 500, json: { detail: "database unavailable" } } : undefined)), "/decisions");
    expect(await screen.findAllByText(/database unavailable/)).toBeTruthy();
  });
});
