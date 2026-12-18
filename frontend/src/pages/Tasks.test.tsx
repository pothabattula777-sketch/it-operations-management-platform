import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import TasksPage from "./Tasks";

const EMPS = [6, 7].map((id) => ({ id, code: `E${id}`, name: id === 6 ? "Arjun Mehta" : "Divya Rao", designation: "Dev", team_id: 2, team: "Dev",
  skills: null, weekly_capacity_hours: 40, is_active: true, is_demo: true }));
const PROJECTS = [{ id: 1, code: "PRJ-001", name: "Alpha", status: "Active", priority: "High", is_archived: false }];
let tasks: any[];
const task = (o: object = {}) => ({ id: 1, project_id: 1, project: "PRJ-001", project_name: "Alpha", title: "Build login", description: "desc",
  status: "In Progress", priority: "Medium", assignee_id: 6, assignee: "Arjun Mehta", stage: "Development", estimated_hours: 20, actual_hours: 5,
  remaining_hours: 15, planned_start_date: "2026-11-01", due_date: "2026-12-15", started_at: null, completed_at: null, overdue: false,
  is_archived: false, is_demo: false, ...o });

const api = (extra: Handler = () => undefined): Handler => (m, p, b) => {
  const r = extra(m, p, b); if (r) return r;
  if (p === "/tasks/summary") return { json: { total: 1, pending: 1, completed: 0, blocked: 0, unassigned: 0, overdue: 0 } };
  if (m === "GET" && p.startsWith("/tasks?")) return { json: p.includes("include_archived=true") ? tasks : tasks.filter((t) => !t.is_archived) };
  if (m === "GET" && p.startsWith("/projects")) return { json: PROJECTS };
  if (m === "GET" && p.startsWith("/employees")) return { json: EMPS };
  if (m === "PUT" && p === "/tasks/1") return { json: { ...tasks[0], ...b } };
  if (m === "POST" && p === "/tasks/1/status") return { json: { ...tasks[0], status: b.status } };
  if (m === "PUT" && p === "/tasks/1/assignee") return { json: { ...tasks[0], warnings: [] } };
  if (m === "POST" && (p === "/tasks/1/archive" || p === "/tasks/1/restore")) return { json: {} };
};
const dlg = () => within(screen.getByRole("dialog"));
const show = async (role: string, extra?: Handler) => { const c = mount(role, <TasksPage />, api(extra), "/tasks"); await screen.findByText("Build login"); return c; };

beforeEach(() => { tasks = [task()]; });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Tasks list: controls by role", () => {
  it("Project Manager gets New, Edit, Archive, status and assignee controls", async () => {
    await show("pm");
    for (const n of ["New task", "Edit task 1", "Archive task 1"]) expect(screen.getByRole("button", { name: n })).toBeTruthy();
    expect(screen.getByLabelText("Status of task 1")).toBeTruthy();
    expect(screen.getByLabelText("Assignee of task 1")).toBeTruthy();
  });
  it("Team Lead can change status/assignee but not create, edit or archive", async () => {
    await show("teamlead");
    expect(screen.getByLabelText("Status of task 1")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New task" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Edit task 1" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Archive task 1" })).toBeNull();
    expect(screen.getByRole("note").textContent).toContain("your team");
  });
  it("Operations Manager is read-only with an explanation", async () => {
    await show("opsmanager");
    expect(screen.queryByLabelText("Status of task 1")).toBeNull();
    expect(screen.queryByLabelText("Assignee of task 1")).toBeNull();
    expect(screen.queryByRole("button", { name: "New task" })).toBeNull();
    expect(screen.getByRole("note").textContent).toContain("read-only");
  });
});

describe("Tasks list: edit", () => {
  it("edit form is prefilled and PUTs changed details, including a cleared due date", async () => {
    const calls = await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "Edit task 1" }));
    await screen.findByRole("dialog");
    expect((dlg().getByLabelText(/Task title/) as HTMLInputElement).value).toBe("Build login");
    expect((dlg().getByLabelText("Description") as HTMLTextAreaElement).value).toBe("desc");
    fireEvent.change(dlg().getByLabelText(/Task title/), { target: { value: "Build SSO login" } });
    fireEvent.change(dlg().getByLabelText(/Priority/), { target: { value: "Critical" } });
    fireEvent.change(dlg().getByLabelText(/Estimated effort/), { target: { value: "32.5" } });
    fireEvent.change(dlg().getByLabelText(/Due date/), { target: { value: "" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path === "/tasks/1")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ title: "Build SSO login", priority: "Critical", estimated_hours: 32.5,
      due_date: null, planned_start_date: "2026-11-01", project_id: 1, description: "desc" });
    expect(calls.find((c) => c.method === "PUT")!.body).not.toHaveProperty("status");
  });
  it("blocks invalid edits on the client (empty title, bad hours, due before start) without calling the API", async () => {
    const calls = await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "Edit task 1" })); await screen.findByRole("dialog");
    fireEvent.change(dlg().getByLabelText(/Task title/), { target: { value: "" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Task title is required");
    fireEvent.change(dlg().getByLabelText(/Task title/), { target: { value: "ok" } });
    fireEvent.change(dlg().getByLabelText(/Estimated effort/), { target: { value: "-3" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("at least 0");
    fireEvent.change(dlg().getByLabelText(/Estimated effort/), { target: { value: "5" } });
    fireEvent.change(dlg().getByLabelText(/Due date/), { target: { value: "2026-10-01" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("on or after the start date");
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
  });
  it("shows the server's error message when a save is rejected", async () => {
    await show("pm", (m, p) => (m === "PUT" && p === "/tasks/1" ? { status: 409, json: { detail: "Task is archived. Restore it before changing it." } } : undefined));
    fireEvent.click(screen.getByRole("button", { name: "Edit task 1" })); await screen.findByRole("dialog");
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Task is archived");
  });
});

describe("Tasks list: status and assignment", () => {
  it("changing status POSTs the validated transition", async () => {
    const calls = await show("pm");
    fireEvent.change(screen.getByLabelText("Status of task 1"), { target: { value: "Blocked" } });
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/1/status")).toBe(true));
    expect(calls.find((c) => c.path === "/tasks/1/status")!.body).toEqual({ status: "Blocked" });
  });
  it("completing needs confirmation first", async () => {
    const calls = await show("teamlead");
    fireEvent.change(screen.getByLabelText("Status of task 1"), { target: { value: "Completed" } });
    await screen.findByRole("dialog");
    expect(calls.some((c) => c.path === "/tasks/1/status")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Mark completed" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/1/status")).toBe(true));
    expect(calls.find((c) => c.path === "/tasks/1/status")!.body).toEqual({ status: "Completed" });
  });
  it("a rejected status change surfaces the server message", async () => {
    await show("teamlead", (m, p) => (p === "/tasks/1/status" ? { status: 403, json: { detail: "Team Leads can only update tasks owned by members of their own team." } } : undefined));
    fireEvent.change(screen.getByLabelText("Status of task 1"), { target: { value: "Blocked" } });
    expect(await screen.findByText(/only update tasks owned/)).toBeTruthy();
  });
  it("reassign and unassign PUT the assignee; overload warnings are shown", async () => {
    const calls = await show("pm", (m, p) => (m === "PUT" && p === "/tasks/1/assignee" ? { json: { warnings: ["Divya Rao is now at 130% planned utilisation"] } } : undefined));
    fireEvent.change(screen.getByLabelText("Assignee of task 1"), { target: { value: "7" } });
    expect(await screen.findByText(/130% planned utilisation/)).toBeTruthy();
    expect(calls.filter((c) => c.path === "/tasks/1/assignee")[0].body).toEqual({ assignee_id: 7 });
    fireEvent.change(screen.getByLabelText("Assignee of task 1"), { target: { value: "" } });
    await waitFor(() => expect(calls.filter((c) => c.path === "/tasks/1/assignee").length).toBe(2));
    expect(calls.filter((c) => c.path === "/tasks/1/assignee")[1].body).toEqual({ assignee_id: null });
  });
  it("completed tasks cannot be reassigned from the list", async () => {
    tasks = [task({ status: "Completed" })];
    await show("pm");
    expect((screen.getByLabelText("Assignee of task 1") as HTMLSelectElement).disabled).toBe(true);
  });
});

describe("Tasks list: archive and restore", () => {
  it("archive asks first, then POSTs and refreshes", async () => {
    const calls = await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "Archive task 1" })); await screen.findByRole("dialog");
    expect(screen.getByRole("dialog").textContent).toContain("work logs");
    expect(calls.some((c) => c.path === "/tasks/1/archive")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/tasks/1/archive")).toBe(true));
    await waitFor(() => expect(calls.filter((c) => c.method === "GET" && c.path.startsWith("/tasks?")).length).toBeGreaterThan(1));
  });
  it("archived tasks appear under Show archived with Restore (no Edit, no inline controls)", async () => {
    tasks = [task(), task({ id: 2, title: "Old task", is_archived: true })];
    const calls = await show("pm");
    expect(screen.queryByText("Old task")).toBeNull();
    fireEvent.click(screen.getByLabelText("Show archived"));
    await screen.findByText("Old task");
    expect(screen.queryByRole("button", { name: "Edit task 2" })).toBeNull();
    expect(screen.queryByLabelText("Status of task 2")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Restore task 2" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/tasks/2/restore")).toBe(true));
  });
  it("restore refused because the project is archived shows the reason", async () => {
    tasks = [task(), task({ id: 2, title: "Old task", is_archived: true })];
    await show("pm", (m, p) => (p === "/tasks/2/restore" ? { status: 409, json: { detail: "The task's project is archived. Restore the project first." } } : undefined));
    fireEvent.click(screen.getByLabelText("Show archived")); await screen.findByText("Old task");
    fireEvent.click(screen.getByRole("button", { name: "Restore task 2" }));
    expect(await screen.findByText(/Restore the project first/)).toBeTruthy();
  });
});
