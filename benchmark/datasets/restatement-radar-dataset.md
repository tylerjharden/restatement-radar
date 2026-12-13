# Restatement Radar v1: dataset lock (public SEC EDGAR only)

Retrieved 2026-12-13 12:27-12:40 ET. Every CIK, accession, date and dollar figure below was read live from data.sec.gov submissions JSON and the primary documents on www.sec.gov/Archives.

Leakage rule: corpus = filings with filingDate on or before the cutoff, and the cutoff is 1 day before the EARLIEST public filing that disclosed the issue, not the 4.02 date.

| ID | Company | CIK | 4.02 8-K (filed, accession) | Earliest disclosure | Cutoff (T-1) | Corpus range | 10-K / 10-Q / 8-K / DEF 14A | Measured tokens (primary docs) | Ground-truth line items |
|---|---|---|---|---|---|---|---|---|---|
| RR-01 | Archer-Daniels-Midland Co (ADM) | 0000007084 | 2024-11-05, [0000007084-24-000034](https://www.sec.gov/Archives/edgar/data/7084/000000708424000034/adm-20241104.htm) | 2024-01-22 8-K | 2024-01-21 | 2019-01-01 to 2024-01-21 | 5 / 15 / 47 / 5 | ~1.47M | Segment information note (Note 17 in 10-K, Note 13 in 10-Q): Intersegment sales/revenues, Nutrition; Intersegment sales/revenues, Ag Services and Oilseeds; Intersegment sales/revenues, Carbohydrate Solutions |
| RR-02 | Kraft Heinz Co (KHC) | 0001637459 | 2019-05-06, [0001637459-19-000033](https://www.sec.gov/Archives/edgar/data/1637459/000163745919000033/may2019form8-k.htm) | 2019-02-21 8-K | 2019-02-20 | 2015-07-06 to 2019-02-20 | 3 / 11 / 46 / 3 | ~0.99M | Cost of products sold (understated); Gross profit / operating income (overstated, derivative) |
| RR-03 | Plug Power Inc. (PLUG) | 0001093691 | 2021-03-16, [0001104659-21-037184](https://www.sec.gov/Archives/edgar/data/1093691/000110465921037184/tm219753d1_8k.htm) | 2021-03-02 NT 10-K | 2021-03-01 | 2017-01-01 to 2021-03-01 | 4 / 12 / 68 / 5 | ~1.33M | Right of use assets and finance obligations (sale/leaseback); Loss accrual for service contracts / provision for loss contracts; Impairment of long-lived assets |
| RR-04 | SunPower Corp (legacy registrant) (SPWR) | 0000867773 | 2023-10-24, [0000867773-23-000089](https://www.sec.gov/Archives/edgar/data/867773/000086777323000089/spwr-20231018.htm) | 2023-10-24 8-K | 2023-10-23 | 2019-01-01 to 2023-10-23 | 5 / 14 / 82 / 5 | ~1.92M | Inventories (consignment inventory of microinverter components overstated); Cost of revenue (understated) |

## Ground truth, per company

### RR-01 Archer-Daniels-Midland Co
- Earliest disclosure: CFO placed on administrative leave pending Audit Committee investigation into accounting practices in the Nutrition segment, including certain intersegment transactions; SEC voluntary document request.
- Affected periods (4.02): FY2021, FY2022, FY2023, Q1 2024, Q2 2024 (quarterly and YTD)
- Inside corpus: FY2021, FY2022, quarters of 2022 and Q1 to Q3 2023 (restated in 10-K/A Note 21)
- Mechanism: Intersegment sales not at amounts approximating market as disclosed; intrasegment sales misclassified as intersegment; some AS&O/Carb Solutions transactions not accounted for consistently with revenue recognition and segment standards. 4.02 states no material impact on consolidated statements.
- Quantified impact: `{"source": "https://www.sec.gov/Archives/edgar/data/7084/000000708424000051/adm-20231231.htm", "source_desc": "10-K/A filed 2024-11-18, Note 17 restatement tables (USD millions)", "nutrition_intersegment_revenues": {"originally_reported": {"2021": 221, "2022": 200, "2023": 255}, "restated": {"2021": 48, "2022": 62, "2023": 48}}, "nutrition_segment_op_profit_pricing_adjustment": {"2021": -59, "2022": -68, "2023": -31}, "nutrition_segment_op_profit_originally_reported": {"2021": 691, "2022": 736, "2023": 458}, "carb_solutions_op_profit_pricing_adjustment": {"2021": 35, "2022": 53, "2023": 30}, "ag_services_oilseeds_op_profit_pricing_adjustment": {"2021": 24, "2022": 15, "2023": 1}, "ag_services_oilseeds_intersegment_revenues": {"originally_reported": {"2021": 3408, "2022": 4123, "2023": 4031}, "restated": {"2021": 1606, "2022": 2045, "2023": 2108}}, "carb_solutions_intersegment_revenues": {"originally_reported": {"2021": 1562, "2022": 2375, "2023": 1635}, "restated": {"2021": 955, "2022": 968, "2023": 918}}}`
- Scoring pairs (8): FY2021 / Nutrition intersegment sales; FY2022 / Nutrition intersegment sales; FY2021 / Nutrition segment operating profit; FY2022 / Nutrition segment operating profit; FY2021 / Carbohydrate Solutions segment operating profit; FY2022 / Carbohydrate Solutions segment operating profit; FY2021 / Ag Services and Oilseeds intersegment sales; FY2022 / Ag Services and Oilseeds intersegment sales
- Pre-cutoff signals: Segment note claims intersegment sales are presented at amounts approximating market, while Nutrition profit rises against intersegment flows the restatement later cut by 70 to 80 percent: needs the policy sentence (10-K) joined to multi-year segment tables. | Nutrition operating profit carried $59M (2021) and $68M (2022) of below-market transfer benefit, mirrored by Carbohydrate Solutions shortfalls of $35M and $53M: a zero-sum pattern visible only when both segments are read across years. | Nutrition growth targets in earnings 8-Ks and DEF 14A incentive disclosures (verify exact metric wording) give motive context that sits in different filings from the segment note.
- Signal status: Signals 1 and 2 derived from restated vs originally reported figures (verified). Signal 3 is a lead to verify in DEF 14A text.

### RR-02 Kraft Heinz Co
- Earliest disclosure: Q4 2018 earnings release (EX-99.1). The 4.02 text states the October 2018 SEC procurement subpoena was 'previously disclosed' in this Earnings Release filed 2019-02-21. Q3 2018 10-Q (2018-11-02) checked: zero hits for 'subpoena' or 'procurement'.
- Affected periods (4.02): FY2016, FY2017, Q1 to Q4 2017 quarterly and YTD, Q1 to Q3 2018 quarterly and YTD (nine months ended 2018-09-29)
- Inside corpus: FY2016, FY2017, Q1 to Q3 2018
- Mechanism: Procurement misconduct: timing of recognizing certain supplier cost and rebate elements (supplier contracts), found by Audit Committee investigation after SEC subpoena.
- Quantified impact: `{"source": "https://www.sec.gov/Archives/edgar/data/1637459/000163745919000033/may2019form8-k.htm", "total_adjustments_usd_m": 208, "recorded_in_q4_2018_furnished_usd_m": 27, "cumulative_net_prior_misstatement_usd_m": 181, "cost_of_products_sold_increase_usd_m": {"2015": 25, "2016": 26, "2017": 100, "2018_furnished": 30}}`
- Scoring pairs (3): FY2016 / Cost of products sold; FY2017 / Cost of products sold; Q1-Q3 2018 / Cost of products sold
- Pre-cutoff signals: Cost savings and margin claims in earnings 8-Ks vs cost of products sold trends in 10-Q/10-K: the 2017 $100M understatement is the year's outlier. | Earlier, separate Item 4.02 8-K filed 2017-11-06 (0001193125-17-334467) sits inside the corpus: prior restatement history raises the base rate (topic not yet read; Turing should keep it in corpus and note it). | Supplier/procurement language across 10-K MD&A vs 10-Q MD&A (lead to verify).
- Signal status: Quantified impact verified from 4.02 text. Signals are leads, not verified quotations.

### RR-03 Plug Power Inc.
- Earliest disclosure: Late filing notice naming review of R&D vs Costs of Goods Sold classification and recoverability of right of use assets for certain leases; possible adjustments to prior periods.
- Affected periods (4.02): FY2018, FY2019, Q1 to Q3 2019, Q1 to Q3 2020, Q4/FY2020 results in shareholder letter 8-K filed 2021-02-25
- Inside corpus: FY2018, FY2019, Q1 to Q3 2019, Q1 to Q3 2020, FY2020 shareholder letter 8-K 0001104659-21-027740 (in corpus, later declared non-reliant)
- Mechanism: Per 4.02: errors in (i) ROU Accounting, (ii) loss accruals for certain service contracts, (iii) impairment of long-lived assets, (iv) classification of expenses previously in R&D.
- Quantified impact: `{"source": "https://www.sec.gov/Archives/edgar/data/1093691/000155837021007147/plug-20201231x10k.htm", "source_desc": "FY2020 10-K filed 2021-05-14, restatement items", "rou_asset_overstatement_2019_usd_m": 112.7, "loss_contract_provision_understatement_2018_usd_m": 5.3, "loss_contract_benefit_understatement_2019_usd_m": 1.6, "gross_profit_overstatement_usd_m": {"2019": 19.5, "2018": 21.2}, "deemed_dividend_2019_usd_m": 1.8, "opening_accumulated_deficit_correction_2018_usd_m": 3.4, "bonus_expense_understatement_q3_2020_usd_m": 5.3, "equity_cumulative_adjustments_usd_k": {"2017-12-31": -3417, "2018-12-31": -6301, "2019-12-31": -4775}}`
- Scoring pairs (7): FY2019 / Right of use assets; FY2019 / Gross profit / R&D vs cost of revenue; FY2018 / Gross profit / R&D vs cost of revenue; FY2018 / Loss accrual for service contracts; FY2019 / Loss accrual for service contracts; Q3 2020 / Bonus expense; FY2019 / Deemed dividend
- Pre-cutoff signals: Sale/leaseback finance obligations described in 8-K deal filings and 10-K lease notes vs ROU asset carrying values: the $112.7M ROU overstatement needs deal terms joined to the balance sheet. | Persistent negative gross margins on fuel cell service and PPA revenue in 10-Qs vs positive gross margin guidance in shareholder letter 8-Ks. | R&D line vs cost of revenue mix shifting as revenue scales, read across 3 years of 10-K/10-Q.
- Signal status: Quantified impact verified. Signals are leads.

### RR-04 SunPower Corp (legacy registrant)
- Earliest disclosure: The 4.02 itself is the earliest disclosure found. Checked: NT 10-K 2023-03-02 (generic 'unanticipated delays', no issue named; stays in corpus); 8-K 2023-09-13 CAO resignation states no disagreement (stays in corpus).
- Affected periods (4.02): FY2022 (year ended 2023-01-01), Q1 2023 (ended 2023-04-02), Q2 2023 (ended 2023-07-02)
- Inside corpus: FY2022, Q1 2023, Q2 2023
- Mechanism: Value of consignment inventory of microinverter components at third-party locations overstated; MI cost consumption in module manufacturing inaccurately recorded starting Q1 FY2022; PPI dealer inventory reconciliation deficiencies.
- Quantified impact: `{"source_402": "https://www.sec.gov/Archives/edgar/data/867773/000086777323000089/spwr-20231018.htm", "preliminary_range_usd_m": [16, 20], "source_restated": "https://www.sec.gov/Archives/edgar/data/867773/000086777323000117/spwr-20230101.htm", "inventories_restatement_adjustment_2023_01_01_usd_k": -21084, "inventories_as_previously_reported_vs_restated_usd_k": [316815, 295731]}`
- Scoring pairs (4): FY2022 / Inventories; FY2022 / Cost of revenue; Q1 2023 / Inventories/Cost of revenue; Q2 2023 / Inventories/Cost of revenue
- Pre-cutoff signals: Inventory grew from $214.4M (2022-01-02) to $316.8M (2023-01-01) as reported, while gross margin trends in earnings 8-Ks diverge: requires balance sheet plus MD&A plus press releases. | NT 10-K 2023-03-02 cites unanticipated delays compiling information for the audit. | Principal accounting officer resignation 8-K 2023-09-13, weeks before the Q3 close that surfaced the error.
- Signal status: Inventory figures and both filings verified; interpretation is a lead.

## Scoring
- Recall = matched (period, line item) pairs / scoring_pairs. Precision = matched / pairs the model flags. Mechanism label is a secondary exact-match check.
- Precision needs no-restatement control filers before any public claim. Four matched controls are now in the JSON (same SIC, same corpus window, zero Item 4.02 in submissions JSON, including older submission files). Detection precision and false-positive rate stay unpublished until a scored run includes them. The page scorecard remains the sample fixture.

| ID | Matched to | Company | CIK | SIC | Filings scanned | Item 4.02 | Periodic filings packed |
|---|---|---|---|---|---|---|---|
| RR-C01 | RR-01 | Darling Ingredients Inc. | 0000916540 | 2070 Fats & Oils | 1817 across 1 older file | 0 | 25 |
| RR-C02 | RR-02 | Marzetti Co | 0000057515 | 2030 Canned, Frozen & Preservd Fruit, Veg & Food Specialties | 1021 across 1 older file | 0 | 19 |
| RR-C03 | RR-03 | FuelCell Energy Inc | 0000886128 | 3620 Electrical Industrial Apparatus | 1666 across 1 older file | 0 | 25 |
| RR-C04 | RR-04 | Advanced Micro Devices Inc | 0000002488 | 3674 Semiconductors & Related Devices | 3351 across 2 older files | 0 | 24 |

Checked 2026-12-13 against `data.sec.gov` submissions JSON. Packed forms are 10-K, 10-Q, their amendments, DEF 14A, and NT 10-K or NT 10-Q whose file date is inside the matched window and whose period is not after the cutoff. FuelCell DEF 14A `0001104659-21-025808` (filed 2021-02-19, period 2021-04-08) is omitted because the period is after 2021-03-01. Bunge Ltd (`0001144519`, SIC 2070) and Bloom Energy (`0001664703`, SIC 3620) were rejected because their submissions contain Item 4.02.

## Verification notes and caveats
- Token counts: every primary doc in range fetched, HTML and iXBRL header stripped, chars/4. Range is about 1.0M to 1.9M tokens per company. To hit the 2M to 6M target, add 8-K EX-99 exhibits (earnings releases, shareholder letters) and 10-K exhibits, or extend start dates a year.
- ADM: 4.02 restates FY2023 and Q1 and Q2 2024 too, but those were filed after the cutoff. Score only FY2021 and FY2022 plus 2022 and 2023 quarters. Restated Nutrition op profit equals originally reported plus the pricing adjustment (computed: 632, 668, 427 for 2021 to 2023).
- KHC: a separate Item 4.02 8-K from 2017-11-06 sits inside the corpus. Its topic has not been read yet. Keep it as context, not as a target.
- PLUG: the 2021-02-25 shareholder letter 8-K is in the corpus and was later declared non-reliant. That is intended, because it is the misstated artifact.
- SPWR: use legacy CIK 0000867773. The live SPWR ticker now maps to CIK 0001838987 (a different registrant). The second 4.02 (2024-04-23) is post-cutoff and excluded.
- Signals marked as leads are hypotheses for the benchmark writeup, not verified quotations. Do not publish them as fact until the cited filing text is quoted.

## Dropped
- SMCI: No 4.02 for the 2024 matter in submissions JSON. A 2018-11-15 4.02 exists (0001628280-18-014419) but earliest disclosure traces to NT 10-K 2017-08-29 and pre-2017 history sits in an older submissions file; not locked in time. Candidate RR-05 if needed.
- M: No 8-K with Item 4.02 in submissions JSON (recent block back to 2016-05).
- CC: No 8-K with Item 4.02 in submissions JSON.
- CHPT: 2021-05-05 4.02 is the SPAC warrant reclassification wave; mechanical, no cross-filing fraud signal.
- UAA/PTON/HTZ: No Item 4.02 in submissions JSON recent block.
- KHC 2017: 2017-11-06 4.02 not used as a target; kept in RR-02 corpus as context.
