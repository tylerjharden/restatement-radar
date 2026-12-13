from datetime import date

from restatement_radar.packer import (
    EMBEDS_EXCLUDED_ACCESSION,
    FUTURE_FILED_STAMP,
    ITEM_402,
    PERIOD_AFTER_CUTOFF,
    POST_CUTOFF,
    POST_CUTOFF_AMENDMENT,
    POST_CUTOFF_DISCLOSURE,
    audit,
    pack_company,
)
from tests.builders import company, filing

KEEP = "0000000001-20-000001"
LATE = "0000000001-20-000050"
AMEND = "0000000001-20-000051"
TARGET = "0000000001-20-000099"
PRIOR = "0001193125-17-334467"
OTHER = "0000000001-20-000002"


def _reasons(pack, accession: str) -> tuple[str, ...]:
    match = next(item for item in pack.excluded if item.accession == accession)
    return match.reasons


def test_clean_pre_cutoff_filing_passes_and_records_a_text_hash():
    body = "Revenue is recognized when control transfers to the customer."
    packed = pack_company(
        company(
            [filing(KEEP, "2020-02-14", text=body, period="2019-12-31", stripped_chars=400)]
        )
    )
    assert packed.leakage_check == "PASS"
    assert packed.accessions == (KEEP,)
    record = packed.filings[0]
    assert record.sha256_of == "text"
    assert record.token_source == "cl100k_base"
    assert record.tokens == 10
    assert audit(
        [
            filing(KEEP, "2020-02-14", text=body, period="2019-12-31"),
        ],
        company([filing(KEEP, "2020-02-14", text=body)]),
    ) == "PASS"


def test_metadata_only_filing_hashes_the_manifest_record():
    packed = pack_company(company([filing(KEEP, "2020-02-14", stripped_chars=41)]))
    record = packed.filings[0]
    assert record.sha256_of == "manifest_record"
    assert record.token_source == "manifest_chars_div_4"
    assert record.tokens == 10


def test_post_cutoff_amendment_and_item_402_are_excluded():
    late_text = "FILED AS OF DATE: 20200815\nItem 4.02 Non-Reliance on Previously Issued Financial Statements.\n"
    packed = pack_company(
        company(
            [
                filing(KEEP, "2020-02-14", text="The lease expires on 2030-06-01.\n", period="2019-12-31"),
                filing(LATE, "2020-08-15", form="8-K", text=late_text, items=("4.02",)),
                filing(AMEND, "2020-09-01", form="10-K/A", text="Amendment filed after the cutoff.\n"),
                filing(TARGET, "2020-08-15", form="8-K", items=("4.02",), text="Item 4.02 restatement.\n"),
                filing(
                    "0000000001-20-000060",
                    "2020-03-01",
                    form="DEF 14A",
                    text="Proxy statement for the annual meeting.\n",
                ),
                filing(
                    "0000000001-20-000061",
                    "2020-04-01",
                    form="10-Q/A",
                    period="2020-03-31",
                    text="Pre-cutoff amendment stays.\n",
                ),
            ]
        )
    )
    assert packed.leakage_check == "PASS"
    assert set(packed.accessions) == {
        KEEP,
        "0000000001-20-000060",
        "0000000001-20-000061",
    }
    assert POST_CUTOFF in _reasons(packed, LATE)
    assert ITEM_402 in _reasons(packed, LATE)
    assert FUTURE_FILED_STAMP in _reasons(packed, LATE)
    assert _reasons(packed, AMEND) == (POST_CUTOFF, POST_CUTOFF_AMENDMENT)
    assert ITEM_402 in _reasons(packed, TARGET)
    assert POST_CUTOFF_DISCLOSURE in _reasons(packed, TARGET)


def test_future_lease_date_is_not_a_filing_stamp():
    packed = pack_company(
        company([filing(KEEP, "2020-02-14", text="The lease expires on 2030-06-01.\n")])
    )
    assert packed.accessions == (KEEP,)
    assert packed.excluded == ()


def test_embedding_the_target_accession_fails_the_filing():
    body = f"See the later disclosure {TARGET} for the restatement notice.\n"
    packed = pack_company(company([filing(KEEP, "2020-02-14", text=body)]))
    assert packed.accessions == ()
    assert _reasons(packed, KEEP) == (EMBEDS_EXCLUDED_ACCESSION,)
    assert packed.leakage_check == "PASS"


def test_citing_another_included_filing_stays():
    left = filing(KEEP, "2020-02-14", text=f"Incorporates {OTHER} by reference.\n")
    right = filing(OTHER, "2020-05-01", form="10-Q", text="Quarterly report.\n")
    packed = pack_company(company([left, right]))
    assert set(packed.accessions) == {KEEP, OTHER}


def test_period_after_cutoff_is_excluded_even_when_the_stamp_is_early():
    packed = pack_company(
        company([filing(KEEP, "2020-02-14", period="2020-09-30", text="Forward period.\n")])
    )
    assert _reasons(packed, KEEP) == (PERIOD_AFTER_CUTOFF,)


def test_prior_item_402_stays_in_context_and_is_not_the_target():
    prior = filing(
        PRIOR,
        "2017-11-06",
        form="8-K",
        items=("4.02",),
        text="Item 4.02 Non-Reliance.\n",
    )
    current = filing(KEEP, "2018-02-14", text="Annual report.\n")
    packed = pack_company(
        company(
            [prior, current],
            cutoff="2019-02-20",
            corpus_start="2015-07-06",
            non_target=(PRIOR,),
            item_accession="0001637459-19-000033",
            item_filed="2019-05-06",
            disclosure_accession="0001637459-19-000010",
            disclosure_date="2019-02-21",
        )
    )
    assert PRIOR in packed.accessions
    assert "0001637459-19-000033" not in packed.accessions
    assert packed.leakage_check == "PASS"


def test_header_item_402_without_an_items_field_is_still_excluded():
    body = "Item 4.02 Non-Reliance on Previously Issued Financial Statements.\n"
    packed = pack_company(
        company([filing(LATE, "2020-08-15", form="8-K", text=body)])
    )
    assert ITEM_402 in _reasons(packed, LATE)


def test_empty_pack_is_a_pass():
    packed = pack_company(company([]))
    assert packed.leakage_check == "PASS"
    assert packed.filings == ()


def test_filed_stamp_on_its_own_line_is_caught_and_a_prose_date_is_not():
    stamped = pack_company(
        company(
            [
                filing(
                    KEEP,
                    "2020-02-14",
                    text="filed 2020-08-15 after the investigation began\n",
                )
            ]
        )
    )
    assert FUTURE_FILED_STAMP in _reasons(stamped, KEEP)
    prose = pack_company(
        company(
            [
                filing(
                    KEEP,
                    "2020-02-14",
                    text="Management expects to file the 2021 annual report in the ordinary course.\n",
                )
            ]
        )
    )
    assert prose.accessions == (KEEP,)
    assert prose.filings[0].filed == date(2020, 2, 14)
