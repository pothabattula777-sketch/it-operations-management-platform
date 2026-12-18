import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { canManage, isAdmin, useAuth } from "../auth";
import DemoBanner from "../components/DemoBanner";
import { ProjectFormModal, Proj, PROJECT_STATUSES } from "../components/forms";
import { ConfirmDialog } from "../components/Modal";
import { useToast } from "../components/Toast";
import { Badge, Btn, Empty, ErrorBox, Loading, Select, Table, Td } from "../components/ui";
import { useLoad } from "../hooks";

type Editable = Proj & { description: string | null; objectives: string | null };

export default function ProjectsPage() {
  const { user } = useAuth(); const toast = useToast(); const nav = useNavigate();
  const manage = canManage(user?.role); const admin = isAdmin(user?.role);
  const [q, setQ] = useState(""); const [status, setStatus] = useState(""); const [archived, setArchived] = useState(false);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Editable | null>(null);
  const [confirm, setConfirm] = useState<null | { kind: "archive" | "delete"; p: Proj }>(null);
  const qs = new URLSearchParams(); if (q) qs.set("q", q); if (status) qs.set("status", status); if (archived) qs.set("include_archived", "true");
  const { data, error, loading, reload } = useLoad<Proj[]>(`/projects?${qs}`);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); toast("success", ok); reload(); } catch (e) { toast("error", (e as Error).message); }
  };
  // The list row has no description/objectives, so load the full record first; otherwise saving would blank them.
  const openEdit = async (p: Proj) => {
    try { setEditing(await api<Editable>(`/projects/${p.id}`)); } catch (e) { toast("error", (e as Error).message); }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-1">
        <h1 className="text-2xl font-semibold">Projects</h1>
        {manage && <Btn variant="primary" onClick={() => setCreating(true)}>New project</Btn>}
      </div>
      <p className="text-sm text-slate-500 mb-4">Open a project for its tasks, milestones and team.
        {manage ? " Use the Actions column to edit, archive or delete." : ""}</p>
      {!manage && (
        <div className="mb-4 rounded border border-sky-200 bg-sky-50 px-4 py-2 text-sm text-sky-900" role="note">
          You are signed in as <strong>{user?.role}</strong>, which has read-only access to projects. Creating and editing
          projects requires the Administrator or Project Manager role (demo logins: <code>pm</code>, <code>admin</code>).
        </div>)}
      {data?.some((p) => p.is_demo) && <DemoBanner />}
      <div className="flex flex-wrap gap-3 mb-3 items-center">
        <input className="border border-slate-300 rounded px-3 py-1.5 text-sm w-64" placeholder="Search name or code" value={q}
          onChange={(e) => setQ(e.target.value)} aria-label="Search projects" />
        <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>{PROJECT_STATUSES.map((s) => <option key={s}>{s}</option>)}</Select>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} />Show archived</label>
      </div>
      {error && <ErrorBox text={error} />}
      {loading && !data ? <Loading /> : data && (
        <div className="bg-white border border-slate-200 rounded">
          {data.length === 0 ? <Empty text="No projects match these filters." /> : (
            <Table head={["Code", "Project", "Status", "Priority", "Manager", "Start", "Target end", "Tasks", "Progress", "Flags", ...(manage ? ["Actions"] : [])]}>
              {data.map((p) => (
                <tr key={p.id} className={p.is_archived ? "opacity-60" : ""}>
                  <Td><Link className="text-sky-700 hover:underline" to={`/projects/${p.id}`}>{p.code}</Link></Td>
                  <Td><Link className="hover:underline" to={`/projects/${p.id}`}>{p.name}</Link></Td>
                  <Td><Badge text={p.status} /></Td><Td><Badge text={p.priority} /></Td>
                  <Td>{p.manager}</Td><Td>{p.start_date}</Td><Td>{p.expected_end_date}</Td><Td>{p.tasks}</Td>
                  <Td>{p.progress_pct === null ? "n/a" : `${p.progress_pct}%`}</Td>
                  <Td className="space-x-1">{p.is_demo && <Badge text="Demo" />}{p.is_archived && <Badge text="Archived" />}</Td>
                  {manage && (
                    <Td className="space-x-1">
                      {!p.is_archived && <Btn aria-label={`Edit ${p.code}`} onClick={() => openEdit(p)}>Edit</Btn>}
                      {!p.is_archived && <Btn aria-label={`Archive ${p.code}`} onClick={() => setConfirm({ kind: "archive", p })}>Archive</Btn>}
                      {p.is_archived && <Btn aria-label={`Restore ${p.code}`}
                        onClick={() => run(() => api(`/projects/${p.id}/restore`, { method: "POST" }), `${p.code} restored`)}>Restore</Btn>}
                      {admin && <Btn variant="danger" aria-label={`Delete ${p.code}`} onClick={() => setConfirm({ kind: "delete", p })}>Delete</Btn>}
                    </Td>)}
                </tr>))}
            </Table>)}
        </div>)}
      <div className="text-xs text-slate-500 mt-2">Progress = completed tasks / total non-archived tasks (task-count basis).
        Delete is limited to user-created projects with no tasks or milestones; archive everything else.</div>

      {creating && <ProjectFormModal onClose={() => setCreating(false)}
        onDone={(p) => { setCreating(false); toast("success", `Project ${p.code} created`); reload(); nav(`/projects/${p.id}`); }} />}
      {editing && <ProjectFormModal project={editing} onClose={() => setEditing(null)}
        onDone={(p) => { setEditing(null); toast("success", `Project ${p.code} saved`); reload(); }} />}
      {confirm?.kind === "archive" && <ConfirmDialog title="Archive project" confirmLabel="Archive"
        message={`Archive ${confirm.p.code}? It and its tasks are hidden and excluded from KPIs. Nothing is deleted; you can restore it.`}
        onCancel={() => setConfirm(null)}
        onConfirm={async () => { const p = confirm.p; setConfirm(null); await run(() => api(`/projects/${p.id}/archive`, { method: "POST" }), `${p.code} archived`); }} />}
      {confirm?.kind === "delete" && <ConfirmDialog title="Delete project" danger confirmLabel="Delete permanently"
        message={`Permanently delete ${confirm.p.code}? This cannot be undone. It is refused for demonstration projects and for projects that have tasks or milestones (archive those instead).`}
        onCancel={() => setConfirm(null)}
        onConfirm={async () => { const p = confirm.p; setConfirm(null); await run(() => api(`/projects/${p.id}`, { method: "DELETE" }), `${p.code} deleted`); }} />}
    </div>
  );
}
