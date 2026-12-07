"""Review prompt variants for in-memory experiments on the released package. The Engine files stay unchanged.

W (wide): discovery also nominates the non-runtime issues that the ReviewBench golden set holds and the
          mortis-pr-prompt/v3 scope leaves out (API and contract consistency, tests, documentation, accessibility,
          maintainability), and reports each distinct issue on shared lines separately. Assessment confirms such
          an issue when current source verifies it, instead of requiring a runtime trigger. Speculation, pure
          formatting preferences and optional improvements stay excluded.

H (hunks): discovery examines each changed hunk and changed function in turn and reports every distinct defect,
           instead of stopping after the first defect in a unit. Scope, policy and assessment stay unchanged.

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

VARIANTS = ("W", "H")


def _swap(text, old, new):
    assert text.count(old) == 1, f"prompt text changed in the Engine: {old[:60]!r}"
    return text.replace(old, new)


def apply(variant):
    from mortis_engine.review import assessment, engine, planning, policy

    if variant not in VARIANTS:
        raise SystemExit(f"Unknown prompt variant {variant!r}")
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
