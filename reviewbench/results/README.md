# ReviewBench results

Each judged run is recorded as `reviewbench-YYYY-MM-DD.json` with its engine package, connection, judge model, case count, failed cases and headline metrics.

## reviewbench-2026-12-06.json

- **Evidence:** live engine run with the released package, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Inputs:** ReviewBench `86b8fd643e7bbcf41d1cdddd54cc450a420075d1`, test set, 25 PRs from 25 repositories, 342 golden true positives.
- **Engine:** `mortis-engine==0.1.12` from PyPI through `uvx --isolated`; connection `opencode-go`, model `muse-spark-1.3-contributor`; flags in `harness/protocol.json` (effort high, no file limit, concurrency 4); 2 PRs at a time.
- **Harness:** base revision `e711dc5` with the new `reviewbench/` suite as uncommitted working-tree changes.
- **Judge:** `anthropic/claude-sonnet-5` for matcher and classifier, the leaderboard judge model, with `compat.forceAdaptiveThinking` in pi `models.json`. One judge pass.
- **Run:** 25 of 25 reports, 780 provider requests, 30.2M tokens, no unknown consumption. 20 PRs exited 0. 5 exited 2: CrabTrap, konturio, pika and emdash because of uncertain candidates; PROTRIDER because 2 files failed with `invalid_result`. `AA-Factory_aafactory-prototype_17` was skipped because it only adds a test file. No reruns.

| Metric | Macro | Micro |
| --- | ---: | ---: |
| Grounded precision | 71.4% | 80.3% |
| Grounded recall | 16.1% | 18.1% |
| Grounded F1 | 26.2% | 29.6% |
| Grounded F1, high severity (leaderboard ranking metric) | 13.6% | 24.4% |
| Augmented precision | 82.6% | 86.0% |
| Augmented recall | 24.9% | 36.2% |

Outcomes of the 179 findings: 57 matched golden TPs, 14 matched golden FPs, 97 unmatched findings that the judge classified as valid (novel TPs), 11 unmatched findings classified as invalid.

Limits: one engine run and one judge pass on the 25-PR sample. Leaderboard rows use 219 PRs, three rounds and the PR title and body, which Mortis did not receive. The low grounded recall comes mostly from few published findings per PR. Novel TPs count only in augmented metrics, and augmented recall uses an agent-dependent denominator, so it does not rank agents.

## Recall experiment arms on `mortis-engine==0.1.14` (2026-12-06)

One file per judged run: `reviewbench-2026-12-06-<set>-0.1.14-<arm>.json`. Each file holds the arm configuration, the per-PR runs, the totals and the full judge output.

- **Evidence:** live engine runs with the released package, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** which setting raises grounded recall and keeps precision? The arms and the acceptance rule are in `harness/protocol.json`: the dev grounded-recall gain must exceed the difference between two baseline runs, and micro grounded precision must stay at or above 70%.
- **Inputs:** the same 25-PR test set, split into a frozen dev set (12 PRs, 126 golden true positives) and a holdout set (13 PRs, 216 golden true positives).
- **Engine:** `mortis-engine==0.1.14` from PyPI through `uvx --isolated`; connection `opencode-go`, model `muse-spark-1.3-contributor`; the protocol flags. Arm settings are applied in memory by `harness/mortis_with.py`; the engine files stay unchanged.
- **Judge:** `anthropic/claude-sonnet-5`, one judge pass per run.
- **Harness:** revision `61a8b26`. The `working_tree_changes` flag in the files is true only because the result files were not committed yet when `score` ran.

### Dev set, 12 PRs (micro metrics)

| Arm | Findings | Grounded precision | Grounded recall | Golden TPs found | Grounded F1 | Augmented recall | Tokens | Decision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `baseline` run a | 19 | 66.7% | 11.9% | 15 | 20.2% | 12.6% | 2.81M | reference |
| `baseline` run b | 26 | 75.0% | 14.3% | 18 | 24.0% | 16.3% | 3.42M | reference |
| `broad` | 34 | 76.2% | 15.9% | 20 | 26.3% | 22.1% | 3.43M | inside baseline variation |
| `second-pass` | 40 | 72.4% | 19.0% | 24 | 30.2% | 23.9% | 6.40M | passes |
| `pr-text` | 24 | 65.0% | 10.3% | 13 | 17.8% | 12.4% | 3.80M | fails |
| `tests` | 27 | 70.8% | 15.9% | 20 | 25.9% | 17.8% | 2.74M | inside baseline variation |
| `combo` (`broad` + `second-pass` + `tests`) | 56 | 83.9% | 23.0% | 29 | 36.1% | 34.9% | 11.51M | passes, best |
| `wide` (prompt variant W) | 55 | 58.8% | 17.5% | 22 | 26.9% | 28.8% | 5.45M | fails: precision below 70% |

The two baseline runs differ by 3 golden true positives. That is the noise level of one run.

### Holdout set, 13 PRs (micro metrics)

| Arm | Findings | Grounded precision | Grounded recall | Golden TPs found | Grounded F1 | Augmented recall | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | 163 | 81.6% | 19.0% | 41 | 30.8% | 43.9% | 26.22M |
| `second-pass` | 154 | 86.8% | 23.6% | 51 | 37.1% | 45.7% | 28.15M known, 5 requests unknown |

`second-pass` is confirmed on the holdout: 10 more golden true positives and higher precision. `combo` has no holdout run yet.

### Limits and deviations

- One engine run and one judge pass per arm. High-severity F1 is too noisy on 12 or 13 PRs to rank arms.
- The protocol says that only the selected arm runs on holdout. `combo` was the dev winner, but `second-pass` ran on holdout because it costs less. The `combo` holdout run is still open.
- The holdout `second-pass` run stopped twice when the provider quota ran out, and it resumed later. Finished PRs were kept.
- **Deviation from the rerun rule:** 4 holdout PRs (PROTRIDER, LANdalf, agents-config, Mcp-Docker) first failed in 1 to 2 seconds with `provider_error` on every file when the quota was empty. They were run again. The rule allows a rerun only for a failure before any provider request, and these PRs had sent refused requests. Without these 4 PRs, the result is 36 against 30 golden true positives.
- In the holdout `second-pass` run, `emdash` reviewed only 96 of 314 files because of `usage_unknown` and `provider_http_503` errors. It was not run again. Both arms find 0 of its 6 golden true positives. `Codebase-Conversion` ended with 16 stage errors when the quota ran out, and `pika` lost the second pass on 7 files. The token total of this run is therefore a lower bound.
- In the `combo` dev run, `ForgeMap` lost its second pass to provider 503 errors and published 0 findings; one request has unknown consumption.

## Screen set arms on `mortis-engine==0.1.16` (2026-12-07)

One file per judged run: `reviewbench-2026-12-07-screen-0.1.16-<arm>.json`.

- **Evidence:** live engine runs with the released package, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** does a cheaper arm than `--second-pass` raise recall on the `screen` set? The arms `hunks` (prompt variant H) and `gs-scope` were added to `harness/protocol.json` before they ran.
- **Inputs:** the frozen 15-PR `screen` subset of `harness/screen_manifest.json`, 144 golden true positives, 57 of them in the core categories (correctness, reliability, security, performance).
- **Engine:** `mortis-engine==0.1.16` from PyPI (`run --package mortis-engine==0.1.16`); connection `opencode-go`, model `muse-spark-1.3-contributor`; the protocol flags.
- **Judge:** `opencode-go/muse-spark-1.3-contributor`, one judge pass per run. **This is not the protocol judge (Claude Sonnet 5)**, so these results are comparable only with each other, not with the dev and holdout tables above.
- **Harness:** revision `b4e38a5` with the `hunks` and `gs-scope` arms and the `compare` core recall as uncommitted working-tree changes.

| Arm | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` run a | 16 | 92.9% | 11.8% | 17 | 11/57 | 1.34M |
| `baseline` run b | 15 | 100.0% | 13.2% | 19 | 16/57 | 1.38M |
| `second-pass` | 19 | 93.3% | 11.8% | 17 | 11/57 | 3.05M |
| `hunks` run a | 20 | 93.3% | 12.5% | 18 | 16/57 | 1.99M |
| `hunks` run b | 19 | 93.3% | 11.1% | 16 | 10/57 | 2.20M |

- **Result:** no arm is outside the baseline variation. The two baseline runs differ by 2 golden TPs overall and by 5 core golden TPs. `hunks` publishes about 25% more findings for about 55% more tokens, but these findings do not match more golden TPs. `hunks` fails.
- **Calibration:** `second-pass` passed on dev and holdout, but shows no gain on `screen`. The screen set does not reproduce the dev and holdout ranking, so it is not yet a valid pre-check. Possible causes: the different judge, small PRs (about 5 units each), and per-PR swings of up to 4 golden TPs between runs of the same arm (`blamechris_chroxy_2266`).
- **`gs-scope`:** run only on `fernando-msa_bacula-log-archiver_1`, 80k tokens, not judged because it published 0 findings. Discovery nominated 3 defects in `bacula-log-archiver.gs` that match golden TPs (HTML injection, file name collisions, unbounded `getThreads()`). Assessment rejected all 3 on attribution: the lines are unchanged context, so the defects are pre-existing. 8 of the 13 golden TPs of this PR have scope `pre-existing`. There is no results file for this arm.
- **Limits:** one judge pass per run. The first judge attempts failed because the judge key was missing from the environment; the engine reports were not changed, and only the judge ran again.

## Dev set recall arms on `mortis-engine==0.1.16` (2026-12-07 to 2026-12-08)

One file per judged run: `reviewbench-2026-12-08-dev-0.1.16-<arm>-<run>.json`. Runs a and b are two independent runs of the same arm.

- **Evidence:** live engine runs with the released package, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** which arm raises recall with no second discovery pass, and keeps micro grounded precision at or above 70%? All arms are in `harness/protocol.json`.
  - `refute` (prompt variant R): assessment prompt that tries to refute each candidate.
  - `lenses` (L): extra discovery batches with category lenses.
  - `graph`: the engine `--graph` flag (one-hop relative-import context).
  - `scope` (S): removes the discovery and policy limits on style, low-severity and optional findings; pure personal preferences stay excluded.
  - `broad`: `review_sensitivity: broad`.
  - `light` (F): discovery returns only location, claim, defect class and confidence; assessment writes cause, trigger, consequence and evidence.
  - `light-refute` (F+R): `light` with the `refute` assessment.
  - `split` (D): units and batches capped at 24 KiB, with the full head file (up to 64 KiB) as context for split units.
- **Inputs:** the frozen dev set, 12 PRs, 126 golden true positives, 74 of them in the core categories (correctness, reliability, security, performance).
- **Engine:** `mortis-engine==0.1.16` from PyPI; connection `opencode-go`, model `muse-spark-1.3-contributor`; the protocol flags (`--effort high`, `--max-files 0`, `--concurrency 4`). Arm settings are applied in memory by `harness/mortis_with.py`; the engine files stay unchanged.
- **Judge:** `opencode-go/muse-spark-1.3-contributor`, one judge pass per run. **This is not the protocol judge (Claude Sonnet 5)**, so these results are comparable only with each other, not with the 0.1.14 tables above.
- **Harness:** the `refute`, `lenses` and `graph` runs used revision `e627a6b`. The `scope-broad` runs used `525d3c5` with the arm as an uncommitted change, committed unchanged in `e554e8f`. The `scope`, `broad`, `light`, `light-refute` and `split` runs used `e627a6b` with the variants as uncommitted changes, committed unchanged in `525d3c5`. The files were scored at `e554e8f`.

| Arm | Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Known tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline` | a | 27 | 78.3% | 15.9% | 20 | 18/74 | 3.03M |
| `baseline` | b | 23 | 89.5% | 15.9% | 20 | 16/74 | 2.79M |
| `refute` | a | 30 | 81.8% | 15.1% | 19 | 15/74 | 2.62M |
| `refute` | b | 36 | 80.0% | 17.5% | 22 | 18/74 | 3.35M |
| `lenses` | a | 30 | 87.5% | 18.3% | 23 | 21/74 | 4.64M |
| `lenses` | b | 36 | 78.6% | 18.3% | 23 | 20/74 | 5.73M |
| `graph` | a | 31 | 74.1% | 19.0% | 24 | 19/74 | 2.90M |
| `graph` | b | 30 | 83.3% | 18.3% | 23 | 20/74 | 2.74M |
| **`scope`** | a | 61 | 75.8% | 23.8% | 30 | 19/74 | 3.69M |
| **`scope`** | b | 65 | 80.6% | 23.8% | 30 | 22/74 | 5.36M |
| `broad` | a | 36 | 78.6% | 20.6% | 26 | 23/74 | 3.39M |
| `broad` | b | 33 | 79.2% | 18.3% | 23 | 20/74 | 3.20M |
| `light` | a | 36 | 76.9% | 15.9% | 20 | 16/74 | 5.52M |
| `light` | b | 41 | 75.0% | 17.5% | 22 | 17/74 | 4.93M |
| `light-refute` | a | 41 | 81.2% | 20.6% | 26 | 23/74 | 4.34M |
| `light-refute` | b | 47 | 74.1% | 15.9% | 20 | 16/74 | 4.27M |
| `split` | a | 33 | 78.3% | 15.1% | 19 | 17/74 | 5.03M |
| `split` | b | 39 | 76.7% | 22.2% | 28 | 22/74 | 6.22M |
| `scope-broad` | a | 82 | 79.5% | 30.2% | 38 | 26/74 | 7.30M |
| `scope-broad` | b | 69 | 68.8% | 23.8% | 30 | 18/74 | 6.62M |

- **Result:** only `scope` is outside the run-to-run variation. It finds 30 golden TPs in both runs against 20 for the baseline, and precision stays at 76–81%. Most of the added TPs are low-severity, testing and maintainability issues; core recall changes little.
- `broad` adds 3–6 golden TPs, mostly core, at about the baseline cost. This is near the noise level.
- `graph` adds 3–4 golden TPs, but the graph enriched only 4 of 12 PRs, and on those 4 PRs it matches the baseline. The gain is on PRs where the requests are the same as the baseline requests, so it is noise.
- `refute`, `lenses`, `light`, `light-refute` and `split` show no gain outside the noise, and all except `refute` cost 1.5–2 times the baseline tokens. The two runs of `split` and of `light-refute` differ by 9 and 6 golden TPs.
- `scope-broad` (`scope` + `broad`, added after the first results) finds 38 and 30 golden TPs. Run b has the same recall as `scope` with precision below 70%, and run a is the best single run (79.5% precision, 26/74 core). The two runs differ by 8 golden TPs, so the gain over `scope` is not proven. It costs about 1.5 times the `scope` tokens and 2.3 times the baseline tokens.
- **Noise:** per-PR counts of the same arm change by up to 4 golden TPs between runs. Two runs per arm are not sufficient to rank arms with gains below about 5 golden TPs.
- **Limits:** one judge pass per run. `baseline` run a lost 10 files of `fastimage` to timeouts in one large batch; `lenses` run a and `split` run a lost 3 files each. Reports with status `partial` (exit code 2) are counted as they are. Some runs have 1 request with unknown consumption, so their token totals are lower bounds. A third `baseline` run (`dev-0.1.16-baseline-c`) was stopped after 2 PRs and is not recorded. `scope-broad` run a lost 1 file.

## Dev set, Engine branch with the low-severity scope (2026-12-08)

One file per judged run: `reviewbench-2026-12-08-dev-dd26d2d-default-<run>.json`. Run c was added after run b fell under 70% precision.

- **Evidence:** live engine runs with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** does the Engine change that adopts the `scope` result keep the gain without in-memory patches?
- **Engine:** wheel built from `mortis-engine` commit `dd26d2d` on branch `feat/review-low-severity-scope` (`run --package .local/reviewbench/wheels/dd26d2d/mortis_engine-0.1.16-py3-none-any.whl`; the files record its sha256). The branch is `0.1.16` plus unreleased code-graph fixes, which the protocol flags do not use, plus the change: discovery and assessment admit low-severity style, formatting, naming, readability, maintainability, test, documentation and accessibility issues; speculation stays excluded. **This text is wider than prompt variant S**: it no longer excludes pure personal preferences, and it drops the "a careful reviewer would ask the author to fix" qualifier. Arm `baseline` (no in-memory patches); connection `opencode-go`, model `muse-spark-1.3-contributor`; the protocol flags.
- **Inputs and judge:** the same dev set and the same muse judge as the 0.1.16 dev section above, so the runs are comparable with it.
- **Harness:** revision `c3e50b9`.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| a | 72 | 78.4% | 25.4% | 32 | 20/74 | 6.83M |
| b | 76 | 68.6% | 23.8% | 30 | 19/74 | 5.95M |
| c | 62 | 73.3% | 23.0% | 29 | 17/74 | 5.97M |

- **Result:** the recall gain holds: 32, 30 and 29 golden TPs against 20 and 20 for the 0.1.16 baseline, and against 30 and 30 for `scope`. Run b is under the 70% precision rule; runs a and c pass. Pooled over the three runs, grounded precision is 73.5% (75 matched TPs, 27 matched FPs), against 78.1% for `scope` and 83.3% for the baseline. Tokens are about 2.1 times the baseline, more than `scope` (3.7–5.4M).
- **Precision check:** grounded precision counts only findings that match a golden entry (matched TP / (matched TP + matched FP)); findings that match no golden entry count neither way. The matched FPs of run b are not formatting nitpicks: they are review comments that the dataset labels false positives (for example a TOCTOU race, missing error handling, missing negative tests, Google Fonts loaded by `@import`), and most of them also appear in run a. Run b differs from run a by 5 fewer matched TPs and 3 more matched FPs, which is within run-to-run variation.
- **Limits:** one judge pass per run. Run b lost 3 files and has 1 request with unknown consumption; run c lost 1 file. Holdout runs for `0.1.16` and for this wheel were started and then stopped by request after 4 and 2 of 13 PRs; they are not recorded.

## Dev set, second pass on units with a candidate (2026-12-10)

One file per judged run: `reviewbench-2026-12-10-dev-11526bf-second-pass-candidates-<run>.json`.

- **Evidence:** live engine runs with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** does `--second-pass=candidates` raise grounded recall on dev above the three `dev-dd26d2d-default` runs, with grounded precision in their range?
- **Rule, set before the runs:** two runs; each must find more golden TPs than the best baseline run (32) and keep grounded precision at or above the baseline range (68.6%–78.4%) and the protocol's 70%.
- **Engine:** wheel built from `mortis-engine` commit `11526bf` (`0.1.17` plus one change that affects only `review_sensitivity = "low_noise"`), arm `second-pass-candidates`, the protocol flags. The baseline wheel is `dd26d2d`; the commits between the two change no prompt, but `0.1.17` keeps the repair request after the last source round, which can lower the count of failed files.
- **Inputs and judge:** the same dev set and the same muse judge as the section above.
- **Harness:** revision `ff32893` with uncommitted changes that add the arms `assess-cache` and `second-pass-candidates-cache`; these runs do not use them.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| a | 104 | 81.0% | 31.7% | 40 | 24/74 | 11.93M |
| b | 99 | 75.6% | 28.6% | 36 | 26/74 | 11.95M |

- **Result:** the arm passes the rule. It finds 40 and 36 golden TPs against 32, 30 and 29, and precision stays in or above the baseline range. High-severity grounded F1 is 55.6 and 37.5 against 37.5 for every baseline run.
- **Cost:** about two times the baseline tokens. In run a, the second discovery pass used 2.00M tokens and added 59 candidates (164 in total against about 100). Assessment used 7.45M tokens (62%) in 230 requests with no cache reads, so most of the added cost is assessment.
- **Misses:** golden TPs in a file that has another candidate or finding (`published_nearby_other_issue` plus `same_file_other_issue`) go from 77 in baseline run a to 57 and 62. Golden TPs next to a rejected or uncertain candidate go from 3 to 13 and 15, so assessment now rejects more of what discovery finds.
- **Limits:** one judge pass per run. The provider credits of the first key ended during run a. The 9 PRs that had completed stay as they are (in one of them only the summary request failed). The 3 PRs whose first request was rejected (`mheuss_chronicle_14`, `sdsykes_fastimage_165`, `superyyrrzz_ForgeMap_106`) ran again with a second key through the connection `opencode-go-2`, the same provider and model; this is the infrastructure rerun that the protocol permits. The first attempt at run b failed on every request for the same reason and ran again in full. The failed outputs are kept under `.local/reviewbench/quarantine/2026-12-10-credit-failure/`. Run a has 3 requests with unknown consumption, so its token total is a lower bound, and 13 second-pass units of run a failed with provider errors (`503` or unknown usage). Each run lost 1 file. No holdout run exists for this arm on this wheel.

### Smoke test of the `assess-cache` arm (2026-12-10, not scored)

- **Question:** does the provider cache match when the assessment message puts the diff and sources before the candidate, and all candidates of one file share a provider session (variant C)?
- **Run:** `smoke-11526bf-assess-cache`, one PR (`ardevd_jadx-collaboration_3`), wheel `11526bf`, connection `opencode-go-2`. No judge pass.
- **Result:** no. The 7 assessment requests had 107,845 input tokens and 226 cache-read tokens. The 4 later candidates of one file had 0, 0, 0 and 113 cache-read tokens. Discovery follow-up rounds in the same run had 98% to 99% of their input from the cache, so the provider cache works for a conversation that grows, not for this layout.
- **Probable cause, not verified:** the output schema lists the earlier findings of the file, so it is different for each candidate, and the provider seems to place it before the message.
- **Other fact from run a of the section above:** the first candidate of a file uses 21.8K assessment input tokens on average, and each later candidate of the same file uses 42K to 48K (113 of the 164 candidates). A cost change must lower the count of requests for one file, for example one assessment request for all candidates of a file.
- **Decision:** the arms `assess-cache` and `second-pass-candidates-cache` stay in the protocol as a recorded negative result. Do not run them on dev.

## Dev set, each earlier assessment supplied once (2026-12-10)

One file per judged run: `reviewbench-2026-12-10-dev-79a0a89-single-history-<run>.json`.

- **Evidence:** live engine runs with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** does the assessment history policy `single-history/v1` lower the assessment tokens with no loss of quality against the two `dev-11526bf-second-pass-candidates` runs?
- **Rule, set before the runs:** two runs; fewer tokens, and each run finds no fewer than 36 to 40 golden TPs with grounded precision in the range of those runs (75.6%–81.0%).
- **Engine:** wheel built from `mortis-engine` commit `79a0a89` (branch `feat/grouped-assessment`), arm `second-pass-candidates`, the protocol flags. The policy removes the copies of an earlier assessment from the assessment request: the copy in the history snapshot and the prior candidate that created the finding. The later commit `ed4c551` keeps a prior candidate whose proposal text the finding does not hold; these runs do not include it, so the released rule removes a little less.
- **Inputs, judge and harness:** the same dev set, muse judge and harness revision as the section above. All requests used the connection `opencode-go-2`.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Candidates | Assessment tokens | Assessment tokens per candidate | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| second pass a | 104 | 81.0% | 31.7% | 40 | 24/74 | 164 | 7.45M | 45.5K | 11.93M |
| second pass b | 99 | 75.6% | 28.6% | 36 | 26/74 | 162 | 6.73M | 41.6K | 11.95M |
| single history a | 91 | 82.1% | 31.7% | 40 | 29/74 | 141 | 4.31M | 30.6K | 8.79M |
| single history b | 123 | 77.8% | 38.9% | 49 | 30/74 | 188 | 6.00M | 31.9K | 11.64M |

- **Result:** the change passes the rule on quality and on the assessment cost for each candidate. The runs find 40 and 49 golden TPs against 40 and 36, and precision stays in the range. High-severity grounded F1 is 62.5 and 55.6 against 55.6 and 37.5. Assessment uses 30.6K and 31.9K tokens for each candidate against 45.5K and 41.6K, about 28% less.
- **Total tokens:** not a clean comparison. Run a has a lower total (8.79M) in part because one PR failed. Run b has almost the same total as the earlier runs (11.64M) because discovery gave 188 candidates against 162 to 164 and used 5.56M tokens against 4.39M and 5.13M. The count of candidates changes between runs of one engine; the policy does not touch discovery.
- **Misses:** golden TPs next to a rejected or uncertain candidate are 11 and 8, against 13 and 15.
- **Limits:** one judge pass per run. In run a, `mheuss_chronicle_14` failed with provider HTTP 503 errors (0 candidates, 0 golden TPs; the other three runs find 3 there); it is not an infrastructure failure before the first request, so it did not run again. Run a has 1 request with unknown consumption. Two runs for each arm do not separate a quality gain from the noise between runs (3 to 9 golden TPs in earlier sections). No holdout run.

## Dev set, timed baseline and independent assessment (2026-12-13)

One file per judged run: `reviewbench-2026-12-13-dev-726e949-timing-<run>.json` (arm A) and `reviewbench-2026-12-13-dev-5baa9d7-independent-<run>.json` (arm B2).

- **Evidence:** live engine runs with unreleased wheels, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Question:** does the assessment order policy `independent/v1` cut assessment time and tokens with no loss of quality? Arm A also gives the first per-request timing of the review pipeline.
- **Rule, set before the runs** (`arms_note_2026_12_12` in `protocol.json`): B2 is adopted when its golden TPs stay within the noise of A (the difference between the A runs, and at least the 9 golden TPs seen between the `single-history` runs), micro grounded precision stays at or above 70%, and assessment time and known tokens fall.
- **Engine:** wheels built from `mortis-engine` branch `feat/request-timing`. Arm A: commit `726e949`, the 0.1.21 pipeline plus `queued_at`, `started_at` and `finished_at` in each request record. Arm B2: commit `5baa9d7`, the same plus `independent/v1`: each candidate is assessed against the findings and candidates of earlier reviews only, never against the candidates or findings of the same review, so related candidates no longer run one at a time; only exact repeats merge. Both use arm `second-pass-candidates` and the protocol flags (`--effort high`, `--concurrency 4`).
- **Inputs, judge and harness:** the same dev set and muse judge as the sections above. All requests used the connection `opencode-go-2` (model `muse-spark-1.3-contributor`). Harness revision `051f0e9`. The runs ran one after another, A before B2, two cases at a time.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Candidates | Assessment tokens | Assessment tokens per candidate | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A a | 115 | 77.5% | 30.2% | 38 | 22/74 | 173 | 6.26M | 36.2K | 10.97M |
| A b | 142 | 72.9% | 31.7% | 40 | 24/74 | 218 | 9.13M | 41.9K | 15.06M |
| B2 a | 132 | 75.0% | 30.2% | 38 | 24/74 | 181 | 3.60M | 19.9K | 8.64M |
| B2 b | 105 | 78.8% | 34.1% | 43 | 29/74 | 155 | 3.12M | 20.1K | 7.97M |

Timing from the request records (seconds; median over the 12 cases; a stage span is from its first queued request to its last settled request):

| Run | Case wall time | First discovery pass | Second discovery pass | Assessment | Assessment requests in flight (request time ÷ span: median, range) | Sum of case wall times |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A a | 1274 | 246 | 375 | 517 | 1.4 (1.0–2.9) | 288 min |
| A b | 1273 | 252 | 405 | 542 | 1.4 (1.0–2.7) | 327 min |
| B2 a | 965 | 330 | 342 | 249 | 3.3 (2.7–3.9) | 205 min |
| B2 b | 1004 | 289 | 400 | 253 | 3.2 (2.6–3.9) | 198 min |

- **Result:** B2 passes the rule. It finds 38 and 43 golden TPs against 38 and 40, and precision stays above 70% (75.0% and 78.8% against 77.5% and 72.9%). Assessment uses about 20K tokens for each candidate against 36K to 42K (−48%), and its largest candidate input falls from 73K–119K to 40K–52K tokens. The assessment stage median falls from 517–542 s to 249–253 s (−53%), the median case from 1273 s to 965–1004 s (−22% to −24%) and the sum of case times from 288–327 min to 198–205 min. Discovery tokens do not change (4.6M–6.0M), as expected.
- **Assessment barely runs in parallel today:** in arm A, assessment has a median of 1.4 requests in flight with `concurrency = 4`; in `mheuss_chronicle_14`, run a, 29 candidates had 2160 s of requests in a 2016 s stage. How serial a case is depends on how its candidates connect, not only on how many there are. In B2 the median is 3.2 to 3.3. The timing confirms the serial chain that `docs/review-latency` inferred from saved runs.
- **Waits:** admission waits are about 0 s, because two cases with `concurrency = 4` fill the 8 slots of the connection only rarely. The time that the run holds a request back (serial groups, `concurrency`) does not count as a wait; see [Timing](../README.md#timing).
- **Misses:** golden TPs next to a rejected or uncertain candidate are 14 and 11 in B2, against 12 and 14 in A. High-severity grounded F1 is 37.5 and 47.1 against 46.2 and 46.2; it is too noisy on 12 PRs to rank arms.
- **Limits:** one judge pass per run; two runs for each arm. The A runs find 38 and 40 golden TPs, fewer than the 40 and 49 of the `single-history` runs on 0.1.17; the engine changed between those versions, so the arms compare only with each other. Second-pass units ended with `second_pass_invalid_result` 1 and 1 time in A and 3 and 5 times in B2; that stage is the same code in both arms, and the first-pass coverage of those files stayed complete. A b and B2 b each have one failed assessment (an output limit and an evidence-contract failure). No file was lost, no request has unknown consumption and every request has its times. Duplicates inside one review are not counted separately; the finding counts (132 and 105 against 115 and 142) show no rise. No holdout run.

## Dev set, parallel second look and context package, exploratory run (2026-12-13)

One file: `reviewbench-2026-12-13-dev-67317fd-parallel-context-a.json`.

- **Evidence:** live engine run with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry. One exploratory run.
- **Question:** without the sequential second pass, does an independent second look at the same time as the first, plus a deterministic context package, keep the quality of the second pass and cut time?
- **Rule, set before the run** (`arms_note_2026_12_13`): go on to two confirmation runs when the run finds at least 38 golden TPs, micro grounded precision stays at or above 70% and the median case wall time is below 965 s. Diagnostic: golden TPs of `harness/latency_targets.json`.
- **Engine:** wheel from `mortis-engine` commit `67317fd` (branch `feat/parallel-discovery`, with `independent/v1` assessment), arm `parallel-context`: `--second-pass=parallel` and `context_package = true`, the protocol flags. Connection `opencode-go-2`, muse judge. Baseline: the two `dev-5baa9d7-independent` runs of the section above (same assessment, sequential second pass), not run again.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Sometimes found (of 39) | Never found before (of 64) | Median case wall time | Run time | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B2 a | 132 | 75.0% | 30.2% | 38 | 24/74 | 15 | 0 | 965 s | 106 min | 8.64M |
| B2 b | 105 | 78.8% | 34.1% | 43 | 29/74 | 20 | 0 | 1004 s | 99 min | 7.97M |
| parallel-context a | 173 | 77.2% | 42.1% | 53 | 32/74 | 21 | 10 | 652 s | 79 min | 10.32M (one case partly unknown) |

- **Result:** the run passes the rule. It finds 53 golden TPs, 10 more than the better B2 run, which is above the 9 golden TPs of noise seen between runs of one arm. Precision stays in range. It finds 10 golden TPs that none of the four earlier runs found. The median case is 33% shorter. The arm does not separate the effect of the parallel look from the effect of the context package.
- **Failure:** in `sdsykes_fastimage_165` one first-look request timed out with unknown consumption. The rule that unknown consumption stops the stage then failed the later analysis requests of that case: 3 files lost first-look coverage and 3 second looks failed with `usage_unknown`. 6 golden TPs are `file_failed` there. The B2 runs lost no file in that case.
- **Tokens:** 10.32M including the known requests of the case with unknown consumption; the score file totals 9.12M because a report with unknown consumption has no total. Discovery used 3.00M for first looks and 3.02M for second looks; assessment 4.22M for 216 candidates.
- **Duplicates:** 33 golden findings are each covered by two reported findings, against 0 in both B2 runs: the two looks report the same defect in different words, and only exact repeats merge. The judge does not lower precision for them, but about one finding in five repeats another. The engine needs a duplicate merge before this arm can be adopted.
- **Limits:** one run and one judge pass. Two confirmation runs are needed before any claim.

## Dev set, parallel second look and context package, confirmation runs (2026-12-13)

Files: `reviewbench-2026-12-13-dev-0c32d56-parallel-context-b.json` and `-c.json`.

- **Evidence:** live engine runs with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Rule, set before the runs** (`arms_note_2026_12_13b`): confirmed when each run finds at least 38 golden TPs, micro grounded precision stays at or above 70%, the median case wall time is below 965 s, and at most 5 golden TPs are covered by more than one finding. A recall gain is claimed only if the mean of b and c exceeds the B2 mean (40.5) by more than 9.
- **Engine:** wheel from `mortis-engine` commit `0c32d56` (branch `feat/parallel-discovery`): the arm of the exploratory run plus three fixes: unknown consumption stops its stage only under a token budget; either look covers a unit; `dedupe/v1` merges duplicate confirmed findings (one request per cluster of findings within 5 lines, the most severe kept). Arm `parallel-context`, connection `opencode-go-2`, muse judge.

| Run | Findings | Grounded precision | Grounded recall | Golden TPs found | Core recall | Golden TPs with duplicate findings | Sometimes found (of 39) | Never found before (of 64) | Median case wall time | Run time | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B2 a | 132 | 75.0% | 30.2% | 38 | 24/74 | 0 | 15 | 0 | 965 s | 106 min | 8.64M |
| B2 b | 105 | 78.8% | 34.1% | 43 | 29/74 | 0 | 20 | 0 | 1004 s | 99 min | 7.97M |
| exploratory a (`67317fd`) | 173 | 77.2% | 42.1% | 53 | 32/74 | 33 | 21 | 10 | 652 s | 79 min | 10.32M |
| confirmation b | 143 | 75.9% | 36.5% | 46 | 32/74 | 7 | 17 | 7 | 669 s | 82 min | 10.90M |
| confirmation c | 111 | 72.9% | 33.3% | 42 | 28/74 | 9 | 15 | 5 | 660 s | 78 min | 9.68M |

- **Result: not confirmed by the rule.** Golden TPs (46, 42), precision (75.9%, 72.9%) and time (669 s, 660 s) pass; duplicates fail: 7 and 9 golden TPs are covered by more than one finding, above the limit of 5. No recall gain is claimed: the mean of b and c (44) is 3.5 above the B2 mean, inside the noise. The 53 golden TPs of the exploratory run were a high draw.
- **What holds:** without the sequential second pass, quality stays in the range of the second pass (38–43 against 42–53), the median case is about 33% shorter (660–669 s against 965–1004 s), and runs take 78–82 min against 99–106. Known tokens are about 25% higher (9.7M–10.9M against 8.0M–8.6M). The runs find 5 and 7 golden TPs that the four earlier runs never found.
- **Fixes in live use:** `dedupe/v1` merged 32 duplicates in run b (48 requests, no stage error) and cut golden TPs with duplicate findings from 33 to 7 and 9. Of those remaining, 13 of 16 are pairs within 5 lines that the merge kept apart ("when unsure, not a duplicate"), and 3 are farther apart. No request had unknown consumption. In run b, the second look covered 2 units whose first look returned an invalid result.
- **Limits:** one judge pass per run; the first judge pass of run b failed on one PR (the judge returned invalid JSON) and only the judge ran again. 12 PRs.

## Dev set, duplicate merge instruction v2, replay of the confirmation runs (2026-12-13)

- **Evidence:** live merge requests only (no discovery or assessment), live LLM judge passes of derived reports, offline ReviewBench judging CLI. Files: `.local/reviewbench/dedupe-replay/v1.json` and `v2.json` (local), harness `harness/dedupe_replay.py` and `harness/apply_dedupe_replay.py`.
- **Question:** the confirmation runs failed only the duplicate limit (7 and 9 golden TPs covered by more than one finding, limit 5). Does a less conservative merge instruction fix that without merging different defects?
- **Method:** the engine's clusters of near findings were rebuilt from the final findings of `dev-0c32d56-parallel-context-b` and `-c` (50 clusters) and one merge request per cluster was sent with each instruction, through `opencode-go-2` at effort high. Pairs in a cluster were labelled from the judge: positive when both findings cover the same golden TP (8), negative when they cover only different golden TPs (29), otherwise unlabelled (99). Then the v2 groups were applied to the saved reports (most severe kept, as the engine does) as labels `…-b-dedupe2` and `…-c-dedupe2`, which the judge scored again.

| Instruction | Positive pairs merged | Negative pairs merged | Unlabelled pairs merged | Failed requests | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| v1 (engine `0c32d56`) | 1 of 8 | 0 of 29 | 1 of 99 | 0 | 0.12M |
| v2 | 5 of 8 | 0 of 29 | 16 of 99 | 0 | 0.15M |

| Run | Findings | Grounded precision | Golden TPs found | Golden TPs with duplicate findings | Median case wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| confirmation b (v1) | 143 | 75.9% | 46 | 7 | 669 s |
| b with v2 merges | 134 | 74.1% | 45 | 4 | 669 s |
| confirmation c (v1) | 111 | 72.9% | 42 | 9 | 660 s |
| c with v2 merges | 100 | 70.8% | 40 | 5 | 660 s |

- **Result:** with v2 both runs pass every condition of `arms_note_2026_12_13b` (at least 38 golden TPs, precision at or above 70%, median below 965 s, at most 5 golden TPs with duplicate findings). This is a derived evaluation: the v2 groups were applied to the saved v1 output, not produced by a fresh engine run.
- **Lost golden TPs, traced:** b lost 1 and c lost 3 and gained 1. Two of c's losses (golden 13 and 17 of `mheuss_chronicle_14`, two golden entries for the same fixed `/tmp/chronicle-test-dummy` path) follow a correct merge: the kept finding is the broader report of the same defect (lines 186–210) and the judge matched only the narrower one (187–191). The other two losses involve no merged finding; they are variation between judge passes. A manual reading of 8 unlabelled v2 merges found 6 clear duplicates and 2 related issues on the same lines.
- **Engine:** v2 is `dedupe/v2` in `mortis-engine` commit `7997887`; runs saved with `dedupe/v1` keep the v1 instruction.
- **Recall:** with v2 the mean of b and c is 42.5 golden TPs against 40.5 for the sequential second pass: the same quality, about 33% faster, about 25% more tokens.

## Holdout set, parallel second look and context package (2026-12-13 to 14)

File: `reviewbench-2026-12-14-holdout-7997887-parallel-context.json`. Comparator judged again with the muse judge: `.local/reviewbench/scoring/holdout-0.1.14-second-pass-muse` (local).

- **Evidence:** one live engine run with an unreleased wheel, live LLM judge, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Rule, set before the run** (`arms_note_2026_12_13c`): passes when golden TPs are at least the comparator's minus 10, micro grounded precision is at or above 70%, and at most 8 golden TPs are covered by more than one finding.
- **Engine:** wheel from `mortis-engine` commit `7997887` (branch `feat/parallel-discovery`), arm `parallel-context`, the protocol flags, connection `opencode-go-2`, muse judge. Comparator: `holdout-0.1.14-second-pass` (engine 0.1.14, sequential second pass), the only holdout run with the second pass. The engine generations differ: the comparator is a quality floor, not a clean A/B, and times are not comparable.

| Run | Findings judged | Grounded precision | Grounded recall | Golden TPs found (of 216) | Golden TPs with duplicate findings | Median case wall time | Known tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.1.14 second pass, Sonnet judge (2026-12-06) | 154 | 86.8% | 23.6% | 51 | 4 | 1073 s | 28.15M |
| 0.1.14 second pass, muse judge | 154 | 84.3% | 22.7% | 49 | 1 | 1073 s | 28.15M |
| parallel-context | 557 | 82.8% | 41.7% | 90 | 15 | 1910 s | 31.44M (303 requests unknown) |

- **Result: not passed by the rule.** Golden TPs (90 against a floor of 39) and precision (82.8%) pass; duplicates fail: 15 golden TPs are covered by more than one finding, above the limit of 8. Without the case hit by the provider outage (`simnaut_emdash_2`), 88 golden TPs and 14 duplicates.
- **Duplicates:** `dedupe/v2` merged 169 duplicate findings across the 13 PRs. Of the 15 remaining golden TPs with duplicates, 8 are two findings in one file more than 5 lines apart, which the merge never compares, and 7 are within 5 lines.
- **Recall:** 90 against 49 golden TPs with the same judge. Part of this is the engine generation (0.1.14 reviewed fewer files and nominated far fewer candidates: 87 against 233 in the largest PR), so the gain is not attributed to the design.
- **Provider outage:** from 01:06 on 2026-12-14, `opencode-go` answered HTTP 503. Twelve PRs had finished without a 503. In `simnaut_emdash_2` (375 files, 484 candidates) 287 of 959 requests failed with 503, 41 duplicate merges failed, and the summary failed. The protocol allows no selective rerun of a case that failed after its first request, so the case is counted as it is. The judge failed on every PR while the outage lasted and passed on the ninth attempt at 08:18.
- **Time and size:** the median case took 1910 s against 1073 s for the comparator, with a different engine and a slower provider (10.9 s per 1,000 output tokens today, against 7.7–10.5 in earlier saved runs). In the 375-file PR the two looks produced 484 candidates, and assessment at `concurrency = 4` took most of 3 h 20 min.
- **Limits:** one run and one judge pass; the comparator is a different engine generation.

## Duplicate merge window, replay on holdout and dev (2026-12-14)

- **Evidence:** live merge requests only, scored against existing judge results. Files: `.local/reviewbench/dedupe-replay/{holdout,dev}-v2-n{20,50}.json` (local), harness `dedupe_replay.py --near-lines --set`.
- **Question:** 8 of the 15 holdout golden TPs with duplicate findings are two findings of one file more than 5 lines apart, which `dedupe/v2` never compares. Does a wider cluster window merge them without merging different defects?
- **Method:** as in the v2 replay above, on the final findings of `holdout-7997887-parallel-context` (already merged by `dedupe/v2` in the engine) and of the dev `…-dedupe2` labels, with the v2 instruction and clusters chained within 20 or 50 lines.

| Window | Set | Clusters | Positive pairs merged | Negative pairs merged | Unlabelled pairs merged | Tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 20 lines | holdout | 138 | 0 of 8 | 0 of 20 | 47 of 511 | 0.32M |
| 20 lines | dev | 45 | 2 of 3 | 0 of 24 | 6 of 85 | 0.11M |
| 50 lines | holdout | 127 | 4 of 10 | 0 of 42 | 55 of 857 | 0.35M |
| 50 lines | dev | 50 | 2 of 3 | 0 of 30 | 7 of 120 | 0.13M |

- **Result:** no window merged a pair of different defects (0 of 116 negative pairs). The 50-line window merged the most known duplicates (6 of 13). If its 4 holdout merges remove 4 of the 15 golden TPs with duplicates, about 11 remain, still above the holdout limit of 8. The difference between 20 and 50 lines on holdout (0 against 4 of about 9 pairs) is within the variation of the model on so few pairs.
- **Engine:** the 50-line window is `dedupe/v3` in `mortis-engine` (branch `feat/parallel-discovery`); runs saved with `dedupe/v1` or `dedupe/v2` keep 5 lines. No engine run used v3.

## Dev set, test-coverage look alone, exploratory run (2026-12-14)

File: `reviewbench-2026-12-14-dev-8bcc5da-test-look-a.json`. Candidate-level judge output: `.local/reviewbench/scoring/dev-8bcc5da-test-look-a-all-candidates` (local).

- **Evidence:** one live engine run with an unreleased wheel, live LLM judge on the published findings and on every assessed candidate (`adapt --all-candidates`), offline ReviewBench judging CLI. Not a leaderboard entry. One exploratory run.
- **Question:** an offline analysis of the 46 class-A golden TPs in `never_found` (`latency_targets.json`) found that missing tests for new behavior are the largest group that discovery never nominates in 42 judged dev runs. Does a discovery look that only checks test coverage find them, with precision?
- **Rule, set before the run** (`arms_note_2026_12_14`): the arm goes on to an Engine implementation and a confirmation only when the all-candidates file covers at least 3 of the 12 dev testing golden TPs that `parallel-context` a, b and c do not cover (at least 2 of them among the 9 covered at most once in 42 runs), its micro grounded precision is at or above 70%, the published findings cover at least 2 of the 12, and known tokens are at most 3M.
- **Engine:** wheel from `mortis-engine` commit `8bcc5da` (main: `independent/v1`, context package, `dedupe/v3`). Arm `test-look`: prompt variant T, `--second-pass=off`, `context_package = true`. The only discovery look of each batch is a test-coverage look: list the behavior the change adds, report only behavior with no test that can fail for it, at most 4 findings, one evidence round, request effort high. Assessment unchanged. Connection `opencode-go-2`, muse judge.

| Result | Published findings | All candidates |
| --- | ---: | ---: |
| Findings judged | 32 | 41 |
| Grounded precision (matched TP / matched TP + FP) | 85.7% (6 / 7) | 90.0% (9 / 10) |
| Golden TPs covered | 8 | 12 |
| Of the 12 targets | 3 | 6 |
| Of the 9 rare targets | 2 | 5 |
| Golden TPs that neither `parallel-context` b nor c covers | 4 | 7 |
| `never_found` (of 64) / `sometimes_found` (of 39) | 3 / 2 | 7 / 2 |

- **Result: passes the rule.** 6 of the 12 targets at candidate level (5 of the 9 rare ones), 90% candidate precision, 3 targets published, 2.39M known tokens. Matched candidates were read against the golden text: all six describe the same missing test.
- **Assessment loses half of the targets:** 3 of the 6 (Marvell-Consulting 5 and 6, PierreJanineh 9) were rejected because the code under test behaves correctly ("current handlers.ts does exactly that"). Assessment judged a missing-test claim as a runtime-defect claim. The confirmation needs an assessment rule for test-coverage candidates, or the gain stays at the candidate level.
- **Cost and time:** 2.39M known tokens, no unknown consumption, no failed file. Median case 280 s; median discovery span 128 s, assessment 116 s. 12 cases in about 26 minutes, two at a time.
- **Unlisted issues:** the judge rates 25 of the 32 published findings as true issues that the golden set does not list (`novel_tp`). They count neither way in grounded precision.
- **Judge incident:** the first two judge attempts failed on every PR with findings (`matcher returned invalid JSON response`). A one-request probe showed the provider answer `401 Invalid credential`: `judge-config-opencode` reads `OPENCODE_API_KEY`, which was not set. The judge then ran with the key of `opencode-key-2.env` loaded into its process; the engine reports were not changed.
- **Limits:** one run and one judge pass. Only the test look ran, so the overlap with a full review and the duplicates against the general looks are not measured. 12 targets on 12 PRs.

## Dev set, parallel second look with the test-coverage look, first confirmation run (2026-12-14)

File: `reviewbench-2026-12-14-dev-ea185a3-parallel-tests-a.json`. Candidate-level judge output: `.local/reviewbench/scoring/dev-ea185a3-parallel-tests-a-all-candidates` (local).

- **Evidence:** one live engine run with an unreleased wheel, live LLM judge on the published findings and on every assessed candidate, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Rule, set before the run** (`arms_note_2026_12_14b`): confirmed on dev when each of two runs finds at least 38 golden TPs, micro grounded precision is at or above 0.70, at most 5 golden TPs are covered by more than one finding and the median case wall time is at most 750 s, and the mean of the two runs covers at least 9 testing golden TPs and at least 4 of the 12 targets of `arms_note_2026_12_14`.
- **Engine:** wheel from `mortis-engine` commit `ea185a3` on `feat/test-look` (`test-look/v1`). Arm `parallel-tests`: `--second-pass=parallel`, `--test-look`, `context_package = true`. Connection `opencode-go-2`, muse judge.

| Result | `parallel-context` b | `parallel-context` c | `parallel-tests` a |
| --- | ---: | ---: | ---: |
| Golden TPs covered (of 126) | 46 | 42 | 46 |
| Micro grounded precision | 75.9% | 72.9% | 77.4% |
| Golden TPs covered by more than one finding | 7 | 9 | 5 |
| Testing golden TPs covered | 7 | 8 | 14 |
| Targets of `arms_note_2026_12_14` published (of 12) | 0 | 0 | 6 |
| Core recall (correctness, reliability, security, performance; of 74) | 32 | 28 | 25 |
| `never_found` (of 64) / `sometimes_found` (of 39) | 7 / 17 | 5 / 15 | 9 / 14 |
| Median case wall time | 668 s | 660 s | **859 s** |
| Known tokens | 10.90M | 9.68M | 10.43M |

- **Result: the dev confirmation cannot pass.** The median case wall time is 859 s against the 750 s limit, and the rule requires every condition in each run. The second run (`-b`) was not started. All quality conditions hold in this run.
- **Correction to the rule's comparator:** `arms_note_2026_12_14b` gives 7 and 5 testing golden TPs for b and c; recounted from the golden files, c covers 8.
- **All candidates:** 53 golden TPs, 75.4% precision, 15 testing golden TPs, the same 6 targets.
- **Test-coverage findings:** 32 published; the judge rates 5 as matched TPs, 25 as unlisted true issues, 2 as unlisted false positives and none as matched FPs (mapped by report order).
- **Core recall:** 25 of 74 against 32 and 28. Only 3 core golden TPs that both b and c cover are missing here, and this run covers 2 that neither covers; within the known run-to-run noise, but not measured with a second run.
- **Where the time goes:** first looks end at the same median time (309 s against 315 and 323 s), queue waits are near zero and provider output speed is the same (92 against 99 and 93 tokens per second in assessment). The assessment span rises from about 277 s to 410 s. In the run history, 37 of the 75 assessment rounds of the 39 test-coverage candidates ended without a verdict and asked for 39 test files and 11 source files; all 26 candidates that cite a test file in their evidence needed a second round, because the first round supplies only the anchored source file. Removing those extra rounds is estimated at about 788 s median; removing all test-coverage assessment at about 753 s. The remaining discovery delay (median end 408 s against 371 and 357 s) is not explained.
- **node-postgres:** all 6 first looks failed with `first_look_timeout`. One first-look round stalled for exactly 300 s while it was the only request in flight, with no queue wait; the second look covered all 6 files. The comparators had no first-look error on this case.
- **Judge incident:** the all-candidates judge failed once on CrabTrap (`Failed to parse classifier response as JSON`); the retry resumed from the checkpoint and judged only that PR.
- **Limits:** one run. Latency estimates assume the removed work frees time in proportion to the measured assessment parallelism.

## Dev set, test-look/v2, confirmation runs (2026-12-14 to 15)

Files: `reviewbench-2026-12-14-dev-9b8ef75-parallel-tests-a.json`, `reviewbench-2026-12-15-dev-9b8ef75-parallel-tests-b.json`. Candidate-level judge output: `.local/reviewbench/scoring/dev-9b8ef75-parallel-tests-{a,b}-all-candidates` (local).

- **Evidence:** two live engine runs with an unreleased wheel, live LLM judge on the published findings and on every assessed candidate, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Rule, set before the runs** (`arms_note_2026_12_14c`): per run, at least 38 golden TPs, micro grounded precision at or above 0.70, at most 5 golden TPs covered by more than one finding, median case wall time at most 800 s (set by the user after seeing `dev-ea185a3-parallel-tests-a`), and at most 30% of test-coverage candidates needing more than one assessment round; mean of the two runs, at least 9 testing golden TPs and at least 4 of the 12 targets published. Run `-b` only after run `-a` met every per-run condition.
- **Engine:** wheel from `mortis-engine` commit `9b8ef75` on `feat/test-look` (`test-look/v2`: the first assessment round of a test-coverage candidate also gets up to 4 files, at most 256 KiB, that it cites at the head revision). Arm `parallel-tests`. Connection `opencode-go-2`, muse judge.

| Result | `parallel-context` b | `parallel-context` c | v2 a | v2 b |
| --- | ---: | ---: | ---: | ---: |
| Golden TPs covered (of 126) | 46 | 42 | 45 | 47 |
| Micro grounded precision | 75.9% | 72.9% | 80.4% | 78.4% |
| Golden TPs covered by more than one finding | 7 | 9 | 5 | 0 |
| Median case wall time | 668 s | 660 s | 729 s | 761 s |
| Test-coverage candidates with more than one assessment round | — | — | 7 of 33 (21%) | **12 of 36 (33%)** |
| Testing golden TPs covered | 7 | 8 | 12 | 14 |
| Targets of `arms_note_2026_12_14` published (of 12) | 0 | 0 | 5 | 7 |
| Core recall (of 74) | 32 | 28 | 28 | 26 |
| `never_found` (of 64) / `sometimes_found` (of 39) | 7 / 17 | 5 / 15 | 7 / 15 | 8 / 17 |
| Known tokens | 10.90M | 9.68M | 12.96M | 12.58M |

- **Result: not confirmed under the rule.** Run `-b` has 12 of 36 test-coverage candidates (33%) with more than one assessment round, above the 30% limit. Every other per-run condition holds in both runs, and the means (13 testing golden TPs, 6 targets) pass. The failed condition is the mechanism check, not a quality or latency outcome.
- **Why rounds remain:** in the run history, no extra round asked again for a file the candidate cites; the preload works as built. The remaining rounds asked for other test files (8 in `-a`, 13 in `-b`) and source files (2 and 2).
- **All candidates:** `-a` 51 golden TPs, 79.0%, 13 testing; `-b` 58 golden TPs, 74.6%, 16 testing, 7 targets.
- **Test-coverage verdicts:** `-a` 31 confirmed, 1 rejected, 1 without verdict; `-b` 34 confirmed, 2 rejected.
- **Slow cases:** node-postgres (1548 and 1752 s) and chronicle (1918 and 1743 s) make more discovery requests (invalid results and output-limit splits) and more assessment requests than in the comparators, which already vary (1124 to 1686 s and 1220 to 1553 s). No transport timeout, rate limit or unknown consumption in either run.
- **Cost:** 12.96M and 12.58M known tokens, above the 10M to 12M estimate; preloaded files stay in every assessment request of their candidate.
- **Judge incidents:** the all-candidates judge of `-a` needed three attempts (classifier JSON parse failures), each resumed from the checkpoint.

## Holdout set, test-look/v2, declared deviation (2026-12-15)

Run label `holdout-9b8ef75-parallel-tests`. Judge checkpoint for 12 of 13 PRs: `.local/reviewbench/scoring/holdout-9b8ef75-parallel-tests/results.checkpoint.json` (local). No results file: the judge did not finish `simnaut_emdash_2`.

- **Evidence:** one live engine run with an unreleased wheel and a live LLM judge on the published findings, offline ReviewBench judging CLI. Not a leaderboard entry.
- **Rule, set before the run** (`arms_note_2026_12_15`): a declared deviation from `arms_note_2026_12_14c`, which did not confirm on dev. Passes when golden TPs are at least 80, micro grounded precision is at or above 0.70, golden TPs covered by more than one finding are at most 15, and at least 4 testing golden TPs are covered. A pass would have been a holdout pass after a dev deviation, not a confirmation of the arm.
- **Engine:** wheel from `mortis-engine` commit `9b8ef75`, arm `parallel-tests`, connection `opencode-go-2`, muse judge. Comparator: `holdout-7997887-parallel-context`.

| Result (12 judged PRs, `simnaut_emdash_2` excluded) | `parallel-context` | v2 |
| --- | ---: | ---: |
| Golden TPs covered (of 210) | 88 | 86 |
| Micro grounded precision | 85.1% | 87.1% |
| Golden TPs covered by more than one finding | 14 | **18** |
| Testing golden TPs covered (of 12) | 1 | **3** |

| Run (13 PRs) | `parallel-context` | v2 |
| --- | ---: | ---: |
| Median case wall time | 1909 s | 1957 s |
| Sum of case wall time | 9.6 h | 12.3 h |
| Candidates | 1223 | 1394 |
| Test-coverage candidates with more than one assessment round | — | 40 of 90 (44%) |
| Known tokens | 52.8M (303 requests with unknown consumption) | 78.2M (9) |

- **Result: not passed.** Duplicates (18 against at most 15) and testing golden TPs (3 against at least 4) fail on the 12 judged PRs. Neither can change with `simnaut_emdash_2`: judging more findings cannot lower the duplicate count, and its 6 golden TPs include no testing finding. Golden TPs and precision pass. The dev testing gain (mean 13 against 7 to 8) does not carry over to holdout.
- **Judge incident:** the judge failed three times on `simnaut_emdash_2` (310 published findings) with `Failed to parse classifier response as JSON`, after 116, 38 and 0 findings; the checkpoint keeps finished PRs but restarts a failed PR from its first finding. The judge was stopped once the verdict was fixed; the all-candidates file was not judged.
- **Cost:** 78.2M known tokens against an estimate of 35M to 40M; the estimate was wrong before the run, since the comparator already had 52.8M known tokens. `simnaut_emdash_2` used 43.4M (622 candidates, 1060 assessment requests); the comparator's 21.3M for that PR is a lower bound because of the provider outage recorded above. The other 12 PRs used 34.5M against 31.1M.
- **Exit codes:** 9 PRs exited 2. Four (`LANdalf`, `Mcp-Docker`, `pika`, `wirechat`) are fully covered and exit 2 only for uncertain verdicts; `Mcp-Docker` exited 0 in the comparator. Five are not fully covered, as in the comparator, with 73 file errors against 26: 19 `second_pass_invalid_result`, 17 `test_look_output_limit`, 13 `first_look_invalid_result`, 9 `first_look_timeout`, 9 first-look and 5 test-look provider HTTP errors, and others.
- **Decision:** test-look/v2 is recorded as not passed on holdout. `feat/test-look` in `mortis-engine` is not merged.

### Test look: what to keep for later

The test-look arm is closed: not merged, branch `feat/test-look` in `mortis-engine` (`ea185a3` v1, `9b8ef75` v2). `python3 -I reviewbench/harness/arm_report.py LABEL ...` reproduces every number of the three sections above from local runs, judge output and run histories, and scores the judge checkpoint when the judge did not finish.

- **Cost estimates:** take them from the comparator's measured known tokens on the same set, not from dev scaled up, and check its requests with unknown consumption, which make its total a lower bound. Holdout cost is dominated by `simnaut_emdash_2` (375 files).
- **Judge on large PRs:** a failed PR restarts from its first finding, and classifier JSON failures came every 40 to 120 findings, so a PR with about 300 findings (`simnaut_emdash_2`) practically never finishes. Before another holdout run, make the judge keep per-finding progress within a PR, or plan for the PR not being judged.
- **Holdout power for testing:** holdout has 12 testing golden TPs in 210, against 23 in 126 on dev. A testing-specific gain needs a set with more testing golden TPs to be measured; 3 against 1 is within the noise of one run.
- **Leads if the test look is resumed:** `test_look_output_limit` is its most common file error (10 in dev `-b`, 17 in holdout); the extra cost and the extra rounds (44% on holdout) concentrate in large PRs, so a limit by PR size or on test-coverage candidates per PR is the first thing to try; remaining extra rounds ask for test files the candidate did not cite.
