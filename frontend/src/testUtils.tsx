// Shared helpers for UI tests: renders a page inside the real providers against a fake in-memory API.
import { render } from "@testing-library/react";
import { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { AuthProvider } from "./auth";
import { ToastProvider } from "./components/Toast";

export const ROLES: Record<string, string> = { pm: "Project Manager", admin: "Administrator", opsmanager: "Operations Manager", teamlead: "Team Lead" };
export interface Call { method: string; path: string; body?: any; auth?: string | null }
export type Reply = { status?: number; json?: unknown; raw?: string; headers?: Record<string, string> } | undefined;
export type Handler = (method: string, path: string, body: any) => Reply;

export function mount(role: string, ui: ReactElement, handler: Handler, url = "/") {
  const calls: Call[] = [];
  localStorage.setItem("ops_token", "t");
  vi.stubGlobal("fetch", vi.fn(async (u: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET"; const path = u.replace("/api", "");
    const body = init.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path, body, auth: new Headers(init.headers).get("Authorization") });
    if (path === "/auth/me") return new Response(JSON.stringify({ username: role, full_name: role, role: ROLES[role] }));
    const r = handler(method, path, body) ?? { status: 500, json: { detail: `unexpected ${method} ${path}` } };
    const status = r.status ?? 200;
    if (r.raw !== undefined) return new Response(r.raw, { status, headers: r.headers });
    return new Response(status === 204 ? null : JSON.stringify(r.json ?? {}), { status });
  }));
  render(<MemoryRouter initialEntries={[url]}><AuthProvider><ToastProvider>{ui}</ToastProvider></AuthProvider></MemoryRouter>);
  return calls;
}
