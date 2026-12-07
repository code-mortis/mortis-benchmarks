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
