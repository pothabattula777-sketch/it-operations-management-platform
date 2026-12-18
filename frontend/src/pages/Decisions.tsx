import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { canReviewDecisions, useAuth } from "../auth";
import DemoBanner from "../components/DemoBanner";
import FormModal from "../components/FormModal";
import { useToast } from "../components/Toast";
import { Card, ErrorBox, Loading, Select } from "../components/ui";
import { buildQuery } from "../lib/format";
import { useLoad } from "../hooks";
import RecommendationCard from "./decisions/RecommendationCard";
import ScanPanel from "./decisions/ScanPanel";
import { DecisionList, Rec, RulesInfo, SEVERITIES } from "./decisions/types";
import { Pill } from "./process/common";

const KEYS = ["severity", "status", "category", "project_id", "team_id", "q", "include_resolved"] as const;
const TONE: Record<string, "red" | "amber" | "purple" | "slate"> = { Critical: "red", High: "amber", Medium: "purple", Low: "slate" };

export default function DecisionsPage() {
  const { user } = useAuth(); const toast = useToast();
  const canReview = canReviewDecisions(user?.role);
  const [sp, setSp] = useSearchParams();
  const v = Object.fromEntries(KEYS.map((k) => [k, sp.get(k) ?? ""])) as Record<(typeof KEYS)[number], string>;
  const set = (patch: Partial<typeof v>) => { const n = new URLSearchParams(sp); Object.entries(patch).forEach(([k, x]) => (x ? n.set(k, x as string) : n.delete(k))); setSp(n, { replace: true }); };
  const [reviewing, setReviewing] = useState<null | { rec: Rec; status: "Open" | "Acknowledged" | "Actioned" | "Dismissed" }>(null);
  const list = useLoad<DecisionList>(`/decisions${buildQuery(v)}`);
  const all = useLoad<DecisionList>("/decisions");               // unfiltered, for the severity summary and the filter options
  const rules = useLoad<RulesInfo>("/decisions/rules");
  const opts = useLoad<{ projects: { id: number; code: string }[]; teams: { id: number; name: string }[] }>("/process/filters");
  const refresh = () => { list.reload(); all.reload(); };
  const sum = all.data?.summary;
  const categories = Object.keys(sum?.by_category ?? {});
  const active = KEYS.some((k) => v[k]);
  const everScanned = !!(all.data?.last_scan);

  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Decision Support</h1>
      <p className="text-sm text-slate-500 mb-3">Rule-based recommendations from recorded data. Each lists its evidence, the KPI and formula, why it matters and a suggested action.</p>
      <div className="mb-4 rounded border border-sky-200 bg-sky-50 px-4 py-2 text-sm text-sky-900" role="note">
        Recommendations are advisory. Nothing is changed automatically: assignments, task statuses and project data stay as they are until a person changes them. There is no machine learning or prediction; every rule is a stated threshold.
      </div>
      <ScanPanel scan={all.data?.last_scan ?? null} rules={rules.data} canRun={canReview} onDone={refresh} />
      {all.error ? <ErrorBox text={all.error} /> : all.loading && !all.data ? <Loading /> : (
        <>
          {all.data?.items.some((i) => i.is_demo) && <DemoBanner />}
          <div className="flex flex-wrap gap-2 mb-3" aria-label="Severity summary">
            {SEVERITIES.map((s) => (
              <button key={s} onClick={() => set({ severity: v.severity === s ? "" : s })} aria-pressed={v.severity === s}
                className={`border rounded px-3 py-1.5 text-sm bg-white hover:bg-slate-50 ${v.severity === s ? "border-sky-500" : "border-slate-200"}`}>
                <Pill text={s} tone={TONE[s]} /> <span className="font-semibold ml-1">{sum?.by_severity[s] ?? 0}</span></button>))}
            <span className="text-xs text-slate-500 self-center">{sum?.total ?? 0} active recommendation(s)</span>
          </div>
          <div className="flex flex-wrap gap-3 mb-4 items-center">
            <input className="border border-slate-300 rounded px-3 py-1.5 text-sm w-56" placeholder="Search issue or item" aria-label="Search recommendations" value={v.q} onChange={(e) => set({ q: e.target.value })} />
            <Select aria-label="Status" value={v.status} onChange={(e) => set({ status: e.target.value })}><option value="">Open and in review</option>{["Open", "Acknowledged", "Actioned", "Dismissed", "Resolved"].map((s) => <option key={s}>{s}</option>)}</Select>
            <Select aria-label="Category" value={v.category} onChange={(e) => set({ category: e.target.value })}><option value="">All categories</option>{categories.map((c) => <option key={c}>{c}</option>)}</Select>
            <Select aria-label="Project" value={v.project_id} onChange={(e) => set({ project_id: e.target.value })}><option value="">All projects</option>{(opts.data?.projects ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Select>
            <Select aria-label="Team" value={v.team_id} onChange={(e) => set({ team_id: e.target.value })}><option value="">All teams</option>{(opts.data?.teams ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>
            <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={v.include_resolved === "true"} onChange={(e) => set({ include_resolved: e.target.checked ? "true" : "" })} />Include resolved</label>
            {active && <button className="text-sm text-sky-700 underline" onClick={() => setSp({}, { replace: true })}>Clear filters</button>}
          </div>
          {list.error ? <ErrorBox text={list.error} /> : list.loading && !list.data ? <Loading /> : list.data && (
            list.data.items.length === 0 ? (
              <Card><p className="text-sm text-slate-600 py-4 text-center" role="status">
                {!everScanned ? (canReview ? "No analysis has been run yet. Use Run analysis to evaluate the rules against the current data." : "No analysis has been run yet. Ask an Administrator, Project Manager or Operations Manager to run it.")
                  : active ? "No recommendations match these filters." : "The last analysis found nothing that crosses the thresholds."}</p></Card>
            ) : list.data.items.map((r) => <RecommendationCard key={r.id} r={r} canReview={canReview} onReview={(rec, status) => setReviewing({ rec, status })} />))}
          <Card title="How the rules work">
            {rules.data && (<>
              <ul className="list-disc ml-5 text-sm mb-3">{rules.data.principles.map((p, i) => <li key={i}>{p}</li>)}</ul>
              <details><summary className="text-sm cursor-pointer text-sky-700">Rule catalogue ({rules.data.rules.length} rules)</summary>
                <div className="overflow-x-auto mt-2"><table className="min-w-full text-xs"><thead className="bg-slate-100"><tr><th className="px-2 py-1 text-left">Rule</th><th className="px-2 py-1 text-left">Category</th><th className="px-2 py-1 text-left">Triggers when</th><th className="px-2 py-1 text-left">Severity</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">{rules.data.rules.map((r) => <tr key={r.code}><td className="px-2 py-1 align-top">{r.name}</td><td className="px-2 py-1 align-top">{r.category}</td><td className="px-2 py-1">{r.when}</td><td className="px-2 py-1">{r.severity}</td></tr>)}</tbody></table></div></details></>)}
          </Card>
        </>)}
      {reviewing && (
        <FormModal title={`${reviewing.status === "Open" ? "Reopen" : reviewing.status === "Actioned" ? "Mark as actioned" : reviewing.status === "Dismissed" ? "Dismiss" : "Acknowledge"}: ${reviewing.rec.issue}`}
          submitLabel="Save review" onClose={() => setReviewing(null)}
          fields={[{ name: "note", label: reviewing.status === "Dismissed" ? "Reason for dismissing" : "Note (optional)", type: "textarea", required: reviewing.status === "Dismissed",
            help: reviewing.status === "Dismissed" ? "A reason is required and is recorded with your name." : "Recorded with your name and the date." }]}
          onSubmit={async (p) => {
            await api(`/decisions/${reviewing.rec.id}/review`, { method: "POST", body: { status: reviewing.status, note: p.note } });
            toast("success", `Recommendation ${reviewing.status === "Open" ? "reopened" : reviewing.status.toLowerCase()}`); setReviewing(null); refresh();
          }} />)}
    </div>
  );
}
