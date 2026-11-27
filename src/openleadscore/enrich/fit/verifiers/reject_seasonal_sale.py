"""A one-off sale or promotion is not a budget positioning."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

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


class RejectSeasonalSaleParams(VerifierParams):
    value: str
    set_to: str
    sale_ref: str
    budget_ref: str

    def spec_problems(self, field: str, fields: Mapping[str, FitField]) -> list[str]:
        return undeclared([self.value, self.set_to], field, fields)


class RejectSeasonalSale(Verifier[RejectSeasonalSaleParams]):
    """Replaces `value` by `set_to` when every found quote mentions a sale and none uses a
    budget word. Without any found quote the value is kept."""

    name = "reject_seasonal_sale"
    version = 1
    params_model = RejectSeasonalSaleParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        p = self.params
        if claim.value != p.value:
            return None
        quotes = found_quotes(claim.evidence, page.corpus)
        sale, budget = self.keyword(p.sale_ref), self.keyword(p.budget_ref)
        if quotes and all(sale.search(q) and not budget.search(q) for q in quotes):
            return changed(claim, p.set_to, "sale_only", f"{p.value} based only on a sale")
        return None
