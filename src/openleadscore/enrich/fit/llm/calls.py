"""One LLM call with retries, the N calls of one domain, and the preflight probe.

Cost follows ARCHITECTURE section 14: from the reply's usage at the reply's real service tier.
A reply whose answer cannot be parsed is billed too: its real usage counts (BL-039). An attempt
that timed out, or a reply without usage, may still be billed: it is counted at its worst case
(whole input, maximum output) as `uncertain_cost_usd`, included in `cost_usd`.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from openleadscore.core.errors import PipelineError, StopRunError, TransientError
from openleadscore.enrich.fit.llm.cost import (
    EXPECTED_OUTPUT_TOKENS,
    PriceTable,
    call_cost,
    estimate_tokens,
    estimated_cost,
    expected_cost,
)
from openleadscore.enrich.fit.llm.provider import (
    LLMProvider,
    LlmRequest,
    LlmResponse,
    LlmTimeoutError,
    UnreadableReplyError,
    Usage,
)
from openleadscore.enrich.fit.llm.settings import LlmSettings

NO_ANSWER = "no parsed output (refusal or incomplete response)"


@dataclass(frozen=True)
class Pricing:
    """What a cost needs besides usage: the table, the call date and the tier that was asked."""

    table: PriceTable
    on: date
    requested_tier: str | None

    def cost(self, model: str, tier: str | None, usage: Usage) -> float:
        prices = self.table.prices(model, tier, usage.input_tokens, self.on, self.requested_tier)
        return call_cost(prices, usage)

    def worst_case(self, model: str, prompt: str, max_output_tokens: int) -> float:
        """Cost of a call whose usage is unknown: whole input, maximum output."""
        return self.estimate(model, estimate_tokens(prompt), max_output_tokens)

    def estimate(self, model: str, prompt_tokens: int, output_tokens: int) -> float:
        prices = self.table.prices(model, None, prompt_tokens, self.on, self.requested_tier)
        return estimated_cost(prices, prompt_tokens, output_tokens)

    def expected(self, model: str, prompt_tokens: int, shared_tokens: int, runs: int) -> float:
        """Likely cost of one domain's calls (`expected_cost`), at the tier that was asked."""
        prices = self.table.prices(model, None, prompt_tokens, self.on, self.requested_tier)
        return expected_cost(prices, prompt_tokens, shared_tokens, runs, EXPECTED_OUTPUT_TOKENS)


@dataclass
class LlmRun:
    """One planned call, after its retries. `response` is None when every attempt failed;
    `response.parsed` is None when the model gave no answer."""

    model: str
    response: LlmResponse | None = None
    error: str | None = None
    transient: bool = False
    attempts: int = 0
    usage: Usage = field(default_factory=Usage)
    service_tier: str | None = None
    cost_usd: float = 0.0
    uncertain_cost_usd: float = 0.0
    duration_ms: int = 0


def ask_once(
    provider: LLMProvider,
    request: LlmRequest,
    settings: LlmSettings,
    pricing: Pricing,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> LlmRun:
    """Send `request`, retrying transient errors up to `settings.max_retries` times.

    Run-stopping errors are raised; other failures are recorded in the returned run.
    """
    started = clock()
    run = LlmRun(model=request.model)
    prompt = request.instructions + request.user_input
    attempt = 0
    while True:
        run.attempts += 1
        try:
            response = provider.complete(request)
            break
        except StopRunError:
            raise
        except PipelineError as exc:
            if isinstance(exc, LlmTimeoutError):
                run.uncertain_cost_usd += pricing.worst_case(
                    request.model, prompt, settings.max_output_tokens
                )
            run.transient = isinstance(exc, TransientError)
            run.error = f"{exc.code}: {exc.detail or ''}"
            if isinstance(exc, UnreadableReplyError):
                run.service_tier = exc.service_tier or settings.service_tier
                _bill(run, pricing, request, settings, exc.usage)
            if not run.transient or attempt == settings.max_retries:
                run.cost_usd += run.uncertain_cost_usd
                run.duration_ms = int((clock() - started) * 1000)
                return run
            sleep(settings.retry_backoff_seconds * 2**attempt)
            attempt += 1
    run.transient, run.error, run.response = False, None, response
    run.service_tier = response.service_tier or settings.service_tier
    _bill(run, pricing, request, settings, response.usage)
    run.cost_usd += run.uncertain_cost_usd
    if response.parsed is None:
        run.error = NO_ANSWER
    run.duration_ms = int((clock() - started) * 1000)
    return run


def _bill(
    run: LlmRun, pricing: Pricing, request: LlmRequest, settings: LlmSettings, usage: Usage | None
) -> None:
    """Count a billed reply: its usage at its tier, or the worst case when it has no usage."""
    if usage is None:
        run.uncertain_cost_usd += pricing.worst_case(
            request.model, request.instructions + request.user_input, settings.max_output_tokens
        )
    else:
        run.usage = usage
        run.cost_usd = pricing.cost(request.model, run.service_tier, usage)


def ask_runs(
    provider: LLMProvider,
    request: LlmRequest,
    settings: LlmSettings,
    pricing: Pricing,
    *,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    on_run: Callable[[int, LlmRun], None] | None = None,
) -> tuple[LlmRun, ...]:
    """`settings.runs` calls with the same input, one after another, for the majority vote.
    `on_run(number, run)` is called as soon as each call is done (numbers start at 1), so a
    caller can record it before the next call starts."""
    runs: list[LlmRun] = []
    for number in range(1, settings.runs + 1):
        run = ask_once(provider, request, settings, pricing, sleep=sleep, clock=clock)
        if on_run is not None:
            on_run(number, run)
        runs.append(run)
    return tuple(runs)


@dataclass(frozen=True)
class PreflightReport:
    served_model: str | None
    service_tier: str | None
    requests_per_min: str | None
    tokens_per_min: str | None
    cost_usd: float
    usage: Usage | None = None


def preflight(provider: LLMProvider, settings: LlmSettings, pricing: Pricing) -> PreflightReport:
    """A tiny call before a run: the key works, the model exists, and the account's rate limits.
    Any failure raises a `StopRunError`: the run must not start."""
    reply = provider.probe(settings.model, settings.preflight_max_tokens)
    tier = reply.service_tier or settings.service_tier
    cost = pricing.cost(settings.model, tier, reply.usage) if reply.usage else 0.0
    return PreflightReport(
        served_model=reply.served_model,
        service_tier=tier,
        requests_per_min=reply.requests_per_min,
        tokens_per_min=reply.tokens_per_min,
        cost_usd=cost,
        usage=reply.usage,
    )
