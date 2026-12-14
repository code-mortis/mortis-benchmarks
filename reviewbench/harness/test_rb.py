import unittest

import rb

CASE = {"id": "o_r_7-aaaaaaaa", "repo": "https://github.com/o/r", "nwo": "o/r", "mirror": "o_r", "pr_number": 7,
        "base": "b" * 40, "head": "a" * 40}


class AdaptTest(unittest.TestCase):
    def test_findings_follow_the_judging_input_format(self):
        report = {"findings": [{"path": "src/a.py", "start_line": 10, "end_line": 12, "content": "Null crash in f()"},
                               {"path": "src/b.py", "end_line": 4, "inline_line": 4, "content": "Single line"},
                               {"path": "src/c.py", "content": "No location"}],
                  "candidates": [{"snapshot": {"path": "x.py", "start_line": 1, "content": "Rejected"}}],
                  "usage": {"total_tokens": 900}}
        data = rb.findings_file(CASE, report, {"wall_seconds": 1.5})
        self.assertEqual(data["pr"], {"repo": "https://github.com/o/r", "pr_number": 7, "base": "b" * 40,
                                      "head": "a" * 40})
        self.assertEqual(data["agent"], "mortis")
        self.assertEqual([(f["file"], f["start_line"], f["end_line"], f["message"]) for f in data["findings"]],
                         [("src/a.py", 10, 12, "Null crash in f()"), ("src/b.py", 4, 4, "Single line")])
        self.assertTrue(all(f["producer"] == "mortis" for f in data["findings"]))
        self.assertEqual(data["usage"], {"time_in_ms": 1500, "total_tokens": 900})

    def test_all_candidates_arm_includes_rejected_candidates(self):
        report = {"findings": [{"path": "a.py", "start_line": 3, "content": "Published"}],
                  "candidates": [{"snapshot": {"path": "a.py", "start_line": 3, "content": "Published"},
                                  "result": {"verdict": "confirmed"}},
                                 {"snapshot": {"path": "b.py", "start_line": 8, "end_line": 9, "content": "Rejected"},
                                  "result": {"verdict": "rejected"}}]}
        data = rb.findings_file(CASE, report, {}, all_candidates=True)
        self.assertEqual([f["message"] for f in data["findings"]], ["Published", "Rejected"])

    def test_failed_case_keeps_an_empty_findings_file(self):
        data = rb.findings_file(CASE, {}, {})
        self.assertEqual(data["findings"], [])
        self.assertNotIn("usage", data)


class SubsetTest(unittest.TestCase):
    def test_frozen_manifest_has_25_cases(self):
        manifest = rb.load_manifest()
        self.assertEqual(manifest["reviewbench_commit"], rb.REVIEWBENCH_COMMIT)
        self.assertEqual(len(manifest["cases"]), 25)
        self.assertEqual(len({c["nwo"] for c in manifest["cases"]}), 25)

    def test_dev_and_holdout_partition_the_test_set(self):
        dev = {c["id"] for c in rb.select_cases("dev")}
        holdout = {c["id"] for c in rb.select_cases("holdout")}
        self.assertEqual(len(dev), 12)
        self.assertFalse(dev & holdout)
        self.assertEqual(dev | holdout, {c["id"] for c in rb.select_cases("all")})

    def test_screen_select_skips_test_prs_test_repos_and_large_prs(self):
        def pr(nwo, number, lines):
            return {"repo": f"https://github.com/{nwo}", "nwo": nwo, "pr_number": number, "lines_added": lines}
        test = [pr("t/a", 1, 10)]
        corpus = [*test, pr("T/A", 2, 10), pr("o/big", 3, 301), *[pr(f"o/r{i}", i, 300) for i in range(5)]]
        chosen = rb.screen_select(corpus, test, size=3)
        self.assertEqual(len(chosen), 3)
        self.assertTrue(all(e["nwo"].startswith("o/r") for e in chosen))
        self.assertEqual(chosen, rb.screen_select(list(reversed(corpus)), test, size=3))

    def test_screen_set_is_outside_the_test_set(self):
        screen = rb.select_cases("screen")
        self.assertEqual(len(rb.load_manifest(rb.SCREEN_MANIFEST)["cases"]), rb.SCREEN_SIZE)
        self.assertEqual(len(screen), 15)
        self.assertFalse({c["nwo"].lower() for c in screen} & {c["nwo"].lower() for c in rb.select_cases("all")})
        self.assertTrue(all(c["lines_changed"] <= rb.SCREEN_MAX_LINES for c in screen))

    def test_only_must_stay_inside_the_set(self):
        holdout_case = rb.select_cases("holdout")[0]["id"]
        with self.assertRaises(SystemExit):
            rb.select_cases("dev", [holdout_case])


class ArmTest(unittest.TestCase):
    def test_engine_is_a_pinned_release(self):
        self.assertEqual(rb.mortis_command()[-3:], ["--from", rb.PROTOCOL["engine_package"], "mortis"])
        self.assertRegex(rb.PROTOCOL["engine_package"], r"^mortis-engine==\d+\.\d+\.\d+$")
        self.assertIn(rb.PROTOCOL["engine_package"], rb.launcher_command())

    def test_every_arm_uses_supported_keys(self):
        for name in rb.PROTOCOL["arms"]:
            rb.arm_config(name)
        with self.assertRaises(SystemExit):
            rb.arm_config("missing")

    def test_baseline_uses_the_plain_cli(self):
        arm = rb.arm_config("baseline")
        self.assertIsNone(rb.arm_overrides(arm, CASE))
        self.assertEqual(rb.arm_env(arm, CASE), {})
        self.assertEqual(rb.review_command({}), rb.mortis_command())

    def test_combo_merges_the_arms_it_extends(self):
        combo = rb.arm_config("combo")
        self.assertEqual(combo["overrides"]["review_sensitivity"], "broad")
        self.assertIn("**/test_*.py", combo["overrides"]["rules"]["include"])
        self.assertEqual(combo["flags"], ["--second-pass"])
        self.assertIn("RB_REVIEW_OVERRIDES", rb.arm_env(combo, CASE))

    def test_wide_arm_selects_the_prompt_variant(self):
        env = rb.arm_env(rb.arm_config("wide"), CASE)
        self.assertEqual(env, {"RB_PROMPT_VARIANT": "W"})
        self.assertEqual(rb.review_command(env), rb.launcher_command())

    def test_hunks_arm_selects_the_discovery_variant(self):
        self.assertEqual(rb.arm_env(rb.arm_config("hunks"), CASE), {"RB_PROMPT_VARIANT": "H"})
        import prompt_variants
        self.assertIn("H", prompt_variants.VARIANTS)
        self.assertTrue(prompt_variants.NOMINATE_H.endswith(prompt_variants.NOMINATE))

    def test_alternative_arms(self):
        self.assertEqual(rb.arm_env(rb.arm_config("refute"), CASE), {"RB_PROMPT_VARIANT": "R"})
        self.assertEqual(rb.arm_env(rb.arm_config("lenses"), CASE), {"RB_PROMPT_VARIANT": "L"})
        self.assertEqual(rb.arm_config("graph")["flags"], ["--graph"])

    def test_recall_research_arms(self):
        self.assertEqual(rb.arm_env(rb.arm_config("light-refute"), CASE), {"RB_PROMPT_VARIANT": "F+R"})
        self.assertEqual(rb.arm_env(rb.arm_config("split"), CASE), {"RB_PROMPT_VARIANT": "D"})
        self.assertEqual(rb.arm_env(rb.arm_config("scope"), CASE), {"RB_PROMPT_VARIANT": "S"})
        self.assertEqual(rb.arm_env(rb.arm_config("scope-broad"), CASE),
                         {"RB_REVIEW_OVERRIDES": '{"review_sensitivity": "broad"}', "RB_PROMPT_VARIANT": "S"})

    def test_light_candidates_get_placeholder_fields_and_local_evidence(self):
        import types

        import prompt_variants as v
        unit = types.SimpleNamespace(key="u1", path="a.py", source_sha="s", start_line=5)
        sources = [{"source_id": "id-a", "path": "a.py", "revision": "s", "start_line": 5}]
        light = {"unit_key": "u1", "path": "a.py", "start_line": 7, "end_line": 8, "content": "Claim",
                 "defect_class": "logic", "confidence": "low"}
        data = v.light_to_full({"task_key": "t", "completed_units": ["u1"], "findings": [light]},
                               types.SimpleNamespace(units=[unit]), sources)
        finding = data["findings"][0]
        self.assertEqual(finding["trigger"], v.PLACEHOLDER)
        self.assertEqual(finding["category"], "logic")
        self.assertEqual(finding["evidence"], [{"source_id": "id-a", "start_line": 7, "end_line": 8}])
        self.assertNotIn("confidence", finding)

    def test_lens_outcomes_merge_into_completed_base_units_only(self):
        import prompt_variants as v
        a, b = {"path": "x.py", "start_line": 1}, {"path": "x.py", "start_line": 9}
        merged, added = v.merge_lens_outcomes({
            "u1": {"status": "completed", "comments": [a]}, "u1:lens": {"status": "completed", "comments": [a, b]},
            "u2": {"status": "failed", "error": "x"}, "u2:lens": {"status": "completed", "comments": [b]},
            "u3": {"status": "completed", "comments": []}, "u3:lens": {"status": "failed", "error": "x"}})
        self.assertEqual(set(merged), {"u1", "u2", "u3"})
        self.assertEqual(merged["u1"]["comments"], [a, b])
        self.assertEqual(added, 1)
        self.assertEqual(merged["u2"], {"status": "failed", "error": "x"})

    def test_test_look_arm_is_the_only_discovery_look(self):
        arm = rb.arm_config("test-look")
        self.assertEqual(arm["flags"], ["--second-pass=off"])
        self.assertEqual(rb.arm_env(arm, CASE), {"RB_REVIEW_OVERRIDES": '{"context_package": true}',
                                                  "RB_PROMPT_VARIANT": "T"})

    def test_test_look_rewrites_each_batch_and_skips_failed_ones(self):
        import json
        import types

        import prompt_variants as v

        class Request(types.SimpleNamespace):
            def model_copy(self, update):
                return Request(**{**vars(self), **update})

        message = lambda role, content: types.SimpleNamespace(role=role, content=content)  # noqa: E731
        payload = {"task_key": "t", "remaining_source_rounds": 4, "assigned_units": []}
        ok = types.SimpleNamespace(error=None, options={"effort": "high"}, request=Request(
            instructions="Base.", effort="high", messages=[message("user", json.dumps(payload))]))
        failed = types.SimpleNamespace(error="x", options={"effort": "high"}, request=None)
        v.test_look([ok, failed], message)
        self.assertTrue(ok.request.instructions.startswith("Base. This is a specialist discovery request"))
        self.assertEqual(json.loads(ok.request.messages[0].content)["remaining_source_rounds"], 1)
        self.assertEqual((ok.options["effort"], ok.request.effort), ("low", "high"))
        self.assertEqual(failed.options, {"effort": "high"})

    def test_pr_text_arm_sets_a_bounded_background(self):
        texts = {CASE["id"]: {"title": "Fix cache", "body": "x" * 30000}}
        overrides = rb.arm_overrides({"pr_text": True, "overrides": {"review_sensitivity": "broad"}}, CASE, texts)
        self.assertEqual(overrides["review_sensitivity"], "broad")
        self.assertTrue(overrides["background"].startswith("Pull request title: Fix cache"))
        self.assertEqual(len(overrides["background"]), rb.BACKGROUND_LIMIT)

    def test_tests_arm_includes_default_test_files(self):
        include = rb.arm_config("tests")["overrides"]["rules"]["include"]
        self.assertIn("**/test_*.py", include)
        self.assertIn("**/src/test/java/**", include)


class MissTest(unittest.TestCase):
    GOLDEN = {"file": "src/a.py", "start_line": 20, "end_line": 22}

    def report(self, **extra):
        return {"coverage": {"selected": [{"path": "src/a.py"}], "failed": []}, **extra}

    def test_causes(self):
        cause = rb.miss_cause
        self.assertEqual(cause(self.GOLDEN, 0, {0}, {}, {}), "covered")
        excluded = {"excluded_files": [{"path": "src/a.py", "reason": "excluded"}]}
        self.assertEqual(cause(self.GOLDEN, 0, set(), excluded, {"src/a.py": "default_test"}), "excluded:default_test")
        self.assertEqual(cause(self.GOLDEN, 0, set(), {"coverage": {"selected": []}}, {}), "not_in_review_scope")
        self.assertEqual(cause(self.GOLDEN, 0, set(), self.report(), {}), "no_candidate_in_file")
        near = self.report(findings=[{"path": "src/a.py", "start_line": 25, "end_line": 30}])
        self.assertEqual(cause(self.GOLDEN, 0, set(), near, {}), "published_nearby_other_issue")
        rejected = self.report(candidates=[{"snapshot": {"path": "src/a.py", "start_line": 18, "end_line": 19},
                                            "result": {"verdict": "rejected"}}])
        self.assertEqual(cause(self.GOLDEN, 0, set(), rejected, {}), "candidate_nearby_rejected")
        far = self.report(candidates=[{"snapshot": {"path": "src/a.py", "start_line": 200, "end_line": 210},
                                       "result": {"verdict": "confirmed"}}])
        self.assertEqual(cause(self.GOLDEN, 0, set(), far, {}), "same_file_other_issue")

    def test_directory_exclusion_matches_children(self):
        self.assertEqual(rb.excluded_reason("src/.agents/x.md", {"src/.agents": "mandatory_exclusion"}),
                         "mandatory_exclusion")
        self.assertIsNone(rb.excluded_reason("src/agents.py", {"src/agent": "x"}))


if __name__ == "__main__":
    unittest.main()


class TimingTest(unittest.TestCase):
    def request(self, stage, key, queued, started, finished, status="completed"):
        return {"stage": stage, "task_key": key, "status": status,
                "queued_at": queued, "started_at": started, "finished_at": finished}

    def test_request_timing_groups_stages_and_measures_wait(self):
        requests = [self.request("analysis", "pr:x:round:0", 100.0, 100.0, 130.0),
                    self.request("analysis", "pr:x:discovery:2:round:0", 130.0, 131.0, 160.0),
                    self.request("assessment", "candidate-a", 130.0, 140.0, 150.0),
                    self.request("assessment", "candidate-b", 131.0, 150.0, 155.0, status="failed"),
                    self.request("summary", "summary", 160.0, 160.0, 165.0),
                    {"stage": "analysis", "task_key": "pr:y:round:0"}]  # an older engine record without times
        timing = rb.request_timing(requests)
        self.assertEqual(timing["untimed_requests"], 1)
        self.assertEqual(timing["span_seconds"], 65.0)
        self.assertEqual(timing["first_assessment_seconds"], 50.0)
        self.assertEqual(timing["stages"]["discovery_1"], {"requests": 1, "start": 0.0, "end": 30.0,
                                                           "wait_seconds": 0.0, "busy_seconds": 30.0})
        self.assertEqual(timing["stages"]["discovery_2"]["wait_seconds"], 1.0)
        self.assertEqual(timing["stages"]["assessment"], {"requests": 2, "start": 30.0, "end": 55.0,
                                                          "wait_seconds": 29.0, "busy_seconds": 15.0})
        self.assertEqual(set(timing["stages"]), {"discovery_1", "discovery_2", "assessment", "summary"})

    def test_reports_without_request_times_have_no_timing(self):
        self.assertIsNone(rb.request_timing([{"stage": "analysis", "task_key": "pr:x:round:0"}]))
        self.assertIsNone(rb.request_timing([]))

    def test_timing_line_tolerates_untimed_runs(self):
        rows = [{"wall_seconds": 60.0, "timing": None}, {"wall_seconds": 120.0, "timing": rb.request_timing(
            [self.request("assessment", "candidate-a", 0.0, 4.0, 10.0)])}]
        line = rb.timing_line(rows)
        self.assertIn("90.0", line)
        self.assertIn(" 1/2", line)


class TargetsTest(unittest.TestCase):
    def test_target_counts_use_case_and_golden_index(self):
        targets = {"sometimes_found": [["pr-a", 1], ["pr-b", 0]], "never_found": [["pr-a", 2]]}
        self.assertEqual(rb.target_counts({("pr-a", 1), ("pr-a", 3)}, targets), {"sometimes_found": 1, "never_found": 0})
        self.assertEqual(rb.target_counts({("pr-a", 2), ("pr-b", 0)}, targets), {"sometimes_found": 1, "never_found": 1})

    def test_frozen_targets_partition_dev_golden_indices(self):
        targets = __import__("json").loads(rb.LATENCY_TARGETS.read_text())
        s = {tuple(x) for x in targets["sometimes_found"]}
        n = {tuple(x) for x in targets["never_found"]}
        self.assertEqual((len(s), len(n)), (39, 64))
        self.assertFalse(s & n)
        self.assertTrue({pr for pr, _ in s | n} <= set(rb.PROTOCOL["subsets"]["dev"]))


class DuplicateTest(unittest.TestCase):
    def test_duplicate_hits_count_goldens_covered_twice(self):
        details = {"pr-a": {"candidate_findings": [{"covered_golden_indices": [1]}, {"covered_golden_indices": [1, 2]},
                                                   {"covered_golden_indices": [1]}, {"covered_golden_indices": []}]},
                   "pr-b": {"candidate_findings": [{"covered_golden_indices": [1]}]}}
        self.assertEqual(rb.duplicate_hits(details), {"goldens": 1, "extra_findings": 2})


class ApplyDedupeTest(unittest.TestCase):
    def test_merged_away_keeps_the_most_severe_then_the_first(self):
        import apply_dedupe_replay as apply
        findings = [{"id": "a", "severity": "low"}, {"id": "b", "severity": "critical"},
                    {"id": "c", "severity": "medium"}, {"id": "d", "severity": "medium"}]
        self.assertEqual(apply.merged_away(findings, [["a", "b"], ["d", "c"]]), {"a", "d"})
