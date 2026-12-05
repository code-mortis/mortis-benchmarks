# Martian Code Review Bench Results

## Offline set · December 5, 2026

[The recorded run](martian-crb-2026-12-05.json) reviewed all 50 PRs once with the recall changes on Mortis Engine branch `feat/discovery-recall`. The same Opus 4.6 judge judged only the new run, `mortis-v3-l`. The other rows reuse the December 4 same-judge evaluations. This is a self-published run, not an official leaderboard entry.

Core profile (158 golden comments), same judge:

| Tool | Precision | Recall | F1 | F2 |
| --- | ---: | ---: | ---: | ---: |
| cubic-v2 | 64.3 | 63.9 | 64.1 | 64.0 |
| augment | 59.5 | 63.3 | 61.4 | 62.5 |
| qodo-extended-v2 | 61.9 | 60.8 | 61.3 | 61.0 |
| **mortis-v3-l** | **51.8** | **54.4** | **53.1** | **53.9** |
| greptile-v4-1 | 49.4 | 48.1 | 48.7 | 48.4 |
| mortis (December 4) | 62.4 | 36.7 | 46.2 | 40.0 |
| kodus-v2 | 60.0 | 36.1 | 45.1 | 39.2 |
| claude-code | 42.5 | 43.0 | 42.8 | 42.9 |
| coderabbit | 33.0 | 59.5 | 42.4 | 51.2 |

Core F1 rose from 46.2 to 53.1: 28 more matches (86) for 45 more false positives (80). Strict F1 is 54.5 and All F1 is 51.6.

### Changes

- Discovery (`mortis-pr-prompt/v3`, Engine `afce86f`) reports defects that the change introduces or activates on unchanged lines, and nominates likely defects for assessment instead of applying the full proof bar itself.
- Assessment (Engine `7e701d2`) confirms a defect that the supplied source makes likely when no supplied counterevidence rules it out. Unsynchronized shared state under concurrent requests needs no demonstrated interleaving. Speculation and disproven claims stay rejected.
- The run used Engine `afce86f` with the same assessment text applied in memory by the harness (`--assessment-variant L`). Engine `7e701d2` also contains `12e489f`, one repair of an unparsable discovery result, which was not active during the run.

### Selection

Variants were compared on Muse Spark with the unmodified Martian judge steps and Muse Spark as a free proxy judge. The proxy gave the December 4 run 57 Core matches, against 58 from Opus. Core F1 on the proxy: December 4 run 44.5, discovery change alone 46.6, discovery and assessment change 49.0. Only the selected run used the Opus judge.

### Engine run

- Connection `opencode-go`, model `muse-spark-1.3-contributor`, protocol flags, three cases at a time, separate history.
- 27 cases completed, 22 were partial (exit code 2) and 1 failed: `keycloak#36880` got two provider HTTP 503 responses. No case was rerun.
- 162 published findings. 9 PRs have no finding.
- 897 provider requests: 15.9 M input, 4.2 M output (3.7 M reasoning) and 4.6 M cache-read tokens. Usage was unknown for 2 requests. Case time totaled about 8 hours.

### Limits

- One engine run and one judge. Discovery varies between runs; three variant runs showed differences of a few matches per PR.
- Variants were selected on the same 50 PRs that measure the result, so the gain can be partly fitted to this set.
- Precision fell from 62.4 to 51.8. Some false positives can be real defects without a golden comment, but users see more comments.

## Offline set · December 4, 2026

[The recorded run](martian-crb-2026-12-04.json) reviewed all 50 PRs of the offline set once. The Martian pipeline judged its published findings with Claude Opus 4.6. The same judge rejudged seven published tools. This is a self-published run of the public harness, not an official leaderboard entry.

Core profile (158 golden comments), same judge:

| Tool | Precision | Recall | F1 | F2 | Published F1 (Opus 4.5) |
| --- | ---: | ---: | ---: | ---: | ---: |
| cubic-v2 | 64.3 | 63.9 | 64.1 | 64.0 | 63.6 |
| augment | 59.5 | 63.3 | 61.4 | 62.5 | 62.2 |
| qodo-extended-v2 | 61.9 | 60.8 | 61.3 | 61.0 | 65.8 |
| greptile-v4-1 | 49.4 | 48.1 | 48.7 | 48.4 | 51.1 |
| **mortis** | **62.4** | **36.7** | **46.2** | **40.0** | — |
| kodus-v2 | 60.0 | 36.1 | 45.1 | 39.2 | 46.7 |
| claude-code | 42.5 | 43.0 | 42.8 | 42.9 | 47.2 |
| coderabbit | 33.0 | 59.5 | 42.4 | 51.2 | 42.1 |

Mortis has the second-highest precision and the lowest recall in this group. Its F1 is 46.2 on Strict 48.0 and on All 43.6. The diagnostic `mortis-all-candidates` arm, which adds rejected candidates, gets Core F1 48.1 (P 62.0, R 39.2). Rejection removed 9 candidates and 4 matches, so assessment is not the main cause of the low recall.

### Engine run

- Engine `42f269720b6198a3bc9c1100d32922a8bc8f6512` (`mortis 0.1.11`), connection `opencode-go`, model `muse-spark-1.3-contributor`.
- Flags: `--effort high --max-files 0 --concurrency 4 --no-incremental --no-skip-unchanged`. Two cases ran at a time.
- 41 cases completed and 9 were partial (exit code 2). No case failed and none was rerun.
- In 7 partial cases every selected file completed. The partial status comes from the affected-caller discovery limits. In `discourse-graphite#4` 2 of 19 files failed, and in `sentry-greptile#3` 1 of 6 files failed.
- 92 published findings. 16 PRs have no finding and hold 41 of the 100 missed Core golden comments.
- 608 provider requests: 11.2 M input, 2.4 M output (2.2 M reasoning) and 4.0 M cache-read tokens. Usage was known for every request. Case time totaled about 5 hours.
- 134 changed files were excluded by the default file exclusions, mostly tests. Golden comments that target those files are a scope loss. The run does not measure its size, because golden comments have no file path.

### Judge

- `claude-opus-4-6` through the Anthropic API with temperature 0 and the unmodified Martian steps 2, 2.5 and 3 at benchmark commit `23a35d0d64f7de5a68e5679da08414e0edacea9b`.
- The published default judge, Opus 4.5, is not available to the run's API organization. Opus 4.6 is up to 4.5 F1 points stricter on the rejudged tools.
- The [driver](../harness/judge.py) lowers the batch concurrency to 4 and repeats failed steps. One dedup call for each Mortis arm returned an invalid group structure on all 8 attempts. The upstream all-singletons fallback was kept for that PR. Mortis findings in a PR are almost always distinct, so the effect is small.

### Limits

- One engine run and one judge. The run does not measure run-to-run or judge variance.
- The published tools reviewed GitHub PRs with a title and description. Mortis reviewed a local branch comparison without PR text.
- Models can know the merged upstream PRs. 21 cases come from bug-injected forks.
- The harness had uncommitted changes when the run was recorded (`harness.working_tree_changes`).
