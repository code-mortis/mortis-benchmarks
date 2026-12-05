"""Assessment prompt variants for in-memory replay experiments. The Engine files stay unchanged.

L (looser): confirm a defect that the supplied source makes likely under normal operation when no supplied
            counterevidence rules it out. Concurrent access to shared mutable state needs no demonstrated
            interleaving. Missing context that could only confirm, not rebut, a defect no longer forces uncertain.
            Speculative future changes, preference-only refactoring and disproven claims stay rejected.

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


def apply(variant):
    from mortis_engine.review import assessment, policy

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
