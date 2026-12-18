import { useState } from "react";
import { Table, Td } from "../../components/ui";
import { numText, statText } from "../../lib/format";
import { Note, Panel, Pill, useProcess } from "./common";
import { Framework } from "./types";

const STEPS = ["Define", "Measure", "Analyse", "Improve", "Control"] as const;
const STATUS_TONE: Record<string, string> = { signal: "border-amber-300 bg-amber-50", "no signal": "border-emerald-200 bg-emerald-50", "insufficient data": "border-slate-200 bg-slate-50" };

export default function FrameworkSection({ query }: { query: string }) {
  const st = useProcess<Framework>("framework", query);
  const [step, setStep] = useState<(typeof STEPS)[number]>("Define");
  return (
    <Panel title="Lean and DMAIC view" state={st} hint="Operations-management lenses applied to the measured results above. Nothing here is a validated improvement.">
      {(f) => {
        const d = f.dmaic;
        return (
          <>
            <h3 className="text-sm font-semibold mb-2">Lean waste indicators</h3>
            <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-3 mb-5">
              {f.lean.map((l) => (
                <div key={l.waste} className={`border rounded p-3 text-sm ${STATUS_TONE[l.status]}`} aria-label={`Lean ${l.waste}`}>
                  <div className="flex justify-between gap-2"><span className="font-semibold">{l.waste}</span><span className="text-xs uppercase tracking-wide">{l.status}</span></div>
                  <div className="text-xs text-slate-600 mt-1">{l.metric}: <strong>{numText(l.value, l.unit)}</strong></div>
                  <div className="text-xs text-slate-700 mt-1">{l.evidence}</div>
                </div>))}
            </div>
            <h3 className="text-sm font-semibold mb-2">DMAIC</h3>
            <div role="tablist" aria-label="DMAIC phases" className="flex gap-1 border-b border-slate-200 mb-3">
              {STEPS.map((s) => (
                <button key={s} role="tab" aria-selected={step === s} onClick={() => setStep(s)}
                  className={`px-4 py-2 text-sm border-b-2 -mb-px ${step === s ? "border-sky-500 font-medium" : "border-transparent text-slate-500 hover:text-slate-800"}`}>{s}</button>))}
            </div>
            <div role="tabpanel" aria-label={step} className="text-sm">
              {step === "Define" && (<div className="space-y-1">
                <p><strong>Process:</strong> {d.define.process}</p><p><strong>Scope:</strong> {d.define.scope}</p>
                <p><strong>Question:</strong> {d.define.problem_statement}</p>
                <p><strong>Data basis:</strong> {d.define.data_basis.demo_tasks} demonstration task(s), {d.define.data_basis.user_entered_tasks} user-entered.</p></div>)}
              {step === "Measure" && (<Table head={["Metric", "Value", "n", "Formula"]}>
                {d.measure.metrics.map((m) => <tr key={m.metric}><Td>{m.metric}</Td><Td>{m.sufficient ? numText(m.value, m.unit) : "insufficient data"}</Td><Td>{m.n}</Td><Td>{m.formula}</Td></tr>)}</Table>)}
              {step === "Analyse" && (<div className="space-y-2">
                {d.analyse.top_bottleneck ? (<div><strong>Highest-ranked flagged stage: {d.analyse.top_bottleneck.stage}</strong>
                  <ul className="list-disc ml-5">{d.analyse.top_bottleneck.reasons.map((r) => <li key={r.kind}>{r.text}</li>)}</ul></div>) : <p>No stage crossed a bottleneck threshold in this scope.</p>}
                {d.analyse.root_cause_evidence && (<div className="border border-slate-200 rounded p-3 bg-slate-50">
                  <div className="font-medium">Evidence to check for {d.analyse.root_cause_evidence.stage} ({d.analyse.root_cause_evidence.team})</div>
                  <div>{d.analyse.root_cause_evidence.distinct_handlers} distinct handler(s); {d.analyse.root_cause_evidence.open_records} open record(s), {numText(d.analyse.root_cause_evidence.open_records_per_handler)} per handler.</div>
                  <div className="text-xs text-amber-800 mt-1">{d.analyse.root_cause_evidence.caveat}</div></div>)}
                {d.analyse.rework_pareto && <p>Largest rework reasons: {d.analyse.rework_pareto.map((r) => `${r.reason} (${r.count})`).join(", ")}.</p>}
                <p className="text-xs text-slate-500">{d.analyse.note}</p></div>)}
              {step === "Improve" && (<div>
                {d.improve.opportunities.length === 0 ? <p>No improvement opportunities are suggested because no stage crossed a threshold.</p> : (
                  <ul className="space-y-2">{d.improve.opportunities.map((o, i) => (
                    <li key={i} className="border border-slate-200 rounded p-3"><div className="flex justify-between gap-2"><strong>{o.area}</strong><Pill text="Hypothesis" tone="amber" /></div>
                      <div>{o.opportunity}</div><div className="text-xs text-slate-500 mt-1">Triggered by: {o.trigger}</div>
                      <div className="text-xs text-amber-800 mt-1">{o.status}</div></li>))}</ul>)}
                <p className="text-xs text-slate-500 mt-2">{d.improve.note}</p></div>)}
              {step === "Control" && (<div>
                <Table head={["Metric to monitor", "Baseline now", "Watch for"]}>
                  {d.control.monitor.map((c) => <tr key={c.metric}><Td>{c.metric}</Td><Td>{numText(c.baseline, c.unit)}</Td><Td>{c.watch}</Td></tr>)}</Table>
                <p className="text-xs text-slate-500 mt-2">{d.control.note}</p></div>)}
            </div>
            <Note>{f.six_sigma_statement}</Note>
          </>);
      }}
    </Panel>
  );
}

export { statText };
