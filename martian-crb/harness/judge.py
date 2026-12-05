"""Run the unmodified Martian judge steps for one or more tools until each step is complete.

Run with the judge checkout's Python from `<judge>/offline`:
    .venv/bin/python -B <suite>/harness/judge.py --concurrency 4 TOOL [TOOL ...]

The Martian code is not edited. This driver only lowers the per-batch concurrency (the published
batch sizes exceed small API organization limits) and repeats a step while it reports failures:
- step 2 skips finished reviews, so a rerun extracts only the failed ones;
- step 2.5 stores failed calls as all-singletons, so any fallback reruns that tool with --force;
  a fallback that remains after all attempts is kept (the upstream behavior) and printed;
- step 3 reruns reviews whose saved result has errors_count > 0.
"""

import argparse
import asyncio
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, os.getcwd())
from code_review_benchmark import step2_5_dedup_candidates as s25  # noqa: E402
from code_review_benchmark import step2_extract_comments as s2  # noqa: E402
from code_review_benchmark import step3_judge_comments as s3  # noqa: E402

ATTEMPTS = 8


class Tee(io.StringIO):
    def write(self, text):
        sys.__stdout__.write(text)
        return super().write(text)


def call(module, argv):
    sys.argv = [module.__name__, *argv]
    buffer = Tee()
    with contextlib.redirect_stdout(buffer):
        asyncio.run(module.main())
    return buffer.getvalue()


def count(pattern, text):
    match = re.findall(pattern, text)
    return int(match[-1]) if match else 0


def judge_tool(tool, model_dir):
    for _ in range(ATTEMPTS):
        out = call(s2, ["--tool", tool])
        if "Nothing to process." in out or count(r"Errors: (\d+)", out) == 0:
            break
    else:
        raise SystemExit(f"{tool}: extraction still failing after {ATTEMPTS} attempts")

    out = call(s25, ["--tool", tool])
    for _ in range(ATTEMPTS):
        if count(r"Fallbacks\s*:\s*(\d+)", out) == 0 and count(r"Errors\s*:\s*(\d+)", out) == 0:
            break
        out = call(s25, ["--tool", tool, "--force"])
    else:
        # A deterministic invalid response at temperature 0 keeps the upstream all-singletons fallback.
        print(f"DEDUP FALLBACK {tool}: kept after {ATTEMPTS} attempts", flush=True)

    data = json.loads(Path("results/benchmark_data.json").read_text())
    expected = {url for url, entry in data.items() if any(r["tool"] == tool for r in entry["reviews"])}
    for _ in range(ATTEMPTS):
        call(s3, ["--tool", tool, "--dedup-groups", str(model_dir / "dedup_groups.json")])
        evaluations = json.loads((model_dir / "evaluations.json").read_text())
        done = {url for url, tools in evaluations.items()
                if tool in tools and tools[tool].get("errors_count", 0) == 0}
        if expected <= done:
            print(f"COMPLETE {tool}: {len(done & expected)} reviews", flush=True)
            return
    raise SystemExit(f"{tool}: judging incomplete after {ATTEMPTS} attempts")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("tools", nargs="+")
    args = parser.parse_args()
    for module in (s2, s25, s3):
        module.process_batch.__defaults__ = (args.concurrency,)
    s2.load_dotenv()
    model_dir = s3.get_model_dir()
    for tool in args.tools:
        judge_tool(tool, model_dir)


if __name__ == "__main__":
    main()
