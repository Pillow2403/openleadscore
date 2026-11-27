import pytest

from openleadscore.enrich.fit.llm.budget import Budget, BudgetReachedError


def test_reserve_spend_release() -> None:
    budget = Budget(1.0)
    budget.reserve(0.6)
    with pytest.raises(BudgetReachedError) as info:
        budget.check(0.5)
    assert info.value.detail == (
        "budget 1.00 USD reached (spent 0.0000 USD, next domain needs about 0.5000 USD)"
    )
    budget.spend(0.3)
    budget.release(0.6)
    assert (budget.spent_usd, budget.reserved_usd) == (0.3, 0.0)
    budget.check(0.7)
    budget.release(5.0)
    assert budget.reserved_usd == 0.0
    with pytest.raises(BudgetReachedError):
        budget.reserve(0.71)
    assert budget.reserved_usd == 0.0
