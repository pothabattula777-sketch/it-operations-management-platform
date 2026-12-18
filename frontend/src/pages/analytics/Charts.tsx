import { ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Table, Td } from "../../components/ui";
import { cell, effortRows, hasAny, trendRows } from "./prep";
import { Analytics } from "./types";

const C = { created: "#94a3b8", completed: "#34d399", ontime: "#6366f1", backlog: "#0ea5e9", overdue: "#f59e0b", blocked: "#ef4444", cycle: "#6366f1", wait: "#f59e0b",
  rework: "#a855f7", capacity: "#cbd5e1", logged: "#0ea5e9" };
const PALETTE = ["#0ea5e9", "#6366f1", "#34d399", "#f59e0b", "#ef4444", "#a855f7", "#14b8a6", "#64748b"];

// hollow marker = fewer than the minimum observations (low sample)
const dot = (lowKey: string, color: string) => (p: { cx?: number; cy?: number; payload?: Record<string, unknown>; index?: number }) =>
  p.cx == null || p.cy == null || p.payload == null ? <g key={`d${p.index}`} /> :
    <circle key={`d${p.index}`} cx={p.cx} cy={p.cy} r={4} fill={p.payload[lowKey] ? "#fff" : color} stroke={color} strokeWidth={2} />;

function ChartCard({ title, caption, empty, children, table, label }: { title: string; caption: string; empty?: string | null; children: ReactNode; table: ReactNode; label: string }) {
  return (
    <Card title={title}>
      <p className="text-xs text-slate-500 -mt-2 mb-2">{caption}</p>
      {empty ? <p className="text-sm text-slate-500 py-8 text-center" role="status">{empty}</p> : <div className="h-64" aria-label={label}><ResponsiveContainer>{children as React.ReactElement}</ResponsiveContainer></div>}
      <details className="mt-2"><summary className="text-xs cursor-pointer text-sky-700">Data table</summary><div className="mt-2">{table}</div></details>
    </Card>
  );
}

export default function Charts({ a }: { a: Analytics }) {
  const rows = trendRows(a.trends);
  const g = a.meta.period.granularity;
  const lowNote = `Hollow markers have fewer than ${a.meta.min_sample} observations. A gap means no data for that period (not zero).`;
  const progressRows = a.trends.map((t, i) => ({ period: t.period, ...Object.fromEntries(a.project_trends.map((p) => [p.code, p.points[i]?.progress_pct ?? null])) }));
  return (
    <div className="grid xl:grid-cols-2 gap-x-4">
      <ChartCard title="Task completion trend" label="Task completion trend chart" caption={`Tasks created and completed per ${g}, with the on-time completion rate. ${lowNote}`}
        empty={rows.some((r) => r.created + r.completed > 0) ? null : "No tasks were created or completed in this period."}
        table={<Table head={["Period", "Created", "Completed", "On-time %", "n"]}>{rows.map((r) => <tr key={r.period}><Td>{r.period}{r.partial && " (partial)"}</Td><Td>{r.created}</Td><Td>{r.completed}</Td><Td>{cell(r.on_time, "%")}{r.on_time_low && " (low sample)"}</Td><Td>{r.on_time_n}</Td></tr>)}</Table>}>
        <ComposedChart data={rows}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="period" tick={{ fontSize: 10 }} /><YAxis yAxisId="l" allowDecimals={false} />
          <YAxis yAxisId="r" orientation="right" domain={[0, 100]} unit="%" /><Tooltip /><Legend />
          <Bar yAxisId="l" dataKey="created" name="Created" fill={C.created} /><Bar yAxisId="l" dataKey="completed" name="Completed" fill={C.completed} />
          <Line isAnimationActive={false} yAxisId="r" dataKey="on_time" name="On-time %" stroke={C.ontime} dot={dot("on_time_low", C.ontime)} connectNulls={false} /></ComposedChart>
      </ChartCard>

      <ChartCard title="Backlog, overdue and blocked tasks" label="Backlog trend chart" caption={`Open, overdue and blocked tasks at the end of each ${g}, rebuilt from task and status-change timestamps. Periods before the first record are blank.`}
        empty={hasAny(rows, ["backlog", "overdue", "blocked"]) ? null : "No task records exist yet for this period."}
        table={<Table head={["Period", "Backlog", "Overdue", "Blocked"]}>{rows.map((r) => <tr key={r.period}><Td>{r.period}</Td><Td>{cell(r.backlog)}</Td><Td>{cell(r.overdue)}</Td><Td>{cell(r.blocked)}</Td></tr>)}</Table>}>
        <LineChart data={rows}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="period" tick={{ fontSize: 10 }} /><YAxis allowDecimals={false} /><Tooltip /><Legend />
          <Line isAnimationActive={false} dataKey="backlog" name="Backlog" stroke={C.backlog} connectNulls={false} /><Line isAnimationActive={false} dataKey="overdue" name="Overdue" stroke={C.overdue} connectNulls={false} />
          <Line isAnimationActive={false} dataKey="blocked" name="Blocked" stroke={C.blocked} connectNulls={false} /></LineChart>
      </ChartCard>

      <ChartCard title="Cycle time and waiting time" label="Cycle and waiting time chart" caption={`Median cycle time (days, by completion ${g}) and median waiting time per stage visit (hours, by entry ${g}). ${lowNote}`}
        empty={hasAny(rows, ["cycle", "wait"]) ? null : "No completed tasks or stage visits in this period."}
        table={<Table head={["Period", "Cycle (days)", "n", "Waiting (h)", "n"]}>{rows.map((r) => <tr key={r.period}><Td>{r.period}</Td><Td>{cell(r.cycle)}{r.cycle_low && " (low sample)"}</Td><Td>{r.cycle_n}</Td><Td>{cell(r.wait)}{r.wait_low && " (low sample)"}</Td><Td>{r.wait_n}</Td></tr>)}</Table>}>
        <LineChart data={rows}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="period" tick={{ fontSize: 10 }} /><YAxis yAxisId="l" unit=" d" /><YAxis yAxisId="r" orientation="right" unit=" h" /><Tooltip /><Legend />
          <Line isAnimationActive={false} yAxisId="l" dataKey="cycle" name="Cycle time (days)" stroke={C.cycle} dot={dot("cycle_low", C.cycle)} connectNulls={false} />
          <Line isAnimationActive={false} yAxisId="r" dataKey="wait" name="Waiting time (hours)" stroke={C.wait} dot={dot("wait_low", C.wait)} connectNulls={false} /></LineChart>
      </ChartCard>

      <ChartCard title="Rework trend" label="Rework trend chart" caption={`Rework records reported per ${g} and the share of tasks completed in the period that needed rework. ${lowNote}`}
        empty={rows.some((r) => r.rework > 0 || r.rework_rate !== null) ? null : "No rework recorded in this period."}
        table={<Table head={["Period", "Records", "Rework rate %", "Completed n"]}>{rows.map((r) => <tr key={r.period}><Td>{r.period}</Td><Td>{r.rework}</Td><Td>{cell(r.rework_rate, "%")}{r.rework_rate_low && " (low sample)"}</Td><Td>{r.rework_rate_n}</Td></tr>)}</Table>}>
        <ComposedChart data={rows}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="period" tick={{ fontSize: 10 }} /><YAxis yAxisId="l" allowDecimals={false} /><YAxis yAxisId="r" orientation="right" domain={[0, 100]} unit="%" /><Tooltip /><Legend />
          <Bar yAxisId="l" dataKey="rework" name="Rework records" fill={C.rework} /><Line isAnimationActive={false} yAxisId="r" dataKey="rework_rate" name="Rework rate %" stroke="#0f172a" dot={dot("rework_rate_low", "#0f172a")} connectNulls={false} /></ComposedChart>
      </ChartCard>

      <ChartCard title="Project performance over time" label="Project progress trend chart" caption="Share of each project's tasks completed by the end of each period (completed / created so far). Blank until a project has its first task."
        empty={a.project_trends.length ? null : "No projects with tasks in scope."}
        table={<Table head={["Period", ...a.project_trends.map((p) => p.code)]}>{progressRows.map((r) => <tr key={String(r.period)}><Td>{String(r.period)}</Td>{a.project_trends.map((p) => <Td key={p.code}>{cell((r as unknown as Record<string, number | null>)[p.code], "%")}</Td>)}</tr>)}</Table>}>
        <LineChart data={progressRows}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="period" tick={{ fontSize: 10 }} /><YAxis domain={[0, 100]} unit="%" /><Tooltip /><Legend />
          {a.project_trends.map((p, i) => <Line isAnimationActive={false} key={p.code} dataKey={p.code} stroke={PALETTE[i % PALETTE.length]} connectNulls={false} />)}</LineChart>
      </ChartCard>

      <ChartCard title="Logged effort against capacity (weekly)" label="Logged effort chart" caption="Hours logged versus capacity records, only for weeks that have capacity records. Recorded effort, not productivity."
        empty={a.capacity.effort_vs_capacity.points.some((p) => p.has_capacity_data || p.logged_hours > 0) ? null : "No work logs or capacity records in this period."}
        table={<Table head={["Week starting", "Capacity h", "Logged h", "Logged / capacity", "People with capacity record"]}>{effortRows(a.capacity.effort_vs_capacity.points).map((r) => <tr key={r.week}><Td>{r.week}</Td><Td>{cell(r.capacity)}</Td><Td>{r.logged}</Td><Td>{cell(r.util, "%")}</Td><Td>{r.people}</Td></tr>)}</Table>}>
        <ComposedChart data={effortRows(a.capacity.effort_vs_capacity.points)}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="week" tick={{ fontSize: 10 }} /><YAxis unit=" h" /><Tooltip /><Legend />
          <Bar dataKey="capacity" name="Capacity (h)" fill={C.capacity} /><Bar dataKey="logged" name="Logged (h)" fill={C.logged} /></ComposedChart>
      </ChartCard>

      <ChartCard title="Planned utilisation by employee" label="Planned utilisation chart" caption={`Remaining hours of owned open tasks due within ${a.capacity.planned.weeks} weeks against capacity. Planned load, not productivity. Only people who own open tasks are shown in the chart.`}
        empty={a.capacity.planned.employees.length ? null : "No active employees in scope."}
        table={<Table head={["Employee", "Team", "Capacity h", "Assigned h", "Utilisation", "Status", "Open", "Overdue", "Blocked"]}>{a.capacity.planned.employees.map((e) => <tr key={e.employee_id}><Td>{e.name}</Td><Td>{e.team}</Td><Td>{e.capacity_hours}</Td><Td>{e.assigned_hours}</Td><Td>{cell(e.utilisation_pct, "%")}</Td><Td>{e.status}</Td><Td>{e.open_tasks}</Td><Td>{e.overdue_tasks}</Td><Td>{e.blocked_tasks}</Td></tr>)}</Table>}>
        <BarChart data={a.capacity.planned.employees.filter((e) => e.open_tasks > 0)} layout="vertical" margin={{ left: 30 }}><CartesianGrid strokeDasharray="3 3" horizontal={false} /><XAxis type="number" unit="%" /><YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 11 }} /><Tooltip />
          <ReferenceLine x={a.capacity.planned.thresholds.overloaded_above_pct} stroke="#ef4444" strokeDasharray="4 4" /><Bar dataKey="utilisation_pct" name="Planned utilisation %" fill="#0ea5e9" /></BarChart>
      </ChartCard>

      <ChartCard title="Workload distribution across teams" label="Workload distribution chart" caption="Assigned hours against capacity by team (current plan). A team that owns no tasks shows zero because stage handlers do not own tasks."
        empty={a.capacity.planned.teams.length ? null : "No teams in scope."}
        table={<Table head={["Team", "Members", "Capacity h", "Assigned h", "Utilisation"]}>{a.capacity.planned.teams.map((t) => <tr key={t.team_id}><Td>{t.team}</Td><Td>{t.members}</Td><Td>{t.capacity_hours}</Td><Td>{t.assigned_hours}</Td><Td>{cell(t.utilisation_pct, "%")}</Td></tr>)}</Table>}>
        <BarChart data={a.capacity.planned.teams}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="team" tick={{ fontSize: 10 }} /><YAxis unit=" h" /><Tooltip /><Legend />
          <Bar dataKey="capacity_hours" name="Capacity (h)" fill={C.capacity} /><Bar dataKey="assigned_hours" name="Assigned (h)" fill={C.logged} /></BarChart>
      </ChartCard>
    </div>
  );
}
