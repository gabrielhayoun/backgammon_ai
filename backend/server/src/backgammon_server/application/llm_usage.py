"""A paid model call as the server records it, and the operator's settings (BG-65).

Some bots decide by calling a paid model's API: the three Claude bots and the two
ChatGPT bots (BG-84). Each call is recorded as an :class:`LlmUsage`: when it ended, the
match, the provider, the model and the effort, the tokens it was billed for
(:class:`TokenCounts`), what they cost at the model's list price, and how the call
ended (:data:`CallOutcome`).
The records feed the operator's daily budget; :class:`UsageTotal` sums them per model.

:class:`OperatorSetting` is one of the operator's live settings, stored by key: the
kill switch of every paid model is the key :data:`LLM_KILL_SWITCH`, with the value
``true`` or ``false``.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from backgammon_server.application.ids import MatchId

__all__ = [
    "CALL_OUTCOMES",
    "LLM_KILL_SWITCH",
    "CallOutcome",
    "LlmUsage",
    "OperatorSetting",
    "TokenCounts",
    "UsageTotal",
]

type CallOutcome = Literal[
    "played",
    "refusal",
    "max_tokens",
    "invalid_reply",
    "out_of_range",
    "timeout",
    "api_error",
    "deadline",
    "cancelled",
]
"""How a call ended: ``played`` when the model's play stood; one of the agent's
fallback reasons when the fallback played instead (``refusal`` to ``api_error``,
ADR-014); ``deadline`` when the seat's deadline passed and the call was dropped;
``cancelled`` when the call was stopped in flight, as at a shutdown."""

CALL_OUTCOMES: Final[tuple[CallOutcome, ...]] = (
    "played",
    "refusal",
    "max_tokens",
    "invalid_reply",
    "out_of_range",
    "timeout",
    "api_error",
    "deadline",
    "cancelled",
)
"""Every outcome a record may hold, in the order :data:`CallOutcome` lists them."""

LLM_KILL_SWITCH: Final = "llm_kill_switch"
"""The key of the kill switch of every paid model among the operator's settings."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenCounts:
    """The tokens a call was billed for, over all its attempts.

    :param input: Input tokens read in full.
    :param output: Output tokens, thinking included.
    :param cache_write: Input tokens written to the cache.
    :param cache_read: Input tokens read from the cache.
    """

    input: int = 0
    output: int = 0
    cache_write: int = 0
    cache_read: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmUsage:
    """One paid model call: what it cost, and how it ended.

    :param recorded_at: When the call ended, or was dropped.
    :param provider: Who serves the model, such as ``anthropic``.
    :param model: The model that answered, or the one asked when nothing came back.
    :param cost_usd: What the call cost at the model's list price, in US dollars; for a
        call whose tokens are unknown, the most it could have cost.
    :param outcome: How the call ended.
    :param match_id: The match the call decided for; ``None`` outside a match.
    :param effort: The effort it was made at, for a model that takes one.
    :param tokens: The tokens it was billed for; ``None`` when nothing came back.
    :param latency_ms: How many milliseconds the call took, retries included; ``None``
        for a call that was dropped.
    :raises ValueError: If the cost is negative or not a number.
    """

    recorded_at: datetime
    provider: str
    model: str
    cost_usd: float
    outcome: CallOutcome
    match_id: MatchId | None = None
    effort: str | None = None
    tokens: TokenCounts | None = None
    latency_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a cost that no call can have."""
        if not self.cost_usd >= 0:
            msg = f"a call costs zero or more US dollars, not {self.cost_usd}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageTotal:
    """The calls to one model over a span of time, and what they cost.

    :param provider: Who serves the model.
    :param model: The model.
    :param calls: How many calls were recorded.
    :param cost_usd: What they cost, in US dollars.
    """

    provider: str
    model: str
    calls: int
    cost_usd: float


@dataclass(frozen=True, slots=True, kw_only=True)
class OperatorSetting:
    """One of the operator's live settings, and when it was last set.

    :param key: Its name, such as :data:`LLM_KILL_SWITCH`.
    :param value: Its value, as text.
    :param updated_at: When the operator last set it.
    """

    key: str
    value: str
    updated_at: datetime
