import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import DemoBanner from "../components/DemoBanner";
import { useToast } from "../components/Toast";
import { Btn, Card, ErrorBox, Loading, Select } from "../components/ui";
import { buildQuery } from "../lib/format";
import { downloadFile } from "../lib/download";
import { useLoad } from "../hooks";
import { CatalogueItem, PREVIEW_ROW_CAP, Report, Section } from "./reports/types";

const KEYS = ["project_id", "team_id", "employee_id", "date_from", "date_to", "weeks"] as const;
const iso = (d: Date) => d.toISOString().slice(0, 10);
const show = (v: unknown) => (v === null || v === undefined ? <span className="text-slate-400">n/a</span> : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v));

function SectionTable({ s, onCsv, busy }: { s: Section; onCsv: (key: string) => void; busy: boolean }) {
  const rows = s.rows.slice(0, PREVIEW_ROW_CAP);
  return (
    <Card title={s.title} action={<Btn aria-label={`Export ${s.title} as CSV`} disabled={busy} onClick={() => onCsv(s.key)}>CSV</Btn>}>
      {rows.length === 0 ? <p className="text-sm text-slate-500" role="status">{s.note ?? "No data for this selection."}</p> : (
        <div className="overflow-x-auto"><table className="min-w-full text-sm">
          <thead className="bg-slate-100"><tr>{s.columns.map((c) => <th key={c.key} className="px-3 py-2 text-left font-medium whitespace-nowrap">{c.label}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-100">{rows.map((r, i) => <tr key={i}>{s.columns.map((c) => <td key={c.key} className="px-3 py-2 align-top">{show(r[c.key])}</td>)}</tr>)}</tbody></table></div>)}
      {s.rows.length > PREVIEW_ROW_CAP && <p className="text-xs text-slate-500 mt-2">Showing the first {PREVIEW_ROW_CAP} of {s.rows.length} rows. Export CSV for the full table.</p>}
      {rows.length > 0 && s.note && <p className="text-xs text-slate-500 mt-2">{s.note}</p>}
    </Card>
  );
}

export default function ReportsPage() {
  const toast = useToast();
  const [sp, setSp] = useSearchParams();
  const cat = useLoad<{ reports: CatalogueItem[] }>("/reports");
  const opts = useLoad<{ projects: { id: number; code: string }[]; teams: { id: number; name: string }[]; employees: { id: number; name: string; team_id: number }[] }>("/process/filters");
  const [busy, setBusy] = useState(false);
  const id = sp.get("report") ?? "";
  const v = Object.fromEntries(KEYS.map((k) => [k, sp.get(k) ?? ""])) as Record<(typeof KEYS)[number], string>;
  const set = (patch: Record<string, string>) => { const n = new URLSearchParams(sp); Object.entries(patch).forEach(([k, x]) => (x ? n.set(k, x) : n.delete(k))); setSp(n, { replace: true }); };
  const item = cat.data?.reports.find((r) => r.id === id);
  const supports = (k: string) => !!item?.filters.includes(k);
  const bad = v.date_from && v.date_to && v.date_from > v.date_to ? "The From date must be on or before the To date." : "";
  const effective = Object.fromEntries(KEYS.filter((k) => supports(k)).map((k) => [k, v[k]])) as Record<string, string>;
  const query = buildQuery(effective);
  const rep = useLoad<Report>(item && !bad ? `/reports/${id}${query}` : null);
  const employees = (opts.data?.employees ?? []).filter((e) => !v.team_id || String(e.team_id) === v.team_id);

  const exportAs = async (format: "csv" | "pdf", section?: string) => {
    setBusy(true);
    try {
      const q = new URLSearchParams(query.replace(/^\?/, "")); q.set("format", format); if (section) q.set("section", section);
      const name = await downloadFile(`/reports/${id}/export?${q}`, `${id}.${format}`);
      toast("success", `Downloaded ${name}`);
    } catch (e) { toast("error", `Export failed: ${(e as Error).message}`); } finally { setBusy(false); }
  };

  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Reports</h1>
      <p className="text-sm text-slate-500 mb-4">Pick a report, set the period and filters, preview it on screen, then export CSV or PDF. Reports use the same calculations as the dashboards.</p>
      {cat.error ? <ErrorBox text={cat.error} /> : !cat.data ? <Loading /> : (
        <div className="grid lg:grid-cols-[280px_1fr] gap-4">
          <nav aria-label="Available reports" className="space-y-2">
            {cat.data.reports.map((r) => (
              <button key={r.id} onClick={() => set({ report: r.id })} aria-pressed={r.id === id}
                className={`w-full text-left border rounded p-3 bg-white hover:bg-slate-50 ${r.id === id ? "border-sky-500 ring-1 ring-sky-300" : "border-slate-200"}`}>
                <div className="text-sm font-semibold">{r.title}</div><div className="text-xs text-slate-500 mt-0.5">{r.description}</div></button>))}
          </nav>
          <div className="min-w-0">
            {!item ? <Card><p className="text-sm text-slate-600 py-6 text-center" role="status">Select a report to preview it.</p></Card> : (
              <>
                <section aria-label="Report options" className="bg-white border border-slate-200 rounded p-4 mb-4">
                  <div className="flex flex-wrap gap-3 items-end">
                    {supports("date_from") && <>
                      <label className="text-xs text-slate-600">From<br /><input type="date" aria-label="From date" value={v.date_from} onChange={(e) => set({ date_from: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
                      <label className="text-xs text-slate-600">To<br /><input type="date" aria-label="To date" value={v.date_to} onChange={(e) => set({ date_to: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
                      <div className="flex gap-1"><Btn onClick={() => set({ date_from: iso(new Date(Date.now() - 30 * 86400000)), date_to: iso(new Date()) })}>Last 30 days</Btn>
                        <Btn onClick={() => set({ date_from: iso(new Date(Date.now() - 90 * 86400000)), date_to: iso(new Date()) })}>Last 90 days</Btn>
                        <Btn onClick={() => set({ date_from: "", date_to: "" })}>All time</Btn></div></>}
                    {supports("project_id") && <label className="text-xs text-slate-600">Project<br /><Select aria-label="Project" value={v.project_id} onChange={(e) => set({ project_id: e.target.value })}><option value="">All projects</option>{(opts.data?.projects ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Select></label>}
                    {supports("team_id") && <label className="text-xs text-slate-600">Team<br /><Select aria-label="Team" value={v.team_id} onChange={(e) => set({ team_id: e.target.value, employee_id: "" })}><option value="">All teams</option>{(opts.data?.teams ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></label>}
                    {supports("employee_id") && <label className="text-xs text-slate-600">Employee<br /><Select aria-label="Employee" value={v.employee_id} onChange={(e) => set({ employee_id: e.target.value })}><option value="">All employees</option>{employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select></label>}
                    {supports("weeks") && <label className="text-xs text-slate-600">Planning window<br /><Select aria-label="Planning window" value={v.weeks || "4"} onChange={(e) => set({ weeks: e.target.value === "4" ? "" : e.target.value })}>{[2, 4, 8, 12].map((n) => <option key={n} value={n}>{n} weeks</option>)}</Select></label>}
                    <div className="ml-auto flex gap-2">
                      <Btn variant="primary" disabled={busy || !!bad || !rep.data} onClick={() => exportAs("csv")}>Export CSV</Btn>
                      <Btn variant="primary" disabled={busy || !!bad || !rep.data} onClick={() => exportAs("pdf")}>Export PDF</Btn>
                    </div>
                  </div>
                  {bad && <div className="mt-3 text-sm text-red-700" role="alert">{bad}</div>}
                </section>
                {bad ? null : rep.error ? <ErrorBox text={rep.error} /> : rep.loading && !rep.data ? <Loading /> : rep.data && (
                  <article aria-label="Report preview">
                    <div className="bg-white border border-slate-200 rounded p-4 mb-4">
                      <h2 className="text-xl font-semibold">{rep.data.title}</h2>
                      <dl className="text-sm mt-2 grid sm:grid-cols-2 gap-x-6 gap-y-1">
                        <div><dt className="inline font-medium">Reporting period: </dt><dd className="inline">{rep.data.period.label}</dd></div>
                        <div><dt className="inline font-medium">Generated: </dt><dd className="inline">{rep.data.generated_at.replace("T", " ").slice(0, 16)}</dd></div>
                        <div><dt className="inline font-medium">Filters: </dt><dd className="inline">{Object.entries(rep.data.filters).map(([k, x]) => `${k}: ${x}`).join("; ") || "none"}</dd></div>
                        <div><dt className="inline font-medium">Data basis: </dt><dd className="inline">{rep.data.data_basis.demo_tasks ?? 0} demonstration + {rep.data.data_basis.user_entered_tasks ?? 0} user-entered</dd></div>
                      </dl>
                      {rep.data.ignored_filters.length > 0 && <p className="text-xs text-amber-700 mt-2">Not applicable to this report and ignored: {rep.data.ignored_filters.join(", ")}.</p>}
                    </div>
                    {(rep.data.data_basis.demo_tasks ?? 0) > 0 && <DemoBanner />}
                    {rep.data.sections.map((s) => <SectionTable key={s.key} s={s} busy={busy} onCsv={(k) => exportAs("csv", k)} />)}
                    <Card title="KPI definitions"><dl className="text-sm space-y-1">{rep.data.kpi_definitions.map((d, i) => <div key={i}><dt className="inline font-medium">{d.name}: </dt><dd className="inline text-slate-700">{d.formula} <span className="text-slate-500">(source: {d.source})</span></dd></div>)}</dl></Card>
                    <Card title="Data notes and limitations"><ul className="list-disc ml-5 text-sm space-y-1 text-slate-700">{rep.data.data_notes.map((n, i) => <li key={i}>{n}</li>)}</ul></Card>
                  </article>)}
              </>)}
          </div>
        </div>)}
    </div>
  );
}
