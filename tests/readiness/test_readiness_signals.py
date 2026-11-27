"""Readiness signals: pure code over the facts of a lead (ADR-0016)."""

import pytest
from pydantic import ValidationError

from openleadscore.core import Contact, ReadinessFacts
from openleadscore.readiness.signals import SIGNALS, MinCount, NoParams
from support import freemail  # noqa: F401  (fixture: freemail.example is a free provider)

NONE = NoParams()
EMAIL = Contact(value="hello@wig-studio.example", source="osm")
PHONE = Contact(value="+1 401 555 0100", source="https://wig-studio.example/contact")


def check(name: str, facts: ReadinessFacts, **params: object) -> str | None:
    kind = SIGNALS[name]
    return kind.check(facts, kind.params.model_validate(params))


def test_the_registry() -> None:
    assert set(SIGNALS) == {"has_online_store", "has_email", "has_phone", "location_count_gte"}


def test_has_online_store() -> None:
    shop = ReadinessFacts(shop_pages=("https://wig-studio.example/shop", "https://x.example/store"))
    assert check("has_online_store", shop) == "https://wig-studio.example/shop"
    assert check("has_online_store", ReadinessFacts()) is None


def test_has_email_counts_free_providers_too(freemail: str) -> None:  # noqa: F811
    assert check("has_email", ReadinessFacts(emails=(EMAIL,))) == "hello@wig-studio.example (osm)"
    free = Contact(value=f"wigstudio@{freemail}", source="https://wig-studio.example/")
    assert check("has_email", ReadinessFacts(emails=(free,))) is not None
    assert check("has_email", ReadinessFacts(phones=(PHONE,))) is None


def test_has_phone() -> None:
    assert check("has_phone", ReadinessFacts(phones=(PHONE,))) == (
        "+1 401 555 0100 (https://wig-studio.example/contact)"
    )
    assert check("has_phone", ReadinessFacts(emails=(EMAIL,))) is None


@pytest.mark.parametrize(("count", "held"), [(0, False), (1, False), (2, True), (5, True)])
def test_location_count_gte(count: int, held: bool) -> None:
    result = check("location_count_gte", ReadinessFacts(location_count=count), min=2)
    assert (result is not None) is held
    if held:
        assert result == f"{count} places"


@pytest.mark.parametrize("params", [{}, {"min": 0}, {"min": 2, "max": 3}])
def test_location_count_needs_a_minimum_of_at_least_one(params: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MinCount.model_validate(params)


def test_signals_without_parameters_refuse_any() -> None:
    with pytest.raises(ValidationError):
        NoParams.model_validate({"min": 1})
    assert NoParams() == NONE
