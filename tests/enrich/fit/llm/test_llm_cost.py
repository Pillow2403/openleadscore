from datetime import date
from pathlib import Path

import pytest

from openleadscore.enrich.fit.llm.calls import Pricing
from openleadscore.enrich.fit.llm.cost import (
    EXPECTED_OUTPUT_TOKENS,
    NoPriceError,
    PriceTable,
    TokenPrices,
    call_cost,
    estimate_tokens,
    estimated_cost,
    expected_cost,
    load_prices,
)
from openleadscore.enrich.fit.llm.provider import Usage

ON = date(2026, 11, 18)
TABLE = load_prices()


def price(
    model: str = "gpt-6-luna",
    tier: str | None = None,
    tokens: int = 10,
    requested: str | None = None,
) -> TokenPrices:
    return TABLE.prices(model, tier, tokens, ON, requested)


def test_reply_tier_then_requested_tier_then_most_expensive() -> None:
    assert price(tier="flex").output == 0.25
    assert price(tier=None, requested="flex").output == 0.25
    assert price(tier="fast").output == 1.00  # alias of priority
    assert price(tier="auto").output == 0.50  # alias of default
    assert price(tier=None).output == 1.00  # unknown tier: most expensive (priority)
    assert price(tier="unheard-of").output == 1.00
    assert price("gpt-5-mini", tier="flex").output == 2.00


def test_long_context_prices() -> None:
    assert price(tier="default", tokens=272_000).output == 0.50
    assert price(tier="default", tokens=272_001).output == 0.75
    assert price("gpt-5-mini", tier="default", tokens=300_000).output == 2.00


def test_prices_by_date() -> None:
    lists = {
        "m": [
            {
                "effective_from": "2026-01-01",
                "tiers": {
                    "default": {"input": 1, "cached_input": 0, "cache_write": 1, "output": 1}
                },
            },
            {
                "effective_from": "2026-06-01",
                "tiers": {
                    "default": {"input": 2, "cached_input": 0, "cache_write": 2, "output": 2}
                },
            },
        ]
    }
    table = PriceTable.model_validate({"long_context_input_tokens": 10, "models": lists})
    assert table.prices("m", "default", 1, date(2026, 5, 31), None).input == 1
    assert table.prices("m", "default", 1, date(2026, 6, 1), None).input == 2
    with pytest.raises(NoPriceError, match="no price for model 'm' on 2025-12-31"):
        table.prices("m", "default", 1, date(2025, 12, 31), None)
    with pytest.raises(NoPriceError):
        TABLE.prices("gpt-unknown", None, 1, ON, None)


def test_call_cost() -> None:
    p = TokenPrices(input=1.0, cached_input=0.1, cache_write=2.0, output=10.0)
    usage = Usage(
        input_tokens=1000,
        cached_tokens=200,
        cache_write_tokens=100,
        output_tokens=50,
        reasoning_tokens=20,
    )
    assert call_cost(p, usage) == (700 * 1.0 + 200 * 0.1 + 100 * 2.0 + 50 * 10.0) / 1_000_000
    more_reasoning = Usage(input_tokens=10, output_tokens=5, reasoning_tokens=8)
    assert call_cost(p, more_reasoning) == (10 * 1.0 + 13 * 10.0) / 1_000_000
    assert call_cost(p, Usage(input_tokens=5, cached_tokens=9)) == 9 * 0.1 / 1_000_000


def test_estimates() -> None:
    assert [estimate_tokens(t) for t in ("", "a", "abcd", "abcde")] == [0, 1, 1, 2]
    p = TokenPrices(input=1.0, cached_input=0.1, cache_write=2.0, output=10.0)
    assert estimated_cost(p, 100, 10) == (100 * 2.0 + 10 * 10.0) / 1_000_000


def test_expected_cost_reads_the_shared_prefix_then_the_whole_prompt_from_the_cache() -> None:
    p = TokenPrices(input=1.0, cached_input=0.1, cache_write=2.0, output=10.0)
    first = 300 * 0.1 + 700 * 2.0
    later = 2 * 1000 * 0.1
    assert expected_cost(p, 1000, 300, 3, 40) == (first + later + 3 * 40 * 10.0) / 1_000_000
    assert expected_cost(p, 100, 300, 1, 0) == 100 * 0.1 / 1_000_000


# Fictional domains with the structure of a real run: the first call reads the shared
# instructions from the cache and writes the rest, the next two read everything; the chars/4
# token estimate is a little off the real counts in both directions.
FICTIONAL_DOMAINS = [
    # (estimated prompt tokens, real prompt tokens, output tokens of the three calls)
    (19_000, 21_400, (360, 350, 420)),
    (15_000, 14_000, (450, 360, 480)),
    (13_900, 13_300, (540, 500, 280)),
]
SHARED_ESTIMATE, SHARED_REAL = 3_500, 4_800


def test_expected_cost_is_close_to_a_run_billed_with_the_prompt_cache() -> None:
    pricing = Pricing(TABLE, ON, "default")
    prices = price(tier="default")
    actual = expected = upper = 0.0
    for estimated, real, outputs in FICTIONAL_DOMAINS:
        first = Usage(
            input_tokens=real,
            cached_tokens=SHARED_REAL,
            cache_write_tokens=real - SHARED_REAL,
            output_tokens=outputs[0],
        )
        later = [Usage(input_tokens=real, cached_tokens=real, output_tokens=n) for n in outputs[1:]]
        actual += sum(call_cost(prices, usage) for usage in (first, *later))
        expected += pricing.expected("gpt-6-luna", estimated, SHARED_ESTIMATE, 3)
        upper += 3 * pricing.estimate("gpt-6-luna", estimated, 1200)
    assert abs(expected - actual) / actual < 0.25
    assert upper > 2 * actual


def test_expected_cost_uses_the_requested_tier() -> None:
    asked = Pricing(TABLE, ON, "default").expected("gpt-6-luna", 10_000, 3_000, 3)
    unknown = Pricing(TABLE, ON, None).expected("gpt-6-luna", 10_000, 3_000, 3)
    assert unknown == pytest.approx(2 * asked)
    assert asked == pytest.approx(
        expected_cost(price(tier="default"), 10_000, 3_000, 3, EXPECTED_OUTPUT_TOKENS)
    )


def test_load_prices_from_a_file(tmp_path: Path) -> None:
    path = tmp_path / "p.yaml"
    path.write_text("long_context_input_tokens: 5\nmodels: {}\n", encoding="utf-8")
    assert load_prices(path) == PriceTable(long_context_input_tokens=5, models={})
