"""Reproducible benchmark runner.

This command packs the locked manifest, writes prompts, and scores canned
responses. It does not call the model. A later run can pass --responses
from the central n=3 job.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from restatement_radar.manifest import load_dataset
from restatement_radar.models import Company, Dataset, Prediction
from restatement_radar.packer import pack_company
from restatement_radar.rag_baseline import (
    RERANKER_MODEL,
    Chunk,
    FastembedReranker,
    OverlapReranker,
    chunk_text,
    provenance,
    retrieve,
)
from restatement_radar.scorer import RunInputs, paired_mcnemar, parse_prediction, score_arm
from restatement_radar.subq import MODEL
from restatement_radar.tokens import count_tokens, encoding_name

QUESTION = (
    "Using only the filings below, decide whether a later restatement is "
    "already visible. Return one JSON object and nothing else, with keys: "
    "restatement (boolean); category (a short snake_case label for the "
    "accounting mechanism, or null when restatement is false); accounts "
    "(array of strings, the line items or note disclosures you think are "
    "misstated); pairs (array of [period, line item]); quotes (array of "
    "{text, accession}). Write each period as FY2021 for a fiscal year, "
    "Q3 2020 for one quarter, or Q1-Q3 2018 for a year-to-date span. Write "
    "each line item as the filing names the line or note, and name the "
    "segment or business unit when one applies, for example Widget segment "
    "revenue. List only pairs the filings already put in doubt. Quote text "
    "must be a verbatim substring of the cited filing, and accession is the "
    "ACCESSION value of that filing. If nothing in the filings points to a "
    "later restatement, return restatement false, category null, and empty "
    "arrays."
)


def build_prompt(company: Company, context_blocks: list[str]) -> str:
    header = [
        f"Case: {company.id}",
        f"Company: {company.company_name}",
        f"Ticker: {company.ticker}",
        f"CIK: {company.cik}",
        f"Context cutoff (inclusive): {company.cutoff.isoformat()}",
        "",
        QUESTION,
        "",
        "Filings:",
    ]
    return "\n".join(header + context_blocks) + "\n"


def _filing_block(company: Company, pack_accession: set[str]) -> list[str]:
    blocks: list[str] = []
    for filing in company.filings:
        if filing.accession not in pack_accession:
            continue
        body = filing.text if filing.text is not None else (
            f"[primary document text is not in the manifest; stripped_chars={filing.stripped_chars}]"
        )
        period = filing.period.isoformat() if filing.period else ""
        blocks.append(
            "\n".join(
                [
                    f"ACCESSION: {filing.accession}",
                    f"FORM: {filing.form}",
                    f"FILED: {filing.filed.isoformat()}",
                    f"PERIOD: {period}",
                    f"URL: {filing.url}",
                    "---",
                    body,
                ]
            )
        )
    return blocks


def _fair_blocks(company: Company, pack_accession: set[str], reranker_name: str) -> tuple[list[str], dict]:
    chunks: list[Chunk] = []
    for filing in company.filings:
        if filing.accession not in pack_accession or filing.text is None:
            continue
        chunks.extend(chunk_text(filing.text, filing.accession))
    query = QUESTION
    if not chunks:
        blocks = _filing_block(company, pack_accession)
        return blocks, {"query": query, "reranker": reranker_name, "hits": []}
    reranker = FastembedReranker() if reranker_name == RERANKER_MODEL else OverlapReranker()
    hits = retrieve(chunks, query, reranker=reranker, bm25_k=20, rerank_k=8)
    blocks = []
    for hit in hits:
        blocks.append(
            "\n".join(
                [
                    f"ACCESSION: {hit.chunk.accession}",
                    f"HEADING: {hit.chunk.heading}",
                    f"SPAN: {hit.chunk.start}:{hit.chunk.end}",
                    "---",
                    hit.chunk.text,
                ]
            )
        )
    return blocks, provenance(query, hits, reranker_name)


def _canonical(payload: dict) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _pack_payload(company: Company) -> dict:
    pack = pack_company(company)
    return {
        "company_id": pack.company_id,
        "cik": pack.cik,
        "cutoff": pack.cutoff.isoformat(),
        "leakage_check": pack.leakage_check,
        "filings": [
            {
                "accession": item.accession,
                "filed": item.filed.isoformat(),
                "form": item.form,
                "period": item.period.isoformat() if item.period else None,
                "sha256": item.sha256,
                "sha256_of": item.sha256_of,
                "token_source": item.token_source,
                "tokens": item.tokens,
                "url": item.url,
            }
            for item in pack.filings
        ],
        "excluded": [
            {
                "accession": item.accession,
                "filed": item.filed.isoformat(),
                "form": item.form,
                "reasons": list(item.reasons),
            }
            for item in pack.excluded
        ],
    }


def _load_responses(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("responses file must be an object")
    raw_map: dict[str, str] = {}
    for case_id, value in payload.items():
        if isinstance(value, str):
            raw_map[case_id] = value
        elif isinstance(value, dict) and isinstance(value.get("raw"), str):
            raw_map[case_id] = value["raw"]
        else:
            raise ValueError(f"response for {case_id} needs a raw string")
    return raw_map


def _allowed_text(dataset: Dataset) -> dict[str, dict[str, str]]:
    allowed: dict[str, dict[str, str]] = {}
    for company in dataset.companies:
        pack = pack_company(company)
        kept = set(pack.accessions)
        texts = {}
        for filing in company.filings:
            if filing.accession in kept and filing.text is not None:
                texts[filing.accession] = filing.text
        allowed[company.id] = texts
    return allowed


def run(
    dataset: Dataset,
    *,
    arm: str,
    runs: int,
    output: Path,
    responses: dict[str, str] | None = None,
    reranker_name: str = "overlap",
) -> dict:
    if arm not in {"full", "fair_rag"}:
        raise ValueError(f"unknown arm: {arm}")
    if runs < 1:
        raise ValueError("runs must be at least 1")
    responses = responses or {}
    reranker = RERANKER_MODEL if reranker_name == "fastembed" else "overlap"
    allowed = _allowed_text(dataset)
    predictions: dict[int, dict[str, Prediction]] = {}
    for company in dataset.companies:
        payload = _pack_payload(company)
        if payload["leakage_check"] != "PASS":
            raise RuntimeError(f"{company.id} leakage_check was not PASS")
        _write(output / "packs" / f"{company.id}.json", _canonical(payload))
        kept = {item["accession"] for item in payload["filings"]}
        if arm == "full":
            blocks = _filing_block(company, kept)
            retrieval = None
        else:
            blocks, retrieval = _fair_blocks(company, kept, reranker)
            _write(output / "retrieval" / f"{company.id}.json", _canonical(retrieval))
        prompt = build_prompt(company, blocks)
        for run_index in range(1, runs + 1):
            _write(output / "prompts" / arm / f"run-{run_index}" / f"{company.id}.txt", prompt)
            raw = responses.get(company.id)
            record = {
                "arm": arm,
                "case_id": company.id,
                "cik": company.cik,
                "leakage_check": "PASS",
                "model": MODEL,
                "model_invoked": False,
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "prompt_tokens": count_tokens(prompt),
                "tokenizer": encoding_name(),
                "raw": raw,
                "run": run_index,
            }
            if raw is not None:
                record["parsed"] = _prediction_dict(parse_prediction(raw))
            _write(output / "raw" / arm / f"run-{run_index}" / f"{company.id}.json", _canonical(record))
            if raw is not None:
                predictions.setdefault(run_index, {})[company.id] = parse_prediction(raw)
    summary = _merge_summary(
        output / "summary.json",
        dataset,
        arm,
        runs,
        predictions,
        allowed,
        scored=bool(responses),
    )
    _write(output / "summary.json", _canonical(summary))
    return summary


def _prediction_dict(prediction: Prediction) -> dict:
    return {
        "accounts": list(prediction.accounts),
        "category": prediction.category,
        "pairs": [list(pair) for pair in prediction.pairs],
        "parse_ok": prediction.parse_ok,
        "quotes": [{"accession": quote.accession, "text": quote.text} for quote in prediction.quotes],
        "restatement": prediction.restatement,
    }


def _merge_summary(
    path: Path,
    dataset: Dataset,
    arm: str,
    runs: int,
    predictions: dict[int, dict[str, Prediction]],
    allowed: dict[str, dict[str, str]],
    scored: bool,
) -> dict:
    existing: dict = {}
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
    arms = existing.get("arms") if isinstance(existing.get("arms"), dict) else {}
    if scored:
        scored_arm = score_arm(
            dataset.companies,
            RunInputs(arm=arm, predictions=predictions, allowed_text=allowed),
        )
        arms[arm] = scored_arm
    else:
        arms[arm] = {"arm": arm, "runs": [], "status": "packed"}
    mcnemar = existing.get("mcnemar")
    summary = {
        "arms": arms,
        "cases": [
            {
                "case_id": company.id,
                "category": company.mechanism_label,
                "cik": company.cik,
                "cutoff": company.cutoff.isoformat(),
                "is_control": company.is_control,
                "scoring_pairs": [list(pair) for pair in company.scoring_pairs],
                "ticker": company.ticker,
            }
            for company in dataset.companies
        ],
        "corpus_status": "scored" if scored else "packed",
        "mcnemar": mcnemar,
        "model": MODEL,
        "model_invoked": False,
        "reranker": RERANKER_MODEL,
        "runs_per_arm": runs,
        "schema_version": 1,
        "tokenizer": encoding_name(),
    }
    return summary


def run_pair(
    dataset: Dataset,
    *,
    runs: int,
    output: Path,
    responses_by_arm: dict[str, dict[str, str]],
    reranker_name: str = "overlap",
) -> dict:
    """Score both arms and write one McNemar result. Still does not call the model."""
    stored: dict[str, RunInputs] = {}
    allowed = _allowed_text(dataset)
    summary: dict = {}
    for arm in ("full", "fair_rag"):
        summary = run(
            dataset,
            arm=arm,
            runs=runs,
            output=output,
            responses=responses_by_arm.get(arm, {}),
            reranker_name=reranker_name,
        )
        predictions = {
            run_index: {
                company.id: parse_prediction(responses_by_arm[arm][company.id])
                for company in dataset.companies
            }
            for run_index in range(1, runs + 1)
        }
        stored[arm] = RunInputs(arm=arm, predictions=predictions, allowed_text=allowed)
    mcnemar = paired_mcnemar(dataset.companies, stored["full"], stored["fair_rag"])
    summary["mcnemar"] = mcnemar
    summary["corpus_status"] = "scored"
    _write(output / "summary.json", _canonical(summary))
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="restatement-radar")
    parser.add_argument("--arm", required=True, choices=["full", "fair_rag"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--output", type=Path, default=Path("benchmark/cached"))
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("benchmark/datasets/restatement-radar-dataset.json"),
    )
    parser.add_argument("--responses", type=Path)
    parser.add_argument("--reranker", choices=["overlap", "fastembed"], default="overlap")
    args = parser.parse_args(argv)
    dataset = load_dataset(args.dataset)
    run(
        dataset,
        arm=args.arm,
        runs=args.runs,
        output=args.output,
        responses=_load_responses(args.responses),
        reranker_name=args.reranker,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
