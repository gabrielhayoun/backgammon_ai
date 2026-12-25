"""What a call costs: the price of each model's tokens, dated and sourced (BG-82).

:data:`PRICES` holds, per model, the :class:`ModelPrice` in US dollars per million
tokens of the four kinds of tokens a call is billed for: input read in full, output
(thinking included), input written to the cache and input read from the cache.
:func:`cost_usd` prices a call's :class:`~backgammon_ai.llm.client.TokenUsage`. It is
the one place a price is set, shared by the arena's spend guard and the server's
budget (BG-65), and :data:`PRICES_DATED` says when the prices were read. The arena
refuses to run a model that has no price here, so no run spends money it cannot
measure.

The module imports neither provider's SDK nor numpy.

Sources, read on 2026-12-25:

- Anthropic: the repository's Claude API reference (the ``claude-api`` skill, models
  table cached 2026-12-10). A cache write costs 1.25 times the input, Anthropic's
  five-minute rule. The reference does not list Claude Haiku 5.5's cache read: 0.1
  times its input is used, an upper bound. Haiku's price holds for prompts up to
  100,000 tokens, which a decision never reaches.
- OpenAI: ``developers.openai.com/api/docs/pricing``, the standard tier for prompts up
  to 272,000 input tokens, with the 30-minute cache write price.

A reply may name a dated snapshot of the model asked (``gpt-6-luna-2026-03-17``):
:func:`price_of` reads it as its base model.

>>> round(cost_usd("gpt-6-luna", TokenUsage(input_tokens=1000, output_tokens=200)), 6)
0.0002
"""

import contextlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from backgammon_ai.llm.client import TokenUsage
from backgammon_ai.llm.errors import LlmError

__all__ = [
    "PRICES",
    "PRICES_DATED",
    "ModelPrice",
    "TokenUsage",
    "UnknownPriceError",
    "call_cost",
    "cost_usd",
    "price_of",
]

PRICES_DATED: Final = "2026-12-25"
"""The day the prices below were read from their sources."""

_PER: Final = 1_000_000
"""Prices are per this many tokens."""

_SNAPSHOT: Final = re.compile(r"-(?:\d{4}-\d{2}-\d{2}|\d{8})$")
"""The date a provider appends to a model's id to name a snapshot of it."""


class UnknownPriceError(LlmError, LookupError):
    """No price is set for a model: its calls cannot be costed, so it must not run."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelPrice:
    """A model's price, in US dollars per million tokens.

    :param input: Input tokens read in full.
    :param output: Output tokens, thinking included.
    :param cache_write: Input tokens written to the cache.
    :param cache_read: Input tokens read from the cache.
    """

    input: float
    output: float
    cache_write: float
    cache_read: float


# Anthropic: the repository's Claude API reference (the claude-api skill, models table
# cached 2026-12-10); a cache write is 1.25 times the input.
# OpenAI: developers.openai.com/api/docs/pricing, standard tier, up to 272K input
# tokens, read 2026-12-25; its 30-minute cache write price.
PRICES: Final[Mapping[str, ModelPrice]] = MappingProxyType(
    {
        "claude-opus-5-5": ModelPrice(
            input=4.00,
            output=20.00,
            cache_write=5.00,
            cache_read=0.20,
        ),
        "claude-sonnet-5-5": ModelPrice(
            input=2.00,
            output=10.00,
            cache_write=2.50,
            cache_read=0.10,
        ),
        "claude-haiku-5-5": ModelPrice(
            input=0.10,
            output=0.50,
            cache_write=0.125,
            cache_read=0.01,
        ),
        "claude-fable-5-2": ModelPrice(
            input=8.00,
            output=40.00,
            cache_write=10.00,
            cache_read=0.20,
        ),
        "gpt-6.3-astra": ModelPrice(
            input=8.00, output=40.00, cache_write=10.00, cache_read=0.40
        ),
        "gpt-6-luna": ModelPrice(
            input=0.10, output=0.50, cache_write=0.125, cache_read=0.01
        ),
    }
)
"""The prices of the models the arena knows, by model id."""


def price_of(model: str) -> ModelPrice:
    """Return the price of ``model``, or of the model a dated snapshot names.

    :param model: A model id, such as ``claude-opus-5-5`` or ``gpt-6-luna-2026-03-17``.
    :raises UnknownPriceError: If neither the id nor its base model has a price; the
        message names the model and where to set one.
    """
    price = PRICES.get(model) or PRICES.get(_SNAPSHOT.sub("", model))
    if price is None:
        msg = (
            f"no price is set for the model {model!r}: add it to backgammon_ai.llm."
            "pricing.PRICES, from the provider's pricing page, before it runs"
        )
        raise UnknownPriceError(msg)
    return price


def cost_usd(model: str, usage: TokenUsage) -> float:
    """Return what a call's tokens cost, in US dollars.

    :param model: The model id, or a dated snapshot of one.
    :param usage: The tokens of every attempt the call made.
    :raises UnknownPriceError: If no price is set for the model.
    """
    price = price_of(model)
    return (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_write_tokens * price.cache_write
        + usage.cache_read_tokens * price.cache_read
    ) / _PER


def call_cost(model: str, usage: TokenUsage, *, served: str | None = None) -> float:
    """Return what a call cost, pricing the model that served it when it has a price.

    :param model: The model asked.
    :param usage: The tokens of every attempt the call made.
    :param served: The model that answered, when it differs from the one asked (a
        server-side fallback); it is priced when it has a price, else the model asked.
    :raises UnknownPriceError: If no price is set for the model asked.
    """
    price_of(model)
    if served is not None and served != model:
        with contextlib.suppress(UnknownPriceError):
            return cost_usd(served, usage)
    return cost_usd(model, usage)
