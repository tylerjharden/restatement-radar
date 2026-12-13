import type { UIMessage } from "ai";

export type RunMeta = {
  runId: string;
  run: 1 | 2 | 3;
  system: "savant" | "fair_rag_rr";
  step: number;
  steps: number;
  tokens: number;
  elapsedMs: number;
  source: "live" | "fixture";
};

/** SDK data-part key. The part type on the wire is `data-drift`. */
export type DriftParts = {
  drift: { para: string; op: "deleted" | "mutated" };
};

export type RadarTools = {
  diff_filing: {
    input: { base: string; target: string; note: string };
    output: { ops: { op: "deleted" | "mutated"; para: string; cite: string }[] };
  };
};

export type RadarMessage = UIMessage<RunMeta, DriftParts, RadarTools>;

export const FIXTURE_RUN: RadarMessage = {
  id: "fixture-hfxi",
  role: "assistant",
  metadata: {
    runId: "fixture",
    run: 1,
    system: "savant",
    step: 31,
    steps: 31,
    tokens: 212000,
    elapsedMs: 21600,
    source: "fixture",
  },
  parts: [
    {
      type: "tool-diff_filing",
      toolCallId: "diff-note-7",
      state: "output-available",
      input: { base: "FY22 Q2 10-Q", target: "FY22 10-K", note: "Note 7" },
      output: {
        ops: [
          { op: "deleted", para: "p2", cite: "¶2 · p.18 → p.74" },
          { op: "mutated", para: "p1", cite: "¶1 · p.18 → p.74" },
          { op: "mutated", para: "p3", cite: "¶3 · p.18 → p.74" },
        ],
      },
    },
    { type: "data-drift", data: { para: "p1", op: "mutated" } },
    { type: "data-drift", data: { para: "p2", op: "deleted" } },
    { type: "data-drift", data: { para: "p3", op: "mutated" } },
  ],
};

export function visibleParts(message: RadarMessage, count: number): RadarMessage["parts"] {
  return message.parts.slice(0, count);
}

export function driftRevealed(parts: RadarMessage["parts"]): { mutated: Set<string>; deleted: Set<string> } {
  const mutated = new Set<string>();
  const deleted = new Set<string>();
  for (const part of parts) {
    if (part.type !== "data-drift") continue;
    if (part.data.op === "deleted") deleted.add(part.data.para);
    if (part.data.op === "mutated") mutated.add(part.data.para);
  }
  return { mutated, deleted };
}

export function formatTokens(tokens: number): string {
  if (tokens >= 1000) {
    const kilo = tokens / 1000;
    const text = kilo >= 100 ? kilo.toFixed(0) : kilo.toFixed(1).replace(/\.0$/, "");
    return `${text}k`;
  }
  return String(tokens);
}

export function formatElapsed(elapsedMs: number): string {
  const total = elapsedMs / 1000;
  const minutes = Math.floor(total / 60);
  const seconds = (total - minutes * 60).toFixed(1).padStart(4, "0");
  return `${String(minutes).padStart(2, "0")}:${seconds}`;
}
