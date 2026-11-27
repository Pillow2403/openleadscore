"""The output of `ols score`, shared by every sink (ADR-0019)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from openleadscore.core.models import BreakdownItem


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    """A verified fit value with its evidence page and, when a run gave one, its quote."""

    field: str
    value: str
    url: str
    quote: str | None = None


@dataclass(frozen=True, slots=True)
class LeadOutput:
    """One row: a scored lead or domain, or a domain that is not scored (`status` says why; its
    score fields are then None)."""

    domain: str
    status: str
    source_id: str | None = None
    name: str | None = None
    label: str | None = None
    total: int | None = None
    fit: int | None = None
    readiness: int | None = None
    engagement: int | None = None
    breakdown: tuple[BreakdownItem, ...] = ()
    evidence: tuple[EvidenceItem, ...] = ()
    flags: tuple[str, ...] = ()
    exclusion_reason: str | None = None
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    location_count: int | None = None
    research: str | None = None
    researched_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ScoreOutput:
    """Every row in input order, and what the run was."""

    rows: tuple[LeadOutput, ...]
    by_lead: bool
    """Rows are leads of a leads file (with a source id), not domains of a domains file."""
    scored_at: datetime
    as_of: datetime
    ruleset: str
    ruleset_version: str
    fit_versions: Mapping[str, str]
    """Region -> the fit_version whose research was used."""
    research_cost_usd: float
    """LLM cost of the stored research results used (the scoring itself makes no LLM call)."""
    attributions: tuple[str, ...] = field(default=())
    """The line each data provider used requires in every export (ODbL for OpenStreetMap)."""

    def ranked(self) -> tuple[LeadOutput, ...]:
        """Scored rows by total, highest first (input order among equals), then the others."""
        scored = sorted(
            (r for r in self.rows if r.total is not None), key=lambda r: -(r.total or 0)
        )
        return (*scored, *(r for r in self.rows if r.total is None))
