import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Select, Table, Td } from "../../components/ui";
import { numText, pctText, statText, statValue } from "../../lib/format";
import { COLORS, Note, Panel, Tile, useProcess } from "./common";
import { Durations } from "./types";

export default function TimeSection({ query }: { query: string }) {
  const st = useProcess<Durations>("durations", query);
  const [which, setWhich] = useState<"median" | "mean">("median");
  return (
    <Panel title="Waiting time, active time and cycle time" state={st}
      hint="Averages and medians appear only with at least 3 observations. Missing timestamps are excluded and counted; recorded zeros are included.">
      {(d) => {
        const cy = d.cycle_time, bd = d.cycle_breakdown, q = d.data_quality;
        const chart = d.stages.map((s) => ({ stage: s.stage, waiting: statValue(s.waiting, which), working: statValue(s.working_span, which), active: statValue(s.active, which) }));
        const anyChart = chart.some((r) => r.waiting !== null || r.working !== null || r.active !== null);
        return (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
              <Tile label="Cycle time (median)" value={cy.sufficient ? `${cy.median_days} days` : cy.n === 0 ? "no data" : `n=${cy.n}: insufficient`} sub={`${cy.n} completed task(s) with both timestamps`} />
              <Tile label="Cycle time (average)" value={cy.sufficient ? `${cy.mean_days} days` : cy.n === 0 ? "no data" : `n=${cy.n}: insufficient`} />
              <Tile label="Waiting share of cycle" value={bd.sufficient ? pctText(bd.mean_waiting_share_pct) : `n=${bd.n}: insufficient`} sub={`mean waiting ${numText(bd.mean_waiting_hours, "h")} vs logged effort ${numText(bd.mean_active_hours, "h")}`} />
              <Tile label="Median wait, all stages" value={statText(d.all_stages_waiting)} sub={`${d.all_stages_waiting.n} completed visits`} />
              <Tile label="Excluded from breakdown" value={bd.excluded_incomplete_history} sub="incomplete stage history" />
            </div>
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-semibold">Waiting versus working versus active time, by stage</h3>
              <label className="text-xs text-slate-600">Show <Select aria-label="Statistic" value={which} onChange={(e) => setWhich(e.target.value as "median" | "mean")}>
                <option value="median">Median</option><option value="mean">Average</option></Select></label>
            </div>
            {anyChart ? (
              <div className="h-72" aria-label="Waiting versus active time chart">
                <ResponsiveContainer>
                  <BarChart data={chart}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="stage" tick={{ fontSize: 11 }} /><YAxis unit=" h" /><Tooltip /><Legend />
                    <Bar dataKey="waiting" name="Waiting (calendar h)" fill={COLORS.waiting} />
                    <Bar dataKey="working" name="Working span (calendar h)" fill={COLORS.working} />
                    <Bar dataKey="active" name="Active, from work logs (effort h)" fill={COLORS.active} />
                  </BarChart>
                </ResponsiveContainer>
              </div>) : <p className="text-sm text-slate-500 py-6">Not enough completed stage visits to chart (need at least {d.meta.min_sample} per stage).</p>}
            <Table head={["Stage", "Visits (done / open)", "Waiting", "Working span", "Active (logged)", "Waiting share of elapsed", "Zero-length waits", "Missing timestamps"]}>
              {d.stages.map((s) => (
                <tr key={s.stage_id}>
                  <Td>{s.stage}</Td><Td>{s.visits_completed} / {s.visits_open}</Td>
                  <Td>{statText(s.waiting, which)}</Td><Td>{statText(s.working_span, which)}</Td><Td>{statText(s.active, which)}</Td>
                  <Td>{pctText(s.waiting_share_of_elapsed_pct)}</Td><Td>{s.waiting.zero_duration ?? 0}</Td><Td>{s.waiting.missing ?? 0} missing</Td>
                </tr>))}
            </Table>
            <div className="mt-4 rounded border border-slate-200 bg-slate-50 p-3 text-sm" aria-label="Data quality">
              <div className="font-medium mb-1">Data quality</div>
              <ul className="list-disc ml-5 space-y-0.5 text-slate-700">
                <li>{q.completed_visits} completed stage visits; {q.completed_visits_missing_work_start} with no recorded work start (excluded, not treated as zero).</li>
                <li>{q.zero_length_waits} recorded zero-length wait(s) (included as real values).</li>
                <li>{q.completed_visits_without_work_logs} completed visit(s) with no matching work logs (excluded from active time); {q.unattributed_log_hours} h of work logs could not be matched to a visit.</li>
                <li>{q.open_visits_waiting} open visit(s) still waiting (reported as current queue, not in completed averages).</li>
                <li>{cy.completed_missing_timestamps} completed task(s) lacking a start or completion time; {cy.partial_stage_history} completed with only some stages recorded.</li>
              </ul>
            </div>
            <Note>{d.definitions.limitation}</Note>
          </>);
      }}
    </Panel>
  );
}
