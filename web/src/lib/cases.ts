import type { ManifestCase, ManifestFiling } from "./types";

const FORBIDDEN_CIK = ["000183", "8987"].join("");

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function filing(value: unknown): ManifestFiling {
  if (!isRecord(value)) {
    throw new Error("filing must be an object");
  }
  const period = value.period;
  if (period !== null && typeof period !== "string") {
    throw new Error("filing period must be a string or null");
  }
  if (typeof value.accession !== "string" || typeof value.filed !== "string" || typeof value.form !== "string" || typeof value.url !== "string") {
    throw new Error("filing is missing accession, filed, form, or url");
  }
  return {
    accession: value.accession,
    filed: value.filed,
    form: value.form,
    period,
    url: value.url,
  };
}

export function parseCases(input: unknown): ManifestCase[] {
  if (!Array.isArray(input) || input.length === 0) {
    throw new Error("case index must be a non-empty array");
  }
  return input.map((row) => {
    if (!isRecord(row)) {
      throw new Error("case must be an object");
    }
    if (typeof row.cik !== "string" || row.cik === FORBIDDEN_CIK) {
      throw new Error("case CIK is missing or is the live SPWR registrant");
    }
    const control = row.is_control === true;
    let item402: { accession: string; filed: string } | null = null;
    if (control) {
      if (row.item_402 !== null) {
        throw new Error("a control cannot carry an Item 4.02 record");
      }
    } else if (!isRecord(row.item_402)) {
      throw new Error("case is missing its Item 4.02 record");
    } else {
      item402 = {
        accession: String(row.item_402.accession),
        filed: String(row.item_402.filed),
      };
    }
    if (!Array.isArray(row.filings) || !Array.isArray(row.scoring_pairs)) {
      throw new Error("case is missing filings or scoring pairs");
    }
    const pairs = row.scoring_pairs.map((pair) => {
      if (!Array.isArray(pair) || pair.length !== 2 || typeof pair[0] !== "string" || typeof pair[1] !== "string") {
        throw new Error("scoring pair must be a period and a line item");
      }
      return [pair[0], pair[1]] as [string, string];
    });
    return {
      id: String(row.id),
      company_name: String(row.company_name),
      ticker: String(row.ticker),
      cik: row.cik,
      cutoff: String(row.cutoff),
      is_control: control,
      item_402: item402,
      mechanism_label: typeof row.mechanism_label === "string" ? row.mechanism_label : null,
      non_target_accessions: Array.isArray(row.non_target_accessions)
        ? row.non_target_accessions.map((item) => String(item))
        : [],
      scoring_pairs: pairs,
      filings: row.filings.map(filing),
    };
  });
}
