"""OpenAI Responses API through the official SDK, with structured output (no tools, not stored).

The SDK's own retries are off: `calls` retries and counts every attempt, because an attempt that
timed out may still be billed.
"""

import json
from typing import Any

import openai

from openleadscore.core.errors import (
    AuthError,
    ModelNotFoundError,
    PipelineError,
    QuotaError,
    StopRunError,
    TransientError,
)
from openleadscore.enrich.fit.llm.provider import (
    LlmRequest,
    LlmResponse,
    LlmResponseError,
    LlmTimeoutError,
    PreflightError,
    ProbeResponse,
    UnreadableReplyError,
    Usage,
)

QUOTA_CODES = frozenset({"insufficient_quota", "credit_balance_exhausted"})
AUTH_CODES = frozenset({"invalid_api_key"})
PROBE_INPUT = "Reply with OK."
_TRANSIENT = (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError)


def create_client(api_key: str, timeout_seconds: float) -> openai.OpenAI:
    """A client with a timeout and without SDK retries."""
    return openai.OpenAI(api_key=api_key, timeout=timeout_seconds, max_retries=0)


class OpenAIProvider:
    def __init__(self, client: openai.OpenAI) -> None:
        self._client = client

    def complete(self, request: LlmRequest) -> LlmResponse:
        tier = {"service_tier": request.service_tier} if request.service_tier else {}
        try:
            raw = self._client.responses.with_raw_response.parse(
                model=request.model,
                instructions=request.instructions,
                input=request.user_input,
                text_format=request.response_model,
                reasoning={"effort": request.reasoning_effort},  # type: ignore[arg-type]
                max_output_tokens=request.max_output_tokens,
                store=False,
                **tier,  # type: ignore[arg-type]
            )
        except Exception as exc:
            raise call_error(exc) from exc
        try:
            response = raw.parse()
        except Exception as exc:
            raise unreadable_reply(exc, raw.http_response.content) from exc
        return LlmResponse(
            parsed=response.output_parsed,
            served_model=getattr(response, "model", None),
            service_tier=getattr(response, "service_tier", None),
            usage=usage_of(response),
        )

    def probe(self, model: str, max_output_tokens: int) -> ProbeResponse:
        """A tiny call: is the key valid, can it use the model, what are the rate limits?"""
        try:
            raw = self._client.responses.with_raw_response.create(
                model=model, input=PROBE_INPUT, max_output_tokens=max_output_tokens
            )
            response = raw.parse()
        except Exception as exc:
            stop = stop_error(exc, "OpenAI check failed")
            raise stop or PreflightError(
                "preflight_failed", _stop_detail(exc, "OpenAI check failed")
            ) from exc
        return ProbeResponse(
            served_model=getattr(response, "model", None),
            service_tier=getattr(response, "service_tier", None),
            usage=usage_of(response),
            requests_per_min=raw.headers.get("x-ratelimit-limit-requests"),
            tokens_per_min=raw.headers.get("x-ratelimit-limit-tokens"),
        )


def error_codes(exc: Exception) -> set[str]:
    """The `code` and `type` the API returned with an error."""
    return {str(v) for v in (getattr(exc, "code", None), getattr(exc, "type", None)) if v}


def stop_error(exc: Exception, prefix: str = "OpenAI unavailable") -> StopRunError | None:
    """The run-stopping error for `exc`, or None: no credit, bad key or permission, no model."""
    codes = error_codes(exc)
    detail = _stop_detail(exc, prefix)
    if codes & QUOTA_CODES:
        return QuotaError("quota_exhausted", detail)
    if codes & AUTH_CODES or isinstance(
        exc, openai.AuthenticationError | openai.PermissionDeniedError
    ):
        return AuthError("auth_failed", detail)
    if isinstance(exc, openai.NotFoundError):
        return ModelNotFoundError("model_not_found", detail)
    return None


def call_error(exc: Exception) -> PipelineError:
    """The typed error for an exception raised by one call."""
    stop = stop_error(exc)
    if stop is not None:
        return stop
    name, detail = type(exc).__name__, str(exc)[:300]
    if isinstance(exc, openai.APITimeoutError):
        return LlmTimeoutError(name, detail)
    if isinstance(exc, _TRANSIENT) or (
        isinstance(exc, openai.APIStatusError) and exc.status_code >= 500
    ):
        return TransientError(name, detail)
    return LlmResponseError(name, detail)


def unreadable_reply(exc: Exception, body: bytes) -> UnreadableReplyError:
    """A reply the SDK could not parse, with the usage and tier read from its raw JSON body."""
    try:
        reply = json.loads(body)
    except ValueError:
        reply = None
    reply = reply if isinstance(reply, dict) else {}
    given = reply.get("usage")
    usage = Usage(**_usage_fields(given)) if isinstance(given, dict) else None
    tier = reply.get("service_tier") if isinstance(reply.get("service_tier"), str) else None
    return UnreadableReplyError(type(exc).__name__, str(exc)[:300], usage, tier)


def _usage_fields(usage: dict[str, Any]) -> dict[str, int]:
    given = usage.get("input_tokens_details") or {}
    produced = usage.get("output_tokens_details") or {}
    return {
        "input_tokens": int(usage.get("input_tokens") or 0),
        "cached_tokens": int(given.get("cached_tokens") or 0),
        "cache_write_tokens": int(given.get("cache_write_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "reasoning_tokens": int(produced.get("reasoning_tokens") or 0),
    }


def _stop_detail(exc: Exception, prefix: str) -> str:
    codes = ", ".join(sorted(error_codes(exc))) or "no code"
    return f"{prefix}: {type(exc).__name__} ({codes})"


def usage_of(response: Any) -> Usage | None:
    """Token usage of a reply; None when the reply has none."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    given = getattr(usage, "input_tokens_details", None)
    produced = getattr(usage, "output_tokens_details", None)
    return Usage(
        input_tokens=usage.input_tokens or 0,
        cached_tokens=getattr(given, "cached_tokens", 0) or 0,
        cache_write_tokens=getattr(given, "cache_write_tokens", 0) or 0,
        output_tokens=usage.output_tokens or 0,
        reasoning_tokens=getattr(produced, "reasoning_tokens", 0) or 0,
    )
