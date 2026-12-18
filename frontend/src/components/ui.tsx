import { ButtonHTMLAttributes, ReactNode } from "react";

const BADGE: Record<string, string> = {
  "Not Started": "bg-slate-100 text-slate-700", "In Progress": "bg-sky-100 text-sky-800",
  Blocked: "bg-red-100 text-red-800", Completed: "bg-emerald-100 text-emerald-800",
  Planning: "bg-slate-100 text-slate-700", Active: "bg-sky-100 text-sky-800", "On Hold": "bg-amber-100 text-amber-800",
  Low: "bg-slate-100 text-slate-700", Medium: "bg-sky-50 text-sky-800", High: "bg-amber-100 text-amber-800",
  Critical: "bg-red-100 text-red-800", Overloaded: "bg-red-100 text-red-800", Balanced: "bg-emerald-100 text-emerald-800",
  Underutilised: "bg-amber-100 text-amber-800", "No data": "bg-slate-100 text-slate-700",
  Demo: "bg-violet-100 text-violet-800", Archived: "bg-slate-200 text-slate-700", Overdue: "bg-red-100 text-red-800",
  Inactive: "bg-slate-200 text-slate-700",
};
export const Badge = ({ text }: { text: string }) => (
  <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${BADGE[text] ?? "bg-slate-100 text-slate-700"}`}>{text}</span>
);

type Variant = "primary" | "secondary" | "danger";
const V: Record<Variant, string> = {
  primary: "bg-navy-800 hover:bg-navy-700 text-white",
  secondary: "bg-white border border-slate-300 hover:bg-slate-50 text-slate-800",
  danger: "bg-red-700 hover:bg-red-800 text-white",
};
export const Btn = ({ variant = "secondary", className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) => (
  <button {...p} className={`rounded px-3 py-1.5 text-sm disabled:opacity-50 disabled:cursor-not-allowed ${V[variant]} ${className}`} />
);

export const Loading = () => <div className="text-slate-500 py-6" role="status">Loading</div>;
export const ErrorBox = ({ text }: { text: string }) => (
  <div className="border border-red-200 bg-red-50 text-red-800 text-sm rounded px-4 py-3 my-3">{text}</div>
);
export const Empty = ({ text }: { text: string }) => <div className="py-10 text-center text-slate-500 text-sm">{text}</div>;
export const Card = ({ title, children, action }: { title?: string; children: ReactNode; action?: ReactNode }) => (
  <section className="bg-white border border-slate-200 rounded p-4 mb-4">
    {(title || action) && <div className="flex items-center justify-between mb-3">
      <h2 className="text-sm font-semibold">{title}</h2>{action}</div>}
    {children}
  </section>
);
export const Th = ({ children }: { children?: ReactNode }) => <th className="px-3 py-2 font-medium text-left whitespace-nowrap">{children}</th>;
export const Td = ({ children, className = "" }: { children?: ReactNode; className?: string }) =>
  <td className={`px-3 py-2 whitespace-nowrap ${className}`}>{children ?? "-"}</td>;
export const Table = ({ head, children }: { head: string[]; children: ReactNode }) => (
  <div className="overflow-x-auto"><table className="min-w-full text-sm">
    <thead className="bg-slate-100"><tr>{head.map((h) => <Th key={h}>{h}</Th>)}</tr></thead>
    <tbody className="divide-y divide-slate-100">{children}</tbody></table></div>
);
export const dt = (v?: string | null) => (v ? v.replace("T", " ").slice(0, 16) : "-");
export const Select = (p: React.SelectHTMLAttributes<HTMLSelectElement>) =>
  <select {...p} className={`border border-slate-300 rounded px-2 py-1.5 text-sm bg-white ${p.className ?? ""}`} />;
