"""The application's ports: what its use cases need from the world, as protocols.

The application owns these interfaces and the infrastructure implements them; only the
composition root knows both (ADR-002, Y104). A use case gets every port through its
constructor (Y103):

- storage: a :class:`UnitOfWork` over the match, user and session repositories, opened
  from a :data:`UnitOfWorkFactory` once per command (ADR-004);
- delivery: an :class:`EventPublisher`, called with a command's events after the
  commit, and a :class:`DecisionNotifier`, which tells a client seat what it must
  decide;
- chance, time and naming: a :class:`DiceSource`, a :class:`Clock` and an
  :class:`IdSource`.

Storage and delivery do I/O (async SQLAlchemy in M3, WebSockets in M2), so their
methods are all async. Rolling dice, reading the clock and making ids never do, so
theirs are all sync. No interface mixes the two (PZ113).

The storage ports raise the
:class:`~backgammon_server.application.errors.ConflictError` family and
:class:`~backgammon_server.application.errors.MatchNotFoundError` as their methods
say; the repository contract suite in the server's tests holds every adapter to these
promises.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from types import TracebackType
from typing import Protocol, Self

from backgammon_engine import Dice, Event
from backgammon_server.application.history import HistoryCursor, HistoryEntry
from backgammon_server.application.identity import Session, User
from backgammon_server.application.ids import (
    CmdId,
    MatchId,
    SessionId,
    UserId,
)
from backgammon_server.application.matches import MatchRecord, RecordedEvent
from backgammon_server.application.seats import PendingDecision

__all__ = [
    "Clock",
    "DecisionNotifier",
    "DiceSource",
    "EventPublisher",
    "IdSource",
    "MatchRepository",
    "SessionRepository",
    "UnitOfWork",
    "UnitOfWorkFactory",
    "UserRepository",
]


class MatchRepository(Protocol):
    """The matches: their rows, their event logs and the commands they recorded (Y233).

    A match's version is the ``seq`` of its last event. Each event of a command carries
    the command's id, and a match records each command id once.
    """

    async def add(self, match: MatchRecord) -> None:
        """Insert a new match's row.

        :param match: The row.
        :raises DuplicateIdError: If a match with this id exists.
        """

    async def get(self, match_id: MatchId) -> MatchRecord | None:
        """Return a match's row, or ``None`` if there is no such match.

        :param match_id: The match.
        """

    async def update(self, match: MatchRecord) -> None:
        """Replace a match's row: its snapshot, version and update time.

        :param match: The new row.
        :raises MatchNotFoundError: If the match does not exist.
        """

    async def append(
        self,
        match_id: MatchId,
        events: Sequence[Event],
        *,
        expected_version: int,
        cmd_id: CmdId | None,
        recorded_at: datetime,
    ) -> tuple[RecordedEvent, ...]:
        """Append events to a match's log, right after the version the caller saw.

        :param match_id: The match; its row must exist.
        :param events: The events, in order; at least one.
        :param expected_version: The match's version the events were decided on.
        :param cmd_id: The command that caused them; ``None`` for ``MatchCreated``.
        :param recorded_at: When they are recorded.
        :return: The events as recorded, numbered from ``expected_version + 1``.
        :raises ValueError: If ``events`` is empty.
        :raises MatchNotFoundError: If the match does not exist.
        :raises VersionConflictError: If the match's version is not
            ``expected_version``, now or when the unit of work commits.
        :raises DuplicateCommandError: If the match has recorded ``cmd_id`` already,
            now or when the unit of work commits.
        """

    async def events(
        self, match_id: MatchId, *, after: int = 0
    ) -> tuple[RecordedEvent, ...]:
        """Return a match's events after ``seq`` ``after``, in order.

        :param match_id: The match; an unknown match has no events.
        :param after: The last ``seq`` the caller has; 0 for the whole log.
        """

    async def command_events(
        self, match_id: MatchId, cmd_id: CmdId
    ) -> tuple[RecordedEvent, ...]:
        """Return the events a command recorded in a match, in order.

        :param match_id: The match.
        :param cmd_id: The command.
        :return: Its events; none if the match has not recorded it.
        """

    async def unfinished(self, *, user_id: UserId | None = None) -> tuple[MatchId, ...]:
        """Return the matches that are not over: all of them, or one user's.

        A match is over once its row's state is ``MATCH_OVER``: won, or forfeited.

        :param user_id: Only the matches where this user holds a seat, either one or
            both; every match unless given.
        :return: Their ids, oldest first: by creation time, then by id.
        """

    async def history(
        self, user_id: UserId, *, limit: int, before: HistoryCursor | None = None
    ) -> tuple[HistoryEntry, ...]:
        """Return a user's matches, newest first: the history read model (BG-44).

        The matches where the user holds a seat, either one or both (a hot-seat match
        is listed once), finished or not. The unit of work's own staged rows count.

        :param user_id: The user whose seats to look for.
        :param limit: The most entries to return; at least 1.
        :param before: Only the matches that come after this one in the order below:
            the previous page's last match; the newest ones when ``None``.
        :return: At most ``limit`` entries, by creation time then by match id, both
            descending.
        :raises ValueError: If ``limit`` is below 1.
        """


class UserRepository(Protocol):
    """The users: guests, registered players and bots."""

    async def add(self, user: User) -> None:
        """Insert a new user.

        :param user: The user.
        :raises DuplicateIdError: If a user with this id exists.
        """

    async def get(self, user_id: UserId) -> User | None:
        """Return a user, or ``None`` if there is no such user.

        :param user_id: The user.
        """


class SessionRepository(Protocol):
    """The browser sessions."""

    async def add(self, session: Session) -> None:
        """Insert a new session.

        :param session: The session.
        :raises DuplicateIdError: If a session with this id exists.
        """

    async def get(self, session_id: SessionId) -> Session | None:
        """Return a session, or ``None`` if there is no such session.

        :param session_id: The session.
        """


class UnitOfWork(Protocol):
    """One command's transaction over the repositories: all its writes, or none.

    Use it as an async context manager, and commit before leaving it::

        async with unit_of_work() as uow:
            match = await uow.matches.get(match_id)
            ...
            await uow.commit()

    Leaving the block without a commit, normally or by an exception, rolls back.
    Within the block the repositories read the unit of work's own writes; no other unit
    of work sees them before the commit.
    """

    @property
    def matches(self) -> MatchRepository:
        """The matches, their logs and their commands."""

    @property
    def users(self) -> UserRepository:
        """The users."""

    @property
    def sessions(self) -> SessionRepository:
        """The sessions."""

    async def commit(self) -> None:
        """Make every write of the unit of work visible to all, or none of them.

        :raises ConflictError: If a write conflicts with data committed meanwhile; then
            nothing is written.
        """

    async def rollback(self) -> None:
        """Drop every write not committed yet."""

    async def __aenter__(self) -> Self:
        """Start the unit of work."""

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Roll back whatever was not committed; let any exception through."""


type UnitOfWorkFactory = Callable[[], UnitOfWork]
"""Opens a new unit of work; a use case calls it once per command."""


class EventPublisher(Protocol):
    """Hands a committed command's events to whoever follows the match (ADR-005)."""

    async def publish(self, match_id: MatchId, events: Sequence[RecordedEvent]) -> None:
        """Publish the events a command has just committed.

        It is only ever called after the commit, so whatever it delivers is already in
        the log; a failure here never undoes the command.

        :param match_id: The match.
        :param events: The command's events, in order.
        """


class DecisionNotifier(Protocol):
    """Tells a client seat's holder what it must decide (``decision_required``).

    ADR-005 sends a decision to the seat that must act, and to it only. The match's
    session calls this port after each command that moved the match, once the
    command's sender has its answer, with each decision that a client seat now owes.
    The delivery layer sends it on to the holder's connections (BG-24).
    """

    async def notify(self, decision: PendingDecision) -> None:
        """Hand a pending decision to the seat that owes it.

        The match's session awaits it, so it must return quickly, and it must never
        await a command of the same match, which would wait for the session that is
        calling it: a delivery layer puts the message on the connection's own queue.

        :param decision: Who must decide, for which side, on which turn, and the match
            as it stands.
        """


class DiceSource(Protocol):
    """Where the dice come from: unpredictable in production, seeded in tests."""

    def roll(self) -> Dice:
        """Roll two dice. For an opening roll, the first is White's die."""


class Clock(Protocol):
    """The time."""

    def now(self) -> datetime:
        """Return the current time, timezone-aware."""


class IdSource(Protocol):
    """Where new ids come from."""

    def new_user_id(self) -> UserId:
        """Return an id no user has."""

    def new_match_id(self) -> MatchId:
        """Return an id no match has."""

    def new_session_id(self) -> SessionId:
        """Return a new session id, which nobody can guess."""

    def new_cmd_id(self) -> CmdId:
        """Return a new command id, for a command the server sends itself.

        A match session sends a bot's decisions, and the start of each game of a match
        against a bot, as commands of its own; their ids are new, like a client's.
        """
