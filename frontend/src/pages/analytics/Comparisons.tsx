import { Link } from "react-router-dom";
import { Card, Table, Td } from "../../components/ui";
import { cell } from "./prep";
import { Analytics, Metric } from "./types";

const m = (x: Metric, unit = "") => (x.value === null ? "n/a" : `${x.value}${unit}${x.low_sample ? " *" : ""}`);

export default function Comparisons({ a }: { a: Analytics }) {
  return (
    <>
      <Card title="Project comparison">
        {a.projects.length === 0 ? <p className="text-sm text-slate-500">No projects with tasks in scope.</p> : (
          <Table head={["Project", "Status", "Tasks", "Progress", "Open", "Overdue", "Blocked", "Completed in period", "On-time", "Median cycle (days)", "Rework", "Rework rate"]}>
            {a.projects.map((p) => (
              <tr key={p.project_id}><Td><Link className="text-sky-700 hover:underline" to={`/projects/${p.project_id}`}>{p.code}</Link> {p.name}</Td><Td>{p.status}</Td><Td>{p.tasks}</Td>
                <Td>{cell(p.progress_pct, "%")}</Td><Td>{p.open}</Td><Td>{p.overdue}</Td><Td>{p.blocked}</Td><Td>{p.completed_in_period}</Td><Td>{m(p.on_time, "%")}</Td>
                <Td>{p.cycle_days.value === null ? "n/a" : p.cycle_days.value}</Td><Td>{p.rework_records}</Td><Td>{m(p.rework_rate, "%")}</Td></tr>))}
          </Table>)}
        <p className="text-xs text-slate-500 mt-2">* fewer than {a.meta.min_sample} observations. n/a = not enough data. Open, overdue and blocked are as of the end of the period.</p>
      </Card>
      <Card title="Team comparison (by task owner's team)">
        {a.teams.length === 0 ? <p className="text-sm text-slate-500">No tasks in scope.</p> : (
          <Table head={["Team", "Tasks", "Progress", "Open", "Overdue", "Blocked", "Completed in period", "On-time", "Median cycle (days)", "Median wait (h)", "Planned utilisation"]}>
            {a.teams.map((t) => (
              <tr key={String(t.team_id)}><Td>{t.team}</Td><Td>{t.tasks}</Td><Td>{cell(t.progress_pct, "%")}</Td><Td>{t.open}</Td><Td>{t.overdue}</Td><Td>{t.blocked}</Td><Td>{t.completed_in_period}</Td>
                <Td>{m(t.on_time, "%")}</Td><Td>{t.cycle_days.value === null ? "n/a" : t.cycle_days.value}</Td><Td>{t.wait_hours.value === null ? "n/a" : t.wait_hours.value}</Td>
                <Td>{t.planned_utilisation_pct === null ? "n/a" : `${t.planned_utilisation_pct}%`}</Td></tr>))}
          </Table>)}
        <p className="text-xs text-slate-500 mt-2">Tasks are attributed to the owner's current team; past owners are not recorded. Median wait is for stage visits handled by the team.</p>
      </Card>
    </>
  );
}
