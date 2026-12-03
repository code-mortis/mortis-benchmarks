"""Compare two Engine parser images on the same committed source and classify every fact difference."""

import argparse
import base64
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from importlib.metadata import version
from pathlib import Path, PurePosixPath

from mortis_engine.code_graph import transport
from mortis_engine.code_graph.contracts import (
    MAX_INDEXED_FILE_BYTES,
    MAX_INDEXED_FILES,
    MAX_INDEXED_SOURCE_BYTES,
    CodeGraphLimits,
    CodeGraphRequest,
)
from mortis_engine.code_graph.syntax import LANGUAGES
from mortis_engine.review import file_policy

VERSIONS = {"mortis-engine-parser:0.1.3": "tree-sitter/0.27.0-mortis/9",
            "mortis-engine-parser:0.1.4": "tree-sitter/0.27.0-mortis/10"}
LIMITS = CodeGraphLimits(max_files=MAX_INDEXED_FILES, max_file_bytes=MAX_INDEXED_FILE_BYTES,
                         max_source_bytes=MAX_INDEXED_SOURCE_BYTES)
GIT_ENV = {"PATH": os.environ.get("PATH", os.defpath), "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "bench@example.invalid",
           "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "bench@example.invalid",
           "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", str(repo), *args], input=data, env=GIT_ENV,
                          capture_output=True, check=True).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def request(repo, extractor_version):
    """Build the request the Engine would send for every committed file at HEAD, with maximum limits."""
    commit = git(repo, "rev-parse", "HEAD").decode().strip()
    files = []
    for line in git(repo, "ls-tree", "-r", "-z", "-l", "HEAD").split(b"\0"):
        if not line:
            continue
        meta, path = line.decode().split("\t", 1)
        mode, kind, blob, size = meta.split()
        if kind != "blob" or mode not in {"100644", "100755"}:
            continue
        record = {"path": path, "blob_sha": blob, "size_bytes": int(size)}
        suffix = PurePosixPath(path).suffix
        if file_policy.excluded(path):
            record["exclusion"] = "excluded"
        elif suffix in LANGUAGES and int(size) > LIMITS.max_file_bytes:
            record["exclusion"] = "file_too_large"
        elif suffix in LANGUAGES:
            content = git(repo, "cat-file", "blob", blob)
            try:
                content.decode()
            except UnicodeDecodeError:
                record["exclusion"] = "excluded"
            else:
                record["content_base64"] = base64.b64encode(content).decode()
        files.append(record)
    return CodeGraphRequest(repository_id=1, commit_sha=commit, extractor_version=extractor_version,
                            policy_digest=sha(b"extractor-versions-benchmark"), files=files, limits=LIMITS)


def facts(result):
    data = result.model_dump(mode="json", exclude={"extractor_version"})
    imports = data.pop("imports")
    return data, imports


def compare(baseline, candidate, manifest):
    """Return counts; only unresolved imports that became absolute Python targets are expected."""
    base_rest, base_imports = facts(baseline)
    cand_rest, cand_imports = facts(candidate)
    unexpected = [key for key in base_rest if base_rest[key] != cand_rest[key]]
    key = lambda item: (item["file_path"], item["start_byte"], item["end_byte"], item["specifier"])
    base_by, cand_by = {key(i): i for i in base_imports}, {key(i): i for i in cand_imports}
    if base_by.keys() != cand_by.keys() or len(base_by) != len(base_imports) or len(cand_by) != len(cand_imports):
        unexpected.append("import_records")
    kinds, samples = Counter(), []
    for k in sorted(base_by.keys() & cand_by.keys()):
        before, after = base_by[k], cand_by[k]
        if before == after:
            kinds[f"unchanged_{after['provenance']}"] += 1
        elif (before["provenance"] == "unresolved" and before["target_path"] is None
              and after["provenance"] == "absolute_path" and after["target_path"] in manifest
              and after["target_path"].endswith(".py") and {**before, "provenance": None, "target_path": None}
              == {**after, "provenance": None, "target_path": None}):
            kinds["new_absolute_path"] += 1
            if len(samples) < 8:
                samples.append({"file": after["file_path"], "specifier": after["specifier"],
                                "target": after["target_path"]})
        else:
            kinds["unexpected"] += 1
            unexpected.append(f"import {k}")
    return {"unexpected": unexpected[:20], "unexpected_count": len(unexpected), "imports": dict(sorted(kinds.items())),
            "absolute_samples": samples}


def synthetic(root, depth):
    """A package chain `depth` parts deep with one absolute import of its deepest module."""
    root.mkdir()
    git(root, "init", "-q")
    parts = [f"p{i}" for i in range(depth - 1)]
    for i in range(1, len(parts) + 1):
        package = root.joinpath(*parts[:i])
        package.mkdir(exist_ok=True)
        (package / "__init__.py").write_text("")
    root.joinpath(*parts, "leaf.py").write_text("VALUE = 1\n")
    (root / "main.py").write_text(f"import {'.'.join(parts)}.leaf\nimport os\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "synthetic")
    return root


def summary(values):
    return {"count": len(values), "median": statistics.median(values), "min": min(values), "max": max(values)}


def run(name, repo, images, samples):
    requests = {image: request(repo, VERSIONS[image]) for image in images}
    manifest = {item.path for item in requests[images[0]].files}
    timings, results, errors = {image: [] for image in images}, {}, []
    for pair in range(samples):
        for image in images if pair % 2 == 0 else images[::-1]:
            start = time.perf_counter()
            try:
                result = transport.extract(requests[image], image=image)
            except Exception as error:  # noqa: BLE001 - count failed samples instead of stopping the run
                errors.append({"image": image, "sample": pair, "error": f"{type(error).__name__}: {error}"[:300]})
                continue
            timings[image].append(time.perf_counter() - start)
            digest = sha(result.model_dump_json().encode())
            if results.setdefault(image, (result, digest))[1] != digest:
                errors.append({"image": image, "sample": pair, "error": "nondeterministic result"})
    first = requests[images[0]]
    report = {
        "corpus": name, "commit": first.commit_sha,
        "files": len(first.files), "admitted": sum(1 for f in first.files if f.content_base64 is not None),
        "admitted_python": sum(1 for f in first.files if f.content_base64 is not None and f.path.endswith(".py")),
        "seconds": {image: summary(values) for image, values in timings.items() if values},
        "errors": errors,
    }
    if len(results) == 2:
        (base, base_digest), (cand, cand_digest) = results[images[0]], results[images[1]]
        report["result_sha256"] = {images[0]: base_digest, images[1]: cand_digest}
        report["extractor_versions"] = [base.extractor_version, cand.extractor_version]
        report["file_status"] = dict(sorted(Counter(f.status for f in cand.files).items()))
        report["comparison"] = compare(base, cand, manifest)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", action="append", default=[], help="Local Git checkout; HEAD is read")
    parser.add_argument("--baseline-image", default="mortis-engine-parser:0.1.3")
    parser.add_argument("--candidate-image", default="mortis-engine-parser:0.1.4")
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--synthetic-depth", type=int, action="append", default=[],
                        help="Add a generated package chain with this many module parts")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Choose a fresh output path.")
    images = [args.baseline_image, args.candidate_image]
    engine = Path(transport.__file__).resolve().parents[3]
    corpora = []
    with tempfile.TemporaryDirectory(prefix="extractor-versions-") as directory:
        for depth in args.synthetic_depth:
            corpora.append(run(f"synthetic-depth-{depth}", synthetic(Path(directory) / f"d{depth}", depth),
                               images, args.samples))
        for repo in args.repo:
            corpora.append(run(Path(repo).resolve().name, Path(repo).resolve(), images, args.samples))
    image_ids = {image: subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", image],
                                       capture_output=True, text=True, check=True).stdout.strip() for image in images}
    report = {
        "evidence": "offline_deterministic",
        "question": "Do parser images differ only by absolute Python import resolution?",
        "timed_region": "transport.extract: Docker container start, parsing, JSON transfer and host validation",
        "engine": {"revision": git(engine, "rev-parse", "HEAD").decode().strip(),
                   "working_tree": bool(git(engine, "status", "--porcelain", "--", "src").strip())},
        "harness_sha256": sha(Path(__file__).read_bytes()),
        "images": image_ids, "samples_per_arm": args.samples,
        "environment": {"python": platform.python_version(), "pydantic": version("pydantic"),
                        "machine": platform.machine(), "os": platform.platform(), "cpus": os.cpu_count(),
                        "docker": subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                                 capture_output=True, text=True, check=False).stdout.strip()},
        "corpora": corpora,
        "passes": all(not c["errors"] and c.get("comparison", {}).get("unexpected_count") == 0 for c in corpora),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passes": report["passes"], "corpora": [
        {k: c.get(k) for k in ("corpus", "admitted_python", "seconds", "errors", "comparison")} for c in corpora
    ]}, indent=1))
    return 0 if report["passes"] else 1


if __name__ == "__main__":
    sys.exit(main())
