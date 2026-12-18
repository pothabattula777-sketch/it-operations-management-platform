import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Table, Td } from "../../components/ui";
import { numText } from "../../lib/format";
import { Note, Panel, Pill, Tile, useProcess } from "./common";
import { Bottlenecks } from "./types";

const PARTS: [string, string, string][] = [["waiting", "Waiting time", "#f59e0b"], ["accumulation", "Work accumulation", "#6366f1"],
  ["blocked", "Blocked tasks", "#f87171"], ["handoffs", "Delayed handoffs", "#14b8a6"], ["rework", "Rework raised", "#a855f7"]];

export default function BottleneckSection({ query }: { query: string }) {
  const st = useProcess<Bottlenecks>("bottlenecks", query);
  return (
    <Panel title="Bottleneck identification" state={st}
      hint="Stages are ranked on measurable indicators; a stage is flagged only when a stated threshold is crossed, and each flag lists its evidence.">
      {(b) => {
        const chart = b.ranking.map((r) => ({ stage: `#${r.rank} ${r.stage}`, ...r.score_breakdown }));
        const hs = b.handoff_summary;
        return (
          <>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
              <Tile label="Stages flagged" value={b.flagged_stages.length} sub={b.flagged_stages.join(", ") || "none"} tone={b.flagged_stages.length ? "text-red-600" : ""} />
              <Tile label="Blocked tasks" value={b.blocked_tasks.length} sub={`${b.blocked_tasks.filter((t) => t.over_threshold).length} beyond threshold`} />
              <Tile label="Cross-team handoffs" value={hs.total} sub={`${hs.rework_returns} are returns for rework`} />
              <Tile label="Delayed handoffs" value={hs.delayed} sub={`waited more than ${b.method.thresholds.handoff_hours} h`} tone={hs.delayed ? "text-amber-600" : ""} />
            </div>
            <h3 className="text-sm font-semibold mb-2">Bottleneck ranking (score = weighted share of each indicator)</h3>
            <div className="h-64" aria-label="Bottleneck ranking chart">
              <ResponsiveContainer>
                <BarChart data={chart} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" domain={[0, 1]} /><YAxis type="category" dataKey="stage" width={170} tick={{ fontSize: 12 }} /><Tooltip /><Legend />
                  {PARTS.map(([k, label, color]) => <Bar key={k} dataKey={k} name={label} stackId="s" fill={color} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-3 mt-3">
              {b.ranking.map((r) => (
                <div key={r.stage_id} className={`border rounded p-3 ${r.flagged ? "border-red-200 bg-red-50/40" : "border-slate-200"}`} aria-label={`Stage ${r.stage}`}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">#{r.rank} {r.stage}</span><span className="text-xs text-slate-500">score {r.score}</span>
                    {r.flagged ? <Pill text="Flagged" tone="red" /> : <span className="text-xs text-slate-500">No threshold crossed</span>}
                  </div>
                  {r.reasons.length > 0 && <ul className="list-disc ml-5 mt-1 text-sm">{r.reasons.map((x) => <li key={x.kind}>{x.text}</li>)}</ul>}
                  {r.data_note && <p className="text-xs text-amber-700 mt-1">{r.data_note}</p>}
                  <div className="text-xs text-slate-600 mt-2 flex flex-wrap gap-x-4 gap-y-1">
                    <span>Median wait: {numText(r.indicators.median_wait_hours, "h")} (n={r.indicators.wait_n})</span>
                    <span>Open now: {r.indicators.wip} ({r.indicators.waiting_now} waiting, {r.indicators.in_progress_now} in progress, {r.indicators.blocked_now} blocked)</span>
                    <span>Oldest queued: {numText(r.indicators.oldest_waiting_hours, "h")}</span>
                    <span>Handoffs in: {r.indicators.handoffs_in} ({r.indicators.delayed_handoffs} delayed)</span>
                    <span>Rework raised: {r.indicators.rework_raised}</span>
                  </div>
                </div>))}
            </div>
            <h3 className="text-sm font-semibold mt-5 mb-2">Delayed handoffs (first {Math.min(10, b.delayed_handoffs.length)} of {hs.delayed})</h3>
            {b.delayed_handoffs.length === 0 ? <p className="text-sm text-slate-500">No handoff exceeded the threshold.</p> : (
              <Table head={["Task", "From", "To", "Teams", "Waited", "Rework return"]}>
                {b.delayed_handoffs.slice(0, 10).map((h, i) => (
                  <tr key={i}><Td><Link className="text-sky-700 hover:underline" to={`/tasks/${h.task_id}`}>#{h.task_id}</Link></Td><Td>{h.from_stage}</Td><Td>{h.to_stage}</Td>
                    <Td>{h.from_team} to {h.to_team}</Td><Td>{h.wait_hours !== null ? `${h.wait_hours} h` : `${h.ongoing_wait_hours} h so far`}</Td><Td>{h.is_rework_return ? "Yes" : "No"}</Td></tr>))}
              </Table>)}
            <Note>{b.method.explanation} Weights: {PARTS.map(([k, l]) => `${l} ${b.method.weights[k]}`).join(", ")}.
              Thresholds: wait ratio at least {b.method.thresholds.wait_ratio}x; at least {b.method.thresholds.wip_min} open records and {Math.round(b.method.thresholds.wip_share * 100)}% share; minimum {b.method.thresholds.min_sample} observations.</Note>
          </>);
      }}
    </Panel>
  );
}
