import { Btn, Select } from "../../components/ui";
import { useLoad } from "../../hooks";
import { FilterOptions } from "./types";

export interface FilterValues { project_id: string; team_id: string; employee_id: string; date_from: string; date_to: string;
  blocked_days: string; handoff_hours: string }
export const EMPTY: FilterValues = { project_id: "", team_id: "", employee_id: "", date_from: "", date_to: "", blocked_days: "", handoff_hours: "" };

export default function FilterBar({ value, onChange, error }: { value: FilterValues; onChange: (patch: Partial<FilterValues>) => void; error: string }) {
  const opts = useLoad<FilterOptions>("/process/filters");
  const employees = (opts.data?.employees ?? []).filter((e) => !value.team_id || String(e.team_id) === value.team_id);
  const active = Object.values(value).some(Boolean);
  const num = (k: "blocked_days" | "handoff_hours", label: string, ph: string) => (
    <label className="text-xs text-slate-600">{label}<br />
      <input type="number" min="0.1" step="any" placeholder={ph} value={value[k]} aria-label={label}
        onChange={(e) => onChange({ [k]: e.target.value })} className="border border-slate-300 rounded px-2 py-1.5 text-sm w-28 bg-white" /></label>);
  return (
    <section className="bg-white border border-slate-200 rounded p-4 mb-4" aria-label="Process filters">
      <div className="flex flex-wrap gap-3 items-end">
        <label className="text-xs text-slate-600">Project<br />
          <Select aria-label="Project" value={value.project_id} onChange={(e) => onChange({ project_id: e.target.value })}>
            <option value="">All projects</option>{(opts.data?.projects ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Select></label>
        <label className="text-xs text-slate-600">Team<br />
          <Select aria-label="Team" value={value.team_id} onChange={(e) => onChange({ team_id: e.target.value, employee_id: "" })}>
            <option value="">All teams</option>{(opts.data?.teams ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></label>
        <label className="text-xs text-slate-600">Employee<br />
          <Select aria-label="Employee" value={value.employee_id} onChange={(e) => onChange({ employee_id: e.target.value })}>
            <option value="">All employees</option>{employees.map((e) => <option key={e.id} value={e.id}>{e.name}{e.is_active ? "" : " (inactive)"}</option>)}</Select></label>
        <label className="text-xs text-slate-600">From<br />
          <input type="date" aria-label="From date" value={value.date_from} onChange={(e) => onChange({ date_from: e.target.value })}
            className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
        <label className="text-xs text-slate-600">To<br />
          <input type="date" aria-label="To date" value={value.date_to} onChange={(e) => onChange({ date_to: e.target.value })}
            className="border border-slate-300 rounded px-2 py-1.5 text-sm bg-white" /></label>
        {num("blocked_days", "Blocked after (days)", "5")}
        {num("handoff_hours", "Delayed handoff (h)", "48")}
        <Btn onClick={() => onChange(EMPTY)} disabled={!active}>Clear filters</Btn>
      </div>
      {error && <div className="mt-3 text-sm text-red-700" role="alert">{error}</div>}
    </section>
  );
}
