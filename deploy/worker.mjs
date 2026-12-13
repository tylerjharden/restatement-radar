export async function handle(request, env) {
  const url = new URL(request.url);
  if (url.pathname === "/api/analyze") {
    if (request.method !== "POST") {
      return new Response("POST only", { status: 405, headers: { allow: "POST" } });
    }
    let body;
    try {
      body = await request.json();
    } catch {
      return Response.json({ error: "invalid json" }, { status: 400 });
    }
    if (!body || typeof body.case_id !== "string" || (body.arm !== "full" && body.arm !== "fair_rag")) {
      return Response.json({ error: "case_id and arm are required" }, { status: 400 });
    }
    const stored = await env.ASSETS.fetch(new Request(new URL("/benchmark.json", url)));
    if (!stored.ok) {
      return Response.json({ error: "benchmark missing" }, { status: 500 });
    }
    const benchmark = await stored.json();
    if (!Array.isArray(benchmark.case_ids) || !benchmark.case_ids.includes(body.case_id)) {
      return Response.json({ error: "unknown case" }, { status: 404 });
    }
    return Response.json({
      arm: body.arm,
      case_id: body.case_id,
      model_invoked: false,
      provenance: benchmark.provenance,
      scorecard: benchmark.scorecard,
    });
  }
  return env.ASSETS.fetch(request);
}

export default { fetch: handle };
