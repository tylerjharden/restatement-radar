"use client";

import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Item, ItemContent, ItemGroup, ItemTitle } from "@/components/ui/item";
import { Kbd } from "@/components/ui/kbd";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Separator } from "@/components/ui/separator";
import { Slider } from "@/components/ui/slider";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { LiveReadout } from "@/components/live-readout";
import {
  CutoffBlade,
  FIXTURE_SHEETS,
  ManifestFace,
  PalimpsestStack,
  type SheetModel,
} from "@/components/palimpsest-stack";
import { ScoreLedger } from "@/components/score-ledger";
import { ToolPartRow } from "@/components/tool-part-row";
import type { Benchmark } from "@/lib/types";
import type { ManifestCase } from "@/lib/types";
import {
  FIXTURE_RUN,
  driftRevealed,
  visibleParts,
  type RadarMessage,
  type RunMeta,
} from "@/lib/drift";
import { FIXTURE_LEAD_DAYS } from "@/lib/fixture";

const ERASURE = [
  { para: "p2", op: "DELETED", title: "Rebate constraint clause", cite: "¶2 · p.18 → p.74" },
  { para: "p1", op: "MUTATED", title: "Ratable timing to milestone", cite: "¶1 · p.18 → p.74" },
  { para: "p3", op: "MUTATED", title: "Acceptance test softened", cite: "¶3 · p.18 → p.74" },
] as const;

type ThemeName = "dark" | "paper";

type CaseChoice = {
  id: string;
  ticker: string;
  name: string;
  caseIndex: string;
  control: boolean;
};

function manifestSheets(item: ManifestCase): SheetModel[] {
  const filings = [...item.filings].sort((a, b) => a.filed.localeCompare(b.filed)).slice(-5);
  return filings.map((filing) => ({
    id: filing.accession,
    tab: filing.period ? `${filing.form} ${filing.period}` : filing.form,
    form: filing.form,
    filed: filing.filed,
    note: filing.form,
    cite: filing.accession,
  }));
}

function metaFor(count: number, total: number, playing: boolean): RunMeta {
  const base = FIXTURE_RUN.metadata ?? {
    runId: "fixture",
    run: 1 as const,
    system: "savant" as const,
    step: 31,
    steps: 31,
    tokens: 212000,
    elapsedMs: 21600,
    source: "fixture" as const,
  };
  if (!playing) return base;
  const step = Math.max(1, Math.round((base.steps * count) / total));
  return { ...base, step: Math.min(step, base.steps), elapsedMs: Math.round((base.elapsedMs * count) / total) };
}

export function RadarApp({ benchmark, cases }: { benchmark: Benchmark; cases: ManifestCase[] }) {
  const choices: CaseChoice[] = [
    { id: "HFXI", ticker: "HFXI", name: "Halvorsen Fixture Industries", caseIndex: "07/10", control: false },
    ...cases.map((item) => ({
      id: item.id,
      ticker: item.ticker,
      name: item.company_name,
      caseIndex: item.id,
      control: item.is_control,
    })),
  ];
  const [caseId, setCaseId] = useState("HFXI");
  const [theme, setTheme] = useState<ThemeName>("dark");
  const [open, setOpen] = useState(false);
  const [frontId, setFrontId] = useState("fy22");
  const [baseId, setBaseId] = useState("q2");
  const [selected, setSelected] = useState<string>("p2");
  const [pulse, setPulse] = useState(0);
  const [ready, setReady] = useState(false);
  const [finalFrame, setFinalFrame] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [booting, setBooting] = useState(false);
  const [wide, setWide] = useState(false);
  const [partCount, setPartCount] = useState(FIXTURE_RUN.parts.length);

  const active = cases.find((item) => item.id === caseId) ?? null;
  const sample = caseId === "HFXI";
  const sheets = useMemo(() => (sample || !active ? FIXTURE_SHEETS : manifestSheets(active)), [sample, active]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const isHero = params.get("hero") === "1";
    const holdBoot = params.get("boot") === "1";
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const desktop = window.matchMedia("(min-width: 1024px)").matches;
    if (!isHero) setBooting(true);
    let cancel = false;
    document.fonts.ready.then(() => {
      if (cancel) return;
      if (holdBoot) {
        setFinalFrame(true);
        setPlaying(false);
        setWide(false);
        setBooting(true);
        setReady(true);
        return;
      }
      const stay = isHero || reduce || !desktop;
      setFinalFrame(stay);
      setPlaying(!stay);
      setWide(!isHero && desktop);
      setBooting(false);
      setReady(true);
    });
    return () => {
      cancel = true;
    };
  }, []);

  useEffect(() => {
    if (!playing) {
      setPartCount(FIXTURE_RUN.parts.length);
      return;
    }
    setPartCount(0);
    const timer = window.setInterval(() => {
      setPartCount((current) => (current >= FIXTURE_RUN.parts.length ? current : current + 1));
    }, 720);
    return () => window.clearInterval(timer);
  }, [playing]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target;
      if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen(true);
        return;
      }
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const index = sheets.findIndex((sheet) => sheet.id === frontId);
      const next = event.key === "ArrowRight" ? index + 1 : index - 1;
      const sheet = sheets[next];
      if (!sheet) return;
      event.preventDefault();
      if (sheet.id === baseId) {
        const other = sheets.find((item) => item.id !== sheet.id);
        if (other) setBaseId(other.id);
      }
      setFrontId(sheet.id);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sheets, frontId, baseId]);

  function chooseCase(id: string) {
    setCaseId(id);
    setOpen(false);
    if (id === "HFXI") {
      setFrontId("fy22");
      setBaseId("q2");
      setSelected("p2");
      return;
    }
    const item = cases.find((row) => row.id === id);
    if (!item) return;
    const next = manifestSheets(item);
    setFrontId(next[next.length - 1]?.id ?? id);
    setBaseId(next[Math.max(0, next.length - 2)]?.id ?? id);
    setSelected("p2");
  }

  function chooseFront(id: string) {
    if (id === baseId) {
      const other = sheets.find((sheet) => sheet.id !== id);
      if (other) setBaseId(other.id);
    }
    setFrontId(id);
  }

  function chooseRange(nextBase: string, nextFront: string) {
    setBaseId(nextBase);
    setFrontId(nextFront);
  }

  function focusCompareBrush() {
    document.querySelector<HTMLInputElement>("#range-brush input")?.focus();
  }

  function choosePara(para: string) {
    setSelected(para);
    setPulse((value) => value + 1);
  }

  const parts = visibleParts(FIXTURE_RUN, sample ? partCount : FIXTURE_RUN.parts.length);
  const revealed = driftRevealed(parts);
  const tool = parts.find((part): part is Extract<RadarMessage["parts"][number], { type: "tool-diff_filing" }> => part.type === "tool-diff_filing");
  const meta = metaFor(partCount, FIXTURE_RUN.parts.length, playing && sample);
  const status = meta.step >= meta.steps ? "ready" : "streaming";
  const choice = choices.find((item) => item.id === caseId) ?? choices[0];
  const lead = sample ? String(FIXTURE_LEAD_DAYS) : null;
  const baseSheet = sheets.find((sheet) => sheet.id === baseId) ?? sheets[0];
  const frontSheet = sheets.find((sheet) => sheet.id === frontId) ?? sheets[sheets.length - 1];
  const fixtures = choices.filter((item) => item.id === "HFXI");
  const targets = choices.filter((item) => item.id !== "HFXI" && !item.control);
  const controls = choices.filter((item) => item.control);

  const evidence = (
    <PalimpsestStack
      sheets={sheets}
      frontId={frontId}
      baseId={baseId}
      onFront={chooseFront}
      sample={sample && frontId === "fy22"}
      revealed={sample && (revealed.mutated.size > 0 || revealed.deleted.has("p2"))}
      struck={sample && revealed.deleted.has("p2")}
      final={finalFrame}
      selected={selected}
      pulse={pulse}
      onCompare={focusCompareBrush}
      face={
        active ? (
          <ManifestFace
            title="Primary-document text is not in this manifest."
            detail={manifestDetail(active)}
          />
        ) : (
          <ManifestFace title="Sample pair only." detail="This sheet has no word-level diff in the fixture." />
        )
      }
      blade={
        <CutoffBlade
          still={finalFrame}
          label={
            sample
              ? "ITEM 4.02 · NON-RELIANCE 8-K · 2023-05-08"
              : active?.is_control
                ? "NO ITEM 4.02 IN SUBMISSIONS"
                : `ITEM 4.02 · ${active?.item_402?.filed ?? ""}`
          }
          lead={lead ? `+${lead} days after the first flag` : null}
        />
      }
    />
  );

  const side = (
    <div className="side">
      {tool && sample ? <ToolPartRow part={tool} open={!finalFrame} /> : null}
      <section className="erasure" aria-label="Erasure log">
        <header className="secth">
          <span className="sn">02</span>
          <span>Erasure log</span>
        </header>
        <ItemGroup>
          {sample
            ? ERASURE.map((row) => (
                <Item
                  key={row.para}
                  className={selected === row.para ? "erase on" : "erase"}
                  render={<button type="button" data-para={row.para} />}
                  onClick={() => choosePara(row.para)}
                >
                  <Badge variant="outline" className={`op ${row.op.toLowerCase()}`}>
                    {row.op}
                  </Badge>
                  <ItemContent>
                    <ItemTitle>{row.title}</ItemTitle>
                  </ItemContent>
                  <span className="erase-cite">{row.cite}</span>
                </Item>
              ))
            : (
                <Item className="erase">
                  <ItemContent>
                    <ItemTitle>No word-level diff</ItemTitle>
                  </ItemContent>
                </Item>
              )}
        </ItemGroup>
      </section>
      {lead ? (
        <p className="lead">
          <span className="lead-num">{lead}</span>
          <span className="lead-unit">d</span>
          <span className="lead-cap">
            from the first flagged filing
            <br />
            to the Item 4.02 8-K
          </span>
        </p>
      ) : (
        <p className="lead quiet-lead">Lead time stays blank until a filing body is in the pack.</p>
      )}
      <ScoreLedger benchmark={benchmark} />
    </div>
  );

  return (
    <div className={ready ? "shell ready" : "shell"} data-ready={ready ? "true" : "false"} data-case={caseId}>
      <header className="toprule">
        <span className="mark">th</span>
        <span className="dom">
          tylerjharden.dev <span>/ Restatement Radar</span>
        </span>
        <span className="metaphor">palimpsest</span>
        <Separator orientation="vertical" className="vrule" />
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger className="case-btn" data-case-trigger>
            case {choice.caseIndex} · {choice.ticker} · {choice.name}
          </PopoverTrigger>
          <PopoverContent className="case-pop" align="start">
            <Command>
              <CommandInput placeholder="Filter cases" />
              <CommandList>
                <CommandEmpty>No matching case</CommandEmpty>
                <CommandGroup heading="Fixture">
                  {fixtures.map((item) => (
                    <CommandItem key={item.id} value={`${item.ticker} ${item.name}`} data-case-id={item.id} onSelect={() => chooseCase(item.id)}>
                      {item.ticker} · {item.name}
                    </CommandItem>
                  ))}
                </CommandGroup>
                <CommandGroup heading="Targets">
                  {targets.map((item) => (
                    <CommandItem key={item.id} value={`${item.ticker} ${item.name}`} data-case-id={item.id} onSelect={() => chooseCase(item.id)}>
                      {item.ticker} · {item.name}
                    </CommandItem>
                  ))}
                </CommandGroup>
                <CommandGroup heading="Controls">
                  {controls.map((item) => (
                    <CommandItem key={item.id} value={`${item.ticker} ${item.name} control`} data-case-id={item.id} onSelect={() => chooseCase(item.id)}>
                      {item.ticker} · {item.name}
                    </CommandItem>
                  ))}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
        <span className="spacer" />
        <span className="kv">n=3</span>
        <span className="kv">Savant vs Fair RAG+RR</span>
        <a className="handle" href="https://x.com/tylerjharden">
          @tylerjharden
        </a>
        <ToggleGroup
          value={[theme]}
          onValueChange={(next) => {
            const picked = next[next.length - 1];
            if (picked === "dark" || picked === "paper") setTheme(picked);
          }}
          size="sm"
          spacing={0}
        >
          <ToggleGroupItem value="dark">Dark</ToggleGroupItem>
          <ToggleGroupItem value="paper" data-theme-toggle>
            Paper
          </ToggleGroupItem>
        </ToggleGroup>
      </header>
      <main className="stage">
        <p className="idx">
          {sample
            ? "01 Palimpsest · Note 7 revenue recognition · 9 filings"
            : `01 ${active?.ticker ?? ""} · packed through ${active?.cutoff ?? ""} · ${active?.filings.length ?? 0} filings`}
        </p>
        <div className="headline-row">
          <h1 className="disp">
            {sample ? (
              <>
                The footnote changed <em>{lead} days</em>
                <br />
                <span className="dim">before anyone restated.</span>
              </>
            ) : (
              <>
                Filings packed through <em>{active?.cutoff}</em>
                <br />
                <span className="dim">{active?.company_name}</span>
              </>
            )}
          </h1>
          <LiveReadout meta={meta} status={status} showProgress={playing} />
        </div>
        {booting ? (
          <div className="boot" aria-busy="true">
            <p className="sr-only">Loading filings</p>
            <div className="boot-stack">
              <Skeleton className="boot-sheet" />
            </div>
            <div className="boot-side">
              <Skeleton className="boot-row" />
              <Skeleton className="boot-row" />
              <Skeleton className="boot-row" />
            </div>
          </div>
        ) : wide ? (
          <ResizablePanelGroup orientation="horizontal" className="columns">
            <ResizablePanel defaultSize="68" minSize="40">
              {evidence}
            </ResizablePanel>
            <ResizableHandle />
            <ResizablePanel defaultSize="32" minSize="24">
              {side}
            </ResizablePanel>
          </ResizablePanelGroup>
        ) : (
          <div className="columns locked">
            <div className="evidence">{evidence}</div>
            {side}
          </div>
        )}
        {booting ? null : (
        <div className="keys">
          <Kbd>←</Kbd>
          <Kbd>→</Kbd>
          <span className="compare-pair" data-compare-pair>
            <b>BASE</b>
            {baseSheet?.tab}
            <span aria-hidden="true">→</span>
            <b>COMPARE</b>
            {frontSheet?.tab}
          </span>
          <div className="range-brush">
            <Slider
              id="range-brush"
              className="range"
              min={0}
              max={Math.max(sheets.length - 1, 1)}
              step={1}
              minStepsBetweenValues={1}
              thumbGlyphs={["B", "C"]}
              thumbAriaLabels={["Base filing", "Compare filing"]}
              valueText={(index) => sheets[index]?.tab ?? ""}
              value={[
                Math.min(sheetIndex(sheets, baseId), sheetIndex(sheets, frontId)),
                Math.max(sheetIndex(sheets, baseId), sheetIndex(sheets, frontId)),
              ]}
              onValueChange={(value) => {
                if (!Array.isArray(value) || value.length < 2 || value[0] === value[1]) return;
                const nextBase = sheets[value[0]];
                const nextFront = sheets[value[1]];
                if (nextBase && nextFront) chooseRange(nextBase.id, nextFront.id);
              }}
            />
          </div>
          <span className="diff-legend">
            <span className="ins">inserted</span>
            <span className="residue">deleted</span>
          </span>
          <Kbd>⌘</Kbd>
          <Kbd>K</Kbd>
          <span>cases</span>
        </div>
        )}
      </main>
      <footer className="foot">
        <span>
          {sample
            ? "HFXI · Halvorsen Fixture Industries"
            : `${active?.id} · ${active?.ticker} · CIK ${active?.cik}${active?.is_control ? " · control" : ""}`}
        </span>
        <Tooltip>
          <TooltipTrigger className="foot-tip">Filing dates are the manifest. Word diffs are the fixture pair.</TooltipTrigger>
          <TooltipContent>Post-cutoff Item 4.02 filings stay outside the pack.</TooltipContent>
        </Tooltip>
        <Badge variant="outline" className="fixture-badge">
          {benchmark.provenance.source === "live"
            ? "LIVE SCORECARD · WORD DIFFS ARE A FIXTURE"
            : "MOCKUP FIXTURE · WIRE TO LIVE BENCHMARK JSON"}
        </Badge>
      </footer>
    </div>
  );
}

function sheetIndex(sheets: { id: string }[], id: string): number {
  const index = sheets.findIndex((sheet) => sheet.id === id);
  return index < 0 ? 0 : index;
}

function manifestDetail(item: ManifestCase): string {
  if (item.is_control || item.item_402 === null) {
    return `No-restatement control packed through ${item.cutoff}. Submissions JSON for this CIK contains no Item 4.02. There are no scoring pairs.`;
  }
  const pairs = item.scoring_pairs.map((pair) => `${pair[0]} ${pair[1]}`).join("; ");
  const held = item.non_target_accessions.length
    ? ` Earlier Item 4.02 accession ${item.non_target_accessions.join(", ")} stays in context and is not a scoring target.`
    : "";
  return `Context is packed through ${item.cutoff}. Item 4.02 ${item.item_402.accession} filed ${item.item_402.filed} is outside the pack. Scoring pairs: ${pairs}.${held}`;
}
