"""A field with no answer takes a default value when another field is known.

Example: a readable website whose business type is known but shows no positioning sign is
`neutral`, not `unknown`. Applied to each run and again after the vote.
"""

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
    is_known,
    undeclared,
)

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import FitField


class DefaultWhenKnownParams(VerifierParams):
    field: str
    set_to: str

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        return earlier_enum(self.field, field, fields) or undeclared([self.set_to], field, fields)


class DefaultWhenKnown(Verifier[DefaultWhenKnownParams]):
    """Replaces `unknown` by `set_to` when `field` (checked or voted earlier) is known."""

    name = "default_when_known"
    version = 1
    params_model = DefaultWhenKnownParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        p = self.params
        if claim.value != UNKNOWN or not is_known(known.get(p.field)):
            return None
        return changed(claim, p.set_to, "no_signal", f"no answer while {p.field} is known")

    def after_vote(self, value: FitValue, voted: Mapping[str, FitValue]) -> FitValue | None:
        if value == UNKNOWN and is_known(voted.get(self.params.field)):
            return self.params.set_to
        return None
