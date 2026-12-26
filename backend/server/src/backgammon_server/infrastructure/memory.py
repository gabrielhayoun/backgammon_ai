"""In-memory storage with real transactions: a database, and units of work over it.

:class:`InMemoryDatabase` holds the committed data: users, sessions, bot tokens, match
rows and each match's log of events. Each unit of work stages its writes, reads them
back before the committed data, and hides them from every other unit of work until it
commits. The
commit checks the staged writes against what has been committed meanwhile, as a
database's unique constraints would, and applies them all or none:

- a user, a session or a match may only be added under an id nobody has taken (a
  session's id is its hash, which is all the store ever sees of it), and a bot token
  under an id, a display prefix and a hash nobody has taken;
- a match's events must start right after its committed version, so that two units of
  work appending after the same version cannot both commit;
- a match records each command id once.

A token's revocation and last use are staged apart from the token, and applied to the
committed token one field at a time, so that neither undoes the other. A session's
extension is staged apart too, and the later expiry wins; the clean-up's removals of
idle guests and their sessions are staged as well, so that a unit of work reads them as
gone while the others see the guests until its commit, and a rollback keeps them.

The database also holds the two stores of the paid models' guards (BG-65), which are
not part of a unit of work: :class:`InMemoryLlmUsageStore`, the record of every call,
and :class:`InMemoryOperatorSettingsStore`, the operator's settings. Each of their
methods is a transaction of its own.

The repositories hand out frozen values and tuples only, so nothing outside can change
the committed data. Every method runs to completion without awaiting, so within one
event loop each call is atomic. The repository contract suite in the server's tests
holds this store, and the PostgreSQL one of M3, to the promises of the ports.
"""

from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime
from types import TracebackType
from typing import Self

from backgammon_engine import Event, Phase
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.commentary import (
    Commentary,
    Remark,
    number_remarks,
)
from backgammon_server.application.errors import (
    BotTokenNotFoundError,
    ConflictError,
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    SessionNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.history import (
    HistoryCursor,
    HistoryEntry,
    newest_first,
)
from backgammon_server.application.identity import (
    RemovedGuests,
    Session,
    User,
    UserKind,
)
from backgammon_server.application.ids import (
    BotTokenId,
    CmdId,
    MatchId,
    TokenHash,
    UserId,
)
from backgammon_server.application.llm_usage import (
    LlmUsage,
    OperatorSetting,
    UsageTotal,
)
from backgammon_server.application.matches import MatchRecord, RecordedEvent

__all__ = [
    "InMemoryBotTokenRepository",
    "InMemoryDatabase",
    "InMemoryLlmUsageStore",
    "InMemoryMatchRepository",
    "InMemoryOperatorSettingsStore",
    "InMemorySessionRepository",
    "InMemoryUnitOfWork",
    "InMemoryUserRepository",
]


class _Tables:
    """The data a unit of work works on: committed, or staged by one unit of work."""

    __slots__ = (
        "bot_tokens",
        "events",
        "matches",
        "new_matches",
        "removed_sessions",
        "removed_users",
        "session_extensions",
        "sessions",
        "token_revocations",
        "token_uses",
        "users",
    )

    def __init__(self) -> None:
        """Start empty."""
        self.users: dict[UserId, User] = {}
        self.sessions: dict[TokenHash, Session] = {}
        self.session_extensions: dict[TokenHash, datetime] = {}
        self.removed_users: set[UserId] = set()
        self.removed_sessions: set[TokenHash] = set()
        self.bot_tokens: dict[BotTokenId, BotToken] = {}
        self.token_revocations: dict[BotTokenId, datetime] = {}
        self.token_uses: dict[BotTokenId, datetime] = {}
        self.matches: dict[MatchId, MatchRecord] = {}
        self.new_matches: set[MatchId] = set()
        self.events: dict[MatchId, list[RecordedEvent]] = {}

    def version(self, match_id: MatchId) -> int:
        """Return the ``seq`` of the match's last event here, 0 without any."""
        events = self.events.get(match_id)
        return events[-1].seq if events else 0

    def command_ids(self, match_id: MatchId) -> set[CmdId]:
        """Return the command ids of the match's events here."""
        events = self.events.get(match_id, [])
        return {event.cmd_id for event in events if event.cmd_id is not None}


def _seen_session(
    committed: _Tables, staged: _Tables, token_hash: TokenHash
) -> Session | None:
    """Return the session as a unit of work sees it.

    Its own extension is applied, and what it removed is gone.
    """
    if token_hash in staged.removed_sessions:
        return None
    session = staged.sessions.get(token_hash) or committed.sessions.get(token_hash)
    extension = staged.session_extensions.get(token_hash)
    if session is None or extension is None:
        return session
    return session.extended_to(extension)


class InMemoryLlmUsageStore:
    """The record of the paid model calls, in memory (BG-65)."""

    __slots__ = ("_records",)

    def __init__(self) -> None:
        """Start with no record."""
        self._records: list[LlmUsage] = []

    async def add(self, usage: LlmUsage) -> None:
        """Keep the call's record.

        :param usage: The record.
        """
        self._records.append(usage)

    async def spent(self, *, since: datetime, until: datetime) -> float:
        """Return what the calls recorded from ``since`` to just before ``until`` cost.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        """
        return sum(
            record.cost_usd
            for record in self._records
            if since <= record.recorded_at < until
        )

    async def totals(
        self, *, since: datetime, until: datetime
    ) -> tuple[UsageTotal, ...]:
        """Return the calls recorded from ``since`` to just before ``until``, per model.

        :param since: The first instant counted.
        :param until: The first instant not counted.
        """
        sums: dict[tuple[str, str], tuple[int, float]] = {}
        for record in self._records:
            if since <= record.recorded_at < until:
                key = (record.provider, record.model)
                calls, cost = sums.get(key, (0, 0.0))
                sums[key] = (calls + 1, cost + record.cost_usd)
        return tuple(
            UsageTotal(provider=provider, model=model, calls=calls, cost_usd=cost)
            for (provider, model), (calls, cost) in sorted(sums.items())
        )

    async def remove_before(self, cutoff: datetime) -> int:
        """Forget the records of the calls that ended before ``cutoff``.

        :param cutoff: The first instant kept.
        :return: How many were forgotten.
        """
        kept = [record for record in self._records if record.recorded_at >= cutoff]
        removed = len(self._records) - len(kept)
        self._records = kept
        return removed


class InMemoryOperatorSettingsStore:
    """The operator's live settings, in memory (BG-65).

    The server's own process is the only one that reaches it, so the operator's command
    cannot: with the in-memory store, the environment is the only source of a setting.
    """

    __slots__ = ("_settings",)

    def __init__(self) -> None:
        """Start with no setting."""
        self._settings: dict[str, OperatorSetting] = {}

    async def get(self, key: str) -> OperatorSetting | None:
        """Return the setting stored under ``key``, or ``None``.

        :param key: Its name.
        """
        return self._settings.get(key)

    async def put(self, setting: OperatorSetting) -> None:
        """Store the setting under its key, replacing any value stored before.

        :param setting: The setting.
        """
        self._settings[setting.key] = setting


class InMemoryDatabase:
    """The committed data of every in-memory repository, shared by units of work.

    :param users: The users it starts with, such as the built-in bots.
    """

    __slots__ = ("_committed", "_llm_usage", "_operator_settings")

    def __init__(self, *, users: Iterable[User] = ()) -> None:
        """Start with ``users`` and nothing else."""
        self._committed = _Tables()
        self._committed.users.update((user.id, user) for user in users)
        self._llm_usage = InMemoryLlmUsageStore()
        self._operator_settings = InMemoryOperatorSettingsStore()

    def unit_of_work(self) -> "InMemoryUnitOfWork":
        """Open a new unit of work over the database."""
        return InMemoryUnitOfWork(self._committed)

    @property
    def llm_usage(self) -> InMemoryLlmUsageStore:
        """The record of the paid model calls."""
        return self._llm_usage

    @property
    def operator_settings(self) -> InMemoryOperatorSettingsStore:
        """The operator's live settings."""
        return self._operator_settings


class InMemoryUserRepository:
    """The users, as one unit of work sees them."""

    __slots__ = ("_committed", "_staged")

    def __init__(self, committed: _Tables, staged: _Tables) -> None:
        """Read ``staged`` before ``committed``, and write to ``staged``."""
        self._committed = committed
        self._staged = staged

    async def add(self, user: User) -> None:
        """Stage a new user.

        :param user: The user.
        :raises DuplicateIdError: If a user with this id exists.
        """
        if user.id in self._staged.users or user.id in self._committed.users:
            msg = f"a user with id {user.id} already exists"
            raise DuplicateIdError(msg)
        self._staged.users[user.id] = user

    async def get(self, user_id: UserId) -> User | None:
        """Return the user, or ``None``.

        :param user_id: The user.
        """
        if user_id in self._staged.removed_users:
            return None
        return self._staged.users.get(user_id) or self._committed.users.get(user_id)

    async def bots(self) -> tuple[User, ...]:
        """Return the users of kind bot, oldest first by creation time, then id."""
        bots = (user for user in self._users() if user.kind is UserKind.BOT)
        return tuple(sorted(bots, key=lambda user: (user.created_at, user.id)))

    async def remove_idle_guests(
        self, *, session_expired_before: datetime
    ) -> RemovedGuests:
        """Stage the removal of the guests that never played and have no recent session.

        :param session_expired_before: The cutoff: a session that expires at or after
            it is recent.
        :return: How many guests and sessions the unit of work removes.
        """
        committed, staged = self._committed, self._staged
        sessions = {
            token_hash: session
            for token_hash in committed.sessions.keys() | staged.sessions.keys()
            if (session := _seen_session(committed, staged, token_hash)) is not None
        }
        rows = (committed.matches | staged.matches).values()
        seated = {user for row in rows for user in (row.seats.white, row.seats.black)}
        recent = {
            session.user_id
            for session in sessions.values()
            if session.expires_at >= session_expired_before
        }
        idle = {
            user.id
            for user in self._users()
            if user.kind is UserKind.GUEST
            and user.id not in seated
            and user.id not in recent
        }
        gone = {
            token_hash
            for token_hash, session in sessions.items()
            if session.user_id in idle
        }
        staged.removed_users |= idle
        staged.removed_sessions |= gone
        return RemovedGuests(guests=len(idle), sessions=len(gone))

    def _users(self) -> list[User]:
        """Return the users the unit of work sees: its own removals applied."""
        users = self._committed.users | self._staged.users
        return [
            user for user in users.values() if user.id not in self._staged.removed_users
        ]


class InMemorySessionRepository:
    """The sessions, keyed by the hash of their ids, as one unit of work sees them."""

    __slots__ = ("_committed", "_staged")

    def __init__(self, committed: _Tables, staged: _Tables) -> None:
        """Read ``staged`` before ``committed``, and write to ``staged``."""
        self._committed = committed
        self._staged = staged

    async def add(self, session: Session) -> None:
        """Stage a new session.

        :param session: The session.
        :raises DuplicateIdError: If a session with this hash exists.
        """
        taken = self._staged.sessions.keys() | self._committed.sessions.keys()
        if session.token_hash in taken:
            msg = "a session with this id already exists"
            raise DuplicateIdError(msg)
        self._staged.sessions[session.token_hash] = session

    async def get(self, token_hash: TokenHash) -> Session | None:
        """Return the session, or ``None``.

        :param token_hash: The hash of the session's id.
        """
        return _seen_session(self._committed, self._staged, token_hash)

    async def extend(self, token_hash: TokenHash, *, expires_at: datetime) -> None:
        """Stage the extension of a session; the later expiry stays.

        :param token_hash: The hash of the session's id.
        :param expires_at: The new expiry.
        :raises SessionNotFoundError: If the unit of work sees no such session.
        """
        if _seen_session(self._committed, self._staged, token_hash) is None:
            msg = "no session has this id"
            raise SessionNotFoundError(msg)
        staged = self._staged.session_extensions.get(token_hash)
        self._staged.session_extensions[token_hash] = (
            expires_at if staged is None else max(staged, expires_at)
        )


class InMemoryBotTokenRepository:
    """The bot tokens, as one unit of work sees them."""

    __slots__ = ("_committed", "_staged")

    def __init__(self, committed: _Tables, staged: _Tables) -> None:
        """Read ``staged`` before ``committed``, and write to ``staged``."""
        self._committed = committed
        self._staged = staged

    async def add(self, token: BotToken) -> None:
        """Stage a new token.

        :param token: The token.
        :raises DuplicateIdError: If a token with this id, prefix or hash exists; the
            message never shows the prefix or the hash.
        """
        for other in (
            *self._committed.bot_tokens.values(),
            *self._staged.bot_tokens.values(),
        ):
            if (taken := token.conflict_with(other)) is not None:
                raise DuplicateIdError(taken)
        self._staged.bot_tokens[token.id] = token

    async def by_hash(self, token_hash: TokenHash) -> BotToken | None:
        """Return the token with this digest, or ``None``.

        :param token_hash: The digest.
        """
        return next(
            (token for token in self._tokens() if token.token_hash == token_hash), None
        )

    async def by_prefix(self, prefix: str) -> BotToken | None:
        """Return the token with this display prefix, or ``None``.

        :param prefix: The display prefix.
        """
        return next((token for token in self._tokens() if token.prefix == prefix), None)

    async def all(self) -> tuple[BotToken, ...]:
        """Return every token, oldest first by creation time, then id."""
        return tuple(sorted(self._tokens(), key=lambda t: (t.created_at, t.id)))

    async def revoke(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Stage the revocation of a token; the first revocation time stays.

        :param token_id: The token.
        :param at: When it was revoked.
        :raises BotTokenNotFoundError: If the token does not exist.
        """
        self._require(token_id)
        self._staged.token_revocations.setdefault(token_id, at)

    async def touch(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Stage a use of a token; the latest time stays.

        :param token_id: The token.
        :param at: When it was used.
        :raises BotTokenNotFoundError: If the token does not exist.
        """
        self._require(token_id)
        staged = self._staged.token_uses.get(token_id)
        self._staged.token_uses[token_id] = at if staged is None else max(staged, at)

    def _tokens(self) -> Iterator[BotToken]:
        """Yield each token as the unit of work sees it: its own changes applied."""
        for token_id, token in (
            self._committed.bot_tokens | self._staged.bot_tokens
        ).items():
            yield token.with_changes(
                revoked_at=self._staged.token_revocations.get(token_id),
                used_at=self._staged.token_uses.get(token_id),
            )

    def _require(self, token_id: BotTokenId) -> None:
        """Raise if the unit of work sees no token with this id."""
        if (
            token_id not in self._committed.bot_tokens
            and token_id not in self._staged.bot_tokens
        ):
            msg = f"no bot token has id {token_id}"
            raise BotTokenNotFoundError(msg)


class InMemoryMatchRepository:
    """The matches, their logs and their commands, as one unit of work sees them."""

    __slots__ = ("_committed", "_staged")

    def __init__(self, committed: _Tables, staged: _Tables) -> None:
        """Read ``staged`` before ``committed``, and write to ``staged``."""
        self._committed = committed
        self._staged = staged

    async def add(self, match: MatchRecord) -> None:
        """Stage a new match's row.

        :param match: The row.
        :raises DuplicateIdError: If a match with this id exists.
        """
        if self._exists(match.match_id):
            msg = f"a match with id {match.match_id} already exists"
            raise DuplicateIdError(msg)
        self._staged.matches[match.match_id] = match
        self._staged.new_matches.add(match.match_id)

    async def get(self, match_id: MatchId) -> MatchRecord | None:
        """Return the match's row, or ``None``.

        :param match_id: The match.
        """
        staged = self._staged.matches.get(match_id)
        return staged or self._committed.matches.get(match_id)

    async def update(self, match: MatchRecord) -> None:
        """Stage a new row for an existing match.

        :param match: The row.
        :raises MatchNotFoundError: If the match does not exist.
        """
        if not self._exists(match.match_id):
            msg = f"no match has id {match.match_id}"
            raise MatchNotFoundError(msg)
        self._staged.matches[match.match_id] = match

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
        """Stage events after the match's version, numbered from the next ``seq``.

        :param match_id: The match.
        :param events: The events; at least one.
        :param expected_version: The version they were decided on.
        :param cmd_id: The command that caused them.
        :param recorded_at: When they are recorded.
        :param remarks: What the seat said; stored as commentary of the first event.
        :return: The events as recorded; the first carries the commentary.
        :raises ValueError: If ``events`` is empty, or two remarks share an author and
            a kind.
        :raises MatchNotFoundError: If the match does not exist.
        :raises VersionConflictError: If the match is at another version.
        :raises DuplicateCommandError: If the match has recorded ``cmd_id``.
        """
        if not events:
            msg = "an append records at least one event"
            raise ValueError(msg)
        if not self._exists(match_id):
            msg = f"no match has id {match_id}, so nothing can be appended to it"
            raise MatchNotFoundError(msg)
        version = self._staged.version(match_id) or self._committed.version(match_id)
        if expected_version != version:
            msg = (
                f"match {match_id} is at version {version}, not {expected_version}: "
                "another command was recorded first"
            )
            raise VersionConflictError(msg)
        taken = self._staged.command_ids(match_id) | self._committed.command_ids(
            match_id
        )
        if cmd_id in taken:
            msg = f"match {match_id} has already recorded command {cmd_id}"
            raise DuplicateCommandError(msg)
        commentary = number_remarks(remarks, version + 1)
        recorded = tuple(
            RecordedEvent(
                seq=version + offset,
                event=event,
                cmd_id=cmd_id,
                recorded_at=recorded_at,
                commentary=commentary if offset == 1 else (),
            )
            for offset, event in enumerate(events, start=1)
        )
        self._staged.events.setdefault(match_id, []).extend(recorded)
        return recorded

    async def events(
        self, match_id: MatchId, *, after: int = 0
    ) -> tuple[RecordedEvent, ...]:
        """Return the match's events after ``seq`` ``after``, in order.

        :param match_id: The match.
        :param after: The last ``seq`` the caller has.
        """
        return tuple(event for event in self._log(match_id) if event.seq > after)

    async def command_events(
        self, match_id: MatchId, cmd_id: CmdId
    ) -> tuple[RecordedEvent, ...]:
        """Return the events ``cmd_id`` recorded in the match, in order.

        :param match_id: The match.
        :param cmd_id: The command.
        """
        return tuple(event for event in self._log(match_id) if event.cmd_id == cmd_id)

    async def recent_commentary(
        self, match_id: MatchId, *, limit: int
    ) -> tuple[Commentary, ...]:
        """Return the match's last ``limit`` lines of commentary, oldest first.

        :param match_id: The match.
        :param limit: The most lines to return; at least 1.
        :raises ValueError: If ``limit`` is below 1.
        """
        if limit < 1:
            msg = f"a tail of commentary holds at least one line, not {limit}"
            raise ValueError(msg)
        lines = [line for event in self._log(match_id) for line in event.commentary]
        return tuple(lines[-limit:])

    async def unfinished(self, *, user_id: UserId | None = None) -> tuple[MatchId, ...]:
        """Return the matches not over, all of them or ``user_id``'s, oldest first.

        :param user_id: Only the matches where this user holds a seat.
        """
        rows = self._committed.matches | self._staged.matches
        found = sorted(
            (
                record
                for record in rows.values()
                if record.state.phase is not Phase.MATCH_OVER
                and (
                    user_id is None
                    or user_id in (record.seats.white, record.seats.black)
                )
            ),
            key=lambda record: (record.created_at, record.match_id),
        )
        return tuple(record.match_id for record in found)

    async def history(
        self, user_id: UserId, *, limit: int, before: HistoryCursor | None = None
    ) -> tuple[HistoryEntry, ...]:
        """Return the user's matches, newest first, derived from the match rows.

        :param user_id: The user whose seats to look for.
        :param limit: The most entries to return; at least 1.
        :param before: The previous page's last match.
        :raises ValueError: If ``limit`` is below 1.
        """
        if limit < 1:
            msg = f"a history page lists at least one match, not {limit}"
            raise ValueError(msg)
        rows = self._committed.matches | self._staged.matches
        entries = (
            HistoryEntry.of(record)
            for record in rows.values()
            if user_id in (record.seats.white, record.seats.black)
        )
        return newest_first(entries, before=before, limit=limit)

    async def exhibitions(self, *, limit: int) -> tuple[MatchRecord, ...]:
        """Return the exhibitions, newest first by creation time, then id.

        :param limit: The most rows to return; at least 1.
        :raises ValueError: If ``limit`` is below 1.
        """
        if limit < 1:
            msg = f"a list of exhibitions holds at least one match, not {limit}"
            raise ValueError(msg)
        rows = self._committed.matches | self._staged.matches
        found = sorted(
            (record for record in rows.values() if record.is_exhibition),
            key=lambda record: (record.created_at, record.match_id),
            reverse=True,
        )
        return tuple(found[:limit])

    def _exists(self, match_id: MatchId) -> bool:
        """Tell whether the unit of work sees the match's row."""
        return match_id in self._staged.matches or match_id in self._committed.matches

    def _log(self, match_id: MatchId) -> list[RecordedEvent]:
        """Return the match's log as the unit of work sees it, committed then staged."""
        committed = self._committed.events.get(match_id, [])
        return committed + self._staged.events.get(match_id, [])


class InMemoryUnitOfWork:
    """One command's transaction over the in-memory repositories.

    Build it with :meth:`InMemoryDatabase.unit_of_work`.

    :param committed: The database's committed data.
    """

    __slots__ = (
        "_bot_tokens",
        "_committed",
        "_matches",
        "_sessions",
        "_staged",
        "_users",
    )

    def __init__(self, committed: _Tables) -> None:
        """Open a unit of work with nothing staged."""
        self._committed = committed
        self._staged = _Tables()
        self._bind()

    @property
    def matches(self) -> InMemoryMatchRepository:
        """The matches, their logs and their commands."""
        return self._matches

    @property
    def users(self) -> InMemoryUserRepository:
        """The users."""
        return self._users

    @property
    def sessions(self) -> InMemorySessionRepository:
        """The sessions."""
        return self._sessions

    @property
    def bot_tokens(self) -> InMemoryBotTokenRepository:
        """The bot tokens."""
        return self._bot_tokens

    async def commit(self) -> None:
        """Apply every staged write, or none of them.

        :raises DuplicateIdError: If an id was taken meanwhile.
        :raises VersionConflictError: If another unit of work appended to one of the
            matches first, recording the same command id or another one.
        """
        try:
            self._check()
        except ConflictError:
            await self.rollback()
            raise
        committed, staged = self._committed, self._staged
        committed.users.update(staged.users)
        committed.sessions.update(staged.sessions)
        for token_hash, expires_at in staged.session_extensions.items():
            session = committed.sessions.get(token_hash)
            if session is not None:
                committed.sessions[token_hash] = session.extended_to(expires_at)
        for user_id in staged.removed_users:
            committed.users.pop(user_id, None)
        for token_hash in staged.removed_sessions:
            committed.sessions.pop(token_hash, None)
        committed.bot_tokens.update(staged.bot_tokens)
        for token_id in staged.token_revocations.keys() | staged.token_uses.keys():
            committed.bot_tokens[token_id] = committed.bot_tokens[
                token_id
            ].with_changes(
                revoked_at=staged.token_revocations.get(token_id),
                used_at=staged.token_uses.get(token_id),
            )
        committed.matches.update(staged.matches)
        for match_id, events in staged.events.items():
            committed.events.setdefault(match_id, []).extend(events)
        await self.rollback()

    async def rollback(self) -> None:
        """Drop every staged write."""
        self._staged = _Tables()
        self._bind()

    async def __aenter__(self) -> Self:
        """Start the unit of work."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Drop whatever was not committed; let any exception through."""
        await self.rollback()

    def _bind(self) -> None:
        """Point the repositories at the committed data and the current stage."""
        self._users = InMemoryUserRepository(self._committed, self._staged)
        self._sessions = InMemorySessionRepository(self._committed, self._staged)
        self._bot_tokens = InMemoryBotTokenRepository(self._committed, self._staged)
        self._matches = InMemoryMatchRepository(self._committed, self._staged)

    def _check(self) -> None:
        """Raise if a staged write conflicts with what was committed meanwhile.

        A command id taken meanwhile always comes with events appended meanwhile, so
        the version check catches it too.
        """
        committed, staged = self._committed, self._staged
        taken = (
            staged.users.keys() & committed.users.keys()
            or staged.sessions.keys() & committed.sessions.keys()
            or staged.new_matches & committed.matches.keys()
            or any(
                token.conflict_with(other) is not None
                for token in staged.bot_tokens.values()
                for other in committed.bot_tokens.values()
            )
        )
        if taken:
            msg = "an id was taken by another unit of work, which committed first"
            raise DuplicateIdError(msg)
        for match_id, events in staged.events.items():
            version = committed.version(match_id)
            if events[0].seq != version + 1:
                msg = (
                    f"match {match_id} reached version {version} before this unit of "
                    f"work committed the events it appended after version "
                    f"{events[0].seq - 1}"
                )
                raise VersionConflictError(msg)
