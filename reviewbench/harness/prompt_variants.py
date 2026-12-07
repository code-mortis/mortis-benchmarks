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
L (lenses): each discovery batch gets one parallel specialist request with three narrow lenses (broken or
           inconsistent contracts, state and lifecycle, failure paths), one evidence round and at most 4 findings.
           Its new candidates join the batch's units before assessment. Runs at the same time as discovery.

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

LENS_KEY = ":lens"
LENS = (" This is a parallel specialist discovery request, not the general review. Check the assigned units only "
        "for these three kinds of defects: (1) contracts that the change breaks or that changed files disagree on: "
        "signatures, return values, error and status values, configuration keys, schema or API fields, and their "
        "callers and consumers; (2) state and lifecycle: shared or persisted state, caching, ordering, concurrency, "
        "idempotency, cleanup and resource release; (3) failure paths: invalid, empty or boundary inputs, errors that "
        "are swallowed or reported as success, and partial failure. Report at most 4 findings, the most important "
        "first. An empty result is valid. Keep the original scope and evidence requirements.")

VARIANTS = ("W", "H", "R", "L")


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

    if variant not in VARIANTS:
        raise SystemExit(f"Unknown prompt variant {variant!r}")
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
