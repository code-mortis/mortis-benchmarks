# Miss analysis (offline)

Scripts behind `mortis-engine/docs/review-latency/21-missed-defects.md`: why the ReviewBench `dev` runs
missed golden defects. They read saved runs, judge output and run histories read-only, and Git objects
of the fetched repositories. They call no provider, engine or judge.

Run from the repository root, after the runs in `analyze.LABELS` are judged:

```sh
python3 -I reviewbench/harness/miss_analysis/analyze.py    # Q1/Q2 rows
python3 -I reviewbench/harness/miss_analysis/tables.py     # tables.md
python3 -I reviewbench/harness/miss_analysis/followup.py   # context-package coverage and second-look origin
```

Output goes to `.local/reviewbench/miss-analysis/` (ignored), because the rows hold golden text.
`tables.py` (`D_NOT_NEEDED`, `Q2`) and `followup.py` (`NEEDED`) hold the manual judgments of one
reviewer: which file a golden defect needs, and whether a rejected candidate described it.
