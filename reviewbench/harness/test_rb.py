import unittest

import rb

CASE = {"id": "o_r_7-aaaaaaaa", "repo": "https://github.com/o/r", "nwo": "o/r", "mirror": "o_r", "pr_number": 7,
        "base": "b" * 40, "head": "a" * 40}


class AdaptTest(unittest.TestCase):
    def test_findings_follow_the_judging_input_format(self):
        report = {"findings": [{"path": "src/a.py", "start_line": 10, "end_line": 12, "content": "Null crash in f()"},
                               {"path": "src/b.py", "end_line": 4, "inline_line": 4, "content": "Single line"},
                               {"path": "src/c.py", "content": "No location"}],
                  "candidates": [{"snapshot": {"path": "x.py", "content": "Rejected"}}],
                  "usage": {"total_tokens": 900}}
        data = rb.findings_file(CASE, report, {"wall_seconds": 1.5})
        self.assertEqual(data["pr"], {"repo": "https://github.com/o/r", "pr_number": 7, "base": "b" * 40,
                                      "head": "a" * 40})
        self.assertEqual(data["agent"], "mortis")
        self.assertEqual([(f["file"], f["start_line"], f["end_line"], f["message"]) for f in data["findings"]],
                         [("src/a.py", 10, 12, "Null crash in f()"), ("src/b.py", 4, 4, "Single line")])
        self.assertTrue(all(f["producer"] == "mortis" for f in data["findings"]))
        self.assertEqual(data["usage"], {"time_in_ms": 1500, "total_tokens": 900})

    def test_failed_case_keeps_an_empty_findings_file(self):
        data = rb.findings_file(CASE, {}, {})
        self.assertEqual(data["findings"], [])
        self.assertNotIn("usage", data)


class ManifestTest(unittest.TestCase):
    def test_frozen_manifest_has_25_cases(self):
        manifest = rb.load_manifest()
        self.assertEqual(manifest["reviewbench_commit"], rb.REVIEWBENCH_COMMIT)
        self.assertEqual(len(manifest["cases"]), 25)
        self.assertEqual(len({c["nwo"] for c in manifest["cases"]}), 25)

    def test_engine_is_the_pinned_release(self):
        self.assertEqual(rb.mortis_command()[-3:], ["--from", rb.PROTOCOL["engine_package"], "mortis"])
        self.assertRegex(rb.PROTOCOL["engine_package"], r"^mortis-engine==\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
