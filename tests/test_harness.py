import json
from pathlib import Path

from restatement_radar.harness import run, run_pair
from restatement_radar.manifest import load_dataset, official_dataset_path
from restatement_radar.rag_baseline import TextCrossEncoder
from restatement_radar.subq import SubQClient


def test_official_pack_writes_prompts_without_calling_the_model(tmp_path: Path, monkeypatch):
    def explode(*_args, **_kwargs):
        raise AssertionError("live client")

    monkeypatch.setattr(SubQClient, "complete", explode)
    monkeypatch.setattr(TextCrossEncoder, "__init__", explode)
    dataset = load_dataset(official_dataset_path())
    summary = run(dataset, arm="full", runs=3, output=tmp_path)
    assert summary["model_invoked"] is False
    assert summary["corpus_status"] == "packed"
    assert summary["runs_per_arm"] == 3
    for company in dataset.companies:
        pack = json.loads((tmp_path / "packs" / f"{company.id}.json").read_text())
        assert pack["leakage_check"] == "PASS"
        assert pack["cik"] == company.cik
        for run_index in (1, 2, 3):
            prompt = (tmp_path / "prompts" / "full" / f"run-{run_index}" / f"{company.id}.txt").read_text()
            raw = json.loads(
                (tmp_path / "raw" / "full" / f"run-{run_index}" / f"{company.id}.json").read_text()
            )
            assert company.cik in prompt
            assert company.cutoff.isoformat() in prompt
            assert "0001838987" not in prompt
            assert raw["model_invoked"] is False
            assert raw["raw"] is None
    again = run(dataset, arm="full", runs=3, output=tmp_path)
    assert again == summary


def test_fair_arm_on_the_official_manifest_does_not_construct_the_reranker(tmp_path: Path, monkeypatch):
    def explode(*_args, **_kwargs):
        raise AssertionError("weights")

    monkeypatch.setattr(TextCrossEncoder, "__init__", explode)
    dataset = load_dataset(official_dataset_path())
    run(dataset, arm="fair_rag", runs=1, output=tmp_path, reranker_name="overlap")
    retrieval = json.loads((tmp_path / "retrieval" / "RR-04.json").read_text())
    assert retrieval["hits"] == []
    prompt = (tmp_path / "prompts" / "fair_rag" / "run-1" / "RR-04.txt").read_text()
    assert "0000867773" in prompt
    assert "0001838987" not in prompt


def test_canned_responses_score_precision_fpr_and_mcnemar(tmp_path: Path):
    path = Path(__file__).parent / "fixtures" / "mini-manifest.json"
    dataset = load_dataset(path)
    right = json.dumps(
        {
            "restatement": True,
            "category": "revenue_timing",
            "accounts": ["Revenue"],
            "pairs": [["FY2019", "Revenue"]],
            "quotes": [{"text": "control transfers", "accession": "0000000001-20-000001"}],
        }
    )
    silent = json.dumps(
        {
            "restatement": False,
            "category": None,
            "accounts": [],
            "pairs": [],
            "quotes": [],
        }
    )
    alarm = json.dumps(
        {
            "restatement": False,
            "category": None,
            "accounts": ["Revenue"],
            "pairs": [["FY2019", "Revenue"]],
            "quotes": [{"text": "Item 4.02 Non-Reliance", "accession": "0000000001-20-000099"}],
        }
    )
    summary = run_pair(
        dataset,
        runs=3,
        output=tmp_path,
        responses_by_arm={
            "full": {"POS": right, "CTRL": silent},
            "fair_rag": {"POS": silent, "CTRL": alarm},
        },
    )
    assert summary["model_invoked"] is False
    full = summary["arms"]["full"]["runs"][0]
    fair = summary["arms"]["fair_rag"]["runs"][0]
    assert full["detection"]["recall"]["estimate"] == 1
    assert full["detection"]["fpr"]["estimate"] == 0
    assert full["quote_court"]["declared_source"] == 1
    assert fair["detection"]["fp"] == 1
    assert fair["detection"]["fn"] == 1
    assert fair["quote_court"]["null"] == 1
    assert summary["mcnemar"]["b_full_only"] == 6
    assert summary["mcnemar"]["c_fair_only"] == 0
    assert summary["mcnemar"]["pairs"] == 6
    retrieval = json.loads((tmp_path / "retrieval" / "POS.json").read_text())
    assert retrieval["hits"]
    assert "FY2019" not in retrieval["query"]
