import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadFile } from "./download";

const clicks: string[] = [];
function stub(res: Response) {
  localStorage.setItem("ops_token", "tok123");
  const f = vi.fn(async () => res);
  vi.stubGlobal("fetch", f);
  (URL as any).createObjectURL = vi.fn(() => "blob:x"); (URL as any).revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { clicks.push(this.download); });
  return f;
}
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); localStorage.clear(); clicks.length = 0; });

describe("downloadFile", () => {
  it("sends the JWT and saves under the server's filename", async () => {
    const f = stub(new Response("a,b", { headers: { "Content-Disposition": 'attachment; filename="task_status_20261120.csv"' } }));
    expect(await downloadFile("/reports/task_status/export?format=csv", "fallback.csv")).toBe("task_status_20261120.csv");
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/reports/task_status/export?format=csv");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok123");
    expect(clicks).toEqual(["task_status_20261120.csv"]);
  });
  it("falls back to the supplied name when there is no header", async () => {
    stub(new Response("x"));
    expect(await downloadFile("/x", "fallback.pdf")).toBe("fallback.pdf");
  });
  it("throws the server's message and downloads nothing on failure", async () => {
    stub(new Response(JSON.stringify({ detail: "date_from must be on or before date_to" }), { status: 422 }));
    await expect(downloadFile("/x", "f.csv")).rejects.toThrow("date_from must be on or before date_to");
    expect(clicks).toEqual([]);
  });
  it("uses the status text when the error body is not JSON", async () => {
    stub(new Response("boom", { status: 500, statusText: "Server Error" }));
    await expect(downloadFile("/x", "f.csv")).rejects.toThrow("Server Error");
  });
});
