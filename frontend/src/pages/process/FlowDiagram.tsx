import { Flow } from "./types";

// Task movement between stages. Forward moves arc above the stages, rework moves (returns and retests) arc below.
export default function FlowDiagram({ flow }: { flow: Flow }) {
  const n = flow.nodes.length;
  const W = Math.max(560, n * 170), BOX_W = 120, BOX_H = 46, Y = 120, H = 260;
  const cx = (i: number) => 40 + i * ((W - 80 - BOX_W) / Math.max(n - 1, 1)) + BOX_W / 2;
  const idx = new Map(flow.nodes.map((s, i) => [s.stage_id, i]));
  const max = Math.max(1, ...flow.links.map((l) => l.count));
  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[560px]" role="img" aria-label="Task movement across workflow stages">
        <defs>
          <marker id="arrow-f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#0ea5e9" /></marker>
          <marker id="arrow-r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#ef4444" /></marker>
        </defs>
        {flow.links.map((l, k) => {
          const a = idx.get(l.from_stage_id), b = idx.get(l.to_stage_id);
          if (a === undefined || b === undefined) return null;
          const rework = l.kind === "rework", back = b < a;
          const x1 = cx(a), x2 = cx(b), span = Math.abs(b - a);
          const top = !rework, depth = (top ? 28 : back ? 34 : 62) + 18 * span;
          const y0 = top ? Y : Y + BOX_H, yc = top ? Y - depth : Y + BOX_H + depth;
          const mx = (x1 + x2) / 2, my = top ? y0 - depth / 2 - 4 : y0 + depth / 2 + 4;
          return (
            <g key={k} aria-label={`${l.from_stage} to ${l.to_stage} ${l.kind}: ${l.count}`}>
              <title>{`${l.from_stage} to ${l.to_stage} (${l.kind}): ${l.count}`}</title>
              <path d={`M ${x1} ${y0} Q ${mx} ${yc} ${x2} ${y0}`} fill="none" stroke={rework ? "#ef4444" : "#0ea5e9"}
                strokeWidth={1.5 + (5.5 * l.count) / max} strokeDasharray={rework ? "6 4" : undefined} opacity="0.75"
                markerEnd={`url(#arrow-${rework ? "r" : "f"})`} />
              <text x={mx} y={my} textAnchor="middle" fontSize="12" fontWeight="600" fill={rework ? "#b91c1c" : "#0369a1"}>{l.count}</text>
            </g>);
        })}
        {flow.nodes.map((s, i) => (
          <g key={s.stage_id}>
            <rect x={cx(i) - BOX_W / 2} y={Y} width={BOX_W} height={BOX_H} rx="6" fill="#f1f5f9" stroke="#94a3b8" />
            <text x={cx(i)} y={Y + 20} textAnchor="middle" fontSize="12" fontWeight="600" fill="#0f172a">{s.stage}</text>
            <text x={cx(i)} y={Y + 36} textAnchor="middle" fontSize="11" fill="#475569">{s.visits} visits</text>
          </g>))}
        <text x="10" y="16" fontSize="11" fill="#0369a1">Solid blue above: forward moves</text>
        <text x="10" y={H - 8} fontSize="11" fill="#b91c1c">Dashed red below: rework (returns and retests)</text>
      </svg>
    </div>
  );
}
