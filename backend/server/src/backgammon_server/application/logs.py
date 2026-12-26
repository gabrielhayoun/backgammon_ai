"""What a log line says and which request, socket, match and command it belongs to.

The server writes structured logs (BG-73, ADR-018): every line is one event with a
stable name and stable field names, and the ids of whatever it happened in. This
module is the application's half of that, with no dependency, so every layer may use
it:

- :func:`event` builds the ``extra`` of a logging call, so that a call says its event
  and its fields in types ``mypy`` checks: an unknown event or field name is a type
  error. The set of names is the contract of ADR-018 and the operator's page, and a
  test keeps the two in step with the code.
- :class:`Correlation` and its context variable hold the ids that a line carries
  without the caller passing them: the request, the socket connection, the match and
  the command.
  :func:`bind` sets some of them for a block, :func:`fresh` starts from nothing, and
  :func:`current` reads them. A match session runs a command in a task of its own, so a
  submission keeps the sender's correlation and the session binds it again where the use
  case runs (``MatchSession._process``): one command's lines share the ids from the
  socket's frame to the event's append.

No secret is ever a field or a correlation id: a session id and a bot token are secrets,
and a guest's ``user_id`` is the most that a line may say of who acts (ADR-018).

>>> with bind(match_id="m-1", command_id="c-7"):
...     current().match_id, current().command_id
('m-1', 'c-7')
>>> current().match_id is None
True
>>> event("sweep.completed", resumed=2)
{'event': 'sweep.completed', 'fields': {'resumed': 2}}
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Final, Literal, TypedDict, Unpack, get_args

__all__ = [
    "EVENT_NAMES",
    "EXTRA_EVENT",
    "EXTRA_FIELDS",
    "FIELD_NAMES",
    "Correlation",
    "EventFields",
    "EventName",
    "bind",
    "bind_correlation",
    "current",
    "event",
    "fresh",
]

type EventName = Literal[
    # The server's start and what it was configured with.
    "server.storage",
    "server.ready",
    "server.config",
    # HTTP: one line for each request, and the failures and refusals around it.
    "http.request",
    "http.failed",
    "http.origin_refused",
    "health.database",
    # Sockets: a match's and the Bot API's.
    "socket.connected",
    "socket.closed",
    "socket.refused",
    "socket.slow",
    "socket.failed",
    "socket.token_unchecked",
    # The one path every seat's action takes.
    "command.applied",
    "command.repeated",
    "command.refused",
    "command.failed",
    # Match sessions and the start-up sweeper.
    "session.failed",
    "session.own_command_overtaken",
    "session.own_command_failed",
    "sweep.completed",
    "sweep.match_failed",
    # Bots.
    "bot.decided",
    "bot.failed",
    "bot.match_unloadable",
    # Paid models.
    "llm.call",
    "llm.fallback",
    "llm.timeout",
    "llm.agent_failed",
    "llm.guard_failed",
    "llm.record_failed",
    "llm.switch_unreadable",
    "llm.switch_invalid",
    "llm.spend_unreadable",
    # The arena.
    "arena.started",
    # The metrics' levels, read when they are scraped (BG-74).
    "metrics.sample_failed",
    # Reports and analyses read from the disk or computed off the path.
    "ratings.unreadable",
    "ratings.invalid",
    "ratings.inconsistent",
    "analysis.failed",
    "analysis.unavailable",
    "commentary.failed",
    "catalogue.unavailable",
]
"""The events a line may say: ``<area>.<what>``, stable, and never a sentence.

Every name is documented in the operator's page (``.knowledge/00-getting-started/
04-reading-the-logs.md``); a line from a library, or from ``backgammon_ai``, has the
event ``log``."""

EVENT_NAMES: Final[frozenset[str]] = frozenset(get_args(EventName.__value__))
"""The events as a set, for the tests and the formatter."""

EXTRA_EVENT: Final = "event"
"""The attribute of a log record that holds its event."""

EXTRA_FIELDS: Final = "fields"
"""The attribute of a log record that holds its fields."""


class EventFields(TypedDict, total=False):
    """The fields an event may carry besides the correlation ids: stable names.

    Values are scalars, and none is a credential, a prompt, an answer or a body.
    """

    method: str
    route: str
    status: int
    duration_ms: float | None
    error_code: str | None
    kind: str
    code: int
    reason: str | None
    origin: str
    user_id: str
    bot_id: str
    action: str
    fallback: bool
    turn_id: int
    provider: str
    model: str
    effort: str | None
    outcome: str
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    cost_usd: float
    storage: str
    variable: str
    path: str
    paid: bool
    white: str
    black: str
    scanned: int
    resumed: int
    added: int
    available: int
    total: int
    limit: int


FIELD_NAMES: Final[frozenset[str]] = frozenset(EventFields.__annotations__)
"""The event fields as a set, which the formatter keeps and drops the others."""


def event(name: EventName, **fields: Unpack[EventFields]) -> dict[str, object]:
    """Return the ``extra`` of a logging call that says ``name`` with ``fields``.

    :param name: The event.
    :param fields: The event's own fields; the correlation ids need not be given.
    :return: The mapping to pass as ``extra=``.
    """
    return {EXTRA_EVENT: name, EXTRA_FIELDS: dict(fields)}


@dataclass(frozen=True, slots=True, kw_only=True)
class Correlation:
    """The ids that tie a line to what it happened in; ``None`` where none applies.

    :param request_id: The HTTP request, from ``X-Request-ID`` or made up.
    :param connection_id: The WebSocket connection.
    :param match_id: The match.
    :param command_id: The command, in the match.
    """

    request_id: str | None = None
    connection_id: str | None = None
    match_id: str | None = None
    command_id: str | None = None

    def fields(self) -> dict[str, str]:
        """Return the ids that are set, by name."""
        pairs = (
            ("request_id", self.request_id),
            ("connection_id", self.connection_id),
            ("match_id", self.match_id),
            ("command_id", self.command_id),
        )
        return {name: value for name, value in pairs if value is not None}


_NOTHING: Final = Correlation()

_CORRELATION: Final[ContextVar[Correlation]] = ContextVar(
    "backgammon_log_correlation", default=_NOTHING
)


def current() -> Correlation:
    """Return the correlation of the task that calls it."""
    return _CORRELATION.get()


@contextmanager
def bind(
    *,
    request_id: str | None = None,
    connection_id: str | None = None,
    match_id: str | None = None,
    command_id: str | None = None,
) -> Iterator[None]:
    """Add ids to the correlation inside the block, keeping the others.

    Tasks created inside the block inherit the ids, and the block leaves them as they
    were when it ends, so one task's ids never reach another.

    :param request_id: The HTTP request, if it is one.
    :param connection_id: The WebSocket connection, if it is one.
    :param match_id: The match, if the work is in one.
    :param command_id: The command, if the work is one.
    """
    changes = {
        name: value
        for name, value in (
            ("request_id", request_id),
            ("connection_id", connection_id),
            ("match_id", match_id),
            ("command_id", command_id),
        )
        if value is not None
    }
    token = _CORRELATION.set(replace(_CORRELATION.get(), **changes))
    try:
        yield
    finally:
        _CORRELATION.reset(token)


@contextmanager
def bind_correlation(correlation: Correlation) -> Iterator[None]:
    """Replace the correlation inside the block, as a command's sender had it.

    :param correlation: What :func:`current` returned where the command was sent.
    """
    token = _CORRELATION.set(correlation)
    try:
        yield
    finally:
        _CORRELATION.reset(token)


@contextmanager
def fresh(*, match_id: str | None = None) -> Iterator[None]:
    """Start from nothing inside the block: the work has no sender, such as a bot's.

    A task that a command's task created would otherwise carry that command's ids.

    :param match_id: The match the work is in, if any.
    """
    with bind_correlation(Correlation(match_id=match_id)):
        yield
