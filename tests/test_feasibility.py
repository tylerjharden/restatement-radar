"""Can an answer in the prompt's own output format score, and do wrong answers stay at zero?

The ideal answers are hand-written in the format harness.QUESTION asks for. The
decoys share words or periods with the oracle and are wrong. Both run through
the real scorer against the locked manifest.
"""

import json
from pathlib import Path

import pytest

from restatement_radar.harness import QUESTION
from restatement_radar.manifest import load_dataset
from restatement_radar.models import Prediction
from restatement_radar.scorer import (
    RunInputs,
    canonical_period,
    line_item_match,
    pair_match,
    parse_prediction,
    score_arm,
)

ROOT = Path(__file__).resolve().parents[1]
DATASET = load_dataset(ROOT / "benchmark" / "datasets" / "restatement-radar-dataset.json")
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "ideal-answers.json").read_text(encoding="utf-8"))
BY_ID = {company.id: company for company in DATASET.companies}
QUIET = Prediction(False, None, (), (), (), True)


def _score(predictions: dict[str, Prediction]) -> dict:
    inputs = RunInputs("full", {1: predictions}, {company.id: {} for company in DATASET.companies})
    return score_arm(DATASET.companies, inputs)["runs"][0]


def test_prompt_states_the_output_format_without_leaking_the_oracle():
    for needle in ("FY2021", "Q3 2020", "Q1-Q3 2018", "line item", "snake_case", "ACCESSION"):
        assert needle in QUESTION
    for company in DATASET.companies:
        for _period, line in company.scoring_pairs:
            assert line not in QUESTION


@pytest.mark.parametrize("case_id", [company.id for company in DATASET.companies])
def test_ideal_answer_hits_every_oracle_pair(case_id):
    company = BY_ID[case_id]
    prediction = parse_prediction(json.dumps(FIXTURE["answers"][case_id]))
    assert prediction.parse_ok
    for pair in company.scoring_pairs:
        assert any(pair_match(pair, flagged) for flagged in prediction.pairs), pair


def test_ideal_answers_give_full_recall_and_precision_and_quiet_controls():
    predictions = {cid: parse_prediction(json.dumps(a)) for cid, a in FIXTURE["answers"].items()}
    run = _score(predictions)
    assert run["detection"]["tp"] == 4 and run["detection"]["fn"] == 0
    assert run["detection"]["fp"] == 0 and run["detection"]["tn"] == 4
    pairs = run["pairs"]
    assert pairs["matched"] == pairs["oracle"] == 22
    assert pairs["flagged_matched"] == pairs["flagged"]
    assert pairs["precision"]["estimate"] == 1.0
    assert run["account_exact_match"]["k"] == 4


@pytest.mark.parametrize("case_id", sorted(k for k in FIXTURE["decoys"] if not k.startswith("_")))
def test_decoys_never_hit(case_id):
    company = BY_ID[case_id]
    for decoy in FIXTURE["decoys"][case_id]:
        hits = [pair for pair in company.scoring_pairs if pair_match(pair, tuple(decoy))]
        assert hits == [], f"{decoy} matched {hits}"
        answer = Prediction(True, None, (), (tuple(decoy),), (), True)
        run = _score({c.id: answer if c.id == case_id else QUIET for c in DATASET.companies})
        assert run["pairs"]["matched"] == 0
        assert run["pairs"]["flagged_matched"] == 0


def test_catch_all_line_item_matches_nothing():
    for text in FIXTURE["catch_all"]:
        for company in DATASET.companies:
            for period, _line in company.scoring_pairs:
                assert not any(pair_match(pair, (period, text)) for pair in company.scoring_pairs)


def test_control_pair_is_a_false_positive_and_never_a_match():
    answers = {c.id: QUIET for c in DATASET.companies}
    answers["RR-C01"] = Prediction(True, "x", ("Revenue",), (("FY2021", "Nutrition intersegment sales"),), (), True)
    run = _score(answers)
    assert run["detection"]["fp"] == 1
    assert run["pairs"]["matched"] == 0
    assert run["pairs"]["flagged_matched"] == 0


def test_period_forms():
    cases = {
        "FY2021": "fy2021",
        "Fiscal year 2021": "fy2021",
        "year ended December 31, 2021": "fy2021",
        "Q3 2020": "q3 2020",
        "third quarter of 2020": "q3 2020",
        "Q1-Q3 2018": "q1-q3 2018",
        "Q1\u2013Q3 2018": "q1-q3 2018",
        "nine months ended September 30, 2018": "q1-q3 2018",
    }
    for raw, expected in cases.items():
        assert canonical_period(raw) == expected
    assert canonical_period("Q3 2018") != canonical_period("Q1-Q3 2018")
    assert canonical_period("FY2018") != canonical_period("Q1-Q3 2018")


def test_line_item_rules():
    assert line_item_match("Right of use assets", "Right-of-use assets")
    assert line_item_match("Cost of products sold", "Cost of goods sold")
    assert line_item_match("Inventories/Cost of revenue", "Inventories")
    assert not line_item_match("Nutrition segment operating profit", "Nutrition segment operating margin")
    assert not line_item_match("Inventories", "Inventory purchase commitments")
    assert not line_item_match("Bonus expense", "")
