import { api } from "../api";
import { useLoad } from "../hooks";
import FormModal, { FieldDef } from "./FormModal";

export interface Emp { id: number; code: string; name: string; designation: string; team_id: number; team: string;
  skills: string | null; weekly_capacity_hours: number; is_active: boolean; is_demo: boolean }
export interface Proj { id: number; code: string; name: string; status: string; priority: string; manager_id: number | null;
  manager: string | null; start_date: string; expected_end_date: string; tasks: number; completed_tasks: number;
  progress_pct: number | null; is_archived: boolean; is_demo: boolean }
export interface Team { id: number; name: string; active_members: number }

export const PRIORITIES = ["Low", "Medium", "High", "Critical"];
export const TASK_STATUSES = ["Not Started", "In Progress", "Blocked", "Completed"];
export const PROJECT_STATUSES = ["Planning", "Active", "On Hold", "Completed"];
const opts = (xs: string[]) => xs.map((x) => ({ value: x, label: x }));

export function useEmployees(active = true) {
  return useLoad<Emp[]>(`/employees${active ? "?active=true" : ""}`);
}

export function ProjectFormModal({ project, onDone, onClose }: { project?: Proj; onDone: (saved: Proj) => void; onClose: () => void }) {
  const emps = useEmployees();
  const fields: FieldDef[] = [
    { name: "code", label: "Project code", required: true }, { name: "name", label: "Project name", required: true },
    { name: "status", label: "Status", type: "select", required: true, options: opts(PROJECT_STATUSES) },
    { name: "priority", label: "Priority", type: "select", required: true, options: opts(PRIORITIES) },
    { name: "start_date", label: "Start date", type: "date", required: true },
    { name: "expected_end_date", label: "Target completion date", type: "date", required: true },
    { name: "manager_id", label: "Project manager", type: "select", full: true,
      options: (emps.data ?? []).map((e) => ({ value: e.id, label: `${e.name} (${e.designation})` })) },
    { name: "description", label: "Description", type: "textarea" }, { name: "objectives", label: "Objectives", type: "textarea" },
  ];
  if (emps.loading) return null;
  return (
    <FormModal title={project ? `Edit ${project.code}` : "New project"} fields={fields}
      initial={project ?? { status: "Planning", priority: "Medium" }} submitLabel={project ? "Save changes" : "Create project"}
      validate={(v) => (v.expected_end_date < v.start_date ? "Target completion date must be on or after the start date." : null)}
      onClose={onClose}
      onSubmit={async (v) => onDone(await api<Proj>(project ? `/projects/${project.id}` : "/projects",
        { method: project ? "PUT" : "POST", body: v }))} />
  );
}

export function TaskFormModal({ task, projectId, onDone, onClose }: {
  task?: Record<string, any>; projectId?: number; onDone: (saved: any) => void; onClose: () => void }) {
  const emps = useEmployees();
  const projs = useLoad<Proj[]>("/projects");
  const fields: FieldDef[] = [
    { name: "project_id", label: "Project", type: "select", required: true, full: true,
      options: (projs.data ?? []).map((p) => ({ value: p.id, label: `${p.code} - ${p.name}` })) },
    { name: "title", label: "Task title", required: true, full: true },
    { name: "priority", label: "Priority", type: "select", required: true, options: opts(PRIORITIES) },
    { name: "estimated_hours", label: "Estimated effort (hours)", type: "number", required: true, min: 0, max: 10000, step: 0.5 },
    { name: "planned_start_date", label: "Start date", type: "date" }, { name: "due_date", label: "Due date", type: "date" },
    ...(task ? [] : [{ name: "assignee_id", label: "Assignee", type: "select" as const, full: true,
      options: (emps.data ?? []).map((e) => ({ value: e.id, label: `${e.name} (${e.team})` })) }]),
    { name: "description", label: "Description", type: "textarea" },
  ];
  if (emps.loading || projs.loading) return null;
  return (
    <FormModal title={task ? `Edit task #${task.id}` : "New task"} fields={fields}
      initial={task ?? { project_id: projectId, priority: "Medium", estimated_hours: 8 }}
      submitLabel={task ? "Save changes" : "Create task"}
      validate={(v) => (v.planned_start_date && v.due_date && v.due_date < v.planned_start_date ? "Due date must be on or after the start date." : null)}
      onClose={onClose}
      onSubmit={async (v) => onDone(await api(task ? `/tasks/${task.id}` : "/tasks", { method: task ? "PUT" : "POST", body: v }))} />
  );
}

export function EmployeeFormModal({ employee, onDone, onClose }: { employee?: Emp; onDone: () => void; onClose: () => void }) {
  const teams = useLoad<Team[]>("/teams");
  if (teams.loading) return null;
  const fields: FieldDef[] = [
    { name: "employee_code", label: "Employee ID", required: true }, { name: "name", label: "Name", required: true },
    { name: "designation", label: "Designation / role", required: true },
    { name: "team_id", label: "Team", type: "select", required: true, options: (teams.data ?? []).map((t) => ({ value: t.id, label: t.name })) },
    { name: "weekly_capacity_hours", label: "Available hours per week", type: "number", required: true, min: 1, max: 80, step: 0.5,
      help: "Net working hours available for project work." },
    { name: "skills", label: "Skills", full: true, help: "Comma-separated, e.g. Python, SQL" },
  ];
  return (
    <FormModal title={employee ? `Edit ${employee.name}` : "Add employee"} fields={fields}
      initial={employee ? { ...employee, employee_code: employee.code } : { weekly_capacity_hours: 40 }} submitLabel={employee ? "Save changes" : "Add employee"} onClose={onClose}
      onSubmit={async (v) => { await api(employee ? `/employees/${employee.id}` : "/employees", { method: employee ? "PUT" : "POST", body: v }); onDone(); }} />
  );
}
