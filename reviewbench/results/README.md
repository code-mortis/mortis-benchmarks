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
