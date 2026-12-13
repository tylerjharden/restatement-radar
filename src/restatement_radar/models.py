"""Domain records parsed from the locked EDGAR manifest."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Filing:
    form: str
    filed: date
    period: date | None
    accession: str
    url: str
    stripped_chars: int | None = None
    text: str | None = None
    items: tuple[str, ...] = ()


@dataclass(frozen=True)
class Item402:
    filing_date: date
    accession: str
    url: str


@dataclass(frozen=True)
class Company:
    id: str
    company_name: str
    ticker: str
    cik: str
    cutoff: date
    corpus_start: date
    filings: tuple[Filing, ...]
    item_402: Item402 | None
    earliest_disclosure_date: date | None
    earliest_disclosure_accession: str | None
    scoring_pairs: tuple[tuple[str, str], ...]
    mechanism_label: str | None
    is_control: bool
    non_target_accessions: tuple[str, ...]


@dataclass(frozen=True)
class Dataset:
    companies: tuple[Company, ...]
    source_name: str


@dataclass(frozen=True)
class Quote:
    text: str
    accession: str


@dataclass(frozen=True)
class Prediction:
    restatement: bool
    category: str | None
    accounts: tuple[str, ...]
    pairs: tuple[tuple[str, str], ...]
    quotes: tuple[Quote, ...]
    parse_ok: bool


@dataclass(frozen=True)
class FilingRecord:
    accession: str
    form: str
    filed: date
    period: date | None
    sha256: str
    sha256_of: str
    tokens: int
    token_source: str
    url: str


@dataclass(frozen=True)
class Exclusion:
    accession: str
    form: str
    filed: date
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Pack:
    company_id: str
    cik: str
    cutoff: date
    leakage_check: str
    filings: tuple[FilingRecord, ...]
    excluded: tuple[Exclusion, ...]

    @property
    def accessions(self) -> tuple[str, ...]:
        return tuple(item.accession for item in self.filings)
