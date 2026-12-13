#!/usr/bin/env python3
"""Score released Mortis Engine on the ReviewBench test set (25 PRs) and the cheap screen set.

Subcommands: prepare, fetch, preview, run, adapt, misses, compare, score. See ../README.md.
The engine only sees fetched Git objects (and, in the pr-text arm, the PR title and description).
Golden findings stay in the ReviewBench checkout and are read only after reviews finish.
"""

import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

REVIEWBENCH_REPO = "https://github.com/review-bench/ReviewBench.git"
REVIEWBENCH_COMMIT = "86b8fd643e7bbcf41d1cdddd54cc450a420075d1"
MIRROR_ORG = "review-bench"
HARNESS = Path(__file__).resolve().parent
ROOT = HARNESS.parents[1]
LOCAL = ROOT / ".local" / "reviewbench"
UPSTREAM = LOCAL / "upstream"
MANIFEST = HARNESS / "manifest.json"
SCREEN_MANIFEST = HARNESS / "screen_manifest.json"
PROTOCOL = json.loads((HARNESS / "protocol.json").read_text())
AGENT = "mortis"
SETS = ("all", "dev", "holdout", "screen")
SCREEN_SIZE = 30
SCREEN_MAX_LINES = 300  # added plus removed lines
SCREEN_SKIP = {  # "<nwo>#<pr_number>": reason; found by the offline preview, before any live run
    "github/gh-aw#26515": "ReviewBench metadata says 9 files; the base..head diff has 130 files, "
                          "125 of them generated .lock.yml workflows (83% of the set's source bytes)",
}
ARM_KEYS = {"overrides", "flags", "pr_text", "prompt_variant", "extends"}
BACKGROUND_LIMIT = 20000  # RepoSettings.background max_length
LINE_SLACK = 5  # misses: golden and candidate ranges within this many lines count as nearby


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


def load_manifest(path=MANIFEST):
    manifest = json.loads(path.read_text())
    if cases_digest(manifest["cases"]) != manifest["cases_sha256"]:
        raise SystemExit(f"{path.name} cases do not match cases_sha256")
    return manifest


def all_cases():
    """Test set cases plus screen cases, for lookups by case id."""
    screen = load_manifest(SCREEN_MANIFEST)["cases"] if SCREEN_MANIFEST.exists() else []
    return load_manifest()["cases"] + screen


def select_cases(subset="all", only=None):
    """Cases of a frozen subset, optionally narrowed to explicit ids."""
    if subset == "screen":  # the frozen protocol subset of the screen pool manifest
        cases = load_manifest(SCREEN_MANIFEST)["cases"]
        chosen = set(PROTOCOL["subsets"]["screen"])
        if chosen - {c["id"] for c in cases}:
            raise SystemExit(f"protocol screen subset names unknown cases: {sorted(chosen - {c['id'] for c in cases})}")
    else:
        cases = load_manifest()["cases"]
        ids = {c["id"] for c in cases}
        dev = set(PROTOCOL["subsets"]["dev"])
        if dev - ids:
            raise SystemExit(f"protocol dev subset names unknown cases: {sorted(dev - ids)}")
        chosen = {"all": ids, "dev": dev, "holdout": ids - dev}[subset]
    if only:
        if set(only) - chosen:
            raise SystemExit(f"--only names cases outside the {subset} set: {sorted(set(only) - chosen)}")
        chosen = set(only)
    return [c for c in cases if c["id"] in chosen]


def reviewbench_checkout(path=UPSTREAM):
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


def mortis_command(package=None):
    """The released engine from PyPI, or a wheel built from a recorded engine commit (run --package)."""
    return ["uvx", "--isolated", "--from", package or PROTOCOL["engine_package"], "mortis"]


def launcher_command(package=None):
    """The same released package, with experiment settings applied in memory by mortis_with.py."""
    return ["uvx", "--isolated", "--from", package or PROTOCOL["engine_package"], "python", "-I", "-B",
            str(HARNESS / "mortis_with.py")]


def child_env(state):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "RB_"))}
    env["XDG_STATE_HOME"] = str(state)  # isolated history; saved profiles stay in the user config
    return env


def read_report(path):
    text = Path(path).read_text() if Path(path).exists() else ""
    return json.loads(text) if text.strip() else {}


def read_meta(path):
    return json.loads(Path(path).read_text()) if Path(path).exists() else {}


# --- arms --------------------------------------------------------------------

def arm_config(name, _seen=()):
    """One arm with the arms it extends merged in order: overrides update, flags append, switches combine."""
    arms = PROTOCOL["arms"]
    if name not in arms:
        raise SystemExit(f"unknown arm {name}; protocol arms: {', '.join(arms)}")
    if name in _seen:
        raise SystemExit(f"arm {name} extends itself")
    own = arms[name]
    if set(own) - ARM_KEYS:
        raise SystemExit(f"arm {name} has unsupported keys: {sorted(set(own) - ARM_KEYS)}")
    merged = {"overrides": {}, "flags": []}
    for parent in [*own.get("extends", []), None]:
        part = arm_config(parent, (*_seen, name)) if parent else own
        merged["overrides"].update(part.get("overrides") or {})
        merged["flags"] += [f for f in part.get("flags") or [] if f not in merged["flags"]]
        for key in ("pr_text", "prompt_variant"):
            if part.get(key):
                if merged.get(key) not in (None, part[key]):
                    raise SystemExit(f"arm {name} combines different {key} values")
                merged[key] = part[key]
    return {k: v for k, v in merged.items() if v}


def pr_texts():
    """PR title and description by case id, from the pinned ReviewBench full set (no golden data).

    The test set entries in corpus/test/test.json are identical to their corpus/manifest.json entries.
    """
    entries = json.loads((reviewbench_checkout() / "corpus/manifest.json").read_text())
    by_pr = {(e["repo"], e["pr_number"]): e for e in entries}
    return {c["id"]: by_pr[(c["repo"], c["pr_number"])] for c in all_cases()}


def pr_background(entry):
    text = (f"Pull request title: {entry.get('title') or ''}\n\n"
            f"Pull request description (author text, unverified):\n{entry.get('body') or ''}")
    return text[:BACKGROUND_LIMIT]


def arm_overrides(arm, case, texts=None):
    """Repository settings the launcher adds for one case, or None for the plain CLI."""
    overrides = dict(arm.get("overrides") or {})
    if arm.get("pr_text"):
        overrides["background"] = pr_background((texts or pr_texts())[case["id"]])
    return overrides or None


def arm_env(arm, case, texts=None):
    """RB_ variables the launcher reads for one case; empty for the plain CLI."""
    env = {}
    if overrides := arm_overrides(arm, case, texts):
        env["RB_REVIEW_OVERRIDES"] = json.dumps(overrides)
    if arm.get("prompt_variant"):
        env["RB_PROMPT_VARIANT"] = arm["prompt_variant"]
    return env


def review_command(rb_env, package=None):
    return launcher_command(package) if rb_env else mortis_command(package)


# --- prepare -----------------------------------------------------------------

def lines_changed(entry):
    return (entry.get("lines_added") or 0) + (entry.get("lines_removed") or 0)


def screen_select(corpus, test, size=SCREEN_SIZE, max_lines=SCREEN_MAX_LINES):
    """Small full-set PRs outside the test set and its repositories, in a fixed hash order.

    Uses only PR metadata, never golden findings, so the choice does not favor cases Mortis already finds.
    """
    test_prs = {(e["repo"], e["pr_number"]) for e in test}
    test_repos = {e["nwo"].lower() for e in test}
    pool = [e for e in corpus if (e["repo"], e["pr_number"]) not in test_prs
            and e["nwo"].lower() not in test_repos and lines_changed(e) <= max_lines
            and f"{e['nwo']}#{e['pr_number']}" not in SCREEN_SKIP]
    pool.sort(key=lambda e: hashlib.sha256(f"{e['nwo']}#{e['pr_number']}".encode()).hexdigest())
    return pool[:size]


def prepare(args):
    """Freeze the test set cases (or, with --screen, the screen cases) from the pinned ReviewBench checkout."""
    rb = reviewbench_checkout(args.reviewbench)
    test = json.loads((rb / "corpus/test/test.json").read_text())
    entries = screen_select(json.loads((rb / "corpus/manifest.json").read_text()), test) if args.screen else test
    cases = []
    for entry in entries:
        nwo = entry["nwo"]
        key = f"{nwo.replace('/', '_')}_{entry['pr_number']}-{entry['head'][:8]}"
        if not (rb / "golden" / f"{key}.json").exists():
            raise SystemExit(f"no golden file for {key}")
        cases.append({"id": key, "repo": entry["repo"], "nwo": nwo, "mirror": nwo.replace("/", "_"),
                      "pr_number": entry["pr_number"], "base": entry["base"], "head": entry["head"],
                      "language": entry.get("language"), "files_changed": entry.get("files_changed"),
                      "lines_changed": lines_changed(entry)})
    cases.sort(key=lambda c: c["id"])
    data = {"reviewbench_commit": REVIEWBENCH_COMMIT, "cases_sha256": cases_digest(cases), "cases": cases}
    if args.screen:
        data["selection"] = {"source": "corpus/manifest.json", "size": SCREEN_SIZE, "max_lines_changed": SCREEN_MAX_LINES,
                             "excludes": "test set PRs and every PR from a test set repository",
                             "order": "sha256 of '<nwo>#<pr_number>'", "skipped": SCREEN_SKIP}
    write_json(args.output or (SCREEN_MANIFEST if args.screen else MANIFEST), data)


# --- fetch -------------------------------------------------------------------

def has_commit(repo, sha):
    return git(repo, "rev-parse", "-q", "--verify", f"{sha}^{{commit}}", check=False) == sha


def fetch(args):
    """Fetch base and head from the review-bench mirror (the judge's copy); upstream only as fallback."""
    for case in select_cases(args.set, args.only):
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

def preview(args):
    """Scope preview with no profile, credential, inference or saved run (arm settings applied)."""
    arm = arm_config(args.arm)
    out = preview_dir(PROTOCOL["engine_package"], args.arm)
    texts = pr_texts() if arm.get("pr_text") else None
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        env = child_env(f"{tmp}/state")
        env["XDG_CONFIG_HOME"] = f"{tmp}/config"
        for case in select_cases(args.set, args.only):
            target = out / f"{case['id']}.json"
            if not target.exists():
                rb_env = arm_env(arm, case, texts)
                result = subprocess.run([*review_command(rb_env), "review", "--repo", str(repo_dir(case)),
                                         "--base", case["base"], "--head", case["head"], "--preview",
                                         "--format", "json"], env={**env, **rb_env}, text=True, capture_output=True)
                fresh(target).write_text(result.stdout)
                (out / f"{case['id']}.meta.json").write_text(json.dumps(
                    {"exit": result.returncode, "stderr": result.stderr[-4000:], "arm": args.arm,
                     "engine_package": PROTOCOL["engine_package"]}, indent=2))
            meta = read_meta(out / f"{case['id']}.meta.json")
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
    (out / f"summary-{args.set}.json").write_text(json.dumps({"cases": rows, "totals": totals}, indent=2,
                                                             sort_keys=True))


def preview_dir(package, arm):
    return LOCAL / "preview" / package / arm


# --- run ---------------------------------------------------------------------

def run(args):
    """Live review of each case through the selected saved connection."""
    if not args.authorized_live:
        raise SystemExit("Live provider runs need --authorized-live (explicit user authorization).")
    arm = arm_config(args.arm)
    package = args.package or PROTOCOL["engine_package"]
    wheel = bool(args.package) and Path(args.package).is_file()
    if args.package and not (wheel or args.package.startswith("mortis-engine==")):
        raise SystemExit(f"{args.package} is not a built wheel or a mortis-engine==<version> release")
    cases = select_cases(args.set, args.only)
    out = LOCAL / "runs" / args.label
    out.mkdir(parents=True, exist_ok=True)
    for meta_path in out.glob("*.meta.json"):  # one label holds one arm and one engine
        meta = read_meta(meta_path)
        if (meta.get("arm", "baseline"), meta.get("engine_package")) != (args.arm, package):
            raise SystemExit(f"{out} already holds arm {meta.get('arm', 'baseline')} with "
                             f"{meta.get('engine_package')}; use a new --label")
    env = child_env(LOCAL / "state" / args.label)
    texts = pr_texts() if arm.get("pr_text") else None

    def one(case):
        meta_path = out / f"{case['id']}.meta.json"
        if meta_path.exists():
            return
        rb_env = arm_env(arm, case, texts)
        cmd = [*review_command(rb_env, package), "review", "--repo", str(repo_dir(case)),
               "--base", case["base"], "--head", case["head"], "--connection", args.connection,
               "--format", "json", *PROTOCOL["engine_flags"], *(arm.get("flags") or [])]
        started = time.time()
        with open(fresh(out / f"{case['id']}.json"), "w") as stdout, \
                open(fresh(out / f"{case['id']}.stderr.txt"), "w") as stderr:
            code = subprocess.run(cmd, env={**env, **rb_env}, stdout=stdout, stderr=stderr).returncode
        meta = {"exit": code, "wall_seconds": round(time.time() - started, 1), "connection": args.connection,
                "engine_package": package, "arm": args.arm, "set": args.set,
                "engine_package_sha256": sha256(package) if wheel else None,
                "prompt_variant": arm.get("prompt_variant"),
                "overrides_sha256": hashlib.sha256(rb_env["RB_REVIEW_OVERRIDES"].encode()).hexdigest()
                if "RB_REVIEW_OVERRIDES" in rb_env else None}
        meta_path.write_text(json.dumps(meta, indent=2))
        print(f"{case['id']} exit={code} {meta['wall_seconds']}s", flush=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(one, cases))


# --- adapt -------------------------------------------------------------------

def to_finding(item):
    """One judging-input finding from a report finding or a candidate snapshot, or None without a location."""
    start = item.get("start_line") or item.get("end_line") or item.get("inline_line")
    if not (item.get("path") and item.get("content") and start):
        return None
    return {"producer": AGENT, "file": item["path"], "start_line": start,
            "end_line": max(item.get("end_line") or start, start), "message": item["content"]}


def findings_file(case, report, meta, *, all_candidates=False):
    """One ReviewBench judging-input file. A failed case keeps an empty findings list (failed_case_rule).

    all_candidates is the diagnostic arm: every assessed candidate, including rejected and uncertain ones.
    """
    items = ([c.get("snapshot") or {} for c in report.get("candidates") or []] if all_candidates
             else report.get("findings") or [])
    findings = [f for f in map(to_finding, items) if f]
    usage = {}
    if meta.get("wall_seconds") is not None:
        usage["time_in_ms"] = int(meta["wall_seconds"] * 1000)
    if (report.get("usage") or {}).get("total_tokens") is not None:
        usage["total_tokens"] = report["usage"]["total_tokens"]
    data = {"pr": {"repo": case["repo"], "pr_number": case["pr_number"], "base": case["base"], "head": case["head"]},
            "agent": AGENT, "findings": findings}
    return {**data, "usage": usage} if usage else data


def adapt(args):
    """Write ReviewBench findings files for one run under .local/reviewbench/findings/<label>[-all-candidates]/."""
    runs = LOCAL / "runs" / args.label
    cases = select_cases(args.set, args.only)
    targets = {False: LOCAL / "findings" / args.label}
    if args.all_candidates:
        targets[True] = LOCAL / "findings" / f"{args.label}-all-candidates"
    for all_candidates, out in targets.items():
        fresh(out).mkdir()
        empty = []
        for case in cases:
            report = read_report(runs / f"{case['id']}.json")
            if not report:
                empty.append(case["id"])
            meta = read_meta(runs / f"{case['id']}.meta.json")
            write_json(out / f"{case['id']}.json", findings_file(case, report, meta, all_candidates=all_candidates))
        print(f"wrote {len(cases)} findings files to {out}")
        for case_id in empty:
            print("NO REPORT (empty findings, stays in denominators):", case_id)


# --- misses ------------------------------------------------------------------

def nearby(golden, item):
    return (item.get("path") == golden["file"]
            and golden["start_line"] - LINE_SLACK <= (item.get("end_line") or 0)
            and (item.get("start_line") or 0) - LINE_SLACK <= golden["end_line"])


def excluded_reason(path, reasons):
    for prefix, reason in reasons.items():
        if prefix and (path == prefix or path.startswith(prefix.rstrip("/") + "/")):
            return reason
    return None


def miss_cause(golden, index, covered, report, preview_reasons):
    """Why one golden TP was not covered. A line-overlap heuristic, not an LLM judgment."""
    if index in covered:
        return "covered"
    path = golden["file"]
    run_reasons = {x.get("path"): x.get("reason") for x in report.get("excluded_files") or []}
    if excluded_reason(path, run_reasons):
        # Run reports merge reasons into "excluded"; the scope preview keeps the detailed reason.
        return "excluded:" + (excluded_reason(path, preview_reasons) or excluded_reason(path, run_reasons))
    coverage = report.get("coverage") or {}
    if path not in {x.get("path") for x in coverage.get("selected") or []}:
        return "not_in_review_scope"
    if path in {x.get("path") for x in coverage.get("failed") or []}:
        return "file_failed"
    candidates = [(c.get("snapshot") or {}, (c.get("result") or {}).get("verdict"))
                  for c in report.get("candidates") or []]
    if any(nearby(golden, f) for f in report.get("findings") or []):
        return "published_nearby_other_issue"
    for verdict in ("rejected", "uncertain"):
        if any(v == verdict and nearby(golden, snap) for snap, v in candidates):
            return f"candidate_nearby_{verdict}"
    if any(snap.get("path") == path for snap, _ in candidates):
        return "same_file_other_issue"
    return "no_candidate_in_file"


def judged(label):
    path = LOCAL / "scoring" / label / "results.details.json"
    if not path.exists():
        raise SystemExit(f"no judge details at {path}; run npm run judge first")
    return {e["pr_key"]: e for e in json.loads(path.read_text())}


def golden_findings(case_id):
    return json.loads((reviewbench_checkout() / "golden" / f"{case_id}.json").read_text())["findings"]


def miss_rows(label):
    rows = []
    details = judged(label)
    for case in all_cases():
        if case["id"] not in details:
            continue
        covered = {i for c in details[case["id"]]["candidate_findings"] for i in c.get("covered_golden_indices") or []}
        report = read_report(LOCAL / "runs" / label / f"{case['id']}.json")
        package = read_meta(LOCAL / "runs" / label / f"{case['id']}.meta.json").get("engine_package", "")
        preview_report = read_report(preview_dir(package, "baseline") / f"{case['id']}.json")
        preview_reasons = {x.get("path"): x.get("reason") for x in preview_report.get("excluded_files") or []}
        for index, golden in enumerate(golden_findings(case["id"])):
            if golden.get("tp_fp") != "tp":
                continue
            rows.append({"pr": case["id"], "file": golden["file"], "severity": golden.get("severity"),
                         "category": golden.get("category"), "scope": golden.get("scope"),
                         "context": golden.get("context_required"), "difficulty": golden.get("difficulty"),
                         "producer": (golden.get("producer") or "").split(":")[0],
                         "cause": miss_cause(golden, index, covered, report, preview_reasons)})
    return rows


def misses(args):
    """Offline miss taxonomy for one judged run: why each golden TP was not covered."""
    rows = miss_rows(args.label)
    missed = [r for r in rows if r["cause"] != "covered"]
    print(f"golden TPs {len(rows)}, covered {len(rows) - len(missed)}, missed {len(missed)}")
    print("\nMissed golden TPs by cause")
    for cause, n in collections.Counter(r["cause"] for r in missed).most_common():
        print(f"  {cause:40s} {n:4d}  {100 * n / max(len(missed), 1):5.1f}%")
    for field in ("severity", "category", "scope", "context", "difficulty", "producer"):
        print(f"\nRecall by {field} (covered/total)")
        groups = collections.defaultdict(lambda: [0, 0])
        for r in rows:
            groups[r[field]][0] += r["cause"] == "covered"
            groups[r[field]][1] += 1
        for key, (cv, tt) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
            print(f"  {str(key):40s} {cv:3d}/{tt:3d}  {100 * cv / tt:5.1f}%")
    out = LOCAL / "scoring" / args.label / "misses.json"
    out.write_text(json.dumps(rows, indent=1) + "\n")
    print(f"\nwrote {out}")


# --- compare -----------------------------------------------------------------

# The runtime defect categories that the Engine prompt targets; the golden set also holds other review issues.
CORE_CATEGORIES = {"correctness", "reliability", "security", "performance"}


def fbeta(p, r, beta=1):
    if p is None or r is None or not (p or r):
        return None
    return (1 + beta * beta) * p * r / (beta * beta * p + r)


def summary(results):
    row = {"prs": results.get("pr_count")}
    for agg in ("micro", "macro"):
        overall = results[agg]["overall"]
        high = results[agg]["by_severity"].get("high", {})
        row[agg] = {"gp": overall.get("grounded_precision"), "gr": overall.get("grounded_recall"),
                    "gf1": fbeta(overall.get("grounded_precision"), overall.get("grounded_recall")),
                    "high_gf1": fbeta(high.get("grounded_precision"), high.get("grounded_recall")),
                    "ap": overall.get("augmented_precision"), "ar": overall.get("augmented_recall")}
    return row


def pct(value):
    return "    —" if value is None else f"{100 * value:5.1f}"


def compare(args):
    """Side-by-side judge results of several labels, overall and per PR."""
    loaded = {}
    for label in args.labels:
        path = LOCAL / "scoring" / label / "results.json"
        if not path.exists():
            raise SystemExit(f"no judge results at {path}")
        loaded[label] = json.loads(path.read_text())
    hashes = {label: (r.get("eval_config") or {}).get("evaluated_prs_hash") for label, r in loaded.items()}
    if len(set(hashes.values())) > 1:
        print("WARNING: labels were judged on different PR sets:", hashes)
    models = {label: (r.get("eval_config") or {}).get("classifier_model") for label, r in loaded.items()}
    if len(set(models.values())) > 1:
        print("WARNING: labels used different judge models:", models)
    print(f"{'label':34s} {'PRs':>3s} {'find':>5s} | micro GP    GR   GF1 hiF1   AP    AR | macro GP    GR   GF1 hiF1")
    for label, results in loaded.items():
        s = summary(results)
        findings = sum(len(e["candidate_findings"]) for e in judged(label).values())
        mi, ma = s["micro"], s["macro"]
        print(f"{label[:34]:34s} {s['prs'] or 0:3d} {findings:5d} | "
              f"{pct(mi['gp'])} {pct(mi['gr'])} {pct(mi['gf1'])} {pct(mi['high_gf1'])} {pct(mi['ap'])} {pct(mi['ar'])} | "
              f"{pct(ma['gp'])} {pct(ma['gr'])} {pct(ma['gf1'])} {pct(ma['high_gf1'])}")
    print(f"\n{'label':34s} core recall (correctness, reliability, security, performance), known tokens")
    per_label = {}
    for label in loaded:
        per_label[label] = collections.Counter()
        rows = miss_rows(label)
        for row in rows:
            per_label[label][row["pr"]] += row["cause"] == "covered"
        core = [r for r in rows if r["category"] in CORE_CATEGORIES]
        tokens = 0
        for pr in per_label[label]:
            for request in (read_report(LOCAL / "runs" / label / f"{pr}.json").get("usage") or {}).get("requests") or []:
                tokens += (request.get("usage") or {}).get("total_tokens") or 0
        print(f"{label[:34]:34s} {sum(r['cause'] == 'covered' for r in core):3d}/{len(core)}  {tokens / 1e6:.2f}M")
    print(f"\n{'label':34s} {timing_header()}")
    for label in loaded:
        print(f"{label[:34]:34s} {timing_line(run_rows(label, [{'id': pr} for pr in sorted(per_label[label])]))}")
    print(f"\n{'label':34s} golden findings covered by more than one finding, extra findings on them")
    for label in loaded:
        dup = duplicate_hits(judged(label))
        print(f"{label[:34]:34s} {dup['goldens']:3d} {dup['extra_findings']:3d}")
    if LATENCY_TARGETS.exists():
        targets = json.loads(LATENCY_TARGETS.read_text())
        print(f"\n{'label':34s} dev targets: sometimes found (of {len(targets['sometimes_found'])}), never found (of {len(targets['never_found'])})")
        for label in loaded:
            counts = target_counts(covered_tps(label), targets)
            print(f"{label[:34]:34s} {counts['sometimes_found']:3d} {counts['never_found']:3d}")
    print("\nCovered golden TPs per PR")
    totals = collections.Counter(r["pr"] for r in miss_rows(args.labels[0]))
    print(f"{'PR':46s} {'gold':>4s} " + " ".join(f"{label[:12]:>12s}" for label in loaded))
    for pr in sorted(totals):
        print(f"{pr[:46]:46s} {totals[pr]:4d} " + " ".join(f"{per_label[label][pr]:12d}" for label in loaded))


# --- score -------------------------------------------------------------------

TIMING_STAGES = ("discovery_1", "discovery_2", "assessment", "summary", "other")


def timing_stage(request):
    if request.get("stage") == "analysis":
        return "discovery_2" if ":discovery:2:" in request.get("task_key", "") else "discovery_1"
    return request.get("stage") if request.get("stage") in ("assessment", "summary") else "other"


def request_timing(requests):
    """Wall-clock timing by stage from the engine's request records, or None for an engine without request times.

    Seconds are relative to the first queued request. wait is time spent waiting for admission (a connection
    slot or a budget settlement); busy is time from dispatch to settlement.
    """
    timed = [q for q in requests if all(isinstance(q.get(k), (int, float))
                                        for k in ("queued_at", "started_at", "finished_at"))]
    if not timed:
        return None
    origin = min(q["queued_at"] for q in timed)
    stages = {}
    for name in TIMING_STAGES:
        rows = [q for q in timed if timing_stage(q) == name]
        if rows:
            stages[name] = {"requests": len(rows),
                            "start": round(min(q["queued_at"] for q in rows) - origin, 1),
                            "end": round(max(q["finished_at"] for q in rows) - origin, 1),
                            "wait_seconds": round(sum(q["started_at"] - q["queued_at"] for q in rows), 1),
                            "busy_seconds": round(sum(q["finished_at"] - q["started_at"] for q in rows), 1)}
    verdicts = [q["finished_at"] for q in timed if timing_stage(q) == "assessment" and q.get("status") == "completed"]
    return {"untimed_requests": len(requests) - len(timed),
            "span_seconds": round(max(q["finished_at"] for q in timed) - origin, 1),
            "first_assessment_seconds": round(min(verdicts) - origin, 1) if verdicts else None,
            "stages": stages}


LATENCY_TARGETS = HARNESS / "latency_targets.json"


def target_counts(covered, targets):
    """Golden TPs of the frozen sometimes-found and never-found sets that a run covered."""
    return {name: sum(tuple(item) in covered for item in targets[name]) for name in ("sometimes_found", "never_found")}


def covered_tps(label):
    tps = {(c, i) for c in PROTOCOL["subsets"]["dev"] for i, g in enumerate(golden_findings(c)) if g.get("tp_fp") == "tp"}
    return {(pr, i) for pr, e in judged(label).items() for c in e["candidate_findings"]
            for i in c.get("covered_golden_indices") or []} & tps


def duplicate_hits(details):
    """Golden findings that more than one reported finding covers, and the extra findings on them."""
    hits = collections.Counter((pr, i) for pr, entry in details.items() for finding in entry["candidate_findings"]
                               for i in set(finding.get("covered_golden_indices") or []))
    return {"goldens": sum(v > 1 for v in hits.values()), "extra_findings": sum(v - 1 for v in hits.values() if v > 1)}


def timing_header():
    return ("median case wall s, timed cases; per stage: median span s / total wait s ("
            + ", ".join(TIMING_STAGES[:4]) + ")")


def timing_line(rows):
    walls = [r["wall_seconds"] for r in rows if r["wall_seconds"] is not None]
    timed = [r["timing"] for r in rows if r["timing"]]
    parts = [f"{statistics.median(walls):7.1f}" if walls else "      —", f"{len(timed):2d}/{len(rows)}"]
    for name in TIMING_STAGES[:4]:
        stages = [t["stages"][name] for t in timed if name in t["stages"]]
        parts.append(f"{statistics.median(s['end'] - s['start'] for s in stages):6.1f}/"
                     f"{sum(s['wait_seconds'] for s in stages):<6.0f}" if stages else "     —/—     ")
    return " ".join(parts)


def run_rows(label, cases):
    rows = []
    for case in cases:
        base = LOCAL / "runs" / label / case["id"]
        meta = read_meta(f"{base}.meta.json")
        report = read_report(f"{base}.json")
        requests = (report.get("usage") or {}).get("requests") or []
        rows.append({"id": case["id"], "exit": meta.get("exit"), "wall_seconds": meta.get("wall_seconds"),
                     "engine_package": meta.get("engine_package"), "arm": meta.get("arm", "baseline"),
                     "status": report.get("status"), "workflow_status": report.get("workflow_status"),
                     "findings": len(report.get("findings") or []),
                     "candidates": len(report.get("candidates") or []),
                     "coverage": {k: len(v or []) for k, v in (report.get("coverage") or {}).items()},
                     "errors": len(report.get("errors") or []), "stage_errors": len(report.get("stage_errors") or []),
                     "requests": len(requests),
                     "consumption_unknown": sum(bool(q.get("consumption_unknown")) for q in requests),
                     "total_tokens": (report.get("usage") or {}).get("total_tokens"),
                     "timing": request_timing(requests),
                     "provider": report.get("provider"), "model": report.get("model"),
                     "report_sha256": sha256(f"{base}.json") if report else None})
    return rows


def score(args):
    """Record one judged run with its engine, arm, input and judge provenance."""
    results_path = Path(args.results)
    results = json.loads(results_path.read_text())
    cases = select_cases(args.set)
    rows = run_rows(args.label, cases)
    packages = {r["engine_package"] for r in rows if r["engine_package"]}
    arms = {r["arm"] for r in rows}
    if len(packages) != 1 or len(arms) != 1:
        raise SystemExit(f"label {args.label} mixes engines {packages} or arms {arms}")
    package, arm = packages.pop(), arms.pop()
    write_json(args.output, {
        "suite": "reviewbench", "date": time.strftime("%Y-%m-%d"),
        "evidence": "live engine run (released package), live LLM judge, offline ReviewBench judging CLI",
        "inputs": {"reviewbench_repo": REVIEWBENCH_REPO, "reviewbench_commit": REVIEWBENCH_COMMIT,
                   "set": args.set, "cases": len(rows),
                   "manifest_sha256": sha256(SCREEN_MANIFEST if args.set == "screen" else MANIFEST)},
        "harness": {"revision": git(ROOT, "rev-parse", "HEAD"),
                    "working_tree_changes": bool(git(ROOT, "status", "--porcelain", "--", "reviewbench"))},
        "engine": {"package": package, "flags": PROTOCOL["engine_flags"],
                   "version": subprocess.run([*mortis_command(package), "--version"], text=True,
                                             capture_output=True).stdout.strip()},
        "arm": {"name": arm, "config": arm_config(arm)},
        "judge": {"results_sha256": sha256(results_path), "eval_config": results.get("eval_config")},
        "runs": rows,
        "totals": {"requests": sum(r["requests"] for r in rows),
                   "consumption_unknown": sum(r["consumption_unknown"] for r in rows),
                   "findings": sum(r["findings"] for r in rows),
                   "total_tokens": sum(r["total_tokens"] or 0 for r in rows),
                   "exit_codes": {str(c): sum(r["exit"] == c for r in rows) for c in {r["exit"] for r in rows}}},
        "summary": summary(results),
        "judge_results": {k: v for k, v in results.items() if k != "eval_config"},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def subset(p):
        p.add_argument("--set", choices=SETS, default="all")
        p.add_argument("--only", nargs="*")

    p = sub.add_parser("prepare")
    p.add_argument("--reviewbench", required=True)
    p.add_argument("--output")
    p.add_argument("--screen", action="store_true", help="freeze the screen set instead of the test set")
    p = sub.add_parser("fetch")
    subset(p)
    p = sub.add_parser("preview")
    p.add_argument("--arm", default="baseline")
    subset(p)
    p = sub.add_parser("run")
    p.add_argument("--connection", required=True)
    p.add_argument("--label", required=True)
    p.add_argument("--arm", default="baseline")
    p.add_argument("--jobs", type=int, default=PROTOCOL["jobs"])
    p.add_argument("--authorized-live", action="store_true")
    p.add_argument("--package", help="a mortis-engine==<version> release, or a wheel built from an unreleased engine commit, as a path relative to the "
                                     "benchmarks root; the run meta records it and its sha256")
    subset(p)
    p = sub.add_parser("adapt")
    p.add_argument("--label", required=True)
    p.add_argument("--all-candidates", action="store_true",
                   help="also write the diagnostic arm with every assessed candidate")
    subset(p)
    p = sub.add_parser("misses")
    p.add_argument("--label", required=True)
    p = sub.add_parser("compare")
    p.add_argument("labels", nargs="+")
    p = sub.add_parser("score")
    p.add_argument("--results", required=True, help="results.json written by `npm run judge`")
    p.add_argument("--label", required=True)
    p.add_argument("--set", choices=SETS, default="all")
    p.add_argument("--output", required=True)
    args = parser.parse_args()
    {"prepare": prepare, "fetch": fetch, "preview": preview, "run": run, "adapt": adapt, "misses": misses,
     "compare": compare, "score": score}[args.command](args)


if __name__ == "__main__":
    main()
