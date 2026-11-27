"""Fake OpenAI replies and providers for LLM tests. No network: the SDK client gets a mock
transport. All content is fictional."""

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx2
import openai

from openleadscore.enrich.fit.llm.calls import Pricing
from openleadscore.enrich.fit.llm.cost import load_prices
from openleadscore.enrich.fit.llm.prompt import load_prompt_files
from openleadscore.enrich.fit.llm.provider import (
    LlmRequest,
    LlmResponse,
    ProbeResponse,
    Usage,
)
from openleadscore.enrich.fit.llm.response import response_model
from support import WIG_PATH, wig

ON = date(2026, 11, 18)
PRICING = Pricing(load_prices(), ON, None)

ANSWER: dict[str, Any] = {
    "business_type": {
        "value": "wig_specialist",
        "confidence": 0.9,
        "evidence": [{"quote": "We fit human hair wigs.", "url": "https://shop.example/"}],
    },
    "market_positioning": {"value": "neutral", "confidence": 0.8, "evidence": []},
    "competitor_brands": [
        {
            "brand": "Jon Renau",
            "confidence": 0.9,
            "evidence": [{"quote": "Jon Renau wigs", "url": "https://shop.example/brands"}],
        }
    ],
    "association": {
        "is_member": True,
        "association_name": "American Hair Loss Council",
        "confidence": 0.9,
        "evidence": [{"quote": "Member of the AHLC", "url": "https://shop.example/about"}],
    },
    "competitor_site": {
        "is_competitor_site": False,
        "manufacturer": None,
        "confidence": 0.9,
        "evidence": [],
    },
    "rationale": "A wig studio.",
}


def reply(
    text: str | None = None,
    *,
    usage: dict[str, Any] | None = None,
    tier: str | None = "default",
    model: str = "gpt-6-luna-2026-10-01",
    refusal: bool = False,
) -> dict[str, Any]:
    """A Responses API body; `text` defaults to ANSWER as JSON."""
    content = (
        {"type": "refusal", "refusal": "I cannot help."}
        if refusal
        else {
            "type": "output_text",
            "text": json.dumps(ANSWER) if text is None else text,
            "annotations": [],
        }
    )
    body: dict[str, Any] = {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": model,
        "status": "completed",
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [content],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
    }
    if tier is not None:
        body["service_tier"] = tier
    if usage is not None:
        body["usage"] = usage
    return body


def usage_json(
    input_tokens: int = 1000, output_tokens: int = 200, cached: int = 0, reasoning: int = 50
) -> dict[str, Any]:
    return {
        "input_tokens": input_tokens,
        "input_tokens_details": {"cached_tokens": cached},
        "output_tokens": output_tokens,
        "output_tokens_details": {"reasoning_tokens": reasoning},
        "total_tokens": input_tokens + output_tokens,
    }


def client(handler: Callable[[httpx2.Request], httpx2.Response]) -> openai.OpenAI:
    transport = httpx2.MockTransport(handler)
    return openai.OpenAI(
        api_key="sk-test-not-a-key", max_retries=0, http_client=httpx2.Client(transport=transport)
    )


def replying(*responses: httpx2.Response | Exception) -> tuple[openai.OpenAI, list[httpx2.Request]]:
    """A client answering each request with the next response (or raising the exception)."""
    queue: Iterator[httpx2.Response | Exception] = iter(responses)
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        item = next(queue)
        if isinstance(item, Exception):
            raise item
        return item

    return client(handle), seen


def wig_request(user_input: str = "Domain being researched: shop.example") -> LlmRequest:
    ruleset = wig()
    assert ruleset.llm is not None
    files = load_prompt_files(WIG_PATH.parent, ruleset)
    return LlmRequest(
        model="gpt-6-luna",
        instructions=files.instructions,
        user_input=user_input,
        response_model=response_model(ruleset.llm.response, ruleset.fit_fields),
        reasoning_effort="low",
        max_output_tokens=4000,
    )


@dataclass
class FakeProvider:
    """Returns or raises the given outcomes in order; records requests."""

    outcomes: list[LlmResponse | Exception]
    probe_reply: ProbeResponse | Exception | None = None
    requests: list[LlmRequest] = field(default_factory=list)

    def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def probe(self, model: str, max_output_tokens: int) -> ProbeResponse:
        assert self.probe_reply is not None
        if isinstance(self.probe_reply, Exception):
            raise self.probe_reply
        return self.probe_reply


def parsed_reply(
    usage: Usage | None = None, tier: str | None = "default", answer: dict[str, Any] | None = None
) -> LlmResponse:
    model = wig_request().response_model
    return LlmResponse(
        parsed=model.model_validate(ANSWER if answer is None else answer),
        served_model="gpt-6-luna-2026-10-01",
        service_tier=tier,
        usage=usage,
    )
