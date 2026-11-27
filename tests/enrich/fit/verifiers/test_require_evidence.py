from fit_support import SHOP, claim, run, verifier


def test_evidence_present_records_the_first_url() -> None:
    step = run(verifier("require_evidence"), claim("salon", "We cut hair.", path="/about"))
    assert step is not None
    assert (step.claim.value, step.claim.url, step.reason) == ("salon", SHOP + "/about", None)


def test_no_evidence_becomes_unknown() -> None:
    step = run(verifier("require_evidence"), claim("salon"))
    assert step is not None
    assert (step.claim.value, step.reason) == ("unknown", "no_evidence")


def test_the_quote_is_not_checked_against_the_page() -> None:
    step = run(verifier("require_evidence"), claim("salon", "Not on the page"), on=None)
    assert step is not None and step.claim.value == "salon"


def test_unknown_needs_no_evidence() -> None:
    assert run(verifier("require_evidence"), claim("unknown")) is None
