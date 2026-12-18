import { useState } from "react";
import { api } from "../api";
import { Emp } from "./forms";
import { ConfirmDialog } from "./Modal";
import { useToast } from "./Toast";
import { Select } from "./ui";

// Mirrors the server's workflow (the server remains the authority and rejects anything else).
export const TRANSITIONS: Record<string, string[]> = {
  "Not Started": ["In Progress"], "In Progress": ["Blocked", "Completed"], Blocked: ["In Progress"], Completed: ["In Progress"],
};
export interface TaskLite { id: number; status: string; assignee_id: number | null }

export function StatusSelect({ task, onChanged }: { task: TaskLite; onChanged: () => void }) {
  const toast = useToast(); const [confirm, setConfirm] = useState(false);
  const change = async (status: string) => {
    try { await api(`/tasks/${task.id}/status`, { method: "POST", body: { status } }); toast("success", `Task #${task.id} is now ${status}`); }
    catch (e) { toast("error", (e as Error).message); }
    onChanged();
  };
  return (
    <>
      <Select aria-label={`Status of task ${task.id}`} value={task.status}
        onChange={(e) => (e.target.value === "Completed" ? setConfirm(true) : change(e.target.value))}>
        <option value={task.status}>{task.status}</option>
        {TRANSITIONS[task.status].map((s) => <option key={s} value={s}>{task.status === "Completed" ? "Reopen (In Progress)" : s}</option>)}
      </Select>
      {confirm && <ConfirmDialog title="Complete task" confirmLabel="Mark completed"
        message={`Mark task #${task.id} completed? The completion time is recorded and the current stage is closed. You can reopen it later; history is kept.`}
        onCancel={() => setConfirm(false)} onConfirm={async () => { setConfirm(false); await change("Completed"); }} />}
    </>
  );
}

export function AssigneeSelect({ task, employees, onChanged }: { task: TaskLite; employees: Emp[]; onChanged: () => void }) {
  const toast = useToast();
  const change = async (v: string) => {
    try {
      const r = await api<{ warnings?: string[] }>(`/tasks/${task.id}/assignee`, { method: "PUT", body: { assignee_id: v ? Number(v) : null } });
      toast("success", `Task #${task.id} assignment updated`);
      (r.warnings ?? []).forEach((w) => toast("warning", w));
    } catch (e) { toast("error", (e as Error).message); }
    onChanged();
  };
  return (
    <Select aria-label={`Assignee of task ${task.id}`} value={task.assignee_id ?? ""} disabled={task.status === "Completed"}
      title={task.status === "Completed" ? "Reopen the task to change its owner" : undefined} onChange={(e) => change(e.target.value)}>
      <option value="">Unassigned</option>
      {employees.filter((e) => e.is_active || e.id === task.assignee_id).map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
    </Select>
  );
}
