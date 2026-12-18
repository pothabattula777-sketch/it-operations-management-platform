import { useState } from "react";
import { api } from "../../api";
import { Btn, Card } from "../../components/ui";
import { useToast } from "../../components/Toast";
import { RulesInfo, Scan, THRESHOLD_LABELS } from "./types";

export default function ScanPanel({ scan, rules, canRun, onDone }: { scan: Scan | null; rules: RulesInfo | null; canRun: boolean; onDone: () => void }) {
  const toast = useToast();
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async () => {
    setErr("");
    const body: Record<string, number> = {};
    for (const [k, v] of Object.entries(edits)) {
      if (v === "") continue;
      const n = Number(v);
      if (Number.isNaN(n) || n <= 0) return setErr(`${THRESHOLD_LABELS[k] ?? k} must be a number greater than 0.`);
      body[k] = n;
    }
    if ((body.underutilised_pct ?? rules?.defaults.underutilised_pct ?? 50) >= (body.overload_pct ?? rules?.defaults.overload_pct ?? 100)) return setErr("Under-utilised must be below the over-capacity threshold.");
    setBusy(true);
    try {
      const r = await api<{ created: number; updated: number; resolved: number; reopened: number; total_found: number }>("/decisions/scan", { method: "POST", body });
      toast("success", `Analysis complete: ${r.total_found} found (${r.created} new, ${r.updated} refreshed, ${r.reopened} reopened, ${r.resolved} resolved).`);
      onDone();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Card title="Analysis run">
      <div className="flex flex-wrap items-center gap-3">
        <div className="text-sm" aria-label="Last analysis">
          {scan ? <>Last analysis: <strong>{scan.run_at.replace("T", " ").slice(0, 16)}</strong> by {scan.run_by ?? "unknown"}. {scan.created} new, {scan.updated} refreshed, {scan.resolved} resolved, {scan.total_open} open.</> : "No analysis has been run yet."}
        </div>
        {canRun
          ? <Btn variant="primary" onClick={run} disabled={busy}>{busy ? "Analysing" : "Run analysis"}</Btn>
          : <span className="text-xs text-slate-500">Running the analysis needs the Administrator, Project Manager or Operations Manager role.</span>}
      </div>
      {err && <div className="mt-2 text-sm text-red-700" role="alert">{err}</div>}
      {canRun && rules && (
        <details className="mt-3"><summary className="text-sm cursor-pointer text-sky-700">Thresholds (defaults shown; change to try different sensitivity)</summary>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-2">
            {Object.keys(rules.defaults).map((k) => (
              <label key={k} className="text-xs text-slate-600">{THRESHOLD_LABELS[k] ?? k}<br />
                <input type="number" step="any" aria-label={THRESHOLD_LABELS[k] ?? k} placeholder={String(rules.defaults[k])} value={edits[k] ?? ""}
                  onChange={(e) => setEdits({ ...edits, [k]: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm w-full bg-white" /></label>))}
          </div>
          <p className="text-xs text-slate-500 mt-2">Thresholds apply to this run only and are recorded with it. Leave blank to use the default.</p>
        </details>)}
      {scan && scan.skipped.length > 0 && (
        <details className="mt-3"><summary className="text-sm cursor-pointer text-sky-700">{scan.skipped.length} check(s) skipped for lack of suitable data</summary>
          <ul className="list-disc ml-5 text-xs text-slate-600 mt-1">{scan.skipped.map((s, i) => <li key={i}>{s}</li>)}</ul></details>)}
    </Card>
  );
}
