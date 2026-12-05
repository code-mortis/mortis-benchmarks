"""Discovery prompt variants for in-memory replay experiments. The Engine files stay unchanged.

A (scope): discovery also reports defects the change activates on unchanged lines, matching the
           attribution rule that assessment already applies ("introduced or activated by the change").
B (bar):   discovery nominates likely defects; the separate assessment stage keeps the full proof bar.
C:         A and B.

Each replacement asserts that the original text exists, so an Engine change cannot turn a variant into a no-op.
The variants patch the mortis-pr-prompt/v2 text; Engine branch feat/discovery-recall (v3) already contains C.
"""

from types import SimpleNamespace

INTRO = "Report only concrete defects introduced by this PR, in the assigned unit's path and line range. "
INTRO_A = ("Report concrete defects introduced or activated by this PR, in the assigned unit's path and line "
           "range. A changed caller, lock, contract or control flow can activate a failure on an unchanged line "
           "of the unit; report it when the change makes it reachable or worse. ")

PROOF = ("Each finding needs a reachable trigger, observable consequence and evidence selected from supplied "
         "source_id/start_line/end_line ranges. Check guards, callers and recovery paths. ")
PROOF_B = ("A separate assessment stage verifies every finding against the source, so report each defect that a "
           "careful reviewer would raise when the supplied source makes it likely, even if some caller context "
           "is unconfirmed. Give the trigger and consequence you expect and select evidence from supplied "
           "source_id/start_line/end_line ranges. ")
SPECULATIVE = "Do not report style preferences, optional improvements or speculative issues. "
SPECULATIVE_B = "Do not report style preferences or optional improvements. "

POLICY_INTRO = "Require a concrete defect introduced by the change, a reachable trigger"
POLICY_INTRO_A = "Require a concrete defect introduced or activated by the change, a reachable trigger"
POLICY_BAR = ("Require a concrete defect {origin}, a reachable trigger and an observable consequence supported by "
              "current code. Check guards, callers and recovery paths. "
              "Speculation, style preferences and optional improvements are excluded at every sensitivity. ")

RULE = "Report only concrete introduced defects with a reachable trigger and observable consequence. "
RULE_A = "Report concrete defects introduced or activated by the change, with a reachable trigger and observable consequence. "
RULE_B = ""


def _swap(text, old, new):
    assert old in text, f"prompt text changed in the Engine: {old[:60]!r}"
    return text.replace(old, new)


def apply(variant):
    from mortis_engine.review import engine, planning, policy

    scope, bar = variant in ("A", "C"), variant in ("B", "C")
    if variant not in ("A", "B", "C"):
        raise SystemExit(f"Unknown prompt variant {variant!r}")
    text = engine.INSTRUCTIONS
    text = _swap(text, INTRO, INTRO_A) if scope else text
    if bar:
        text = _swap(_swap(text, PROOF, PROOF_B), SPECULATIVE, SPECULATIVE_B)
    engine.INSTRUCTIONS = text

    # Discovery reads the policy through engine.policy; assessment keeps the unchanged module.
    original = policy.instructions

    def discovery_policy(options):
        value = original(options)
        if not value:
            return value
        if scope:
            value = _swap(value, POLICY_INTRO, POLICY_INTRO_A)
        if bar:
            origin = "introduced or activated by the change" if scope else "introduced by the change"
            value = _swap(value, POLICY_BAR.format(origin=origin),
                          "Report likely defects; the assessment stage applies the evidence requirements. ")
            value = _swap(value, "All evidence requirements and security restrictions remain mandatory.",
                          "Security restrictions remain mandatory.")
        return value

    engine.policy = SimpleNamespace(instructions=discovery_policy, POLICIES=policy.POLICIES)
    rule = planning.BUILTIN_RULE
    planning.BUILTIN_RULE = _swap(rule, RULE, RULE_B if bar else RULE_A)
