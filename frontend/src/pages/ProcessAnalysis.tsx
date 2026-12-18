import { useSearchParams } from "react-router-dom";
import { buildQuery } from "../lib/format";
import BottleneckSection from "./process/BottleneckSection";
import FilterBar, { EMPTY, FilterValues } from "./process/FilterBar";
import FrameworkSection from "./process/FrameworkSection";
import ReworkSection from "./process/ReworkSection";
import { FlowSection, OverviewSection } from "./process/StagesSection";
import TimeSection from "./process/TimeSection";

const KEYS = Object.keys(EMPTY) as (keyof FilterValues)[];

export default function ProcessAnalysis() {
  const [sp, setSp] = useSearchParams();
  const value = Object.fromEntries(KEYS.map((k) => [k, sp.get(k) ?? ""])) as unknown as FilterValues;
  const onChange = (patch: Partial<FilterValues>) => {
    const n = new URLSearchParams(sp);
    Object.entries(patch).forEach(([k, v]) => (v ? n.set(k, v as string) : n.delete(k)));
    setSp(n, { replace: true });
  };
  const error = value.date_from && value.date_to && value.date_from > value.date_to ? "The From date must be on or before the To date." : "";
  const query = buildQuery(value as unknown as Record<string, string>);
  return (
    <div>
      <h1 className="text-2xl font-semibold mb-1">Process Analysis</h1>
      <p className="text-sm text-slate-500 mb-4">Where work waits, accumulates, is handed off and is sent back, calculated from recorded stage history, work logs and rework records. This page is read-only.</p>
      <FilterBar value={value} onChange={onChange} error={error} />
      {error ? null : (
        <>
          <OverviewSection query={query} />
          <TimeSection query={query} />
          <BottleneckSection query={query} />
          <ReworkSection query={query} />
          <FlowSection query={query} />
          <FrameworkSection query={query} />
        </>)}
    </div>
  );
}
