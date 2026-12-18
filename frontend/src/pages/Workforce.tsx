import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { isAdmin, useAuth } from "../auth";
import DemoBanner from "../components/DemoBanner";
import FormModal from "../components/FormModal";
import { Emp, EmployeeFormModal, Team } from "../components/forms";
import { ConfirmDialog } from "../components/Modal";
import { useToast } from "../components/Toast";
import { Badge, Btn, Card, Empty, ErrorBox, Loading, Select, Table, Td } from "../components/ui";
import { useLoad } from "../hooks";

interface WRow { employee_id: number; code: string; name: string; team: string; capacity_hours: number; assigned_hours: number;
  utilisation_pct: number | null; status: string; open_tasks: number; overdue_tasks: number; blocked_tasks: number; undated_tasks: number }
interface WL { as_of: string; weeks: number; window_end: string; employees: WRow[];
  teams: { team_id: number; team: string; members: number; capacity_hours: number; assigned_hours: number; utilisation_pct: number | null }[];
  unassigned: { tasks: number; remaining_hours: number }; thresholds: { overloaded_above_pct: number; underutilised_below_pct: number };
  definition: { formula: string; limitations: string } }

function Bar({ pct }: { pct: number | null }) {
  if (pct === null) return <span>n/a</span>;
  const color = pct > 100 ? "bg-red-500" : pct < 50 ? "bg-amber-400" : "bg-emerald-500";
  return (<div className="flex items-center gap-2"><div className="w-28 h-2 bg-slate-100 rounded"><div className={`h-2 rounded ${color}`} style={{ width: `${Math.min(pct, 150) / 1.5}%` }} /></div><span>{pct}%</span></div>);
}

function Workload() {
  const [weeks, setWeeks] = useState("4"); const [team, setTeam] = useState("");
  const teams = useLoad<Team[]>("/teams");
  const { data: w, error, loading } = useLoad<WL>(`/workload?weeks=${weeks}${team ? `&team_id=${team}` : ""}`);
  if (error) return <ErrorBox text={error} />;
  if (loading && !w) return <Loading />;
  if (!w) return null;
  return (
    <div>
      <div className="flex flex-wrap gap-3 mb-3 items-center">
        <label className="text-sm">Planning window <Select value={weeks} onChange={(e) => setWeeks(e.target.value)}>
          {[2, 4, 8, 12].map((n) => <option key={n} value={n}>{n} weeks</option>)}</Select></label>
        <Select value={team} onChange={(e) => setTeam(e.target.value)} aria-label="Team">
          <option value="">All teams</option>{(teams.data ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select>
        <span className="text-xs text-slate-500">Window {w.as_of} to {w.window_end}. Overloaded above {w.thresholds.overloaded_above_pct}%, underutilised below {w.thresholds.underutilised_below_pct}%.</span>
      </div>
      <Card title="Unassigned work">
        <p className="text-sm">{w.unassigned.tasks} open task(s) have no owner ({w.unassigned.remaining_hours} remaining hours). {w.unassigned.tasks > 0 &&
          <Link className="text-sky-700 hover:underline" to="/tasks?unassigned=true">View unassigned tasks</Link>}</p>
      </Card>
      <Card title="Capacity utilisation by employee">
        {w.employees.length === 0 ? <Empty text="No active employees." /> : (
          <Table head={["Employee", "Team", "Capacity h", "Assigned h", "Utilisation", "Status", "Open tasks", "Overdue", "Blocked", "No due date"]}>
            {w.employees.map((e) => <tr key={e.employee_id}>
              <Td><Link className="text-sky-700 hover:underline" to={`/workforce/${e.employee_id}`}>{e.name}</Link></Td><Td>{e.team}</Td>
              <Td>{e.capacity_hours}</Td><Td>{e.assigned_hours}</Td><Td><Bar pct={e.utilisation_pct} /></Td><Td><Badge text={e.status} /></Td>
              <Td>{e.open_tasks}</Td><Td>{e.overdue_tasks}</Td><Td>{e.blocked_tasks}</Td><Td>{e.undated_tasks}</Td></tr>)}
          </Table>)}
      </Card>
      <Card title="Capacity by team">
        <Table head={["Team", "Members", "Capacity h", "Assigned h", "Utilisation"]}>
          {w.teams.map((t) => <tr key={t.team_id}><Td>{t.team}</Td><Td>{t.members}</Td><Td>{t.capacity_hours}</Td><Td>{t.assigned_hours}</Td><Td><Bar pct={t.utilisation_pct} /></Td></tr>)}
        </Table>
      </Card>
      <p className="text-xs text-slate-500">{w.definition.formula}. {w.definition.limitations}</p>
    </div>
  );
}

function Employees() {
  const { user } = useAuth(); const toast = useToast(); const admin = isAdmin(user?.role);
  const [q, setQ] = useState(""); const [team, setTeam] = useState(""); const [active, setActive] = useState("");
  const [form, setForm] = useState<null | "new" | Emp>(null); const [teamForm, setTeamForm] = useState(false);
  const [toggle, setToggle] = useState<Emp | null>(null);
  const qs = new URLSearchParams(); if (q) qs.set("q", q); if (team) qs.set("team_id", team); if (active) qs.set("active", active);
  const { data, error, loading, reload } = useLoad<Emp[]>(`/employees?${qs}`);
  const teams = useLoad<Team[]>("/teams");
  return (
    <div>
      <div className="flex flex-wrap gap-3 mb-3 items-center">
        <input className="border border-slate-300 rounded px-3 py-1.5 text-sm w-64" placeholder="Search name, role or skill" value={q}
          onChange={(e) => setQ(e.target.value)} aria-label="Search employees" />
        <Select value={team} onChange={(e) => setTeam(e.target.value)} aria-label="Team">
          <option value="">All teams</option>{(teams.data ?? []).map((t) => <option key={t.id} value={t.id}>{t.name} ({t.active_members})</option>)}</Select>
        <Select value={active} onChange={(e) => setActive(e.target.value)} aria-label="Active filter">
          <option value="">Active and inactive</option><option value="true">Active only</option><option value="false">Inactive only</option></Select>
        {admin && <div className="ml-auto flex gap-2"><Btn onClick={() => setTeamForm(true)}>Add team</Btn><Btn variant="primary" onClick={() => setForm("new")}>Add employee</Btn></div>}
      </div>
      {!admin && (
        <div className="mb-4 rounded border border-sky-200 bg-sky-50 px-4 py-2 text-sm text-sky-900" role="note">
          You are signed in as <strong>{user?.role}</strong>, which has read-only access to employee records. Adding, editing and
          deactivating employees requires the Administrator role (demo login: <code>admin</code>).
        </div>)}
      {data?.some((e) => e.is_demo) && <DemoBanner />}
      {error && <ErrorBox text={error} />}
      {loading && !data ? <Loading /> : data && (
        <div className="bg-white border border-slate-200 rounded">
          {data.length === 0 ? <Empty text="No employees match these filters." /> : (
            <Table head={["ID", "Name", "Designation", "Team", "Skills", "Capacity h/week", "Status", ""]}>
              {data.map((e) => <tr key={e.id} className={e.is_active ? "" : "opacity-60"}>
                <Td>{e.code}</Td><Td><Link className="text-sky-700 hover:underline" to={`/workforce/${e.id}`}>{e.name}</Link></Td>
                <Td>{e.designation}</Td><Td>{e.team}</Td><Td>{e.skills}</Td><Td>{e.weekly_capacity_hours}</Td>
                <Td>{e.is_active ? <Badge text="Active" /> : <Badge text="Inactive" />} {e.is_demo && <Badge text="Demo" />}</Td>
                <Td className="space-x-1">{admin && <><Btn aria-label={`Edit ${e.code}`} onClick={() => setForm(e)}>Edit</Btn>
                  <Btn aria-label={`${e.is_active ? "Deactivate" : "Reactivate"} ${e.code}`} onClick={() => setToggle(e)}>{e.is_active ? "Deactivate" : "Reactivate"}</Btn></>}</Td></tr>)}
            </Table>)}
        </div>)}
      {form && <EmployeeFormModal employee={form === "new" ? undefined : form} onClose={() => setForm(null)}
        onDone={() => { setForm(null); toast("success", "Employee saved"); reload(); teams.reload(); }} />}
      {teamForm && <FormModal title="Add team" submitLabel="Add team" onClose={() => setTeamForm(false)}
        fields={[{ name: "name", label: "Team name", required: true, full: true }, { name: "description", label: "Description", type: "textarea" }]}
        onSubmit={async (v) => { await api("/teams", { method: "POST", body: v }); setTeamForm(false); toast("success", "Team added"); teams.reload(); }} />}
      {toggle && <ConfirmDialog title={toggle.is_active ? "Deactivate employee" : "Reactivate employee"} confirmLabel={toggle.is_active ? "Deactivate" : "Reactivate"}
        message={toggle.is_active ? `Deactivate ${toggle.name}? They can no longer be assigned work and drop out of capacity reports. Deactivation is blocked while they own open tasks or manage unfinished projects.` : `Reactivate ${toggle.name}? They can be assigned work again and return to capacity reports. Their history is unchanged.`}
        onCancel={() => setToggle(null)} onConfirm={async () => { const e = toggle; setToggle(null);
          try { await api(`/employees/${e.id}`, { method: "PUT", body: { is_active: !e.is_active } }); toast("success", `${e.name} ${e.is_active ? "deactivated" : "reactivated"}`); reload(); }
          catch (x) { toast("error", (x as Error).message); } }} />}
    </div>
  );
}

export default function WorkforcePage() {
  const [tab, setTab] = useState<"employees" | "workload">("employees");
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Workforce</h1>
      <p className="text-sm text-slate-500 mb-4">Capacity utilisation reflects planned load against available hours. It is not a measure of individual productivity.</p>
      <div className="flex gap-1 mb-4 border-b border-slate-200">
        {(["employees", "workload"] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm border-b-2 -mb-px ${tab === t ? "border-sky-500 text-slate-900 font-medium" : "border-transparent text-slate-500 hover:text-slate-800"}`}>
            {t === "employees" ? "Employees" : "Workload and capacity"}</button>))}
      </div>
      {tab === "employees" ? <Employees /> : <Workload />}
    </div>
  );
}
