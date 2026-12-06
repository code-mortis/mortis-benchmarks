#!/usr/bin/env python3
"""Score Mortis Engine on the Martian Code Review Bench offline set.

Subcommands: prepare, fetch, preview, run, adapt, score. See ../README.md.
Golden comments never reach the engine: it only sees the fetched Git objects.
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

MARTIAN_REPO = "https://github.com/withmartian/code-review-benchmark.git"
MARTIAN_COMMIT = "23a35d0d64f7de5a68e5679da08414e0edacea9b"
HARNESS = Path(__file__).resolve().parent
ROOT = HARNESS.parents[1]
LOCAL = ROOT / ".local" / "martian"
MANIFEST = HARNESS / "manifest.json"
PROTOCOL = json.loads((HARNESS / "protocol.json").read_text())
TOOL = "mortis"
PROFILES = {
    "strict": {"bug", "security", "concurrency", "data", "api"},
    "core": {"bug", "security", "concurrency", "data", "api", "perf", "test_gap", "doc_defect"},
    "all": {"bug", "security", "concurrency", "data", "api", "perf", "test_gap", "doc_defect",
            "style", "speculative"},
}


def git(repo, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(repo), *args],
                            env=env, text=True, capture_output=True)
    if check and result.returncode:
        raise SystemExit(f"git {' '.join(args)} failed in {repo}:\n{result.stderr}")
    return result.stdout.strip()


def load_manifest():
    manifest = json.loads(MANIFEST.read_text())
    digest = hashlib.sha256(json.dumps(manifest["cases"], sort_keys=True).encode()).hexdigest()
    if digest != manifest["cases_sha256"]:
        raise SystemExit("manifest.json cases do not match cases_sha256")
    return manifest


def martian_checkout(path):
    path = Path(path).resolve()
    if git(path, "rev-parse", "HEAD") != MARTIAN_COMMIT:
        raise SystemExit(f"{path} is not at Martian commit {MARTIAN_COMMIT}")
    return path


def fresh(path):
    path = Path(path)
    if path.exists():
        raise SystemExit(f"Refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path, data):
    fresh(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def case_id(owner_repo, number):
    return f"{owner_repo.replace('/', '__')}__{number}"


def repo_dir(case):
    return LOCAL / "repos" / case["owner_repo"].replace("/", "__")


def mortis_bin():
    engine = os.environ.get("MORTIS_ENGINE")
    if not engine:
        raise SystemExit("Set MORTIS_ENGINE to the absolute path of a Mortis Engine checkout with .venv")
    return Path(engine) / ".venv" / "bin" / "mortis", Path(engine)


# --- prepare -----------------------------------------------------------------

def prepare(args):
    """Freeze the 50 cases with the base and head SHAs that the published tools reviewed."""
    martian = martian_checkout(args.martian)
    data = json.loads((martian / "offline/results/benchmark_data.json").read_text())
    cases = []
    for url, entry in sorted(data.items()):
        owner_repo, number = url.removeprefix("https://github.com/").split("/pull/")
        pr = json.loads(subprocess.run(["gh", "api", f"repos/{owner_repo}/pulls/{number}"],
                                       check=True, text=True, capture_output=True).stdout)
        cases.append({"id": case_id(owner_repo, number), "golden_url": url, "owner_repo": owner_repo,
                      "number": int(number), "source_repo": entry["source_repo"],
                      "base_sha": pr["base"]["sha"], "head_sha": pr["head"]["sha"],
                      "changed_files": pr["changed_files"], "golden_count": len(entry["golden_comments"])})
    digest = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    write_json(args.output or MANIFEST, {"martian_commit": MARTIAN_COMMIT, "cases_sha256": digest,
                                         "cases": cases})


# --- fetch -------------------------------------------------------------------

def fetch(_args):
    """Fetch each case's base commit and PR head into one plain repository per source repo."""
    groups = {}
    for case in load_manifest()["cases"]:
        groups.setdefault(case["owner_repo"], []).append(case)
    for owner_repo, cases in sorted(groups.items()):
        repo = repo_dir(cases[0])
        if not (repo / ".git").exists():
            repo.mkdir(parents=True, exist_ok=True)
            git(repo, "init", "-q")
        missing = [c for c in cases if not all(has_commit(repo, c[key]) for key in ("base_sha", "head_sha"))]
        if missing:
            refspecs = []
            for c in missing:
                refspecs += [c["base_sha"], f"+refs/pull/{c['number']}/head:refs/martian/pr-{c['number']}"]
            print(f"fetching {owner_repo}: {len(missing)} cases", flush=True)
            git(repo, "fetch", "--no-tags", "--quiet", f"https://github.com/{owner_repo}.git", *refspecs)
        for c in cases:
            for key in ("base_sha", "head_sha"):
                if not has_commit(repo, c[key]):
                    raise SystemExit(f"{c['id']}: {key} {c[key]} missing after fetch")
        print(f"ok {owner_repo}", flush=True)


def has_commit(repo, sha):
    return git(repo, "rev-parse", "-q", "--verify", f"{sha}^{{commit}}", check=False) == sha


# --- preview -----------------------------------------------------------------

def preview(args):
    """Scope preview with no profile, credential, inference or saved run."""
    mortis, _ = mortis_bin()
    out = LOCAL / "preview"
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(XDG_CONFIG_HOME=f"{tmp}/config", XDG_STATE_HOME=f"{tmp}/state")
        for case in load_manifest()["cases"]:
            target = out / f"{case['id']}.json"
            if not target.exists():
                result = subprocess.run([str(mortis), "review", "--repo", str(repo_dir(case)),
                                         "--base", case["base_sha"], "--head", case["head_sha"],
                                         "--preview", "--format", "json"], env=env, text=True, capture_output=True)
                fresh(target).write_text(result.stdout)
                (out / f"{case['id']}.meta.json").write_text(json.dumps(
                    {"exit": result.returncode, "stderr": result.stderr[-4000:]}, indent=2))
            meta = json.loads((out / f"{case['id']}.meta.json").read_text())
            report = json.loads(target.read_text() or "{}")
            rows.append(preview_row(case, meta, report))
    summary = {"cases": rows, "totals": {key: sum(r[key] or 0 for r in rows) for key in
                                         ("changed_files", "selected", "excluded", "errors", "batches",
                                          "source_bytes", "diff_bytes")}}
    print(json.dumps(summary["totals"], indent=2))
    for r in rows:
        if r["exit"] or r["errors"] or r["limit_reason"] or not r["selected"]:
            print("CHECK", r["id"], r["exit"], r["selected"], r["errors"], r["limit_reason"])
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True))


def preview_row(case, meta, report):
    totals = report.get("totals") or {}
    excluded = report.get("excluded_files") or []
    reasons = {}
    for item in excluded:
        reasons[item.get("reason")] = reasons.get(item.get("reason"), 0) + 1
    return {"id": case["id"], "exit": meta["exit"], "changed_files": case["changed_files"],
            "selected": len(report.get("selected_files") or []), "excluded": len(excluded),
            "excluded_reasons": reasons, "errors": len(report.get("errors") or []),
            "limit_reason": report.get("limit_reason"), "batches": len(report.get("batches") or []),
            "source_bytes": totals.get("source_bytes"), "diff_bytes": totals.get("diff_bytes")}


# --- run ---------------------------------------------------------------------

def run(args):
    """Live review of each case through the selected shared connection."""
    if not args.authorized_live:
        raise SystemExit("Live provider runs need --authorized-live (explicit user authorization).")
    mortis, _ = mortis_bin()
    cases = [c for c in load_manifest()["cases"] if not args.only or c["id"] in args.only]
    out = LOCAL / "runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["XDG_STATE_HOME"] = str(LOCAL / "state")  # isolated history; saved profiles stay in the user config
    if args.prompt_variant or args.assessment_variant or args.isolated_state:
        # Separate history, so assessment never compares with candidates from other runs.
        env["XDG_STATE_HOME"] = str(LOCAL / "state-arms" / args.label)
    settings = PROTOCOL["engine_flags"] + (["--second-pass"] if args.second_pass else [])
    launcher = [str(mortis)]
    if args.sensitivity or args.prompt_variant or args.assessment_variant:  # experiment arms only; the protocol headline uses the defaults
        if args.sensitivity:
            env["CRB_REVIEW_OVERRIDES"] = json.dumps({"review_sensitivity": args.sensitivity})
        if args.prompt_variant:
            env["CRB_PROMPT_VARIANT"] = args.prompt_variant
        if args.assessment_variant:
            env["CRB_ASSESSMENT_VARIANT"] = args.assessment_variant
        launcher = [str(mortis.with_name("python")), "-B", str(Path(__file__).with_name("mortis_with.py"))]

    def one(case):
        meta_path = out / f"{case['id']}.meta.json"
        if meta_path.exists():
            return
        cmd = [*launcher, "review", "--repo", str(repo_dir(case)), "--base", case["base_sha"],
               "--head", case["head_sha"], "--connection", args.connection, "--format", "json", *settings]
        started = time.time()
        with open(fresh(out / f"{case['id']}.json"), "w") as stdout, \
                open(fresh(out / f"{case['id']}.stderr.txt"), "w") as stderr:
            code = subprocess.run(cmd, env=env, stdout=stdout, stderr=stderr).returncode
        meta = {"exit": code, "wall_seconds": round(time.time() - started, 1), "connection": args.connection,
                "second_pass": args.second_pass, "sensitivity": args.sensitivity,
                "prompt_variant": args.prompt_variant,
                "assessment_variant": args.assessment_variant}
        meta_path.write_text(json.dumps(meta, indent=2))
        print(f"{case['id']} exit={code} {meta['wall_seconds']}s", flush=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, cases))


# --- adapt -------------------------------------------------------------------

def review_comments(report):
    created = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return [{"path": f.get("path"), "line": f.get("inline_line") or f.get("end_line"),
             "body": f["content"], "created_at": created} for f in report.get("findings") or []]


def candidate_comments(report):
    """Diagnostic arm: every assessed candidate, including rejected ones."""
    rows = []
    for c in report.get("candidates") or []:
        finding = c.get("snapshot") or {}
        if finding.get("content"):
            rows.append({"path": finding.get("path"), "line": finding.get("inline_line") or finding.get("end_line"),
                         "body": finding["content"], "created_at": None})
    return rows


def adapt(args):
    """Add Mortis reviews to the judge working copy of benchmark_data.json."""
    judge = martian_checkout(args.judge_dir)
    data_path = judge / "offline/results/benchmark_data.json"
    data = json.loads(data_path.read_text())
    runs = LOCAL / "runs" / args.label
    tools = {args.tool: review_comments, f"{args.tool}-all-candidates": candidate_comments}
    if not args.all_candidates:
        tools.pop(f"{args.tool}-all-candidates")
    for case in load_manifest()["cases"]:
        entry = data[case["golden_url"]]
        path = runs / f"{case['id']}.json"
        text = path.read_text() if path.exists() else ""
        report = json.loads(text) if text.strip() else {}
        for tool, build in tools.items():
            if any(r["tool"] == tool for r in entry["reviews"]):
                raise SystemExit(f"{case['id']} already has a {tool} review")
            entry["reviews"].append({"tool": tool, "repo_name": case["source_repo"],
                                     "pr_url": case["golden_url"], "review_comments": build(report)})
    data_path.write_text(json.dumps(data, indent=2))
    print(f"added {', '.join(tools)} reviews to {data_path}")


# --- score -------------------------------------------------------------------

def golden_categories(martian):
    lookup = {}
    for path in sorted((martian / "offline/golden_comments").glob("*.json")):
        for entry in json.loads(path.read_text()):
            for gc in entry.get("comments", []):
                if gc.get("comment") and gc.get("category"):
                    lookup[gc["comment"]] = gc["category"]
    return lookup


def fbeta(precision, recall, beta):
    b2 = beta * beta
    denominator = b2 * precision + recall
    return (1 + b2) * precision * recall / denominator if denominator else 0.0


def score_tools(evaluations, categories, profile, tools=None):
    """Same arithmetic as Martian analysis/score_profiles.py at MARTIAN_COMMIT."""
    allowed = PROFILES[profile]
    totals = {}
    for pr_evals in evaluations.values():
        for tool, ev in pr_evals.items():
            if (tools and tool not in tools) or ev.get("skipped"):
                continue
            t = totals.setdefault(tool, {"tp": 0, "fp": 0, "fn": 0, "prs": 0})
            category = lambda item: item.get("category") or categories.get(item.get("golden_comment", ""), "")  # noqa: E731
            t["tp"] += sum(1 for item in ev.get("true_positives", []) if category(item) in allowed)
            t["fn"] += sum(1 for item in ev.get("false_negatives", []) if category(item) in allowed)
            t["fp"] += ev.get("fp", 0)
            t["prs"] += 1
    results = {}
    for tool, t in totals.items():
        p = t["tp"] / (t["tp"] + t["fp"]) if t["tp"] + t["fp"] else 0.0
        r = t["tp"] / (t["tp"] + t["fn"]) if t["tp"] + t["fn"] else 0.0
        results[tool] = {**t, "precision": round(p, 4), "recall": round(r, 4),
                         "f1": round(fbeta(p, r, 1), 4), "f2": round(fbeta(p, r, 2), 4)}
    return results


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_rows(label):
    rows = []
    for case in load_manifest()["cases"]:
        base = LOCAL / "runs" / label / case["id"]
        meta = json.loads(Path(f"{base}.meta.json").read_text()) if Path(f"{base}.meta.json").exists() else {}
        text = Path(f"{base}.json").read_text() if Path(f"{base}.json").exists() else ""
        report = json.loads(text) if text.strip() else {}
        requests = (report.get("usage") or {}).get("requests") or []
        stages, unknown = {}, 0
        tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
        for q in requests:
            stages[q["stage"]] = stages.get(q["stage"], 0) + 1
            unknown += bool(q.get("consumption_unknown"))
            u = q.get("usage") or {}
            for key, field in (("input", "input_tokens"), ("output", "output_tokens"),
                               ("reasoning", "reasoning_tokens"), ("cache_read", "cache_read_tokens")):
                tokens[key] += u.get(field) or 0
        coverage = report.get("coverage") or {}
        rows.append({"id": case["id"], "exit": meta.get("exit"), "wall_seconds": meta.get("wall_seconds"),
                     "status": report.get("status"), "workflow_status": report.get("workflow_status"),
                     "run_id": report.get("run_id"), "findings": len(report.get("findings") or []),
                     "candidates": len(report.get("candidates") or []),
                     "coverage": {k: len(v or []) for k, v in coverage.items()},
                     "excluded_files": len(report.get("excluded_files") or []),
                     "errors": len(report.get("errors") or []), "stage_errors": len(report.get("stage_errors") or []),
                     "requests": len(requests), "requests_by_stage": stages, "consumption_unknown": unknown,
                     "tokens": tokens, "total_tokens": (report.get("usage") or {}).get("total_tokens"),
                     "provider": report.get("provider"), "model": report.get("model"),
                     "report_sha256": sha256(f"{base}.json") if text.strip() else None})
    return rows


def score(args):
    martian = martian_checkout(args.martian)
    categories = golden_categories(martian)
    reference = json.loads((martian / "offline/results" / args.judge / "evaluations.json").read_text())
    candidate_path = Path(args.evaluations)
    candidate = json.loads(candidate_path.read_text())
    ours = {url: {t: ev for t, ev in tools.items() if t.startswith(TOOL)} for url, tools in candidate.items()}
    same_judge, published = {}, {}
    for profile in PROFILES:
        same_judge[profile] = score_tools(candidate, categories, profile,
                                          set(PROTOCOL["rejudged_tools"]) | {t for v in ours.values() for t in v})
        published[profile] = score_tools(reference, categories, profile, set(PROTOCOL["reference_tools"]))
    print(f"Same judge ({args.judge_model}), Core profile:")
    for tool, s in sorted(same_judge["core"].items(), key=lambda kv: -kv[1]["f1"]):
        old = published["core"].get(tool)
        shift = f"  published {args.judge} F1={old['f1']*100:5.1f}" if old else ""
        print(f"  {tool:24s} P={s['precision']*100:5.1f} R={s['recall']*100:5.1f} F1={s['f1']*100:5.1f} "
              f"F2={s['f2']*100:5.1f} TP={s['tp']} FP={s['fp']} FN={s['fn']} PRs={s['prs']}{shift}")
    scores = {"same_judge": same_judge, "published_reference": published}
    if not args.output:
        return
    _, engine = mortis_bin()
    rows = run_rows(args.label)
    per_pr = {url: {t: {k: ev.get(k) for k in ("tp", "fp", "fn", "precision", "recall", "total_candidates")}
                    for t, ev in tools.items()} for url, tools in ours.items()}
    write_json(args.output, {
        "suite": "martian-crb", "date": time.strftime("%Y-%m-%d"),
        "evidence": "live engine run, live LLM judge",
        "inputs": {"martian_repo": MARTIAN_REPO, "martian_commit": MARTIAN_COMMIT,
                   "manifest_sha256": sha256(MANIFEST), "cases": len(rows)},
        "harness": {"revision": git(ROOT, "rev-parse", "HEAD"),
                    "working_tree_changes": bool(git(ROOT, "status", "--porcelain", "--", "martian-crb"))},
        "engine": {"revision": git(engine, "rev-parse", "HEAD"),
                   "version": subprocess.run([str(engine / ".venv/bin/mortis"), "--version"], text=True,
                                             capture_output=True).stdout.strip(),
                   "flags": PROTOCOL["engine_flags"]},
        "judge": {"model": args.judge_model, "published_reference_dir": args.judge, "note": PROTOCOL["judge_note"],
                  "rejudged_tools": PROTOCOL["rejudged_tools"], "evaluations_sha256": sha256(candidate_path),
                  "steps": ["step2_extract_comments", "step2_5_dedup_candidates", "step3_judge_comments"]},
        "runs": rows,
        "totals": {"requests": sum(r["requests"] for r in rows),
                   "consumption_unknown": sum(r["consumption_unknown"] for r in rows),
                   "tokens": {k: sum(r["tokens"][k] for r in rows) for k in rows[0]["tokens"]},
                   "findings": sum(r["findings"] for r in rows),
                   "exit_codes": {str(c): sum(1 for r in rows if r["exit"] == c) for c in {r["exit"] for r in rows}}},
        "scores": scores, "per_pr": per_pr,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--martian", required=True)
    p.add_argument("--output")
    sub.add_parser("fetch")
    sub.add_parser("preview")
    p = sub.add_parser("run")
    p.add_argument("--connection", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--only", nargs="*")
    p.add_argument("--second-pass", action="store_true")
    p.add_argument("--sensitivity", choices=["low_noise", "balanced", "broad"])
    p.add_argument("--prompt-variant", choices=["A", "B", "C"])
    p.add_argument("--assessment-variant", choices=["L", "I", "D"])
    p.add_argument("--isolated-state", action="store_true")
    p.add_argument("--authorized-live", action="store_true")
    p = sub.add_parser("adapt")
    p.add_argument("--judge-dir", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--all-candidates", action="store_true")
    p.add_argument("--tool", default=TOOL, help="tool name for a later run, so earlier judged results stay unchanged")
    p = sub.add_parser("score")
    p.add_argument("--martian", required=True)
    p.add_argument("--judge", default=PROTOCOL["published_judge_dir"])
    p.add_argument("--judge-model", default=PROTOCOL["judge_model"])
    p.add_argument("--evaluations", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--output")
    args = parser.parse_args()
    {"prepare": prepare, "fetch": fetch, "preview": preview, "run": run, "adapt": adapt, "score": score}[
        args.command](args)


if __name__ == "__main__":
    main()
