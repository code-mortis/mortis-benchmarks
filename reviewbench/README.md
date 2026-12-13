# ReviewBench test set for Mortis Engine

This suite scores the released Mortis Engine on the [ReviewBench](https://review-bench.ai) test set. The test set has 25 PRs, one from each of 25 repositories, with 342 golden findings. The pinned ReviewBench commit is `86b8fd643e7bbcf41d1cdddd54cc450a420075d1`.

The score is a private offline run of the public judging CLI. It is not a leaderboard entry. The leaderboard needs a container image, onboarding through the ReviewBench portal and a final of three rounds on all 219 PRs. ReviewBench says that test set scores show that an adapter works, not how good a reviewer is.

## How it works

1. `prepare` freezes the 25 cases in [`harness/manifest.json`](harness/manifest.json) from `corpus/test/test.json` at the pinned commit.
2. `fetch` gets each case's base and head commits into one plain repository per source repository under `.local/reviewbench/repos/`. It uses the `review-bench/<owner>_<repo>` mirror, which is the judge's copy, and uses upstream only when the mirror lacks a commit. It never checks out or runs repository code.
3. `preview` runs `mortis review --preview` on each case with temporary configuration and state. It needs no connection. Output goes to `.local/reviewbench/preview/<package>/<arm>/`.
4. `run` reviews each case through the selected saved connection. It refuses to start without `--authorized-live`. Engine flags are frozen in [`harness/protocol.json`](harness/protocol.json). A label holds one arm and one engine package; `run` refuses to mix them.
5. `adapt` writes one file per case of the chosen set in the ReviewBench [judging input format](https://github.com/review-bench/ReviewBench/blob/main/docs/JUDGING_INPUT.md). Each finding message is the `content` of one report finding. A case without a report gets an empty findings file, so it stays in every recall denominator. (The judge drops a PR that has no file.) `--all-candidates` also writes the diagnostic arm `<label>-all-candidates` with every assessed candidate, including rejected and uncertain ones; use it only to measure the assessment ceiling.
6. The unmodified ReviewBench judge (`npm run judge`) matches, classifies and scores the findings.
7. `misses` explains, without an LLM, why each golden TP of a judged run was not covered: excluded file (with the preview's detailed reason), outside the review scope, failed file, a published finding nearby that describes another issue, a rejected or uncertain candidate nearby, another issue in the same file, or no candidate in the file. Nearby means the same file and line ranges within 5 lines.
8. `compare` prints judged labels side by side (grounded, augmented and high-severity F1, micro and macro) and the covered golden TPs per PR, the core recall (golden TPs in correctness, reliability, security and performance, the categories the Engine prompt targets), the known tokens and the timing of each label. It warns when labels were judged on different PR sets or with different judge models.
9. `score` records the judge results with the engine, arm, set, input and judge provenance. Each run row has `timing` when the engine saves request times (see [Timing](#timing)). For an engine without them, `timing` is `null`; use the case `wall_seconds`.

### Timing

An engine that saves request times has `queued_at`, `started_at` and `finished_at` in each `usage.requests` record. `timing` is computed from these records of one case. All seconds count from the first queued request.

- `span_seconds`: from the first queued request to the last settled request.
- `first_assessment_seconds`: when the first assessment request completed.
- `stages`: one entry each for `discovery_1` (the first discovery pass), `discovery_2` (the second pass: task keys with `:discovery:2:`), `assessment`, `summary` and `other`. Each entry has `requests`, `start`, `end`, `wait_seconds` (the sum of the waits for a connection slot or a token budget) and `busy_seconds` (the sum of the times from dispatch to settlement).
- `untimed_requests`: records without the three times, for example a request left running by a process that stopped.

`compare` prints the median case wall time and, for each stage, the median of `end - start` and the total wait.

The wait counts only admission: the eight request slots that all runs of a connection share, and a token budget. Two cases run at once (`jobs` in `protocol.json`), so the waits of one case can come from the requests of the other. A request that the run itself holds back, because of `concurrency` or a serial assessment group, has not started to wait yet. That delay shows as a stage `end - start` much longer than `busy_seconds` divided by `concurrency`.

The engine is always the PyPI release named in `protocol.json` (`uvx --isolated --from mortis-engine==<version> mortis`), never a local checkout. The engine sees only Git objects, plus the PR title and description in the `pr-text` arm. It has no network path to the upstream PR discussion. The golden set stays in the ReviewBench checkout.

## Experiments

`protocol.json` freezes a `dev` subset of 12 cases and its `acceptance` rule. `holdout` is every other case. Compare arms on `dev`; run only the selected arm on `holdout`, so the result is not fitted to the cases that measure it.

Arms are named in `protocol.json`. An arm can add repository settings (`overrides`), CLI flags (`flags`) or the PR title and description as the `background` setting (`pr_text`). Settings run through [`harness/mortis_with.py`](harness/mortis_with.py) with the same released package; the CLI validates them with the strict `RepoSettings` model, as for a trusted `mortis.toml`. The `pr-text` arm treats author text as trusted project background, so it is an experiment, not a product design.

| Arm | Change |
| --- | --- |
| `baseline` | Protocol flags only |
| `broad` | `review_sensitivity = "broad"` |
| `second-pass` | `--second-pass` |
| `pr-text` | PR title and description as `background` |
| `tests` | `rules.include` with the engine's default test patterns, so test files become review targets |
| `hunks` | Prompt variant H: discovery examines each changed hunk and function and reports every distinct defect |
| `gs-scope` | `rules.include` for `**/*.gs`, so Apps Script files become review targets |
| `refute` | Prompt variant R: assessment keeps a plausible candidate unless the supplied source refutes it |
| `graph` | `--graph`: source of imported and importing files from the local parser image (`mortis graph build`) |
| `lenses` | Prompt variant L: one parallel specialist discovery request for each batch (contracts, state, failure paths), at most 4 findings, dropped on an output limit |

Run the baseline twice on `dev` first: the difference between the two runs is the noise floor in the acceptance rule.

```sh
python3 -B reviewbench/harness/rb.py preview --arm tests --set dev            # offline scope check
python3 -B reviewbench/harness/rb.py run --connection <connection> --label <label> --arm broad --set dev --authorized-live
python3 -B reviewbench/harness/rb.py adapt --label <label> --set dev [--all-candidates]
# judge ../findings/<label> as below, then:
python3 -B reviewbench/harness/rb.py misses --label <label>
python3 -B reviewbench/harness/rb.py compare <baseline-label> <baseline-repeat-label> <label>
```

## Screen set

The `screen` set is a cheap pre-check outside the 25-PR test set. Run an engine change on `screen` first. Run it on `dev`, `holdout` and Martian CRB only when it passes on `screen`.

- **Pool:** [`harness/screen_manifest.json`](harness/screen_manifest.json) holds 30 PRs from the 219-PR full set. Each PR has 300 changed lines or fewer and comes from a repository that has no test set PR. They are in a fixed sha256 order (`rb.py prepare --reviewbench <checkout> --screen`). `SCREEN_SKIP` in `rb.py` records one PR with wrong ReviewBench size metadata.
- **Subset:** `subsets.screen` in `protocol.json` holds the 15 pool PRs with the fewest preview source bytes for each golden TP. The rule uses the golden TP count only, never golden content or Mortis results. The set has 144 golden TPs and 15 batches.
- **Cost:** about 1.1M tokens for each baseline run, estimated from dev tokens per source byte. This is not measured yet. A `dev` baseline run costs about 3M.
- **Limits:** small PRs do not test scope selection or limits on large PRs. Tuning on full-set PRs makes a later leaderboard entry partly fitted. The test set and Martian CRB stay clean.
- **Calibration:** before you trust `screen`, run the recorded `dev` arms on it and check that the ranking agrees.

```sh
python3 -B reviewbench/harness/rb.py fetch --set screen
python3 -B reviewbench/harness/rb.py preview --set screen
python3 -B reviewbench/harness/rb.py run --connection <connection> --label <label> --arm <arm> --set screen --authorized-live
python3 -B reviewbench/harness/rb.py adapt --label <label> --set screen
```

## Commands

Run from the repository root. Python 3.13+, Git, `uv` and Node.js 20+ are required.

```sh
git clone https://github.com/review-bench/ReviewBench.git .local/reviewbench/upstream
git -C .local/reviewbench/upstream checkout 86b8fd643e7bbcf41d1cdddd54cc450a420075d1
(cd .local/reviewbench/upstream && npm ci --ignore-scripts)
(cd reviewbench/harness && python3 -B -m unittest test_rb)
python3 -B reviewbench/harness/rb.py fetch
python3 -B reviewbench/harness/rb.py preview
```

Live steps need explicit authorization for the provider cost:

```sh
python3 -B reviewbench/harness/rb.py run --connection <connection> --label <label> --only <case-id> --authorized-live  # one PR
python3 -B reviewbench/harness/rb.py run --connection <connection> --label <label> --authorized-live                  # all 25
python3 -B reviewbench/harness/rb.py adapt --label <label>
```

Judge with the leaderboard judge model, Claude Sonnet 5. The bundled registry does not list it yet, so add it in a separate configuration directory. Set `ANTHROPIC_API_KEY` in the shell or in the ignored `.local/reviewbench/judge.env` (mode 600) only.

A custom model entry needs `baseUrl` and `api`, or pi ignores it. It also needs `compat.forceAdaptiveThinking`: the judge asks for low thinking, and without this flag pi sends `thinking.type: enabled`, which Sonnet 5 rejects. The matcher then fails with "matcher returned invalid JSON response". The example `models.json` in the ReviewBench offline guide omits all three fields.

```sh
mkdir -p .local/reviewbench/judge-config
cat > .local/reviewbench/judge-config/models.json <<'EOF'
{"providers": {"anthropic": {"baseUrl": "https://api.anthropic.com", "apiKey": "ANTHROPIC_API_KEY", "api": "anthropic-messages",
  "models": [{"id": "claude-sonnet-5", "reasoning": true, "contextWindow": 1000000, "maxTokens": 64000,
              "compat": {"forceAdaptiveThinking": true}}]}}}
EOF
cd .local/reviewbench/upstream
PI_CODING_AGENT_DIR=$PWD/../judge-config npm run judge -- --candidate ../findings/<label> \
  --provider anthropic --model claude-sonnet-5 --repo-dir ../judge-repos \
  --output ../scoring/<label>/results.json --concurrency 4 --limit 1   # smoke test; drop --limit for all 25
cd -
python3 -B reviewbench/harness/rb.py score --label <label> --set <set> \
  --results .local/reviewbench/scoring/<label>/results.json --output reviewbench/results/reviewbench-YYYY-MM-DD.json
```

## Known scope facts

- `AA-Factory_aafactory-prototype_17` only adds a test file. Mortis excludes test files by default (`default_test`), so it reviews no files there and gets zero recall on its 9 golden TPs.
- Mandatory exclusions remove agent-instruction files (`AGENTS.md`, `.agents/`) and any path containing `credential`, `password` or `secret`, including program source such as `crates/credential/src/*.rs`. They cannot be overridden by settings.
- `simnaut_emdash_2` preview exits 2 only because the affected-caller lookup is partial. The plan has 314 files in 34 batches, with no limit reason.
- `golden/` producers include `ccr` and `llm_review`. Mortis did not produce any golden findings.

## Comparability

- Compare only with runs judged by the same judge model at the same ReviewBench commit. The leaderboard uses Claude Sonnet 5.
- The leaderboard ranks by grounded F1 on high-severity findings over 219 PRs and three rounds. One run on 25 PRs does not measure run-to-run or judge variance and is not comparable with leaderboard rows.
- `try-agent.sh` and the portal give the reviewer the PR title and body. Mortis reviews a local commit comparison without PR text, except in the `pr-text` arm.
- The PRs and their reviews are public. Models can know them.

See the [results](results/README.md) for recorded runs.
