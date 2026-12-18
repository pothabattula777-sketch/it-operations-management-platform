import { getToken } from "../api";

function filenameFrom(header: string | null, fallback: string): string {
  const m = header && /filename="?([^";]+)"?/i.exec(header);
  return m ? m[1] : fallback;
}

/** Downloads a file from an authenticated endpoint (a plain link cannot send the JWT). Throws with the server's message on failure. */
export async function downloadFile(path: string, fallbackName: string): Promise<string> {
  const headers = new Headers();
  const t = getToken();
  if (t) headers.set("Authorization", `Bearer ${t}`);
  const res = await fetch(`/api${path}`, { headers });
  if (!res.ok) {
    let detail = res.statusText || `Download failed (${res.status})`;
    try { const j = await res.json(); if (typeof j.detail === "string") detail = j.detail; } catch { /* not JSON */ }
    throw new Error(detail);
  }
  const blob = await res.blob();
  const name = filenameFrom(res.headers.get("Content-Disposition"), fallbackName);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}
