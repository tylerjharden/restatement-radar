import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { handle } from "./worker.mjs";

const benchmark = JSON.parse(
  readFileSync(new URL("../web/src/data/benchmark.json", import.meta.url), "utf8"),
);

function env() {
  return {
    ASSETS: {
      async fetch(request) {
        const url = new URL(request.url);
        if (url.pathname === "/benchmark.json") {
          return new Response(JSON.stringify(benchmark), {
            headers: { "content-type": "application/json" },
          });
        }
        return new Response("ok", { status: 200 });
      },
    },
  };
}

test("analyze returns the stored fixture and does not invent a score", async () => {
  const response = await handle(
    new Request("https://radar.test/api/analyze", {
      method: "POST",
      body: JSON.stringify({ case_id: "RR-01", arm: "full" }),
    }),
    env(),
  );
  assert.equal(response.status, 200);
  const body = await response.json();
  assert.equal(body.model_invoked, false);
  assert.equal(body.provenance.source, "fixture");
  assert.deepEqual(body.scorecard, benchmark.scorecard);
  const control = await handle(
    new Request("https://radar.test/api/analyze", {
      method: "POST",
      body: JSON.stringify({ case_id: "RR-C01", arm: "fair_rag" }),
    }),
    env(),
  );
  assert.equal(control.status, 200);
  const controlBody = await control.json();
  assert.equal(controlBody.model_invoked, false);
  assert.equal(controlBody.provenance.source, "fixture");
  assert.deepEqual(controlBody.scorecard, benchmark.scorecard);
});

test("unknown cases, bad bodies, and GET are refused", async () => {
  const missing = await handle(
    new Request("https://radar.test/api/analyze", {
      method: "POST",
      body: JSON.stringify({ case_id: "NOPE", arm: "fair_rag" }),
    }),
    env(),
  );
  assert.equal(missing.status, 404);
  const bad = await handle(
    new Request("https://radar.test/api/analyze", {
      method: "POST",
      body: JSON.stringify({ case_id: "RR-01" }),
    }),
    env(),
  );
  assert.equal(bad.status, 400);
  const get = await handle(new Request("https://radar.test/api/analyze"), env());
  assert.equal(get.status, 405);
});

test("other paths are static assets", async () => {
  const response = await handle(new Request("https://radar.test/"), env());
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "ok");
});
