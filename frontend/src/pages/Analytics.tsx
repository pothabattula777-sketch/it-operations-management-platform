import { useSearchParams } from "react-router-dom";
import DemoBanner from "../components/DemoBanner";
import { Btn, Card, ErrorBox, Loading, Select } from "../components/ui";
import { buildQuery } from "../lib/format";
import { useLoad } from "../hooks";
import Charts from "./analytics/Charts";
import Comparisons from "./analytics/Comparisons";
import KpiCards from "./analytics/KpiCards";
import { Analytics } from "./analytics/types";

interface Opts { projects: { id: number; code: string }[]; teams: { id: number; name: string }[]; employees: { id: number; name: string; team_id: number }[] }
const KEYS = ["project_id", "team_id", "employee_id", "date_from", "date_to", "granularity"] as const;
const iso = (d: Date) => d.toISOString().slice(0, 10);

export default function AnalyticsPage() {
  const [sp, setSp] = useSearchParams();
  const v = Object.fromEntries(KEYS.map((k) => [k, sp.get(k) ?? ""])) as Record<(typeof KEYS)[number], string>;
  const set = (patch: Partial<typeof v>) => { const n = new URLSearchParams(sp); Object.entries(patch).forEach(([k, x]) => (x ? n.set(k, x as string) : n.delete(k))); setSp(n, { replace: true }); };
  const opts = useLoad<Opts>("/process/filters");
  const bad = v.date_from && v.date_to && v.date_from > v.date_to ? "The From date must be on or before the To date." : "";
  const { data: a, error, loading } = useLoad<Analytics>(bad ? null : `/analytics${buildQuery(v)}`);
  const preset = (days: number | null) => set(days === null ? { date_from: "", date_to: "" } : { date_from: iso(new Date(Date.now() - days * 86400000)), date_to: iso(new Date()) });
  const employees = (opts.data?.employees ?? []).filter((e) => !v.team_id || String(e.team_id) === v.team_id);
  const active = KEYS.some((k) => k !== "granularity" && v[k]);

  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Analytics</h1>
      <p className="text-sm text-slate-500 mb-4">Operational trends and comparisons from recorded task, stage, work-log, capacity and rework data. Read-only. Trends are rebuilt from timestamps; nothing is estimated.</p>
      <section className="bg-white border border-slate-200 rounded p-4 mb-4" aria-label="Analytics filters">
        <div className="flex flex-wrap gap-3 items-end">
          <label className="text-xs text-slate-600">Project<br /><Select aria-label="Project" value={v.project_id} onChange={(e) => set({ project_id: e.target.value })}><option value="">All projects</option>{(opts.data?.projects ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Select></label>
          <label className="text-xs text-slate-600">Team<br /><Select aria-label="Team" value={v.team_id} onChange={(e) => set({ team_id: e.target.value, employee_id: "" })}><option value="">All teams</option>{(opts.data?.teams ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></label>
          <label className="text-xs text-slate-600">Employee<br /><Select aria-label="Employee" value={v.employee_id} onChange={(e) => set({ employee_id: e.target.value })}><option value="">All employees</option>{employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select></label>
          <label className="text-xs text-slate-600">From<br /><input type="date" aria-label="From date" value={v.date_from} onChange={(e) => set({ date_from: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
          <label className="text-xs text-slate-600">To<br /><input type="date" aria-label="To date" value={v.date_to} onChange={(e) => set({ date_to: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
          <label className="text-xs text-slate-600">Group by<br /><Select aria-label="Group by" value={v.granularity || "week"} onChange={(e) => set({ granularity: e.target.value === "week" ? "" : e.target.value })}><option value="week">Week</option><option value="month">Month</option></Select></label>
          <div className="flex gap-1"><Btn onClick={() => preset(30)}>Last 30 days</Btn><Btn onClick={() => preset(90)}>Last 90 days</Btn><Btn onClick={() => preset(null)}>All time</Btn></div>
          <Btn onClick={() => setSp({}, { replace: true })} disabled={!active && !v.granularity}>Clear filters</Btn>
        </div>
        {bad && <div className="mt-3 text-sm text-red-700" role="alert">{bad}</div>}
      </section>
      {bad ? null : error ? <ErrorBox text={error} /> : loading && !a ? <Loading /> : a && (
        <>
          {a.meta.data_composition.demo_tasks > 0 && <DemoBanner />}
          <p className="text-xs text-slate-500 mb-3">{a.meta.data_composition.demo_tasks} demonstration + {a.meta.data_composition.user_entered_tasks} user-entered task(s) in scope. Period {a.meta.period.date_from} to {a.meta.period.date_to}, {a.meta.period.periods} {a.meta.period.granularity}ly period(s). Hover a KPI for its formula.</p>
          <KpiCards cards={a.kpis} />
          <Charts a={a} />
          <Comparisons a={a} />
          <Card title="Data coverage and limitations">
            <ul className="list-disc ml-5 text-sm space-y-1 text-slate-700">{a.coverage.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul>
          </Card>
        </>)}
    </div>
  );
}
