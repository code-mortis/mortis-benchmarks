"""Apply the manual judgments to analyze.py output and print markdown tables (offline, no provider calls).

Run: python3 -I tables.py  (reads q1_rows.json, q2_items.json next to it; writes tables.md)
"""
import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(__file__).resolve().parents[3] / ".local" / "reviewbench" / "miss-analysis"
LABELS = ["dev-726e949-timing-a", "dev-726e949-timing-b", "dev-5baa9d7-independent-a", "dev-5baa9d7-independent-b"]
SHORT = {label: label.split("-", 2)[2] for label in LABELS}

# Q1: heuristic D rows (another file named in the golden text, not in the batch or its reads) that manual reading
# judged NOT required to establish the defect, keyed by (PR prefix, golden index). Reason in the comment.
D_NOT_NEEDED = {
    ("Marvell-Consulting", 0),  # download.path() null on remote browsers: Playwright API knowledge; other file only shows convention
    ("Marvell-Consulting", 1),  # needed controller consumer.ts WAS read; heuristic also matched routes/consumer.ts by basename
    ("PierreJanineh", 0),       # path traversal visible in the handler; AGENTS/CLAUDE.md only restates the rule
    ("PierreJanineh", 1),       # regex flag list vs PR's own CHANGELOG; package.json engines only corroborates
    ("brexhq_CrabTrap", 14),    # silent nil-on-error visible in file; AGENTS.md logging convention only corroborates
    ("konturio", 7),            # the essential file (mountedLayers.ts documenting the stale-state bug) WAS read
    ("mheuss_chronicle", 6),    # swallowed delete error visible in file; main.rs call site only corroborates
    ("k1LoW_gh-copilot", 2),    # committer-date freshness flaw visible in code; PR text only names the better design
    ("k1LoW_gh-copilot", 3),    # duplicate reviews fetch visible in code; PR text claim only corroborates
}

# Q2: manual classification of each rejected/uncertain-nearby miss, keyed by (PR prefix, golden index, run suffix).
# Value: (class, deciding candidate suffix or None, partial match?)
Q2 = {
    # timing-a: no nearby rejected/uncertain candidate describes the golden defect
    **{(p, i, "timing-a"): ("R5", None, False) for p, i in [
        ("Marvell-Consulting", 0), ("Marvell-Consulting", 1), ("Marvell-Consulting", 2), ("Marvell-Consulting", 6),
        ("brexhq_CrabTrap", 3), ("brexhq_CrabTrap", 20), ("brexhq_CrabTrap", 21), ("brianc_node-postgres", 1),
        ("brianc_node-postgres", 4), ("brianc_node-postgres", 24), ("mheuss_chronicle", 6), ("mheuss_chronicle", 14)]},
    # timing-b
    ("Marvell-Consulting", 0, "timing-b"): ("R5", None, False),
    ("Marvell-Consulting", 1, "timing-b"): ("R1", "e2405a2c", False),
    ("Marvell-Consulting", 2, "timing-b"): ("R1", "e2405a2c", False),
    ("Marvell-Consulting", 3, "timing-b"): ("R5", None, False),
    ("Marvell-Consulting", 5, "timing-b"): ("R5", None, False),
    ("Marvell-Consulting", 6, "timing-b"): ("R5", None, False),
    ("ardevd_jadx", 4, "timing-b"): ("R5", None, False),
    ("brianc_node-postgres", 1, "timing-b"): ("R3", "ba9917bc", False),
    ("brianc_node-postgres", 2, "timing-b"): ("R5", None, False),
    ("brianc_node-postgres", 3, "timing-b"): ("R5", None, False),
    ("brianc_node-postgres", 21, "timing-b"): ("R4", "a1eb780a", False),
    ("k1LoW_gh-copilot", 5, "timing-b"): ("R5", None, False),
    ("k1LoW_gh-copilot", 11, "timing-b"): ("R5", None, False),
    ("mheuss_chronicle", 6, "timing-b"): ("R5", None, False),
    # independent-a
    ("Marvell-Consulting", 2, "independent-a"): ("R1", "284fab32", False),
    ("Marvell-Consulting", 3, "independent-a"): ("R2", "cb2b04c1", False),
    ("Marvell-Consulting", 5, "independent-a"): ("R5", None, False),
    ("Marvell-Consulting", 6, "independent-a"): ("R5", None, False),
    ("ardevd_jadx", 4, "independent-a"): ("R3", "3b4c99a6", True),
    ("brexhq_CrabTrap", 0, "independent-a"): ("R1", "17d49ea1", False),
    ("brianc_node-postgres", 1, "independent-a"): ("R5", None, False),
    ("brianc_node-postgres", 3, "independent-a"): ("R5", None, False),
    ("brianc_node-postgres", 21, "independent-a"): ("R4", "72dcc991", False),
    ("mheuss_chronicle", 3, "independent-a"): ("R5", None, False),
    ("sdsykes_fastimage", 2, "independent-a"): ("R5", None, False),
    ("sdsykes_fastimage", 3, "independent-a"): ("R3", "e491183f", True),
    ("sdsykes_fastimage", 4, "independent-a"): ("R3", "7b7dd5f4", False),
    ("superyyrrzz_ForgeMap", 4, "independent-a"): ("R2", "09c0c903", False),
    # independent-b
    ("Marvell-Consulting", 1, "independent-b"): ("R1", "691535e0", False),
    ("ardevd_jadx", 1, "independent-b"): ("R5", None, False),
    ("ardevd_jadx", 4, "independent-b"): ("R3", "496b1976", True),
    ("brexhq_CrabTrap", 3, "independent-b"): ("R5", None, False),
    ("brexhq_CrabTrap", 20, "independent-b"): ("R5", None, False),
    ("brexhq_CrabTrap", 21, "independent-b"): ("R2", "1e3fa163", False),
    ("brianc_node-postgres", 21, "independent-b"): ("R4", "d512415b", False),
    ("k1LoW_gh-copilot", 5, "independent-b"): ("R5", None, False),
    ("k1LoW_gh-copilot", 11, "independent-b"): ("R3", "fd030737", True),
    ("mheuss_chronicle", 6, "independent-b"): ("R5", None, False),
    ("superyyrrzz_ForgeMap", 14, "independent-b"): ("R5", None, False),
}


def key_of(pr, index, extra=()):
    for k in (D_NOT_NEEDED if not extra else Q2):
        if pr.startswith(k[0]) and k[1] == index and (not extra or k[2] == extra):
            return k
    return None


def table(title, counts, rows_order, cols=LABELS):
    out = [f"\n{title}\n", "| | " + " | ".join(SHORT[c] for c in cols) + " | pooled |",
           "|---|" + "---:|" * (len(cols) + 1)]
    for r in rows_order:
        vals = [counts.get((c, r), 0) for c in cols]
        out.append(f"| {r} | " + " | ".join(map(str, vals)) + f" | {sum(vals)} |")
    tot = [sum(counts.get((c, r), 0) for r in rows_order) for c in cols]
    out.append("| total | " + " | ".join(map(str, tot)) + f" | {sum(tot)} |")
    return "\n".join(out)


def main():
    rows = json.loads((DATA / "q1_rows.json").read_text())
    for r in rows:
        r["q1_final"] = "A" if r["q1"] == "D" and key_of(r["pr"], r["index"]) else r["q1"]
    out = []
    classes = ["A", "B", "C", "D", "E"]
    out.append(table("Q1 class per run (misses)", collections.Counter((r["label"], r["q1_final"]) for r in rows), classes))
    out.append(table("Q1 heuristic before manual D review", collections.Counter((r["label"], r["q1"]) for r in rows), classes))
    causes = ["published_nearby_other_issue", "same_file_other_issue", "candidate_nearby_rejected",
              "candidate_nearby_uncertain", "no_candidate_in_file", "not_in_review_scope"]
    pc = collections.Counter((r["q1_final"], r["cause"]) for r in rows)
    out.append("\nQ1 class by miss cause (pooled over 4 runs)\n")
    out.append("| cause | " + " | ".join(classes) + " | total |")
    out.append("|---|" + "---:|" * (len(classes) + 1))
    for c in causes:
        vals = [pc.get((k, c), 0) for k in classes]
        out.append(f"| {c} | " + " | ".join(map(str, vals)) + f" | {sum(vals)} |")
    # stability per unique golden
    by = collections.defaultdict(list)
    for r in rows:
        by[(r["pr"], r["index"])].append(r)
    st = collections.Counter()
    for rs in by.values():
        cls = collections.Counter(r["q1_final"] for r in rs).most_common(1)[0][0]
        st[(len(rs), cls)] += 1
    out.append(f"\nQ1 stability: unique missed golden TPs = {len(by)} (of 126); runs missed vs majority class\n")
    out.append("| missed in | " + " | ".join(classes) + " | total |")
    out.append("|---|" + "---:|" * (len(classes) + 1))
    for n in (4, 3, 2, 1):
        vals = [st.get((n, k), 0) for k in classes]
        out.append(f"| {n}/4 | " + " | ".join(map(str, vals)) + f" | {sum(vals)} |")
    mixed = sum(len({r["q1_final"] for r in rs}) > 1 for rs in by.values())
    out.append(f"\nUnique goldens whose Q1 class differs between runs: {mixed}")
    a_rows = [r for r in rows if r["q1_final"] == "A"]
    out.append(f"\nA rows: batch files median {sorted(r['batch_files'] for r in a_rows)[len(a_rows) // 2]}, "
               f"rows whose batch made >=1 read_source call {sum(r['reads'] > 0 for r in a_rows)}/{len(a_rows)}; "
               f"context_required: {dict(collections.Counter(r['context'] for r in a_rows))}")
    core = {"correctness", "reliability", "security", "performance"}  # rb.CORE_CATEGORIES
    cat = collections.Counter((r["q1_final"], r["category"] in core) for r in rows)
    out.append(f"Core-category share (correctness/reliability/security/performance): A {cat[('A', True)]}/"
               f"{cat[('A', True)] + cat[('A', False)]}, D {cat[('D', True)]}/{cat[('D', True)] + cat[('D', False)]}; "
               f"A by category {dict(collections.Counter(r['category'] for r in a_rows).most_common())}")
    d_rows = [r for r in rows if r["q1_final"] == "D"]
    out.append(f"D rows needing the PR title/description (not sent in this arm): {sum(r.get('needs_pr_text', False) for r in d_rows)}")
    out.append(f"D rows: needed file reviewed in another batch of the same PR {sum(bool(r.get('mentioned_reviewed_elsewhere')) for r in d_rows)}/{len(d_rows)}")

    # Q2
    items = json.loads((DATA / "q2_items.json").read_text())
    misses = {(x["pr"], x["index"], x["label"]): x for x in items}
    q2c, missing = collections.Counter(), []
    for (pr, index, label), x in misses.items():
        k = key_of(pr, index, label.split("-", 2)[2])
        if not k:
            missing.append((pr, index, label))
            continue
        q2c[(label, Q2[k][0])] += 1
    assert not missing, missing
    assert len(misses) == len(Q2), (len(misses), len(Q2))
    out.append(table("Q2 class per run (rejected/uncertain-nearby misses)", q2c, ["R1", "R2", "R3", "R4", "R5", "R6"]))
    partial = sum(v[2] for v in Q2.values())
    out.append(f"\nOf R1-R4, partial matches (same cause, different consequence/trigger): {partial}")
    rounds = collections.Counter()
    for (pr, index, label), x in misses.items():
        k = key_of(pr, index, label.split("-", 2)[2])
        cls, cand, _ = Q2[k]
        if cand:
            r = next(i for i in items if i["pr"] == pr and i["index"] == index and i["label"] == label
                     and i["candidate"].endswith(cand))
            rounds[(cls, r["assessment_rounds"])] += 1
    out.append(f"Assessment rounds of deciding candidates (class, rounds): {dict(sorted(rounds.items()))}")
    text = "\n".join(out) + "\n"
    (DATA / "tables.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
