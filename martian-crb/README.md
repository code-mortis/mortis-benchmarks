# Martian Code Review Bench (offline) for Mortis Engine

This suite scores Mortis Engine review findings on the public [Martian Code Review Bench](https://github.com/withmartian/code-review-benchmark) offline set. The set has 50 PRs from Sentry, Grafana, Cal.com, Discourse and Keycloak, and 173 golden comments. The pinned benchmark commit is `23a35d0d64f7de5a68e5679da08414e0edacea9b`.

The score is a self-published run of the public harness. It is not an official leaderboard entry, because that requires 600–1,000 public reviewed PRs and a bot identity.

## How it works

1. `prepare` freezes the 50 cases in [`harness/manifest.json`](harness/manifest.json). Each case has the PR base and head SHAs that the published tools reviewed. The code-review-benchmark forks have the same SHAs.
2. `fetch` fetches those commits into one plain repository per source repository under `.local/martian/repos/`. It never checks out or runs repository code.
3. `preview` runs `mortis review --preview` on each case with temporary configuration and state. It needs no connection.
4. `run` reviews each case through the selected shared connection. It refuses to start without `--authorized-live`. Engine flags are frozen in [`harness/protocol.json`](harness/protocol.json).
5. `adapt` adds one `mortis` review per PR to a judge working copy of `benchmark_data.json`. Each comment body is the `content` of one report finding. The optional `mortis-all-candidates` arm adds every assessed candidate, including rejected ones. Use it only as a diagnostic. `--tool` adds a later run under its own name, so earlier judged rows stay unchanged.
6. The unmodified Martian pipeline extracts, deduplicates and judges the Mortis comments.
7. `score` applies the Martian profile arithmetic (Strict, Core, All; F1 and F2) to Mortis and to the committed reference evaluations of the same judge.

The engine sees only Git objects. Golden comments and Martian files stay out of every engine request.

## Commands

Run from the repository root. Python 3.13+, Git, `gh`, and `uv` are required. Set `MORTIS_ENGINE` to an Engine checkout with `.venv`.

```sh
git clone --depth 1 https://github.com/withmartian/code-review-benchmark.git .local/martian/upstream
git clone .local/martian/upstream .local/martian/judge
(cd martian-crb/harness && python3 -B -m unittest test_crb)
python3 -B martian-crb/harness/crb.py fetch
python3 -B martian-crb/harness/crb.py preview
```

Live steps need explicit authorization for the provider cost:

```sh
python3 -B martian-crb/harness/crb.py run --connection opencode-go --label <label> --authorized-live
python3 -B martian-crb/harness/crb.py adapt --judge-dir .local/martian/judge --label <label> --all-candidates
```

Judge (from `.local/martian/judge/offline`, with `MARTIAN_API_KEY`, `MARTIAN_BASE_URL` and `MARTIAN_MODEL` in its `.env`):

```sh
uv run python -m code_review_benchmark.step2_extract_comments --tool mortis
uv run python -m code_review_benchmark.step2_5_dedup_candidates --tool mortis
uv run python -m code_review_benchmark.step3_judge_comments --tool mortis --dedup-groups results/<model>/dedup_groups.json
```

Repeat the three judge steps with `--tool mortis-all-candidates` for the diagnostic arm. Then score:

```sh
python3 -B martian-crb/harness/crb.py score --martian .local/martian/upstream \
  --evaluations .local/martian/judge/offline/results/<model>/evaluations.json \
  --label <label> --output martian-crb/results/martian-crb-YYYY-MM-DD.json
```

## Comparability

- Compare only with tools judged by the same judge model on the same benchmark commit. The dashboard default judge is Claude Opus 4.5, which retires from the Anthropic API on 2027-01-22. The first run's API organization had no Opus 4.5 access, so it uses Claude Opus 4.6 and rejudges seven published tools (`rejudged_tools` in the protocol) with it. `score` also prints each tool's published Opus 4.5 score to show the judge shift.
- Report precision and recall with F1 and F2. Core F1 is the headline.
- Online-benchmark numbers (for example from Kodus or Greptile) are not comparable with this offline score.
- The published tools reviewed GitHub PRs with a title and description. Mortis reviews a local branch comparison without PR text.
- Models can know the merged upstream PRs. 21 cases come from bug-injected forks.
- A single engine run and a single judge do not measure run-to-run or judge variance.

See the [results](results/README.md) for recorded runs.
