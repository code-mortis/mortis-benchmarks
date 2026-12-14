"""Offline miss analysis of saved ReviewBench runs (no provider calls, read-only).

Run from the mortis-benchmarks root:  python3 -I <this file>
Writes q1_rows.json and q2_items.json to .local/reviewbench/miss-analysis/ (ignored: they hold golden data).
"""
import collections
import json
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "reviewbench" / "harness"))
import rb  # noqa: E402

OUT = Path(__file__).resolve().parents[3] / ".local" / "reviewbench" / "miss-analysis"
LABELS = ["dev-726e949-timing-a", "dev-726e949-timing-b",
          "dev-5baa9d7-independent-a", "dev-5baa9d7-independent-b"]
READ_LINES = 400  # engine MAX_READ_LINES per read excerpt (review/engine.py:34)
TASK = re.compile(r"^(pr:[0-9a-f]{32})(:discovery:2)?(?::unit:[0-9a-f]{16})?:round:(\d+)$")  # :unit: = split-units recovery (engine.py:652)
FILE_TOKEN = re.compile(r"[\w./-]*\w\.(?:py|toml|json|ya?ml|ts|tsx|js|jsx|mjs|cjs|go|kt|kts|java|rb|rs|swift|"
                        r"cs|md|lock|gradle|xml|cfg|ini|sql|sh|html|css|scss|vue|php|c|h|cpp|txt|env|gemspec|"
                        r"csproj|props|targets|sln|mod|sum)\b")
# The baseline arm sends no PR title/description to the engine (rb.py docstring), so these need outside input.
PR_TEXT = re.compile(r"PR description|PR title|description (?:states|says|claims)", re.I)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout


_tree, _lines = {}, {}


def tree(case):
    if case["id"] not in _tree:
        _tree[case["id"]] = git(rb.repo_dir(case), "ls-tree", "-r", "--name-only", case["head"]).splitlines()
    return _tree[case["id"]]


def line_count(case, path):
    key = (case["id"], path)
    if key not in _lines:
        text = git(rb.repo_dir(case), "cat-file", "-p", f"{case['head']}:{path}")
        _lines[key] = len(text.splitlines()) if text else None
    return _lines[key]


def history_db(label, run_id):
    for db in (rb.LOCAL / "state" / label / "mortis").glob("*/history.sqlite3"):
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        if con.execute("select 1 from runs where id=?", (run_id,)).fetchone():
            return con
        con.close()
    return None


def batches_of(con):
    """batch key -> {units: set(unit keys), reads: [(path, s, e)], searches: [symbol]} from analysis attempts."""
    out = collections.defaultdict(lambda: {"units": set(), "reads": [], "searches": [], "rounds": 0})
    for task, result in con.execute("select task, result from attempts where stage='analysis'"):
        m = TASK.match(task)
        if not m or not result:
            continue
        b = out[m[1]]
        b["rounds"] += 1
        data = json.loads(result)
        for call in data.get("tool_calls") or []:
            args = call.get("arguments") or {}
            if call.get("name") == "read_source" and args.get("path"):
                s = int(args.get("start_line") or 1)
                e = int(args.get("end_line") or s)
                b["reads"].append((args["path"], s, min(e, s + READ_LINES * 10 - 1)))
            elif call.get("name") == "search_source":
                b["searches"].append(args.get("symbol"))
        output = data.get("output")
        if isinstance(output, dict):
            b["units"].update(output.get("completed_units") or [])
    return out


def mentioned_files(case, golden):
    """Repository files other than the golden file named in the golden message or justification."""
    text = " ".join(filter(None, (golden.get("message"), golden.get("tp_fp_justification"))))
    files, paths = set(), tree(case)
    for token in set(FILE_TOKEN.findall(text)):
        token = token.strip("./")
        hits = [p for p in paths if p == token or p.endswith("/" + token)]
        if len(hits) > 3:  # ambiguous basename (e.g. index.ts); keep only exact path matches
            hits = [p for p in hits if p == token]
        files.update(h for h in hits if h != golden["file"])
    return sorted(files)


def overlap(s1, e1, s2, e2):
    return s1 <= e2 and s2 <= e1


def classify(case, golden, report, batches):
    path, gs, ge = golden["file"], golden["start_line"], golden["end_line"]
    units = report.get("units") or []
    file_units = [u for u in units if u["path"] == path]
    info = {"file_lines": line_count(case, path), "file_units": len(file_units)}
    if not file_units:
        info["mentioned"] = mentioned_files(case, golden)
        # Could the model still have read the golden lines via a tool call in any batch?
        info["golden_read"] = any(p == path and overlap(s, e, gs, ge) for b in batches.values() for p, s, e in b["reads"])
        return "C", info
    done = [u for u in file_units if u.get("status") == "completed"]
    hit = [u for u in done if overlap(u["start_line"], u["end_line"], gs, ge)]
    info["unit_ranges"] = [(u["start_line"], u["end_line"], u.get("status")) for u in file_units]
    covered = set()
    for u in hit:
        covered.update(range(max(gs, u["start_line"]), min(ge, u["end_line"]) + 1))
    info["golden_lines_carried"] = len(covered) / (ge - gs + 1)
    if not hit:
        info["golden_read"] = any(p == path and overlap(s, e, gs, ge) for b in batches.values() for p, s, e in b["reads"])
        return "B", info
    # The batch(es) that carried the golden unit(s): request units and tool reads.
    keys = {u["key"] for u in hit}
    mine = [b for b in batches.values() if b["units"] & keys]
    info["batches"] = len(mine)
    if not mine:
        return "E", {**info, "why": "no history batch lists the golden unit"}
    batch_units = set().union(*(b["units"] for b in mine))
    batch_paths = {u["path"] for u in units if u["key"] in batch_units}
    reads = [r for b in mine for r in b["reads"]]
    info["batch_files"] = len(batch_paths)
    info["reads"] = len(reads)
    info["searches"] = sum(len(b["searches"]) for b in mine)
    info["read_other_files"] = sorted({p for p, _, _ in reads if p != path})
    mentioned = mentioned_files(case, golden)
    info["mentioned"] = mentioned
    info["mentioned_in_request"] = [m for m in mentioned if m in batch_paths]
    info["mentioned_read"] = [m for m in mentioned if any(p == m for p, _, _ in reads)]
    info["mentioned_reviewed_elsewhere"] = [m for m in mentioned if m not in batch_paths and
                                            any(u["path"] == m for u in units)]
    missing = [m for m in mentioned if m not in info["mentioned_in_request"] and m not in info["mentioned_read"]]
    info["mentioned_missing"] = missing
    info["needs_pr_text"] = bool(PR_TEXT.search(golden.get("message") or ""))
    return ("D" if missing or info["needs_pr_text"] else "A"), info


def miss_rows(label):
    details = rb.judged(label)
    rows, q2 = [], []
    for case in rb.select_cases("dev"):
        if case["id"] not in details:
            continue
        covered = {i for c in details[case["id"]]["candidate_findings"] for i in c.get("covered_golden_indices") or []}
        report = rb.read_report(rb.LOCAL / "runs" / label / f"{case['id']}.json")
        package = rb.read_meta(rb.LOCAL / "runs" / label / f"{case['id']}.meta.json").get("engine_package", "")
        preview = rb.read_report(rb.preview_dir(package, "baseline") / f"{case['id']}.json")
        reasons = {x.get("path"): x.get("reason") for x in preview.get("excluded_files") or []}
        con = history_db(label, report.get("run_id"))
        batches = batches_of(con) if con else {}
        rounds = collections.Counter()
        if con:
            for (task,) in con.execute("select task from attempts where stage='assessment'"):
                rounds[task.rsplit(":", 1)[0]] += 1
        for index, golden in enumerate(rb.golden_findings(case["id"])):
            if golden.get("tp_fp") != "tp":
                continue
            cause = rb.miss_cause(golden, index, covered, report, reasons)
            if cause == "covered":
                continue
            cls, info = classify(case, golden, report, batches) if con else ("E", {"why": "no history"})
            rows.append({"label": label, "pr": case["id"], "index": index, "file": golden["file"],
                         "lines": [golden["start_line"], golden["end_line"]], "cause": cause,
                         "context": golden.get("context_required"), "scope": golden.get("scope"),
                         "category": golden.get("category"), "q1": cls, **info})
            if cause.startswith("candidate_nearby"):
                verdict = cause.rsplit("_", 1)[1]
                for c in report.get("candidates") or []:
                    snap, res = c.get("snapshot") or {}, c.get("result") or {}
                    if res.get("verdict") == verdict and rb.nearby(golden, snap):
                        q2.append({"label": label, "pr": case["id"], "index": index, "cause": cause,
                                   "golden": golden.get("message"), "golden_scope": golden.get("scope"),
                                   "golden_lines": [golden["start_line"], golden["end_line"]],
                                   "candidate": c["id"], "cand_lines": [snap.get("start_line"), snap.get("end_line")],
                                   "content": snap.get("content"), "verdict": res.get("verdict"),
                                   "relationship": res.get("relationship"), "explanation": res.get("explanation"),
                                   "changed_conditions": res.get("changed_conditions"),
                                   "assessment_rounds": rounds.get(c["id"], 0)})
        if con:
            con.close()
    return rows, q2


def main():
    rows, q2 = [], []
    for label in LABELS:
        r, q = miss_rows(label)
        rows += r
        q2 += q
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "q1_rows.json").write_text(json.dumps(rows, indent=1))
    (OUT / "q2_items.json").write_text(json.dumps(q2, indent=1))
    print(len(rows), "misses;", len(q2), "nearby rejected/uncertain candidate pairs")


if __name__ == "__main__":
    main()
