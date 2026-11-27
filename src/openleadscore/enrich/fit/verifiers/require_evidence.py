"""A known value needs at least one piece of evidence."""

from collections.abc import Mapping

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


class RequireEvidenceParams(VerifierParams):
    pass


class RequireEvidence(Verifier[RequireEvidenceParams]):
    """Rejects a known value without evidence; otherwise records the first evidence URL.

    The quote is not checked against the page here (that is `quote_in_page`).
    """

    name = "require_evidence"
    version = 1
    params_model = RequireEvidenceParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        if claim.value == UNKNOWN:
            return None
        if not claim.evidence:
            return rejected(claim, "no_evidence", f"{claim.value} without evidence")
        return updated(claim, url=claim.evidence[0].url)
