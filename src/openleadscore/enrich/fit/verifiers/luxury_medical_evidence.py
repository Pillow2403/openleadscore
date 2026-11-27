"""A luxury or medical positioning needs a concrete sign on the page.

Either a found quote names a price of at least `min_price` USD, or the found quotes together show a
medical sign: a medical word, or an insurance word together with an insurance action word. The
medical words are searched in all found quotes joined by a space, so an insurance word in one quote
and an action in another still count.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from pydantic import PositiveInt

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import Page
from openleadscore.enrich.fit.text import found_quotes
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Verifier,
    VerifierParams,
    changed,
    undeclared,
)

if TYPE_CHECKING:
    from openleadscore.scoring.ruleset import FitField


class LuxuryMedicalEvidenceParams(VerifierParams):
    value: str
    set_to: str
    min_price: PositiveInt
    medical_ref: str
    insurance_ref: str
    insurance_action_ref: str

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        return undeclared([self.value, self.set_to], field, fields)


class LuxuryMedicalEvidence(Verifier[LuxuryMedicalEvidenceParams]):
    """Replaces `value` by `set_to` when no found quote shows a price of at least `min_price`
    (USD, inclusive) or a medical sign."""

    name = "luxury_medical_evidence"
    version = 1
    params_model = LuxuryMedicalEvidenceParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        p = self.params
        if claim.value != p.value:
            return None
        quotes = found_quotes(claim.evidence, page.corpus)
        if any(price >= p.min_price for quote in quotes for price in self.tools.prices(quote)):
            return None
        text = " ".join(quotes)
        if self.keyword(p.medical_ref).search(text) or (
            self.keyword(p.insurance_ref).search(text)
            and self.keyword(p.insurance_action_ref).search(text)
        ):
            return None
        return changed(
            claim,
            p.set_to,
            "no_concrete_signal",
            f"{p.value} without a price from {p.min_price} USD or a concrete medical sign",
        )
