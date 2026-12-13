import type {
  Benchmark,
  Metric,
  Provenance,
  ProvenanceSource,
  Scorecard,
  Slot,
  SystemScore,
  Verification,
} from "./types";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredString(record: Record<string, unknown>, key: string): string {
  const value = record[key];
  if (typeof value !== "string" || value.trim() === "") {
    throw new Error(`benchmark field ${key} must be a string`);
  }
  return value;
}

function metric(value: unknown, key: string): Metric {
  if (!isRecord(value) || typeof value.display !== "string" || !Array.isArray(value.perRun) || value.perRun.length !== 3) {
    throw new Error(`metric ${key} needs a display string and three per-run values`);
  }
  const perRun = value.perRun.map((item) => {
    if (typeof item !== "string") {
      throw new Error(`metric ${key} per-run values must be strings`);
    }
    return item;
  });
  return { display: value.display, perRun: [perRun[0], perRun[1], perRun[2]] };
}

function verification(value: unknown): Verification {
  if (!isRecord(value) || typeof value.label !== "string" || typeof value.passed !== "number" || value.of !== 3) {
    throw new Error("verification needs a label, a passed count, and of: 3");
  }
  return { label: value.label, passed: value.passed, of: 3 };
}

function system(value: unknown): SystemScore {
  if (!isRecord(value)) {
    throw new Error("scorecard system must be an object");
  }
  const kind = value.system;
  if (kind !== "savant" && kind !== "fair_rag_rr") {
    throw new Error("scorecard system must be savant or fair_rag_rr");
  }
  if (!isRecord(value.metrics)) {
    throw new Error("scorecard system is missing metrics");
  }
  const metrics: Record<string, Metric> = {};
  for (const [key, item] of Object.entries(value.metrics)) {
    metrics[key] = metric(item, key);
  }
  return {
    system: kind,
    name: requiredString(value, "name"),
    descriptor: requiredString(value, "descriptor"),
    metrics,
    verification: verification(value.verification),
  };
}

function slot(value: unknown): Slot {
  if (!isRecord(value)) {
    throw new Error("scorecard slot must be an object");
  }
  return {
    key: requiredString(value, "key"),
    label: requiredString(value, "label"),
    lowerIsBetter: value.lowerIsBetter === true,
  };
}

export function parseBenchmark(input: unknown): Benchmark {
  if (!isRecord(input)) {
    throw new Error("benchmark must be an object");
  }
  if (input.schema_version !== 1) {
    throw new Error("benchmark schema_version must be 1");
  }
  if (!isRecord(input.provenance) || (input.provenance.source !== "fixture" && input.provenance.source !== "live")) {
    throw new Error("benchmark provenance.source must be fixture or live");
  }
  if (!Array.isArray(input.case_ids) || input.case_ids.some((item) => typeof item !== "string")) {
    throw new Error("benchmark case_ids must be strings");
  }
  if (!isRecord(input.scorecard)) {
    throw new Error("benchmark scorecard must be an object");
  }
  const rawSlots = input.scorecard.slots;
  const rawSystems = input.scorecard.systems;
  if (!Array.isArray(rawSlots) || rawSlots.length !== 5) {
    throw new Error("scorecard needs five slots");
  }
  if (!Array.isArray(rawSystems) || rawSystems.length !== 2) {
    throw new Error("scorecard needs two systems");
  }
  if (input.scorecard.n !== 3 || typeof input.scorecard.cases !== "number") {
    throw new Error("scorecard n must be 3 and cases must be a number");
  }
  const slots = rawSlots.map(slot) as Scorecard["slots"];
  const systems = rawSystems.map(system) as Scorecard["systems"];
  for (const item of slots) {
    if (item.key === "verification") {
      continue;
    }
    for (const row of systems) {
      if (!row.metrics[item.key]) {
        throw new Error(`system ${row.system} is missing ${item.key}`);
      }
    }
  }
  const provenance: Provenance = { source: input.provenance.source };
  if (typeof input.provenance.runId === "string") {
    provenance.runId = input.provenance.runId;
  }
  if (typeof input.provenance.date === "string") {
    provenance.date = input.provenance.date;
  }
  return {
    schema_version: 1,
    provenance,
    case_ids: input.case_ids as string[],
    scorecard: {
      n: 3,
      cases: input.scorecard.cases,
      title: requiredString(input.scorecard, "title"),
      slots,
      systems,
    },
  };
}

export function provenanceLabel(provenance: Provenance): string {
  switch (provenance.source) {
    case "fixture":
      return "[SAMPLE FIXTURE]";
    case "live":
      return `run ${provenance.runId ?? "unknown"} · ${provenance.date ?? "undated"}`;
    default: {
      const neverSource: never = provenance.source;
      return neverSource;
    }
  }
}

export function splitDisplay(display: string): { value: string; unit: string } {
  if (display.endsWith("%")) {
    return { value: display.slice(0, -1), unit: "%" };
  }
  if (/^\d+\.\d+s$/.test(display)) {
    return { value: display.slice(0, -1), unit: "s" };
  }
  return { value: display, unit: "" };
}

export function assertKnownSource(source: string): ProvenanceSource {
  switch (source) {
    case "fixture":
    case "live":
      return source;
    default:
      throw new Error(`unknown provenance source: ${source}`);
  }
}
