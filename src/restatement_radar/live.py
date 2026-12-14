"""Live n=3 run against the SubQ chat endpoint.

Commands:
  probe   send one tiny prompt through the same client to check the endpoint
  pack    build every prompt from the corpus, check they differ, print sizes
  run     call the model for every case, arm, and run, resumable
  report  score the saved answers and write the results files

The API key is read from SUBQ_API_KEY and is never written anywhere.
A call can be gated by a shared token ledger: pass --ledger-dir with a
directory that holds savant_ledger.py. Without it, calls are not gated.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime
import hashlib
import json
import os
import statistics
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from restatement_radar.corpus import attach_corpus
from restatement_radar.harness import (
    _allowed_text,
    _canonical,
    _fair_blocks,
    _filing_block,
    _pack_payload,
    _write,
    build_prompt,
)
from restatement_radar.manifest import load_dataset
from restatement_radar.models import Dataset
from restatement_radar.packer import pack_company
from restatement_radar.rag_baseline import RERANKER_MODEL
from restatement_radar.scorer import RunInputs, _rate, paired_mcnemar, parse_prediction, score_arm
from restatement_radar.subq import SubQClient, TokenBudget
from restatement_radar.tokens import count_tokens, encoding_name

LIVE_MODEL = "subq-savant-latest"
BASE_URL = "https://api.subq.ai"
ARMS = ("full", "fair_rag")
MAX_ATTEMPTS = 3
PLACEHOLDER = "primary document text is not in the manifest"
ESTIMATE_MARGIN = 1.06


@dataclass(frozen=True)
class Packed:
    arm: str
    case_id: str
    prompt: str
    sha256: str
    tokens: int
    filings: int
    retrieval: dict | None


def build_packed(dataset: Dataset, reranker_name: str = RERANKER_MODEL) -> dict[tuple[str, str], Packed]:
    packed: dict[tuple[str, str], Packed] = {}
    for company in dataset.companies:
        pack = pack_company(company)
        if pack.leakage_check != "PASS":
            raise RuntimeError(f"{company.id} leakage_check was not PASS")
        kept = {item.accession for item in pack.filings}
        for arm in ARMS:
            if arm == "full":
                blocks, retrieval = _filing_block(company, kept), None
            else:
                blocks, retrieval = _fair_blocks(company, kept, reranker_name)
            prompt = build_prompt(company, blocks)
            if PLACEHOLDER in prompt:
                raise RuntimeError(f"{company.id} {arm} prompt still has a missing-text placeholder")
            packed[(arm, company.id)] = Packed(
                arm=arm,
                case_id=company.id,
                prompt=prompt,
                sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                tokens=count_tokens(prompt),
                filings=len(kept),
                retrieval=retrieval,
            )
    return packed


def distinctness(packed: dict[tuple[str, str], Packed]) -> dict:
    report: dict = {}
    for arm in ARMS:
        shas = {item.sha256 for (a, _), item in packed.items() if a == arm}
        report[arm] = {"prompts": sum(1 for (a, _) in packed if a == arm), "distinct": len(shas)}
    cases = {case for (_, case) in packed}
    report["arms_differ_per_case"] = sum(
        1 for case in cases if packed[("full", case)].sha256 != packed[("fair_rag", case)].sha256
    )
    report["cases"] = len(cases)
    return report


def _ledger(directory: str | None):
    if not directory:
        return lambda tokens, log=None: contextlib.nullcontext()
    sys.path.insert(0, directory)
    from savant_ledger import reserve  # type: ignore[import-not-found]

    return reserve


def _log_to(path: Path):
    lock = threading.Lock()

    def log(message: str) -> None:
        line = time.strftime("%m-%d %H:%M:%S ") + message
        with lock:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
            print(line, flush=True)

    return log


def _client(model: str = LIVE_MODEL) -> SubQClient:
    key = os.environ.get("SUBQ_API_KEY", "")
    if not key:
        raise SystemExit("SUBQ_API_KEY is not set")
    return SubQClient(
        base_url=BASE_URL,
        api_key=key,
        budget=TokenBudget(limit=10**9),
        model=model,
        counter=lambda _prompt: 0,
    )


def probe(ledger_dir: str | None) -> dict:
    prompt = 'Reply with exactly this JSON and nothing else: {"ok": true}'
    reserve = _ledger(ledger_dir)
    client = _client()
    started = time.time()
    with reserve(200):
        completion = asyncio.run(client.complete(prompt))
    return {
        "model_requested": LIVE_MODEL,
        "latency_s": round(time.time() - started, 2),
        "content": completion.content.strip()[:200],
        "usage": completion.usage,
    }


def _state_load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"calls": {}}


def run_live(
    packed: dict[tuple[str, str], Packed],
    case_ids: list[str],
    work: Path,
    runs: int,
    stop_after: datetime.datetime | None,
    ledger_dir: str | None,
) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    state_path = work / "live-state.json"
    state = _state_load(state_path)
    log = _log_to(work / "run.log")
    reserve = _ledger(ledger_dir)
    state_lock = threading.Lock()
    halt = threading.Event()
    outcome: dict = {"halted": None, "stopped_for_cutoff": False}

    def save() -> None:
        with state_lock:
            tmp = state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
            tmp.replace(state_path)

    def lane(arm: str) -> None:
        client = _client()
        for run_index in range(1, runs + 1):
            for case_id in case_ids:
                key = f"{arm}|{case_id}|{run_index}"
                if state["calls"].get(key, {}).get("ok"):
                    continue
                if halt.is_set():
                    return
                if stop_after is not None and datetime.datetime.now() >= stop_after:
                    outcome["stopped_for_cutoff"] = True
                    log(f"CUTOFF reached; no new calls (next {key})")
                    return
                item = packed[(arm, case_id)]
                estimate = int(item.tokens * ESTIMATE_MARGIN)
                errors: list[str] = []
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    waited = time.time()
                    with reserve(estimate, log=log):
                        started = time.time()
                        log(f"call {key} cl100k={item.tokens} attempt={attempt} ledger_wait_s={started - waited:.0f}")
                        try:
                            completion = asyncio.run(client.complete(item.prompt))
                            state["calls"][key] = {
                                "ok": True,
                                "arm": arm,
                                "case_id": case_id,
                                "run": run_index,
                                "attempts": attempt,
                                "errors": errors,
                                "latency_s": round(time.time() - started, 2),
                                "ledger_wait_s": round(started - waited, 1),
                                "usage": completion.usage,
                                "prompt_tokens_cl100k": item.tokens,
                                "prompt_sha256": item.sha256,
                                "raw": completion.content,
                                "finished_at": datetime.datetime.now().isoformat(timespec="seconds"),
                            }
                            save()
                            log(f"done {key} lat={state['calls'][key]['latency_s']} usage={completion.usage}")
                            break
                        except Exception as exc:  # recorded and retried below
                            kind = f"{type(exc).__name__}:{getattr(exc, 'status', None)}:{str(exc)[:120]}"
                            errors.append(kind)
                            log(f"FAIL {key} attempt={attempt} {kind}")
                    if len(errors) >= 2 and errors[-1] == errors[-2]:
                        break
                    time.sleep(10)
                if not state["calls"].get(key, {}).get("ok"):
                    state["calls"][key] = {"ok": False, "arm": arm, "case_id": case_id, "run": run_index, "errors": errors}
                    save()
                    outcome["halted"] = {"key": key, "errors": errors}
                    halt.set()
                    log(f"HALT {key} {errors}")
                    return

    threads = [threading.Thread(target=lane, args=(arm,), name=arm) for arm in ARMS]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    log(f"run loop ended: {outcome}")
    return outcome


def _pooled(per_run: list[dict], path: tuple[str, ...]) -> dict | None:
    """Sum k and n over runs for one rate. Runs are not independent, so this is descriptive."""
    k = n = 0
    for item in per_run:
        node = item
        for part in path:
            node = node[part]
        if node is None:
            continue
        k += node["k"]
        n += node["n"]
    return _rate(k, n)


def summarize(dataset: Dataset, state: dict, runs: int, case_ids: list[str]) -> tuple[dict, dict]:
    allowed = _allowed_text(dataset)
    inputs: dict[str, RunInputs] = {}
    for arm in ARMS:
        predictions: dict[int, dict] = {}
        for run_index in range(1, runs + 1):
            predictions[run_index] = {}
            for case_id in case_ids:
                record = state["calls"][f"{arm}|{case_id}|{run_index}"]
                if not record.get("ok"):
                    raise ValueError(f"missing call {arm}|{case_id}|{run_index}")
                predictions[run_index][case_id] = parse_prediction(record["raw"])
        inputs[arm] = RunInputs(arm=arm, predictions=predictions, allowed_text=allowed)
    scored = {arm: score_arm(dataset.companies, inputs[arm]) for arm in ARMS}
    mcnemar = paired_mcnemar(dataset.companies, inputs["full"], inputs["fair_rag"])
    pooled: dict[str, dict] = {}
    totals: dict[str, dict] = {}
    calls_out: list[dict] = []
    for arm in ARMS:
        per_run = scored[arm]["runs"]
        arm_calls = [state["calls"][f"{arm}|{c}|{r}"] for r in range(1, runs + 1) for c in case_ids]
        pooled[arm] = {
            "detection_recall": _pooled([r["detection"] for r in per_run], ("recall",)),
            "detection_precision": _pooled([r["detection"] for r in per_run], ("precision",)),
            "control_false_positive_rate": _pooled([r["detection"] for r in per_run], ("fpr",)),
            "pair_recall": _pooled([r["pairs"] for r in per_run], ("recall",)),
            "pair_precision": _pooled([r["pairs"] for r in per_run], ("precision",)),
            "quote_declared_source_rate": _pooled([r["quote_court"] for r in per_run], ("declared_source_rate",)),
            "parse_failures": sum(r["parse_failures"] for r in per_run),
        }
        usage = [c.get("usage") or {} for c in arm_calls]
        latencies = [c["latency_s"] for c in arm_calls]
        totals[arm] = {
            "calls": len(arm_calls),
            "retries": sum(c["attempts"] - 1 for c in arm_calls),
            "prompt_tokens": sum(u.get("prompt_tokens", 0) for u in usage),
            "completion_tokens": sum(u.get("completion_tokens", 0) for u in usage),
            "reasoning_tokens": sum((u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) for u in usage),
            "cached_prompt_tokens": sum((u.get("prompt_tokens_details") or {}).get("cached_tokens", 0) for u in usage),
            "latency_median_s": statistics.median(latencies),
            "latency_mean_s": round(statistics.fmean(latencies), 2),
            "latency_max_s": max(latencies),
        }
        for record in arm_calls:
            u = record.get("usage") or {}
            calls_out.append(
                {
                    "arm": arm,
                    "case_id": record["case_id"],
                    "run": record["run"],
                    "attempts": record["attempts"],
                    "errors": record["errors"],
                    "latency_s": record["latency_s"],
                    "ledger_wait_s": record["ledger_wait_s"],
                    "prompt_tokens_api": u.get("prompt_tokens"),
                    "prompt_tokens_cl100k": record["prompt_tokens_cl100k"],
                    "completion_tokens": u.get("completion_tokens"),
                    "reasoning_tokens": (u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                    "cached_prompt_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                    "prompt_sha256": record["prompt_sha256"],
                    "finished_at": record["finished_at"],
                }
            )
    summary = {
        "arms": scored,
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
        "corpus_status": "scored",
        "mcnemar": mcnemar,
        "model": LIVE_MODEL,
        "model_invoked": True,
        "pooled_over_runs": pooled,
        "reranker": RERANKER_MODEL,
        "runs_per_arm": runs,
        "schema_version": 1,
        "tokenizer": encoding_name(),
    }
    metrics = {"model": LIVE_MODEL, "totals": totals, "calls": calls_out}
    return summary, metrics


def _pct(value: float) -> str:
    return f"{round(value * 100):d}%"


def scorecard(summary: dict, metrics: dict, run_id: str, date: str, case_ids: list[str]) -> dict:
    """The five-slot head-to-head the page reads. Shape follows benchmark.schema.json."""
    runs = summary["runs_per_arm"]
    names = {
        "full": ("savant", "Savant", "full history"),
        "fair_rag": ("fair_rag_rr", "Fair RAG+RR", "BM25 top 20, rerank top 8"),
    }
    systems = []
    for arm in ARMS:
        per_run = summary["arms"][arm]["runs"]
        calls = [c for c in metrics["calls"] if c["arm"] == arm]
        det = [r["detection"] for r in per_run]
        quotes = [r["quote_court"] for r in per_run]
        quote_rate = summary["pooled_over_runs"][arm]["quote_declared_source_rate"]
        tp = sum(d["tp"] for d in det)
        targets = sum(d["tp"] + d["fn"] for d in det)
        fp = sum(d["fp"] for d in det)
        controls = sum(d["fp"] + d["tn"] for d in det)
        run_latency = [statistics.median([c["latency_s"] for c in calls if c["run"] == i]) for i in range(1, runs + 1)]
        systems.append(
            {
                "system": names[arm][0],
                "name": names[arm][1],
                "descriptor": names[arm][2],
                "metrics": {
                    "detection": {
                        "display": f"{tp}/{targets}",
                        "perRun": [f"{d['tp']}/{d['tp'] + d['fn']}" for d in det],
                    },
                    "citation": {
                        "display": _pct(quote_rate["estimate"]) if quote_rate else "n/a",
                        "perRun": [
                            _pct(q["declared_source_rate"]["estimate"]) if q["declared_source_rate"] else "n/a"
                            for q in quotes
                        ],
                    },
                    "fpr": {
                        "display": _pct(fp / controls),
                        "perRun": [_pct(d["fp"] / (d["fp"] + d["tn"])) for d in det],
                    },
                    "latency": {
                        "display": f"{statistics.median([c['latency_s'] for c in calls]):.1f}s",
                        "perRun": [f"{value:.1f}s" for value in run_latency],
                    },
                },
                "verification": {
                    "label": "Verbatim quotes",
                    "passed": sum(1 for q in quotes if q["quotes"] > 0 and q["declared_source"] == q["quotes"]),
                    "of": 3,
                },
            }
        )
    return {
        "schema_version": 1,
        "provenance": {"source": "live", "runId": run_id, "date": date},
        "case_ids": case_ids,
        "scorecard": {
            "n": 3,
            "cases": len(case_ids),
            "title": "Savant vs Fair RAG+reranker",
            "slots": [
                {"key": "detection", "label": "Pre-cutoff detection"},
                {"key": "citation", "label": "Citation precision"},
                {"key": "fpr", "label": "False-positive rate", "lowerIsBetter": True},
                {"key": "latency", "label": "Median latency"},
                {"key": "verification", "label": "Verification"},
            ],
            "systems": systems,
        },
    }


def write_results(
    dataset: Dataset,
    packed: dict[tuple[str, str], Packed],
    state: dict,
    output: Path,
    runs: int,
    case_ids: list[str],
) -> tuple[dict, dict]:
    summary, metrics = summarize(dataset, state, runs, case_ids)
    by_id = {company.id: company for company in dataset.companies}
    for company in dataset.companies:
        _write(output / "packs" / f"{company.id}.json", _canonical(_pack_payload(company)))
        retrieval = packed[("fair_rag", company.id)].retrieval
        if retrieval is not None:
            _write(output / "retrieval" / f"{company.id}.json", _canonical(retrieval))
    for (arm, case_id), item in packed.items():
        for run_index in range(1, runs + 1):
            record = state["calls"][f"{arm}|{case_id}|{run_index}"]
            prediction = parse_prediction(record["raw"])
            payload = {
                "arm": arm,
                "case_id": case_id,
                "cik": by_id[case_id].cik,
                "leakage_check": "PASS",
                "model": LIVE_MODEL,
                "model_invoked": True,
                "prompt_sha256": item.sha256,
                "prompt_tokens": item.tokens,
                "tokenizer": encoding_name(),
                "raw": record["raw"],
                "parsed": {
                    "accounts": list(prediction.accounts),
                    "category": prediction.category,
                    "pairs": [list(pair) for pair in prediction.pairs],
                    "parse_ok": prediction.parse_ok,
                    "quotes": [{"accession": q.accession, "text": q.text} for q in prediction.quotes],
                    "restatement": prediction.restatement,
                },
                "usage": record.get("usage"),
                "latency_s": record["latency_s"],
                "attempts": record["attempts"],
                "run": run_index,
            }
            _write(output / "raw" / arm / f"run-{run_index}" / f"{case_id}.json", _canonical(payload))
    _write(output / "summary.json", _canonical(summary))
    _write(output / "run-metrics.json", _canonical(metrics))
    return summary, metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="restatement-radar-live")
    parser.add_argument("command", choices=["probe", "pack", "run", "report"])
    parser.add_argument("--dataset", type=Path, default=Path("benchmark/datasets/restatement-radar-dataset.json"))
    parser.add_argument("--corpus", type=Path, help="directory of stripped filing texts")
    parser.add_argument("--corpus-index", type=Path, default=Path("benchmark/corpus-index.json"))
    parser.add_argument("--work", type=Path, help="scratch directory for state, logs, prompts index")
    parser.add_argument("--output", type=Path, default=Path("benchmark/cached"))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--ledger-dir", help="directory holding savant_ledger.py")
    parser.add_argument("--stop-after", help="ISO local time; no new calls after it")
    parser.add_argument("--run-id", default="rr-live-n3")
    parser.add_argument("--date", default=datetime.date.today().isoformat())
    parser.add_argument("--scorecard", type=Path, help="write the web scorecard JSON here")
    args = parser.parse_args(argv)

    if args.command == "probe":
        print(json.dumps(probe(args.ledger_dir), indent=1))
        return 0
    if args.corpus is None or args.work is None:
        parser.error("--corpus and --work are required")
    dataset = load_dataset(args.dataset)
    index = json.loads(args.corpus_index.read_text(encoding="utf-8"))
    dataset = attach_corpus(dataset, args.corpus, index)
    case_ids = [company.id for company in dataset.companies]
    packed = build_packed(dataset)
    rows = [
        {"arm": a, "case_id": c, "tokens_cl100k": p.tokens, "chars": len(p.prompt), "sha256": p.sha256, "filings": p.filings}
        for (a, c), p in sorted(packed.items())
    ]
    args.work.mkdir(parents=True, exist_ok=True)
    (args.work / "prompts-index.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    if args.command == "pack":
        print(json.dumps({"distinct": distinctness(packed), "prompts": rows}, indent=1))
        return 0
    if args.command == "run":
        stop = datetime.datetime.fromisoformat(args.stop_after) if args.stop_after else None
        outcome = run_live(packed, case_ids, args.work, args.runs, stop, args.ledger_dir)
        return 2 if outcome["halted"] or outcome["stopped_for_cutoff"] else 0
    state = _state_load(args.work / "live-state.json")
    summary, metrics = write_results(dataset, packed, state, args.output, args.runs, case_ids)
    if args.scorecard:
        card = scorecard(summary, metrics, args.run_id, args.date, case_ids)
        args.scorecard.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
