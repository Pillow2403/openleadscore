"""Cost of LLM calls from the usage in each reply, with a dated price table (`prices.yaml`)."""

from datetime import date
from importlib import resources
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, NonNegativeFloat, PositiveInt

from openleadscore.core.errors import StopRunError
from openleadscore.enrich.fit.llm.provider import Usage

CHARS_PER_TOKEN = 4
"""Rough token estimate before a call; real counts come from the reply's usage."""


class NoPriceError(StopRunError):
    """The model, or the call date, has no price: the run cannot be budgeted."""


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TokenPrices(_Strict):
    """USD per 1 million tokens."""

    input: NonNegativeFloat
    cached_input: NonNegativeFloat
    cache_write: NonNegativeFloat
    output: NonNegativeFloat


class PriceList(_Strict):
    effective_from: date
    tiers: dict[str, TokenPrices] = Field(min_length=1)


class PriceTable(_Strict):
    long_context_input_tokens: PositiveInt
    tier_aliases: dict[str, str] = Field(default_factory=dict)
    models: dict[str, tuple[PriceList, ...]]

    def prices(
        self, model: str, tier: str | None, input_tokens: int, on: date, requested_tier: str | None
    ) -> TokenPrices:
        """Prices of one call. `tier` is the reply's tier; when the reply has none, the requested
        tier; when that is unknown too, or missing from the list, the most expensive tier."""
        tiers = self._list(model, on).tiers
        name = tier or requested_tier or ""
        name = self.tier_aliases.get(name, name)
        if name not in tiers:
            short = [key for key in tiers if not key.endswith("_long")]
            name = max(short, key=lambda key: tiers[key].output)
        long_name = f"{name}_long"
        if input_tokens > self.long_context_input_tokens and long_name in tiers:
            return tiers[long_name]
        return tiers[name]

    def _list(self, model: str, on: date) -> PriceList:
        lists = [entry for entry in self.models.get(model, ()) if entry.effective_from <= on]
        if not lists:
            raise NoPriceError("no_price", f"no price for model {model!r} on {on.isoformat()}")
        return max(lists, key=lambda entry: entry.effective_from)


def load_prices(path: Path | None = None) -> PriceTable:
    """The price table shipped with openleadscore, or the one at `path`."""
    if path is None:
        text = resources.files(__package__).joinpath("prices.yaml").read_text(encoding="utf-8")
    else:
        text = path.read_text(encoding="utf-8")
    return PriceTable.model_validate(yaml.safe_load(text))


def call_cost(prices: TokenPrices, usage: Usage) -> float:
    """USD of one reply. Input splits into cache reads, cache writes and the rest; output tokens
    include reasoning tokens, unless the reply reports more reasoning than output (then both
    count, so the cost is not under-estimated)."""
    output = usage.output_tokens
    if usage.reasoning_tokens > usage.output_tokens:
        output += usage.reasoning_tokens
    fresh = max(usage.input_tokens - usage.cached_tokens - usage.cache_write_tokens, 0)
    total = (
        fresh * prices.input
        + usage.cached_tokens * prices.cached_input
        + usage.cache_write_tokens * prices.cache_write
        + output * prices.output
    )
    return total / 1_000_000


def estimate_tokens(text: str) -> int:
    """Tokens of `text`, rounded up, at CHARS_PER_TOKEN characters per token."""
    return -(-len(text) // CHARS_PER_TOKEN)


EXPECTED_OUTPUT_TOKENS = 416
"""Mean output tokens per call, reasoning included, used for the expected cost.

Source: the first live run, f97811f7 (2026-11-21; gpt-6-luna, reasoning effort low, the
wig_wholesale prompt): 3,741 output tokens over 9 calls.
"""


def expected_cost(
    prices: TokenPrices, prompt_tokens: int, shared_tokens: int, runs: int, output_tokens: int
) -> float:
    """Likely cost of the `runs` calls of one domain with the provider's prompt cache.

    The first call reads the `shared_tokens` prefix (the instructions, the same for every domain)
    from the cache and writes the rest; the next calls read the whole prompt from the cache. This
    is how the calls of run f97811f7 were billed. The first domain of a run also writes the shared
    prefix once, which this leaves out (about 0.0006 USD for the wig_wholesale instructions).
    """
    shared = min(shared_tokens, prompt_tokens)
    first = shared * prices.cached_input + (prompt_tokens - shared) * prices.cache_write
    later = (runs - 1) * prompt_tokens * prices.cached_input
    return (first + later + runs * output_tokens * prices.output) / 1_000_000


def estimated_cost(prices: TokenPrices, prompt_tokens: int, output_tokens: int) -> float:
    """Upper estimate of one call: every input token at the higher of the input and cache-write
    prices (no cache assumed)."""
    return (
        prompt_tokens * max(prices.input, prices.cache_write) + output_tokens * prices.output
    ) / 1_000_000
