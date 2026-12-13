"""Pack pre-cutoff filings and refuse a context that contains a leak."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date

from restatement_radar.models import Company, Exclusion, Filing, FilingRecord, Pack
from restatement_radar.tokens import count_tokens

POST_CUTOFF = "post_cutoff"
POST_CUTOFF_AMENDMENT = "post_cutoff_amendment"
ITEM_402 = "item_4_02"
POST_CUTOFF_DISCLOSURE = "post_cutoff_disclosure"
BEFORE_CORPUS = "before_corpus"
FUTURE_FILED_STAMP = "future_filed_stamp"
EMBEDS_EXCLUDED_ACCESSION = "embeds_excluded_accession"
PERIOD_AFTER_CUTOFF = "period_after_cutoff"

_ACCESSION_IN_TEXT = re.compile(r"\d{10}-\d{2}-\d{6}")
_ISO_STAMP = re.compile(
    r"(?im)^[^\n]{0,40}\b(?:filed|filing date|accepted)\b[^\n]{0,24}(\d{4}-\d{2}-\d{2})\b"
)
_SEC_STAMP = re.compile(
    r"(?i)\b(?:FILED AS OF DATE|CONFORMED PERIOD OF REPORT|DATE AS OF CHANGE|ACCEPTANCE-DATETIME)\s*:\s*(\d{8})"
)
_ITEM_402_HEADER = re.compile(r"(?im)^[ \t]*item\s+4\.02\b")


def _is_amendment(form: str) -> bool:
    return form.upper().endswith("/A")


def _parse_yyyymmdd(value: str) -> date | None:
    try:
        return date(int(value[0:4]), int(value[4:6]), int(value[6:8]))
    except ValueError:
        return None


def _item_402(filing: Filing, company: Company) -> bool:
    if company.item_402 is not None and filing.accession == company.item_402.accession:
        return True
    if any(item.strip() == "4.02" for item in filing.items):
        return True
    if filing.form.upper() in {"8-K", "8-K/A"} and filing.text and _ITEM_402_HEADER.search(filing.text):
        return True
    return False


def _stamp_dates(text: str) -> list[date]:
    found: list[date] = []
    for match in _ISO_STAMP.finditer(text):
        found.append(date.fromisoformat(match.group(1)))
    for match in _SEC_STAMP.finditer(text):
        parsed = _parse_yyyymmdd(match.group(1))
        if parsed is not None:
            found.append(parsed)
    return found


def leakage_reasons(
    filing: Filing,
    company: Company,
    excluded_accessions: tuple[str, ...] = (),
) -> tuple[str, ...]:
    """Reasons this filing must stay out of model context. Empty means it may enter."""
    reasons: list[str] = []
    if filing.filed > company.cutoff:
        reasons.append(POST_CUTOFF)
    if filing.filed < company.corpus_start:
        reasons.append(BEFORE_CORPUS)
    if _is_amendment(filing.form) and filing.filed > company.cutoff:
        reasons.append(POST_CUTOFF_AMENDMENT)
    if filing.period is not None and filing.period > company.cutoff:
        reasons.append(PERIOD_AFTER_CUTOFF)
    target_hit = company.item_402 is not None and filing.accession == company.item_402.accession
    other_402 = _item_402(filing, company) and filing.accession not in company.non_target_accessions
    if target_hit or other_402:
        reasons.append(ITEM_402)
    if (
        company.earliest_disclosure_accession
        and filing.accession == company.earliest_disclosure_accession
        and company.earliest_disclosure_date is not None
        and company.earliest_disclosure_date > company.cutoff
    ):
        reasons.append(POST_CUTOFF_DISCLOSURE)
    if filing.text:
        if any(stamp > company.cutoff for stamp in _stamp_dates(filing.text)):
            reasons.append(FUTURE_FILED_STAMP)
        embedded = set(_ACCESSION_IN_TEXT.findall(filing.text))
        embedded.discard(filing.accession)
        blocked = set(excluded_accessions)
        if company.item_402 is not None:
            blocked.add(company.item_402.accession)
        if embedded & blocked:
            reasons.append(EMBEDS_EXCLUDED_ACCESSION)
    return tuple(dict.fromkeys(reasons))


def _sha_and_tokens(filing: Filing) -> tuple[str, str, int, str]:
    if filing.text is not None:
        digest = hashlib.sha256(filing.text.encode("utf-8")).hexdigest()
        return digest, "text", count_tokens(filing.text), "cl100k_base"
    payload = {
        "accession": filing.accession,
        "filed": filing.filed.isoformat(),
        "form": filing.form,
        "period": filing.period.isoformat() if filing.period else None,
        "stripped_chars": filing.stripped_chars,
        "url": filing.url,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    tokens = 0 if filing.stripped_chars is None else filing.stripped_chars // 4
    source = "absent" if filing.stripped_chars is None else "manifest_chars_div_4"
    return hashlib.sha256(raw).hexdigest(), "manifest_record", tokens, source


def _record(filing: Filing) -> FilingRecord:
    digest, kind, tokens, source = _sha_and_tokens(filing)
    return FilingRecord(
        accession=filing.accession,
        form=filing.form,
        filed=filing.filed,
        period=filing.period,
        sha256=digest,
        sha256_of=kind,
        tokens=tokens,
        token_source=source,
        url=filing.url,
    )


def classify(company: Company) -> tuple[tuple[Filing, ...], tuple[Exclusion, ...]]:
    kept: list[Filing] = []
    excluded: list[Exclusion] = []
    for filing in company.filings:
        reasons = leakage_reasons(filing, company)
        if reasons:
            excluded.append(
                Exclusion(filing.accession, filing.form, filing.filed, reasons)
            )
        else:
            kept.append(filing)
    blocked = tuple(item.accession for item in excluded)
    if company.item_402 is not None:
        blocked = tuple(dict.fromkeys((*blocked, company.item_402.accession)))
    still: list[Filing] = []
    for filing in kept:
        reasons = leakage_reasons(filing, company, blocked)
        if reasons:
            excluded.append(
                Exclusion(filing.accession, filing.form, filing.filed, reasons)
            )
        else:
            still.append(filing)
    still.sort(key=lambda item: (item.filed, item.accession))
    excluded.sort(key=lambda item: (item.filed, item.accession))
    return tuple(still), tuple(excluded)


def audit(filings: tuple[Filing, ...] | list[Filing], company: Company) -> str:
    """PASS only when every filing in the candidate context is free of leaks."""
    for filing in filings:
        if leakage_reasons(filing, company):
            return "FAIL"
    return "PASS"


def pack_company(company: Company) -> Pack:
    included, excluded = classify(company)
    if audit(included, company) != "PASS":
        raise RuntimeError(f"{company.id} pack failed leakage_check")
    return Pack(
        company_id=company.id,
        cik=company.cik,
        cutoff=company.cutoff,
        leakage_check="PASS",
        filings=tuple(_record(filing) for filing in included),
        excluded=excluded,
    )


def pack_dataset(companies: tuple[Company, ...]) -> tuple[Pack, ...]:
    return tuple(pack_company(company) for company in companies)
