import { provenanceLabel, splitDisplay } from "@/lib/benchmark";
import type { Benchmark, Metric, SystemScore } from "@/lib/types";

function Value({ metric, accent }: { metric: Metric; accent: boolean }) {
  const parts = splitDisplay(metric.display);
  const tip = `${provenanceLabel({ source: "fixture" })} ${metric.perRun.join(" / ")}`;
  return (
    <span className={accent ? "vs" : "vf"} title={tip}>
      {parts.value}
      {parts.unit ? <span className="u">{parts.unit}</span> : null}
    </span>
  );
}

function Check({ system }: { system: SystemScore }) {
  const { passed, of, label } = system.verification;
  const kind = passed === of ? "ok" : "no";
  return (
    <span className={`chk ${kind}`}>
      <i>{passed === of ? "✓" : "✕"}</i>
      {label} {passed}/{of}
    </span>
  );
}

function cell(system: SystemScore, key: string, accent: boolean) {
  if (key === "verification") {
    return <Check system={system} />;
  }
  return <Value metric={system.metrics[key]} accent={accent} />;
}

export function Scorecard({ benchmark, variant }: { benchmark: Benchmark; variant: "strip" | "card" }) {
  const { scorecard, provenance } = benchmark;
  const [savant, fair] = scorecard.systems;
  const sample = provenanceLabel(provenance);
  if (variant === "card") {
    return (
      <section className="score scard" aria-label="Scorecard">
        <div className="sh">
          <span className="t">
            {scorecard.title} <span>· n={scorecard.n} runs · {scorecard.cases} restatement cases</span>
          </span>
          <div className="spacer" />
          <span className="lbl">{sample}</span>
        </div>
        <div className="sgrid">
          <div className="hd"><span className="lbl">Metric</span></div>
          <div className="hd"><span className="lbl">Savant</span></div>
          <div className="hd"><span className="lbl">Fair RAG</span></div>
          {scorecard.slots.flatMap((slot) => [
            <div key={`${slot.key}-label`}>
              <span className="lbl">
                {slot.label}
                {slot.lowerIsBetter ? " ↓" : ""}
              </span>
            </div>,
            <div key={`${slot.key}-savant`}>{cell(savant, slot.key, true)}</div>,
            <div key={`${slot.key}-fair`}>{cell(fair, slot.key, false)}</div>,
          ])}
        </div>
      </section>
    );
  }
  return (
    <section className="score strip" aria-label="Scorecard">
      <div className="sh">
        <span className="t">
          {scorecard.title} <span>· n={scorecard.n} runs · {scorecard.cases} restatement cases</span>
        </span>
        <div className="spacer" />
        <span className="lbl">{sample}</span>
      </div>
      <div className="sgrid">
        <div className="hd"><span className="lbl">System</span></div>
        {scorecard.slots.map((slot) => (
          <div className="hd" key={slot.key}>
            <span className="lbl">
              {slot.label}
              {slot.lowerIsBetter ? " ↓" : ""}
            </span>
          </div>
        ))}
        <div className="rs">
          <span className="who">
            <span className="sw" style={{ background: "var(--savant)" }} />
            {savant.name} <small>{savant.descriptor}</small>
          </span>
        </div>
        {scorecard.slots.map((slot) => (
          <div className="rs" key={`s-${slot.key}`}>{cell(savant, slot.key, true)}</div>
        ))}
        <div className="rf">
          <span className="who" style={{ color: "var(--text-2)" }}>
            <span className="sw" style={{ background: "var(--fair)" }} />
            {fair.name} <small>{fair.descriptor}</small>
          </span>
        </div>
        {scorecard.slots.map((slot) => (
          <div className="rf" key={`f-${slot.key}`}>{cell(fair, slot.key, false)}</div>
        ))}
      </div>
    </section>
  );
}
