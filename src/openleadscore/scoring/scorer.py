"""Pure scorer: (lead, ruleset, as_of) -> Score. No I/O, no LLM, fully deterministic.

A ruleset scores engagement (events in a window) or readiness (code signals, ADR-0016); the total
is Fit plus that part, clamped.
"""

from collections.abc import Iterable
from datetime import datetime

from openleadscore.core import BreakdownItem, FitStatus, FitValue, LeadScoringInput, Score
from openleadscore.engagement import engaged_types
from openleadscore.scoring.conditions import ConditionContext, holds
from openleadscore.scoring.fit_points import rule_points
from openleadscore.scoring.labeler import assign_label
from openleadscore.scoring.readiness import readiness_breakdown, readiness_flags
from openleadscore.scoring.ruleset import EngagementRules, Ruleset
from openleadscore.scoring.version import ruleset_version


class ScoringError(ValueError):
    """The input cannot be scored with this ruleset."""


def score_lead(lead: LeadScoringInput, ruleset: Ruleset, as_of: datetime) -> Score:
    return _score(lead, ruleset, as_of, ruleset_version(ruleset))


def score_leads(
    leads: Iterable[LeadScoringInput], ruleset: Ruleset, as_of: datetime
) -> list[Score]:
    """Score many leads; the ruleset version is computed once."""
    version = ruleset_version(ruleset)
    return [_score(lead, ruleset, as_of, version) for lead in leads]


def _score(lead: LeadScoringInput, ruleset: Ruleset, as_of: datetime, version: str) -> Score:
    if as_of.tzinfo is None:
        raise ScoringError("as_of must be timezone-aware")
    known = _known_values(lead, ruleset)
    reason = lead.exclusion_reason or _fit_exclusion(ruleset, known)
    if reason is not None:
        return _excluded(lead, reason, ruleset, known, version)

    fit_items = _fit_breakdown(ruleset, known)
    engagement_items: list[BreakdownItem] = []
    readiness_items: list[BreakdownItem] = []
    if ruleset.engagement is not None:
        engagement_items = _engagement_breakdown(lead, ruleset.engagement, as_of)
    if ruleset.readiness is not None:
        readiness_items = readiness_breakdown(ruleset.readiness, lead.readiness)
    fit = sum(item.points for item in fit_items)
    engagement = sum(item.points for item in engagement_items)
    readiness = sum(item.points for item in readiness_items)
    total = min(ruleset.score.max, max(ruleset.score.min, fit + engagement + readiness))
    ctx = ConditionContext(known=known, groups=ruleset.groups, total=total)
    return Score(
        lead_id=lead.lead_id,
        total=total,
        fit=fit,
        engagement=engagement,
        readiness=readiness,
        label=assign_label(ruleset.labels, ctx),
        breakdown=(*fit_items, *engagement_items, *readiness_items),
        ruleset_version=version,
        flags=_flags(ruleset, lead),
    )


def _flags(ruleset: Ruleset, lead: LeadScoringInput) -> tuple[str, ...]:
    return readiness_flags(ruleset.readiness, lead.readiness) if ruleset.readiness else ()


def _fit_exclusion(ruleset: Ruleset, known: dict[str, FitValue]) -> str | None:
    """The reason of the first fit exclusion whose condition holds on the verified values."""
    ctx = ConditionContext(known=known, groups=ruleset.groups)
    return next((rule.reason for rule in ruleset.fit_exclusions if holds(rule.when, ctx)), None)


def _excluded(
    lead: LeadScoringInput, reason: str, ruleset: Ruleset, known: dict[str, FitValue], version: str
) -> Score:
    """Excluded leads are not scored: every part is 0 and the breakdown is empty."""
    if reason not in ruleset.exclusions:
        raise ScoringError(
            f"lead {lead.lead_id}: exclusion reason {reason!r} "
            f"is not declared in ruleset {ruleset.profile!r}"
        )
    ctx = ConditionContext(known=known, groups=ruleset.groups, excluded=True)
    return Score(
        lead_id=lead.lead_id,
        total=0,
        fit=0,
        engagement=0,
        label=assign_label(ruleset.labels, ctx),
        breakdown=(),
        ruleset_version=version,
        exclusion_reason=reason,
        flags=_flags(ruleset, lead),
    )


def _known_values(lead: LeadScoringInput, ruleset: Ruleset) -> dict[str, FitValue]:
    """Verified values of enabled ruleset fields; anything else is unknown."""
    return {
        result.field: result.value
        for result in lead.fit
        if result.status is FitStatus.OK
        and result.value is not None
        and result.field in ruleset.fit_fields
        and ruleset.fit_fields[result.field].enabled
    }


def _fit_breakdown(ruleset: Ruleset, known: dict[str, FitValue]) -> list[BreakdownItem]:
    ctx = ConditionContext(known=known, groups=ruleset.groups)
    items = []
    for rule in ruleset.fit_rules:
        if not rule.enabled or (rule.when is not None and not holds(rule.when, ctx)):
            continue
        item = rule_points(rule, ruleset.fit_fields[rule.field], known.get(rule.field))
        if item is not None:
            items.append(item)
    return items


def _engagement_breakdown(
    lead: LeadScoringInput, rules: EngagementRules, as_of: datetime
) -> list[BreakdownItem]:
    hit = engaged_types(
        lead.events,
        counted_types=rules.points.keys(),
        as_of=as_of,
        window_days=rules.window_days,
        count_undated=rules.count_undated,
    )
    return [
        BreakdownItem(
            rule_id=f"E-{event_type.upper().replace('_', '-')}",
            points=points,
            reason=f"{event_type} within {rules.window_days} days",
        )
        for event_type, points in rules.points.items()
        if event_type in hit and points
    ]
