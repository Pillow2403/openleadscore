"""Majority voting over several LLM runs (pure functions).

`runs` is the number of runs that were planned, including runs that failed, so a failed run counts
against every value.
"""

from collections import Counter
from collections.abc import Hashable, Sequence


def majority[T: Hashable](values: Sequence[T], runs: int) -> T | None:
    """The value given by more than half of `runs`, or None."""
    if not values:
        return None
    value, count = Counter(values).most_common(1)[0]
    return value if count * 2 > runs else None


def majority_items(answers: Sequence[Sequence[str]], runs: int) -> tuple[str, ...]:
    """Values named (once or more) by more than half of `runs`, in order of first appearance."""
    counts = Counter(item for answer in answers for item in dict.fromkeys(answer))
    ordered = dict.fromkeys(item for answer in answers for item in answer)
    return tuple(item for item in ordered if counts[item] * 2 > runs)


def unanimous[T: Hashable](values: Sequence[T], runs: int) -> bool:
    """Every planned run succeeded and gave the same value."""
    return len(values) == runs and len(set(values)) == 1


def agreement_rate(unanimous_flags: Sequence[bool]) -> float | None:
    """Share of companies whose runs were unanimous; None when there are none."""
    return sum(unanimous_flags) / len(unanimous_flags) if unanimous_flags else None
