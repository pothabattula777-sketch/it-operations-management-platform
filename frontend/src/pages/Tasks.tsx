import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { canManage, canOperate, useAuth } from "../auth";
import DemoBanner from "../components/DemoBanner";
import { PRIORITIES, Proj, TASK_STATUSES, TaskFormModal, useEmployees } from "../components/forms";
import { ConfirmDialog } from "../components/Modal";
import { AssigneeSelect, StatusSelect } from "../components/taskControls";
import { useToast } from "../components/Toast";
import { Badge, Btn, Empty, ErrorBox, Loading, Select, Table, Td } from "../components/ui";
import { useLoad } from "../hooks";

interface Row { id: number; project_id: number; description: string | null; planned_start_date: string | null; assignee_id: number | null;
  project: string; title: string; status: string; priority: string; assignee: string | null;
  stage: string | null; estimated_hours: number; actual_hours: number; due_date: string | null; overdue: boolean;
  is_archived: boolean; is_demo: boolean }
interface Summary { total: number; pending: number; completed: number; blocked: number; overdue: number; unassigned: number }

export default function TasksPage() {
  const { user } = useAuth(); const toast = useToast();
  const [sp, setSp] = useSearchParams();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Row | null>(null);
  const [archiving, setArchiving] = useState<Row | null>(null);
  const manage = canManage(user?.role); const operate = canOperate(user?.role);
  const get = (k: string) => sp.get(k) ?? "";
  const set = (k: string, v: string) => { const n = new URLSearchParams(sp); v ? n.set(k, v) : n.delete(k); setSp(n, { replace: true }); };
  const qs = new URLSearchParams();
  ["q", "status", "priority", "project_id", "assignee_id", "unassigned", "overdue", "include_archived"].forEach((k) => get(k) && qs.set(k, get(k)));
  const { data, error, loading, reload } = useLoad<Row[]>(`/tasks?${qs}`);
  const summary = useLoad<Summary>("/tasks/summary");
  const projects = useLoad<Proj[]>("/projects"); const emps = useEmployees(false);
  const chips: [string, string, number | undefined, () => void][] = [
    ["All", "", summary.data?.total, () => setSp({}, { replace: true })],
    ["Blocked", "blocked", summary.data?.blocked, () => setSp({ status: "Blocked" }, { replace: true })],
    ["Overdue", "overdue", summary.data?.overdue, () => setSp({ overdue: "true" }, { replace: true })],
    ["Unassigned", "unassigned", summary.data?.unassigned, () => setSp({ unassigned: "true" }, { replace: true })],
    ["Completed", "completed", summary.data?.completed, () => setSp({ status: "Completed" }, { replace: true })],
  ];
  const refresh = () => { reload(); summary.reload(); };
  const restore = async (t: Row) => {
    try { await api(`/tasks/${t.id}/restore`, { method: "POST" }); toast("success", `Task #${t.id} restored`); refresh(); }
    catch (e) { toast("error", (e as Error).message); }
  };
  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <h1 className="text-2xl font-semibold">Tasks</h1>
        {manage && <Btn variant="primary" onClick={() => setCreating(true)}>New task</Btn>}
      </div>
      <p className="text-sm text-slate-500 mb-4">Select a task to change its status, owner or effort, and to see its history.</p>
      {!manage && (
        <div className="mb-4 rounded border border-sky-200 bg-sky-50 px-4 py-2 text-sm text-sky-900" role="note">
          You are signed in as <strong>{user?.role}</strong>.{" "}
          {operate ? "You can change status and assignments for tasks owned by your team. " : "You have read-only access to tasks. "}
          Creating, editing and archiving tasks requires the Administrator or Project Manager role (demo logins: <code>pm</code>, <code>admin</code>).
        </div>)}
      {data?.some((t) => t.is_demo) && <DemoBanner />}
      <div className="flex flex-wrap gap-2 mb-4">
        {chips.map(([label, , n, fn]) => (
          <button key={label} onClick={fn} className="bg-white border border-slate-200 rounded px-3 py-1.5 text-sm hover:bg-slate-50">
            {label} <span className="font-semibold">{n ?? "-"}</span></button>))}
      </div>
      <div className="flex flex-wrap gap-3 mb-3 items-center">
        <input className="border border-slate-300 rounded px-3 py-1.5 text-sm w-56" placeholder="Search title" value={get("q")}
          onChange={(e) => set("q", e.target.value)} aria-label="Search tasks" />
        <Select value={get("status")} onChange={(e) => set("status", e.target.value)} aria-label="Status">
          <option value="">All statuses</option>{TASK_STATUSES.map((s) => <option key={s}>{s}</option>)}</Select>
        <Select value={get("priority")} onChange={(e) => set("priority", e.target.value)} aria-label="Priority">
          <option value="">All priorities</option>{PRIORITIES.map((s) => <option key={s}>{s}</option>)}</Select>
        <Select value={get("project_id")} onChange={(e) => set("project_id", e.target.value)} aria-label="Project">
          <option value="">All projects</option>{(projects.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}</Select>
        <Select value={get("assignee_id")} onChange={(e) => set("assignee_id", e.target.value)} aria-label="Assignee">
          <option value="">All assignees</option>{(emps.data ?? []).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}</Select>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={get("unassigned") === "true"} onChange={(e) => set("unassigned", e.target.checked ? "true" : "")} />Unassigned</label>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={get("overdue") === "true"} onChange={(e) => set("overdue", e.target.checked ? "true" : "")} />Overdue</label>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={get("include_archived") === "true"} onChange={(e) => set("include_archived", e.target.checked ? "true" : "")} />Show archived</label>
      </div>
      {error && <ErrorBox text={error} />}
      {loading && !data ? <Loading /> : data && (
        <div className="bg-white border border-slate-200 rounded">
          {data.length === 0 ? <Empty text="No tasks match these filters." /> : (
            <Table head={["ID", "Project", "Task", "Status", "Priority", "Assignee", "Stage", "Est. h", "Actual h", "Due", "Flags", ...(manage ? ["Actions"] : [])]}>
              {data.map((t) => (
                <tr key={t.id} className={t.is_archived ? "opacity-60" : ""}>
                  <Td><Link className="text-sky-700 hover:underline" to={`/tasks/${t.id}`}>#{t.id}</Link></Td><Td>{t.project}</Td><Td>{t.title}</Td>
                  <Td>{operate && !t.is_archived ? <StatusSelect task={t} onChanged={refresh} /> : <Badge text={t.status} />}</Td>
                  <Td><Badge text={t.priority} /></Td>
                  <Td>{operate && !t.is_archived ? <AssigneeSelect task={t} employees={emps.data ?? []} onChanged={refresh} />
                    : (t.assignee ?? <span className="text-amber-700">Unassigned</span>)}</Td><Td>{t.stage}</Td>
                  <Td>{t.estimated_hours}</Td><Td>{t.actual_hours}</Td><Td>{t.due_date}</Td>
                  <Td className="space-x-1">{t.overdue && <Badge text="Overdue" />}{t.is_demo && <Badge text="Demo" />}{t.is_archived && <Badge text="Archived" />}</Td>
                  {manage && (
                    <Td className="space-x-1">
                      {!t.is_archived && <Btn aria-label={`Edit task ${t.id}`} onClick={() => setEditing(t)}>Edit</Btn>}
                      {!t.is_archived && <Btn aria-label={`Archive task ${t.id}`} onClick={() => setArchiving(t)}>Archive</Btn>}
                      {t.is_archived && <Btn aria-label={`Restore task ${t.id}`} onClick={() => restore(t)}>Restore</Btn>}
                    </Td>)}
                </tr>))}
            </Table>)}
        </div>)}
      <div className="text-xs text-slate-500 mt-2">{data ? `${data.length} task(s) shown` : ""}</div>
      {editing && <TaskFormModal task={editing} onClose={() => setEditing(null)}
        onDone={() => { setEditing(null); toast("success", "Task saved"); refresh(); }} />}
      {archiving && <ConfirmDialog title="Archive task" confirmLabel="Archive"
        message={`Archive task #${archiving.id}? It is hidden and excluded from KPIs and workload. Its status history, stage history and work logs are kept, and you can restore it.`}
        onCancel={() => setArchiving(null)}
        onConfirm={async () => { const t = archiving; setArchiving(null);
          try { await api(`/tasks/${t.id}/archive`, { method: "POST" }); toast("success", `Task #${t.id} archived`); refresh(); }
          catch (e) { toast("error", (e as Error).message); } }} />}
      {creating && <TaskFormModal onClose={() => setCreating(false)} onDone={() => { setCreating(false); toast("success", "Task created"); reload(); summary.reload(); }} />}
    </div>
  );
}
