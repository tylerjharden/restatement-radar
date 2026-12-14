# Restatement Radar

Full-filing SEC restatement benchmark. You compare a long-context read of the pre-cutoff corpus with a section-level retrieval baseline on the same question.

Personal project. `tylerjharden.dev` / `@tylerjharden`.

## Architecture

`src/restatement_radar/` holds the benchmark. `web/` is a static Next.js view. `deploy/` is a Cloudflare Worker that serves that view and answers `POST /api/analyze` from the stored scorecard.

| Piece | Role |
| --- | --- |
| `manifest.py` | Loads the locked EDGAR manifest, including `is_control` companies |
| `packer.py` | Builds the pre-cutoff context and sets `leakage_check` |
| `rag_baseline.py` | Chunks on item and footnote boundaries, ranks with BM25, reranks |
| `scorer.py` | Detection, pair scores, quote court, Clopper-Pearson intervals, McNemar |
| `subq.py` | Streaming client for the SubQ chat endpoint, default `subq-savant-1.4` |
| `corpus.py` | Fetches and strips the primary documents the manifest names, checked against `benchmark/corpus-index.json` |
| `live.py` | Live n=3 runner: probe, pack, run, report |
| `harness.py` | Writes packs, prompts, and scores. It does not call the model |

The client sends `reasoning_effort` high, `max_tokens` 64000, and a 1800s deadline. HTTP 429 waits with exponential backoff. In-flight prompts share a 5,000,000 input-token budget. The request asks for `stream_options.include_usage`, so each call records the server's token usage. Only `live.py` calls the API.

## Methodology

The locked manifest is `benchmark/datasets/restatement-radar-dataset.json`. Four companies are targets. Four more are no-restatement controls, matched on SIC and corpus window, with zero Item 4.02 in their submissions JSON.

| Case | Company | CIK | Cutoff |
| --- | --- | --- | --- |
| RR-01 | Archer-Daniels-Midland | 0000007084 | 2024-01-21 |
| RR-02 | Kraft Heinz | 0001637459 | 2019-02-20 |
| RR-03 | Plug Power | 0001093691 | 2021-03-01 |
| RR-04 | SunPower, legacy registrant | 0000867773 | 2023-10-23 |
| RR-C01 | Darling Ingredients | 0000916540 | 2024-01-21 |
| RR-C02 | Marzetti | 0000057515 | 2019-02-20 |
| RR-C03 | FuelCell Energy | 0000886128 | 2021-03-01 |
| RR-C04 | Advanced Micro Devices | 0000002488 | 2023-10-23 |

RR-C01 through RR-C04 are controls for RR-01 through RR-04. Each control uses the target's SIC and the target's corpus window. A control has no Item 4.02 filing and no scoring pairs. One FuelCell proxy, accession `0001104659-21-025808`, has a period after the cutoff and is left out of the pack.

RR-04 uses the legacy registrant. The loader rejects the CIK that now trades under the same ticker.

The cutoff is the day before the earliest public disclosure, and it is inclusive. A filing enters context when its file date is inside the corpus window, its period is not after the cutoff, and it is not the target Item 4.02. Forms that end in `/A` and are filed after the cutoff are amendments and stay out. `DEF 14A` stays, because that form is a proxy, not an amendment. Pre-cutoff amendments that the manifest lists stay in.

ADM scoring pairs are FY2021 and FY2022 only. Later periods in the Item 4.02 are after the cutoff and are not targets. Kraft Heinz has an earlier Item 4.02 on 2017-11-06, accession `0001193125-17-334467`. That accession is context if a filing record includes it. It is not a scoring target.

Pair recall is matched `(period, line item)` pairs divided by the oracle pairs. Pair precision is matched pairs divided by the unique pairs a response flags. A control (`is_control: true`) has no Item 4.02 and no scoring pairs. Flagged pairs on a control count in the precision denominator and never match. A response that calls a control a restatement is a false positive.

Detection precision, pair precision, and false-positive rate are null when a run has no controls. The four controls make those rates defined for a scored run.

Quotes must be verbatim substrings of an allowed filing. An empty quote is a null, including a quote that exists only in a post-cutoff document or only in a URL. Declared-source, any-source, and null counts add up to the quote count.

Rates use a 95% Clopper-Pearson interval. The trial count is the denominator of that rate (companies, pairs, or quotes), not companies times runs. F1 is a point estimate and has no exact binomial interval. McNemar is the two-sided exact test on discordant case-run pairs.

When filing text is present, the recorded hash is SHA-256 of the UTF-8 text and the token count is tiktoken `cl100k_base`. The locked manifest has no bodies. Those rows are hashed as canonical metadata and the token count is `stripped_chars // 4`, labeled `manifest_chars_div_4`. The prompt token count, which is what the budget uses, is always `cl100k_base` of the text actually sent.

The head-to-head ledger reads `web/src/data/benchmark.json`, which now holds the live n=3 scorecard. The palimpsest is still one layout fixture. Inserted wording is underlined 2px in dark amber (`--ins-underline`). Deleted wording is struck through. Company pages for RR-01 through RR-04 show the locked CIKs, cutoffs, accessions, and scoring pairs. They do not invent a footnote diff.

The fair arm chunks on item, note, and footnote headings, scores them with BM25, then reranks. The published reranker is `BAAI/bge-reranker-base`. Local runs and tests use the overlap reranker so they do not download weights. The retrieval query is the task question. It does not include the oracle line items.

## Live run

`subq-savant-latest`, 8 cases, 2 arms, 3 runs: 48 calls, run 2026-12-13 ET. Every call finished on its first attempt. Answers are in `benchmark/cached/raw/<arm>/run-<n>/<case>.json`, scores in `benchmark/cached/summary.json`, and per-call tokens, latency, and retries in `benchmark/cached/run-metrics.json`. Prompts are not committed (a full-context prompt is up to 7.5 MB). Each answer records the SHA-256 of its prompt, and `python -m restatement_radar.live pack` rebuilds them byte for byte from the corpus.

Intervals are Wilson 95%. Pooling over runs treats the 3 runs as independent trials, and they are not: the same prompt goes in each time, and the server served 19,569,024 of the full arm's prompt tokens from its cache. Per-run rates with Clopper-Pearson and Wilson intervals are in `summary.json`.

| Metric, pooled over 3 runs | Full context | Fair RAG |
| --- | --- | --- |
| Detection recall (targets) | 9/12 = 75.0% [46.8, 91.1] | 6/12 = 50.0% [25.4, 74.6] |
| Detection precision | 9/10 = 90.0% [59.6, 98.2] | 6/6 = 100.0% [61.0, 100.0] |
| Control false-positive rate | 1/12 = 8.3% [1.5, 35.4] | 0/12 = 0.0% [0.0, 24.2] |
| Pair recall | 3/66 = 4.5% [1.6, 12.5] | 7/66 = 10.6% [5.2, 20.3] |
| Pair precision | 3/74 = 4.1% [1.4, 11.3] | 7/27 = 25.9% [13.2, 44.7] |
| Verbatim quotes (declared source) | 19/28 = 67.9% [49.3, 82.1] | 21/23 = 91.3% [73.2, 97.6] |
| Median latency | 50.2s | 44.3s |
| Prompt tokens (server count) | 29,683,482 | 2,066,262 |
| Completion tokens | 98,544 | 141,694 |
| Retries | 0 | 0 |

McNemar on detection correctness, 24 paired case-runs: full right and fair wrong 3, fair right and full wrong 1, exact two-sided p = 5/8 (0.625). The difference is not significant.

Read the numbers with these limits:

- Detection counts any `restatement: true` on a target as a hit. It does not check the mechanism. Category match is 0 in every run of both arms. Several hits name a different issue: the Kraft Heinz answers point to the 2017 cash-flow classification error, which is the earlier Item 4.02 kept in context, not the 2019 target.
- Neither arm flagged Archer-Daniels-Midland in any run.
- The full arm called control RR-C01 a restatement once (run 3).
- Pair hits match line items, not mechanisms. The full arm's three hits are `Q1 2023, total cost of revenues` for SunPower, once per run. The fair arm's RR-03 hits come through the oracle's `Gross profit` alternative, from answers about sale-leaseback accounting.
- The page's ledger shows these numbers. Its word diffs are still the layout fixture.

## Scoring rules for pairs

The prompt states the output format: a period is `FY2021`, `Q3 2020`, or `Q1-Q3 2018`, and a line item is named as the filing names it, with the segment when one applies. The example in the prompt is a made-up `Widget segment revenue`, so no oracle item appears in it.

Before any live call, the scorer was checked for whether an answer in that format could score at all. Exact string match could not: `Intersegment sales, Nutrition` would miss `Nutrition intersegment sales`. The scorer now does this:

- Periods are put in one form, so `fiscal year 2021`, `year ended December 31, 2021`, and `FY2021` agree, and `Q3 2018` never equals `Q1-Q3 2018`.
- Line items ignore order, case, plurals, and filler words, including `segment`. `cost of goods sold`, `cost of sales`, and `cost of revenue` read as one item, as do `sales` and `revenue`, and `income` and `profit`.
- Every oracle word must appear in the answer's item, and the oracle words must be at least half of the answer's words. A list of every account matches nothing, and `operating margin` does not match `operating profit`.
- An item written `a / b` or `a vs b` has alternatives on either side, and one matching pair is enough.
- Pair recall counts oracle pairs hit. Pair precision counts flagged pairs that hit an oracle pair.
- `account_exact_match` now means every oracle line item is covered by some answered account under the same rule.

`tests/test_feasibility.py` runs a hand-written ideal answer for every case through the real scorer (22 of 22 pairs, no control false positives) and a set of plausible wrong answers that share words or periods with the oracle (none score). Category stays an exact label match. Labels are free text and the prompt gives no vocabulary, so category match is reported, not used as a verdict.

## Corpus

The manifest names 185 primary documents and carries no text. `python -m restatement_radar.corpus --out DIR` downloads them from EDGAR (set `SEC_USER_AGENT` to a string with a contact email) and strips the markup. Block tags become line breaks, so the retrieval arm can split on item and note headings. `benchmark/corpus-index.json` holds the SHA-256 and length of every stripped text, and the loader refuses a text whose hash differs. Stripped lengths fall within 2.5% of the manifest's `stripped_chars` except for two rows whose manifest counts look truncated: `0001637459-15-000021` (manifest 19,795, stripped 234,342) and `0001193125-22-081019` (manifest 148,612, stripped 305,962). With text present, the leakage checks excluded no filing.

## Reproduce

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m restatement_radar --arm full --runs 3 --output benchmark/cached
python -m restatement_radar --arm fair_rag --runs 3 --output benchmark/cached --reranker overlap
```

Live run, which needs `SUBQ_API_KEY`:

```bash
export SEC_USER_AGENT="Your Name you@example.com"
python -m restatement_radar.corpus --out /tmp/rr-corpus
python -m restatement_radar.live probe
python -m restatement_radar.live pack --corpus /tmp/rr-corpus --work /tmp/rr-work
python -m restatement_radar.live run --corpus /tmp/rr-corpus --work /tmp/rr-work
python -m restatement_radar.live report --corpus /tmp/rr-corpus --work /tmp/rr-work --scorecard web/src/data/benchmark.json
```

```bash
cd web
npm ci
npm test
npx next build
cd ..
node --test deploy/worker.test.mjs
```

`deploy/build-worker.sh` copies the static export and the scorecard into `deploy/dist`. The published Worker is [restatement-radar.exos.workers.dev](https://restatement-radar.exos.workers.dev). `POST /api/analyze` returns the stored scorecard and sets `model_invoked` to false.

To score saved responses with the harness, pass `--responses` with an object of `{case_id: {raw: "..."}}`. The harness does not open a network connection.
