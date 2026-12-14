"""Follow-up checks (offline, read-only, no provider calls). Run from mortis-benchmarks root: python3 -I followup.py

Check 1: would deterministic context packages P1-P5 (built from local git data only) have included the file each
D-class miss needs? Check 2: second-pass coverage and first/second-pass origin for A-class misses.
Needed files per D golden are a manual judgment (NEEDED); package construction never reads golden text.
"""
import collections
import json
import posixpath
import re
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(__file__).resolve().parents[3] / ".local" / "reviewbench" / "miss-analysis"
sys.path.insert(0, str(HERE))
import analyze  # noqa: E402  (also puts the harness on sys.path)
import tables  # noqa: E402
rb = analyze.rb

# (PR prefix, golden index) -> any-of needed files (manual, from golden text + repository check); None = PR text.
NEEDED = {
    ("AA-Factory", 0): ["pyproject.toml"],
    ("AA-Factory", 3): ["aafactory/src/aafactory/fetcher/fetching.py"],
    ("AA-Factory", 4): ["aafactory/src/aafactory/fetcher/fetching.py"],
    ("AA-Factory", 6): None,
    ("Marvell-Consulting", 3): ["src/publisher/controllers/publish.ts"],
    ("Marvell-Consulting", 5): ["tests/publisher-api.test.ts"],
    ("Marvell-Consulting", 6): ["tests-e2e/consumer/pivot-flow.spec.ts"],
    ("PaulStSmith", 21): [".github/workflows/publish-figprint.yml"],
    ("PierreJanineh", 6): ["CLAUDE.md", "src/server/dependencyHandlers.ts"],
    ("brexhq_CrabTrap", 5): ["web/src/hooks/useAuditLog.ts"],
    ("brexhq_CrabTrap", 20): ["cmd/gateway/main.go"],
    ("brexhq_CrabTrap", 21): ["internal/proxy/handler.go"],
    ("brianc_node-postgres", 21): ["packages/pg/test/suite.js"],
    ("brianc_node-postgres", 23): ["packages/pg-pool/package.json"],
    ("brianc_node-postgres", 24): ["packages/pg/lib/query.js", "packages/pg/lib/native/query.js"],
    ("brianc_node-postgres", 25): ["packages/pg/lib/native/client.js"],
    ("k1LoW_gh-copilot", 10): None,
    ("konturio", 0): ["src/core/logical_layers/utils/applyNewLayerSource.ts"],
    ("konturio", 4): ["src/core/logical_layers/utils/layersOrder/layerByOrder.ts"],
    ("konturio", 15): ["src/core/logical_layers/constants.ts"],
    ("konturio", 17): ["src/core/logical_layers/constants.ts"],
    ("sdsykes_fastimage", 24): ["fastimage.gemspec"],
    ("sdsykes_fastimage", 25): ["fastimage.gemspec"],
}
RULES = ["P1", "P2", "P3", "P4", "P5"]
MANIFEST = re.compile(r"(?:package\.json|pyproject\.toml|setup\.cfg|.*\.gemspec|Gemfile|Cargo\.toml|go\.mod|pom\.xml|"
                      r"build\.gradle(?:\.kts)?|tsconfig\.json)$")
JS_EXT = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js"]
JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)['"]([^'"]+)['"]""")
PY_IMPORT = re.compile(r"^\s*(?:from\s+([.\w]+)\s+import\s+([\w, ()*]+)|import\s+([\w.]+))", re.M)
RB_IMPORT = re.compile(r"""^\s*(require_relative|require)\s*\(?\s*['"]([^'"]+)['"]""", re.M)
GO_IMPORT = re.compile(r'"([\w./-]+)"')
RS_MOD = re.compile(r"^\s*(?:pub\s+)?mod\s+(\w+)\s*;|^\s*(?:pub\s+)?use\s+crate::(\w+)", re.M)
DEF = re.compile(r"\b(?:def|class|function|const|let|var|fn|struct|enum|trait|type|interface|func|fun|val|module|object)"
                 r"\s+(?:self\.)?(?:\([^)]*\)\s*)?([A-Za-z_]\w*)|\bexports\.(\w+)\s*=")
IDENT = re.compile(r"[A-Za-z_]\w{2,}")
TEST_DIR = re.compile(r"^(?:tests?|spec|specs|__tests__|e2e|tests-e2e|test-\w+)$")
TEST_FILE = re.compile(r"(?:\.test\.|\.spec\.|_test\.|^test_|_spec\.|-tests?\.)")
HELPER = re.compile(r"(?:helper|setup|fixture|conftest|suite|support|runner|common|util)s?", re.I)
DEF_AMBIGUITY = 3  # P3 keeps a name only when at most this many other files define it


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout


class Repo:
    def __init__(self, case, report):
        self.case, self.dir, self.head = case, rb.repo_dir(case), case["head"]
        self.merge_base = report["merge_base"]
        self.size = {}
        for row in git(self.dir, "ls-tree", "-r", "-l", self.head).splitlines():
            meta, path = row.split("\t", 1)
            parts = meta.split()
            if parts[1] == "blob":
                self.size[path] = int(parts[3]) if parts[3].isdigit() else 0
        self.paths = set(self.size)
        self._text, self._defs = {}, None
        self.unresolved = collections.Counter()

    def text(self, path):
        if path not in self._text:
            self._text[path] = git(self.dir, "cat-file", "-p", f"{self.head}:{path}") if path in self.paths else ""
        return self._text[path]

    def suffix(self, rest, exts):
        hits = [p for p in self.paths for e in exts if p.endswith("/" + rest + e) or p == rest + e]
        return hits if 0 < len(set(hits)) <= 3 else []

    # P1
    def manifests(self, path):
        out, d = [], posixpath.dirname(path)
        while True:
            out += [p for p in self.paths if posixpath.dirname(p) == d and MANIFEST.fullmatch(posixpath.basename(p))]
            if not d:
                return out
            d = posixpath.dirname(d)

    # P2
    def imports(self, path):
        text, d, out = self.text(path), posixpath.dirname(path), []
        ext = posixpath.splitext(path)[1]
        if ext in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}:
            for spec in JS_IMPORT.findall(text):
                if spec.startswith("."):
                    base = posixpath.normpath(posixpath.join(d, spec))
                    hit = [base + e for e in JS_EXT if base + e in self.paths]
                elif spec[:1] in "~@" and "/" in spec:  # path alias such as ~core/x or @/x: suffix match
                    hit = self.suffix(spec.split("/", 1)[1] if spec.startswith("@/") else spec.lstrip("~"), JS_EXT[1:])
                else:
                    continue  # bare package import
                out += hit[:1] if spec.startswith(".") else hit
                if not hit:
                    self.unresolved[ext] += 1
        elif ext == ".py":
            for frm, names, imp in PY_IMPORT.findall(text):
                mod = frm or imp
                if mod.startswith("."):
                    up = len(mod) - len(mod.lstrip("."))
                    base = d
                    for _ in range(up - 1):
                        base = posixpath.dirname(base)
                    mod_path = posixpath.join(base, mod.lstrip(".").replace(".", "/")).strip("/")
                    cands = [mod_path + ".py", mod_path + "/__init__.py"]
                    cands += [posixpath.join(mod_path, n.strip()) + ".py" for n in re.split(r"[,()\s]+", names) if n.strip()]
                    hit = [c for c in cands if c in self.paths]
                else:
                    rest = mod.replace(".", "/")
                    hit = self.suffix(rest, [".py", "/__init__.py"])
                    for n in re.split(r"[,()\s]+", names):
                        if n.strip() and n.strip() != "*":
                            hit += self.suffix(rest + "/" + n.strip(), [".py"])
                out += hit
                if not hit and "." in mod:
                    self.unresolved[ext] += 1
        elif ext == ".rb":
            for kind, spec in RB_IMPORT.findall(text):
                hit = ([posixpath.normpath(posixpath.join(d, spec)) + ".rb"] if kind == "require_relative"
                       else self.suffix(spec, [".rb"]))
                hit = [h for h in hit if h in self.paths]
                out += hit
                if not hit and "/" in spec:
                    self.unresolved[ext] += 1
        elif ext == ".go":
            mods = [(posixpath.dirname(p), re.search(r"^module\s+(\S+)", self.text(p), re.M))
                    for p in self.paths if posixpath.basename(p) == "go.mod"]
            block = re.search(r"import\s*\((.*?)\)", text, re.S)
            specs = GO_IMPORT.findall(block[1]) if block else re.findall(r'^import\s+"([^"]+)"', text, re.M)
            for spec in specs:
                for root, m in mods:
                    if m and spec.startswith(m[1] + "/"):
                        pkg = posixpath.join(root, spec[len(m[1]) + 1:])
                        out += [p for p in self.paths if posixpath.dirname(p) == pkg and p.endswith(".go")
                                and not p.endswith("_test.go")]
        elif ext == ".rs":
            crate = d
            while crate and posixpath.join(posixpath.dirname(crate), "Cargo.toml") not in self.paths:
                crate = posixpath.dirname(crate)
            for mod, use in RS_MOD.findall(text):
                name = mod or use
                base = d if mod else crate
                hit = [c for c in (posixpath.join(base, name + ".rs"), posixpath.join(base, name, "mod.rs"))
                       if c in self.paths]
                out += hit
                if not hit:
                    self.unresolved[ext] += 1
        elif ext in {".kt", ".kts", ".java", ".cs"}:
            self.unresolved[ext] += len(re.findall(r"^\s*(?:import|using)\s", text, re.M))
        return out

    # P3
    def defs(self):
        if self._defs is None:
            self._defs = collections.defaultdict(set)
            grep = git(self.dir, "grep", "-I", "-n", "-E",
                       r"(def|class|function|const|let|var|fn|struct|enum|trait|type|interface|func|fun|val|module|object)"
                       r"[[:space:]]|exports\.", self.head)
            for row in grep.splitlines():
                parts = row.split(":", 3)
                if len(parts) < 4:
                    continue
                for m in DEF.finditer(parts[3]):
                    self._defs[m[1] or m[2]].add(parts[1])
        return self._defs

    def added_identifiers(self, files):
        diff = git(self.dir, "diff", "--no-ext-diff", "--unified=0", self.merge_base, self.head, "--", *files)
        return {t for row in diff.splitlines() if row.startswith("+") and not row.startswith("+++")
                for t in IDENT.findall(row)}

    # P4
    def test_support(self, path):
        name, d = posixpath.basename(path), posixpath.dirname(path)
        is_test = TEST_FILE.search(name) or any(TEST_DIR.match(s) for s in d.split("/"))
        if is_test:
            dirs, cur = [d], d
            segs = d.split("/")
            top = min((i for i, s in enumerate(segs) if TEST_DIR.match(s)), default=None)  # topmost test dir
            while top is not None and cur and len(cur.split("/")) > top + 1:
                cur = posixpath.dirname(cur)
                dirs.append(cur)
            return [p for p in self.paths if posixpath.dirname(p) in dirs and p != path
                    and HELPER.search(posixpath.basename(p))]
        stem = name.split(".")[0]
        pat = re.compile(rf"^(?:{re.escape(stem)}(?:\.test|\.spec|_test|_spec)\.\w+|test_{re.escape(stem)}\.\w+)$")
        return [p for p in self.paths if pat.match(posixpath.basename(p))][:3]


def packages(repo, batch_files, reviewed):
    files = sorted(batch_files)
    pk = {"P1": {m for f in files for m in repo.manifests(f)},
          "P2": {i for f in files for i in repo.imports(f)},
          "P4": {t for f in files for t in repo.test_support(f)},
          "P5": set(reviewed) - set(files)}
    defs = repo.defs()
    p3, p3s = set(), set()
    for name in repo.added_identifiers(files):
        where = defs.get(name, set()) - set(files)
        if 0 < len(where) <= DEF_AMBIGUITY:
            p3 |= where
        if len(where) == 1 and len(defs.get(name, ())) == 1:  # strict: the name has exactly one definition repo-wide
            p3s |= where
    pk["P3"], pk["P3s"] = p3, p3s
    return {k: v - set(files) for k, v in pk.items()}


def history_maps(con):
    """first-pass batch key -> units; unit -> set of passes; discovery output findings with pass."""
    batches, passes, found = collections.defaultdict(set), collections.defaultdict(set), []
    for task, result in con.execute("select task, result from attempts where stage='analysis'"):
        m = analyze.TASK.match(task)
        if not m or not result:
            continue
        out = json.loads(result).get("output")
        if not isinstance(out, dict):
            continue
        p = 2 if m[2] else 1
        for u in out.get("completed_units") or []:
            passes[u].add(p)
            if p == 1:
                batches[m[1]].add(u)
        for f in out.get("findings") or []:
            found.append((p, f.get("path"), f.get("start_line"), (f.get("content") or "")[:80]))
    return batches, passes, found


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))] if values else 0


def main():
    rows = json.loads((DATA / "q1_rows.json").read_text())
    for r in rows:
        r["q1_final"] = "A" if r["q1"] == "D" and tables.key_of(r["pr"], r["index"]) else r["q1"]
    need = {}
    for r in rows:
        if r["q1_final"] == "D":
            k = next(k for k in NEEDED if r["pr"].startswith(k[0]) and k[1] == r["index"])
            need[(r["pr"], r["index"])] = NEEDED[k]
    cost = collections.defaultdict(list)
    d_cov, a_info, found_pass = [], [], collections.Counter()
    unresolved = collections.Counter()
    covered_by_run = {}
    for label in analyze.LABELS:
        details = rb.judged(label)
        for case in rb.select_cases("dev"):
            report = rb.read_report(rb.LOCAL / "runs" / label / f"{case['id']}.json")
            con = analyze.history_db(label, report.get("run_id"))
            batches, passes, found = history_maps(con)
            con.close()
            repo = Repo(case, report)
            units = {u["key"]: u for u in report.get("units") or []}
            reviewed = {u["path"] for u in units.values()}
            pkg_of = {}
            for key, ukeys in batches.items():
                files = {units[u]["path"] for u in ukeys if u in units}
                pkg = packages(repo, files, reviewed)
                pkg_of[key] = (files, pkg)
                acc = set()
                cost["P3s"].append(sum(repo.size.get(p, 0) for p in pkg["P3s"]))
                for rule in RULES:
                    cost[rule].append(sum(repo.size.get(p, 0) for p in pkg[rule]))
                    acc |= pkg[rule]
                    cost["cum:" + rule].append(sum(repo.size.get(p, 0) for p in acc))
            unresolved.update(repo.unresolved)
            # Check 1
            for r in rows:
                if r["label"] != label or r["pr"] != case["id"] or r["q1_final"] != "D":
                    continue
                alts = need[(r["pr"], r["index"])]
                gs, ge = r["lines"]
                gunits = {u for u, x in units.items() if x["path"] == r["file"]
                          and x["start_line"] <= ge and gs <= x["end_line"]}
                pk = collections.defaultdict(set)
                for key, (files, pkg) in pkg_of.items():
                    if batches[key] & gunits:
                        for rule in RULES + ["P3s"]:
                            pk[rule] |= pkg[rule]
                d_cov.append({"label": label, "pr": r["pr"], "index": r["index"], "prtext": alts is None,
                              "in": {rule: bool(alts) and any(a in pk[rule] for a in alts) for rule in RULES + ["P3s"]},
                              "exists": bool(alts) and any(a in repo.paths for a in alts)})
            # Check 2
            pub = report.get("findings") or []
            for r in rows:
                if r["label"] != label or r["pr"] != case["id"] or r["q1_final"] != "A":
                    continue
                gs, ge = r["lines"]
                gunits = [x for x in units.values() if x["path"] == r["file"]
                          and x["start_line"] <= ge and gs <= x["end_line"]]
                a_info.append({"label": label, "pr": r["pr"], "index": r["index"],
                               "second_pass": any(2 in passes.get(u["key"], ()) for u in gunits),
                               "unit_has_published": any(f.get("path") == r["file"] and any(
                                   u["start_line"] <= (f.get("start_line") or 0) <= u["end_line"] for u in gunits)
                                   for f in pub)})
            cov = {}
            for c in details.get(case["id"], {}).get("candidate_findings", []):
                for i in c.get("covered_golden_indices") or []:
                    hits = {p for p, path, s, txt in found if path == c["file"] and s == c["start_line"]
                            and txt == (c.get("message") or "")[:80]}
                    cov.setdefault(i, set()).update(hits or {"unmatched"})
            covered_by_run[(label, case["id"])] = cov
    # ---- Check 1 output
    out = ["## Check 1: deterministic packages vs D misses\n"]
    file_rows = [x for x in d_cov if not x["prtext"]]
    out.append(f"D misses {len(d_cov)} (unique {len({(x['pr'], x['index']) for x in d_cov})}); "
               f"PR-text rows {sum(x['prtext'] for x in d_cov)} (unique "
               f"{len({(x['pr'], x['index']) for x in d_cov if x['prtext']})}) not fixable locally; "
               f"needed file present in head tree {sum(x['exists'] for x in file_rows)}/{len(file_rows)}\n")
    out.append("| rule | D misses covered | unique goldens | cumulative misses | cumulative unique | "
               "extra bytes/batch median | P90 | cumulative median | cumulative P90 |")
    out.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    acc_rows = set()
    for rule in RULES:
        hit = [x for x in d_cov if x["in"][rule]]
        acc_rows |= {(x["label"], x["pr"], x["index"]) for x in hit}
        acc_u = {(p, i) for _, p, i in acc_rows}
        out.append(f"| {rule} | {len(hit)} | {len({(x['pr'], x['index']) for x in hit})} | {len(acc_rows)} | "
                   f"{len(acc_u)} | {statistics.median(cost[rule]):,.0f} | {pct(cost[rule], .9):,} | "
                   f"{statistics.median(cost['cum:' + rule]):,.0f} | {pct(cost['cum:' + rule], .9):,} |")
    s = [x for x in d_cov if x["in"]["P3s"]]
    out.append(f"| P3-strict (unique repo-wide definition) | {len(s)} | {len({(x['pr'], x['index']) for x in s})} | | | "
               f"{statistics.median(cost['P3s']):,.0f} | {pct(cost['P3s'], .9):,} | | |")
    cum2 = [x for x in d_cov if any(x["in"][r] for r in ("P1", "P2", "P3s", "P4", "P5"))]
    out.append(f"\nP1+P2+P3-strict+P4+P5 cumulative: {len(cum2)} misses, "
               f"{len({(x['pr'], x['index']) for x in cum2})} unique")
    out.append(f"\nbatches measured: {len(cost['P1'])} (4 runs); unresolved import statements by extension: "
               f"{dict(unresolved)}")
    per_golden = collections.defaultdict(set)
    for x in d_cov:
        per_golden[(x["pr"][:22], x["index"])] |= {r for r in RULES if x["in"][r]}
    out.append("\nper unique D golden (rules that include a needed file in at least one run):")
    for k, v in sorted(per_golden.items()):
        alts = next(n for kk, n in NEEDED.items() if k[0].startswith(kk[0][:len(k[0])]) and kk[1] == k[1]) \
            if False else None
        out.append(f"- {k[0]} #{k[1]}: {sorted(v) or 'none'}")
    # ---- Check 2 output
    out.append("\n## Check 2: A misses, second pass and findability\n")
    sp = collections.Counter((x["second_pass"], x["unit_has_published"]) for x in a_info)
    out.append(f"A misses {len(a_info)}: in units with a second pass {sum(v for (s, _), v in sp.items() if s)}, "
               f"without {sum(v for (s, _), v in sp.items() if not s)}; "
               f"unit shares a published finding {sum(v for (_, p), v in sp.items() if p)}")
    a_goldens = collections.defaultdict(list)
    for x in a_info:
        a_goldens[(x["pr"], x["index"])].append(x)
    found_some = {k: v for k, v in a_goldens.items() if len(v) < 4}
    origin = collections.Counter()
    for (pr, idx), v in found_some.items():
        missed = {x["label"] for x in v}
        for label in analyze.LABELS:
            if label in missed:
                continue
            src = covered_by_run.get((label, pr), {}).get(idx)
            origin["+".join(sorted(map(str, src))) if src else "covered-but-not-mapped"] += 1
    out.append(f"unique A goldens {len(a_goldens)}: found in >=1 of 4 runs {len(found_some)}, never found "
               f"{len(a_goldens) - len(found_some)}")
    out.append(f"distribution of runs missed for A goldens: {dict(collections.Counter(len(v) for v in a_goldens.values()))}")
    out.append(f"origin pass of the covering finding in runs where an A golden was found: {dict(origin)}")
    never = [k for k in a_goldens if k not in found_some]
    nsp = collections.Counter(any(x["second_pass"] for x in a_goldens[k]) for k in never)
    out.append(f"never-found A goldens whose unit got a second pass in >=1 run: {nsp[True]}/{len(never)}")
    text = "\n".join(out) + "\n"
    (DATA / "followup.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
