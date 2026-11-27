"""Some values (such as a neutral default) need no evidence and no further checks."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from pydantic import Field

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import Page
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Verifier,
    VerifierParams,
    undeclared,
)

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import FitField


class AcceptWithoutEvidenceParams(VerifierParams):
    values: tuple[str, ...] = Field(min_length=1)

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        return undeclared(self.values, field, fields)


class AcceptWithoutEvidence(Verifier[AcceptWithoutEvidenceParams]):
    """Accepts one of `values` given without evidence and skips the remaining verifiers."""

    name = "accept_without_evidence"
    version = 1
    params_model = AcceptWithoutEvidenceParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        if claim.value in self.params.values and not claim.evidence:
            return Step(claim, final=True)
        return None
