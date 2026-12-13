"use client";

import type { ReactNode } from "react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { reduced, restatementRadar, spring } from "@/lib/motion";

const BACK_PAPERS = ["#8F8B80", "#A39F94", "#B3AEA2", "#C4BFB3"];

export type SheetModel = {
  id: string;
  tab: string;
  form: string;
  filed: string;
  note: string;
  cite: string;
  dot?: string;
  base?: boolean;
};

export const FIXTURE_SHEETS: SheetModel[] = [
  { id: "fy21", tab: "FY21 10-K", form: "10-K", filed: "2022-02-24", note: "Note 7", cite: "p.61" },
  { id: "q1", tab: "FY22 Q1 10-Q", form: "10-Q", filed: "2022-05-05", note: "Note 7", cite: "p.12" },
  { id: "q2", tab: "FY22 Q2 10-Q", form: "10-Q", filed: "2022-08-04", note: "Note 7", cite: "p.18", dot: "#0B6E9E", base: true },
  { id: "q3", tab: "FY22 Q3 10-Q", form: "10-Q", filed: "2022-11-03", note: "Note 7", cite: "p.16", dot: "#B57A10" },
  { id: "fy22", tab: "FY22 10-K", form: "10-K", filed: "2022-12-12", note: "Note 7 · Revenue recognition", cite: "p.74 ¶1-3" },
];

function variants(source: typeof restatementRadar.frontSheet, still: boolean, reduce: boolean) {
  if (reduce) return reduced(source);
  if (still) return undefined;
  return source;
}

export function PalimpsestStack({
  sheets,
  frontId,
  baseId,
  onFront,
  sample,
  revealed,
  struck,
  final,
  selected,
  pulse,
  face,
  blade,
  onCompare,
}: {
  sheets: SheetModel[];
  frontId: string;
  baseId: string;
  onFront: (id: string) => void;
  sample: boolean;
  revealed: boolean;
  struck: boolean;
  final: boolean;
  selected: string | null;
  pulse: number;
  face: ReactNode;
  blade: ReactNode;
  onCompare: () => void;
}) {
  const prefersReduced = useReducedMotion() === true;
  const still = final || prefersReduced;
  const backs = sheets.filter((sheet) => sheet.id !== frontId);
  const front = sheets.find((sheet) => sheet.id === frontId) ?? sheets[sheets.length - 1];

  return (
    <div className="stack-wrap">
      <Tabs value={frontId} onValueChange={(value) => onFront(String(value))}>
        <TabsList className="stack" aria-label="Filing stack">
          {sheets.map((sheet) => {
            const isFront = sheet.id === front.id;
            const depth = backs.findIndex((item) => item.id === sheet.id);
            const top = isFront ? 178 : 178 - backs.length * 36 + depth * 36;
            const paper = isFront ? "#ECE8DE" : BACK_PAPERS[Math.min(depth, BACK_PAPERS.length - 1)];
            return (
              <motion.div
                key={sheet.id}
                className={isFront ? "sheet front" : "sheet back"}
                layout
                data-sheet={sheet.id}
                style={{ top, zIndex: isFront ? 8 : depth + 1, background: paper, ["--tab" as string]: String(isFront ? 0 : depth) }}
                initial={still ? false : "hidden"}
                animate="show"
                variants={variants(isFront ? restatementRadar.frontSheet : restatementRadar.backSheet, still, prefersReduced)}
                transition={spring.layout}
              >
                {isFront ? (
                  <FrontFace
                    sheet={front}
                    sample={sample}
                    selected={selected}
                    pulse={pulse}
                    revealed={revealed}
                    struck={struck}
                    onCompare={onCompare}
                  >
                    {face}
                  </FrontFace>
                ) : (
                  <TabsTrigger value={sheet.id} className="sheet-tab">
                    {sheet.dot ? <i className="dot" style={{ background: sheet.dot }} /> : <i className="dot quiet" />}
                    {sheet.tab}
                    <span>{sheet.filed}</span>
                  </TabsTrigger>
                )}
              </motion.div>
            );
          })}
          {sample && revealed ? (
            <Scrap still={still} reduce={prefersReduced} />
          ) : null}
          {sample && struck ? <DriftPath still={still} /> : null}
        </TabsList>
      </Tabs>
      {blade}
      <table className="sr-only">
        <caption>Filings in this stack</caption>
        <thead>
          <tr>
            <th>Form</th>
            <th>Filed</th>
            <th>Role</th>
          </tr>
        </thead>
        <tbody>
          {sheets.map((sheet) => (
            <tr key={sheet.id}>
              <td>{sheet.form}</td>
              <td>{sheet.filed}</td>
              <td>{sheet.id === frontId ? "compare" : sheet.id === baseId ? "base" : "context"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FrontFace({
  sheet,
  sample,
  selected,
  pulse,
  revealed,
  struck,
  onCompare,
  children,
}: {
  sheet: SheetModel;
  sample: boolean;
  selected: string | null;
  pulse: number;
  revealed: boolean;
  struck: boolean;
  onCompare: () => void;
  children: ReactNode;
}) {
  return (
    <article className="face">
      <header className="face-head">
        <div>
          <strong>{sheet.tab}</strong>
          <span>
            {sheet.note} · filed {sheet.filed}
          </span>
        </div>
        <ButtonGroup>
          <Button type="button" variant="outline" className="cite">
            {sheet.cite}
          </Button>
          <Button type="button" className="cmp" onClick={onCompare}>
            COMPARE
          </Button>
        </ButtonGroup>
      </header>
      <ScrollArea className="face-scroll">
        {sample && sheet.id === "fy22" ? (
          <FixtureNote selected={selected} pulse={pulse} revealed={revealed} struck={struck} />
        ) : (
          children
        )}
      </ScrollArea>
    </article>
  );
}

function FixtureNote({
  selected,
  pulse,
  revealed,
  struck,
}: {
  selected: string | null;
  pulse: number;
  revealed: boolean;
  struck: boolean;
}) {
  return (
    <div className="note">
      <p className={selected === "p1" ? "on" : ""} data-para="p1" data-pulse={selected === "p1" ? pulse : 0}>
        {revealed ? <span className="gloss">ratably over the contractual term</span> : null}
        <span className="pn">¶1</span>
        Revenue from multi-year service agreements are recognized{" "}
        <mark className="ins">
          <span className="sr-only">inserted </span>
          upon delivery of the initial service milestone
        </mark>.
      </p>
      <p className={selected === "p2" ? "on" : ""} data-para="p2" data-pulse={selected === "p2" ? pulse : 0}>
        <span className="pn">¶2</span>
        <span className={struck ? "residue" : ""}>
          {struck ? <span className="sr-only">deleted </span> : null}
          Variable consideration, including volume rebates, is constrained until it is probable that a significant reversal will not occur.
        </span>{" "}
        Estimates are reassessed each reporting period.
      </p>
      <p className={selected === "p3" ? "on" : ""} data-para="p3" data-pulse={selected === "p3" ? pulse : 0}>
        {revealed ? <span className="gloss">only upon written customer acceptance</span> : null}
        <span className="pn">¶3</span>
        Bill-and-hold arrangements are recognized{" "}
        <mark className="ins">
          <span className="sr-only">inserted </span>
          when control is deemed transferred
        </mark>.
      </p>
    </div>
  );
}

function Scrap({ still, reduce }: { still: boolean; reduce: boolean }) {
  return (
    <motion.aside
      className="scrap"
      style={still ? { left: 556, top: 34, rotate: -3.5 } : { left: 376, top: 74 }}
      initial={still ? false : "rest"}
      animate={still ? undefined : "drift"}
      variants={reduce ? reduced(restatementRadar.scrap) : restatementRadar.scrap}
    >
      <div className="scrap-label">¶2 · lifted from FY22 Q2 p.18 · absent in 10-K</div>
      <p>Variable consideration, including volume rebates, is constrained until it is probable that a significant reversal will not occur.</p>
    </motion.aside>
  );
}

function DriftPath({ still }: { still: boolean }) {
  return (
    <svg className="drift-path" viewBox="0 0 900 560" aria-hidden="true">
      <motion.path
        d="M376 121 C 430 121, 500 104, 556 92 M 640 132 C 560 220, 300 270, 150 318"
        fill="none"
        stroke="#FF5F5F"
        strokeWidth="1.5"
        strokeDasharray="3 4"
        initial={{ pathLength: still ? 1 : 0 }}
        animate={{ pathLength: 1 }}
        transition={still ? { duration: 0 } : { duration: 0.56, ease: [0.16, 1, 0.3, 1] }}
      />
      <circle cx="376" cy="121" r="3.5" fill="#0B6E9E" />
      <circle cx="150" cy="318" r="3.5" fill="#FF5F5F" />
    </svg>
  );
}

export function CutoffBlade({
  label,
  lead,
  still,
}: {
  label: string;
  lead: string | null;
  still: boolean;
}) {
  const reduce = useReducedMotion() === true;
  return (
    <div className="blade">
      <motion.div
        className="blade-rule"
        initial={still || reduce ? false : "hidden"}
        animate="show"
        variants={reduce ? reduced(restatementRadar.cutoffBlade) : restatementRadar.cutoffBlade}
        transition={still ? { duration: 0 } : undefined}
      />
      <p>
        <b>{label}</b>
        {lead ? <span>{lead}</span> : null}
      </p>
    </div>
  );
}

export function ManifestFace({
  title,
  detail,
}: {
  title: string;
  detail: string;
}) {
  return (
    <Empty className="manifest-empty">
      <EmptyHeader>
        <EmptyTitle>{title}</EmptyTitle>
        <EmptyDescription>{detail}</EmptyDescription>
      </EmptyHeader>
      <p className="diff-legend">
        <span className="ins">inserted</span>
        <span className="residue">deleted</span>
      </p>
    </Empty>
  );
}
