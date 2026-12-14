"""Review prompt variants for in-memory experiments on the released package. The Engine files stay unchanged.

W (wide): discovery also nominates the non-runtime issues that the ReviewBench golden set holds and the
          mortis-pr-prompt/v3 scope leaves out (API and contract consistency, tests, documentation, accessibility,
          maintainability), and reports each distinct issue on shared lines separately. Assessment confirms such
          an issue when current source verifies it, instead of requiring a runtime trigger. Speculation, pure
          formatting preferences and optional improvements stay excluded.

H (hunks): discovery examines each changed hunk and changed function in turn and reports every distinct defect,
           instead of stopping after the first defect in a unit. Scope, policy and assessment stay unchanged.

R (refute): assessment keeps a plausible candidate unless the supplied source refutes its trigger or consequence.
           Doubt about likelihood, severity or intent is no longer a reason to reject. Discovery is unchanged.
S (scope): discovery and assessment drop the exclusion of style and optional improvements and accept low-severity
           issues that a careful reviewer would ask the author to fix, such as readability, naming, maintainability,
           tests, documentation and accessibility. Pure personal preference and speculation stay excluded. The
           evidence bar is unchanged: a non-runtime issue needs current-source evidence instead of a runtime trigger.
F (light): discovery returns light candidates (unit, lines, a one-sentence claim, a defect class and a confidence)
           and no trigger, consequence, evidence or fix. The harness fills the Engine's required discovery fields with
           a fixed placeholder and the finding lines as the only evidence. Assessment, which already writes its own
           cause, trigger, consequence and evidence, proves or rejects each candidate. Combine with R as "F+R".
D (split): units are at most 24 KiB instead of 48 KiB, and a batch is at most one such unit, so a dense file gets
           several focused requests. Each request of a split file also carries the full current file (up to 64 KiB)
           as supporting source.
L (lenses): each discovery batch gets one parallel specialist request with three narrow lenses (broken or
           inconsistent contracts, state and lifecycle, failure paths), one evidence round and at most 4 findings.
           Its new candidates join the batch's units before assessment. Runs at the same time as discovery.

T (test look): every discovery request becomes a specialist test-coverage look: it lists the behavior the change adds
           and reports only that behavior with no test that can fail for it, at most 4 findings, one evidence round.
           Used with --second-pass=off, so it is the only discovery look; assessment is unchanged.

C (cache): assessment only, no prompt text change. The assessment message puts the diff and the sources before the
           candidate and its review context, and every candidate of one file uses the same provider session. The
           Engine assesses the candidates of one file in sequence, so a later candidate can read the file from the
           provider's prompt cache. The supplied content and the instructions are the same.

Each replacement asserts that the original text exists, so an Engine change cannot turn a variant into a no-op.
The texts are those of mortis-engine 0.1.14 (prompt mortis-pr-prompt/v3, assessment mortis-assessment/v2).
"""

SCOPE = "Analyze every assigned source unit and its diff for correctness, security, reliability and performance. "
SCOPE_W = ("Analyze every assigned source unit and its diff for correctness, security, reliability and performance, "
           "and for the other problems a careful reviewer asks the author to fix before merge: API and contract "
           "inconsistencies, missing or ineffective tests for the changed behavior, documentation and comments that "
           "the change makes wrong, accessibility barriers in changed UI, and maintainability problems the change "
           "introduces. ")
NOMINATE = "A separate assessment stage verifies every finding against the source"
NOMINATE_W = ("Report every distinct issue as its own finding, even when several issues share the same lines; one "
              "finding never stands for another. " + NOMINATE)
STYLE = "Do not report style preferences or optional improvements. "
STYLE_W = ("Do not report pure formatting or naming preferences, or optional improvements that the author need not "
           "make before merge. ")

RULE = "Check changed behavior against its callers, validation and failure paths. "
RULE_W = RULE + "Check the tests, documentation and API contracts that the change affects. "

POLICY = "Report actionable correctness, security, reliability and performance defects, including supported edge cases."
POLICY_W = POLICY[:-1] + ", and the other review issues named in the instructions."
POLICY_EXCLUDED = "Speculation, style preferences and optional improvements are excluded at every sensitivity. "
POLICY_EXCLUDED_W = ("For a review issue that is not a runtime defect, current-source evidence of the problem replaces the "
                     "trigger and consequence. Speculation, pure formatting preferences and optional improvements are "
                     "excluded at every sensitivity. ")

CONFIRM = "likely and no supplied counterevidence rules it out. "
CONFIRM_W = CONFIRM + (
    "A review issue that is not a runtime defect is confirmed when the supplied current source verifies it and a "
    "careful reviewer would ask the author to fix it before merge: changed behavior that the project tests but the "
    "change leaves untested, a test that cannot detect the failure it targets, documentation or comments that "
    "contradict the changed code, an API or contract inconsistency, an accessibility barrier in changed UI, or a "
    "maintainability problem the change introduces. For these, the trigger is the situation in which the problem "
    "matters and the consequence is its concrete cost. ")

NOMINATE_H = ("Examine each changed hunk and each changed function of the assigned unit in turn, and report every "
              "distinct defect you find there; do not stop after the first defect in a unit, and report distinct "
              "defects on shared lines as separate findings. " + NOMINATE)

CONFIRM_R = CONFIRM + (
    "Keep is the default: when the supplied source makes the defect plausible, confirm it unless the supplied source "
    "refutes its trigger or consequence, for example with a guard, a type, a documented contract or a recovery path "
    "that prevents it. Doubt about likelihood, severity or the author's intent is not a reason to reject. ")

STYLE_S = ("Also report low-severity issues that a careful reviewer would ask the author to fix, including "
           "readability, naming, maintainability, test, documentation and accessibility problems in the changed code. "
           "Do not report pure personal preferences. ")
POLICY_EXCLUDED_S = ("For an issue that is not a runtime defect, current-source evidence of the problem replaces the "
                     "trigger and consequence. Low-severity, style and maintainability issues that a careful reviewer "
                     "would ask the author to fix are in scope. Speculation and pure personal preferences are excluded. ")
CONFIRM_S = CONFIRM + (
    "An issue that is not a runtime defect, including a low-severity style, naming, readability, maintainability, "
    "test, documentation or accessibility problem, is confirmed when the supplied current source verifies it and a "
    "careful reviewer would ask the author to fix it. ")

NOMINATE_FULL = ("A separate assessment stage verifies every finding against the source, so report each defect that a "
                 "careful reviewer would raise when the supplied source makes it likely, even if some caller context "
                 "is unconfirmed. Give the trigger and consequence you expect and select evidence from supplied "
                 "source_id/start_line/end_line ranges. ")
NOMINATE_F = ("Your job is coverage, not proof. List every candidate defect in the assigned units as a short candidate: "
              "unit_key, path, the start_line and end_line of the defective code, a one-sentence claim in content, a "
              "defect_class and your confidence. Include candidates you are unsure of, with low confidence. Report "
              "distinct defects on shared lines as separate candidates. A separate assessment stage proves or rejects "
              "each candidate against the source and writes its trigger, consequence and evidence, so do not write "
              "them. ")
LIGHT_CLASSES = ["logic", "missing-or-null-value", "boundary", "error-handling", "state-or-lifecycle", "concurrency",
                 "contract-or-api", "data-validation", "resource-leak", "security", "performance", "other"]
PLACEHOLDER = "Not stated by discovery. Assessment must establish this from the source."

SPLIT_UNIT_BYTES = 24 * 1024
FILE_CONTEXT_BYTES = 64 * 1024
FILE_CONTEXT = (" file_context holds the full current file of a split unit as supporting source. Report findings only "
                "inside the assigned unit's line range; cite file_context only as supporting evidence.")

LENS_KEY = ":lens"
LENS = (" This is a parallel specialist discovery request, not the general review. Check the assigned units only "
        "for these three kinds of defects: (1) contracts that the change breaks or that changed files disagree on: "
        "signatures, return values, error and status values, configuration keys, schema or API fields, and their "
        "callers and consumers; (2) state and lifecycle: shared or persisted state, caching, ordering, concurrency, "
        "idempotency, cleanup and resource release; (3) failure paths: invalid, empty or boundary inputs, errors that "
        "are swallowed or reported as success, and partial failure. Report at most 4 findings, the most important "
        "first. An empty result is valid. Keep the original scope and evidence requirements.")

TEST_LOOK = (" This is a specialist discovery request for test coverage, not the general review. First list the "
             "behavior that the change adds or changes in the assigned units: new branches and conditions, error and "
             "null paths, limits and clamps, flags and options, and new or changed response fields. Then check the "
             "tests in the assigned units, context_package and supporting source. Report a finding only when such "
             "behavior has no test that exercises it although the project tests comparable behavior or the change "
             "adds tests, or when a changed test cannot fail for the defect it targets, for example because it only "
             "covers the trivial case. Anchor each finding at the lines of the untested behavior in its assigned "
             "unit; anchor it in a test only when the defect is in that test. Do not report runtime defects, style "
             "or documentation in this request. Report at most 4 findings, the most important first. An empty result "
             "is valid. Keep the original scope and evidence requirements.")
TEST_LOOK_ROUNDS = 1

VARIANTS = ("W", "H", "R", "L", "S", "F", "D", "C", "T")
DIFF_TITLE = "\n\nSubsequent Git diff\n\n"


def lens_batches(engine, prepared):
    """One specialist copy of each batch, with its own task and unit keys so its outcome stays separate."""
    import json
    from dataclasses import replace

    from mortis_engine.schemas import Message

    copies = []
    for batch in prepared:
        if batch.error or batch.request is None:
            continue
        key = batch.key + LENS_KEY
        units = [replace(unit, key=unit.key + LENS_KEY) for unit in batch.units]
        payload = json.loads(batch.request.messages[0].content)
        payload["task_key"] = key
        for unit in payload["assigned_units"]:
            unit["key"] += LENS_KEY
        request = batch.request.model_copy(update={
            "messages": [Message(role="user", content=json.dumps(payload, ensure_ascii=False))],
            "output_schema": engine.output_schema(key, units, source_code_policy=batch.source_code_policy),
            "session_id": key, "instructions": batch.request.instructions + LENS})
        copies.append(replace(batch, key=key, units=units, request=request, options={**batch.options, "effort": "low"},
                              affected_sites={k + LENS_KEY: v for k, v in batch.affected_sites.items()}))
    return copies


def test_look(prepared, message_type):
    """Turn each prepared discovery batch into the test look in place: its instructions and one evidence round."""
    import json

    for batch in prepared:
        if batch.error or batch.request is None:
            continue
        payload = json.loads(batch.request.messages[0].content)
        if "remaining_source_rounds" in payload:
            payload["remaining_source_rounds"] = TEST_LOOK_ROUNDS
        batch.request = batch.request.model_copy(update={
            "messages": [message_type(role="user", content=json.dumps(payload, ensure_ascii=False))],
            "instructions": batch.request.instructions + TEST_LOOK})
        # The request keeps its own effort; the batch effort sets the engine's round limit (execution.py).
        batch.options = {**batch.options, "effort": "low"}
    return prepared


def light_schema(task_key, units, **_):
    keys = [unit.key for unit in units]
    finding = {"type": "object", "additionalProperties": False,
               "required": ["unit_key", "path", "start_line", "end_line", "content", "defect_class", "confidence"],
               "properties": {"unit_key": {"type": "string", "enum": keys},
                              "path": {"type": "string", "minLength": 1, "maxLength": 2000},
                              "start_line": {"type": "integer", "minimum": 1},
                              "end_line": {"type": "integer", "minimum": 1},
                              "content": {"type": "string", "minLength": 1, "maxLength": 1000},
                              "defect_class": {"type": "string", "enum": LIGHT_CLASSES},
                              "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}}
    return {"type": "object", "additionalProperties": False, "required": ["task_key", "completed_units", "findings"],
            "properties": {"task_key": {"type": "string", "enum": [task_key]},
                           "completed_units": {"type": "array", "maxItems": 500, "items": {"type": "string", "enum": keys}},
                           "findings": {"type": "array", "maxItems": 500, "items": finding}}}


def light_to_full(data, batch, sources):
    """Give each light candidate the Engine's required discovery fields; the Engine still validates the result."""
    if not isinstance(data, dict) or not isinstance(data.get("findings"), list):
        return data
    units = {unit.key: unit for unit in batch.units}
    findings = []
    for item in data["findings"]:
        if not isinstance(item, dict) or "trigger" in item:
            findings.append(item)
            continue
        unit = units.get(item.get("unit_key"))
        assigned = unit and next((s for s in sources if s["path"] == unit.path and s["revision"] == unit.source_sha
                                  and s["start_line"] == unit.start_line), None)
        findings.append({"unit_key": item.get("unit_key"), "path": item.get("path"), "start_line": item.get("start_line"),
                         "end_line": item.get("end_line"), "content": item.get("content"),
                         "category": item.get("defect_class") or "other", "trigger": PLACEHOLDER,
                         "consequence": PLACEHOLDER,
                         "evidence": [{"source_id": assigned["source_id"], "start_line": item.get("start_line"),
                                       "end_line": item.get("end_line")}] if assigned else []})
    return {**data, "findings": findings}


def add_file_context(engine, prepared, credentials, repo, env, stopped=lambda: False):
    """Add the full current file of each split unit as a supporting source of its request."""
    import json

    from mortis_engine.review import context, planning, source
    from mortis_engine.review import source_lines
    from mortis_engine.schemas import Message

    added = 0
    for batch in prepared:
        if batch.error or batch.request is None or repo is None:
            continue
        files = {}
        for unit in batch.units:
            if unit.caller_only or unit.source_only or unit.affected_triggers or unit.path in files:
                continue
            entry = planning._entry(repo, env, unit.source_sha, unit.path, stopped)
            if not entry or entry["size"] > FILE_CONTEXT_BYTES:
                continue
            text = source.read_pinned_blob(repo, env, entry["blob_sha"], entry["size"], stopped)
            lines = source_lines.split(text)
            if unit.start_line == 1 and unit.end_line >= len(lines):
                continue  # the unit already holds the whole file
            redacted = context.sanitize(text, credentials, stopped)
            if len(source_lines.split(redacted)) != len(lines):
                continue
            files[unit.path] = engine._source(unit.source_sha, unit.path, 1, len(lines), redacted)
        if not files:
            continue
        payload = json.loads(batch.request.messages[0].content)
        payload["file_context"] = [{"path": f["path"], "source_id": f["source_id"], "start_line": 1,
                                    "end_line": f["end_line"], "text": f["text"]} for f in files.values()]
        payload["citation_sources"] = payload.get("citation_sources", []) + [
            {k: v for k, v in f.items() if k != "text"} for f in files.values()]
        batch.sources = batch.sources + list(files.values())
        batch.request = batch.request.model_copy(update={
            "messages": [Message(role="user", content=json.dumps(payload, ensure_ascii=False))],
            "instructions": batch.request.instructions + FILE_CONTEXT})
        added += len(files)
    return added


def merge_lens_outcomes(outcomes):
    """Exact-duplicate-free union of each completed lens unit into its completed base unit."""
    import json

    merged, added = {k: v for k, v in outcomes.items() if not k.endswith(LENS_KEY)}, 0
    for key, value in outcomes.items():
        base = merged.get(key[:-len(LENS_KEY)]) if key.endswith(LENS_KEY) else None
        if not base or value.get("status") != "completed" or base.get("status") != "completed":
            continue
        comments = list(base.get("comments", []))
        seen = {json.dumps(c, sort_keys=True) for c in comments}
        for comment in value.get("comments", []):
            if json.dumps(comment, sort_keys=True) not in seen:
                comments.append(comment)
                added += 1
        merged[key[:-len(LENS_KEY)]] = {**base, "comments": comments}
    return merged, added


def _swap(text, old, new):
    assert text.count(old) == 1, f"prompt text changed in the Engine: {old[:60]!r}"
    return text.replace(old, new)


def apply(variant):
    from mortis_engine.review import assessment, engine, planning, policy

    if "+" in variant:
        for part in variant.split("+"):
            apply(part)
        return
    if variant not in VARIANTS:
        raise SystemExit(f"Unknown prompt variant {variant!r}")
    if variant == "C":  # assessment message layout and provider session only
        import hashlib

        from mortis_engine import workflow

        request = workflow.Session.request

        def cached_request(self, stage, key, *, context, **kwargs):
            value = request(self, stage, key, context=context, **kwargs)
            content = value.messages[0].content
            if stage != "assessment" or DIFF_TITLE not in content:
                return value
            # JSON text has no blank line, so the first diff title ends the candidate context.
            head, _, evidence = content.partition(DIFF_TITLE)
            title, _, candidate = head.partition("\n\n")
            message = value.messages[0].model_copy(update={"content": "\n\n".join(
                [title, "Subsequent Git diff", evidence, "# Candidate and review context", candidate])})
            path = context.get("current_path") or (context.get("finding") or {}).get("path") or key
            session = hashlib.sha256(workflow.encode([self.run_id, stage, "path", path]).encode()).hexdigest()
            return value.model_copy(update={"messages": [message, *value.messages[1:]], "session_id": session})

        workflow.Session.request = cached_request
        return
    if variant == "F":  # light discovery candidates; assessment proves them
        engine.INSTRUCTIONS = _swap(engine.INSTRUCTIONS, NOMINATE_FULL, NOMINATE_F)
        validate = engine.validate_result
        engine.output_schema = light_schema
        engine.validate_result = lambda data, batch, sources, *a, **k: validate(
            light_to_full(data, batch, sources), batch, sources, *a, **k)
        return
    if variant == "D":  # smaller units, one dense unit per batch, full file as supporting source
        plan_review, prepare = planning.plan_review, engine.prepare_batches

        def split_plan(*args, **kwargs):
            kwargs["max_unit_bytes"] = min(kwargs.get("max_unit_bytes", 49152), SPLIT_UNIT_BYTES)
            kwargs["max_batch_bytes"] = kwargs["max_unit_bytes"]
            return plan_review(*args, **kwargs)

        def prepare_with_files(plan, connection, options, credentials, **kwargs):
            prepared = prepare(plan, connection, options, credentials, **kwargs)
            add_file_context(engine, prepared, credentials, kwargs.get("repo"), kwargs.get("env"),
                             kwargs.get("stopped", lambda: False))
            return prepared

        planning.plan_review, engine.prepare_batches = split_plan, prepare_with_files
        return
    if variant == "T":  # the only discovery look is the test look; run with --second-pass=off
        from mortis_engine.schemas import Message

        prepare = engine.prepare_batches
        assert engine.ROUNDS["low"] == TEST_LOOK_ROUNDS, "the Engine round limits changed"
        engine.prepare_batches = lambda *args, **kwargs: test_look(prepare(*args, **kwargs), Message)
        return
    if variant == "R":  # assessment prompt only
        assessment.INSTRUCTIONS = _swap(assessment.INSTRUCTIONS, CONFIRM, CONFIRM_R)
        return
    if variant == "L":  # extra parallel discovery requests, merged before assessment
        prepare, report = engine.prepare_batches, engine._report

        def prepare_with_lenses(*args, **kwargs):
            prepared = prepare(*args, **kwargs)
            return prepared + lens_batches(engine, prepared)

        def report_without_lenses(plan, prepared, outcomes, **kwargs):
            merged, added = merge_lens_outcomes(outcomes)
            status, value, comments = report(plan, [b for b in prepared if not b.key.endswith(LENS_KEY)], merged, **kwargs)
            value["lens"] = {"added_candidates": added, "units": {k: v.get("status") for k, v in outcomes.items()
                                                                  if k.endswith(LENS_KEY)}}
            return status, value, comments

        recover = engine._recovery_batches

        def recover_except_lenses(batch, *args, **kwargs):
            # An output-limit split would resend the full input once per unit; a lens is optional, so drop it.
            return None if batch.key.endswith(LENS_KEY) else recover(batch, *args, **kwargs)

        engine.prepare_batches, engine._report = prepare_with_lenses, report_without_lenses
        engine._recovery_batches = recover_except_lenses
        return
    if variant == "S":  # scope only: style, optional and low-severity issues allowed in both stages
        engine.INSTRUCTIONS = _swap(engine.INSTRUCTIONS, STYLE, STYLE_S)
        assessment.INSTRUCTIONS = _swap(assessment.INSTRUCTIONS, CONFIRM, CONFIRM_S)
        original_s = policy.instructions

        def scope_policy(options, **kwargs):
            value = original_s(options, **kwargs)
            return _swap(value, POLICY_EXCLUDED, POLICY_EXCLUDED_S) if POLICY_EXCLUDED in value else value

        policy.instructions = scope_policy
        return
    if variant == "H":  # discovery prompt only
        engine.INSTRUCTIONS = _swap(engine.INSTRUCTIONS, NOMINATE, NOMINATE_H)
        return
    text = engine.INSTRUCTIONS
    for old, new in ((SCOPE, SCOPE_W), (NOMINATE, NOMINATE_W), (STYLE, STYLE_W)):
        text = _swap(text, old, new)
    engine.INSTRUCTIONS = text
    planning.BUILTIN_RULE = _swap(planning.BUILTIN_RULE, RULE, RULE_W)
    assessment.INSTRUCTIONS = _swap(assessment.INSTRUCTIONS, CONFIRM, CONFIRM_W)

    # Discovery and assessment both read policy.instructions from the module at call time.
    original = policy.instructions

    def wide_policy(options, **kwargs):
        value = original(options, **kwargs)
        if not value:
            return value
        if POLICY in value:
            value = _swap(value, POLICY, POLICY_W)
        if POLICY_EXCLUDED in value:
            value = _swap(value, POLICY_EXCLUDED, POLICY_EXCLUDED_W)
        return value

    policy.instructions = wide_policy
