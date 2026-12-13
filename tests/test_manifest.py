import json
from datetime import date
from pathlib import Path

import pytest

from restatement_radar.manifest import (
    FORBIDDEN_CIK,
    LEGACY_SPWR_CIK,
    load_dataset,
    official_dataset_path,
)
from restatement_radar.packer import pack_dataset

EXPECTED = {
    "RR-01": {
        "cik": "0000007084",
        "ticker": "ADM",
        "cutoff": date(2024, 1, 21),
        "pairs": 8,
        "periods": {"FY2021", "FY2022"},
        "filings": 26,
        "label": "segment_reporting_intersegment_pricing_and_classification",
        "item_402": "0000007084-24-000034",
    },
    "RR-02": {
        "cik": "0001637459",
        "ticker": "KHC",
        "cutoff": date(2019, 2, 20),
        "pairs": 3,
        "periods": {"FY2016", "FY2017", "Q1-Q3 2018"},
        "filings": 19,
        "label": "supplier_rebate_and_cost_timing",
        "item_402": "0001637459-19-000033",
    },
    "RR-03": {
        "cik": "0001093691",
        "ticker": "PLUG",
        "cutoff": date(2021, 3, 1),
        "pairs": 7,
        "periods": {"FY2018", "FY2019", "Q3 2020"},
        "filings": 22,
        "label": "lease_rou_service_loss_accrual_impairment_expense_classification",
        "item_402": "0001104659-21-037184",
    },
    "RR-04": {
        "cik": LEGACY_SPWR_CIK,
        "ticker": "SPWR",
        "cutoff": date(2023, 10, 23),
        "pairs": 4,
        "periods": {"FY2022", "Q1 2023", "Q2 2023"},
        "filings": 25,
        "label": "inventory_overstatement_cogs_understatement",
        "item_402": "0000867773-23-000089",
    },
}
KHC_PRIOR = "0001193125-17-334467"


def test_official_manifest_locks_the_four_companies():
    dataset = load_dataset(official_dataset_path())
    targets = [company for company in dataset.companies if not company.is_control]
    assert [company.id for company in targets] == list(EXPECTED)
    for company in targets:
        expected = EXPECTED[company.id]
        assert company.cik == expected["cik"]
        assert company.ticker == expected["ticker"]
        assert company.cutoff == expected["cutoff"]
        assert len(company.scoring_pairs) == expected["pairs"]
        assert {period for period, _line in company.scoring_pairs} == expected["periods"]
        assert len(company.filings) == expected["filings"]
        assert company.mechanism_label == expected["label"]
        assert company.item_402 is not None
        assert company.item_402.accession == expected["item_402"]
        assert company.cik != FORBIDDEN_CIK
    khc = targets[1]
    assert khc.non_target_accessions == (KHC_PRIOR,)
    assert all(company.non_target_accessions == () for company in dataset.companies if company.id != "RR-02")
    packs = pack_dataset(dataset.companies)
    for company, pack in zip(dataset.companies, packs):
        assert pack.leakage_check == "PASS"
        assert pack.cik == company.cik
        assert len(pack.filings) == len(company.filings)
        if company.item_402 is not None:
            assert company.item_402.accession not in pack.accessions
        assert KHC_PRIOR not in pack.accessions
        assert all(item.filed <= company.cutoff for item in pack.filings)
        assert all(not item.form.endswith("/A") or item.filed <= company.cutoff for item in pack.filings)


def test_pre_cutoff_amendments_stay_in_the_official_packs():
    dataset = load_dataset(official_dataset_path())
    packs = {pack.company_id: pack for pack in pack_dataset(dataset.companies)}
    kept = {
        "RR-01": "0000007084-23-000033",
        "RR-02": "0001637459-17-000117",
        "RR-03": "0001104659-17-028318",
    }
    for company_id, accession in kept.items():
        assert accession in packs[company_id].accessions
    assert any(item.form == "DEF 14A" for item in packs["RR-01"].filings)


def test_loader_rejects_the_live_spwr_cik(tmp_path: Path):
    payload = {
        "dataset": "fixture",
        "companies": [
            {
                "id": "BAD",
                "company_name": "Other registrant",
                "ticker": "SPWR",
                "cik": FORBIDDEN_CIK,
                "cutoff_date_t_minus_1": "2023-10-23",
                "is_control": True,
                "filings": [],
                "ground_truth_oracle": {"scoring_pairs": []},
            }
        ],
    }
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="live SPWR"):
        load_dataset(path)


def test_control_with_an_item_402_filing_is_rejected(tmp_path: Path):
    payload = {
        "dataset": "fixture",
        "companies": [
            {
                "id": "CTRL",
                "company_name": "Control Co",
                "ticker": "CTRL",
                "cik": "0000000002",
                "cutoff_date_t_minus_1": "2020-01-01",
                "is_control": True,
                "item_402_filing": {
                    "filing_date": "2020-01-02",
                    "accession": "0000000002-20-000001",
                },
                "filings": [],
                "ground_truth_oracle": {"scoring_pairs": []},
            }
        ],
    }
    path = tmp_path / "control.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="control"):
        load_dataset(path)
