"""What the server counts and times, as a port: the metrics of BG-74 (ADR-018).

The use cases, the delivery layer and the composition root record what happens through
:class:`Metrics`, and the endpoint serves what was recorded through
:class:`MetricsExposition`; neither knows a metrics library (ADR-002). The adapter in
:mod:`backgammon_server.infrastructure.metrics` writes the Prometheus format.

- :class:`Metrics` is what the server records as it happens: a request, a socket, a
  command, a decision, a paid call, an exhibition. Its methods never block and never
  raise, and take only values from sets that the code bounds: ADR-018's rule on label
  cardinality (no id, session, token, address or path is ever passed), which the adapter
  enforces again for the few values a client or a provider could choose.
- :class:`Sample` is what is not an event but a level, read when the metrics are
  scraped: whether the database answers, the sessions, the pools, the day's spend
  (:data:`Sampler`).
- :data:`NO_METRICS` records nothing: the default of everything that records, so a
  server with the metrics off, and every test that does not look, pays one call.

>>> NO_METRICS.command_applied("RollDice", repeated=False)
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final, Literal, Protocol

from backgammon_server.application.llm_usage import LlmUsage

__all__ = [
    "FALLBACK_REASONS",
    "NO_METRICS",
    "Metrics",
    "MetricsExposition",
    "PoolSample",
    "Sample",
    "Sampler",
    "SocketKind",
]

type SocketKind = Literal["player", "watcher", "bot"]
"""What an open socket is: a participant's, a watcher's of an exhibition, or a bot's."""

FALLBACK_REASONS: Final = frozenset(
    {
        # The process pool's failures.
        "deadline",
        "worker_lost",
        "policy_failed",
        "pool_closed",
        "pool_error",
        # A paid model's call that did not stand.
        "refusal",
        "max_tokens",
        "invalid_reply",
        "out_of_range",
        "timeout",
        "api_error",
        # A paid model that may not be called.
        "no_api_key",
        "switched_off",
        "budget_spent",
        "not_configured",
        "agent_failed",
    }
)
"""Why a fallback decided, as the agents report it (ADR-012, ADR-014): the only values a
metric's ``reason`` takes; any other is counted as ``other``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PoolSample:
    """How loaded one process pool is.

    :param kind: Whose pool: ``guests`` for the guests' matches, ``arena`` for the
        exhibitions.
    :param workers: How many worker processes it has.
    :param busy: How many of them run a decision.
    :param queued: How many decisions wait for a worker.
    """

    kind: Literal["guests", "arena"]
    workers: int
    busy: int
    queued: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Sample:
    """The levels read at one scrape; ``None`` where a reading failed.

    :param storage: Where the server keeps its data.
    :param database_up: Whether the database answered within the health check's time.
    :param sessions: The live match sessions.
    :param exhibitions: The exhibitions in progress in this process.
    :param pools: Each process pool's load.
    :param llm_budget_usd: The day's cap on paid calls, in US dollars.
    :param llm_spent_usd: What the UTC day's paid calls cost so far; ``None`` when the
        spend could not be read.
    """

    storage: Literal["memory", "postgresql"]
    database_up: bool
    sessions: int
    exhibitions: int
    pools: tuple[PoolSample, ...] = ()
    llm_budget_usd: float
    llm_spent_usd: float | None = None


type Sampler = Callable[[], Awaitable[Sample]]
"""Reads the levels now; the composition root builds it over what it wires."""


class Metrics(Protocol):
    """What the server records as it happens; every method is quick and never raises."""

    def request(self, *, method: str, route: str, status: int, seconds: float) -> None:
        """Record a finished HTTP request.

        :param method: Its method.
        :param route: The route's template; ``unmatched`` for a path no route took.
        :param status: The status of the answer; 0 when nothing was answered.
        :param seconds: How long it took.
        """

    def socket_opened(self, kind: SocketKind) -> None:
        """Record a socket that opened."""

    def socket_closed(self, kind: SocketKind, code: int) -> None:
        """Record a socket that closed, with the code it closed with."""

    def command_applied(self, action: str, *, repeated: bool) -> None:
        """Record a command carried out, or answered as the repeat of one that was.

        :param action: The action's type name, such as ``RollDice``.
        :param repeated: Whether the match had recorded the command already.
        """

    def command_refused(self, error_code: str) -> None:
        """Record a command refused, with the wire's error code."""

    def bot_decided(self, bot_id: str, seconds: float, *, fallback: str | None) -> None:
        """Record a decision of a built-in bot.

        :param bot_id: The bot.
        :param seconds: How long the agent took, an exhibition's pace excluded.
        :param fallback: Why a fallback decided instead; ``None`` when none did.
        """

    def llm_call(self, usage: LlmUsage) -> None:
        """Record a paid model's call: its outcome, its tokens and its cost."""

    def exhibition_started(self, *, paid: bool) -> None:
        """Record an exhibition that started, with whether a paid model plays in it."""

    def exhibition_finished(self) -> None:
        """Record an exhibition that ended."""


class MetricsExposition(Protocol):
    """What the endpoint serves: the metrics as they stand, in their text format."""

    @property
    def content_type(self) -> str:
        """The ``Content-Type`` of :meth:`render`'s bytes."""

    async def render(self) -> bytes:
        """Read the levels, and return every metric in the text format."""


class _NoMetrics:
    """The metrics of a server that keeps none: every record is a no-op."""

    __slots__ = ()

    def request(self, *, method: str, route: str, status: int, seconds: float) -> None:
        """Record nothing."""

    def socket_opened(self, kind: SocketKind) -> None:
        """Record nothing."""

    def socket_closed(self, kind: SocketKind, code: int) -> None:
        """Record nothing."""

    def command_applied(self, action: str, *, repeated: bool) -> None:
        """Record nothing."""

    def command_refused(self, error_code: str) -> None:
        """Record nothing."""

    def bot_decided(self, bot_id: str, seconds: float, *, fallback: str | None) -> None:
        """Record nothing."""

    def llm_call(self, usage: LlmUsage) -> None:
        """Record nothing."""

    def exhibition_started(self, *, paid: bool) -> None:
        """Record nothing."""

    def exhibition_finished(self) -> None:
        """Record nothing."""


NO_METRICS: Final[Metrics] = _NoMetrics()
"""Records nothing: what a collaborator records to when it is given no metrics."""
