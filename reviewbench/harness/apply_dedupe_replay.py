"""Write derived run labels whose findings apply the merge groups of a dedupe_replay.py result.

Usage: python3 -B reviewbench/harness/apply_dedupe_replay.py <replay.json> <suffix>
For each replayed label L it writes .local/reviewbench/runs/L-<suffix>/, copying every case report and meta
file, and removes the findings that each returned group merges away: the engine's rule keeps the most severe
finding (critical, high, medium, low, then other) and, on a tie, the first in report order. Then run
`rb.py adapt` and the judge on the derived label. No provider is called.
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rb  # noqa: E402

RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def merged_away(findings, groups):
    position = {item["id"]: index for index, item in enumerate(findings)}
    severity = {item["id"]: item.get("severity") for item in findings}
    drop = set()
    for members in groups:
        kept = min(members, key=lambda member: (RANK.get(severity[member], len(RANK)), position[member]))
        drop |= set(members) - {kept}
    return drop


def main():
    replay, suffix = json.loads(Path(sys.argv[1]).read_text()), sys.argv[2]
    groups = {}
    for cluster in replay["clusters"]:
        groups.setdefault((cluster["label"], cluster["case"]), []).extend(cluster["groups"])
    for label in replay["summary"]["labels"]:
        source, target = rb.LOCAL / "runs" / label, rb.LOCAL / "runs" / f"{label}-{suffix}"
        target.mkdir(parents=True, exist_ok=False)
        removed = 0
        for case_id in rb.PROTOCOL["subsets"]["dev"]:
            for extension in (".meta.json", ".stderr.txt"):
                if (source / f"{case_id}{extension}").exists():
                    shutil.copy2(source / f"{case_id}{extension}", target / f"{case_id}{extension}")
            report = rb.read_report(source / f"{case_id}.json")
            drop = merged_away(report.get("findings") or [], groups.get((label, case_id), []))
            removed += len(drop)
            report["findings"] = [item for item in report.get("findings") or [] if item["id"] not in drop]
            (target / f"{case_id}.json").write_text(json.dumps(report))
        print(f"{label}-{suffix}: removed {removed} findings")


if __name__ == "__main__":
    main()
