"""Ask the model about one website: N calls within the budget, then checks and the vote."""

import time
from collections.abc import Callable
from dataclasses import dataclass

from openleadscore.enrich.fit.answers import Page
from openleadscore.enrich.fit.consensus import Consensus, combine
from openleadscore.enrich.fit.llm.budget import Budget
from openleadscore.enrich.fit.llm.cache import Outcome
from openleadscore.enrich.fit.llm.calls import LlmRun, Pricing, ask_runs
from openleadscore.enrich.fit.llm.config import LlmResponseSpec
from openleadscore.enrich.fit.llm.cost import estimate_tokens
from openleadscore.enrich.fit.llm.provider import LLMProvider, LlmRequest
from openleadscore.enrich.fit.llm.response import ParsedAnswer, to_answer
from openleadscore.enrich.fit.llm.settings import LlmSettings
from openleadscore.enrich.fit.verify import FitChecker


@dataclass(frozen=True)
class Asked:
    outcome: Outcome
    consensus: Consensus | None
    runs: tuple[LlmRun, ...]
    answers: tuple[ParsedAnswer | None, ...]

    @property
    def cost_usd(self) -> float:
        return sum(run.cost_usd for run in self.runs)


def ask(
    provider: LLMProvider,
    request: LlmRequest,
    response: LlmResponseSpec,
    checker: FitChecker,
    page: Page,
    settings: LlmSettings,
    pricing: Pricing,
    budget: Budget,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    on_run: Callable[[int, LlmRun], None] | None = None,
) -> Asked:
    """Reserve the expected cost of every call, call, spend the real cost, check and vote.

    Raises `BudgetReachedError` before any call when the budget is too small, and the provider's
    `StopRunError`s; then nothing is spent and nothing should be cached. `on_run` sees each call
    as soon as it is done (`ask_runs`).
    """
    tokens = estimate_tokens(request.instructions + request.user_input)
    expected = (
        pricing.estimate(request.model, tokens, settings.estimated_output_tokens) * settings.runs
    )
    budget.reserve(expected)
    try:
        runs = ask_runs(
            provider, request, settings, pricing, sleep=sleep, clock=clock, on_run=on_run
        )
        budget.spend(sum(run.cost_usd for run in runs))
    finally:
        budget.release(expected)
    parsed = tuple(
        to_answer(run.response.parsed, response, checker.fields)
        if run.response is not None and run.response.parsed is not None
        else None
        for run in runs
    )
    consensus = combine(
        [checker.verify(p.answer, page) if p is not None else None for p in parsed], checker
    )
    if consensus is not None:
        outcome = Outcome.OK
    elif all(run.transient for run in runs):
        outcome = Outcome.API_ERROR
    else:
        outcome = Outcome.FAILED
    return Asked(outcome, consensus, runs, parsed)
