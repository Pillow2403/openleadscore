"""Label assignment: rules evaluated top to bottom, first match wins."""

from collections.abc import Sequence

from openleadscore.scoring.conditions import ConditionContext, holds
from openleadscore.scoring.ruleset import LabelRule


def assign_label(labels: Sequence[LabelRule], ctx: ConditionContext) -> str:
    """Ruleset validation guarantees the last rule is `always`, so a label is always found."""
    return next(rule.label for rule in labels if holds(rule.when, ctx))
