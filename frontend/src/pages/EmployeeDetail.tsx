import { useState } from "react";
import { api } from "../api";
import { ConfirmDialog } from "../components/Modal";
import { Link, useParams } from "react-router-dom";
import { isAdmin, useAuth } from "../auth";
import { Emp, EmployeeFormModal } from "../components/forms";
import { useToast } from "../components/Toast";
import { Badge, Btn, Card, Empty, ErrorBox, Loading, Table, Td } from "../components/ui";
import { useLoad } from "../hooks";

interface Detail extends Emp {
  projects: { id: number; code: string; name: string; status: string }[]; managed_project_ids: number[];
  open_tasks: { id: number; title: string; project: string; status: string; priority: string; due_date: string | null; estimated_hours: number; remaining_hours: number; overdue: boolean }[];
  allocated: { open_tasks: number; estimated_hours: number; remaining_hours: number };
  workload_4w: { capacity_hours: number; assigned_hours: number; utilisation_pct: number | null; status: string } | null;
}

export default function EmployeeDetail() {
  const { id } = useParams(); const { user } = useAuth(); const toast = useToast();
  const { data: e, error, loading, reload } = useLoad<Detail>(`/employees/${id}`);
  const [editing, setEditing] = useState(false);
  const [toggling, setToggling] = useState(false);
  if (loading && !e) return <Loading />;
  if (error || !e) return <ErrorBox text={error || "Employee not found"} />;
  const w = e.workload_4w;
  return (
    <div>
      <Link to="/workforce" className="text-sm text-sky-700 hover:underline">Back to workforce</Link>
      <div className="flex flex-wrap items-center gap-3 mt-2 mb-1">
        <h1 className="text-2xl font-semibold">{e.name}</h1>
        {e.is_active ? <Badge text="Active" /> : <Badge text="Inactive" />}{e.is_demo && <Badge text="Demo" />}
        {isAdmin(user?.role) && <Btn onClick={() => setEditing(true)}>Edit</Btn>}
        {isAdmin(user?.role) && <Btn onClick={() => setToggling(true)}>{e.is_active ? "Deactivate" : "Reactivate"}</Btn>}
      </div>
      <p className="text-sm text-slate-500 mb-4">{e.code} | {e.designation} | {e.team} | {e.weekly_capacity_hours} h/week | Skills: {e.skills || "none recorded"}</p>
      <Card title="Allocated effort (planned work, next 4 weeks view)">
        <dl className="grid grid-cols-2 md:grid-cols-5 gap-3 text-sm">
          {[["Open tasks", e.allocated.open_tasks], ["Estimated hours (open)", e.allocated.estimated_hours], ["Remaining hours (open)", e.allocated.remaining_hours],
            ["4-week assigned vs capacity", w ? `${w.assigned_hours} / ${w.capacity_hours} h` : "n/a"], ["Planned utilisation", w?.utilisation_pct == null ? "n/a" : `${w.utilisation_pct}%`]].map(([k, v]) => (
            <div key={String(k)}><dt className="text-xs text-slate-500">{k}</dt><dd className="text-lg font-semibold">{String(v)}</dd></div>))}
        </dl>
        {w && <div className="mt-2"><Badge text={w.status} /></div>}
      </Card>
      <Card title="Projects">
        {e.projects.length === 0 ? <Empty text="Not assigned to any project." /> : (
          <Table head={["Project", "Name", "Status", "Involvement"]}>
            {e.projects.map((p) => <tr key={p.id}><Td><Link className="text-sky-700 hover:underline" to={`/projects/${p.id}`}>{p.code}</Link></Td>
              <Td>{p.name}</Td><Td><Badge text={p.status} /></Td><Td>{e.managed_project_ids.includes(p.id) ? "Manager" : "Team member / task owner"}</Td></tr>)}
          </Table>)}
      </Card>
      <Card title="Open tasks">
        {e.open_tasks.length === 0 ? <Empty text="No open tasks assigned." /> : (
          <Table head={["ID", "Project", "Task", "Status", "Priority", "Due", "Est. h", "Remaining h"]}>
            {e.open_tasks.map((t) => <tr key={t.id}><Td><Link className="text-sky-700 hover:underline" to={`/tasks/${t.id}`}>#{t.id}</Link></Td><Td>{t.project}</Td><Td>{t.title}</Td>
              <Td><Badge text={t.status} /> {t.overdue && <Badge text="Overdue" />}</Td><Td><Badge text={t.priority} /></Td><Td>{t.due_date}</Td><Td>{t.estimated_hours}</Td><Td>{t.remaining_hours}</Td></tr>)}
          </Table>)}
      </Card>
      {toggling && <ConfirmDialog title={e.is_active ? "Deactivate employee" : "Reactivate employee"} confirmLabel={e.is_active ? "Deactivate" : "Reactivate"}
        message={e.is_active ? `Deactivate ${e.name}? They can no longer be assigned work. Blocked while they own open tasks or manage unfinished projects. History is kept.`
          : `Reactivate ${e.name}? They can be assigned work again. History is unchanged.`}
        onCancel={() => setToggling(false)} onConfirm={async () => { setToggling(false);
          try { await api(`/employees/${e.id}`, { method: "PUT", body: { is_active: !e.is_active } }); toast("success", `${e.name} ${e.is_active ? "deactivated" : "reactivated"}`); reload(); }
          catch (x) { toast("error", (x as Error).message); } }} />}
      {editing && <EmployeeFormModal employee={e} onClose={() => setEditing(false)} onDone={() => { setEditing(false); toast("success", "Employee saved"); reload(); }} />}
    </div>
  );
}
