"""From scored rows to the output model of the sinks (ADR-0019). The output names real
businesses, so it goes to the gitignored `reports/raw/`."""

from collections.abc import Sequence
from dataclasses import dataclass

from openleadscore.core.models import FitResult, FitStatus, Score
from openleadscore.discovery.osm import ATTRIBUTION
from openleadscore.enrich.fit.answers import LlmAnswer
from openleadscore.score.inputs import StoredLead
from openleadscore.sinks.model import EvidenceItem, LeadOutput
from openleadscore.store.records import FitRecord

ATTRIBUTIONS = {"osm_overpass": ATTRIBUTION}
"""Provider -> the line every export of its data must carry."""


@dataclass(frozen=True, slots=True)
class Row:
    stored: StoredLead | None
    score: Score | None
    domain: str
    status: str
    """`scored`, or why the domain is not (for example `no_company_website`)."""


def _quote(record: FitRecord, field: str, value: str, url: str) -> str | None:
    """The first quote a run gave for this value on its evidence page (`answers` as stored by
    the research run: every run's parsed answer, None for a run without one)."""
    runs = record.answers.get("runs") if isinstance(record.answers, dict) else None
    for run in runs if isinstance(runs, list) else []:
        if not isinstance(run, dict):
            continue
        given = LlmAnswer.model_validate(run["answer"]).fields.get(field)
        for answer in given if isinstance(given, tuple) else (given,) if given else ():
            quotes = [e.quote for e in answer.evidence if e.url == url]
            if answer.value == value and quotes:
                return quotes[0]
    return None


def evidence(record: FitRecord | None) -> tuple[EvidenceItem, ...]:
    """Every verified value with an evidence page, with the first quote a run gave for it."""
    if record is None:
        return ()
    return tuple(
        EvidenceItem(result.field, value, url, _quote(record, result.field, value, url))
        for result in record.results
        for value, url in sorted(_evidence_urls(result).items())
    )


def _evidence_urls(result: FitResult) -> dict[str, str]:
    return result.evidence_urls if result.status is FitStatus.OK else {}


def lead_output(row: Row) -> LeadOutput:
    if row.stored is None or row.score is None:
        return LeadOutput(domain=row.domain, status=row.status)
    s, score, facts = row.stored, row.score, row.stored.lead.readiness
    return LeadOutput(
        domain=row.domain,
        status=row.status,
        source_id=s.source.lead.source_id if s.source is not None else None,
        name=s.name,
        label=score.label,
        total=score.total,
        fit=score.fit,
        readiness=score.readiness,
        engagement=score.engagement,
        breakdown=score.breakdown,
        evidence=evidence(s.fit),
        flags=score.flags,
        exclusion_reason=score.exclusion_reason,
        emails=tuple(c.value for c in facts.emails),
        phones=tuple(c.value for c in facts.phones),
        location_count=facts.location_count,
        research=s.research,
        researched_at=s.fit.researched_at if s.fit is not None else None,
    )


def attributions(rows: Sequence[Row]) -> tuple[str, ...]:
    """One line per provider whose data the rows use."""
    providers = sorted({p.provider for r in rows if r.stored for p in r.stored.places})
    return tuple(ATTRIBUTIONS[p] for p in providers)


def used_fit_ids(rows: Sequence[Row]) -> tuple[int, ...]:
    """The stored research results the rows use, each once."""
    ids = {r.stored.fit.id for r in rows if r.stored and r.stored.fit and r.stored.fit.id}
    return tuple(sorted(ids))
