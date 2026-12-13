"""Slim case index for the static site. Filing text stays out of the bundle."""

from __future__ import annotations

from restatement_radar.models import Dataset


def case_index(dataset: Dataset) -> list[dict]:
    rows: list[dict] = []
    for company in dataset.companies:
        if company.item_402 is None and not company.is_control:
            raise ValueError(f"{company.id} has no Item 4.02 record")
        item_402 = None
        if company.item_402 is not None:
            item_402 = {
                "accession": company.item_402.accession,
                "filed": company.item_402.filing_date.isoformat(),
            }
        rows.append(
            {
                "id": company.id,
                "company_name": company.company_name,
                "ticker": company.ticker,
                "cik": company.cik,
                "cutoff": company.cutoff.isoformat(),
                "is_control": company.is_control,
                "item_402": item_402,
                "mechanism_label": company.mechanism_label,
                "non_target_accessions": list(company.non_target_accessions),
                "scoring_pairs": [list(pair) for pair in company.scoring_pairs],
                "filings": [
                    {
                        "accession": filing.accession,
                        "filed": filing.filed.isoformat(),
                        "form": filing.form,
                        "period": filing.period.isoformat() if filing.period else None,
                        "url": filing.url,
                    }
                    for filing in sorted(company.filings, key=lambda item: (item.filed, item.accession))
                ],
            }
        )
    return rows
