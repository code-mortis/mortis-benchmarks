#!/usr/bin/env python3
"""Score released Mortis Engine on the ReviewBench test set (25 PRs).

Subcommands: prepare, fetch, preview, run, adapt, score. See ../README.md.
The engine only sees fetched Git objects. Golden findings stay in the ReviewBench checkout.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

REVIEWBENCH_REPO = "https://github.com/review-bench/ReviewBench.git"
REVIEWBENCH_COMMIT = "86b8fd643e7bbcf41d1cdddd54cc450a420075d1"
MIRROR_ORG = "review-bench"
HARNESS = Path(__file__).resolve().parent
ROOT = HARNESS.parents[1]
LOCAL = ROOT / ".local" / "reviewbench"
MANIFEST = HARNESS / "manifest.json"
PROTOCOL = json.loads((HARNESS / "protocol.json").read_text())
AGENT = "mortis"


def git(repo, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
                            env=env, text=True, capture_output=True)
    if check and result.returncode:
        raise SystemExit(f"git {' '.join(args)} failed in {repo}:\n{result.stderr}")
    return result.stdout.strip()


def cases_digest(cases):
    return hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()


def load_manifest():
    manifest = json.loads(MANIFEST.read_text())
    if cases_digest(manifest["cases"]) != manifest["cases_sha256"]:
        raise SystemExit("manifest.json cases do not match cases_sha256")
    return manifest


def reviewbench_checkout(path):
    path = Path(path).resolve()
    if git(path, "rev-parse", "HEAD") != REVIEWBENCH_COMMIT:
        raise SystemExit(f"{path} is not at ReviewBench commit {REVIEWBENCH_COMMIT}")
    return path


def fresh(path):
    path = Path(path)
    if path.exists():
        raise SystemExit(f"Refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path, data):
    fresh(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def repo_dir(case):
    return LOCAL / "repos" / case["mirror"]


def mortis_command():
    """The released engine from PyPI, never a local checkout."""
    return ["uvx", "--isolated", "--from", PROTOCOL["engine_package"], "mortis"]


def child_env(state):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["XDG_STATE_HOME"] = str(state)  # isolated history; saved profiles stay in the user config
    return env


def read_report(path):
    text = Path(path).read_text() if Path(path).exists() else ""
    return json.loads(text) if text.strip() else {}


# --- prepare -----------------------------------------------------------------

def prepare(args):
    """Freeze the test set cases from the pinned ReviewBench checkout."""
    rb = reviewbench_checkout(args.reviewbench)
    cases = []
    for entry in json.loads((rb / "corpus/test/test.json").read_text()):
        nwo = entry["nwo"]
        key = f"{nwo.replace('/', '_')}_{entry['pr_number']}-{entry['head'][:8]}"
        if not (rb / "golden" / f"{key}.json").exists():
            raise SystemExit(f"no golden file for {key}")
        cases.append({"id": key, "repo": entry["repo"], "nwo": nwo, "mirror": nwo.replace("/", "_"),
                      "pr_number": entry["pr_number"], "base": entry["base"], "head": entry["head"],
                      "language": entry.get("language"), "files_changed": entry.get("files_changed"),
                      "lines_changed": (entry.get("lines_added") or 0) + (entry.get("lines_removed") or 0)})
    cases.sort(key=lambda c: c["id"])
    write_json(args.output or MANIFEST, {"reviewbench_commit": REVIEWBENCH_COMMIT,
                                         "cases_sha256": cases_digest(cases), "cases": cases})


# --- fetch -------------------------------------------------------------------

def has_commit(repo, sha):
    return git(repo, "rev-parse", "-q", "--verify", f"{sha}^{{commit}}", check=False) == sha


def fetch(_args):
    """Fetch base and head from the review-bench mirror (the judge's copy); upstream only as fallback."""
    for case in load_manifest()["cases"]:
        repo = repo_dir(case)
        if not (repo / ".git").exists():
            repo.mkdir(parents=True, exist_ok=True)
            git(repo, "init", "-q")
        if not all(has_commit(repo, case[k]) for k in ("base", "head")):
            print(f"fetching {case['id']}", flush=True)
            git(repo, "fetch", "--no-tags", "--quiet", f"https://github.com/{MIRROR_ORG}/{case['mirror']}.git",
                case["base"], case["head"], check=False)
        if not all(has_commit(repo, case[k]) for k in ("base", "head")):
            print(f"  mirror lacks a commit; trying upstream {case['nwo']}", flush=True)
            git(repo, "fetch", "--no-tags", "--quiet", f"https://github.com/{case['nwo']}.git", case["base"],
                f"+refs/pull/{case['pr_number']}/head:refs/reviewbench/pr-{case['pr_number']}", check=False)
        for k in ("base", "head"):
            if not has_commit(repo, case[k]):
                raise SystemExit(f"{case['id']}: {k} {case[k]} missing after fetch")
        print(f"ok {case['id']}", flush=True)


# --- preview -----------------------------------------------------------------

def preview(_args):
    """Scope preview with no profile, credential, inference or saved run."""
    out = LOCAL / "preview"
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        env = child_env(f"{tmp}/state")
        env["XDG_CONFIG_HOME"] = f"{tmp}/config"
        for case in load_manifest()["cases"]:
            target = out / f"{case['id']}.json"
            if not target.exists():
                result = subprocess.run([*mortis_command(), "review", "--repo", str(repo_dir(case)),
                                         "--base", case["base"], "--head", case["head"], "--preview",
                                         "--format", "json"], env=env, text=True, capture_output=True)
                fresh(target).write_text(result.stdout)
                (out / f"{case['id']}.meta.json").write_text(json.dumps(
                    {"exit": result.returncode, "stderr": result.stderr[-4000:]}, indent=2))
            meta = json.loads((out / f"{case['id']}.meta.json").read_text())
            report = read_report(target)
            totals = report.get("totals") or {}
            rows.append({"id": case["id"], "exit": meta["exit"], "files_changed": case["files_changed"],
                         "selected": len(report.get("selected_files") or []),
                         "excluded": len(report.get("excluded_files") or []),
                         "errors": len(report.get("errors") or []), "limit_reason": report.get("limit_reason"),
                         "batches": len(report.get("batches") or []), "source_bytes": totals.get("source_bytes"),
                         "diff_bytes": totals.get("diff_bytes")})
    for r in rows:
        if r["exit"] or r["errors"] or r["limit_reason"] or not r["selected"]:
            print("CHECK", r["id"], r["exit"], r["selected"], r["errors"], r["limit_reason"])
    keys = ("files_changed", "selected", "excluded", "errors", "batches", "source_bytes", "diff_bytes")
    totals = {k: sum(r[k] or 0 for r in rows) for k in keys}
    print(json.dumps(totals, indent=2))
    (out / "summary.json").write_text(json.dumps({"cases": rows, "totals": totals}, indent=2, sort_keys=True))


# --- run ---------------------------------------------------------------------

def run(args):
    """Live review of each case through the selected saved connection."""
    if not args.authorized_live:
        raise SystemExit("Live provider runs need --authorized-live (explicit user authorization).")
    cases = [c for c in load_manifest()["cases"] if not args.only or c["id"] in args.only]
    out = LOCAL / "runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    env = child_env(LOCAL / "state" / args.label)

    def one(case):
        meta_path = out / f"{case['id']}.meta.json"
        if meta_path.exists():
            return
        cmd = [*mortis_command(), "review", "--repo", str(repo_dir(case)), "--base", case["base"],
               "--head", case["head"], "--connection", args.connection, "--format", "json",
               *PROTOCOL["engine_flags"]]
        started = time.time()
        with open(fresh(out / f"{case['id']}.json"), "w") as stdout, \
                open(fresh(out / f"{case['id']}.stderr.txt"), "w") as stderr:
            code = subprocess.run(cmd, env=env, stdout=stdout, stderr=stderr).returncode
        meta = {"exit": code, "wall_seconds": round(time.time() - started, 1), "connection": args.connection,
                "engine_package": PROTOCOL["engine_package"]}
        meta_path.write_text(json.dumps(meta, indent=2))
        print(f"{case['id']} exit={code} {meta['wall_seconds']}s", flush=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, cases))


# --- adapt -------------------------------------------------------------------

def findings_file(case, report, meta):
    """One ReviewBench judging-input file. A failed case keeps an empty findings list (failed_case_rule)."""
    findings = []
    for f in report.get("findings") or []:
        start = f.get("start_line") or f.get("end_line") or f.get("inline_line")
        if not (f.get("path") and f.get("content") and start):
            continue
        findings.append({"producer": AGENT, "file": f["path"], "start_line": start,
                         "end_line": max(f.get("end_line") or start, start), "message": f["content"]})
    usage = {}
    if meta.get("wall_seconds") is not None:
        usage["time_in_ms"] = int(meta["wall_seconds"] * 1000)
    if (report.get("usage") or {}).get("total_tokens") is not None:
        usage["total_tokens"] = report["usage"]["total_tokens"]
    data = {"pr": {"repo": case["repo"], "pr_number": case["pr_number"], "base": case["base"], "head": case["head"]},
            "agent": AGENT, "findings": findings}
    return {**data, "usage": usage} if usage else data


def adapt(args):
    """Write ReviewBench findings files for one run under .local/reviewbench/findings/<label>/."""
    runs = LOCAL / "runs" / args.label
    out = fresh(LOCAL / "findings" / args.label)
    out.mkdir()
    empty = []
    for case in load_manifest()["cases"]:
        report = read_report(runs / f"{case['id']}.json")
        meta_path = runs / f"{case['id']}.meta.json"
        meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
        data = findings_file(case, report, meta)
        if not report:
            empty.append(case["id"])
        write_json(out / f"{case['id']}.json", data)
    print(f"wrote {len(load_manifest()['cases'])} findings files to {out}")
    for case_id in empty:
        print("NO REPORT (empty findings, stays in denominators):", case_id)


# --- score -------------------------------------------------------------------

def run_rows(label):
    rows = []
    for case in load_manifest()["cases"]:
        base = LOCAL / "runs" / label / case["id"]
        meta = json.loads(Path(f"{base}.meta.json").read_text()) if Path(f"{base}.meta.json").exists() else {}
        report = read_report(f"{base}.json")
        requests = (report.get("usage") or {}).get("requests") or []
        rows.append({"id": case["id"], "exit": meta.get("exit"), "wall_seconds": meta.get("wall_seconds"),
                     "status": report.get("status"), "workflow_status": report.get("workflow_status"),
                     "findings": len(report.get("findings") or []),
                     "candidates": len(report.get("candidates") or []),
                     "coverage": {k: len(v or []) for k, v in (report.get("coverage") or {}).items()},
                     "errors": len(report.get("errors") or []), "stage_errors": len(report.get("stage_errors") or []),
                     "requests": len(requests),
                     "consumption_unknown": sum(bool(q.get("consumption_unknown")) for q in requests),
                     "total_tokens": (report.get("usage") or {}).get("total_tokens"),
                     "provider": report.get("provider"), "model": report.get("model"),
                     "report_sha256": sha256(f"{base}.json") if report else None})
    return rows


def score(args):
    """Record one judged run with its engine, input and judge provenance."""
    results_path = Path(args.results)
    results = json.loads(results_path.read_text())
    rows = run_rows(args.label)
    write_json(args.output, {
        "suite": "reviewbench", "date": time.strftime("%Y-%m-%d"),
        "evidence": "live engine run (released package), live LLM judge, offline ReviewBench judging CLI",
        "inputs": {"reviewbench_repo": REVIEWBENCH_REPO, "reviewbench_commit": REVIEWBENCH_COMMIT,
                   "set": "test", "manifest_sha256": sha256(MANIFEST), "cases": len(rows)},
        "harness": {"revision": git(ROOT, "rev-parse", "HEAD"),
                    "working_tree_changes": bool(git(ROOT, "status", "--porcelain", "--", "reviewbench"))},
        "engine": {"package": PROTOCOL["engine_package"], "flags": PROTOCOL["engine_flags"],
                   "version": subprocess.run([*mortis_command(), "--version"], text=True,
                                             capture_output=True).stdout.strip()},
        "judge": {"results_sha256": sha256(results_path), "eval_config": results.get("eval_config")},
        "runs": rows,
        "totals": {"requests": sum(r["requests"] for r in rows),
                   "consumption_unknown": sum(r["consumption_unknown"] for r in rows),
                   "findings": sum(r["findings"] for r in rows),
                   "exit_codes": {str(c): sum(r["exit"] == c for r in rows) for c in {r["exit"] for r in rows}}},
        "judge_results": {k: v for k, v in results.items() if k != "eval_config"},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--reviewbench", required=True)
    p.add_argument("--output")
    sub.add_parser("fetch")
    sub.add_parser("preview")
    p = sub.add_parser("run")
    p.add_argument("--connection", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--jobs", type=int, default=PROTOCOL["jobs"])
    p.add_argument("--only", nargs="*")
    p.add_argument("--authorized-live", action="store_true")
    p = sub.add_parser("adapt")
    p.add_argument("--label", required=True)
    p = sub.add_parser("score")
    p.add_argument("--results", required=True, help="results.json written by `npm run judge`")
    p.add_argument("--label", required=True)
    p.add_argument("--output", required=True)
    args = parser.parse_args()
    {"prepare": prepare, "fetch": fetch, "preview": preview, "run": run, "adapt": adapt, "score": score}[
        args.command](args)


if __name__ == "__main__":
    main()
