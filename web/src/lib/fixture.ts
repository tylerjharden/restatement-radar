import type { DiffToken, Drift } from "./types";

export const FIXTURE_ID = "HFXI";
export const FIXTURE_COMPARE_DATE = "2022-12-12";
export const FIXTURE_ITEM_402_DATE = "2023-05-08";
export const FIXTURE_LEAD_DAYS = 147;

export type FixtureNode = {
  id: string;
  label: string;
  filed: string;
  dateLabel: string;
  drift: Drift;
  postCutoff: boolean;
  x: number;
};

export const FIXTURE_NODES: FixtureNode[] = [
  { id: "fy21", label: "FY21 10-K", filed: "2022-02-24", dateLabel: "2022-02-24", drift: "none", postCutoff: false, x: 90 },
  { id: "q1", label: "FY22 Q1 10-Q", filed: "2022-05-05", dateLabel: "2022-05-05", drift: "none", postCutoff: false, x: 230 },
  { id: "q2", label: "FY22 Q2 10-Q", filed: "2022-08-04", dateLabel: "2022-08-04", drift: "none", postCutoff: false, x: 400 },
  { id: "q3", label: "FY22 Q3 10-Q", filed: "2022-11-03", dateLabel: "2022-11-03", drift: "mutated", postCutoff: false, x: 560 },
  { id: "fy22", label: "FY22 10-K", filed: "2022-12-12", dateLabel: "2022-12-12", drift: "deleted", postCutoff: false, x: 760 },
  { id: "q1-23", label: "FY23 Q1 10-Q", filed: "2023-02-02", dateLabel: "2023-02-02", drift: "mutated", postCutoff: false, x: 960 },
  { id: "amend", label: "FY22 10-K/A", filed: "2023-06-01", dateLabel: "post-cutoff", drift: "none", postCutoff: true, x: 1270 },
];

export const FIXTURE_BASE_ID = "q2";
export const FIXTURE_COMPARE_ID = "fy22";
export const FIXTURE_BARRIER_X = 1170;

export type FixtureParagraph = {
  id: string;
  base: DiffToken[];
  target: DiffToken[];
};

export const FIXTURE_PARAGRAPHS: FixtureParagraph[] = [
  {
    id: "p1",
    base: [
      { text: "Revenue from multi-year service agreements is recognized ", op: "eq" },
      { text: "ratably over the contractual term", op: "mut_old" },
      { text: ".", op: "eq" },
    ],
    target: [
      { text: "Revenue from multi-year service agreements is recognized ", op: "eq" },
      { text: "upon delivery of the initial service milestone", op: "mut_new" },
      { text: ".", op: "eq" },
    ],
  },
  {
    id: "p2",
    base: [
      { text: "Variable consideration, including volume rebates, is constrained until it is probable that a significant reversal will not occur,", op: "del" },
      { text: " and is reassessed each reporting period.", op: "eq" },
    ],
    target: [
      { text: "CLAUSE REMOVED · NO DISCLOSURE", op: "removed_marker" },
      { text: " Estimates are reassessed each reporting period.", op: "eq" },
    ],
  },
  {
    id: "p3",
    base: [
      { text: "Bill-and-hold arrangements are recognized ", op: "eq" },
      { text: "only upon written customer acceptance", op: "mut_old" },
      { text: ".", op: "eq" },
    ],
    target: [
      { text: "Bill-and-hold arrangements are recognized ", op: "eq" },
      { text: "when control is deemed transferred", op: "mut_new" },
      { text: ".", op: "eq" },
    ],
  },
];

export const FIXTURE_LEDGER = [
  { id: "p2", op: "DELETED", severity: "high" as const, title: "Rebate constraint clause deleted", cite: "Note 7 ¶2 · p.18 → p.74" },
  { id: "p1", op: "MUTATED", severity: "high" as const, title: "Ratable timing becomes milestone", cite: "Note 7 ¶1 · p.18 → p.74" },
  { id: "p3", op: "MUTATED", severity: "med" as const, title: "Acceptance test softened", cite: "Note 7 ¶3 · p.18 → p.74" },
];
