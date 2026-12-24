"""The PostgreSQL repositories: users, sessions, and matches with their logs (ADR-009).

Each repository belongs to one unit of work. It reads through the unit of work's
``AsyncSession``, its staged writes first, and it stages its writes, which the commit
writes (:class:`~backgammon_server.infrastructure.postgres.stage.Stage`). A write is
refused as soon as the unit of work can see that it conflicts, staged or committed; the
database's keys refuse at the commit what other units of work committed meanwhile.

Every statement runs inside
:func:`~backgammon_server.infrastructure.postgres.errors.storage_errors`, so the
application sees the ports' errors only.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Final

from sqlalchemy import ColumnElement, Executable, and_, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from backgammon_engine import Event, MatchDecider, MatchState, Phase
from backgammon_server.application.errors import (
    DuplicateCommandError,
    DuplicateIdError,
    MatchNotFoundError,
    VersionConflictError,
)
from backgammon_server.application.history import (
    HistoryCursor,
    HistoryEntry,
    newest_first,
)
from backgammon_server.application.identity import Session, User
from backgammon_server.application.ids import CmdId, MatchId, SessionId, UserId
from backgammon_server.application.matches import MatchRecord, RecordedEvent
from backgammon_server.infrastructure.postgres import tables
from backgammon_server.infrastructure.postgres.errors import storage_errors
from backgammon_server.infrastructure.postgres.readers import (
    CodecError,
    as_int,
    as_moment,
    as_text,
)
from backgammon_server.infrastructure.postgres.rows import (
    entry_of,
    record_of,
    recorded_event_of,
    session_of,
    snapshot_of,
    user_of,
)
from backgammon_server.infrastructure.postgres.stage import Stage, StagedAppend

__all__ = [
    "PostgresMatchRepository",
    "PostgresSessionRepository",
    "PostgresUserRepository",
]

_DECIDER: Final = MatchDecider()
"""The engine's decider, which rebuilds a snapshot that cannot be read."""


class PostgresUserRepository:
    """The users, as one unit of work sees them."""

    __slots__ = ("_session", "_stage")

    def __init__(self, session: AsyncSession, stage: Stage) -> None:
        """Read through ``session`` after ``stage``, and write to ``stage``."""
        self._session = session
        self._stage = stage

    async def add(self, user: User) -> None:
        """Stage a new user.

        :param user: The user.
        :raises DuplicateIdError: If a user with this id exists, now or at the commit.
        """
        taken = user.id in self._stage.users or await _found(
            self._session, tables.users.c.id == user.id
        )
        if taken:
            msg = f"a user with id {user.id} already exists"
            raise DuplicateIdError(msg)
        self._stage.users[user.id] = user

    async def get(self, user_id: UserId) -> User | None:
        """Return the user, or ``None``.

        :param user_id: The user.
        """
        staged = self._stage.users.get(user_id)
        if staged is not None:
            return staged
        rows = await _rows(
            self._session, select(tables.users).where(tables.users.c.id == user_id)
        )
        return user_of(rows[0]) if rows else None


class PostgresSessionRepository:
    """The sessions, as one unit of work sees them."""

    __slots__ = ("_session", "_stage")

    def __init__(self, session: AsyncSession, stage: Stage) -> None:
        """Read through ``session`` after ``stage``, and write to ``stage``."""
        self._session = session
        self._stage = stage

    async def add(self, session: Session) -> None:
        """Stage a new session.

        :param session: The session.
        :raises DuplicateIdError: If a session with this id exists, now or at the
            commit; the message never shows the id, which is a secret.
        """
        taken = session.id in self._stage.sessions or await _found(
            self._session, tables.sessions.c.id == session.id
        )
        if taken:
            msg = "a session with this id already exists"
            raise DuplicateIdError(msg)
        self._stage.sessions[session.id] = session

    async def get(self, session_id: SessionId) -> Session | None:
        """Return the session, or ``None``.

        :param session_id: The session.
        """
        staged = self._stage.sessions.get(session_id)
        if staged is not None:
            return staged
        rows = await _rows(
            self._session,
            select(tables.sessions).where(tables.sessions.c.id == session_id),
        )
        return session_of(rows[0]) if rows else None


class PostgresMatchRepository:
    """The matches, their logs and their commands, as one unit of work sees them."""

    __slots__ = ("_session", "_stage")

    def __init__(self, session: AsyncSession, stage: Stage) -> None:
        """Read through ``session`` after ``stage``, and write to ``stage``."""
        self._session = session
        self._stage = stage

    async def add(self, match: MatchRecord) -> None:
        """Stage a new match's row.

        :param match: The row.
        :raises DuplicateIdError: If a match with this id exists, now or at the commit.
        """
        if await self._exists(match.match_id):
            msg = f"a match with id {match.match_id} already exists"
            raise DuplicateIdError(msg)
        self._stage.new_matches[match.match_id] = match

    async def get(self, match_id: MatchId) -> MatchRecord | None:
        """Return the match's row, its snapshot rebuilt from the log if unreadable.

        :param match_id: The match.
        :raises CodecError: If the row cannot be read, or its snapshot can be neither
            read nor rebuilt.
        """
        staged = self._stage.match(match_id)
        if staged is not None:
            return staged
        rows = await _rows(
            self._session,
            select(tables.matches).where(tables.matches.c.id == match_id),
        )
        if not rows:
            return None
        snapshot = snapshot_of(rows[0])
        state, version = await self._rebuilt(match_id) if snapshot is None else snapshot
        return record_of(rows[0], state, version)

    async def update(self, match: MatchRecord) -> None:
        """Stage a new row for an existing match.

        :param match: The row.
        :raises MatchNotFoundError: If the match does not exist.
        """
        if match.match_id in self._stage.new_matches:
            self._stage.new_matches[match.match_id] = match
            return
        if not await self._exists(match.match_id):
            msg = f"no match has id {match.match_id}"
            raise MatchNotFoundError(msg)
        self._stage.updated_matches[match.match_id] = match

    async def append(
        self,
        match_id: MatchId,
        events: Sequence[Event],
        *,
        expected_version: int,
        cmd_id: CmdId | None,
        recorded_at: datetime,
    ) -> tuple[RecordedEvent, ...]:
        """Stage events after the match's version, numbered from the next ``seq``.

        :param match_id: The match.
        :param events: The events; at least one.
        :param expected_version: The version they were decided on.
        :param cmd_id: The command that caused them.
        :param recorded_at: When they are recorded.
        :return: The events as recorded.
        :raises ValueError: If ``events`` is empty.
        :raises MatchNotFoundError: If the match does not exist.
        :raises VersionConflictError: If the match is at another version, now or at
            the commit.
        :raises DuplicateCommandError: If the match has recorded ``cmd_id``, now or
            at the commit.
        """
        if not events:
            msg = "an append records at least one event"
            raise ValueError(msg)
        if not await self._exists(match_id):
            msg = f"no match has id {match_id}, so nothing can be appended to it"
            raise MatchNotFoundError(msg)
        version = await self._version(match_id)
        if expected_version != version:
            msg = (
                f"match {match_id} is at version {version}, not {expected_version}: "
                "another command was recorded first"
            )
            raise VersionConflictError(msg)
        if cmd_id is not None and await self._recorded(match_id, cmd_id):
            msg = f"match {match_id} has already recorded command {cmd_id}"
            raise DuplicateCommandError(msg)
        recorded = tuple(
            RecordedEvent(
                seq=version + offset,
                event=event,
                cmd_id=cmd_id,
                recorded_at=recorded_at,
            )
            for offset, event in enumerate(events, start=1)
        )
        self._stage.appends.append(
            StagedAppend(match_id=match_id, cmd_id=cmd_id, events=recorded)
        )
        return recorded

    async def events(
        self, match_id: MatchId, *, after: int = 0
    ) -> tuple[RecordedEvent, ...]:
        """Return the match's events after ``seq`` ``after``: stored, then staged.

        :param match_id: The match.
        :param after: The last ``seq`` the caller has.
        """
        log = tables.match_events
        rows = await _rows(
            self._session,
            select(log)
            .where(log.c.match_id == match_id, log.c.seq > after)
            .order_by(log.c.seq),
        )
        stored = tuple(recorded_event_of(row) for row in rows)
        staged = tuple(
            event for event in self._stage.events(match_id) if event.seq > after
        )
        return stored + staged

    async def command_events(
        self, match_id: MatchId, cmd_id: CmdId
    ) -> tuple[RecordedEvent, ...]:
        """Return the events ``cmd_id`` recorded in the match, in order.

        :param match_id: The match.
        :param cmd_id: The command.
        """
        staged = self._stage.command(match_id, cmd_id)
        if staged is not None:
            return staged.events
        log, commands = tables.match_events, tables.match_commands
        rows = await _rows(
            self._session,
            select(log)
            .join(
                commands,
                and_(
                    commands.c.match_id == log.c.match_id,
                    log.c.seq.between(commands.c.first_seq, commands.c.last_seq),
                ),
            )
            .where(commands.c.match_id == match_id, commands.c.cmd_id == cmd_id)
            .order_by(log.c.seq),
        )
        return tuple(recorded_event_of(row) for row in rows)

    async def unfinished(self, *, user_id: UserId | None = None) -> tuple[MatchId, ...]:
        """Return the matches not over, all of them or ``user_id``'s, oldest first.

        The stored ones come through the partial index of the unfinished matches; the
        unit of work's staged rows then replace theirs, as its commit would.

        :param user_id: Only the matches where this user holds a seat.
        """
        matches = tables.matches
        statement = select(matches.c.id, matches.c.created_at).where(
            ~matches.c.finished
        )
        if user_id is not None:
            statement = statement.where(
                or_(
                    matches.c.white_user_id == user_id,
                    matches.c.black_user_id == user_id,
                )
            )
        where = "an unfinished match"
        found = {
            MatchId(as_text(row["id"], f"{where}.id")): as_moment(
                row["created_at"], f"{where}.created_at"
            )
            for row in await _rows(self._session, statement)
        }
        staged = (
            *self._stage.new_matches.values(),
            *self._stage.updated_matches.values(),
        )
        for record in staged:
            seated = user_id is None or user_id in (
                record.seats.white,
                record.seats.black,
            )
            if seated and record.state.phase is not Phase.MATCH_OVER:
                found[record.match_id] = record.created_at
            else:
                found.pop(record.match_id, None)
        return tuple(sorted(found, key=lambda match_id: (found[match_id], match_id)))

    async def history(
        self, user_id: UserId, *, limit: int, before: HistoryCursor | None = None
    ) -> tuple[HistoryEntry, ...]:
        """Return the user's matches, newest first, from the history read model.

        The user's rows come through ``ix_match_history_user_started``, newest first,
        before the cursor. The unit of work's staged matches then replace their stored
        entries, as its commit would; a staged match may take a place in the page or
        push another out of it, so the query reads one row more for each of them.

        :param user_id: The user whose seats to look for.
        :param limit: The most entries to return; at least 1.
        :param before: The previous page's last match.
        :raises ValueError: If ``limit`` is below 1.
        """
        if limit < 1:
            msg = f"a history page lists at least one match, not {limit}"
            raise ValueError(msg)
        staged = [
            record
            for record in (
                *self._stage.new_matches.values(),
                *self._stage.updated_matches.values(),
            )
            if user_id in (record.seats.white, record.seats.black)
        ]
        history = tables.match_history
        statement = select(history).where(history.c.user_id == user_id)
        if before is not None:
            statement = statement.where(
                tuple_(history.c.started_at, history.c.match_id)
                < tuple_(before.started_at, before.match_id)
            )
        statement = statement.order_by(
            history.c.started_at.desc(), history.c.match_id.desc()
        ).limit(limit + len(staged))
        entries = {
            entry.match_id: entry
            for entry in (
                entry_of(row) for row in await _rows(self._session, statement)
            )
        }
        entries.update((record.match_id, HistoryEntry.of(record)) for record in staged)
        return newest_first(entries.values(), before=before, limit=limit)

    async def _exists(self, match_id: MatchId) -> bool:
        """Tell whether the unit of work sees the match's row, staged or stored."""
        return match_id in self._stage.new_matches or await _found(
            self._session, tables.matches.c.id == match_id
        )

    async def _version(self, match_id: MatchId) -> int:
        """Return the ``seq`` of the match's last event the unit of work sees."""
        staged = self._stage.version(match_id)
        if staged is not None:
            return staged
        log = tables.match_events
        rows = await _rows(
            self._session,
            select(func.coalesce(func.max(log.c.seq), 0).label("version")).where(
                log.c.match_id == match_id
            ),
        )
        return as_int(rows[0]["version"], "the match's version")

    async def _recorded(self, match_id: MatchId, cmd_id: CmdId) -> bool:
        """Tell whether the match recorded ``cmd_id``, staged or stored."""
        commands = tables.match_commands
        return self._stage.command(match_id, cmd_id) is not None or await _found(
            self._session,
            and_(commands.c.match_id == match_id, commands.c.cmd_id == cmd_id),
        )

    async def _rebuilt(self, match_id: MatchId) -> tuple[MatchState, int]:
        """Fold the match's whole log: its state, and the version of its last event.

        :raises CodecError: If the match has no events to fold.
        """
        log = await self.events(match_id)
        state = _DECIDER.fold(recorded.event for recorded in log)
        if state is None:
            msg = (
                f"match {match_id}'s snapshot cannot be read, and it has no events to "
                "rebuild it from"
            )
            raise CodecError(msg)
        return state, log[-1].seq


async def _rows(
    session: AsyncSession, statement: Executable
) -> list[dict[str, object]]:
    """Run a query and return its rows, each a mapping of column names to values."""
    with storage_errors():
        result = await session.execute(statement)
        rows = result.mappings().all()
    return [{str(column): value for column, value in row.items()} for row in rows]


async def _found(session: AsyncSession, condition: ColumnElement[bool]) -> bool:
    """Tell whether any row of the condition's table meets it."""
    with storage_errors():
        found = await session.scalar(select(select(1).where(condition).exists()))
    return found is True
