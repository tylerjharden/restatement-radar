"""Load the locked public EDGAR manifest."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from restatement_radar.models import Company, Dataset, Filing, Item402

ACCESSION_RE = re.compile(r"^\d{10}-\d{2}-\d{6}$")
ACCESSION_FIND = re.compile(r"\d{10}-\d{2}-\d{6}")
# Live SPWR ticker maps to a different registrant. Never score that CIK.
FORBIDDEN_CIK = "0001838987"
LEGACY_SPWR_CIK = "0000867773"


def canon_cik(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if not digits or len(digits) > 10:
        raise ValueError(f"invalid CIK: {value}")
    return digits.zfill(10)


def display_ticker(raw: str) -> str:
    token = raw.split()[0].upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", token):
        raise ValueError(f"invalid ticker: {raw}")
    return token


def _date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"invalid {field}: {value}") from exc


def _accession(value: str) -> str:
    if not ACCESSION_RE.fullmatch(value):
        raise ValueError(f"invalid accession: {value}")
    return value


def _pairs(raw: object, company_id: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        raise ValueError(f"{company_id} scoring_pairs must be a list")
    pairs: list[tuple[str, str]] = []
    for item in raw:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not isinstance(item[0], str)
            or not isinstance(item[1], str)
            or not item[0].strip()
            or not item[1].strip()
        ):
            raise ValueError(f"{company_id} has a malformed scoring pair")
        pairs.append((item[0].strip(), item[1].strip()))
    return tuple(pairs)


def _non_targets(payload: dict, ticker: str, raw: dict) -> tuple[str, ...]:
    """Prior Item 4.02 accessions the manifest keeps as context, not as targets."""
    found: list[str] = []
    for row in payload.get("dropped_candidates") or []:
        if not isinstance(row, dict):
            continue
        reason = str(row.get("reason") or "")
        label = str(row.get("ticker") or "")
        if "not used as a target" not in reason.casefold():
            continue
        if ticker not in label.upper():
            continue
        found.extend(ACCESSION_FIND.findall(reason + " " + label))
    item = raw.get("item_402_filing") or {}
    target = item.get("accession") if isinstance(item, dict) else None
    oracle = raw.get("ground_truth_oracle") or {}
    signals = oracle.get("pre_cutoff_cross_filing_signals") if isinstance(oracle, dict) else None
    for signal in signals or []:
        text = str(signal)
        if "4.02" not in text:
            continue
        for accession in ACCESSION_FIND.findall(text):
            if accession != target:
                found.append(accession)
    return tuple(dict.fromkeys(found))


def _filing(raw: dict, company_id: str) -> Filing:
    form = raw.get("form")
    if not isinstance(form, str) or not form.strip():
        raise ValueError(f"{company_id} filing is missing form")
    accession = _accession(str(raw["accession"]))
    period_raw = raw.get("period")
    items_raw = raw.get("items") or []
    if isinstance(items_raw, str):
        items = tuple(part.strip() for part in items_raw.split(",") if part.strip())
    elif isinstance(items_raw, list):
        items = tuple(str(part).strip() for part in items_raw if str(part).strip())
    else:
        raise ValueError(f"{company_id} filing items must be a list")
    text = raw.get("text")
    if text is not None and not isinstance(text, str):
        raise ValueError(f"{company_id} filing text must be a string")
    stripped = raw.get("stripped_chars")
    if stripped is not None and not isinstance(stripped, int):
        raise ValueError(f"{company_id} stripped_chars must be an integer")
    return Filing(
        form=form.strip(),
        filed=_date(str(raw["filed"]), "filed"),
        period=_date(str(period_raw), "period") if period_raw else None,
        accession=accession,
        url=str(raw.get("url") or ""),
        stripped_chars=stripped,
        text=text,
        items=items,
    )


def _company(raw: dict, payload: dict) -> Company:
    company_id = str(raw["id"]).strip()
    if not company_id or "/" in company_id or company_id in {".", ".."}:
        raise ValueError(f"invalid company id: {company_id}")
    cik = canon_cik(str(raw["cik"]))
    if cik == FORBIDDEN_CIK:
        raise ValueError(
            "CIK 0001838987 is the live SPWR registrant, not the legacy company"
        )
    ticker = display_ticker(str(raw["ticker"]))
    if ticker == "SPWR" and cik != LEGACY_SPWR_CIK:
        raise ValueError("SPWR in this benchmark is legacy CIK 0000867773")
    is_control = bool(raw.get("is_control", False))
    item_raw = raw.get("item_402_filing")
    item_402: Item402 | None
    if item_raw is None:
        item_402 = None
    else:
        if not isinstance(item_raw, dict):
            raise ValueError(f"{company_id} item_402_filing must be an object")
        item_402 = Item402(
            filing_date=_date(str(item_raw["filing_date"]), "item_402 filing_date"),
            accession=_accession(str(item_raw["accession"])),
            url=str(item_raw.get("url") or ""),
        )
    if is_control and item_402 is not None:
        raise ValueError(f"{company_id} is a control and also has an Item 4.02 filing")
    oracle = raw.get("ground_truth_oracle") or {}
    if not isinstance(oracle, dict):
        raise ValueError(f"{company_id} ground_truth_oracle must be an object")
    pairs = _pairs(oracle.get("scoring_pairs") or [], company_id)
    if is_control and pairs:
        raise ValueError(f"{company_id} is a control and has scoring pairs")
    label = oracle.get("accounting_mechanism_label")
    if label is not None and not isinstance(label, str):
        raise ValueError(f"{company_id} mechanism label must be a string")
    earliest = raw.get("earliest_public_disclosure") or {}
    earliest_date = None
    earliest_accession = None
    if isinstance(earliest, dict) and earliest.get("date"):
        earliest_date = _date(str(earliest["date"]), "earliest disclosure")
        if earliest.get("accession"):
            earliest_accession = _accession(str(earliest["accession"]))
    window = raw.get("corpus_date_range") or {}
    filings_raw = raw.get("periodic_and_proxy_filings")
    if filings_raw is None:
        filings_raw = raw.get("filings") or []
    if not isinstance(filings_raw, list):
        raise ValueError(f"{company_id} filings must be a list")
    filings = tuple(_filing(item, company_id) for item in filings_raw)
    for filing in filings:
        if is_control and _is_item_402(filing):
            raise ValueError(f"{company_id} control includes an Item 4.02 filing")
    cutoff = _date(str(raw["cutoff_date_t_minus_1"]), "cutoff")
    if window.get("start"):
        start = _date(str(window["start"]), "corpus start")
    elif filings:
        start = min(filing.filed for filing in filings)
    else:
        start = cutoff
    return Company(
        id=company_id,
        company_name=str(raw["company_name"]).strip(),
        ticker=ticker,
        cik=cik,
        cutoff=cutoff,
        corpus_start=start,
        filings=filings,
        item_402=item_402,
        earliest_disclosure_date=earliest_date,
        earliest_disclosure_accession=earliest_accession,
        scoring_pairs=pairs,
        mechanism_label=label.strip() if isinstance(label, str) else None,
        is_control=is_control,
        non_target_accessions=_non_targets(payload, ticker, raw),
    )


def _is_item_402(filing: Filing) -> bool:
    for item in filing.items:
        if item.strip() == "4.02":
            return True
    return False


def load_dataset(path: Path | str) -> Dataset:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("manifest must be a JSON object")
    rows = payload.get("companies")
    if not isinstance(rows, list) or not rows:
        raise ValueError("manifest has no companies")
    companies = tuple(_company(row, payload) for row in rows)
    ids = [company.id for company in companies]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate company id")
    return Dataset(companies=companies, source_name=str(payload.get("dataset") or "manifest"))


def official_dataset_path() -> Path:
    return Path(__file__).resolve().parents[2] / "benchmark" / "datasets" / "restatement-radar-dataset.json"
