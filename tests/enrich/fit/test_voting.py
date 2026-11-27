"""Majority over planned runs; failed runs count against every value."""

import pytest

from openleadscore.enrich.fit.voting import agreement_rate, majority, majority_items, unanimous


@pytest.mark.parametrize(
    ("values", "runs", "winner"),
    [
        (["salon", "salon", "salon"], 3, "salon"),
        (["salon", "salon", "barbershop"], 3, "salon"),
        (["salon", "barbershop", "other"], 3, None),  # no majority
        (["salon", "salon"], 3, "salon"),  # one run failed: 2 of 3 is still a majority
        (["salon"], 3, None),  # two runs failed
        (["salon", "barbershop"], 3, None),
        ([], 3, None),
        (["unknown", "unknown", "salon"], 3, "unknown"),
    ],
)
def test_majority(values: list[str], runs: int, winner: str | None) -> None:
    assert majority(values, runs) == winner


def test_majority_items_keeps_values_named_by_most_runs_in_first_order() -> None:
    answers = [("Jon Renau", "Aderans"), ("Aderans",), ("Ellen Wille", "Jon Renau", "Jon Renau")]
    assert majority_items(answers, 3) == ("Jon Renau", "Aderans")


def test_majority_items_counts_failed_runs() -> None:
    assert majority_items([("Aderans",)], 3) == ()
    assert majority_items([("Aderans",), ("Aderans",)], 3) == ("Aderans",)


def test_unanimous_needs_every_planned_run() -> None:
    assert unanimous(["salon"] * 3, 3)
    assert not unanimous(["salon"] * 2, 3)
    assert not unanimous(["salon", "salon", "other"], 3)


def test_agreement_rate() -> None:
    assert agreement_rate([True, True, False, True]) == 0.75
    assert agreement_rate([]) is None
