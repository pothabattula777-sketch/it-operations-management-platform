import { Card } from "./types";

export default function KpiCards({ cards }: { cards: Card[] }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-3 mb-5" aria-label="Key performance indicators">
      {cards.map((k) => {
        const none = k.value === null;
        return (
          <div key={k.key} aria-label={k.label} className="bg-white border border-slate-200 rounded p-4"
            title={`Formula: ${k.formula}\nSource: ${k.source}${k.note ? "\nNote: " + k.note : ""}`}>
            <div className="text-xs text-slate-500">{k.label}</div>
            <div className={`text-2xl font-semibold mt-1 ${none ? "text-slate-400" : ""}`}>{none ? "n/a" : `${k.value}${k.unit === "%" ? "%" : ""}`}
              {!none && k.unit !== "%" && <span className="text-sm font-normal text-slate-500"> {k.unit}</span>}</div>
            <div className="text-xs text-slate-500 mt-1">{k.basis}</div>
            {k.denominator != null && <div className="text-xs text-slate-500">{k.numerator} of {k.denominator}</div>}
            {k.n != null && k.denominator == null && <div className="text-xs text-slate-500">n={k.n}</div>}
            {k.note && <div className="text-xs text-amber-700 mt-1">{k.note}</div>}
          </div>);
      })}
    </div>
  );
}
