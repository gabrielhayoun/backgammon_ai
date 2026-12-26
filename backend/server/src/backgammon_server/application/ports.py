"""The application's ports: what its use cases need from the world, as protocols.

The application owns these interfaces and the infrastructure implements them; only the
composition root knows both (ADR-002, Y104). A use case gets every port through its
constructor (Y103):

- storage: a :class:`UnitOfWork` over the match, user, session and bot token
  repositories, opened from a :data:`UnitOfWorkFactory` once per command (ADR-004);
- delivery: an :class:`EventPublisher`, called with a command's events after the
  commit, and a :class:`DecisionNotifier`, which tells a client seat what it must
  decide;
- chance, time and naming: a :class:`DiceSource`, a :class:`Clock`, an
  :class:`IdSource`, a :class:`TokenSource`, which makes and hashes bot tokens, and a
  :class:`SessionHasher`, which hashes session ids (ADR-010);
- abuse limits: a :class:`RateLimiter`, which counts the calls made under a key
  (BG-50);
- analysis: a :class:`PositionAnalyser`, which asks the TD network what it thinks of
  positions (BG-64). Its work may be slow, so its method is async;
- paid model calls (BG-65): an :class:`LlmUsageStore`, the record of every call, and an
  :class:`OperatorSettingsStore`, the operator's live settings such as the kill switch.
  Each of their methods is a transaction of its own, never part of a unit of work: a
  record is written off the decision's path, after the call it records.

Storage and delivery do I/O (async SQLAlchemy in M3, WebSockets in M2), so their
methods are all async. Rolling dice, reading the clock, making ids and counting calls in
the process never do, so theirs are all sync. No interface mixes the two (PZ113).

The storage ports raise the
:class:`~backgammon_server.application.errors.ConflictError` family and
:class:`~backgammon_server.application.errors.MatchNotFoundError` as their methods
say; the repository contract suite in the server's tests holds every adapter to these
promises.
"""

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from types import TracebackType
from typing import Protocol, Self

from backgammon_engine import Dice, Event
from backgammon_server.application.bot_tokens import BotToken, NewToken
from backgammon_server.application.chances import AnalysisPosition, PositionAnalysis
from backgammon_server.application.commentary import Commentary, Remark
from backgammon_server.application.history import HistoryCursor, HistoryEntry
from backgammon_server.application.identity import RemovedGuests, Session, User
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    SessionId,
    TokenHash,
    UserId,
)
from backgammon_server.application.llm_usage import (
    LlmUsage,
    OperatorSetting,
    UsageTotal,
)
from backgammon_server.application.matches import MatchRecord, RecordedEvent
from backgammon_server.application.seats import PendingDecision

__all__ = [
    "BotTokenRepository",
    "Clock",
    "DecisionNotifier",
    "DiceSource",
    "EventPublisher",
    "IdSource",
    "LlmUsageStore",
    "MatchRepository",
    "OperatorSettingsStore",
    "PositionAnalyser",
    "RateLimiter",
    "SessionHasher",
    "SessionRepository",
    "TokenSource",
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

    async def append(  # noqa: PLR0913 (a log's append: all keyword-only but two)
        self,
        match_id: MatchId,
        events: Sequence[Event],
        *,
        expected_version: int,
        cmd_id: CmdId | None,
        recorded_at: datetime,
        remarks: Sequence[Remark] = (),
    ) -> tuple[RecordedEvent, ...]:
        """Append events to a match's log, right after the version the caller saw.

        What the seat said with the command (BG-66) is stored in the same unit of work,
        as commentary of the first event: a side record, which no check on the log
        looks at.

        :param match_id: The match; its row must exist.
        :param events: The events, in order; at least one.
        :param expected_version: The match's version the events were decided on.
        :param cmd_id: The command that caused them; ``None`` for ``MatchCreated``.
        :param recorded_at: When they are recorded.
        :param remarks: What the seat said, if anything; at most one of each author and
            kind.
        :return: The events as recorded, numbered from ``expected_version + 1``; the
            first carries the commentary.
        :raises ValueError: If ``events`` is empty, or two remarks have the same author
            and kind.
        :raises MatchNotFoundError: If the match does not exist.
        :raises VersionConflictError: If the match's version is not
            ``expected_version``, now or when the unit of work commits.
        :raises DuplicateCommandError: If the match has recorded ``cmd_id`` already,
            now or when the unit of work commits.
        """

    async def events(
        self, match_id: MatchId, *, after: int = 0
    ) -> tuple[RecordedEvent, ...]:
        """Return a match's events after ``seq`` ``after``, in order, with commentary.

        :param match_id: The match; an unknown match has no events.
        :param after: The last ``seq`` the caller has; 0 for the whole log.
        """

    async def command_events(
        self, match_id: MatchId, cmd_id: CmdId
    ) -> tuple[RecordedEvent, ...]:
        """Return the events a command recorded in a match, in order, with commentary.

        :param match_id: The match.
        :param cmd_id: The command.
        :return: Its events; none if the match has not recorded it.
        """

    async def recent_commentary(
        self, match_id: MatchId, *, limit: int
    ) -> tuple[Commentary, ...]:
        """Return a match's latest commentary, oldest first, for a snapshot (BG-66).

        :param match_id: The match; an unknown match has none.
        :param limit: The most lines to return; at least 1.
        :return: The last ``limit`` lines in the order of the log; fewer when the match
            has said less. The unit of work's own staged lines count.
        :raises ValueError: If ``limit`` is below 1.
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

    async def exhibitions(self, *, limit: int) -> tuple[MatchRecord, ...]:
        """Return the exhibitions, newest first: the arena's matches (BG-67).

        An exhibition is a match whose row names the guest who started it
        (``exhibition_by``), finished or not. The unit of work's own staged rows count.

        :param limit: The most rows to return; at least 1.
        :return: At most ``limit`` rows, by creation time then by match id, both
            descending.
        :raises ValueError: If ``limit`` is below 1.
        """


class UserRepository(Protocol):
    """The users: guests and bots."""

    async def add(self, user: User) -> None:
        """Insert a new user.

        :param user: The user.
        :raises DuplicateIdError: If a user with this id exists.
        """

    async def get(self, user_id: UserId) -> User | None:
        """Return a user, or ``None`` if there is no such user.

        :param user_id: The user.
        """

    async def bots(self) -> tuple[User, ...]:
        """Return the users of kind bot, built-in and outside ones: the operator's list.

        The unit of work's own staged users count.

        :return: The bots, oldest first: by creation time, then by id.
        """

    async def remove_idle_guests(
        self, *, session_expired_before: datetime
    ) -> RemovedGuests:
        """Remove the guests that never played and have no recent session (BG-52).

        An idle guest is a user of kind guest that holds no seat in any match, and none
        of whose sessions expires at or after ``session_expired_before``; it is removed
        with its sessions. A guest with any match is never removed, however old its
        sessions, and neither is a bot. Like every write, the removal is the unit of
        work's own until it commits: it reads as removed here, and the others see the
        guests until the commit; a rollback keeps them.

        :param session_expired_before: The cutoff: a session that expired before it is
            old enough to forget.
        :return: How many guests and sessions the unit of work removed.
        """


class SessionRepository(Protocol):
    """The browser sessions, keyed by the hash of their ids (ADR-010).

    A store never sees a session id, only its hash, so a leaked table opens no session.
    """

    async def add(self, session: Session) -> None:
        """Insert a new session.

        :param session: The session.
        :raises DuplicateIdError: If a session with this hash exists; the message never
            shows it.
        """

    async def get(self, token_hash: TokenHash) -> Session | None:
        """Return a session, or ``None`` if there is no such session.

        :param token_hash: The hash of the session's id.
        """

    async def extend(self, token_hash: TokenHash, *, expires_at: datetime) -> None:
        """Move a session's expiry to ``expires_at``, unless it is later already.

        A session never gets shorter, so two extensions that race leave the later one.
        The unit of work reads its own extension at once; the others, after the commit.

        :param token_hash: The hash of the session's id.
        :param expires_at: The new expiry.
        :raises SessionNotFoundError: If the unit of work sees no such session.
        """


class BotTokenRepository(Protocol):
    """The bot tokens: what the operator issued, as hashes (ADR-010, BG-49).

    A store keeps the hash of a token, never the token. A token's display prefix and
    hash are each unique, like its id. Revoking and using a token change one column
    each, so that a use recorded from a stale read never undoes a revocation.
    """

    async def add(self, token: BotToken) -> None:
        """Insert a new token.

        :param token: The token.
        :raises DuplicateIdError: If a token with this id, display prefix or hash
            exists, now or when the unit of work commits; the message never shows the
            prefix or the hash.
        """

    async def by_hash(self, token_hash: TokenHash) -> BotToken | None:
        """Return the token with this digest, revoked or not, or ``None``.

        :param token_hash: The SHA-256 digest of the presented token.
        """

    async def by_prefix(self, prefix: str) -> BotToken | None:
        """Return the token with this display prefix, revoked or not, or ``None``.

        :param prefix: The display prefix, exactly.
        """

    async def all(self) -> tuple[BotToken, ...]:
        """Return every token, revoked ones included, oldest first.

        :return: By creation time, then by id.
        """

    async def revoke(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Record that the token was revoked, unless it was already.

        A revoked token keeps its first revocation time; revoking it again is a no-op.

        :param token_id: The token.
        :param at: When it was revoked.
        :raises BotTokenNotFoundError: If the token does not exist.
        """

    async def touch(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Record that the token was used, unless it was used later already.

        :param token_id: The token.
        :param at: When it was used.
        :raises BotTokenNotFoundError: If the token does not exist.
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

    @property
    def bot_tokens(self) -> BotTokenRepository:
        """The bot tokens."""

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

    def new_bot_token_id(self) -> BotTokenId:
        """Return an id no bot token has; it is not the token's secret."""

    def new_cmd_id(self) -> CmdId:
        """Return a new command id, for a command the server sends itself.

        A match session sends a bot's decisions, and the start of each game of a match
        against a bot, as commands of its own; their ids are new, like a client's.
        """


class TokenSource(Protocol):
    """Makes bot tokens and hashes presented ones (ADR-010).

    The token's format is the adapter's: a recognisable prefix, then 256 random bits.
    Hashing is here too, so a keyed hash could replace the plain one without touching a
    use case.
    """

    def new_token(self) -> NewToken:
        """Make a new token: its secret, its display prefix and its digest."""

    def fingerprint(self, presented: str) -> TokenHash | None:
        """Return the digest of a presented token, or ``None`` if it cannot be one.

        A text that is not shaped like a token this source makes (the wrong prefix, the
        wrong length or alphabet) gives ``None`` without being hashed, so that nothing
        an attacker sends reaches the store.

        :param presented: What the client sent as its Bearer token.
        """


class SessionHasher(Protocol):
    """Hashes session ids: a store keeps the hash, never the id (ADR-010).

    A session id is 256 random bits, so a fast hash is enough: nothing can be guessed
    from its digest. Hashing is a port so that a keyed hash could replace the plain one
    without touching a use case, and so that no use case imports :mod:`hashlib`.
    """

    def fingerprint(self, session_id: str) -> TokenHash:
        """Return the digest of a session id the client presented.

        :param session_id: The cookie's value.
        """


class RateLimiter(Protocol):
    """Admits at most a number of calls under each key in any window of time.

    An abuse limit (ADR-010, BG-50, BG-52): the Bot API keeps one per token, guest
    creation one per client address, and the cookie routes two per user. Each limit is
    an instance of its own, with its count and its window, so a key needs no namespace.
    The keys are not secrets: a token's id, never the token; a user's id; an address.

    It is synchronous: the server runs as one instance (ADR-005), whose limiter counts
    in its own memory. A limiter shared by several instances would need an asynchronous
    port.
    """

    def acquire(self, key: str) -> timedelta | None:
        """Count one call under ``key``, if the limit admits it.

        :param key: Whose calls are counted together.
        :return: ``None`` when the call is admitted, and counted; otherwise how long
            until a call under ``key`` would be admitted, and nothing is counted.
        """


class PositionAnalyser(Protocol):
    """Values positions: the TD network's chances for each, for both sides (BG-64).

    The values are cubeless and for a single game: not an equity with the cube and not
    a solved position. The work is the network's and may take a while, so the method is
    async; an implementation keeps it off the event loop.
    """

    async def analyse(
        self, positions: Sequence[AnalysisPosition]
    ) -> Sequence[PositionAnalysis] | None:
        """Return the analysis of each position, in order, or ``None`` if it cannot.

        It never raises for a model that is missing or fails: it logs the cause and
        answers ``None``, and the caller goes on without an analysis.

        :param positions: The positions, any number of them; none is not asked.
        :return: As many analyses as positions, or ``None`` when the model cannot
            answer.
        """


class LlmUsageStore(Protocol):
    """The record of every paid model call: added once, summed, cleaned up (BG-65).

    Each method is its own transaction. Times are compared as instants, whatever their
    time zone.
    """

    async def add(self, usage: LlmUsage) -> None:
        """Store one call's record.

        :param usage: The record.
        """
        ...

    async def spent(self, *, since: datetime, until: datetime) -> float:
        """Return what the calls recorded from ``since`` to just before ``until`` cost.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        :return: The sum of their costs, in US dollars; 0 when there is none.
        """
        ...

    async def totals(
        self, *, since: datetime, until: datetime
    ) -> tuple[UsageTotal, ...]:
        """Return the calls recorded from ``since`` to just before ``until``, per model.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        :return: One total per provider and model that has a call, ordered by provider,
            then model.
        """
        ...

    async def remove_before(self, cutoff: datetime) -> int:
        """Remove the records of the calls that ended before ``cutoff``.

        :param cutoff: The first instant kept.
        :return: How many records were removed.
        """
        ...


class OperatorSettingsStore(Protocol):
    """The operator's live settings, by key, such as the kill switch (BG-65).

    Each method is its own transaction.
    """

    async def get(self, key: str) -> OperatorSetting | None:
        """Return the setting stored under ``key``, or ``None`` if it was never set.

        :param key: Its name.
        """
        ...

    async def put(self, setting: OperatorSetting) -> None:
        """Store the setting under its key, replacing any value stored before.

        :param setting: The setting, with when it was set.
        """
        ...
