"""One command's transaction over the PostgreSQL repositories (ADR-009).

A :class:`PostgresUnitOfWork` owns one ``AsyncSession``, whose transaction runs in READ
COMMITTED. Its repositories stage every write; :meth:`~PostgresUnitOfWork.commit`
writes the stage in one transaction, in this order, then commits:

1. the new users and sessions;
2. the new match rows with their history rows, then the changed matches' rows and
   history results;
3. the commands, then the events.

The keys refuse what another unit of work committed meanwhile: an id
(``DuplicateIdError``), a command id (``DuplicateCommandError``) or a ``seq``
(``VersionConflictError``). Then nothing of the unit of work is written, its stage is
empty, and it can be used again. Leaving the unit of work without a commit rolls back.
"""

from types import TracebackType
from typing import Self

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backgammon_server.infrastructure.postgres import tables
from backgammon_server.infrastructure.postgres.errors import storage_errors
from backgammon_server.infrastructure.postgres.repositories import (
    PostgresMatchRepository,
    PostgresSessionRepository,
    PostgresUserRepository,
)
from backgammon_server.infrastructure.postgres.rows import (
    command_row,
    event_row,
    history_result,
    history_rows,
    match_row,
    session_row,
    user_row,
)
from backgammon_server.infrastructure.postgres.stage import Stage

__all__ = ["PostgresUnitOfWork"]


class PostgresUnitOfWork:
    """One command's transaction over the PostgreSQL repositories.

    Build it with
    :meth:`~backgammon_server.infrastructure.postgres.database.PostgresDatabase.unit_of_work`.

    :param sessions: The factory of the database's sessions.
    """

    __slots__ = ("_matches", "_session", "_sessions", "_stage", "_users")

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        """Open a session, which takes no connection until its first statement."""
        self._session = sessions()
        self._stage = Stage()
        self._users = PostgresUserRepository(self._session, self._stage)
        self._sessions = PostgresSessionRepository(self._session, self._stage)
        self._matches = PostgresMatchRepository(self._session, self._stage)

    @property
    def matches(self) -> PostgresMatchRepository:
        """The matches, their logs and their commands."""
        return self._matches

    @property
    def users(self) -> PostgresUserRepository:
        """The users."""
        return self._users

    @property
    def sessions(self) -> PostgresSessionRepository:
        """The sessions."""
        return self._sessions

    async def commit(self) -> None:
        """Write every staged row and commit, or write none of them.

        :raises ConflictError: If a key refuses a row that another unit of work
            committed meanwhile; then nothing is written and the stage is empty.
        :raises StorageError: If the database fails otherwise.
        """
        committed = False
        try:
            with storage_errors():
                await self._write()
                await self._session.commit()
            committed = True
        finally:
            if committed:
                self._stage.clear()
            else:
                await self.rollback()

    async def rollback(self) -> None:
        """Drop every staged write, and end the session's transaction.

        :raises StorageError: If the database fails.
        """
        self._stage.clear()
        with storage_errors():
            await self._session.rollback()

    async def __aenter__(self) -> Self:
        """Start the unit of work."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Roll back whatever was not committed, and give the connection back."""
        try:
            await self.rollback()
        finally:
            with storage_errors():
                await self._session.close()

    async def _write(self) -> None:
        """Write the stage, one statement per table that has staged rows."""
        stage, session = self._stage, self._session
        if stage.users:
            rows = [user_row(user) for user in stage.users.values()]
            await session.execute(insert(tables.users), rows)
        if stage.sessions:
            rows = [session_row(browser) for browser in stage.sessions.values()]
            await session.execute(insert(tables.sessions), rows)
        if stage.new_matches:
            rows = [match_row(match) for match in stage.new_matches.values()]
            await session.execute(insert(tables.matches), rows)
            history = [
                row
                for match in stage.new_matches.values()
                for row in history_rows(match)
            ]
            await session.execute(insert(tables.match_history), history)
        for match in stage.updated_matches.values():
            await session.execute(
                update(tables.matches)
                .where(tables.matches.c.id == match.match_id)
                .values(match_row(match))
            )
            await session.execute(
                update(tables.match_history)
                .where(tables.match_history.c.match_id == match.match_id)
                .values(history_result(match))
            )
        commands = [
            command_row(staged.match_id, staged.cmd_id, staged.events)
            for staged in stage.appends
            if staged.cmd_id is not None
        ]
        if commands:
            await session.execute(insert(tables.match_commands), commands)
        events = [
            event_row(staged.match_id, event)
            for staged in stage.appends
            for event in staged.events
        ]
        if events:
            await session.execute(insert(tables.match_events), events)
