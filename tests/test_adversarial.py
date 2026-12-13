"""Three review rounds against the no-restatement controls.

Round 1 checks the locked filers. Round 2 tries to smuggle an Item 4.02,
a scoring pair, the live SPWR registrant, or a post-cutoff 8-K into a control.
Round 3 checks that precision stays unpublished until a control can be a
false positive, and that a false alarm on a control moves precision and FPR.
"""

import json
from pathlib import Path

import pytest

from restatement_radar.manifest import FORBIDDEN_CIK, load_dataset, official_dataset_path
from restatement_radar.models import Prediction
from restatement_radar.packer import pack_company
from restatement_radar.scorer import RunInputs, score_arm
from tests.builders import company, filing

EXPECTED = {
    "RR-C01": {
        "matched_to": "RR-01",
        "sic": "2070",
        "cik": "0000916540",
        "ticker": "DAR",
        "filings": 25,
        "scanned": 1817,
        "files": 1,
    },
    "RR-C02": {
        "matched_to": "RR-02",
        "sic": "2030",
        "cik": "0000057515",
        "ticker": "MZTI",
        "filings": 19,
        "scanned": 1021,
        "files": 1,
    },
    "RR-C03": {
        "matched_to": "RR-03",
        "sic": "3620",
        "cik": "0000886128",
        "ticker": "FCEL",
        "filings": 25,
        "scanned": 1666,
        "files": 1,
    },
    "RR-C04": {
        "matched_to": "RR-04",
        "sic": "3674",
        "cik": "0000002488",
        "ticker": "AMD",
        "filings": 24,
        "scanned": 3351,
        "files": 2,
    },
}


def _raw() -> dict:
    return json.loads(official_dataset_path().read_text(encoding="utf-8"))


def _controls(payload: dict) -> list[dict]:
    return [row for row in payload["companies"] if row.get("is_control") is True]


def test_round_1_controls_match_sic_years_and_have_zero_item_402():
    payload = _raw()
    dataset = load_dataset(official_dataset_path())
    by_id = {company.id: company for company in dataset.companies}
    rows = _controls(payload)
    assert [row["id"] for row in rows] == list(EXPECTED)
    for row in rows:
        expected = EXPECTED[row["id"]]
        target = by_id[expected["matched_to"]]
        loaded = by_id[row["id"]]
        check = row["control_check"]
        assert row["sic"] == expected["sic"]
        assert row["cik"] == expected["cik"]
        assert loaded.ticker == expected["ticker"]
        assert loaded.cik != FORBIDDEN_CIK
        assert loaded.is_control is True
        assert loaded.item_402 is None
        assert loaded.scoring_pairs == ()
        assert loaded.mechanism_label is None
        assert loaded.cutoff == target.cutoff
        assert loaded.corpus_start == target.corpus_start
        assert row["corpus_date_range"]["start"] == target.corpus_start.isoformat()
        assert row["corpus_date_range"]["end_inclusive"] == target.cutoff.isoformat()
        assert check["item_402_filings"] == 0
        assert check["filings_scanned"] == expected["scanned"]
        assert check["submission_files_scanned"] == expected["files"]
        assert check["checked_on"] == "2026-12-13"
        assert len(row["periodic_and_proxy_filings"]) == expected["filings"]
        assert len(loaded.filings) == expected["filings"]
        for filing_row in row["periodic_and_proxy_filings"]:
            assert "4.02" not in str(filing_row.get("items") or "")
            assert filing_row["filed"] <= target.cutoff.isoformat()
            assert filing_row["filed"] >= target.corpus_start.isoformat()
        pack = pack_company(loaded)
        assert pack.leakage_check == "PASS"
        assert len(pack.filings) == len(loaded.filings)
    fuel = next(row for row in rows if row["id"] == "RR-C03")
    omitted = fuel["control_check"]["omitted_period_after_cutoff"]
    assert omitted == [
        {
            "form": "DEF 14A",
            "filed": "2021-02-19",
            "period": "2021-04-08",
            "accession": "0001104659-21-025808",
            "reason": "period_after_cutoff",
        }
    ]


def _one(row: dict, tmp_path: Path) -> Path:
    path = tmp_path / "attack.json"
    path.write_text(json.dumps({"dataset": "attack", "companies": [row]}), encoding="utf-8")
    return path


def test_round_2_rejects_a_control_that_grows_an_item_402_or_a_pair(tmp_path: Path):
    payload = _raw()
    base = json.loads(json.dumps(_controls(payload)[0]))
    with_pair = json.loads(json.dumps(base))
    with_pair["ground_truth_oracle"]["scoring_pairs"] = [["FY2019", "Revenue"]]
    with pytest.raises(ValueError, match="scoring pairs"):
        load_dataset(_one(with_pair, tmp_path))

    with_item = json.loads(json.dumps(base))
    with_item["periodic_and_proxy_filings"][0]["items"] = ["4.02"]
    with pytest.raises(ValueError, match="Item 4.02"):
        load_dataset(_one(with_item, tmp_path))

    forbidden = json.loads(json.dumps(base))
    forbidden["id"] = "RR-X"
    forbidden["cik"] = FORBIDDEN_CIK
    with pytest.raises(ValueError, match="live SPWR"):
        load_dataset(_one(forbidden, tmp_path))

    leaked = filing(
        "0000000001-20-000010",
        "2020-01-02",
        form="8-K",
        text="Item 4.02 Non-Reliance on Previously Issued Financial Statements\n",
    )
    clean = filing("0000000001-19-000001", "2019-03-01", text="Revenue is recognized when control transfers.")
    control = company(
        [clean, leaked],
        company_id="CTRL",
        is_control=True,
        item_accession=None,
        disclosure_accession=None,
        disclosure_date=None,
    )
    pack = pack_company(control)
    assert pack.leakage_check == "PASS"
    assert leaked.accession not in pack.accessions
    assert clean.accession in pack.accessions


def test_round_3_precision_waits_for_a_control_false_positive():
    dataset = load_dataset(official_dataset_path())
    targets = [company for company in dataset.companies if not company.is_control]
    controls = [company for company in dataset.companies if company.is_control]

    def hit(company):
        lines = tuple(line for _period, line in company.scoring_pairs)
        return Prediction(True, company.mechanism_label, lines, company.scoring_pairs, (), True)

    def quiet():
        return Prediction(False, None, (), (), (), True)

    target_only = {company.id: hit(company) for company in targets}
    withheld = score_arm(targets, RunInputs("full", {1: target_only}, {company.id: {} for company in targets}))
    assert withheld["runs"][0]["detection"]["precision"] is None
    assert withheld["runs"][0]["detection"]["fpr"] is None
    assert withheld["runs"][0]["pairs"]["precision"] is None
    assert withheld["runs"][0]["detection"]["recall"]["k"] == len(targets)

    alarm = Prediction(True, None, ("Revenue",), (("FY2019", "Revenue"),), (), True)
    alarmed = {company.id: hit(company) for company in targets}
    alarmed[controls[0].id] = alarm
    for control in controls[1:]:
        alarmed[control.id] = quiet()
    report = score_arm(
        [*targets, *controls],
        RunInputs("full", {1: alarmed}, {company.id: {} for company in [*targets, *controls]}),
    )
    detection = report["runs"][0]["detection"]
    assert detection["tp"] == 4
    assert detection["fp"] == 1
    assert detection["tn"] == 3
    assert detection["precision"]["estimate"] == 0.8
    assert detection["fpr"]["k"] == 1
    assert detection["fpr"]["n"] == 4
    pairs = report["runs"][0]["pairs"]
    assert pairs["matched"] == pairs["oracle"]
    assert pairs["flagged"] == pairs["oracle"] + 1
    assert pairs["precision"]["k"] == pairs["oracle"]
    assert pairs["precision"]["n"] == pairs["oracle"] + 1
