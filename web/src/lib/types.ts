export type ProvenanceSource = "fixture" | "live";

export type Provenance = {
  source: ProvenanceSource;
  runId?: string;
  date?: string;
};

export type Metric = {
  display: string;
  perRun: [string, string, string];
};

export type Slot = {
  key: string;
  label: string;
  lowerIsBetter?: boolean;
};

export type Verification = {
  label: string;
  passed: number;
  of: 3;
};

export type SystemScore = {
  system: "savant" | "fair_rag_rr";
  name: string;
  descriptor: string;
  metrics: Record<string, Metric>;
  verification: Verification;
};

export type Scorecard = {
  n: 3;
  cases: number;
  title: string;
  slots: [Slot, Slot, Slot, Slot, Slot];
  systems: [SystemScore, SystemScore];
};

export type Benchmark = {
  schema_version: 1;
  provenance: Provenance;
  case_ids: string[];
  scorecard: Scorecard;
};

export type ManifestFiling = {
  accession: string;
  filed: string;
  form: string;
  period: string | null;
  url: string;
};

export type ManifestCase = {
  id: string;
  company_name: string;
  ticker: string;
  cik: string;
  cutoff: string;
  is_control: boolean;
  item_402: { accession: string; filed: string } | null;
  mechanism_label: string | null;
  non_target_accessions: string[];
  scoring_pairs: [string, string][];
  filings: ManifestFiling[];
};

export type TokenOp = "eq" | "del" | "mut_old" | "mut_new" | "removed_marker";

export type DiffToken = {
  text: string;
  op: TokenOp;
};

export type Drift = "none" | "mutated" | "deleted";
