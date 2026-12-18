import { Link } from "react-router-dom";
import { Bar, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis, BarChart } from "recharts";
import { Table, Td } from "../../components/ui";
import { numText, pctText, statText } from "../../lib/format";
import { Note, Panel, Pill, Tile, useProcess } from "./common";
import { Rework } from "./types";

export default function ReworkSection({ query }: { query: string }) {
  const st = useProcess<Rework>("rework", query);
  return (
    <Panel title="Rework analysis" state={st} hint="From recorded rework events: where problems were found, where work was sent back to, and why.">
      {(r) => {
        const t = r.totals;
        return (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-4">
              <Tile label="Rework records" value={t.records} sub={`${t.tasks_with_rework} task(s)`} />
              <Tile label="Rework rate" value={pctText(t.rework_rate_pct)} sub={t.completed_tasks ? `${t.completed_tasks_with_rework} of ${t.completed_tasks} completed tasks` : "no completed tasks"} />
              <Tile label="Rework effort" value={numText(t.rework_hours_total, "h")} sub={`median per record: ${statText(t.rework_hours)}`} />
              <Tile label="Median resolution time" value={statText(t.resolution_hours)} sub={`${t.resolution_hours.unresolved} unresolved`} />
              <Tile label="Recurring stages" value={r.recurring_stages.length} sub={r.recurring_stages.join(", ") || "none"} tone={r.recurring_stages.length ? "text-amber-600" : ""} />
            </div>
            <div className="grid lg:grid-cols-2 gap-4">
              <div>
                <h3 className="text-sm font-semibold mb-2">Pareto of rework reasons</h3>
                {r.pareto.supported ? (
                  <div className="h-64" aria-label="Rework Pareto chart">
                    <ResponsiveContainer>
                      <ComposedChart data={r.pareto.rows}>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="reason" tick={{ fontSize: 10 }} interval={0} />
                        <YAxis yAxisId="l" allowDecimals={false} /><YAxis yAxisId="r" orientation="right" domain={[0, 100]} unit="%" /><Tooltip /><Legend />
                        <Bar yAxisId="l" dataKey="count" name="Records" fill="#a855f7" />
                        <Line yAxisId="r" dataKey="cumulative_pct" name="Cumulative %" stroke="#0f172a" dot />
                        <ReferenceLine yAxisId="r" y={r.pareto.cutoff_pct} stroke="#ef4444" strokeDasharray="4 4" />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>) : <div className="border border-amber-200 bg-amber-50 text-amber-900 text-sm rounded p-3" role="status">{r.pareto.unsupported_reason}</div>}
                {r.pareto.supported && (
                  <Table head={["Reason", "Records", "Share", "Cumulative", ""]}>
                    {r.pareto.rows.map((x) => <tr key={x.reason}><Td>{x.reason}</Td><Td>{x.count}</Td><Td>{x.share_pct}%</Td><Td>{x.cumulative_pct}%</Td><Td>{x.vital_few && <Pill text="Vital few" tone="purple" />}</Td></tr>)}
                  </Table>)}
                {r.pareto.supported && <Note>Rows marked High are the reasons that together account for the first {r.pareto.cutoff_pct}% of records.</Note>}
              </div>
              <div>
                <h3 className="text-sm font-semibold mb-2">Rework by workflow stage</h3>
                <div className="h-64" aria-label="Rework by stage chart">
                  <ResponsiveContainer>
                    <BarChart data={r.by_stage}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="stage" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
                      <Bar dataKey="raised" name="Raised from stage" fill="#a855f7" /><Bar dataKey="returned_to" name="Sent back to stage" fill="#94a3b8" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <Table head={["Stage", "Raised", "Sent back to", "Raised per 100 completed visits", ""]}>
                  {r.by_stage.map((s) => <tr key={s.stage_id}><Td>{s.stage}</Td><Td>{s.raised}</Td><Td>{s.returned_to}</Td><Td>{numText(s.raised_per_100_completed_visits)}</Td><Td>{s.recurring && <Pill text="Recurring" tone="amber" />}</Td></tr>)}
                </Table>
              </div>
            </div>
            <div className="grid lg:grid-cols-2 gap-4 mt-5">
              <div>
                <h3 className="text-sm font-semibold mb-2">By project</h3>
                {r.by_project.length === 0 ? <p className="text-sm text-slate-500">No rework recorded.</p> : (
                  <Table head={["Project", "Records", "Tasks", "Rate", "Rework h"]}>
                    {r.by_project.map((p) => <tr key={p.project_id}><Td>{p.code}</Td><Td>{p.records}</Td><Td>{p.tasks_with_rework}</Td><Td>{pctText(p.rate_pct)}</Td><Td>{p.rework_hours}</Td></tr>)}
                  </Table>)}
              </div>
              <div>
                <h3 className="text-sm font-semibold mb-2">By task (most rework first)</h3>
                {r.by_task.length === 0 ? <p className="text-sm text-slate-500">No rework recorded.</p> : (
                  <Table head={["Task", "Project", "Records", "Rework h", "Reasons"]}>
                    {r.by_task.slice(0, 10).map((x) => <tr key={x.task_id}><Td><Link className="text-sky-700 hover:underline" to={`/tasks/${x.task_id}`}>#{x.task_id}</Link> {x.title}{x.repeated && " (repeated)"}</Td><Td>{x.project}</Td><Td>{x.records}</Td><Td>{x.rework_hours}</Td><Td>{x.reasons.join(", ")}</Td></tr>)}
                  </Table>)}
              </div>
            </div>
          </>);
      }}
    </Panel>
  );
}
