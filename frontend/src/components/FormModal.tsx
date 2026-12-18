import { FormEvent, useState } from "react";
import { Modal } from "./Modal";
import { Btn } from "./ui";

export interface FieldDef {
  name: string; label: string; type?: "text" | "textarea" | "number" | "date" | "select";
  required?: boolean; options?: { value: string | number; label: string }[];
  min?: number; max?: number; step?: number; help?: string; full?: boolean;
}
type Vals = Record<string, string>;

export default function FormModal({ title, fields, initial = {}, submitLabel = "Save", validate, onSubmit, onClose }: {
  title: string; fields: FieldDef[]; initial?: object; submitLabel?: string;
  validate?: (v: Record<string, any>) => string | null;
  onSubmit: (payload: Record<string, any>) => Promise<void>; onClose: () => void;
}) {
  const [vals, setVals] = useState<Vals>(() =>
    Object.fromEntries(fields.map((f) => [f.name, (initial as Record<string, unknown>)[f.name] == null ? "" : String((initial as Record<string, unknown>)[f.name])])));
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const payload = () => {
    const out: Record<string, any> = {};
    for (const f of fields) {
      const raw = vals[f.name].trim();
      if (raw === "") out[f.name] = null;
      else if (f.type === "number") out[f.name] = Number(raw);
      else if (f.type === "select" && f.options?.length && typeof f.options[0].value === "number") out[f.name] = Number(raw);
      else out[f.name] = raw;
    }
    return out;
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    for (const f of fields) {
      const raw = vals[f.name].trim();
      if (f.required && raw === "") return setErr(`${f.label} is required.`);
      if (f.type === "number" && raw !== "") {
        const n = Number(raw);
        if (Number.isNaN(n)) return setErr(`${f.label} must be a number.`);
        if (f.min !== undefined && n < f.min) return setErr(`${f.label} must be at least ${f.min}.`);
        if (f.max !== undefined && n > f.max) return setErr(`${f.label} must be at most ${f.max}.`);
      }
    }
    const p = payload();
    const v = validate?.(p);
    if (v) return setErr(v);
    setBusy(true);
    try { await onSubmit(p); } catch (x) { setErr((x as Error).message); setBusy(false); }
  };

  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <div className="grid grid-cols-2 gap-3">
          {fields.map((f) => (
            <div key={f.name} className={f.type === "textarea" || f.full ? "col-span-2" : ""}>
              <label className="block text-sm mb-1" htmlFor={`f-${f.name}`}>{f.label}{f.required && <span className="text-red-600"> *</span>}</label>
              {f.type === "textarea" ? (
                <textarea id={`f-${f.name}`} rows={3} className="w-full border border-slate-300 rounded px-3 py-2 text-sm"
                  value={vals[f.name]} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} />
              ) : f.type === "select" ? (
                <select id={`f-${f.name}`} className="w-full border border-slate-300 rounded px-2 py-2 text-sm bg-white"
                  value={vals[f.name]} onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })}>
                  {!f.required && <option value="">None</option>}
                  {f.required && vals[f.name] === "" && <option value="">Select</option>}
                  {f.options?.map((o) => <option key={o.value} value={String(o.value)}>{o.label}</option>)}
                </select>
              ) : (
                <input id={`f-${f.name}`} type={f.type ?? "text"} min={f.min} max={f.max} step={f.step}
                  className="w-full border border-slate-300 rounded px-3 py-2 text-sm" value={vals[f.name]}
                  onChange={(e) => setVals({ ...vals, [f.name]: e.target.value })} />
              )}
              {f.help && <div className="text-xs text-slate-500 mt-1">{f.help}</div>}
            </div>
          ))}
        </div>
        {err && <div className="mt-4 text-sm text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2" role="alert">{err}</div>}
        <div className="flex justify-end gap-2 mt-5">
          <Btn type="button" onClick={onClose} disabled={busy}>Cancel</Btn>
          <Btn type="submit" variant="primary" disabled={busy}>{busy ? "Saving" : submitLabel}</Btn>
        </div>
      </form>
    </Modal>
  );
}
