import type { Drift } from "@/lib/types";

export type TimelineNode = {
  id: string;
  label: string;
  dateLabel: string;
  drift: Drift;
  postCutoff: boolean;
  x: number;
};

function NodeShape({ node, selected }: { node: TimelineNode; selected: boolean }) {
  if (node.postCutoff) {
    return (
      <circle
        className="node post"
        cx={node.x}
        cy={58}
        r={6}
        fill="var(--surface-2)"
        stroke="var(--text-4)"
        strokeWidth={1.5}
        strokeDasharray="2 2"
      />
    );
  }
  if (selected) {
    return (
      <circle
        className="node"
        cx={node.x}
        cy={58}
        r={8}
        fill="var(--bg)"
        stroke="var(--accent)"
        strokeWidth={2}
      />
    );
  }
  switch (node.drift) {
    case "deleted":
      return (
        <>
          <circle cx={node.x} cy={58} r={14} fill="var(--fail)" opacity={0.25} />
          <circle className="node" cx={node.x} cy={58} r={10} fill="var(--fail)" />
        </>
      );
    case "mutated":
      return <circle className="node" cx={node.x} cy={58} r={9} fill="var(--drift)" />;
    case "none":
      return (
        <circle
          className="node"
          cx={node.x}
          cy={58}
          r={6}
          fill="var(--surface-2)"
          stroke="var(--text-4)"
          strokeWidth={1.5}
        />
      );
    default: {
      const neverDrift: never = node.drift;
      return neverDrift;
    }
  }
}

export function Timeline({
  nodes,
  baseId,
  compareId,
  barrierX,
  barrierLabel,
  width,
  onPick,
}: {
  nodes: TimelineNode[];
  baseId: string;
  compareId: string;
  barrierX: number;
  barrierLabel: string;
  width: number;
  onPick: (id: string) => void;
}) {
  const base = nodes.find((node) => node.id === baseId);
  const compare = nodes.find((node) => node.id === compareId);
  const left = Math.min(base?.x ?? 0, compare?.x ?? 0);
  const right = Math.max(base?.x ?? 0, compare?.x ?? 0);
  return (
    <section className="panel tl" aria-label="Filing timeline">
      <div className="ph">
        <span className="lbl">Filing timeline · 10-K / 10-Q · drift severity</span>
        <div className="spacer" />
        <span className="legend lbl">
          <span><i className="swatch none" />No drift</span>
          <span><i className="swatch mutated" />Mutated</span>
          <span><i className="swatch deleted" />Deleted</span>
        </span>
      </div>
      <svg viewBox={`0 4 ${width} 106`} preserveAspectRatio="none" role="list" style={width > 1400 ? { minWidth: width } : undefined}>
        <defs>
          <linearGradient id="post" x1="0" x2="1">
            <stop offset="0" stopColor="rgba(255,95,95,.10)" />
            <stop offset="1" stopColor="rgba(255,95,95,0)" />
          </linearGradient>
        </defs>
        <line x1={40} y1={58} x2={width - 40} y2={58} stroke="var(--axis)" />
        <rect x={barrierX} y={8} width={Math.max(width - barrierX, 40)} height={100} fill="url(#post)" />
        {base && compare ? (
          <>
            <rect x={left} y={30} width={Math.max(right - left, 8)} height={56} rx={6} fill="var(--accent-soft)" stroke="var(--accent-line)" />
            <line x1={left} y1={58} x2={right} y2={58} stroke="var(--accent)" strokeWidth={2.5} />
          </>
        ) : null}
        {nodes.map((node) => {
          const selected = node.id === baseId || node.id === compareId;
          const compact = !selected && (node.postCutoff || node.drift === "none");
          const dateFill = node.postCutoff ? "var(--text-4)" : selected ? "var(--accent)" : "var(--text-4)";
          const labelFill = selected ? "var(--text-1)" : node.postCutoff ? "var(--text-4)" : "var(--text-3)";
          return (
            <g
              key={node.id}
              role="listitem"
              tabIndex={node.postCutoff ? -1 : 0}
              onClick={() => onPick(node.id)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onPick(node.id);
                }
              }}
            >
              <NodeShape node={node} selected={selected && node.drift === "none" && !node.postCutoff} />
              <text x={node.x} y={compact ? 92 : 104} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={10.5} fill={labelFill} fontWeight={selected ? 600 : 500}>
                {node.label}
              </text>
              <text x={node.x} y={compact ? 30 : 22} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={10.5} fill={dateFill}>
                {selected && !node.postCutoff ? `${node.id === baseId ? "BASE" : "COMPARE"} · ${node.dateLabel}` : node.dateLabel}
              </text>
            </g>
          );
        })}
        <line x1={barrierX} y1={6} x2={barrierX} y2={110} stroke="var(--fail)" strokeWidth={2} />
        <rect x={barrierX - 110} y={44} width={104} height={28} rx={3} fill="var(--bg)" stroke="var(--fail-line)" />
        <text x={barrierX - 58} y={56} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={9.5} fontWeight={700} fill="var(--fail)">
          ITEM 4.02
        </text>
        <text x={barrierX - 58} y={67} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={9} fill="var(--fail)">
          {barrierLabel}
        </text>
      </svg>
    </section>
  );
}
