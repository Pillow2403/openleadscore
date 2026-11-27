"""An answer the LLM is not confident about counts as unknown."""

from collections.abc import Mapping

from pydantic import Field

from openleadscore.core import FitValue
from openleadscore.enrich.fit.answers import UNKNOWN, Page
from openleadscore.enrich.fit.verifiers.base import Claim, Step, Verifier, VerifierParams, rejected


class MinConfidenceParams(VerifierParams):
    min: float = Field(ge=0, le=1, description="Lowest confidence that still counts.")


class MinConfidence(Verifier[MinConfidenceParams]):
    """Rejects a known value whose confidence is below `min` or outside 0 to 1."""

    name = "min_confidence"
    version = 1
    params_model = MinConfidenceParams

    def check(self, claim: Claim, page: Page, known: Mapping[str, FitValue]) -> Step | None:
        confidence, minimum = claim.confidence, self.params.min
        if claim.value == UNKNOWN or (0 <= confidence <= 1 and confidence >= minimum):
            return None
        return rejected(claim, "low_confidence", f"confidence {confidence} below {minimum}")
