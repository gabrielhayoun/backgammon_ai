"""The PostgreSQL repositories: users, sessions, bot tokens and matches (ADR-009).

Each repository belongs to one unit of work. It reads through the unit of work's
``AsyncSession``, its staged writes first, and it stages its writes, which the commit
writes (:class:`~backgammon_server.infrastructure.postgres.stage.Stage`). A write is
refused as soon as the unit of work can see that it conflicts, staged or committed; the
database's keys refuse at the commit what other units of work committed meanwhile.

Every statement runs inside
:func:`~backgammon_server.infrastructure.postgres.errors.storage_errors`, so the
application sees the ports' errors only.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Final, cast

from sqlalchemy import (
    ColumnElement,
    Executable,
    and_,
    delete,
    exists,
    func,
    or_,
    select,
    tuple_,
)
from sqlalchemy.engine import CursorResult, Result
from sqlalchemy.ext.asyncio import AsyncSession

from backgammon_engine import Event, MatchDecider, MatchState, Phase
from backgammon_server.application.bot_tokens import BotToken
from backgammon_server.application.commentary import (
    Commentary,
    Remark,
    number_remarks,
)
from backgammon_server.application.errors import (
    BotTokenNotFoundError,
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
    commentary_of,
    entry_of,
    record_of,
    recorded_event_of,
    session_of,
    snapshot_of,
    token_of,
    user_of,
)
from backgammon_server.infrastructure.postgres.stage import Stage, StagedAppend

__all__ = [
    "PostgresBotTokenRepository",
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

    async def bots(self) -> tuple[User, ...]:
        """Return the users of kind bot, oldest first by creation time, then id."""
        rows = await _rows(
            self._session,
            select(tables.users).where(tables.users.c.kind == UserKind.BOT.value),
        )
        bots = {user.id: user for user in map(user_of, rows)}
        bots.update(
            (user.id, user)
            for user in self._stage.users.values()
            if user.kind is UserKind.BOT
        )
        return tuple(sorted(bots.values(), key=lambda user: (user.created_at, user.id)))

    async def remove_idle_guests(
        self, *, session_expired_before: datetime
    ) -> RemovedGuests:
        """Delete the guests that never played and have no recent session.

        The deletes run inside the unit of work's transaction, so they are its own until
        the commit and a rollback undoes them. They work on the committed rows: the
        guests the unit of work itself staged are not in the database yet, and have a
        session that is recent.

        :param session_expired_before: The cutoff: a session that expires at or after
            it is recent.
        :return: How many guests and sessions were deleted.
        """
        users, sessions = tables.users, tables.sessions
        recent = exists().where(
            sessions.c.user_id == users.c.id,
            sessions.c.expires_at >= session_expired_before,
        )
        played = exists().where(tables.match_history.c.user_id == users.c.id)
        idle = and_(users.c.kind == UserKind.GUEST.value, ~recent, ~played)
        with storage_errors():
            of_idle = await self._session.execute(
                delete(sessions).where(
                    sessions.c.user_id.in_(select(users.c.id).where(idle))
                )
            )
            idle_guests = await self._session.execute(delete(users).where(idle))
        return RemovedGuests(guests=_deleted(idle_guests), sessions=_deleted(of_idle))


class PostgresSessionRepository:
    """The sessions, keyed by the hash of their ids, as one unit of work sees them.

    An extension is staged apart from the session, and the commit writes it as an update
    that never shortens a session, so two extensions that race leave the later one.
    """

    __slots__ = ("_session", "_stage")

    def __init__(self, session: AsyncSession, stage: Stage) -> None:
        """Read through ``session`` after ``stage``, and write to ``stage``."""
        self._session = session
        self._stage = stage

    async def add(self, session: Session) -> None:
        """Stage a new session.

        :param session: The session.
        :raises DuplicateIdError: If a session with this hash exists, now or at the
            commit; the message never shows it.
        """
        taken = session.token_hash in self._stage.sessions or await _found(
            self._session, tables.sessions.c.token_hash == session.token_hash
        )
        if taken:
            msg = "a session with this id already exists"
            raise DuplicateIdError(msg)
        self._stage.sessions[session.token_hash] = session

    async def get(self, token_hash: TokenHash) -> Session | None:
        """Return the session, or ``None``.

        :param token_hash: The hash of the session's id.
        """
        staged = self._stage.sessions.get(token_hash)
        if staged is None:
            rows = await _rows(
                self._session,
                select(tables.sessions).where(
                    tables.sessions.c.token_hash == token_hash
                ),
            )
            if not rows:
                return None
            staged = session_of(rows[0])
        extension = self._stage.session_extensions.get(token_hash)
        return staged if extension is None else staged.extended_to(extension)

    async def extend(self, token_hash: TokenHash, *, expires_at: datetime) -> None:
        """Stage the extension of a session; the later expiry stays.

        :param token_hash: The hash of the session's id.
        :param expires_at: The new expiry.
        :raises SessionNotFoundError: If the unit of work sees no such session.
        """
        if await self.get(token_hash) is None:
            msg = "no session has this id"
            raise SessionNotFoundError(msg)
        staged = self._stage.session_extensions.get(token_hash)
        self._stage.session_extensions[token_hash] = (
            expires_at if staged is None else max(staged, expires_at)
        )


class PostgresBotTokenRepository:
    """The bot tokens, as one unit of work sees them.

    Revoking and using a token are staged apart from the token, and the commit writes
    each as an update of its own column, so a use never undoes a revocation.
    """

    __slots__ = ("_session", "_stage")

    def __init__(self, session: AsyncSession, stage: Stage) -> None:
        """Read through ``session`` after ``stage``, and write to ``stage``."""
        self._session = session
        self._stage = stage

    async def add(self, token: BotToken) -> None:
        """Stage a new token.

        :param token: The token.
        :raises DuplicateIdError: If a token with this id, prefix or hash exists, now or
            at the commit; the message never shows the prefix or the hash.
        """
        clash = or_(
            tables.bot_tokens.c.id == token.id,
            tables.bot_tokens.c.prefix == token.prefix,
            tables.bot_tokens.c.token_hash == token.token_hash,
        )
        rows = await _rows(self._session, select(tables.bot_tokens).where(clash))
        for other in (*self._stage.bot_tokens.values(), *map(token_of, rows)):
            if (taken := token.conflict_with(other)) is not None:
                raise DuplicateIdError(taken)
        self._stage.bot_tokens[token.id] = token

    async def by_hash(self, token_hash: TokenHash) -> BotToken | None:
        """Return the token with this digest, or ``None``.

        :param token_hash: The digest.
        """
        for token in self._stage.bot_tokens.values():
            if token.token_hash == token_hash:
                return self._seen(token)
        return await self._stored(tables.bot_tokens.c.token_hash == token_hash)

    async def by_prefix(self, prefix: str) -> BotToken | None:
        """Return the token with this display prefix, or ``None``.

        :param prefix: The display prefix.
        """
        for token in self._stage.bot_tokens.values():
            if token.prefix == prefix:
                return self._seen(token)
        return await self._stored(tables.bot_tokens.c.prefix == prefix)

    async def all(self) -> tuple[BotToken, ...]:
        """Return every token, oldest first by creation time, then id."""
        rows = await _rows(self._session, select(tables.bot_tokens))
        tokens = {token.id: token for token in map(token_of, rows)}
        tokens.update(self._stage.bot_tokens)
        seen = (self._seen(token) for token in tokens.values())
        return tuple(sorted(seen, key=lambda token: (token.created_at, token.id)))

    async def revoke(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Stage the revocation of a token; the first revocation time stays.

        :param token_id: The token.
        :param at: When it was revoked.
        :raises BotTokenNotFoundError: If the token does not exist.
        """
        await self._require(token_id)
        self._stage.token_revocations.setdefault(token_id, at)

    async def touch(self, token_id: BotTokenId, *, at: datetime) -> None:
        """Stage a use of a token; the latest time stays.

        :param token_id: The token.
        :param at: When it was used.
        :raises BotTokenNotFoundError: If the token does not exist.
        """
        await self._require(token_id)
        staged = self._stage.token_uses.get(token_id)
        self._stage.token_uses[token_id] = at if staged is None else max(staged, at)

    async def _stored(self, condition: ColumnElement[bool]) -> BotToken | None:
        """Return the stored token that meets the condition, as this unit sees it.

        Its own revocation and use are applied.
        """
        rows = await _rows(self._session, select(tables.bot_tokens).where(condition))
        return self._seen(token_of(rows[0])) if rows else None

    def _seen(self, token: BotToken) -> BotToken:
        """Return the token with this unit of work's own revocation and use applied."""
        return token.with_changes(
            revoked_at=self._stage.token_revocations.get(token.id),
            used_at=self._stage.token_uses.get(token.id),
        )

    async def _require(self, token_id: BotTokenId) -> None:
        """Raise if the unit of work sees no token with this id."""
        exists = token_id in self._stage.bot_tokens or await _found(
            self._session, tables.bot_tokens.c.id == token_id
        )
        if not exists:
            msg = f"no bot token has id {token_id}"
            raise BotTokenNotFoundError(msg)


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
        :param remarks: What the seat said; staged as commentary of the first event,
            and written with the events at the commit.
        :return: The events as recorded; the first carries the commentary.
        :raises ValueError: If ``events`` is empty, or two remarks share an author and
            a kind.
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
        stored = await self._with_commentary(
            match_id, tuple(recorded_event_of(row) for row in rows)
        )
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
        return await self._with_commentary(
            match_id, tuple(recorded_event_of(row) for row in rows)
        )

    async def recent_commentary(
        self, match_id: MatchId, *, limit: int
    ) -> tuple[Commentary, ...]:
        """Return the match's last ``limit`` lines of commentary, oldest first.

        The stored lines come from the match's key, newest first; the unit of work's
        staged ones, which are newer, follow them.

        :param match_id: The match.
        :param limit: The most lines to return; at least 1.
        :raises ValueError: If ``limit`` is below 1.
        :raises CodecError: If a stored line cannot be read.
        """
        if limit < 1:
            msg = f"a tail of commentary holds at least one line, not {limit}"
            raise ValueError(msg)
        said = tables.match_commentary
        rows = await _rows(
            self._session,
            select(said)
            .where(said.c.match_id == match_id)
            .order_by(said.c.seq.desc(), said.c.author.desc(), said.c.kind.desc())
            .limit(limit),
        )
        stored = _in_order(commentary_of(row) for row in reversed(rows))
        staged = (
            line for event in self._stage.events(match_id) for line in event.commentary
        )
        return (*stored, *staged)[-limit:]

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

    async def exhibitions(self, *, limit: int) -> tuple[MatchRecord, ...]:
        """Return the exhibitions, newest first, through ``ix_matches_exhibitions``.

        The unit of work's staged exhibitions then replace their stored rows, as its
        commit would; a staged one may take a place in the list or push another out of
        it, so the query reads one row more for each of them.

        :param limit: The most rows to return; at least 1.
        :raises ValueError: If ``limit`` is below 1.
        :raises CodecError: If a row cannot be read, or its snapshot can be neither
            read nor rebuilt.
        """
        if limit < 1:
            msg = f"a list of exhibitions holds at least one match, not {limit}"
            raise ValueError(msg)
        staged = [
            record
            for record in (
                *self._stage.new_matches.values(),
                *self._stage.updated_matches.values(),
            )
            if record.is_exhibition
        ]
        matches = tables.matches
        statement = (
            select(matches)
            .where(matches.c.exhibition_by.is_not(None))
            .order_by(matches.c.created_at.desc(), matches.c.id.desc())
            .limit(limit + len(staged))
        )
        found: dict[MatchId, MatchRecord] = {}
        for row in await _rows(self._session, statement):
            snapshot = snapshot_of(row)
            match_id = MatchId(as_text(row["id"], "an exhibition row.id"))
            state, version = (
                await self._rebuilt(match_id) if snapshot is None else snapshot
            )
            found[match_id] = record_of(row, state, version)
        found.update((record.match_id, record) for record in staged)
        ordered = sorted(
            found.values(),
            key=lambda record: (record.created_at, record.match_id),
            reverse=True,
        )
        return tuple(ordered[:limit])

    async def _with_commentary(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> tuple[RecordedEvent, ...]:
        """Return the stored events, each with the commentary stored beside it.

        One query reads the lines of the range of ``seq`` the events cover.
        """
        if not events:
            return events
        said = tables.match_commentary
        rows = await _rows(
            self._session,
            select(said).where(
                said.c.match_id == match_id,
                said.c.seq.between(events[0].seq, events[-1].seq),
            ),
        )
        lines: dict[int, list[Commentary]] = {}
        for line in (commentary_of(row) for row in rows):
            lines.setdefault(line.seq, []).append(line)
        return tuple(
            replace(event, commentary=_in_order(lines.get(event.seq, ())))
            for event in events
        )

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


def _in_order(lines: Iterable[Commentary]) -> tuple[Commentary, ...]:
    """Return the lines by event, author and kind, as the application numbers them.

    The order is Python's, whatever collation the database sorts text with.
    """
    return tuple(sorted(lines, key=lambda line: (line.seq, line.author, line.kind)))


async def _rows(
    session: AsyncSession, statement: Executable
) -> list[dict[str, object]]:
    """Run a query and return its rows, each a mapping of column names to values."""
    with storage_errors():
        result = await session.execute(statement)
        rows = result.mappings().all()
    return [{str(column): value for column, value in row.items()} for row in rows]


def _deleted(result: Result[()]) -> int:
    """Return how many rows a DELETE deleted: it answers with a cursor result."""
    return cast("CursorResult[()]", result).rowcount


async def _found(session: AsyncSession, condition: ColumnElement[bool]) -> bool:
    """Tell whether any row of the condition's table meets it."""
    with storage_errors():
        found = await session.scalar(select(select(1).where(condition).exists()))
    return found is True
