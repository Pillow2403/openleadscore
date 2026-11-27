"""Domain models used by scoring.

All models are immutable Pydantic models. Only the fields needed by the pure scoring layer exist
for now; the rest of the data model (ARCHITECTURE section 5) is added with the stages that use it.
"""

from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

FitValue = str | float | tuple[str, ...]
"""A verified fit value: enum value (str), number (float) or multi_enum values (tuple)."""

EvidenceKind = Literal["text", "link", "image"]
"""Where confirmed evidence was found: page text, a link, or an image (alt, title or file name)."""


class FrozenModel(BaseModel):
    """Base for immutable models that reject unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class FitStatus(StrEnum):
    """Outcome of fit extraction for one field."""

    OK = "ok"
    UNKNOWN = "unknown"
    REJECTED = "rejected"
    ERROR = "error"


class Votes(FrozenModel):
    """How many of the LLM runs agreed with the final value."""

    agree: int = Field(ge=0)
    runs: int = Field(ge=1)

    @model_validator(mode="after")
    def _agree_within_runs(self) -> Self:
        if self.agree > self.runs:
            raise ValueError("agree must not exceed runs")
        return self


class FitResult(FrozenModel):
    """The fit value of one ruleset field for one company.

    Only `status == ok` carries a value. Every other status means the value is unknown to scoring.
    `evidence_urls` maps each value to the page of its evidence; `evidence_kinds` says, for values
    whose evidence was checked against the page, whether it was found in the text, a link or an
    image. `details` holds an extra answer for a value, such as the name of the association.
    `votes` is set when the value came from several LLM runs.
    """

    field: str = Field(min_length=1)
    status: FitStatus
    value: FitValue | None = None
    evidence_urls: dict[str, str] = Field(default_factory=dict)
    evidence_kinds: dict[str, EvidenceKind] = Field(default_factory=dict)
    details: dict[str, str] = Field(default_factory=dict)
    votes: Votes | None = None

    @model_validator(mode="after")
    def _value_matches_status(self) -> Self:
        if self.status is FitStatus.OK and self.value is None:
            raise ValueError(f"fit field {self.field!r}: status 'ok' requires a value")
        if self.status is not FitStatus.OK and self.value is not None:
            raise ValueError(f"fit field {self.field!r}: status {self.status.value!r} has no value")
        if isinstance(self.value, tuple) and len(set(self.value)) != len(self.value):
            raise ValueError(f"fit field {self.field!r}: values must be unique")
        return self


class Event(FrozenModel):
    """One engagement action of a lead. `occurred_at` is None when the source has no date."""

    lead_id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    occurred_at: AwareDatetime | None = None


class Lead(FrozenModel):
    """One lead as a source gives it (ARCHITECTURE section 5), before normalization.

    `website` and `domain` are as written in the source; the research domain is chosen from them
    by `sources/leads.py`. `emails` and `phones` are the lead's contacts as given.
    """

    source: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    company_name: str | None = None
    website: str | None = None
    domain: str | None = None
    country: str | None = None
    status: str | None = None
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    created_at: AwareDatetime | None = None


class Contact(FrozenModel):
    """An email address or phone number of a company and where it was found: `osm` (an
    OpenStreetMap tag) or the URL of a downloaded page."""

    value: str = Field(min_length=1)
    source: str = Field(min_length=1)


class ReadinessFacts(FrozenModel):
    """What readiness signals look at (ADR-0016): facts found by code, never by the LLM.

    `shop_pages` are the home page's links to pages of kind "shop"; `emails` and `phones` come
    from OpenStreetMap tags and from mailto:, tel: and email addresses on the downloaded pages;
    `location_count` is the number of discovered places with this domain; `site_domains` are the
    lead's domain and the domain its website redirected to, if any (empty: unknown).
    """

    shop_pages: tuple[str, ...] = ()
    site_domains: tuple[str, ...] = ()
    emails: tuple[Contact, ...] = ()
    phones: tuple[Contact, ...] = ()
    location_count: int = Field(default=0, ge=0)


class LeadScoringInput(FrozenModel):
    """Everything the scorer needs about one lead. `readiness` is read only by a ruleset with a
    `readiness` section, `events` only by one with `engagement`."""

    lead_id: str = Field(min_length=1)
    exclusion_reason: str | None = None
    fit: tuple[FitResult, ...] = ()
    events: tuple[Event, ...] = ()
    readiness: ReadinessFacts = Field(default_factory=ReadinessFacts)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        fields = [result.field for result in self.fit]
        if len(set(fields)) != len(fields):
            raise ValueError("each fit field may appear only once")
        if any(event.lead_id != self.lead_id for event in self.events):
            raise ValueError("all events must belong to the lead being scored")
        return self


class BreakdownItem(FrozenModel):
    """Points given by one rule, with a human-readable reason."""

    rule_id: str
    points: int
    reason: str


class Score(FrozenModel):
    """Result of scoring one lead with one ruleset version. A ruleset scores either engagement or
    readiness; the other part is 0. `flags` are the readiness flags that hold (never exclusions)."""

    lead_id: str
    total: int
    fit: int
    engagement: int
    label: str
    breakdown: tuple[BreakdownItem, ...]
    ruleset_version: str
    exclusion_reason: str | None = None
    readiness: int = 0
    flags: tuple[str, ...] = ()
