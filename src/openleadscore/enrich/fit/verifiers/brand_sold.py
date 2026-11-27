"""A brand counts only when the shop sells its wigs or toppers.

A quote does not show a sale when it only mentions the brand's training or certification (unless it
also uses a selling word), or only its care products and accessories (unless it also names a wig
product; the phrase "wig care" does not count as naming one).
"""

from collections.abc import Mapping

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import UNKNOWN, Page
from openleadscore.enrich.fit.text import normalize
from openleadscore.enrich.fit.verifiers.base import (
    Claim,
    Step,
    Verifier,
    VerifierParams,
    rejected,
    updated,
)


class BrandSoldParams(VerifierParams):
    training_ref: str
    seller_ref: str
    care_ref: str
    wig_ref: str
    wig_care_ref: str


class BrandSold(Verifier[BrandSoldParams]):
    """Rejects a value when every quote is only about training, care products or accessories;
    otherwise drops those quotes and keeps the rest."""

    name = "brand_sold"
    version = 1
    params_model = BrandSoldParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        if claim.value == UNKNOWN:
            return None
        not_sold = [self.not_sold(item.quote) for item in claim.evidence]
        if claim.evidence and all(not_sold):
            return rejected(
                claim, "not_sold", "evidence only about care products, accessories or training"
            )
        kept = tuple(item for item, drop in zip(claim.evidence, not_sold, strict=True) if not drop)
        return updated(claim, evidence=kept)

    def not_sold(self, quote: str) -> bool:
        p = self.params
        text = normalize(quote)
        if self.keyword(p.training_ref).search(text) and not self.keyword(p.seller_ref).search(
            text
        ):
            return True
        wig_words = self.keyword(p.wig_care_ref).sub("", text)
        return bool(
            self.keyword(p.care_ref).search(text) and not self.keyword(p.wig_ref).search(wig_words)
        )
