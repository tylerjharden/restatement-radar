import json
from pathlib import Path

import jsonschema

from restatement_radar.live import scorecard

ROOT = Path(__file__).resolve().parents[1]


def _benchmark() -> dict:
    return json.loads((ROOT / "web" / "src" / "data" / "benchmark.json").read_text())


def test_scorecard_matches_schema_v1():
    schema = json.loads((ROOT / "benchmark" / "schema" / "benchmark.schema.json").read_text())
    document = _benchmark()
    jsonschema.validate(document, schema)
    assert document["provenance"]["source"] == "live"
    assert document["scorecard"]["n"] == 3
    assert document["scorecard"]["cases"] == 8


def test_scorecard_is_exactly_what_the_saved_run_scores_to():
    cached = ROOT / "benchmark" / "cached"
    summary = json.loads((cached / "summary.json").read_text())
    metrics = json.loads((cached / "run-metrics.json").read_text())
    document = _benchmark()
    rebuilt = scorecard(
        summary,
        metrics,
        document["provenance"]["runId"],
        document["provenance"]["date"],
        document["case_ids"],
    )
    assert rebuilt == document
    assert summary["model_invoked"] is True
    assert summary["model"] == "subq-savant-latest"
    assert len(metrics["calls"]) == 48
