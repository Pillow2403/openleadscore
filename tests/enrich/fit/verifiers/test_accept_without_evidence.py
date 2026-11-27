from fit_support import claim, run, verifier


def test_listed_value_without_evidence_is_final() -> None:
    step = run(
        verifier("accept_without_evidence", values=["neutral"]), claim("neutral", confidence=0.1)
    )
    assert step is not None
    assert (step.claim.value, step.final, step.reason) == ("neutral", True, None)


def test_listed_value_with_evidence_goes_on() -> None:
    assert (
        run(verifier("accept_without_evidence", values=["neutral"]), claim("neutral", "q")) is None
    )


def test_other_values_go_on() -> None:
    assert (
        run(verifier("accept_without_evidence", values=["neutral"]), claim("luxury_medical"))
        is None
    )
