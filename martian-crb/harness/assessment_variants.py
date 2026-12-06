"""Assessment prompt variants for in-memory replay experiments. The Engine files stay unchanged.

L (looser): confirm a defect that the supplied source makes likely under normal operation when no supplied
            counterevidence rules it out. Concurrent access to shared mutable state needs no demonstrated
            interleaving. Missing context that could only confirm, not rebut, a defect no longer forces uncertain.
            Speculative future changes, preference-only refactoring and disproven claims stay rejected.

I (importance): on top of Engine 7e701d2 (which contains L), also reject defects a maintainer would not act on
            before merge, such as defensive checks without a demonstrated failing input.
D (refute): on top of Engine 7e701d2, a confirmed assessment gets a second, independent assessment that tries to
            refute it; the finding is published only if the second assessment also confirms it.

Each replacement asserts that the original text exists, so an Engine change cannot turn a variant into a no-op.
The variant patches the Engine text before 7e701d2; Engine 7e701d2 already contains L.
"""

CONFIRM = ("Confirmed requires a concrete current cause, reachable triggering condition, observable consequence, "
           "and verbatim current-source evidence establishing the mismatch. ")
CONFIRM_L = ("Confirmed requires a concrete current cause, a triggering condition that normal operation can produce "
             "(concurrent requests or workers, configured settings, supported clients and ordinary inputs), an "
             "observable consequence, and verbatim current-source evidence of the mismatch. Unsynchronized access to "
             "shared mutable state from concurrent requests or workers is a reachable trigger; a specific "
             "interleaving does not need to be demonstrated. Confirm when the supplied source makes the defect "
             "likely and no supplied counterevidence rules it out. ")
MISSING = "Missing necessary context means uncertain. "
MISSING_L = ("Missing context that could rebut the defect means uncertain; missing context that only fails to "
             "further confirm a likely defect does not. ")

POLICY_BAR = "a reachable trigger and an observable consequence supported by current code. "
POLICY_BAR_L = "a trigger that normal operation can produce and an observable consequence supported by current code. "


def _swap(text, old, new):
    assert old in text, f"assessment text changed in the Engine: {old[:60]!r}"
    return text.replace(old, new)


IMPORTANCE = (
    "Also reject a correct claim that a maintainer would not act on before merge: a missing defensive check "
    "(null check, timeout, size limit, error handling or input validation) without a supplied caller or input "
    "that reaches the failure, a design or consistency preference, or minor hardening. Say so in explanation. "
)
REFUTE = (
    "\n\nA previous assessment confirmed this proposal. Independently try to refute it: look for supplied guards, "
    "callers, types, documented semantics and recovery paths that prevent the failure, and for a trigger that "
    "current callers cannot produce. Confirm only if the failure survives this check; otherwise reject or remain "
    "uncertain with the counterevidence."
)


def apply(variant):
    from mortis_engine.review import assessment, policy, workflows

    if variant == "I":
        anchor = "Reject speculative future changes, preference-only refactoring "
        assessment.INSTRUCTIONS = _swap(assessment.INSTRUCTIONS, anchor, IMPORTANCE + anchor)
        return
    if variant == "D":
        ask = workflows._ask

        async def second_opinion(session, stage, key, context, instructions, schema, validator, options):
            result = await ask(session, stage, key, context, instructions, schema, validator, options)
            if stage != "assessment" or result.get("verdict") != "confirmed" or result.get("required_paths") \
                    or result.get("required_base_paths"):
                return result
            return await ask(session, stage, f"{key}:refute", context, instructions + REFUTE, schema, validator, options)

        workflows._ask = second_opinion
        return
    if variant != "L":
        raise SystemExit(f"Unknown assessment variant {variant!r}")
    assessment.INSTRUCTIONS = _swap(_swap(assessment.INSTRUCTIONS, CONFIRM, CONFIRM_L), MISSING, MISSING_L)

    original = policy.instructions

    def instructions(options, *, discovery=False):
        value = original(options, discovery=discovery)
        # Discovery text has no evidence bar; only the assessment policy changes.
        return value if discovery or not value else _swap(value, POLICY_BAR, POLICY_BAR_L)

    # workflows.py reads policy.instructions at call time, so patching the module attribute reaches assessment.
    policy.instructions = instructions
