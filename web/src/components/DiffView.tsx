import type { DiffToken } from "@/lib/types";
import { FIXTURE_PARAGRAPHS, type FixtureParagraph } from "@/lib/fixture";

function Token({ token }: { token: DiffToken }) {
  switch (token.op) {
    case "eq":
      return <span>{token.text}</span>;
    case "del":
      return <del className="op-del">{token.text}</del>;
    case "mut_old":
      return <span className="op-old">{token.text}</span>;
    case "mut_new":
      return <span className="op-new">{token.text}</span>;
    case "removed_marker":
      return <span className="gone">{token.text}</span>;
    default: {
      const neverOp: never = token.op;
      return neverOp;
    }
  }
}

function Paragraph({
  paragraph,
  tokens,
  selected,
  pulse,
}: {
  paragraph: FixtureParagraph;
  tokens: DiffToken[];
  selected: boolean;
  pulse: boolean;
}) {
  const index = FIXTURE_PARAGRAPHS.findIndex((item) => item.id === paragraph.id) + 1;
  return (
    <p id={paragraph.id} className={selected ? "on" : pulse ? "pulse" : undefined}>
      <span className="para">¶{index}</span>
      {tokens.map((token, tokenIndex) => (
        <Token key={`${paragraph.id}-${tokenIndex}`} token={token} />
      ))}
    </p>
  );
}

export function DiffView({
  baseLabel,
  compareLabel,
  mode,
  selectedId,
  pulseId,
  onToggle,
}: {
  baseLabel: string;
  compareLabel: string;
  mode: "split" | "unified";
  selectedId: string;
  pulseId: string | null;
  onToggle: () => void;
}) {
  const samplePair = baseLabel === "FY22 Q2 10-Q" && compareLabel === "FY22 10-K";
  return (
    <div className="panel diffwrap">
      <div className="ph">
        <span className="lbl">Silent footnote diff · word level</span>
        <span className="pill fail" style={{ height: 19 }}><span className="dot" />1 deleted</span>
        <span className="pill drift" style={{ height: 19 }}><span className="dot" />2 mutated</span>
        <div className="spacer" />
        <button type="button" className="lbl" onClick={onToggle} aria-pressed={mode === "unified"}>
          {mode === "split" ? "split ▸ unified" : "unified ▸ split"}
        </button>
      </div>
      {samplePair ? (
        <div className={mode === "split" ? "panes" : "panes unified"}>
          {mode === "split" ? (
            <>
              <Pane title={baseLabel} cite="p.18 ¶1-3" side="base" selectedId={selectedId} pulseId={pulseId} />
              <Pane title={compareLabel} cite="p.74 ¶1-3" side="target" selectedId={selectedId} pulseId={pulseId} />
            </>
          ) : (
            <div className="pane">
              <div className="pt">
                <b>{baseLabel}</b>
                <span className="lbl">then</span>
                <b>{compareLabel}</b>
                <div className="spacer" />
                <span className="cite">Note 7</span>
              </div>
              <div className="prose">
                {FIXTURE_PARAGRAPHS.map((paragraph) => (
                  <p key={paragraph.id} className={paragraph.id === selectedId ? "on" : undefined}>
                    <span className="para">¶{FIXTURE_PARAGRAPHS.indexOf(paragraph) + 1}</span>
                    {paragraph.base.map((token, index) => (
                      <Token key={`b-${index}`} token={token} />
                    ))}
                    <span className="para"> → </span>
                    {paragraph.target.map((token, index) => (
                      <Token key={`t-${index}`} token={token} />
                    ))}
                  </p>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="note">
          <h2>Sample pair only</h2>
          <p>
            The word-level Note 7 diff is the HFXI sample for FY22 Q2 10-Q against FY22 10-K.
            The timeline is now {baseLabel} to {compareLabel}.
          </p>
        </div>
      )}
      <div className="anchors">
        <span className="lbl">Anchors</span>
        <span><b>10-Q</b> 2022-08-04 · p.18</span>
        <span><b>10-K</b> 2022-12-12 · p.74</span>
        <span><b>8-K</b> Item 4.02 · 2023-05-08</span>
        <div className="spacer" />
        <span className="sample-tag">[SAMPLE FIXTURE]</span>
      </div>
    </div>
  );
}

function Pane({
  title,
  cite,
  side,
  selectedId,
  pulseId,
}: {
  title: string;
  cite: string;
  side: "base" | "target";
  selectedId: string;
  pulseId: string | null;
}) {
  return (
    <div className="pane">
      <div className="pt">
        <b>{title}</b>
        <span className="lbl">Note 7</span>
        <div className="spacer" />
        <span className="cite">{cite}</span>
      </div>
      <div className="prose">
        {FIXTURE_PARAGRAPHS.map((paragraph) => (
          <Paragraph
            key={paragraph.id}
            paragraph={paragraph}
            tokens={side === "base" ? paragraph.base : paragraph.target}
            selected={paragraph.id === selectedId}
            pulse={paragraph.id === pulseId}
          />
        ))}
      </div>
    </div>
  );
}
