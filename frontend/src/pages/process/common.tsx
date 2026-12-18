import { ReactNode } from "react";
import { useLoad } from "../../hooks";
import { Card, ErrorBox } from "../../components/ui";

export function useProcess<T>(name: string, query: string) {
  return useLoad<T>(`/process/${name}${query}`);
}

/** A section card with its own loading/error state, so one failing endpoint never blanks the page. */
export function Panel<T>({ title, hint, state, children }: {
  title: string; hint?: string; state: { data: T | null; error: string; loading: boolean }; children: (d: T) => ReactNode }) {
  return (
    <Card title={title}>
      {hint && <p className="text-xs text-slate-500 -mt-2 mb-3">{hint}</p>}
      {state.error ? <ErrorBox text={`${title}: ${state.error}`} /> : !state.data ? <div className="text-slate-500 text-sm py-4" role="status">Loading {title.toLowerCase()}</div> : children(state.data)}
    </Card>
  );
}

export const Note = ({ children }: { children: ReactNode }) => <p className="text-xs text-slate-500 mt-2">{children}</p>;

export const Tile = ({ label, value, sub, tone = "" }: { label: string; value: ReactNode; sub?: string; tone?: string }) => (
  <div className="border border-slate-200 rounded p-3 bg-white">
    <div className="text-xs text-slate-500">{label}</div>
    <div className={`text-xl font-semibold mt-0.5 ${tone}`}>{value}</div>
    {sub && <div className="text-xs text-slate-500 mt-0.5">{sub}</div>}
  </div>
);

export const COLORS = { waiting: "#f59e0b", working: "#38bdf8", active: "#34d399", blocked: "#f87171", progress: "#38bdf8", accent: "#6366f1", grey: "#94a3b8" };

const TONES = { red: "bg-red-100 text-red-800", amber: "bg-amber-100 text-amber-800", purple: "bg-violet-100 text-violet-800", slate: "bg-slate-100 text-slate-700" };
export const Pill = ({ text, tone = "slate" }: { text: string; tone?: keyof typeof TONES }) => (
  <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}>{text}</span>
);
