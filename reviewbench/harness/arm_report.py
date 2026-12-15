"""Offline per-label report of a judged ReviewBench run (no provider, engine or judge calls; read-only).

Run from the mortis-benchmarks root:  python3 -I reviewbench/harness/arm_report.py LABEL [LABEL ...]

Prints, for each label: golden TPs covered, micro grounded precision, golden TPs covered by more than one
finding, testing golden TPs, the 12 dev testing targets of arms_note_2026_12_14 that the findings cover,
median and summed case wall time, known tokens and requests with unknown consumption, candidates,
test-coverage candidates with more than one assessment round, and file errors grouped by code.
When the judge did not finish (no results.details.json), it scores the PRs in results.checkpoint.json and says so.
Cases are the PRs saved under .local/reviewbench/runs/LABEL, so dev and holdout labels both work.
"""
import collections
import glob
import json
import re
import sqlite3
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "reviewbench" / "harness"))
import rb  # noqa: E402

TARGETS = [("AA-Factory", 3), ("AA-Factory", 4), ("AA-Factory", 6), ("Marvell-Consulting", 0), ("Marvell-Consulting", 5),
           ("Marvell-Consulting", 6), ("PierreJanineh", 9), ("brexhq_CrabTrap", 6), ("brexhq_CrabTrap", 15),
           ("brexhq_CrabTrap", 22), ("brexhq_CrabTrap", 23), ("sdsykes_fastimage", 26)]


def judge_details(label):
    base = rb.LOCAL / "scoring" / label
    if (base / "results.details.json").exists():
        return rb.judged(label), "complete"
    ck = base / "results.checkpoint.json"
    if not ck.exists():
        return {}, "not judged"
    rows = json.loads(ck.read_text())["details"]
    rows = rows if isinstance(rows, list) else list(rows.values())
    return {e["pr_key"]: e for e in rows}, "checkpoint only"


def report(label):
    reports = {Path(p).stem: rb.read_report(Path(p)) for p in glob.glob(str(rb.LOCAL / "runs" / label / "*.json"))
               if not p.endswith(".meta.json")}
    details, judge = judge_details(label)
    out = {"label": label, "cases": len(reports), "judge": judge, "judged_cases": len(details)}
    if details:
        goldens = {c: rb.golden_findings(c) for c in details}
        tps = {(c, i) for c, g in goldens.items() for i, x in enumerate(g) if x.get("tp_fp") == "tp"}
        testing = {(c, i) for c, i in tps if goldens[c][i].get("category") == "testing"}
        cov = {(pr, i) for pr, e in details.items() for f in e["candidate_findings"]
               for i in f.get("covered_golden_indices") or []} & tps
        st = collections.Counter(f["status"] for e in details.values() for f in e["candidate_findings"])
        targets = {(c, i) for p, i in TARGETS for c in details if c.startswith(p)}
        out.update(golden=f"{len(cov)} of {len(tps)}", precision=round(st["matched_tp"] / max(1, st["matched_tp"] + st["matched_fp"]), 3),
                   duplicates=rb.duplicate_hits(details)["goldens"], testing=f"{len(cov & testing)} of {len(testing)}",
                   targets=len(cov & targets) if targets else None)
    walls = [r["elapsed_seconds"] for r in reports.values() if r]
    tokens = unknown = 0
    tc, errors = {}, collections.Counter()
    for r in filter(None, reports.values()):
        for q in r["usage"]["requests"]:
            unknown += bool(q.get("consumption_unknown"))
            tokens += (q.get("usage") or {}).get("total_tokens") or 0
        tc.update({c["id"]: 0 for c in r["candidates"] if c["snapshot"].get("category") == "test-coverage"})
        errors.update(re.sub(r"_\d+$", "", e.get("message", "")) for e in r["errors"])
    for db in glob.glob(str(rb.LOCAL / "state" / label / "mortis" / "*" / "history.sqlite3")):
        for (task,) in sqlite3.connect(f"file:{db}?mode=ro", uri=True).execute("select task from attempts where stage='assessment'"):
            cid, rnd = task.rsplit(":", 1)
            if cid in tc and rnd.isdigit() and int(rnd) > 0:
                tc[cid] = 1
    out.update(median_wall_s=round(statistics.median(walls), 1) if walls else None, sum_wall_h=round(sum(walls) / 3600, 2),
               known_tokens_m=round(tokens / 1e6, 2), unknown_requests=unknown,
               candidates=sum(len(r["candidates"]) for r in reports.values() if r),
               test_coverage_multi_round=f"{sum(tc.values())} of {len(tc)}", file_errors=dict(errors.most_common()))
    return out


if __name__ == "__main__":
    for label in sys.argv[1:]:
        print(json.dumps(report(label), indent=1))
