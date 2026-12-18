import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { canManage, isAdmin, useAuth } from "../auth";
import { ConfirmDialog } from "../components/Modal";
import { PRIORITIES, PROJECT_STATUSES, ProjectFormModal, Proj, TaskFormModal, useEmployees } from "../components/forms";
import { useToast } from "../components/Toast";
import { Badge, Btn, Card, Empty, ErrorBox, Loading, Select, Table, Td } from "../components/ui";
import { useLoad } from "../hooks";

interface Detail extends Proj {
  description: string | null; objectives: string | null;
  milestones: { id: number; name: string; due_date: string; completed_date: string | null; overdue: boolean }[];
  members: { id: number; name: string; designation: string; is_active: boolean }[];
  contributors: { employee_id: number; name: string; open_tasks: number }[];
  task_items: { id: number; title: string; status: string; priority: string; assignee: string | null; due_date: string | null; overdue: boolean }[];
}

export default function ProjectDetail() {
  const { id } = useParams(); const nav = useNavigate(); const toast = useToast(); const { user } = useAuth();
  const { data: p, error, loading, reload } = useLoad<Detail>(`/projects/${id}`);
  const emps = useEmployees();
  const [editing, setEditing] = useState(false); const [addingTask, setAddingTask] = useState(false);
  const [confirm, setConfirm] = useState<null | "archive" | "delete" | { remove: number; name: string }>(null);
  const [member, setMember] = useState("");
  const manage = canManage(user?.role);

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); toast("success", ok); reload(); } catch (e) { toast("error", (e as Error).message); }
  };
  if (loading && !p) return <Loading />;
  if (error || !p) return <ErrorBox text={error || "Project not found"} />;
  const put = (body: object) => act(() => api(`/projects/${p.id}`, { method: "PUT", body }), "Project updated");

  return (
    <div>
      <Link to="/projects" className="text-sm text-sky-700 hover:underline">Back to projects</Link>
      <div className="flex flex-wrap items-center gap-3 mt-2 mb-1">
        <h1 className="text-2xl font-semibold">{p.code}: {p.name}</h1>
        <Badge text={p.status} /><Badge text={p.priority} />{p.is_demo && <Badge text="Demo" />}{p.is_archived && <Badge text="Archived" />}
      </div>
      <p className="text-sm text-slate-500 mb-4">Manager: {p.manager ?? "unassigned"} | {p.start_date} to {p.expected_end_date} |
        {" "}{p.tasks} tasks, progress {p.progress_pct === null ? "n/a" : `${p.progress_pct}%`}</p>
      {manage && (
        <div className="flex flex-wrap gap-2 items-center mb-4">
          {!p.is_archived && <>
            <Btn onClick={() => setEditing(true)}>Edit</Btn>
            <label className="text-sm">Status <Select value={p.status} onChange={(e) => put({ status: e.target.value })}>
              {PROJECT_STATUSES.map((s) => <option key={s}>{s}</option>)}</Select></label>
            <label className="text-sm">Priority <Select value={p.priority} onChange={(e) => put({ priority: e.target.value })}>
              {PRIORITIES.map((s) => <option key={s}>{s}</option>)}</Select></label>
            <Btn onClick={() => setAddingTask(true)}>Add task</Btn>
            <Btn onClick={() => setConfirm("archive")}>Archive</Btn></>}
          {p.is_archived && <Btn onClick={() => act(() => api(`/projects/${p.id}/restore`, { method: "POST" }), "Project restored")}>Restore</Btn>}
          {isAdmin(user?.role) && <Btn variant="danger" onClick={() => setConfirm("delete")}>Delete</Btn>}
        </div>)}
      <div className="grid lg:grid-cols-2 gap-x-4">
        <Card title="Description"><p className="text-sm whitespace-pre-wrap">{p.description || "No description."}</p></Card>
        <Card title="Objectives"><p className="text-sm whitespace-pre-wrap">{p.objectives || "No objectives recorded."}</p></Card>
      </div>
      <Card title="Milestones">
        {p.milestones.length === 0 ? <Empty text="No milestones." /> : (
          <Table head={["Milestone", "Due", "Completed", "State"]}>
            {p.milestones.map((m) => <tr key={m.id}><Td>{m.name}</Td><Td>{m.due_date}</Td><Td>{m.completed_date}</Td>
              <Td>{m.completed_date ? <Badge text="Completed" /> : m.overdue ? <Badge text="Overdue" /> : <Badge text="Planning" />}</Td></tr>)}
          </Table>)}
      </Card>
      <Card title="Project team (assigned members)" action={manage && !p.is_archived && (
        <div className="flex gap-2">
          <Select value={member} onChange={(e) => setMember(e.target.value)} aria-label="Employee to add">
            <option value="">Select employee</option>
            {(emps.data ?? []).filter((e) => !p.members.some((m) => m.id === e.id)).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
          </Select>
          <Btn disabled={!member} onClick={() => act(async () => { await api(`/projects/${p.id}/members`, { method: "POST", body: { employee_id: Number(member) } }); setMember(""); }, "Member added")}>Add member</Btn>
        </div>)}>
        {p.members.length === 0 ? <Empty text="No members assigned yet." /> : (
          <Table head={["Name", "Designation", ""]}>
            {p.members.map((m) => <tr key={m.id}><Td>{m.name}</Td><Td>{m.designation}</Td>
              <Td>{manage && !p.is_archived && <Btn onClick={() => setConfirm({ remove: m.id, name: m.name })}>Remove</Btn>}</Td></tr>)}
          </Table>)}
        {p.contributors.length > 0 && <p className="text-xs text-slate-500 mt-3">Currently holding open tasks: {p.contributors.map((c) => `${c.name} (${c.open_tasks})`).join(", ")}</p>}
      </Card>
      <Card title="Tasks">
        {p.task_items.length === 0 ? <Empty text="No tasks yet." /> : (
          <Table head={["ID", "Task", "Status", "Priority", "Assignee", "Due"]}>
            {p.task_items.map((t) => <tr key={t.id}>
              <Td><Link className="text-sky-700 hover:underline" to={`/tasks/${t.id}`}>#{t.id}</Link></Td><Td>{t.title}</Td>
              <Td><Badge text={t.status} /> {t.overdue && <Badge text="Overdue" />}</Td><Td><Badge text={t.priority} /></Td>
              <Td>{t.assignee ?? "Unassigned"}</Td><Td>{t.due_date}</Td></tr>)}
          </Table>)}
      </Card>
      {editing && <ProjectFormModal project={p} onClose={() => setEditing(false)} onDone={() => { setEditing(false); toast("success", "Project saved"); reload(); }} />}
      {addingTask && <TaskFormModal projectId={p.id} onClose={() => setAddingTask(false)} onDone={() => { setAddingTask(false); toast("success", "Task created"); reload(); }} />}
      {confirm === "archive" && <ConfirmDialog title="Archive project" confirmLabel="Archive"
        message="Archived projects and their tasks are hidden and excluded from KPIs. Nothing is deleted and you can restore it later."
        onCancel={() => setConfirm(null)} onConfirm={async () => { setConfirm(null); await act(() => api(`/projects/${p.id}/archive`, { method: "POST" }), "Project archived"); }} />}
      {confirm === "delete" && <ConfirmDialog title="Delete project" danger confirmLabel="Delete permanently"
        message="This permanently deletes the project. It is only allowed when the project has no tasks or milestones; otherwise archive it."
        onCancel={() => setConfirm(null)} onConfirm={async () => { setConfirm(null);
          try { await api(`/projects/${p.id}`, { method: "DELETE" }); toast("success", "Project deleted"); nav("/projects"); }
          catch (e) { toast("error", (e as Error).message); } }} />}
      {confirm && typeof confirm === "object" && <ConfirmDialog title="Remove member" confirmLabel="Remove"
        message={`Remove ${confirm.name} from this project team?`} onCancel={() => setConfirm(null)}
        onConfirm={async () => { const c = confirm; setConfirm(null); await act(() => api(`/projects/${p.id}/members/${c.remove}`, { method: "DELETE" }), "Member removed"); }} />}
    </div>
  );
}
