"""Readiness points and flags of a lead (ADR-0016). Pure: the facts come with the lead."""

from openleadscore.core.models import BreakdownItem, ReadinessFacts
from openleadscore.readiness.config import Readiness, ReadinessSignal
from openleadscore.readiness.signals import SIGNALS


def _evidence(signal: ReadinessSignal, facts: ReadinessFacts) -> str | None:
    kind = SIGNALS[signal.type]
    return kind.check(facts, kind.params.model_validate(signal.params))


def readiness_breakdown(readiness: Readiness, facts: ReadinessFacts) -> list[BreakdownItem]:
    """One item per signal that holds and counts, in the ruleset's order. In an exclusive group
    only the signal with the most points counts (the first listed on a tie). The items are cut
    from the end so that their sum does not exceed `max_points`."""
    held = [(s, e) for s in readiness.signals if (e := _evidence(s, facts)) is not None]
    best: dict[str, ReadinessSignal] = {}
    for signal, _ in held:
        if signal.group is not None and (
            signal.group not in best or signal.points > best[signal.group].points
        ):
            best[signal.group] = signal
    items, room = [], readiness.max_points
    for signal, evidence in held:
        if signal.group is not None and best[signal.group] is not signal:
            continue
        points = signal.points if room is None else min(signal.points, room)
        if room is not None:
            room -= points
        if points:
            reason = f"{signal.type}: {evidence}"
            items.append(BreakdownItem(rule_id=signal.id, points=points, reason=reason))
    return items


def readiness_flags(readiness: Readiness, facts: ReadinessFacts) -> tuple[str, ...]:
    """The flags none of whose signals holds."""
    held = {s.id for s in readiness.signals if _evidence(s, facts) is not None}
    return tuple(f.flag for f in readiness.flags if not held & set(f.when_none_of))
