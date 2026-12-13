import { describe, expect, it } from "vitest";
import { FIXTURE_RUN, driftRevealed, formatElapsed, formatTokens } from "./drift";
import { reduced, restatementRadar } from "./motion";

describe("v2 motion and data-drift", () => {
  it("compiles the reduced-motion pass as opacity at 0ms", () => {
    const variants = reduced(restatementRadar.frontSheet);
    expect(variants.show).toMatchObject({ opacity: 1, transition: { duration: 0 } });
    expect(variants.show).not.toHaveProperty("y");
  });

  it("ships a data-drift part on the fixture run", () => {
    const drifts = FIXTURE_RUN.parts.filter((part) => part.type === "data-drift");
    expect(drifts.map((part) => part.data.op)).toEqual(["mutated", "deleted", "mutated"]);
    const revealed = driftRevealed(FIXTURE_RUN.parts);
    expect(revealed.deleted.has("p2")).toBe(true);
    expect(formatTokens(212000)).toBe("212k");
    expect(formatElapsed(21600)).toBe("00:21.6");
  });
});
