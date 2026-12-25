"""The price table: what a call costs, from its tokens and its model."""

import subprocess
import sys

import pytest

from backgammon_ai.llm.client import TokenUsage
from backgammon_ai.llm.errors import LlmError
from backgammon_ai.llm.pricing import (
    PRICES,
    PRICES_DATED,
    ModelPrice,
    UnknownPriceError,
    call_cost,
    cost_usd,
    price_of,
)

MILLION = TokenUsage(
    input_tokens=1_000_000,
    output_tokens=1_000_000,
    cache_write_tokens=1_000_000,
    cache_read_tokens=1_000_000,
)


@pytest.mark.parametrize(
    ("model", "total"),
    [
        ("claude-opus-5-5", 4.00 + 20.00 + 5.00 + 0.20),
        ("claude-sonnet-5-5", 2.00 + 10.00 + 2.50 + 0.10),
        ("claude-haiku-5-5", 0.10 + 0.50 + 0.125 + 0.01),
        ("claude-fable-5-2", 8.00 + 40.00 + 10.00 + 0.20),
        ("gpt-6.3-astra", 8.00 + 40.00 + 10.00 + 0.40),
        ("gpt-6-luna", 0.10 + 0.50 + 0.125 + 0.01),
    ],
)
def test_a_million_of_each_kind_of_token_costs_the_sum_of_the_prices(
    model: str, total: float
) -> None:
    assert cost_usd(model, MILLION) == pytest.approx(total)


def test_every_kind_of_token_is_priced_for_every_model_and_the_prices_are_dated() -> (
    None
):
    assert PRICES_DATED == "2026-12-25"
    for model, price in PRICES.items():
        assert isinstance(price, ModelPrice), model
        assert min(price.input, price.output, price.cache_write, price.cache_read) > 0


def test_a_call_with_no_tokens_costs_nothing() -> None:
    assert cost_usd("gpt-6-luna", TokenUsage()) == 0.0


def test_a_dated_snapshot_is_priced_as_its_base_model() -> None:
    assert price_of("gpt-6-luna-2026-03-17") is PRICES["gpt-6-luna"]
    assert price_of("claude-haiku-5-5-20260301") is PRICES["claude-haiku-5-5"]


def test_the_model_served_is_priced_when_it_is_known() -> None:
    usage = TokenUsage(input_tokens=1_000_000)

    assert call_cost("claude-opus-5-5", usage, served="claude-haiku-5-5") == (
        pytest.approx(0.10)
    )


def test_an_unpriced_served_model_is_priced_as_the_model_asked() -> None:
    usage = TokenUsage(input_tokens=1_000_000)

    assert call_cost("claude-opus-5-5", usage, served="claude-other-9") == (
        pytest.approx(4.0)
    )


def test_an_unknown_model_has_no_price_and_the_error_names_it() -> None:
    with pytest.raises(UnknownPriceError, match="claude-other-9") as error:
        price_of("claude-other-9")

    assert isinstance(error.value, LlmError)
    assert isinstance(error.value, LookupError)
    assert "pricing" in str(error.value)


def test_an_unknown_model_cannot_be_costed() -> None:
    with pytest.raises(UnknownPriceError):
        cost_usd("claude-other-9", MILLION)


def test_the_prices_and_the_agent_import_without_either_sdk() -> None:
    code = (
        "import sys\n"
        "sys.modules['anthropic'] = None\n"
        "sys.modules['openai'] = None\n"
        "from backgammon_ai.llm import cost_usd, price_of\n"
        "from backgammon_ai.llm.agent import ClaudeAgent, OpenAIAgent\n"
        "from backgammon_ai.llm.client import TokenUsage\n"
        "from backgammon_ai.llm.pricing import PRICES, ModelPrice\n"
        "usage = TokenUsage(input_tokens=1_000_000, cache_read_tokens=1_000_000)\n"
        "print(cost_usd('claude-opus-5-5', usage), len(PRICES))\n"
    )

    finished = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert finished.stdout.split() == ["4.2", "6"]
