import pytest

from llm_support import PRICING, FakeProvider, parsed_reply, wig_request
from openleadscore.core.errors import QuotaError, TransientError
from openleadscore.enrich.fit.llm.calls import NO_ANSWER, LlmRun, ask_once, ask_runs, preflight
from openleadscore.enrich.fit.llm.cost import estimate_tokens
from openleadscore.enrich.fit.llm.provider import (
    LlmResponse,
    LlmResponseError,
    LlmTimeoutError,
    ProbeResponse,
    UnreadableReplyError,
    Usage,
)
from openleadscore.enrich.fit.llm.settings import LlmSettings

SETTINGS = LlmSettings()
USAGE = Usage(input_tokens=1000, cached_tokens=100, output_tokens=200, reasoning_tokens=50)


class Ticks:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 0.5
        return self.now


def run(
    provider: FakeProvider, sleeps: list[float] | None = None, settings: LlmSettings = SETTINGS
) -> LlmRun:
    waits = [] if sleeps is None else sleeps
    return ask_once(provider, wig_request(), settings, PRICING, sleep=waits.append, clock=Ticks())


def worst_case() -> float:
    request = wig_request()
    return PRICING.estimate(
        "gpt-6-luna", estimate_tokens(request.instructions + request.user_input), 4000
    )


def test_success_costs_the_real_usage_at_the_reply_tier() -> None:
    result = run(FakeProvider([parsed_reply(USAGE, tier="flex")]))
    assert (result.attempts, result.error, result.transient) == (1, None, False)
    assert result.service_tier == "flex" and result.usage == USAGE
    assert result.cost_usd == PRICING.cost("gpt-6-luna", "flex", USAGE)
    assert result.uncertain_cost_usd == 0.0 and result.duration_ms == 500


def test_reply_without_tier_uses_the_requested_tier() -> None:
    settings = LlmSettings(service_tier="default")
    result = run(FakeProvider([parsed_reply(USAGE, tier=None)]), settings=settings)
    assert result.service_tier == "default"


def test_transient_errors_are_retried_with_backoff() -> None:
    sleeps: list[float] = []
    provider = FakeProvider(
        [
            TransientError("RateLimitError", "slow down"),
            TransientError("InternalServerError", ""),
            parsed_reply(USAGE),
        ]
    )
    result = run(provider, sleeps)
    assert (result.attempts, result.error, result.transient) == (3, None, False)
    assert sleeps == [2.0, 4.0]


def test_retries_run_out() -> None:
    provider = FakeProvider([TransientError("InternalServerError", "x")] * 3)
    result = run(provider)
    assert (result.attempts, result.transient, result.response) == (3, True, None)
    assert result.error == "InternalServerError: x" and result.cost_usd == 0.0


def test_timeouts_count_their_worst_case() -> None:
    provider = FakeProvider([LlmTimeoutError("APITimeoutError", "t"), parsed_reply(USAGE)])
    result = run(provider)
    assert result.uncertain_cost_usd == worst_case()
    assert result.cost_usd == PRICING.cost("gpt-6-luna", "default", USAGE) + worst_case()


def test_other_errors_are_not_retried() -> None:
    result = run(FakeProvider([LlmResponseError("BadRequestError", None), parsed_reply(USAGE)]))
    assert (result.attempts, result.transient, result.error) == (1, False, "BadRequestError: ")


def test_stop_errors_are_raised() -> None:
    with pytest.raises(QuotaError):
        run(FakeProvider([QuotaError("quota_exhausted", "no credit")]))


def test_reply_without_usage_counts_its_worst_case() -> None:
    result = run(FakeProvider([parsed_reply(None, tier=None)]))
    assert result.usage == Usage() and result.service_tier is None
    assert result.cost_usd == result.uncertain_cost_usd == worst_case()


def test_unreadable_reply_costs_its_real_usage() -> None:
    broken = UnreadableReplyError("ValidationError", "cut", USAGE, "flex")
    result = run(FakeProvider([broken, parsed_reply(USAGE)]))
    assert (result.attempts, result.transient, result.response) == (1, False, None)
    assert result.error == "ValidationError: cut" and result.usage == USAGE
    assert result.service_tier == "flex" and result.uncertain_cost_usd == 0.0
    assert result.cost_usd == PRICING.cost("gpt-6-luna", "flex", USAGE)


def test_unreadable_reply_without_usage_counts_its_worst_case() -> None:
    settings = LlmSettings(service_tier="default")
    broken = UnreadableReplyError("ValidationError", "cut", None, None)
    result = run(FakeProvider([broken]), settings=settings)
    assert result.service_tier == "default" and result.usage == Usage()
    assert result.cost_usd == result.uncertain_cost_usd == worst_case()


def test_no_answer_is_an_error_but_still_costs() -> None:
    reply = LlmResponse(parsed=None, served_model="m", service_tier="default", usage=USAGE)
    result = run(FakeProvider([reply]))
    assert result.error == NO_ANSWER and result.cost_usd > 0


def test_one_call_per_planned_run() -> None:
    provider = FakeProvider([parsed_reply(USAGE)] * 3)
    runs = ask_runs(provider, wig_request(), SETTINGS, PRICING, sleep=lambda s: None, clock=Ticks())
    assert len(runs) == 3 and len(provider.requests) == 3


def test_preflight() -> None:
    reply = ProbeResponse(
        "gpt-6-luna-x", None, Usage(input_tokens=10, output_tokens=5), "500", "9000"
    )
    report = preflight(
        FakeProvider([], probe_reply=reply), LlmSettings(service_tier="flex"), PRICING
    )
    assert (report.served_model, report.service_tier, report.requests_per_min) == (
        "gpt-6-luna-x",
        "flex",
        "500",
    )
    assert report.cost_usd == PRICING.cost(
        "gpt-6-luna", "flex", Usage(input_tokens=10, output_tokens=5)
    )
    free = ProbeResponse(None, "default", None, None, None)
    assert preflight(FakeProvider([], probe_reply=free), SETTINGS, PRICING).cost_usd == 0.0
