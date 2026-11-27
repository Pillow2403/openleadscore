import pytest

from llm_support import PRICING, FakeProvider, parsed_reply, wig_request
from openleadscore.core.errors import AuthError, TransientError
from openleadscore.enrich.fit.answers import Page
from openleadscore.enrich.fit.llm.ask import ask
from openleadscore.enrich.fit.llm.budget import Budget, BudgetReachedError
from openleadscore.enrich.fit.llm.cache import Outcome
from openleadscore.enrich.fit.llm.provider import LlmResponse, LlmResponseError, Usage
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.verify import FitChecker
from support import wig

USAGE = Usage(input_tokens=5000, output_tokens=500)
PAGE = Page.from_texts(["We fit human hair wigs.", "Jon Renau wigs", "Member of the AHLC"])


def asked(provider: FakeProvider, budget: Budget | None = None):  # type: ignore[no-untyped-def]
    ruleset = wig()
    assert ruleset.llm is not None
    return ask(
        provider, wig_request(), ruleset.llm.response, FitChecker(ruleset, "US"), PAGE,
        LlmSettings(max_retries=0), PRICING, budget or Budget(1.0), sleep=lambda s: None,
    )  # fmt: skip


def test_three_answers_are_checked_and_voted() -> None:
    budget = Budget(1.0)
    result = asked(FakeProvider([parsed_reply(USAGE)] * 3), budget)
    assert result.outcome is Outcome.OK and result.consensus is not None
    values = {r.field: r.value for r in result.consensus.fit_results()}
    assert values["business_type"] == "wig_specialist"
    assert values["competitor_brands"] == ("Jon Renau",)
    assert values["association_member"] == "yes"
    assert budget.spent_usd == result.cost_usd > 0 and budget.reserved_usd == 0.0
    assert (
        result.answers[0] is not None and result.answers[0].extras["rationale"] == "A wig studio."
    )


def test_every_call_transient_is_an_api_error() -> None:
    result = asked(FakeProvider([TransientError("InternalServerError", "x")] * 3))
    assert (result.outcome, result.consensus, result.answers) == (
        Outcome.API_ERROR,
        None,
        (None, None, None),
    )


def test_no_answer_at_all_is_a_failure() -> None:
    no_answer = LlmResponse(parsed=None, served_model=None, service_tier=None, usage=USAGE)
    result = asked(
        FakeProvider(
            [LlmResponseError("BadRequestError", "x"), TransientError("t", "x"), no_answer]
        )
    )
    assert result.outcome is Outcome.FAILED


def test_budget_is_checked_before_any_call() -> None:
    provider = FakeProvider([parsed_reply(USAGE)] * 3)
    with pytest.raises(BudgetReachedError):
        asked(provider, Budget(0.000001))
    assert provider.requests == []


def test_stop_error_spends_nothing_and_releases_the_reservation() -> None:
    budget = Budget(1.0)
    with pytest.raises(AuthError):
        asked(FakeProvider([parsed_reply(USAGE), AuthError("auth_failed", "x")]), budget)
    assert (budget.spent_usd, budget.reserved_usd) == (0.0, 0.0)
