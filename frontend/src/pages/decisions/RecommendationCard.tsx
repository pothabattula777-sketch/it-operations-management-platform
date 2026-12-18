import { Link } from "react-router-dom";
import { Badge, Btn } from "../../components/ui";
import { Pill } from "../process/common";
import { Rec } from "./types";

const SEV: Record<string, "red" | "amber" | "purple" | "slate"> = { Critical: "red", High: "amber", Medium: "purple", Low: "slate" };
const SEV_BORDER: Record<string, string> = { Critical: "border-l-red-500", High: "border-l-amber-500", Medium: "border-l-violet-400", Low: "border-l-slate-300" };

export function entityLink(type: string, id: number | null): string | null {
  if (id === null) return null;
  return ({ task: `/tasks/${id}`, project: `/projects/${id}`, employee: `/workforce/${id}`, stage: "/process", team: "/workforce" } as Record<string, string>)[type] ?? null;
}
const d = (v: string | null) => (v ? v.slice(0, 10) : "-");

export default function RecommendationCard({ r, canReview, onReview }: { r: Rec; canReview: boolean; onReview: (r: Rec, status: "Open" | "Acknowledged" | "Actioned" | "Dismissed") => void }) {
  const link = entityLink(r.entity.type, r.entity.id);
  return (
    <article aria-label={`Recommendation ${r.id}`} className={`bg-white border border-slate-200 border-l-4 ${SEV_BORDER[r.severity]} rounded p-4 mb-3 ${r.status === "Dismissed" || r.status === "Resolved" ? "opacity-70" : ""}`}>
      <div className="flex flex-wrap items-center gap-2 mb-1">
        <Pill text={r.severity} tone={SEV[r.severity]} />
        <span className="text-xs text-slate-500">{r.category}</span>
        <Pill text={r.status} tone={r.status === "Open" ? "amber" : r.status === "Acknowledged" ? "purple" : "slate"} />
        {r.is_demo && <Badge text="Demo" />}
        <span className="ml-auto text-xs text-slate-500">Detected {d(r.detected_at)} | last seen {d(r.last_seen_at)}</span>
      </div>
      <h3 className="font-semibold">{r.issue}</h3>
      <p className="text-sm text-slate-600 mb-2">Related {r.entity.type}: {link ? <Link className="text-sky-700 hover:underline" to={link}>{r.entity.label}</Link> : r.entity.label}</p>
      <div className="grid lg:grid-cols-2 gap-x-6 gap-y-2 text-sm">
        <div><div className="text-xs font-semibold text-slate-500 uppercase tracking-wide">Supporting evidence</div>
          <ul className="list-disc ml-5">{r.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
          {r.kpi && <p className="text-xs text-slate-500 mt-1" title={r.kpi.formula}>KPI: {r.kpi.name} = <strong>{r.kpi.value ?? "n/a"} {r.kpi.unit}</strong> ({r.kpi.formula})</p>}
          {r.data_note && <p className="text-xs text-amber-700 mt-1">{r.data_note}</p>}</div>
        <div><div className="text-xs font-semibold text-slate-500 uppercase tracking-wide">Why it matters</div><p>{r.implication}</p>
          <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mt-2">Suggested action (for human review)</div><p>{r.suggested_action}</p></div>
      </div>
      {r.records.length > 0 && (
        <p className="text-xs text-slate-500 mt-2">Records: {r.records.slice(0, 8).map((x, i) => { const l = entityLink(x.type, x.id); return <span key={`${x.type}${x.id}`}>{i > 0 && ", "}{l && x.type !== "stage" ? <Link className="text-sky-700 hover:underline" to={l}>{x.label}</Link> : x.label}</span>; })}
          {r.records.length > 8 && ` and ${r.records.length - 8} more`}</p>)}
      {r.review.at && <p className="text-xs text-slate-600 mt-2">Reviewed by {r.review.by ?? "unknown"} on {d(r.review.at)}{r.review.note ? `: "${r.review.note}"` : ""}</p>}
      {canReview && r.status !== "Resolved" && (
        <div className="flex flex-wrap gap-2 mt-3">
          {r.status !== "Acknowledged" && r.status !== "Dismissed" && <Btn aria-label={`Acknowledge ${r.id}`} onClick={() => onReview(r, "Acknowledged")}>Acknowledge</Btn>}
          {r.status !== "Actioned" && r.status !== "Dismissed" && <Btn aria-label={`Mark actioned ${r.id}`} onClick={() => onReview(r, "Actioned")}>Mark actioned</Btn>}
          {r.status !== "Dismissed" && <Btn aria-label={`Dismiss ${r.id}`} onClick={() => onReview(r, "Dismissed")}>Dismiss</Btn>}
          {r.status !== "Open" && <Btn aria-label={`Reopen ${r.id}`} onClick={() => onReview(r, "Open")}>Reopen</Btn>}
        </div>)}
    </article>
  );
}
