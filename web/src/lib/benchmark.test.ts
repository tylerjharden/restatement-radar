import { describe, expect, it } from "vitest";
import benchmarkJson from "./../data/benchmark.json";
import casesJson from "./../data/cases.json";
import { parseBenchmark, provenanceLabel, splitDisplay } from "./benchmark";
import { parseCases } from "./cases";
import { FIXTURE_COMPARE_DATE, FIXTURE_ITEM_402_DATE, FIXTURE_LEAD_DAYS } from "./fixture";

describe("benchmark contract", () => {
  it("parses the shipped live scorecard and tags it with its run", () => {
    const benchmark = parseBenchmark(benchmarkJson);
    expect(benchmark.schema_version).toBe(1);
    expect(benchmark.provenance.source).toBe("live");
    expect(provenanceLabel(benchmark.provenance)).toMatch(/^run rr-live-n3 · \d{4}-\d{2}-\d{2}$/);
    expect(benchmark.scorecard.cases).toBe(8);
    expect(benchmark.case_ids).toEqual(casesJson.map((row) => row.id));
    for (const row of benchmark.scorecard.systems) {
      expect(row.metrics.detection.perRun).toHaveLength(3);
      expect(row.metrics.detection.display).toMatch(/^\d+\/12$/);
      expect(row.metrics.latency.display).toMatch(/^\d+\.\ds$/);
    }
    expect(benchmark.scorecard.slots[2].lowerIsBetter).toBe(true);
    expect(splitDisplay("21.6s")).toEqual({ value: "21.6", unit: "s" });
    expect(splitDisplay("96%")).toEqual({ value: "96", unit: "%" });
    expect(splitDisplay("3/3")).toEqual({ value: "3/3", unit: "" });
  });

  it("rejects a live-looking scorecard with the wrong schema", () => {
    expect(() => parseBenchmark({ schema_version: 2 })).toThrow(/schema_version/);
  });

  it("loads the manifest companies and refuses the live SPWR registrant", () => {
    const cases = parseCases(casesJson);
    expect(cases.filter((row) => !row.is_control).map((row) => row.cik)).toEqual([
      "0000007084",
      "0001637459",
      "0001093691",
      "0000867773",
    ]);
    expect(cases.filter((row) => row.is_control).map((row) => row.ticker)).toEqual(["DAR", "MZTI", "FCEL", "AMD"]);
    expect(cases.filter((row) => row.is_control).every((row) => row.item_402 === null && row.scoring_pairs.length === 0)).toBe(true);
    expect(cases[0].scoring_pairs.every((pair) => pair[0] === "FY2021" || pair[0] === "FY2022")).toBe(true);
    expect(cases[1].non_target_accessions).toEqual(["0001193125-17-334467"]);
    const forged = structuredClone(casesJson) as Array<Record<string, unknown>>;
    forged[0].cik = ["000183", "8987"].join("");
    expect(() => parseCases(forged)).toThrow(/live SPWR/);
    forged[0].cik = "0000007084";
    forged[4].item_402 = { accession: "0000000000-00-000000", filed: "2020-01-01" };
    expect(() => parseCases(forged)).toThrow(/control cannot carry/);
  });

  it("keeps the sample lead tied to the fixture dates", () => {
    const days = (Date.parse(`${FIXTURE_ITEM_402_DATE}T00:00:00Z`) - Date.parse(`${FIXTURE_COMPARE_DATE}T00:00:00Z`)) / 86400000;
    expect(days).toBe(FIXTURE_LEAD_DAYS);
  });
});
