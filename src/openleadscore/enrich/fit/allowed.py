"""Is an answered value one the ruleset declares for its field?"""

from openleadscore.enrich.fit.answers import UNKNOWN
from openleadscore.scoring.ruleset import FitField


def allowed_value(spec: FitField, value: str) -> bool:
    """An enum answer: a declared value, or `unknown`."""
    return value == UNKNOWN or value in (spec.values or ())


def allowed_item(spec: FitField, value: str) -> bool:
    """One value of a multi_enum answer: a declared value (`unknown` is not one)."""
    return value in (spec.values or ())
