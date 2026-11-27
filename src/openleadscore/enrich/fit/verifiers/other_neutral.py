"""A field takes a fixed value when another field has a given value (e.g. `other` => neutral)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import UNKNOWN, Page
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Verifier,
    VerifierParams,
    changed,
    earlier_enum,
    undeclared,
)

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import FitField


class OtherNeutralParams(VerifierParams):
    field: str
    equals: str
    set_to: str

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        return earlier_enum(self.field, field, fields) or (
            undeclared([self.equals], self.field, fields) + undeclared([self.set_to], field, fields)
        )


class OtherNeutral(Verifier[OtherNeutralParams]):
    """Replaces any known value other than `set_to` by `set_to` when the verified value of
    `field` (checked earlier) equals `equals`."""

    name = "other_neutral"
    version = 1
    params_model = OtherNeutralParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        p = self.params
        if known.get(p.field) != p.equals or claim.value in (p.set_to, UNKNOWN):
            return None
        return changed(
            claim, p.set_to, "other_neutral", f"{claim.value} when {p.field} is {p.equals}"
        )
