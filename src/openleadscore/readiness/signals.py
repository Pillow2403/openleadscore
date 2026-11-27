"""Every readiness signal by name. A ruleset refers to signals only through this registry.

A signal is pure code over `ReadinessFacts`: no LLM, no I/O. It returns the evidence that it
holds (shown in the score breakdown), or None.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from openleadscore.core.models import Contact, ReadinessFacts
from openleadscore.readiness.checks import clean_email, sells_online


class _Params(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NoParams(_Params):
    """The signal takes no parameters."""


class MinCount(_Params):
    min: int = Field(ge=1)


@dataclass(frozen=True, slots=True)
class SignalType:
    params: type[_Params]
    check: Callable[[ReadinessFacts, Any], str | None]


def _contact(found: tuple[Contact, ...]) -> str | None:
    return f"{found[0].value} ({found[0].source})" if found else None


def has_online_store(facts: ReadinessFacts, params: NoParams) -> str | None:
    """Holds when the home page links to a page for sale on the business's own website (R-14):
    of the links the related-page picker classifies as kind "shop", the first that `sells_online`
    (a whole store path segment such as /shop, /products or /cart, a platform's product path, or
    a shop subdomain; never "shop" inside another word such as /barber-shop). The picker itself
    is unchanged. Evidence: that URL."""
    return next((url for url in facts.shop_pages if sells_online(url, facts.site_domains)), None)


def has_email(facts: ReadinessFacts, params: NoParams) -> str | None:
    """Holds when an email address is known: an OpenStreetMap `email` or `contact:email` tag, or
    a mailto: link or an email address on a downloaded page. Free email providers count: this is
    a way to reach the company, not its website. Placeholder, tracking and malformed addresses do
    not count, and a phone number glued before an address is cut off (R-14, `clean_email`)."""
    for found in facts.emails:
        if (address := clean_email(found.value)) is not None:
            return f"{address} ({found.source})"
    return None


def has_phone(facts: ReadinessFacts, params: NoParams) -> str | None:
    """Holds when a phone number is known: an OpenStreetMap `phone` or `contact:phone` tag, or a
    tel: link on a downloaded page."""
    return _contact(facts.phones)


def location_count_gte(facts: ReadinessFacts, params: MinCount) -> str | None:
    """Holds when discovery found at least `min` places with this domain."""
    n = facts.location_count
    return f"{n} places" if n >= params.min else None


SIGNALS: dict[str, SignalType] = {
    "has_online_store": SignalType(NoParams, has_online_store),
    "has_email": SignalType(NoParams, has_email),
    "has_phone": SignalType(NoParams, has_phone),
    "location_count_gte": SignalType(MinCount, location_count_gte),
}
