import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def test_scorecard_matches_schema_v1():
    schema = json.loads((ROOT / "benchmark" / "schema" / "benchmark.schema.json").read_text())
    document = json.loads((ROOT / "web" / "src" / "data" / "benchmark.json").read_text())
    jsonschema.validate(document, schema)
    assert document["provenance"]["source"] == "fixture"
    assert document["scorecard"]["n"] == 3
