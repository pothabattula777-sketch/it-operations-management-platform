import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import DemoBanner from "../components/DemoBanner";

interface Kpi { key: string; label: string; value: number | null; unit: string; formula: string;
  numerator: number | null; denominator: number | null; source: string; limitations: string; note: string | null }
interface Overview { as_of: string; demo_data: boolean; data_composition: { demo_tasks: number; user_entered_tasks: number; note: string }; kpis: Kpi[];
  task_status_counts: { status: string; count: number }[]; project_status_counts: { status: string; count: number }[] }

const COLORS: Record<string, string> = { "Not Started": "#94a3b8", "In Progress": "#38bdf8", Blocked: "#f87171", Completed: "#34d399",
  Planning: "#94a3b8", Active: "#38bdf8", "On Hold": "#fbbf24" };

function Chart({ title, data }: { title: string; data: { status: string; count: number }[] }) {
  return (
    <div className="bg-white border border-slate-200 rounded p-4">
      <h2 className="text-sm font-semibold mb-3">{title}</h2>
      <div className="h-56">
        <ResponsiveContainer>
          <BarChart data={data}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="status" tick={{ fontSize: 12 }} />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Bar dataKey="count">
              {data.map((d) => <Cell key={d.status} fill={COLORS[d.status] ?? "#38bdf8"} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export default function OverviewPage() {
  const [d, setD] = useState<Overview | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<Overview>("/overview").then(setD).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="text-red-700">{err}</div>;
  if (!d) return <div className="text-slate-500">Loading</div>;
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Overview</h1>
      <p className="text-sm text-slate-500 mb-4">Operational health as of {d.as_of}. Hover a KPI for its formula.</p>
      {d.demo_data && <DemoBanner />}
      <p className="text-xs text-slate-500 mb-4" title={d.data_composition.note}>Tasks counted: {d.data_composition.demo_tasks} demonstration + {d.data_composition.user_entered_tasks} user-entered. Archived records are excluded.</p>
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3 mb-6">
        {d.kpis.map((k) => (
          <div key={k.key} className="bg-white border border-slate-200 rounded p-4"
            title={`Formula: ${k.formula}\nSource: ${k.source}${k.limitations ? "\nLimitations: " + k.limitations : ""}`}>
            <div className="text-xs text-slate-500">{k.label}</div>
            <div className="text-2xl font-semibold mt-1">
              {k.value === null ? "n/a" : `${k.value}${k.unit === "%" ? "%" : ""}`}
            </div>
            {k.denominator !== null && <div className="text-xs text-slate-500 mt-1">{k.numerator} of {k.denominator}</div>}
            {k.note && <div className="text-xs text-amber-700 mt-1">{k.note}</div>}
          </div>
        ))}
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Chart title="Task status distribution" data={d.task_status_counts} />
        <Chart title="Project status distribution" data={d.project_status_counts} />
      </div>
    </div>
  );
}
