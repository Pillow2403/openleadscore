"""All verifiers by name. A ruleset refers to verifiers only through this registry."""

from typing import Any

from openleadscore.enrich.fit.verifiers.accept_without_evidence import AcceptWithoutEvidence
from openleadscore.enrich.fit.verifiers.base import SHARED_VERSION, Tools, Verifier, VerifierParams
from openleadscore.enrich.fit.verifiers.brand_sold import BrandSold
from openleadscore.enrich.fit.verifiers.default_when_known import DefaultWhenKnown
from openleadscore.enrich.fit.verifiers.luxury_medical_evidence import LuxuryMedicalEvidence
from openleadscore.enrich.fit.verifiers.min_confidence import MinConfidence
from openleadscore.enrich.fit.verifiers.other_neutral import OtherNeutral
from openleadscore.enrich.fit.verifiers.quote_in_page import QuoteInPage
from openleadscore.enrich.fit.verifiers.reject_seasonal_sale import RejectSeasonalSale
from openleadscore.enrich.fit.verifiers.require_evidence import RequireEvidence
from openleadscore.enrich.fit.verifiers.sales_pages_only import SalesPagesOnly

VERIFIERS: dict[str, type[Verifier[Any]]] = {
    cls.name: cls
    for cls in (
        AcceptWithoutEvidence,
        BrandSold,
        DefaultWhenKnown,
        LuxuryMedicalEvidence,
        MinConfidence,
        OtherNeutral,
        QuoteInPage,
        RejectSeasonalSale,
        RequireEvidence,
        SalesPagesOnly,
    )
}


def build_verifier(name: str, params: VerifierParams, tools: Tools) -> Verifier[Any]:
    return VERIFIERS[name](params, tools)


def code_versions() -> dict[str, int]:
    """Version of every verifier and of the shared checking code (an input of `fit_version`)."""
    return {"shared": SHARED_VERSION} | {
        name: cls.version for name, cls in sorted(VERIFIERS.items())
    }


__all__ = ["VERIFIERS", "VerifierParams", "build_verifier", "code_versions"]
