import { FormEvent, useState } from "react";
import { useAuth } from "../auth";

export default function Login() {
  const { login } = useAuth();
  const [username, setU] = useState("");
  const [password, setP] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { await login(username, password); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  };
  return (
    <div className="min-h-screen flex items-center justify-center bg-navy-900 p-4">
      <form onSubmit={submit} className="w-full max-w-sm bg-white rounded-lg p-8 shadow">
        <h1 className="text-xl font-semibold text-navy-900">Sign in</h1>
        <p className="text-sm text-slate-500 mt-1 mb-6">IT Operations Management &amp; Analytics Platform</p>
        <label className="block text-sm mb-1" htmlFor="u">Username</label>
        <input id="u" className="w-full border border-slate-300 rounded px-3 py-2 mb-4" value={username}
          onChange={(e) => setU(e.target.value)} autoFocus required />
        <label className="block text-sm mb-1" htmlFor="p">Password</label>
        <input id="p" type="password" className="w-full border border-slate-300 rounded px-3 py-2 mb-4" value={password}
          onChange={(e) => setP(e.target.value)} required />
        {err && <div className="text-sm text-red-700 mb-3">{err}</div>}
        <button disabled={busy} className="w-full bg-navy-800 hover:bg-navy-700 text-white rounded py-2 disabled:opacity-60">
          {busy ? "Signing in" : "Sign in"}
        </button>
        <p className="text-xs text-slate-500 mt-4">Demo accounts: admin, pm, teamlead, opsmanager (password Demo@1234)</p>
      </form>
    </div>
  );
}
