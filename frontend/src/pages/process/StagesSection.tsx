import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import DemoBanner from "../../components/DemoBanner";
import { Table, Td } from "../../components/ui";
import { statText } from "../../lib/format";
import FlowDiagram from "./FlowDiagram";
import { COLORS, Note, Panel, Pill, Tile, useProcess } from "./common";
import { Flow, Overview } from "./types";

export function OverviewSection({ query }: { query: string }) {
  const st = useProcess<Overview>("overview", query);
  return (
    <Panel title="Process overview" state={st} hint="Where tasks are right now, by workflow stage (a snapshot as of today).">
      {(o) => {
        const t = o.totals; const comp = o.meta.data_composition;
        return (
          <>
            {comp.demo_tasks > 0 && <DemoBanner />}
            <p className="text-xs text-slate-500 mb-3">{o.tasks_in_scope} task(s) in scope: {comp.demo_tasks} demonstration + {comp.user_entered_tasks} user-entered. Archived records are excluded.</p>
            <div className="grid grid-cols-2 md:grid-cols-6 gap-3 mb-4">
              <Tile label="Not started" value={t.not_started} sub="no stage record yet" />
              <Tile label="Waiting" value={t.waiting} sub="in a queue, work not started" tone="text-amber-600" />
              <Tile label="In progress" value={t.in_progress} sub="work started" tone="text-sky-600" />
              <Tile label="Blocked" value={t.blocked} sub="status Blocked" tone="text-red-600" />
              <Tile label="Completed" value={t.completed} tone="text-emerald-600" />
              <Tile label="Untracked" value={t.untracked} sub="open, no stage record" />
            </div>
            <div className="grid lg:grid-cols-2 gap-4">
              <div>
                <h3 className="text-sm font-semibold mb-2">Workflow stage distribution (tasks in each stage now)</h3>
                <div className="h-64" aria-label="Stage distribution chart">
                  <ResponsiveContainer>
                    <BarChart data={o.stages}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="stage" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
                      <Bar dataKey="waiting" name="Waiting" stackId="a" fill={COLORS.waiting} />
                      <Bar dataKey="in_progress" name="In progress" stackId="a" fill={COLORS.progress} />
                      <Bar dataKey="blocked" name="Blocked" stackId="a" fill={COLORS.blocked} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div>
                <h3 className="text-sm font-semibold mb-2">By stage</h3>
                <Table head={["Stage", "Waiting", "In progress", "Blocked", "In stage", "Stage passes completed"]}>
                  {o.stages.map((s) => (
                    <tr key={s.stage_id}><Td>{s.stage}{!s.is_active && " (inactive)"}</Td><Td>{s.waiting}</Td><Td>{s.in_progress}</Td><Td>{s.blocked}</Td><Td>{s.in_stage}</Td><Td>{s.visits_completed}</Td></tr>))}
                </Table>
              </div>
            </div>
            <h3 className="text-sm font-semibold mt-5 mb-2">Blocked tasks</h3>
            {o.blocked_tasks.length === 0 ? <p className="text-sm text-slate-500">No blocked tasks in scope.</p> : (
              <Table head={["Task", "Project", "Stage", "Assignee", "Blocked for", ""]}>
                {o.blocked_tasks.map((b) => (
                  <tr key={b.task_id}><Td><Link className="text-sky-700 hover:underline" to={`/tasks/${b.task_id}`}>#{b.task_id}</Link> {b.title}</Td><Td>{b.project}</Td><Td>{b.stage ?? "no stage record"}</Td>
                    <Td>{b.assignee}</Td><Td>{b.blocked_days === null ? "unknown (no timestamp)" : `${b.blocked_days} days`}</Td><Td>{b.over_threshold && <Pill text="Over threshold" tone="red" />}</Td></tr>))}
              </Table>)}
            <Note>Waiting = open stage visit with no work started. In progress = work started. Stage counts show tasks currently held by the filtered person/team when an employee or team filter is set.</Note>
          </>);
      }}
    </Panel>
  );
}

export function FlowSection({ query }: { query: string }) {
  const st = useProcess<Flow>("flow", query);
  return (
    <Panel title="Task movement across stages" state={st} hint="How tasks actually moved between stages, from recorded stage history.">
      {(f) => (
        <>
          {f.links.length === 0 ? <p className="text-sm text-slate-500">No stage-to-stage movement recorded in this scope.</p> : <FlowDiagram flow={f} />}
          <details className="mt-3"><summary className="text-sm cursor-pointer text-sky-700">Movement table</summary>
            <Table head={["From", "To", "Type", "Moves"]}>
              {f.links.map((l, i) => <tr key={i}><Td>{l.from_stage}</Td><Td>{l.to_stage}</Td><Td>{l.kind}</Td><Td>{l.count}</Td></tr>)}
            </Table></details>
          <Note>{f.definition} {f.started_tasks} task(s) started, {f.completed_tasks} completed.</Note>
        </>)}
    </Panel>
  );
}

export { statText };
