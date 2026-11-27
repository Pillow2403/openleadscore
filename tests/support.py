"""Shared builders for tests. All data is fictional."""

import copy
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml

from openleadscore.core import Event, FitResult, FitStatus, FitValue, LeadScoringInput
from openleadscore.normalize import domains
from openleadscore.readiness import checks
from openleadscore.scoring import Ruleset, load_ruleset

REPO = Path(__file__).resolve().parents[1]
WIG_PATH = REPO / "rulesets" / "examples" / "wig_wholesale" / "ruleset.yaml"
DISCOVERY_PATH = REPO / "rulesets" / "examples" / "wig_wholesale_discovery" / "ruleset.yaml"
SCHEMA_PATH = REPO / "rulesets" / "schema.json"
AS_OF = datetime(2030, 1, 15, 12, 0, tzinfo=UTC)
LEAD_ID = "lead-0001"


@cache
def wig() -> Ruleset:
    return load_ruleset(WIG_PATH)


@cache
def wig_discovery() -> Ruleset:
    return load_ruleset(DISCOVERY_PATH)


@cache
def _wig_data() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(WIG_PATH.read_text(encoding="utf-8"))
    return data


def wig_data() -> dict[str, Any]:
    """A fresh, mutable copy of the wig ruleset as plain data."""
    return copy.deepcopy(_wig_data())


FREE_PROVIDER = "freemail.example"
"""A fictional free email provider, so tests need no address at a real one (gmail.com)."""

RIVAL_DOMAIN = "rival-wigs.example"
"""A fictional competitor, added to wig_wholesale's competitor domains by `wig_with_rival`."""


@pytest.fixture
def freemail(monkeypatch: pytest.MonkeyPatch) -> str:
    """`FREE_PROVIDER` counts as a free email provider, like gmail.com, during the test."""
    free = domains.FREE_EMAIL_DOMAINS | {FREE_PROVIDER}
    monkeypatch.setattr(domains, "FREE_EMAIL_DOMAINS", free)
    monkeypatch.setattr(checks, "FREE_EMAIL_DOMAINS", free)
    return FREE_PROVIDER


def rival_exclusions() -> list[dict[str, Any]]:
    """wig_wholesale's domain exclusions with `RIVAL_DOMAIN` among the competitors."""
    exclusions: list[dict[str, Any]] = wig_data()["domain_exclusions"]
    competitor = next(rule for rule in exclusions if rule["reason"] == "competitor")
    competitor["domains"].append(RIVAL_DOMAIN)
    return exclusions


@cache
def wig_with_rival() -> Ruleset:
    data = wig_data()
    data["domain_exclusions"] = rival_exclusions()
    return Ruleset.model_validate(data)


def wig_with_rating() -> Ruleset:
    data = wig_data()
    data["fit_fields"]["google_rating"]["enabled"] = True
    next(rule for rule in data["fit_rules"] if rule["id"] == "F-RATING")["enabled"] = True
    return Ruleset.model_validate(data)


def ok(field: str, value: FitValue) -> FitResult:
    return FitResult(field=field, status=FitStatus.OK, value=value)


def unknown(field: str, status: FitStatus = FitStatus.UNKNOWN) -> FitResult:
    return FitResult(field=field, status=status)


def event(event_type: str, days_ago: float | None, lead_id: str = LEAD_ID) -> Event:
    occurred = None if days_ago is None else AS_OF - timedelta(days=days_ago)
    return Event(lead_id=lead_id, type=event_type, occurred_at=occurred)


def lead(
    *fit: FitResult, events: tuple[Event, ...] = (), exclusion_reason: str | None = None
) -> LeadScoringInput:
    return LeadScoringInput(
        lead_id=LEAD_ID, fit=fit, events=events, exclusion_reason=exclusion_reason
    )
