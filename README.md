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
| `subq.py` | Streaming client for `subq-savant-1.4` |
| `harness.py` | Writes packs, prompts, and scores. It does not call the model |

The client sends `reasoning_effort` high, `max_tokens` 64000, and a 1800s deadline. HTTP 429 waits with exponential backoff. In-flight prompts share a 5,000,000 input-token budget. A later central run can pass saved responses into the harness. This tree does not call the API.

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

Detection precision, pair precision, and false-positive rate are null when a run has no controls. The four controls make those rates defined for a scored run. This tree does not score a live model, so the page still shows the sample fixture. Those cells are not a precision claim.

Quotes must be verbatim substrings of an allowed filing. An empty quote is a null, including a quote that exists only in a post-cutoff document or only in a URL. Declared-source, any-source, and null counts add up to the quote count.

Rates use a 95% Clopper-Pearson interval. The trial count is the denominator of that rate (companies, pairs, or quotes), not companies times runs. F1 is a point estimate and has no exact binomial interval. McNemar is the two-sided exact test on discordant case-run pairs.

When filing text is present, the recorded hash is SHA-256 of the UTF-8 text and the token count is tiktoken `cl100k_base`. The locked manifest has no bodies. Those rows are hashed as canonical metadata and the token count is `stripped_chars // 4`, labeled `manifest_chars_div_4`. The prompt token count, which is what the budget uses, is always `cl100k_base` of the text actually sent.

The page shows one palimpsest of the layout fixture until a live n=3 scorecard replaces `web/src/data/benchmark.json`. Fixture numbers carry the tag `[sample fixture]`. Inserted wording is underlined 2px in dark amber (`--ins-underline`). Deleted wording is struck through. Company pages for RR-01 through RR-04 show the locked CIKs, cutoffs, accessions, and scoring pairs. They do not invent a footnote diff.

The fair arm chunks on item, note, and footnote headings, scores them with BM25, then reranks. The published reranker is `BAAI/bge-reranker-base`. Local runs and tests use the overlap reranker so they do not download weights. The retrieval query is the task question. It does not include the oracle line items.

## Reproduce

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m restatement_radar --arm full --runs 3 --output benchmark/cached
python -m restatement_radar --arm fair_rag --runs 3 --output benchmark/cached --reranker overlap
```

```bash
cd web
npm ci
npm test
npx next build
cd ..
node --test deploy/worker.test.mjs
```

`deploy/build-worker.sh` copies the static export and the scorecard into `deploy/dist`. The published Worker is [restatement-radar.exos.workers.dev](https://restatement-radar.exos.workers.dev). `POST /api/analyze` returns the stored fixture and sets `model_invoked` to false.

To score saved responses later, pass `--responses` with an object of `{case_id: {raw: "..."}}`. The harness still will not open a network connection unless you call `SubQClient` yourself.
