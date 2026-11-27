"""Ruleset model: the declarative scoring configuration of one profile (ADR-0003).

`rulesets/schema.json` is generated from these models (`ols ruleset schema`); never edit it by hand.
"""

import re
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator, model_validator

from openleadscore.discovery.config import DiscoveryType
from openleadscore.enrich.fit.config import (
    Currencies,
    KeywordEntry,
    PageScanConfig,
    Region,
    VerifierCall,
)
from openleadscore.enrich.fit.llm.config import LlmConfig
from openleadscore.normalize.domains import DOMAIN
from openleadscore.readiness.config import Readiness
from openleadscore.scoring.integrity import check_ruleset

_COUNT_KEY = re.compile(r"^(0|[1-9][0-9]*)\+?$")


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FieldType(StrEnum):
    ENUM = "enum"
    MULTI_ENUM = "multi_enum"
    NUMBER = "number"


class FitField(_Strict):
    """A fact to extract about a company. Answered by the LLM unless `source` is set."""

    type: FieldType
    question: str | None = None
    values: tuple[str, ...] | None = None
    unknown_allowed: bool = False
    source: str | None = Field(
        default=None, description="Non-LLM source, e.g. 'discovery:google_places'."
    )
    enabled: bool = True
    verifiers: tuple[VerifierCall, ...] = Field(
        default=(), description="Checks of the LLM answer, run in this order (fit stage)."
    )

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.type is FieldType.NUMBER:
            if self.values is not None:
                raise ValueError("number fields take no 'values'")
        elif not self.values:
            raise ValueError(f"{self.type.value} fields need a non-empty 'values' list")
        elif len(set(self.values)) != len(self.values):
            raise ValueError("'values' must be unique")
        if self.source is None and not self.question:
            raise ValueError("fields answered by the LLM need a 'question'")
        return self


class Condition(_Strict):
    """All keys that are set must hold (logical AND)."""

    field_in: dict[str, tuple[str, ...]] | None = None
    field_not_in: dict[str, tuple[str, ...]] | None = Field(
        default=None, description="True when the value is unknown or not in the list."
    )
    field_unknown: str | None = None
    field_in_group: dict[str, str] | None = Field(
        default=None, description="{field: group}: the field's value is a member of the group."
    )
    total_gte: int | None = Field(default=None, description="Clamped total score >= this value.")

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("a condition needs at least one key")
        return self


When = Literal["always", "excluded"] | Condition

Comparator = Literal["gt", "gte", "lt", "lte"]


class Threshold(_Strict):
    """Points when a number compares to a bound; exactly one comparator is set."""

    gt: float | None = None
    gte: float | None = None
    lt: float | None = None
    lte: float | None = None
    points: int

    @model_validator(mode="after")
    def _one_comparator(self) -> Self:
        if sum(bound is not None for bound in (self.gt, self.gte, self.lt, self.lte)) != 1:
            raise ValueError("set exactly one of gt, gte, lt, lte")
        return self

    def comparator(self) -> tuple[Comparator, float]:
        """The one comparator that is set, with its limit."""
        bounds: dict[Comparator, float | None] = {
            "gt": self.gt,
            "gte": self.gte,
            "lt": self.lt,
            "lte": self.lte,
        }
        return next((op, limit) for op, limit in bounds.items() if limit is not None)


class FitRule(_Strict):
    """Points for one fit field. Exactly one of the point styles is set."""

    id: str = Field(pattern=r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$")
    field: str
    enabled: bool = True
    when: Condition | None = None
    points: dict[str, int] | None = Field(default=None, description="enum value -> points")
    count_points: dict[str, int] | None = Field(
        default=None,
        description="Number of distinct declared values -> points. Keys 'N' (exactly N) or 'N+'.",
    )
    any_points: int | None = Field(default=None, description="Points when any value is present.")
    threshold_points: Threshold | None = None

    @model_validator(mode="after")
    def _one_style(self) -> Self:
        styles = (self.points, self.count_points, self.any_points, self.threshold_points)
        if sum(style is not None for style in styles) != 1:
            raise ValueError(
                "set exactly one of points, count_points, any_points, threshold_points"
            )
        if self.count_points is not None:
            _check_count_keys(self.count_points)
        return self


def _check_count_keys(count_points: dict[str, int]) -> None:
    bad = [key for key in count_points if not _COUNT_KEY.match(key)]
    if bad:
        raise ValueError(f"count_points keys must look like 'N' or 'N+', got {bad}")
    open_keys = [int(key[:-1]) for key in count_points if key.endswith("+")]
    exact_keys = [int(key) for key in count_points if not key.endswith("+")]
    if len(open_keys) > 1:
        raise ValueError("count_points allows at most one 'N+' key")
    if open_keys and any(key >= open_keys[0] for key in exact_keys):
        raise ValueError("count_points exact keys must be below the 'N+' key")


class EngagementRules(_Strict):
    window_days: PositiveInt
    count: Literal["once_per_type"] = Field(
        description="Each event type in the window counts once, however often it occurred."
    )
    points: dict[str, int] = Field(min_length=1, description="event type -> points")
    count_undated: bool = Field(
        default=False, description="Count events without a date as inside the window."
    )


class ScoreBounds(_Strict):
    min: int
    max: int

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.min > self.max:
            raise ValueError("score.min must not exceed score.max")
        return self


class DomainExclusion(_Strict):
    """Leads on one of these domains, or a subdomain of one, are excluded before any research."""

    reason: str = Field(description="One of the ruleset's exclusions.")
    domains: tuple[str, ...] = Field(
        min_length=1,
        description="Lower-case domains; each also matches its subdomains.",
    )

    @field_validator("domains")
    @classmethod
    def _domains(cls, domains: tuple[str, ...]) -> tuple[str, ...]:
        bad = [d for d in domains if not DOMAIN.match(d)]
        if bad:
            raise ValueError(f"not lower-case domains: {bad}")
        if len(set(domains)) != len(domains):
            raise ValueError("domains must be unique")
        return domains


PATTERN = re.compile(r"^[^\[\]?]+$")
"""A test pattern: plain text with `*` wildcards only (no `?` or `[...]`, no regular expression)."""


class CompanyExclusions(_Strict):
    """Exclusions of leads from a CRM or a leads file by the user's own company data (BL-069).
    The ruleset declares the logic; the values belong in the user's overlay file (`extends`).
    An empty list does nothing. A rule with values needs its reason in `exclusions`."""

    internal_domains: tuple[str, ...] = Field(
        default=(),
        description="Reason `internal`: an email, website or domain of the lead on one of these "
        "lower-case domains or a subdomain of one (the user's own company).",
    )
    test_names: tuple[str, ...] = Field(
        default=(),
        description="Reason `test`: the company name matches one of these patterns (ignoring "
        "case; `*` matches any text, nothing else is special), such as `test *` or `*demo*`.",
    )
    test_emails: tuple[str, ...] = Field(
        default=(),
        description="Reason `test`: every email of the lead matches one of these patterns "
        "(ignoring case; `*` matches any text), such as `*@qa.example.com`.",
    )
    existing_customer_statuses: tuple[str, ...] = Field(
        default=(),
        description="Reason `existing_customer`: the lead's status is one of these (ignoring "
        "case and surrounding spaces).",
    )

    @field_validator("internal_domains")
    @classmethod
    def _domains(cls, domains: tuple[str, ...]) -> tuple[str, ...]:
        bad = [d for d in domains if not DOMAIN.match(d)]
        if bad:
            raise ValueError(f"not lower-case domains: {bad}")
        return _unique(domains)

    @field_validator("test_names", "test_emails")
    @classmethod
    def _patterns(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        bad = [p for p in patterns if not PATTERN.match(p) or not p.strip("* ")]
        if bad:
            raise ValueError(f"patterns may use only '*' as a wildcard and need some text: {bad}")
        return _unique(patterns)

    @field_validator("existing_customer_statuses")
    @classmethod
    def _statuses(cls, statuses: tuple[str, ...]) -> tuple[str, ...]:
        if any(not s.strip() for s in statuses):
            raise ValueError("statuses must not be empty")
        return _unique(statuses)

    @property
    def is_empty(self) -> bool:
        return self == CompanyExclusions()


def _unique(items: tuple[str, ...]) -> tuple[str, ...]:
    if len(set(items)) != len(items):
        raise ValueError("values must be unique")
    return items


class FitExclusion(_Strict):
    """A verified fit value that excludes the lead, unless the lead already has a reason."""

    reason: str = Field(description="One of the ruleset's exclusions.")
    when: Condition


class LabelRule(_Strict):
    label: str = Field(min_length=1)
    when: When


class Ruleset(_Strict):
    """One scoring profile. Labels are evaluated top to bottom; the first match wins."""

    model_config = ConfigDict(title="openleadscore ruleset")

    extends: str | None = Field(
        default=None,
        description="Path (relative to this file) of a ruleset whose sections this one starts "
        "from; each section given here replaces the inherited one, `null` removes it (ADR-0016).",
    )
    profile: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    description: str
    fit_fields: dict[str, FitField]
    keywords: dict[str, tuple[KeywordEntry, ...]] = Field(
        default_factory=dict,
        description="Named keyword sets for verifiers (`*_ref` params), one entry per language.",
    )
    regions: dict[str, Region] = Field(
        default_factory=dict,
        description="Markets the fit stage runs for: keyword languages and price reader.",
    )
    currencies: Currencies | None = None
    page_scan: PageScanConfig = Field(
        default_factory=PageScanConfig,
        description="Link words, value mentions and association signals for downloaded pages.",
    )
    llm: LlmConfig | None = Field(
        default=None, description="Prompt files and the shape of the LLM's JSON answer (fit stage)."
    )
    groups: dict[str, tuple[str, ...]] = Field(default_factory=dict)
    fit_rules: tuple[FitRule, ...]
    engagement: EngagementRules | None = Field(
        default=None, description="Points for recent events. A ruleset has this or readiness."
    )
    readiness: Readiness | None = Field(
        default=None,
        description="Points for signals found by code, for leads without events (ADR-0016). "
        "A ruleset has this or engagement.",
    )
    score: ScoreBounds
    exclusions: tuple[str, ...] = ()
    domain_exclusions: tuple[DomainExclusion, ...] = Field(
        default=(),
        description="Checked before research, in order: a lead on a listed domain is excluded "
        "with the rule's reason and its website is not fetched; a website that redirects to a "
        "listed domain is not followed.",
    )
    company_exclusions: CompanyExclusions = Field(
        default_factory=CompanyExclusions,
        description="Exclusions by the user's company data for leads from a CRM or a leads file "
        "(internal, test, existing customer; BL-069). Checked with domain_exclusions and "
        "no_contact_info in the order internal, domain exclusions, no_contact_info, test, "
        "existing_customer.",
    )
    fit_exclusions: tuple[FitExclusion, ...] = Field(
        default=(),
        description="Checked in order after the lead's own exclusion: the first whose condition "
        "holds on the verified fit values excludes the lead with its reason.",
    )
    labels: tuple[LabelRule, ...] = Field(min_length=1)
    discovery: dict[str, DiscoveryType] = Field(
        default_factory=dict,
        description="Business types `ols discover` looks for, by name, with their OSM tag filters "
        "(ADR-0015). Not part of ruleset_version or fit_version.",
    )

    @field_validator("discovery")
    @classmethod
    def _type_names(cls, types: dict[str, DiscoveryType]) -> dict[str, DiscoveryType]:
        bad = [name for name in types if not re.match(r"^[a-z][a-z0-9_]*$", name)]
        if bad:
            raise ValueError(f"discovery type names must be lower snake case: {bad}")
        return types

    @model_validator(mode="after")
    def _references(self) -> Self:
        problems = check_ruleset(self)
        if problems:
            raise ValueError("; ".join(problems))
        return self
