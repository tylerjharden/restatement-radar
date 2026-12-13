"use client";

import { Badge } from "@/components/ui/badge";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { provenanceLabel, splitDisplay } from "@/lib/benchmark";
import type { Benchmark, Metric, SystemScore } from "@/lib/types";

function Runs({ metric }: { metric: Metric }) {
  return (
    <HoverCard>
      <HoverCardTrigger className="num-btn">{splitDisplay(metric.display).value}<Unit display={metric.display} /></HoverCardTrigger>
      <HoverCardContent className="run-card">
        <p>Per run</p>
        <ul>
          {metric.perRun.map((run, index) => (
            <li key={run + String(index)}>
              run {index + 1} · {run}
            </li>
          ))}
        </ul>
      </HoverCardContent>
    </HoverCard>
  );
}

function Unit({ display }: { display: string }) {
  const unit = splitDisplay(display).unit;
  return unit ? <span className="u">{unit}</span> : null;
}

function Check({ system }: { system: SystemScore }) {
  const { passed, of, label } = system.verification;
  const mark = passed === of ? "✓" : "✕";
  return (
    <span className={passed === of ? "chk ok" : "chk no"}>
      <i aria-hidden="true">{mark}</i>
      <span className="sr-only">{label}</span>
      {passed}/{of}
    </span>
  );
}

export function ScoreLedger({ benchmark }: { benchmark: Benchmark }) {
  const { scorecard } = benchmark;
  const [savant, fair] = scorecard.systems;
  return (
    <section className="score" aria-label="Head-to-head ledger">
      <header className="secth">
        <span className="sn">03</span>
        <span>Head-to-head</span>
        <Badge variant="outline" className="sample">
          {provenanceLabel(benchmark.provenance).toLowerCase()}
        </Badge>
      </header>
      <Table className="ledger">
        <TableHeader>
          <TableRow>
            <TableHead>
              n={scorecard.n} runs · {scorecard.cases} cases
            </TableHead>
            <TableHead className="who savant">Savant</TableHead>
            <TableHead className="who fair">Fair RAG</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {scorecard.slots.map((slot) => {
            const quiet = slot.key === "latency";
            return (
              <TableRow key={slot.key}>
                <TableCell>
                  {slot.key === "verification" ? `${savant.verification.label} verified` : slot.label}
                  {slot.lowerIsBetter ? <span className="arr"> ↓</span> : null}
                </TableCell>
                <TableCell className={quiet ? "num quiet" : "num win"} data-col="savant">
                  {slot.key === "verification" ? <Check system={savant} /> : <Runs metric={savant.metrics[slot.key]} />}
                </TableCell>
                <TableCell className="num fair" data-col="fair">
                  {slot.key === "verification" ? <Check system={fair} /> : <Runs metric={fair.metrics[slot.key]} />}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </section>
  );
}
