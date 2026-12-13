"use client";

import { useEffect, useMemo, useState } from "react";
import { DiffView } from "@/components/DiffView";
import { Scorecard } from "@/components/Scorecard";
import { Timeline, type TimelineNode } from "@/components/Timeline";
import {
  FIXTURE_BARRIER_X,
  FIXTURE_BASE_ID,
  FIXTURE_COMPARE_ID,
  FIXTURE_ID,
  FIXTURE_ITEM_402_DATE,
  FIXTURE_LEAD_DAYS,
  FIXTURE_LEDGER,
  FIXTURE_NODES,
} from "@/lib/fixture";
import type { Benchmark, ManifestCase } from "@/lib/types";

type Theme = "dark" | "paper";
type Mode = "split" | "unified";

function themeName(theme: Theme): string {
  switch (theme) {
    case "dark":
      return "Dark";
    case "paper":
      return "Paper";
    default: {
      const neverTheme: never = theme;
      return neverTheme;
    }
  }
}

function manifestTimeline(row: ManifestCase): { nodes: TimelineNode[]; barrierX: number; width: number } {
  const step = 92;
  const nodes = row.filings.map((filing, index) => ({
    id: filing.accession,
    label: filing.form,
    dateLabel: filing.filed,
    drift: "none" as const,
    postCutoff: false,
    x: 48 + index * step,
  }));
  const barrierX = 48 + row.filings.length * step + 24;
  return { nodes, barrierX, width: Math.max(1400, barrierX + 180) };
}

export function RadarApp({ benchmark, manifest }: { benchmark: Benchmark; manifest: ManifestCase[] }) {
  const [caseId, setCaseId] = useState(FIXTURE_ID);
  const [theme, setTheme] = useState<Theme>("dark");
  const [mode, setMode] = useState<Mode>("split");
  const [baseId, setBaseId] = useState(FIXTURE_BASE_ID);
  const [compareId, setCompareId] = useState(FIXTURE_COMPARE_ID);
  const [ledgerId, setLedgerId] = useState(FIXTURE_LEDGER[0].id);
  const [pulseId, setPulseId] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const active = manifest.find((row) => row.id === caseId) ?? null;
  const fixture = caseId === FIXTURE_ID;

  const timeline = useMemo(() => {
    if (fixture || !active) {
      return { nodes: FIXTURE_NODES, barrierX: FIXTURE_BARRIER_X, width: 1400 };
    }
    return manifestTimeline(active);
  }, [active, fixture]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.dataset.app = "rr";
    let cancel = false;
    document.fonts.ready.then(() => {
      if (!cancel) {
        setReady(true);
      }
    });
    return () => {
      cancel = true;
    };
  }, [theme]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target;
      if (target instanceof HTMLElement && (target.tagName === "SELECT" || target.tagName === "INPUT")) {
        return;
      }
      if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") {
        return;
      }
      event.preventDefault();
      nudge(event.key === "ArrowRight" ? 1 : -1);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function chooseCase(nextId: string) {
    setCaseId(nextId);
    setMode("split");
    setPulseId(null);
    if (nextId === FIXTURE_ID) {
      setBaseId(FIXTURE_BASE_ID);
      setCompareId(FIXTURE_COMPARE_ID);
      setLedgerId(FIXTURE_LEDGER[0].id);
      return;
    }
    const row = manifest.find((item) => item.id === nextId);
    if (!row || row.filings.length === 0) {
      return;
    }
    setBaseId(row.filings[0].accession);
    setCompareId(row.filings[row.filings.length - 1].accession);
    setLedgerId(row.scoring_pairs[0]?.join("|") ?? "");
  }

  function pick(id: string) {
    const pre = timeline.nodes.filter((node) => !node.postCutoff);
    const index = pre.findIndex((node) => node.id === id);
    if (index < 0) {
      return;
    }
    const baseIndex = pre.findIndex((node) => node.id === baseId);
    const compareIndex = pre.findIndex((node) => node.id === compareId);
    if (index <= baseIndex) {
      setBaseId(id);
      return;
    }
    if (index >= compareIndex) {
      setCompareId(id);
      return;
    }
    if (index - baseIndex <= compareIndex - index) {
      setBaseId(id);
    } else {
      setCompareId(id);
    }
  }

  function nudge(direction: 1 | -1) {
    const pre = timeline.nodes.filter((node) => !node.postCutoff);
    const compareIndex = pre.findIndex((node) => node.id === compareId);
    const baseIndex = pre.findIndex((node) => node.id === baseId);
    const nextIndex = compareIndex + direction;
    if (nextIndex < 0 || nextIndex >= pre.length) {
      return;
    }
    if (nextIndex <= baseIndex) {
      if (baseIndex + direction < 0) {
        return;
      }
      setBaseId(pre[baseIndex + direction].id);
    }
    setCompareId(pre[nextIndex].id);
  }

  function selectLedger(id: string) {
    setLedgerId(id);
    setPulseId(id);
    window.setTimeout(() => {
      setPulseId((current) => (current === id ? null : current));
    }, 420);
  }

  const baseNode = timeline.nodes.find((node) => node.id === baseId);
  const compareNode = timeline.nodes.find((node) => node.id === compareId);
  const baseLabel = baseNode?.label ?? "";
  const compareLabel = compareNode?.label ?? "";

  return (
    <div className={ready ? "app ready" : "app"} data-app="rr" data-ready={ready ? "true" : "false"}>
      <header className="top">
        <div className="brand">
          <div className="mark">th</div>
          <span className="domain">tylerjharden.dev</span>
        </div>
        <div className="sep" />
        <div className="appname">Restatement <b>Radar</b></div>
        <span className="tag">Silent Footnote Drift</span>
        <div className="spacer" />
        <label className="case">
          <span className="k">case</span>
          <select aria-label="Case" value={caseId} onChange={(event) => chooseCase(event.target.value)}>
            <option value={FIXTURE_ID}>07/10 · HFXI · Halvorsen Fixture Industries</option>
            {manifest.map((row) => (
              <option key={row.id} value={row.id}>
                {row.id} · {row.ticker} · {row.company_name}
              </option>
            ))}
          </select>
        </label>
        <span className="pill acc nc"><span className="dot" />n=3</span>
        <span className="pill">Savant vs Fair RAG+RR</span>
        <button
          type="button"
          className="pill"
          aria-pressed={theme === "paper"}
          onClick={() => setTheme(theme === "dark" ? "paper" : "dark")}
        >
          {themeName(theme)}
        </button>
        <div className="sep" />
        <span className="handle">@tylerjharden</span>
      </header>
      <main className="main">
        {fixture ? (
          <div className="hrow">
            <div>
              <div className="lbl acc">Note 7 · Revenue recognition · 9 filings scanned</div>
              <h1 className="h-hero">
                Footnote drift caught <em>{FIXTURE_LEAD_DAYS} days before</em> the restatement{" "}
                <span className="sample-tag">[SAMPLE FIXTURE]</span>
              </h1>
            </div>
            <div className="spacer" />
            <span className="pill acc"><span className="dot" />Pre-cutoff signal</span>
          </div>
        ) : active ? (
          <div className="hrow">
            <div>
              <div className="lbl acc">
                {active.ticker} · CIK {active.cik} · {active.filings.length} filings · cutoff {active.cutoff}
              </div>
              <h1 className="h-hero">
                Filings packed through <em>{active.cutoff}</em>
              </h1>
            </div>
            <div className="spacer" />
            <span className="pill acc"><span className="dot" />T-1 cutoff</span>
          </div>
        ) : null}
        <Timeline
          nodes={timeline.nodes}
          baseId={baseId}
          compareId={compareId}
          barrierX={timeline.barrierX}
          barrierLabel={fixture ? `8-K · ${FIXTURE_ITEM_402_DATE}` : `8-K · ${active?.item_402.filed ?? ""}`}
          width={timeline.width}
          onPick={pick}
        />
        <section className="mid">
          {fixture ? (
            <DiffView
              baseLabel={baseLabel}
              compareLabel={compareLabel}
              mode={mode}
              selectedId={ledgerId}
              pulseId={pulseId}
              onToggle={() => setMode(mode === "split" ? "unified" : "split")}
            />
          ) : active ? (
            <div className="panel note">
              <h2>Scoring pairs inside the cutoff</h2>
              <p>
                Primary-document text is not in this manifest, so there is no word-level footnote diff.
                The pack keeps filings filed on or before {active.cutoff}. The Item 4.02 accession {active.item_402.accession} is outside the context.
              </p>
              <ul>
                {active.scoring_pairs.map((pair) => (
                  <li key={pair.join("|")}>{pair[0]} · {pair[1]}</li>
                ))}
              </ul>
              {active.non_target_accessions.length > 0 ? (
                <p>
                  Earlier Item 4.02 {active.non_target_accessions.join(", ")} is context, not a scoring target.
                </p>
              ) : null}
            </div>
          ) : null}
          <aside className="panel ledger">
            <div className="ph">
              <span className="lbl">
                {fixture ? `Drift ledger · ${baseLabel} → ${compareLabel}` : `Oracle pairs · ${active?.ticker ?? ""}`}
              </span>
            </div>
            <div className="items">
              {fixture
                ? FIXTURE_LEDGER.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={item.id === ledgerId ? "item sel" : "item"}
                      onClick={() => selectLedger(item.id)}
                    >
                      <span className={item.severity === "high" ? "sev h" : "sev m"}>{item.op}</span>
                      <span>
                        <span className="it">{item.title}</span>
                        <span className="im">{item.cite}</span>
                      </span>
                    </button>
                  ))
                : active?.scoring_pairs.map((pair) => {
                    const id = pair.join("|");
                    return (
                      <button
                        key={id}
                        type="button"
                        className={id === ledgerId ? "item sel" : "item"}
                        onClick={() => setLedgerId(id)}
                      >
                        <span className="sev pair">PAIR</span>
                        <span>
                          <span className="it">{pair[1]}</span>
                          <span className="im">{pair[0]}</span>
                        </span>
                      </button>
                    );
                  })}
            </div>
            {fixture ? (
              <div className="signal">
                <div className="s1">PRE-CUTOFF SIGNAL</div>
                <div className="s2">
                  <span className="big">{FIXTURE_LEAD_DAYS}</span>
                  <span className="sample-tag">[SAMPLE FIXTURE]</span>
                  <span className="s3">days from first flag (FY22 10-K) to the Item 4.02 non-reliance 8-K</span>
                </div>
              </div>
            ) : (
              <div className="signal neutral">
                <div className="s1">NO WORD-LEVEL DIFF</div>
                <div className="s2">
                  <span className="s3">
                    Lead time stays blank until filing text is in the corpus. Cutoff {active?.cutoff}. Item 4.02 filed {active?.item_402.filed}.
                  </span>
                </div>
              </div>
            )}
          </aside>
        </section>
        <Scorecard benchmark={benchmark} variant="strip" />
        <Scorecard benchmark={benchmark} variant="card" />
      </main>
      <footer className="foot">
        <span>tylerjharden.dev</span>
        <span>·</span>
        <span>@tylerjharden</span>
        <span>·</span>
        <span>SubQ Contextmaxxing</span>
        <span>·</span>
        <span>Restatement Radar</span>
        <div className="spacer" />
        <span className="fixture">MOCKUP FIXTURE · WIRE TO LIVE BENCHMARK JSON</span>
      </footer>
    </div>
  );
}
