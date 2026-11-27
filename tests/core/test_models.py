from datetime import datetime

import pytest
from pydantic import ValidationError

from openleadscore.core import Event, FitResult, FitStatus, LeadScoringInput, Votes
from support import LEAD_ID, event, ok


def test_ok_requires_a_value() -> None:
    with pytest.raises(ValidationError, match="requires a value"):
        FitResult(field="segment", status=FitStatus.OK)


@pytest.mark.parametrize("status", [FitStatus.UNKNOWN, FitStatus.REJECTED, FitStatus.ERROR])
def test_non_ok_status_carries_no_value(status: FitStatus) -> None:
    with pytest.raises(ValidationError, match="has no value"):
        FitResult(field="segment", status=status, value="neutral")


def test_multi_values_must_be_unique() -> None:
    with pytest.raises(ValidationError, match="unique"):
        ok("competitor_brands", ("Aderans", "Aderans"))


def test_value_kinds_are_preserved() -> None:
    assert ok("segment", "neutral").value == "neutral"
    assert ok("google_rating", 4.7).value == 4.7
    assert ok("competitor_brands", ("Aderans",)).value == ("Aderans",)


def test_models_are_immutable() -> None:
    result = ok("segment", "neutral")
    with pytest.raises(ValidationError):
        result.value = "luxury_medical"


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        FitResult.model_validate({"field": "segment", "status": "unknown", "quote": "x"})


def test_event_dates_must_be_timezone_aware() -> None:
    with pytest.raises(ValidationError):
        Event(lead_id=LEAD_ID, type="email_open", occurred_at=datetime(2030, 1, 1))


def test_lead_rejects_a_fit_field_given_twice() -> None:
    with pytest.raises(ValidationError, match="only once"):
        LeadScoringInput(lead_id=LEAD_ID, fit=(ok("segment", "neutral"), ok("segment", "neutral")))


def test_lead_rejects_events_of_another_lead() -> None:
    with pytest.raises(ValidationError, match="belong"):
        LeadScoringInput(lead_id=LEAD_ID, events=(event("email_open", 1, lead_id="lead-0002"),))


def test_votes_cannot_exceed_runs() -> None:
    assert Votes(agree=3, runs=3).agree == 3
    with pytest.raises(ValidationError, match="agree must not exceed runs"):
        Votes(agree=4, runs=3)
