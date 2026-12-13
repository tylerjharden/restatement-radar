"use client";

import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { formatElapsed, formatTokens, type RunMeta } from "@/lib/drift";

export function LiveReadout({
  meta,
  status,
  showProgress,
}: {
  meta: RunMeta;
  status: "streaming" | "ready" | "error";
  showProgress: boolean;
}) {
  const word = status === "streaming" ? "RUNNING" : status === "error" ? "ERROR" : "COMPLETE";
  return (
    <div className="readout">
      <Badge variant="outline" className={`live ${status}`} data-status={status}>
        {status === "streaming" ? <Spinner className="live-spin" /> : null}
        <span className="live-word">{word}</span>
        <span className="live-stat">
          steps {meta.step}/{meta.steps}
        </span>
        <span className="live-stat">{formatTokens(meta.tokens)} tok</span>
        <span className="live-stat">{formatElapsed(meta.elapsedMs)}</span>
      </Badge>
      {showProgress ? (
        <Progress value={(meta.step / meta.steps) * 100} className="live-progress" aria-label="Replay progress" />
      ) : null}
    </div>
  );
}
