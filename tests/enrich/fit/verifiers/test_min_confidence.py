import pytest

from fit_support import claim, outcome, run, verifier


@pytest.mark.parametrize(("confidence", "value"), [(0.6, "salon"), (0.95, "salon"), (1.0, "salon")])
def test_confident_answers_pass(confidence: float, value: str) -> None:
    assert (
        outcome(verifier("min_confidence", min=0.6), claim("salon", confidence=confidence)) == value
    )


@pytest.mark.parametrize("confidence", [0.59, 0.0, -0.1, 1.2, float("nan")])
def test_low_or_invalid_confidence_becomes_unknown(confidence: float) -> None:
    step = run(verifier("min_confidence", min=0.6), claim("salon", confidence=confidence))
    assert step is not None
    assert (step.claim.value, step.reason) == ("unknown", "low_confidence")


def test_unknown_answers_are_left_alone() -> None:
    assert run(verifier("min_confidence", min=0.6), claim("unknown", confidence=0.1)) is None
