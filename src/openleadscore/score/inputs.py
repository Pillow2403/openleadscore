"""Scoring input of one domain, or of one lead from a source, from what is stored: no fetch, no
LLM call.

- Fit: the newest `ok` research of the domain's region with the ruleset's current `fit_version`,
  researched at or before `as_of` (a research of another fit_version is never used: ADR-0006).
- Readiness: the places of the newest discovery run that found the domain (emails and phones from
  OpenStreetMap tags, place count) and the newest snapshot taken at or before `as_of` that has
  contacts (shop links, mailto:, tel:, email addresses on the pages).
- Exclusion: the ruleset's domain exclusions (R-09); for a lead from a source, the one
  `sources/leads.py` found over all its domains.
- Engagement: only a lead from a source has events (ADR-0018).
- A domain of a domains file that is a platform or personal email domain is not scored (R-10); a
  lead from a source never gets one as its research domain, and is scored without Fit.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, cast

from openleadscore.core.models import Contact, Event, LeadScoringInput, ReadinessFacts
from openleadscore.enrich.fit.region import region_for
from openleadscore.enrich.fit.research.domains import DomainInput
from openleadscore.normalize.domains import not_company_website
from openleadscore.normalize.exclusions import domain_exclusion
from openleadscore.scoring.ruleset import Ruleset
from openleadscore.sources.leads import PreparedLead
from openleadscore.store.base import Store
from openleadscore.store.records import DiscoveredRecord, FitRecord, SnapshotRecord

OSM = "osm"
SOURCE_CONTACT = "source"
"""The `source` of a contact the lead source gave (a leads file), not one found on a page."""
Contacts = tuple[tuple[str, ...], tuple[str, ...]]
Research = Literal["ok", "failed", "none"]


@dataclass(frozen=True, slots=True)
class StoredLead:
    item: DomainInput | None
    """The research domain; None for a source lead without one."""
    region: str | None
    research: Research
    fit: FitRecord | None
    places: tuple[DiscoveredRecord, ...]
    snapshot: SnapshotRecord | None
    lead: LeadScoringInput
    source: PreparedLead | None = None

    @property
    def name(self) -> str | None:
        if self.source is not None and self.source.lead.company_name:
            return self.source.lead.company_name
        return next((p.name for p in self.places if p.is_key), None)


def not_scored(item: DomainInput) -> str | None:
    """Why a domain gets no score: it is not a shop's own website (R-10)."""
    return "no_company_website" if not_company_website(item.domain) else None


def _research(
    history: tuple[FitRecord, ...], region: str | None, version: str | None, as_of: datetime
) -> tuple[Research, FitRecord | None]:
    usable = [
        r
        for r in history
        if r.region == region and r.fit_version == version and r.researched_at <= as_of
    ]
    ok = [r for r in usable if r.status == "ok"]
    if ok:
        return "ok", ok[-1]
    return ("failed" if usable else "none"), None


def _contacts(values: list[tuple[str, str]]) -> tuple[Contact, ...]:
    """Each value once (case-insensitive), first source kept."""
    seen: dict[str, Contact] = {}
    for value, source in values:
        seen.setdefault(value.lower(), Contact(value=value, source=source))
    return tuple(seen.values())


def _site_domains(domain: str, snapshot: SnapshotRecord | None) -> tuple[str, ...]:
    """The lead's domain and its website's redirect target, without "www."."""
    found = [domain, snapshot.redirected_to if snapshot is not None else None]
    return tuple(dict.fromkeys(d.removeprefix("www.") for d in found if d))


def readiness_facts(
    places: tuple[DiscoveredRecord, ...],
    snapshot: SnapshotRecord | None,
    domain: str | None,
    given: Contacts = ((), ()),
) -> ReadinessFacts:
    """`given`: the emails and phones the lead source gives, before the found ones."""
    pages = cast(Mapping[str, Any], snapshot.contacts) if snapshot is not None else {}
    emails = [(e, SOURCE_CONTACT) for e in given[0]]
    emails += [(p.email, OSM) for p in places if p.email]
    emails += [(e["value"], e["url"]) for e in pages.get("emails", [])]
    phones = [(p, SOURCE_CONTACT) for p in given[1]]
    phones += [(p.phone, OSM) for p in places if p.phone]
    phones += [(e["value"], e["url"]) for e in pages.get("phones", [])]
    return ReadinessFacts(
        shop_pages=tuple(pages.get("shop_pages", [])),
        site_domains=_site_domains(domain, snapshot) if domain else (),
        emails=_contacts(emails),
        phones=_contacts(phones),
        location_count=max((p.location_count for p in places), default=0),
    )


@dataclass(frozen=True, slots=True)
class _Stored:
    region: str | None
    research: Research
    fit: FitRecord | None
    places: tuple[DiscoveredRecord, ...]
    snapshot: SnapshotRecord | None


def _stored(
    store: Store,
    ruleset: Ruleset,
    versions: Mapping[str, str],
    item: DomainInput,
    as_of: datetime,
) -> _Stored:
    region = region_for(ruleset.regions, item.country)
    research, fit = _research(
        store.fit_history(item.domain), region, versions.get(region or ""), as_of
    )
    snapshots = [
        s for s in store.snapshots(item.domain) if s.contacts is not None and s.fetched_at <= as_of
    ]
    snapshot = snapshots[-1] if snapshots else None
    return _Stored(region, research, fit, store.discovered_places(item.domain), snapshot)


def stored_lead(
    store: Store,
    ruleset: Ruleset,
    versions: Mapping[str, str],
    item: DomainInput,
    as_of: datetime,
) -> StoredLead:
    """`versions`: the current fit_version of each region."""
    s = _stored(store, ruleset, versions, item, as_of)
    lead = LeadScoringInput(
        lead_id=item.domain,
        exclusion_reason=domain_exclusion(ruleset.domain_exclusions, (item.domain,)),
        fit=s.fit.results if s.fit is not None else (),
        readiness=readiness_facts(s.places, s.snapshot, item.domain),
    )
    return StoredLead(item, s.region, s.research, s.fit, s.places, s.snapshot, lead)


def source_lead(
    store: Store,
    ruleset: Ruleset,
    versions: Mapping[str, str],
    prepared: PreparedLead,
    events: tuple[Event, ...],
    as_of: datetime,
) -> StoredLead:
    """A lead from a source (ADR-0018): scored under its source id with its events; Fit and the
    found contacts come from its research domain, if it has one."""
    item = prepared.item
    if item is not None:
        s = _stored(store, ruleset, versions, item, as_of)
    else:
        s = _Stored(region_for(ruleset.regions, prepared.lead.country), "none", None, (), None)
    given = (prepared.emails, prepared.lead.phones)
    lead = LeadScoringInput(
        lead_id=prepared.lead.source_id,
        exclusion_reason=prepared.exclusion_reason,
        fit=s.fit.results if s.fit is not None else (),
        events=events,
        readiness=readiness_facts(s.places, s.snapshot, prepared.research_domain, given),
    )
    return StoredLead(item, s.region, s.research, s.fit, s.places, s.snapshot, lead, prepared)
