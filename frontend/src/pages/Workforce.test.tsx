import { cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Handler, mount } from "../testUtils";
import WorkforcePage from "./Workforce";

const TEAMS = [{ id: 2, name: "Application Development", active_members: 2 }, { id: 3, name: "Quality Assurance", active_members: 1 }];
let emps: any[];
const emp = (o: object = {}) => ({ id: 5, code: "EMP005", name: "Sneha Kulkarni", designation: "Senior Developer", team_id: 2, team: "Application Development",
  skills: "React,TypeScript", weekly_capacity_hours: 40, is_active: true, is_demo: true, ...o });

const api = (extra: Handler = () => undefined): Handler => (m, p, b) => {
  const r = extra(m, p, b); if (r) return r;
  if (m === "GET" && p.startsWith("/teams")) return { json: TEAMS };
  if (m === "GET" && p.startsWith("/employees")) return { json: emps };
  if (m === "POST" && p === "/employees") return { status: 201, json: emp({ id: 99, ...b }) };
  if (m === "PUT" && p.startsWith("/employees/")) return { json: emp({ ...b }) };
};
const dlg = () => within(screen.getByRole("dialog"));
const show = async (role: string, extra?: Handler) => { const c = mount(role, <WorkforcePage />, api(extra), "/workforce"); await screen.findByText("Sneha Kulkarni"); return c; };

beforeEach(() => { emps = [emp(), emp({ id: 6, code: "EMP006", name: "Arjun Mehta", is_active: false })]; });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear(); });

describe("Workforce: controls by role", () => {
  it("Administrator sees Add, Edit, Deactivate and Reactivate", async () => {
    await show("admin");
    for (const n of ["Add employee", "Add team", "Edit EMP005", "Deactivate EMP005", "Reactivate EMP006"]) expect(screen.getByRole("button", { name: n })).toBeTruthy();
  });
  it.each(["pm", "teamlead", "opsmanager"])("%s is read-only and told why", async (role) => {
    await show(role);
    for (const n of ["Add employee", "Edit EMP005", "Deactivate EMP005"]) expect(screen.queryByRole("button", { name: n })).toBeNull();
    expect(screen.getByRole("note").textContent).toContain("Administrator");
  });
});

describe("Workforce: add employee", () => {
  const open = async () => { const c = await show("admin"); fireEvent.click(screen.getByRole("button", { name: "Add employee" })); await screen.findByRole("dialog"); return c; };
  it("validates required fields and capacity range before calling the API", async () => {
    const calls = await open();
    fireEvent.click(dlg().getByRole("button", { name: "Add employee" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Employee ID is required");
    fireEvent.change(dlg().getByLabelText(/Employee ID/), { target: { value: "E100" } });
    fireEvent.change(dlg().getByLabelText(/Name/), { target: { value: "New Person" } });
    fireEvent.change(dlg().getByLabelText(/Designation/), { target: { value: "QA Engineer" } });
    fireEvent.change(dlg().getByLabelText(/Team/), { target: { value: "3" } });
    fireEvent.change(dlg().getByLabelText(/Available hours/), { target: { value: "0" } });
    fireEvent.click(dlg().getByRole("button", { name: "Add employee" }));
    expect((await screen.findByRole("alert")).textContent).toContain("at least 1");
    fireEvent.change(dlg().getByLabelText(/Available hours/), { target: { value: "90" } });
    fireEvent.click(dlg().getByRole("button", { name: "Add employee" }));
    expect((await screen.findByRole("alert")).textContent).toContain("at most 80");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });
  it("POSTs the new employee with team, skills and capacity", async () => {
    const calls = await open();
    fireEvent.change(dlg().getByLabelText(/Employee ID/), { target: { value: "E100" } });
    fireEvent.change(dlg().getByLabelText(/Name/), { target: { value: "New Person" } });
    fireEvent.change(dlg().getByLabelText(/Designation/), { target: { value: "QA Engineer" } });
    fireEvent.change(dlg().getByLabelText(/Team/), { target: { value: "3" } });
    fireEvent.change(dlg().getByLabelText(/Available hours/), { target: { value: "32" } });
    fireEvent.change(dlg().getByLabelText(/Skills/), { target: { value: "Selenium, API testing" } });
    fireEvent.click(dlg().getByRole("button", { name: "Add employee" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/employees")).toBe(true));
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ employee_code: "E100", name: "New Person", designation: "QA Engineer",
      team_id: 3, weekly_capacity_hours: 32, skills: "Selenium, API testing" });
  });
  it("shows a duplicate-ID rejection from the server inside the form", async () => {
    await show("admin", (m, p) => (m === "POST" && p === "/employees" ? { status: 409, json: { detail: "Employee ID 'EMP001' already exists" } } : undefined));
    fireEvent.click(screen.getByRole("button", { name: "Add employee" })); await screen.findByRole("dialog");
    fireEvent.change(dlg().getByLabelText(/Employee ID/), { target: { value: "EMP001" } });
    fireEvent.change(dlg().getByLabelText(/Name/), { target: { value: "Dup" } });
    fireEvent.change(dlg().getByLabelText(/Designation/), { target: { value: "Dev" } });
    fireEvent.change(dlg().getByLabelText(/Team/), { target: { value: "2" } });
    fireEvent.click(dlg().getByRole("button", { name: "Add employee" }));
    expect((await screen.findByRole("alert")).textContent).toContain("already exists");
  });
});

describe("Workforce: edit, deactivate, reactivate", () => {
  it("edit is prefilled and PUTs designation, team, skills and capacity", async () => {
    const calls = await show("admin");
    fireEvent.click(screen.getByRole("button", { name: "Edit EMP005" })); await screen.findByRole("dialog");
    expect((dlg().getByLabelText(/Name/) as HTMLInputElement).value).toBe("Sneha Kulkarni");
    expect((dlg().getByLabelText(/Skills/) as HTMLInputElement).value).toBe("React,TypeScript");
    fireEvent.change(dlg().getByLabelText(/Designation/), { target: { value: "Principal Engineer" } });
    fireEvent.change(dlg().getByLabelText(/Team/), { target: { value: "3" } });
    fireEvent.change(dlg().getByLabelText(/Available hours/), { target: { value: "30" } });
    fireEvent.change(dlg().getByLabelText(/Skills/), { target: { value: "" } });
    fireEvent.click(dlg().getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path === "/employees/5")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ employee_code: "EMP005", designation: "Principal Engineer", team_id: 3,
      weekly_capacity_hours: 30, skills: null });
    expect(calls.find((c) => c.method === "PUT")!.body).not.toHaveProperty("is_active");
  });
  it("deactivate asks first, then PUTs is_active=false", async () => {
    const calls = await show("admin");
    fireEvent.click(screen.getByRole("button", { name: "Deactivate EMP005" })); await screen.findByRole("dialog");
    expect(calls.some((c) => c.method === "PUT")).toBe(false);
    fireEvent.click(screen.getAllByRole("button", { name: "Deactivate" }).pop()!);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path === "/employees/5")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toEqual({ is_active: false });
  });
  it("a refused deactivation shows the reason and keeps the employee active", async () => {
    await show("admin", (m, p) => (m === "PUT" ? { status: 409, json: { detail: "Cannot deactivate: employee owns 3 open task(s) and manages 0 unfinished project(s). Reassign them first." } } : undefined));
    fireEvent.click(screen.getByRole("button", { name: "Deactivate EMP005" })); await screen.findByRole("dialog");
    fireEvent.click(screen.getAllByRole("button", { name: "Deactivate" }).pop()!);
    expect(await screen.findByText(/owns 3 open task/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Deactivate EMP005" })).toBeTruthy();
  });
  it("reactivate asks first, then PUTs is_active=true", async () => {
    const calls = await show("admin");
    fireEvent.click(screen.getByRole("button", { name: "Reactivate EMP006" })); await screen.findByRole("dialog");
    fireEvent.click(screen.getAllByRole("button", { name: "Reactivate" }).pop()!);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT" && c.path === "/employees/6")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toEqual({ is_active: true });
  });
});
