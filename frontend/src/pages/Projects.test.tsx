// UI test: renders the real ProjectsPage against a fake in-memory API (no browser, no database).
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth";
import { ToastProvider } from "../components/Toast";
import ProjectsPage from "./Projects";

const ROLES: Record<string, string> = { pm: "Project Manager", admin: "Administrator", opsmanager: "Operations Manager", teamlead: "Team Lead" };
const calls: { method: string; path: string; body?: any }[] = [];
let projects: any[];

function fakeApi(role: string) {
  return vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET"; const path = url.replace("/api", "");
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path, body });
    const json = (d: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(d), { status });
    if (path === "/auth/me") return json({ username: role, full_name: role, role: ROLES[role] });
    if (path.startsWith("/employees")) return json([{ id: 14, code: "E14", name: "Aditya Verma", designation: "PM", team_id: 5, team: "PMO", skills: null, weekly_capacity_hours: 40, is_active: true, is_demo: true }]);
    if (method === "GET" && path.startsWith("/projects/")) return json({ ...projects[0], description: "Keep me", objectives: "Keep me too" });
    if (method === "GET" && path.startsWith("/projects")) return json(projects);
    if (method === "POST" && path === "/projects") return json({ ...projects[0], id: 99, code: body.code, name: body.name }, 201);
    if (method === "PUT") return json({ ...projects[0], ...body });
    if (method === "POST" && path.endsWith("/archive")) return json({});
    if (method === "DELETE") return json(null, 204);
    return json({ detail: "unexpected " + method + " " + path }, 500);
  });
}

async function show(role: string) {
  localStorage.setItem("ops_token", "t");
  vi.stubGlobal("fetch", fakeApi(role));
  render(<MemoryRouter><AuthProvider><ToastProvider><ProjectsPage /></ToastProvider></AuthProvider></MemoryRouter>);
  await screen.findByText("PRJ-001");
}

beforeEach(() => {
  calls.length = 0;
  projects = [{ id: 1, code: "PRJ-001", name: "Alpha", status: "Active", priority: "High", manager_id: 14, manager: "Aditya Verma",
    start_date: "2026-01-01", expected_end_date: "2026-06-30", tasks: 3, completed_tasks: 1, progress_pct: 33.3, is_archived: false, is_demo: false }];
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Projects page CRUD wiring", () => {
  it("Project Manager sees New project, Edit and Archive but not Delete", async () => {
    await show("pm");
    expect(screen.getByRole("button", { name: "New project" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Edit PRJ-001" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Archive PRJ-001" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Delete PRJ-001" })).toBeNull();
  });
  it("Administrator also sees Delete", async () => {
    await show("admin");
    expect(screen.getByRole("button", { name: "Delete PRJ-001" })).toBeTruthy();
  });
  it("Operations Manager and Team Lead get no write controls and an explanation", async () => {
    for (const r of ["opsmanager", "teamlead"]) {
      await show(r);
      expect(screen.queryByRole("button", { name: "New project" })).toBeNull();
      expect(screen.queryByRole("button", { name: "Edit PRJ-001" })).toBeNull();
      expect(screen.getByRole("note").textContent).toContain("read-only");
      cleanup(); calls.length = 0;
    }
  });
  it("create: validates required fields, then POSTs and reloads", async () => {
    await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "New project" }));
    await screen.findByRole("dialog");
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Project code is required");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    fireEvent.change(screen.getByLabelText(/Project code/), { target: { value: "NEW-9" } });
    fireEvent.change(screen.getByLabelText(/Project name/), { target: { value: "Brand new" } });
    fireEvent.change(screen.getByLabelText(/Start date/), { target: { value: "2026-12-01" } });
    fireEvent.change(screen.getByLabelText(/Target completion/), { target: { value: "2026-11-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    expect((await screen.findByRole("alert")).textContent).toContain("on or after the start date");
    fireEvent.change(screen.getByLabelText(/Target completion/), { target: { value: "2027-01-31" } });
    fireEvent.change(screen.getByLabelText(/Project manager/), { target: { value: "14" } });
    fireEvent.click(screen.getByRole("button", { name: "Create project" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/projects")).toBe(true));
    const post = calls.find((c) => c.method === "POST" && c.path === "/projects")!;
    expect(post.body).toMatchObject({ code: "NEW-9", name: "Brand new", status: "Planning", priority: "Medium", manager_id: 14,
      start_date: "2026-12-01", expected_end_date: "2027-01-31" });
  });
  it("edit from the list loads the full record first so description is not blanked", async () => {
    await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "Edit PRJ-001" }));
    await screen.findByRole("dialog");
    expect((screen.getByLabelText("Description") as HTMLTextAreaElement).value).toBe("Keep me");
    fireEvent.change(screen.getByLabelText(/Project name/), { target: { value: "Alpha renamed" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.path).toBe("/projects/1");
    expect(put.body).toMatchObject({ name: "Alpha renamed", description: "Keep me", objectives: "Keep me too" });
  });
  it("archive asks for confirmation, then POSTs", async () => {
    await show("pm");
    fireEvent.click(screen.getByRole("button", { name: "Archive PRJ-001" }));
    await screen.findByRole("dialog");
    expect(calls.some((c) => c.path.endsWith("/archive"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/projects/1/archive")).toBe(true));
  });
  it("archived project shows Restore (and no Edit) that POSTs restore", async () => {
    projects[0].is_archived = true;
    await show("pm");
    expect(screen.queryByRole("button", { name: "Edit PRJ-001" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Restore PRJ-001" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/projects/1/restore")).toBe(true));
  });
  it("delete (admin) asks for confirmation, then DELETEs", async () => {
    await show("admin");
    fireEvent.click(screen.getByRole("button", { name: "Delete PRJ-001" }));
    await screen.findByRole("dialog");
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/projects/1")).toBe(true));
  });
});
