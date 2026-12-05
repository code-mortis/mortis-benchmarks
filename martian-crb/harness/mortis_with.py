"""Run the unmodified Mortis CLI with experiment settings applied in memory.

Run with the Engine checkout's Python.
- CRB_REVIEW_OVERRIDES: JSON object of review settings without a CLI flag, for example
  {"review_sensitivity": "broad"}. The Engine validates them like `--second-pass`, and the report records them.
- CRB_PROMPT_VARIANT: a discovery prompt variant from prompt_variants.py (A, B or C).
- CRB_ASSESSMENT_VARIANT: an assessment prompt variant from assessment_variants.py (L).
"""

import json
import os
import sys

from mortis_engine import cli
from mortis_engine.cli import review

if overrides := os.environ.pop("CRB_REVIEW_OVERRIDES", None):
    extra = json.loads(overrides)
    flag_overrides = review.limit_overrides
    review.limit_overrides = lambda args: {**flag_overrides(args), **extra}
if variant := os.environ.pop("CRB_PROMPT_VARIANT", None):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import prompt_variants

    prompt_variants.apply(variant)
if variant := os.environ.pop("CRB_ASSESSMENT_VARIANT", None):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import assessment_variants

    assessment_variants.apply(variant)
sys.exit(cli.main())
