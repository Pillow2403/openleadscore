import json

import httpx2
import openai
import pytest

from llm_support import ANSWER, reply, replying, usage_json, wig_request
from openleadscore.core.errors import (
    AuthError,
    ModelNotFoundError,
    PipelineError,
    QuotaError,
    TransientError,
)
from openleadscore.enrich.fit.llm.openai_provider import (
    OpenAIProvider,
    call_error,
    create_client,
    error_codes,
    unreadable_reply,
)
from openleadscore.enrich.fit.llm.provider import (
    LlmResponseError,
    LlmTimeoutError,
    PreflightError,
    UnreadableReplyError,
    Usage,
)


def error(status: int, code: str | None = None, kind: str | None = None) -> httpx2.Response:
    return httpx2.Response(
        status, json={"error": {"message": "fictional", "code": code, "type": kind}}
    )


def test_request_body_and_parsed_reply() -> None:
    client, seen = replying(httpx2.Response(200, json=reply(usage=usage_json(1000, 200, 100, 50))))
    response = OpenAIProvider(client).complete(wig_request("PAGE"))
    body = json.loads(seen[0].content)
    assert list(body) == [
        "model",
        "input",
        "instructions",
        "max_output_tokens",
        "reasoning",
        "store",
        "text",
    ]
    assert (body["model"], body["input"], body["store"]) == ("gpt-6-luna", "PAGE", False)
    assert body["reasoning"] == {"effort": "low"} and body["max_output_tokens"] == 4000
    assert (
        body["text"]["format"]["name"] == "FitOutput" and body["text"]["format"]["strict"] is True
    )
    assert response.parsed is not None and response.parsed.model_dump() == ANSWER
    assert (response.served_model, response.service_tier) == ("gpt-6-luna-2026-10-01", "default")
    assert response.usage == Usage(1000, 100, 0, 200, 50)


def test_service_tier_is_sent_only_when_set() -> None:
    client, seen = replying(httpx2.Response(200, json=reply()))
    request = wig_request()
    OpenAIProvider(client).complete(type(request)(**{**request.__dict__, "service_tier": "flex"}))
    assert json.loads(seen[0].content)["service_tier"] == "flex"


def test_refusal_and_missing_usage() -> None:
    client, _ = replying(httpx2.Response(200, json=reply(refusal=True, tier=None)))
    response = OpenAIProvider(client).complete(wig_request())
    assert (response.parsed, response.usage, response.service_tier) == (None, None, None)


def test_unreadable_reply_keeps_its_usage_and_tier() -> None:
    body = reply(text='{"business_type": ', usage=usage_json(1000, 4000, 0, 900), tier="flex")
    client, _ = replying(httpx2.Response(200, json=body))
    with pytest.raises(UnreadableReplyError) as info:
        OpenAIProvider(client).complete(wig_request())
    assert isinstance(info.value, LlmResponseError) and info.value.code == "ValidationError"
    assert (info.value.usage, info.value.service_tier) == (Usage(1000, 0, 0, 4000, 900), "flex")


def test_unreadable_reply_without_usage() -> None:
    client, _ = replying(httpx2.Response(200, json=reply(text="not json", tier=None)))
    with pytest.raises(UnreadableReplyError) as info:
        OpenAIProvider(client).complete(wig_request())
    assert (info.value.usage, info.value.service_tier) == (None, None)


@pytest.mark.parametrize("body", [b"[1, 2]", b"not json"])
def test_unreadable_reply_body_that_is_not_an_object(body: bytes) -> None:
    error = unreadable_reply(ValueError("bad"), body)
    assert (error.code, error.usage, error.service_tier) == ("ValueError", None, None)


@pytest.mark.parametrize(
    ("response", "kind", "code"),
    [
        (error(401, "invalid_api_key"), AuthError, "auth_failed"),
        (error(403), AuthError, "auth_failed"),
        (error(404, "model_not_found"), ModelNotFoundError, "model_not_found"),
        (error(429, "insufficient_quota"), QuotaError, "quota_exhausted"),
        (error(400, "credit_balance_exhausted"), QuotaError, "quota_exhausted"),
        (error(400, None, "invalid_api_key"), AuthError, "auth_failed"),
        (error(429, "rate_limit_exceeded"), TransientError, "RateLimitError"),
        (error(500), TransientError, "InternalServerError"),
        (error(503), TransientError, "InternalServerError"),
        (error(400), LlmResponseError, "BadRequestError"),
        (error(409), LlmResponseError, "ConflictError"),
    ],
)
def test_http_errors(response: httpx2.Response, kind: type[PipelineError], code: str) -> None:
    client, _ = replying(response)
    with pytest.raises(kind) as info:
        OpenAIProvider(client).complete(wig_request())
    assert info.value.code == code


def test_stop_errors_name_the_codes() -> None:
    client, _ = replying(error(429, "insufficient_quota", "insufficient_quota"))
    with pytest.raises(QuotaError) as info:
        OpenAIProvider(client).complete(wig_request())
    assert info.value.detail == "OpenAI unavailable: RateLimitError (insufficient_quota)"
    client, _ = replying(error(403))
    with pytest.raises(AuthError) as auth:
        OpenAIProvider(client).complete(wig_request())
    assert auth.value.detail == "OpenAI unavailable: PermissionDeniedError (no code)"


def test_network_errors() -> None:
    client, _ = replying(httpx2.ReadTimeout("slow"))
    with pytest.raises(LlmTimeoutError) as info:
        OpenAIProvider(client).complete(wig_request())
    assert info.value.code == "APITimeoutError"
    client, _ = replying(httpx2.ConnectError("down"))
    with pytest.raises(TransientError) as down:
        OpenAIProvider(client).complete(wig_request())
    assert down.value.code == "APIConnectionError" and not isinstance(down.value, LlmTimeoutError)


def test_other_status_errors_at_or_above_500_are_transient() -> None:
    request = httpx2.Request("POST", "https://api.example/")
    exc = openai.APIStatusError("odd", response=httpx2.Response(599, request=request), body=None)
    assert isinstance(call_error(exc), TransientError)
    assert error_codes(ValueError("x")) == set()


def test_probe_reports_limits_and_usage() -> None:
    headers = {"x-ratelimit-limit-requests": "500", "x-ratelimit-limit-tokens": "200000"}
    body = reply(text="OK", usage=usage_json(10, 5, 0, 0), tier="flex")
    client, seen = replying(httpx2.Response(200, json=body, headers=headers))
    probe = OpenAIProvider(client).probe("gpt-6-luna", 32)
    assert json.loads(seen[0].content) == {
        "model": "gpt-6-luna",
        "input": "Reply with OK.",
        "max_output_tokens": 32,
    }
    assert (probe.requests_per_min, probe.tokens_per_min, probe.service_tier) == (
        "500",
        "200000",
        "flex",
    )
    assert probe.usage == Usage(10, 0, 0, 5, 0)


def test_probe_failures_stop_the_run() -> None:
    client, _ = replying(error(401, "invalid_api_key"))
    with pytest.raises(AuthError) as auth:
        OpenAIProvider(client).probe("gpt-6-luna", 32)
    assert auth.value.detail == "OpenAI check failed: AuthenticationError (invalid_api_key)"
    client, _ = replying(error(500))
    with pytest.raises(PreflightError) as other:
        OpenAIProvider(client).probe("gpt-6-luna", 32)
    assert other.value.detail == "OpenAI check failed: InternalServerError (no code)"


def test_client_has_no_sdk_retries() -> None:
    client = create_client("sk-test-not-a-key", 120)
    assert client.max_retries == 0 and client.timeout == 120
