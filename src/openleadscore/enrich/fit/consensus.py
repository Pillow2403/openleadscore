"""Combine the verified answers of several LLM runs into one fit result per field.

Each field takes the value given by more than half of the planned runs (failed runs count against
every value); without a majority it is `unknown`. Then each verifier of the field may replace the
voted value (`after_vote`). A multi_enum field keeps the values named by more than half of the
runs. The evidence (URL, kind and detail) comes from the first run that gave the final value.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from openleadscore.core import EvidenceKind, FitResult, FitStatus, FitValue, Votes
from openleadscore.enrich.fit.answers import UNKNOWN
from openleadscore.enrich.fit.verify import FieldVerdict, FitChecker, Rejection, VerifiedAnswer
from openleadscore.enrich.fit.voting import majority, majority_items, unanimous
from openleadscore.scoring.ruleset import FieldType


@dataclass(frozen=True, slots=True)
class FieldVote:
    value: FitValue
    urls: Mapping[str, str]
    agree: int
    has_majority: bool
    unanimous: bool
    kinds: Mapping[str, EvidenceKind] = field(default_factory=dict)
    details: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Consensus:
    runs: int
    fields: Mapping[str, FieldVote]
    rejections: tuple[tuple[int, Rejection], ...]
    """(run number starting at 1, rejection), for every run that produced an answer."""

    def fit_results(self) -> tuple[FitResult, ...]:
        return tuple(
            FitResult(
                field=name, status=FitStatus.UNKNOWN, votes=Votes(agree=vote.agree, runs=self.runs)
            )
            if vote.value == UNKNOWN
            else FitResult(
                field=name,
                status=FitStatus.OK,
                value=vote.value,
                evidence_urls=dict(vote.urls),
                evidence_kinds=dict(vote.kinds),
                details=dict(vote.details),
                votes=Votes(agree=vote.agree, runs=self.runs),
            )
            for name, vote in self.fields.items()
        )


def combine(runs: Sequence[VerifiedAnswer | None], checker: FitChecker) -> Consensus | None:
    """Vote over `runs` (None for a run that failed). None when no run produced an answer."""
    done = [run for run in runs if run is not None]
    if not done:
        return None
    voted: dict[str, FitValue] = {}
    fields: dict[str, FieldVote] = {}
    for name, spec in checker.fields.items():
        given = [run.values[name] for run in done]
        if spec.type is FieldType.MULTI_ENUM:
            vote = _vote_items(given, len(runs))
        else:
            vote = _vote_value(name, given, len(runs), checker, voted)
        fields[name] = vote
        voted[name] = vote.value
    rejections = tuple(
        (number, rejection) for number, run in enumerate(done, 1) for rejection in run.rejections
    )
    return Consensus(len(runs), fields, rejections)


def _vote_value(
    name: str,
    given: Sequence[FieldVerdict],
    runs: int,
    checker: FitChecker,
    voted: Mapping[str, FitValue],
) -> FieldVote:
    values = [verdict.value for verdict in given]
    winner = majority(values, runs)
    value: FitValue = UNKNOWN if winner is None else winner
    for verifier in checker.verifiers[name]:
        replaced = verifier.after_vote(value, voted)
        if replaced is not None:
            value = replaced
    source = next((verdict for verdict in given if verdict.value == value), None)
    return FieldVote(
        value=value,
        urls=dict(source.urls) if source else {},
        agree=values.count(value),
        has_majority=winner is not None,
        unanimous=unanimous(values, runs),
        kinds=dict(source.kinds) if source else {},
        details=dict(source.details) if source else {},
    )


def _vote_items(given: Sequence[FieldVerdict], runs: int) -> FieldVote:
    answers = [verdict.value for verdict in given]
    items = [answer for answer in answers if isinstance(answer, tuple)]
    value = majority_items(items, runs)
    sets = [frozenset(answer) for answer in items]
    return FieldVote(
        value=value,
        urls=_first_per_item(value, given, lambda verdict: verdict.urls),
        agree=sets.count(frozenset(value)),
        has_majority=True,
        unanimous=unanimous(sets, runs),
        kinds=_first_per_item(value, given, lambda verdict: verdict.kinds),
        details=_first_per_item(value, given, lambda verdict: verdict.details),
    )


def _first_per_item[T](
    items: Sequence[str],
    given: Sequence[FieldVerdict],
    pick: Callable[[FieldVerdict], Mapping[str, T]],
) -> dict[str, T]:
    """For each item, its entry in the first run that has one."""
    found: dict[str, T] = {}
    for item in items:
        entries = (pick(verdict) for verdict in given)
        if (entry := next((e[item] for e in entries if item in e), None)) is not None:
            found[item] = entry
    return found
