"""Score restatement detection, line-item pairs, and verbatim quotes.

Pair recall uses only oracle scoring_pairs. Those pairs are the pre-cutoff
targets. A prior Item 4.02 listed as a non-target accession is not a pair.
Controls (is_control) are negatives: they contribute false positives and
true negatives, not recall. Detection precision, pair precision, and FPR
are null when the run has no controls, so a target-only run cannot publish
a precision claim.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Mapping, Sequence

from scipy.stats import beta

from restatement_radar.models import Company, Prediction, Quote

_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def normalize_label(value: str) -> str:
    text = value.casefold().replace("-", " ").replace("_", " ")
    return " ".join(text.split())


def normalize_pair(period: str, line_item: str) -> tuple[str, str]:
    return normalize_label(period), normalize_label(line_item)


def clopper_pearson(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Exact Clopper-Pearson interval. k successes in n trials."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"invalid binomial count k={k} n={n}")
    if n == 0:
        raise ValueError("Clopper-Pearson interval is undefined for n=0")
    alpha = 1.0 - confidence
    lower = 0.0 if k == 0 else float(beta.ppf(alpha / 2.0, k, n - k + 1))
    upper = 1.0 if k == n else float(beta.ppf(1.0 - alpha / 2.0, k + 1, n - k))
    return lower, upper


def mcnemar_exact(b: int, c: int) -> tuple[float, str]:
    """Two-sided exact McNemar p-value as a binomial test of discordant pairs.

    b is the count where the first arm is right and the second is wrong.
    c is the reverse. Returns the p-value and the reduced exact fraction.
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0, "1/1"
    threshold = math.comb(n, b)
    numerator = sum(math.comb(n, i) for i in range(n + 1) if math.comb(n, i) <= threshold)
    frac = Fraction(numerator, 2**n)
    return float(frac), f"{frac.numerator}/{frac.denominator}"


def _rate(k: int, n: int) -> dict | None:
    if n == 0:
        return None
    lower, upper = clopper_pearson(k, n)
    return {"k": k, "n": n, "estimate": k / n, "ci95": [lower, upper]}


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    if precision + recall == 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def parse_prediction(raw: str) -> Prediction:
    payload = _extract_json(raw)
    if payload is None:
        return _blank()
    restatement = payload.get("restatement")
    if not isinstance(restatement, bool):
        return _blank()
    category = payload.get("category")
    if category is not None and not isinstance(category, str):
        return _blank()
    accounts_raw = payload.get("accounts") or []
    pairs_raw = payload.get("pairs") or []
    quotes_raw = payload.get("quotes") or []
    if not isinstance(accounts_raw, list) or not isinstance(pairs_raw, list) or not isinstance(quotes_raw, list):
        return _blank()
    accounts: list[str] = []
    for item in accounts_raw:
        if not isinstance(item, str):
            return _blank()
        accounts.append(item)
    pairs: list[tuple[str, str]] = []
    for item in pairs_raw:
        if not isinstance(item, list) or len(item) != 2 or not all(isinstance(part, str) for part in item):
            return _blank()
        pairs.append((item[0], item[1]))
    quotes: list[Quote] = []
    for item in quotes_raw:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not isinstance(item.get("accession"), str):
            return _blank()
        quotes.append(Quote(text=item["text"], accession=item["accession"]))
    return Prediction(
        restatement=restatement,
        category=category,
        accounts=tuple(accounts),
        pairs=tuple(pairs),
        quotes=tuple(quotes),
        parse_ok=True,
    )


def _blank() -> Prediction:
    return Prediction(False, None, (), (), (), False)


def _extract_json(raw: str) -> dict | None:
    fenced = _FENCE.search(raw)
    candidate = fenced.group(1) if fenced else raw
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            payload = json.loads(candidate[start : end + 1])
        except json.JSONDecodeError:
            return None
    if not isinstance(payload, dict):
        return None
    return payload


def judge_quote(quote: Quote, allowed: Mapping[str, str]) -> str:
    """declared_source, other_source, or null. Empty text is never a hit."""
    text = quote.text
    if text == "" or text.strip() == "":
        return "null"
    declared = allowed.get(quote.accession)
    if declared is not None and text in declared:
        return "declared_source"
    if any(text in body for body in allowed.values()):
        return "other_source"
    return "null"


@dataclass(frozen=True)
class RunInputs:
    """Predictions for one arm. predictions[run][company_id]."""

    arm: str
    predictions: Mapping[int, Mapping[str, Prediction]]
    allowed_text: Mapping[str, Mapping[str, str]]


def predicted_positive(prediction: Prediction) -> bool:
    return prediction.restatement or bool(prediction.pairs)


def binary_correct(company: Company, prediction: Prediction) -> bool:
    return predicted_positive(prediction) != company.is_control


def _unique_pairs(pairs: Sequence[tuple[str, str]]) -> set[tuple[str, str]]:
    return {normalize_pair(period, line) for period, line in pairs}


def score_arm(companies: Sequence[Company], run_inputs: RunInputs) -> dict:
    runs_out = []
    for run in sorted(run_inputs.predictions):
        by_case = run_inputs.predictions[run]
        missing = [company.id for company in companies if company.id not in by_case]
        if missing:
            raise ValueError(f"{run_inputs.arm} run {run} is missing {missing}")
        runs_out.append(_score_run(companies, run, by_case, run_inputs.allowed_text))
    return {"arm": run_inputs.arm, "runs": runs_out}


def _score_run(
    companies: Sequence[Company],
    run: int,
    by_case: Mapping[str, Prediction],
    allowed_text: Mapping[str, Mapping[str, str]],
) -> dict:
    tp = fp = tn = fn = 0
    pair_matched = 0
    pair_oracle = 0
    pair_flagged = 0
    category_hits = 0
    category_n = 0
    account_hits = 0
    declared = other = nulls = 0
    parse_failures = 0
    for company in companies:
        prediction = by_case[company.id]
        if not prediction.parse_ok:
            parse_failures += 1
        positive_label = not company.is_control
        positive_pred = predicted_positive(prediction)
        if positive_label and positive_pred:
            tp += 1
        elif positive_label and not positive_pred:
            fn += 1
        elif not positive_label and positive_pred:
            fp += 1
        else:
            tn += 1
        oracle = _unique_pairs(company.scoring_pairs)
        flagged = _unique_pairs(prediction.pairs)
        matched = oracle & flagged
        pair_matched += len(matched)
        pair_oracle += len(oracle)
        pair_flagged += len(flagged)
        if positive_label:
            category_n += 1
            if (
                prediction.category
                and company.mechanism_label
                and normalize_label(prediction.category) == normalize_label(company.mechanism_label)
            ):
                category_hits += 1
            oracle_accounts = {normalize_label(line) for _, line in company.scoring_pairs}
            pred_accounts = {normalize_label(account) for account in prediction.accounts}
            if oracle_accounts == pred_accounts and oracle_accounts:
                account_hits += 1
        texts = allowed_text.get(company.id, {})
        for quote in prediction.quotes:
            verdict = judge_quote(quote, texts)
            if verdict == "declared_source":
                declared += 1
            elif verdict == "other_source":
                other += 1
            else:
                nulls += 1
    has_controls = any(company.is_control for company in companies)
    precision = _rate(tp, tp + fp) if has_controls else None
    recall = _rate(tp, tp + fn)
    fpr = _rate(fp, fp + tn)
    pair_precision = _rate(pair_matched, pair_flagged) if has_controls else None
    pair_recall = _rate(pair_matched, pair_oracle)
    quote_n = declared + other + nulls
    return {
        "run": run,
        "detection": {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "recall": recall,
            "precision": precision,
            "fpr": fpr,
            "f1": _f1(
                None if precision is None else precision["estimate"],
                None if recall is None else recall["estimate"],
            ),
        },
        "pairs": {
            "matched": pair_matched,
            "oracle": pair_oracle,
            "flagged": pair_flagged,
            "recall": pair_recall,
            "precision": pair_precision,
        },
        "category_match": _rate(category_hits, category_n),
        "account_exact_match": _rate(account_hits, category_n),
        "quote_court": {
            "quotes": quote_n,
            "declared_source": declared,
            "any_source": declared + other,
            "null": nulls,
            "declared_source_rate": _rate(declared, quote_n),
            "any_source_rate": _rate(declared + other, quote_n),
            "null_rate": _rate(nulls, quote_n),
        },
        "parse_failures": parse_failures,
    }


def paired_mcnemar(
    companies: Sequence[Company],
    full: RunInputs,
    fair: RunInputs,
) -> dict:
    b = c = pairs = 0
    runs = sorted(set(full.predictions) & set(fair.predictions))
    if not runs:
        raise ValueError("McNemar needs a shared run index")
    for run in runs:
        for company in companies:
            left = full.predictions[run][company.id]
            right = fair.predictions[run][company.id]
            left_ok = binary_correct(company, left)
            right_ok = binary_correct(company, right)
            pairs += 1
            if left_ok and not right_ok:
                b += 1
            elif right_ok and not left_ok:
                c += 1
    p_value, exact = mcnemar_exact(b, c)
    return {
        "pairs": pairs,
        "b_full_only": b,
        "c_fair_only": c,
        "p_value": p_value,
        "p_value_exact": exact,
    }
