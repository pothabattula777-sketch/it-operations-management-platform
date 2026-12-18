const TOKEN_KEY = "ops_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t: string | null) =>
  t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY);

interface Opts { method?: "GET" | "POST" | "PUT" | "DELETE"; body?: unknown }

function formatDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))   // FastAPI validation errors
    return detail.map((d: any) => `${(d.loc ?? []).slice(1).join(".") || "input"}: ${d.msg}`).join("; ");
  return fallback;
}

export async function api<T>(path: string, opts: Opts = {}): Promise<T> {
  const headers = new Headers();
  const t = getToken();
  if (t) headers.set("Authorization", `Bearer ${t}`);
  if (opts.body !== undefined) headers.set("Content-Type", "application/json");
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

const res = await fetch(`${API_BASE_URL}/api${path}`, {
    method: opts.method ?? "GET", headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401) {
    setToken(null);
    window.dispatchEvent(new Event("auth:logout"));
    throw new Error("Session expired. Please sign in again.");
  }
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try { detail = (await res.json()).detail ?? detail; } catch { /* ignore */ }
    throw new Error(formatDetail(detail, res.statusText || `Request failed (${res.status})`));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}
