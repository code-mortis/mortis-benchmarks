import json
import unittest

import crb


class AdapterTest(unittest.TestCase):
    def test_only_published_findings_become_comments(self):
        report = {"findings": [{"path": "a.py", "inline_line": 7, "end_line": 9, "content": "Null crash in f()",
                                "trigger": "t", "consequence": "c"}],
                  "candidates": [{"snapshot": {"path": "a.py", "end_line": 9, "content": "Null crash in f()"}},
                                 {"snapshot": {"path": "b.py", "end_line": 2, "content": "Rejected idea"},
                                  "result": {"verdict": "rejected"}}]}
        comments = crb.review_comments(report)
        self.assertEqual([(c["path"], c["line"], c["body"]) for c in comments], [("a.py", 7, "Null crash in f()")])
        self.assertEqual([c["body"] for c in crb.candidate_comments(report)], ["Null crash in f()", "Rejected idea"])

    def test_failed_case_has_no_comments(self):
        self.assertEqual(crb.review_comments({}), [])


class ScoreTest(unittest.TestCase):
    def test_profiles_exclude_out_of_scope_matches(self):
        evaluations = {"pr1": {"mortis": {"true_positives": [{"golden_comment": "g1"}, {"golden_comment": "g2"}],
                                          "false_negatives": [{"golden_comment": "g3"}], "fp": 1}},
                       "pr2": {"mortis": {"skipped": True}}}
        categories = {"g1": "bug", "g2": "style", "g3": "perf"}
        core = crb.score_tools(evaluations, categories, "core")["mortis"]
        self.assertEqual((core["tp"], core["fp"], core["fn"], core["prs"]), (1, 1, 1, 1))
        self.assertEqual((core["precision"], core["recall"], core["f1"]), (0.5, 0.5, 0.5))
        strict = crb.score_tools(evaluations, categories, "strict")["mortis"]
        self.assertEqual((strict["tp"], strict["fn"]), (1, 0))
        self.assertAlmostEqual(crb.fbeta(0.5, 1.0, 2), 0.8333, places=4)

    @unittest.skipUnless((crb.LOCAL / "upstream/offline/results").exists(), "pinned Martian checkout not in .local")
    def test_reproduces_published_reference(self):
        martian = crb.LOCAL / "upstream"
        evaluations = json.loads((martian / "offline/results/anthropic_claude-opus-4-5-20251101/evaluations.json")
                                 .read_text())
        scores = crb.score_tools(evaluations, crb.golden_categories(martian), "core", {"qodo-extended-v2"})
        self.assertEqual(scores["qodo-extended-v2"]["f1"], 0.6581)


if __name__ == "__main__":
    unittest.main()
