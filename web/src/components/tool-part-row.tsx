"use client";

import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Item, ItemContent, ItemDescription, ItemGroup, ItemTitle } from "@/components/ui/item";
import { Spinner } from "@/components/ui/spinner";
import type { RadarMessage } from "@/lib/drift";

type ToolPart = Extract<RadarMessage["parts"][number], { type: "tool-diff_filing" }>;

function mark(state: ToolPart["state"]): string {
  if (state === "output-available") return "✓";
  if (state === "output-error") return "✕";
  if (state === "input-available") return "…";
  return "▸";
}

export function ToolPartRow({ part, open }: { part: ToolPart; open: boolean }) {
  const tone =
    part.state === "output-error" ? "fail" : part.state === "output-available" ? "pass" : "run";
  return (
    <ItemGroup className="trace">
      <Collapsible defaultOpen={open}>
        <Item className="trace-item" data-tool-state={part.state}>
          <ItemContent>
            <CollapsibleTrigger className="trace-trigger">
              <ItemTitle>
                <span className={`tool-mark ${tone}`} aria-hidden="true">
                  {part.state === "input-available" ? <Spinner className="live-spin" /> : mark(part.state)}
                </span>
                diff_filing
              </ItemTitle>
            </CollapsibleTrigger>
            <CollapsibleContent className="trace-panel">
              <ItemDescription>
                {part.input ? `${part.input.base} → ${part.input.target}` : "diff_filing"}
              </ItemDescription>
              {part.state === "output-available"
                ? part.output.ops.map((op) => (
                    <Badge key={op.para} variant="outline" className="trace-op">
                      {op.op} {op.cite}
                    </Badge>
                  ))
                : part.state === "output-error"
                  ? part.errorText
                  : part.state === "input-streaming"
                    ? "reading filings"
                    : "diff queued"}
            </CollapsibleContent>
          </ItemContent>
        </Item>
      </Collapsible>
    </ItemGroup>
  );
}
