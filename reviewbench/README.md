# ReviewBench test set for Mortis Engine

This suite scores the released Mortis Engine on the [ReviewBench](https://review-bench.ai) test set. The test set has 25 PRs, one from each of 25 repositories, with 342 golden findings. The pinned ReviewBench commit is `86b8fd643e7bbcf41d1cdddd54cc450a420075d1`.

The score is a private offline run of the public judging CLI. It is not a leaderboard entry. The leaderboard needs a container image, onboarding through the ReviewBench portal and a final of three rounds on all 219 PRs. ReviewBench says that test set scores show that an adapter works, not how good a reviewer is.

## How it works

1. `prepare` freezes the 25 cases in [`harness/manifest.json`](harness/manifest.json) from `corpus/test/test.json` at the pinned commit.
2. `fetch` gets each case's base and head commits into one plain repository per source repository under `.local/reviewbench/repos/`. It uses the `review-bench/<owner>_<repo>` mirror, which is the judge's copy, and uses upstream only when the mirror lacks a commit. It never checks out or runs repository code.
3. `preview` runs `mortis review --preview` on each case with temporary configuration and state. It needs no connection.
4. `run` reviews each case through the selected saved connection. It refuses to start without `--authorized-live`. Engine flags are frozen in [`harness/protocol.json`](harness/protocol.json).
5. `adapt` writes one file per case in the ReviewBench [judging input format](https://github.com/review-bench/ReviewBench/blob/main/docs/JUDGING_INPUT.md). Each finding message is the `content` of one report finding. A case without a report gets an empty findings file, so it stays in every recall denominator. (The judge drops a PR that has no file.)
6. The unmodified ReviewBench judge (`npm run judge`) matches, classifies and scores the findings.
7. `score` records the judge results with the engine, input and judge provenance.

The engine is always the PyPI release named in `protocol.json` (`uvx --isolated --from mortis-engine==<version> mortis`), never a local checkout. The engine sees only Git objects. It has no PR title or description and no network path to the upstream PR discussion. The golden set stays in the ReviewBench checkout.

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
python3 -B reviewbench/harness/rb.py score --label <label> \
  --results .local/reviewbench/scoring/<label>/results.json --output reviewbench/results/reviewbench-YYYY-MM-DD.json
```

## Known scope facts

- `AA-Factory_aafactory-prototype_17` only adds a test file. Mortis excludes test files by default (`default_test`), so it reviews no files there and gets zero recall on its 17 golden findings.
- `simnaut_emdash_2` preview exits 2 only because the affected-caller lookup is partial. The plan has 314 files in 34 batches, with no limit reason.
- `golden/` producers include `ccr` and `llm_review`. Mortis did not produce any golden findings.

## Comparability

- Compare only with runs judged by the same judge model at the same ReviewBench commit. The leaderboard uses Claude Sonnet 5.
- The leaderboard ranks by grounded F1 on high-severity findings over 219 PRs and three rounds. One run on 25 PRs does not measure run-to-run or judge variance and is not comparable with leaderboard rows.
- `try-agent.sh` and the portal give the reviewer the PR title and body. Mortis reviews a local commit comparison without PR text.
- The PRs and their reviews are public. Models can know them.

See the [results](results/README.md) for recorded runs.
