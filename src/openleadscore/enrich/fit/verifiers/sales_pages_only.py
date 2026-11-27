"""Evidence must come from pages that can show a product is sold, not from blog or news pages."""

from collections.abc import Mapping

from pydantic import Field

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import UNKNOWN, Page
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Verifier,
    VerifierParams,
    rejected,
    updated,
)


class SalesPagesOnlyParams(VerifierParams):
    exclude_url_parts: tuple[str, ...] = Field(
        min_length=1,
        description="Evidence from a URL containing any of these (lower case) is dropped.",
    )


class SalesPagesOnly(Verifier[SalesPagesOnlyParams]):
    """Drops evidence from excluded URLs; rejects the value when no evidence is left."""

    name = "sales_pages_only"
    version = 1
    params_model = SalesPagesOnlyParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        if claim.value == UNKNOWN:
            return None
        parts = self.params.exclude_url_parts
        kept = tuple(e for e in claim.evidence if not any(p in e.url.lower() for p in parts))
        if not kept:
            return rejected(claim, "non_sales_page", "no evidence from a sales page")
        return updated(claim, evidence=kept)
