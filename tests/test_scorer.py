import json

import pytest
from scipy.stats import binomtest

from restatement_radar.models import Prediction, Quote
from restatement_radar.scorer import (
    clopper_pearson,
    judge_quote,
    mcnemar_exact,
    paired_mcnemar,
    parse_prediction,
    score_arm,
)
from restatement_radar.scorer import RunInputs
from tests.builders import company

# Frozen exact intervals. These literals are the contract.
_INTERVALS = {
    (0, 10): (0.0, 0.3084971078187255),
    (1, 10): (0.002528578544945831, 0.4450161170282444),
    (7, 10): (0.347547149939339, 0.933260488822598),
    (10, 10): (0.6915028921812744, 1.0),
    (0, 1): (0.0, 0.975),
    (1, 1): (0.025, 1.0),
}

_MCNEMAR = {
    (3, 0): "1/4",
    (5, 1): "7/32",
    (8, 2): "7/64",
    (2, 6): "37/128",
    (1, 1): "1/1",
    (0, 0): "1/1",
}


@pytest.mark.parametrize(("k", "n"), list(_INTERVALS))
def test_clopper_pearson_matches_the_frozen_interval(k: int, n: int):
    lower, upper = clopper_pearson(k, n)
    expected_lower, expected_upper = _INTERVALS[(k, n)]
    assert abs(lower - expected_lower) < 1e-12
    assert abs(upper - expected_upper) < 1e-12
    reference = binomtest(k, n).proportion_ci(confidence_level=0.95, method="exact")
    assert abs(lower - reference.low) < 1e-12
    assert abs(upper - reference.high) < 1e-12


@pytest.mark.parametrize(("b", "c"), list(_MCNEMAR))
def test_mcnemar_exact_fraction(b: int, c: int):
    p_value, exact = mcnemar_exact(b, c)
    assert exact == _MCNEMAR[(b, c)]
    reference = binomtest(b, b + c, 0.5).pvalue if b + c else 1.0
    assert abs(p_value - reference) < 1e-12


def test_empty_quote_is_null_even_though_python_treats_empty_as_a_substring():
    allowed = {"0000000001-20-000001": "Revenue is recognized when control transfers."}
    assert judge_quote(Quote("   ", "0000000001-20-000001"), allowed) == "null"
    assert judge_quote(Quote("", "0000000001-20-000001"), allowed) == "null"


def test_quote_court_distinguishes_declared_other_and_post_cutoff_text():
    allowed = {
        "0000000001-20-000001": "Revenue is recognized when control transfers.",
        "0000000001-20-000002": "Inventory is stated at cost.",
    }
    declared = judge_quote(
        Quote("control transfers", "0000000001-20-000001"),
        allowed,
    )
    other = judge_quote(Quote("stated at cost", "0000000001-20-000001"), allowed)
    missing = judge_quote(
        Quote("Item 4.02 Non-Reliance", "0000000001-20-000099"),
        allowed,
    )
    assert (declared, other, missing) == ("declared_source", "other_source", "null")


def test_precision_and_fpr_use_controls_and_flagged_pairs():
    positive = company(
        [],
        company_id="POS",
        pairs=(("FY2019", "Revenue"), ("FY2019", "Inventory")),
        mechanism="revenue_timing",
    )
    control = company([], company_id="CTRL", is_control=True, item_accession=None, disclosure_accession=None, disclosure_date=None)
    good = Prediction(
        True,
        "Revenue timing",
        ("Revenue", "Inventory"),
        (("FY2019", "Revenue"), ("fy2019", "revenue"), ("FY2019", "Inventory")),
        (
            Quote("control transfers", "0000000001-20-000001"),
            Quote("not in any filing", "0000000001-20-000001"),
            Quote("", "0000000001-20-000001"),
        ),
        True,
    )
    false_alarm = Prediction(
        False,
        None,
        ("Revenue",),
        (("FY2019", "Revenue"),),
        (),
        True,
    )
    allowed = {"POS": {"0000000001-20-000001": "Revenue is recognized when control transfers."}, "CTRL": {}}
    report = score_arm(
        [positive, control],
        RunInputs("full", {1: {"POS": good, "CTRL": false_alarm}}, allowed),
    )
    detection = report["runs"][0]["detection"]
    assert detection["tp"] == 1
    assert detection["fp"] == 1
    assert detection["tn"] == 0
    assert detection["fn"] == 0
    assert detection["recall"]["k"] == 1 and detection["recall"]["n"] == 1
    assert detection["precision"]["estimate"] == 0.5
    assert detection["fpr"]["estimate"] == 1.0
    pairs = report["runs"][0]["pairs"]
    assert pairs["matched"] == 2
    assert pairs["oracle"] == 2
    assert pairs["flagged"] == 3
    assert report["runs"][0]["category_match"]["k"] == 1
    assert report["runs"][0]["account_exact_match"]["k"] == 1
    court = report["runs"][0]["quote_court"]
    assert court["declared_source"] == 1
    assert court["any_source"] == 1
    assert court["null"] == 2
    assert court["quotes"] == court["any_source"] + court["null"]


def test_fpr_is_null_when_the_run_has_no_controls():
    positive = company([], company_id="POS")
    prediction = Prediction(True, "revenue_timing", ("Revenue",), (("FY2019", "Revenue"),), (), True)
    report = score_arm([positive], RunInputs("full", {1: {"POS": prediction}}, {"POS": {}}))
    assert report["runs"][0]["detection"]["fpr"] is None
    assert report["runs"][0]["detection"]["precision"] is None
    assert report["runs"][0]["detection"]["f1"] is None
    assert report["runs"][0]["pairs"]["precision"] is None
    assert report["runs"][0]["detection"]["recall"]["n"] == 1


def test_parse_failure_is_a_negative_prediction():
    raw = "not json"
    prediction = parse_prediction(raw)
    assert prediction.parse_ok is False
    assert prediction.restatement is False
    fenced = parse_prediction(
        "```json\n"
        + json.dumps(
            {
                "restatement": True,
                "category": "revenue_timing",
                "accounts": ["Revenue"],
                "pairs": [["FY2019", "Revenue"]],
                "quotes": [{"text": "control transfers", "accession": "0000000001-20-000001"}],
            }
        )
        + "\n```"
    )
    assert fenced.parse_ok is True
    assert fenced.pairs == (("FY2019", "Revenue"),)


def test_paired_mcnemar_uses_case_and_run():
    companies = [company([], company_id="POS")]
    right = Prediction(True, None, (), (("FY2019", "Revenue"),), (), True)
    wrong = Prediction(False, None, (), (), (), True)
    full = RunInputs("full", {1: {"POS": right}, 2: {"POS": right}, 3: {"POS": right}}, {})
    fair = RunInputs("fair_rag", {1: {"POS": wrong}, 2: {"POS": wrong}, 3: {"POS": wrong}}, {})
    result = paired_mcnemar(companies, full, fair)
    assert result["b_full_only"] == 3
    assert result["c_fair_only"] == 0
    assert result["p_value_exact"] == "1/4"
    assert result["pairs"] == 3
