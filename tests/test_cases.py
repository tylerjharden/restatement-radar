import json
from pathlib import Path

from restatement_radar.cases import case_index
from restatement_radar.manifest import FORBIDDEN_CIK, load_dataset, official_dataset_path

CASES = Path(__file__).resolve().parents[1] / "web" / "src" / "data" / "cases.json"


def test_shipped_case_index_matches_the_locked_manifest():
    dataset = load_dataset(official_dataset_path())
    expected = case_index(dataset)
    actual = json.loads(CASES.read_text(encoding="utf-8"))
    assert actual == expected
    assert [row["cik"] for row in actual] == [
        "0000007084",
        "0001637459",
        "0001093691",
        "0000867773",
        "0000916540",
        "0000057515",
        "0000886128",
        "0000002488",
    ]
    assert [row["is_control"] for row in actual] == [False, False, False, False, True, True, True, True]
    assert all(row["item_402"] is None for row in actual if row["is_control"])
    assert all(FORBIDDEN_CIK not in json.dumps(row) for row in actual)
    assert actual[1]["non_target_accessions"] == ["0001193125-17-334467"]
    assert {period for period, _line in actual[0]["scoring_pairs"]} == {"FY2021", "FY2022"}
