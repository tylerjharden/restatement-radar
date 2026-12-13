"""Small companies for leakage and scoring tests."""

from __future__ import annotations

from datetime import date

from restatement_radar.models import Company, Filing, Item402


def filing(
    accession: str,
    filed: str,
    form: str = "10-K",
    period: str | None = None,
    text: str | None = None,
    items: tuple[str, ...] = (),
    stripped_chars: int | None = None,
) -> Filing:
    return Filing(
        form=form,
        filed=date.fromisoformat(filed),
        period=date.fromisoformat(period) if period else None,
        accession=accession,
        url=f"https://www.sec.gov/Archives/{accession}",
        stripped_chars=stripped_chars,
        text=text,
        items=items,
    )


def company(
    filings: tuple[Filing, ...] | list[Filing],
    *,
    company_id: str = "T-1",
    cik: str = "0000000001",
    cutoff: str = "2020-08-14",
    corpus_start: str = "2019-01-01",
    is_control: bool = False,
    item_accession: str | None = "0000000001-20-000099",
    item_filed: str = "2020-08-15",
    disclosure_accession: str | None = "0000000001-20-000099",
    disclosure_date: str | None = "2020-08-15",
    pairs: tuple[tuple[str, str], ...] = (("FY2019", "Revenue"),),
    mechanism: str | None = "revenue_timing",
    non_target: tuple[str, ...] = (),
    ticker: str = "EX",
) -> Company:
    item = None
    if item_accession is not None:
        item = Item402(
            filing_date=date.fromisoformat(item_filed),
            accession=item_accession,
            url=f"https://www.sec.gov/Archives/{item_accession}",
        )
    return Company(
        id=company_id,
        company_name="Example Co",
        ticker=ticker,
        cik=cik,
        cutoff=date.fromisoformat(cutoff),
        corpus_start=date.fromisoformat(corpus_start),
        filings=tuple(filings),
        item_402=item,
        earliest_disclosure_date=date.fromisoformat(disclosure_date) if disclosure_date else None,
        earliest_disclosure_accession=disclosure_accession,
        scoring_pairs=() if is_control else pairs,
        mechanism_label=None if is_control else mechanism,
        is_control=is_control,
        non_target_accessions=non_target,
    )
