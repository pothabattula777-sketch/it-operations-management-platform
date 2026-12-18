import { FormEvent, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { canManage, canOperate, isAdmin, useAuth } from "../auth";
import { ConfirmDialog } from "../components/Modal";
import { TaskFormModal, useEmployees } from "../components/forms";
import { useToast } from "../components/Toast";
import { Badge, Btn, Card, dt, Empty, ErrorBox, Loading, Select, Table, Td } from "../components/ui";
import { today, useLoad } from "../hooks";

const ACTION: Record<string, string> = { "In Progress": "Start / resume", Blocked: "Mark blocked", Completed: "Mark completed" };

export default function TaskDetail() {
  const { id } = useParams(); const nav = useNavigate(); const toast = useToast(); const { user } = useAuth();
  const { data: t, error, loading, reload } = useLoad<Record<string, any>>(`/tasks/${id}`);
  const emps = useEmployees();
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState<null | "archive" | "delete" | "complete">(null);
  const [hours, setHours] = useState(""); const [logDate, setLogDate] = useState(today()); const [busy, setBusy] = useState(false);
  if (loading && !t) return <Loading />;
  if (error || !t) return <ErrorBox text={error || "Task not found"} />;
  const manage = canManage(user?.role); const operate = canOperate(user?.role) && !t.is_archived;

  const act = async (fn: () => Promise<any>, ok: string) => {
    try { const r = await fn(); toast("success", ok); (r?.warnings ?? []).forEach((w: string) => toast("warning", w)); reload(); }
    catch (e) { toast("error", (e as Error).message); }
  };
  const setStatus = (status: string) => act(() => api(`/tasks/${t.id}/status`, { method: "POST", body: { status } }), `Status changed to ${status}`);
  const logEffort = async (e: FormEvent) => {
    e.preventDefault();
    const h = Number(hours);
    if (!hours || Number.isNaN(h) || h <= 0 || h > 24) return toast("error", "Hours must be a number greater than 0 and at most 24.");
    setBusy(true);
    await act(() => api(`/tasks/${t.id}/worklogs`, { method: "POST", body: { hours: h, log_date: logDate } }), "Effort logged");
    setHours(""); setBusy(false);
  };

  return (
    <div>
      <Link to="/tasks" className="text-sm text-sky-700 hover:underline">Back to tasks</Link>
      <div className="flex flex-wrap items-center gap-3 mt-2 mb-1">
        <h1 className="text-2xl font-semibold">#{t.id} {t.title}</h1>
        <Badge text={t.status} /><Badge text={t.priority} />{t.overdue && <Badge text="Overdue" />}
        {t.is_demo && <Badge text="Demo" />}{t.is_archived && <Badge text="Archived" />}
      </div>
      <p className="text-sm text-slate-500 mb-4">Project <Link className="text-sky-700 hover:underline" to={`/projects/${t.project_id}`}>{t.project}</Link> ({t.project_name})
        {t.blocked_since && <span className="text-red-700"> | Blocked since {dt(t.blocked_since)}</span>}</p>
      <div className="flex flex-wrap gap-2 items-center mb-4">
        {operate && t.allowed_transitions.map((s: string) => (
          <Btn key={s} variant={s === "Completed" ? "primary" : "secondary"}
            onClick={() => (s === "Completed" ? setConfirm("complete") : setStatus(s))}>
            {t.status === "Completed" ? "Reopen" : t.status === "Blocked" ? "Unblock" : ACTION[s] ?? s}</Btn>))}
        {operate && t.status !== "Completed" && (
          <label className="text-sm">Owner <Select value={t.assignee_id ?? ""} aria-label="Assignee"
            onChange={(e) => act(() => api(`/tasks/${t.id}/assignee`, { method: "PUT", body: { assignee_id: e.target.value ? Number(e.target.value) : null } }), "Assignment updated")}>
            <option value="">Unassigned</option>
            {(emps.data ?? []).map((e) => <option key={e.id} value={e.id}>{e.name} ({e.team})</option>)}</Select></label>)}
        {manage && !t.is_archived && <Btn onClick={() => setEditing(true)}>Edit</Btn>}
        {manage && !t.is_archived && <Btn onClick={() => setConfirm("archive")}>Archive</Btn>}
        {manage && t.is_archived && <Btn onClick={() => act(() => api(`/tasks/${t.id}/restore`, { method: "POST" }), "Task restored")}>Restore</Btn>}
        {isAdmin(user?.role) && <Btn variant="danger" onClick={() => setConfirm("delete")}>Delete</Btn>}
      </div>
      <Card title="Details">
        <dl className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
          {[["Assignee", t.assignee ?? "Unassigned"], ["Current stage", t.stage ?? "Not started"], ["Estimated hours", t.estimated_hours],
            ["Actual hours (logged)", t.actual_hours], ["Remaining hours", t.remaining_hours], ["Start date", t.planned_start_date ?? "-"],
            ["Due date", t.due_date ?? "-"], ["Started", dt(t.started_at)], ["Completed", dt(t.completed_at)]].map(([k, v]) => (
            <div key={String(k)}><dt className="text-xs text-slate-500">{k}</dt><dd>{String(v)}</dd></div>))}
        </dl>
        {t.description && <p className="text-sm mt-3 whitespace-pre-wrap">{t.description}</p>}
      </Card>
      <Card title="Effort">
        <p className="text-xs text-slate-500 mb-3">Actual effort is the sum of logged work entries, so history stays traceable.</p>
        {operate && t.status !== "Not Started" && (
          <form onSubmit={logEffort} className="flex flex-wrap gap-2 items-end mb-3">
            <label className="text-sm">Hours<br /><input type="number" step="0.25" min="0.25" max="24" value={hours} onChange={(e) => setHours(e.target.value)}
              className="border border-slate-300 rounded px-2 py-1.5 w-24 text-sm" /></label>
            <label className="text-sm">Date<br /><input type="date" max={today()} value={logDate} onChange={(e) => setLogDate(e.target.value)}
              className="border border-slate-300 rounded px-2 py-1.5 text-sm" /></label>
            <Btn type="submit" variant="primary" disabled={busy}>Log effort</Btn>
          </form>)}
        {operate && t.status === "Not Started" && <p className="text-sm text-slate-500 mb-3">Start the task to begin logging effort.</p>}
        {t.work_logs.length === 0 ? <Empty text="No effort logged yet." /> : (
          <Table head={["Date", "Hours", "By", "Stage"]}>{t.work_logs.map((w: any) => <tr key={w.id}><Td>{w.log_date}</Td><Td>{w.hours}</Td><Td>{w.employee}</Td><Td>{w.stage}</Td></tr>)}</Table>)}
      </Card>
      <Card title="Status history">
        <Table head={["When", "From", "To", "Changed by"]}>
          {t.status_history.map((h: any, i: number) => <tr key={i}><Td>{dt(h.changed_at)}</Td><Td>{h.from_status}</Td><Td><Badge text={h.to_status} /></Td><Td>{h.changed_by ?? "System / seed"}</Td></tr>)}</Table>
      </Card>
      <Card title="Workflow stage history">
        {t.stage_history.length === 0 ? <Empty text="No stage history: the task has not started." /> : (
          <Table head={["Stage", "Assignee", "Entered", "Work started", "Exited", "Rework"]}>
            {t.stage_history.map((h: any, i: number) => <tr key={i}><Td>{h.stage}</Td><Td>{h.assignee}</Td><Td>{dt(h.entered_at)}</Td>
              <Td>{h.work_started_at ? dt(h.work_started_at) : "not yet"}</Td><Td>{h.exited_at ? dt(h.exited_at) : "in stage"}</Td><Td>{h.is_rework ? "Yes" : "No"}</Td></tr>)}</Table>)}
        <p className="text-xs text-slate-500 mt-2">Tasks created in the app enter the first stage only; moving a task between stages is not implemented yet. Timing analysis for recorded stages is on the Process Analysis page.</p>
      </Card>
      {t.rework.length > 0 && <Card title="Rework records"><Table head={["Reported", "Resolved", "From", "To", "Reason", "Rework h"]}>
        {t.rework.map((r: any, i: number) => <tr key={i}><Td>{dt(r.reported_at)}</Td><Td>{dt(r.resolved_at)}</Td><Td>{r.from_stage}</Td><Td>{r.to_stage}</Td><Td>{r.reason}</Td><Td>{r.rework_hours}</Td></tr>)}</Table></Card>}
      {editing && <TaskFormModal task={t} onClose={() => setEditing(false)} onDone={() => { setEditing(false); toast("success", "Task saved"); reload(); }} />}
      {confirm === "complete" && <ConfirmDialog title="Complete task" confirmLabel="Mark completed"
        message="This records the completion time and closes the current workflow stage. You can reopen the task later; history is kept."
        onCancel={() => setConfirm(null)} onConfirm={async () => { setConfirm(null); await setStatus("Completed"); }} />}
      {confirm === "archive" && <ConfirmDialog title="Archive task" confirmLabel="Archive"
        message="Archived tasks are hidden and excluded from KPIs and workload. History is kept and you can restore it."
        onCancel={() => setConfirm(null)} onConfirm={async () => { setConfirm(null); await act(() => api(`/tasks/${t.id}/archive`, { method: "POST" }), "Task archived"); }} />}
      {confirm === "delete" && <ConfirmDialog title="Delete task" danger confirmLabel="Delete permanently"
        message="Permanent deletion is only allowed for tasks with no work, stage or status history beyond creation; otherwise archive it."
        onCancel={() => setConfirm(null)} onConfirm={async () => { setConfirm(null);
          try { await api(`/tasks/${t.id}`, { method: "DELETE" }); toast("success", "Task deleted"); nav("/tasks"); }
          catch (e) { toast("error", (e as Error).message); } }} />}
    </div>
  );
}
