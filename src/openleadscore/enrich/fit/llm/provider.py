"""The LLM provider contract (ARCHITECTURE section 6) and the errors a call can end with.

A provider sends one request and either returns the parsed answer with its usage or raises a typed
error: `StopRunError` subclasses (`AuthError`, `QuotaError`, `ModelNotFoundError`) stop the run;
`TransientError` (`LlmTimeoutError` for a timeout) may be retried; `LlmResponseError` (a rejected
request) and `UnreadableReplyError` (a billed reply whose answer cannot be parsed) are not retried.
Retries, cost and budget are the caller's job.
"""

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

from openleadscore.core.errors import PipelineError, StopRunError, TransientError


class LlmTimeoutError(TransientError):
    """No reply in time. The provider may still bill the request."""


class LlmResponseError(PipelineError):
    """The request was rejected or the reply could not be read; retrying will not help."""


class UnreadableReplyError(LlmResponseError):
    """The provider answered (and billed) but the answer could not be parsed, for example JSON cut
    at the output-token limit. Carries the reply's usage and tier so the cost can be counted."""

    def __init__(
        self, code: str, detail: str | None, usage: "Usage | None", service_tier: str | None
    ) -> None:
        super().__init__(code, detail)
        self.usage = usage
        self.service_tier = service_tier


class PreflightError(StopRunError):
    """The probe call before a run failed for a reason that is not a typed stop."""


@dataclass(frozen=True)
class Usage:
    """Tokens billed for one reply. `output_tokens` includes `reasoning_tokens`."""

    input_tokens: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass(frozen=True)
class LlmRequest:
    model: str
    instructions: str
    user_input: str
    response_model: type[BaseModel]
    reasoning_effort: str
    max_output_tokens: int
    service_tier: str | None = None


@dataclass(frozen=True)
class LlmResponse:
    """`parsed` is None when the model refused or gave no answer; `served_model` and
    `service_tier` are what the provider reports, which may differ from what was asked."""

    parsed: BaseModel | None
    served_model: str | None
    service_tier: str | None
    usage: Usage | None


@dataclass(frozen=True)
class ProbeResponse:
    """Reply to the preflight probe, with the account's rate limits."""

    served_model: str | None
    service_tier: str | None
    usage: Usage | None
    requests_per_min: str | None
    tokens_per_min: str | None


class LLMProvider(Protocol):
    def complete(self, request: LlmRequest) -> LlmResponse: ...

    def probe(self, model: str, max_output_tokens: int) -> ProbeResponse: ...
