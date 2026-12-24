"""Units of work racing on PostgreSQL: exactly one commits (spec BG-35, I004, Q019).

The contract suite's units of work commit one after the other, within one task. Here
they commit at the same moment, each on its own connection, so that PostgreSQL's own
waiting and its keys decide: whatever the order the database sees them in, exactly one
commits, and the others get the conflict the ports promise.
"""

import asyncio
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Final

from server_builders import ALICE, BOB, NOW, created, run_async

from backgammon_engine import Dice, DiceRolled, MatchCreated, SeatId, Side
from backgammon_server.application.errors import (
    DuplicateCommandError,
    VersionConflictError,
)
from backgammon_server.application.ids import CmdId, MatchId
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.infrastructure.postgres import PostgresDatabase

MATCH: Final = MatchId("m-1")
ROUNDS: Final = 20
"""How many races each test runs, one after the other on the same match."""

MANY_WRITERS: Final = 5
"""How many units of work race in the test of many writers."""

CREATION: Final = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)
ROLL: Final = DiceRolled(side=Side.WHITE, dice=Dice(3, 1))


@asynccontextmanager
async def opened(url: str) -> AsyncIterator[PostgresDatabase]:
    """Open the database at ``url`` with a match at version 1; dispose of it after."""
    database = PostgresDatabase(url)
    try:
        async with database.unit_of_work() as uow:
            await uow.matches.add(
                MatchRecord(
                    match_id=MATCH,
                    seats=Seats(white=ALICE.id, black=BOB.id),
                    state=created(),
                    version=1,
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
            await uow.matches.append(
                MATCH, (CREATION,), expected_version=0, cmd_id=None, recorded_at=NOW
            )
            await uow.commit()
        yield database
    finally:
        await database.dispose()


async def race(
    database: PostgresDatabase, cmd_ids: Sequence[str], version: int
) -> list[BaseException | None]:
    """Let one unit of work per command id append after ``version``, then commit them
    all at once; return what each commit gave: ``None``, or its error."""
    async with AsyncExitStack() as stack:
        writers = [
            await stack.enter_async_context(database.unit_of_work()) for _ in cmd_ids
        ]
        for writer, cmd_id in zip(writers, cmd_ids, strict=True):
            await writer.matches.append(
                MATCH,
                (ROLL,),
                expected_version=version,
                cmd_id=CmdId(cmd_id),
                recorded_at=NOW,
            )
        return await asyncio.gather(
            *(writer.commit() for writer in writers), return_exceptions=True
        )


async def log_of(database: PostgresDatabase) -> list[str | None]:
    """Return the command id of each event of the match's log, in order."""
    async with database.unit_of_work() as uow:
        return [event.cmd_id for event in await uow.matches.events(MATCH)]


@run_async
async def test_two_writers_after_one_version_commit_at_once_and_one_wins(
    database_url: str,
) -> None:
    async with opened(database_url) as database:
        for version in range(1, ROUNDS + 1):
            ids = (f"white-{version}", f"black-{version}")

            results = await race(database, ids, version)

            winners = [
                cmd for cmd, result in zip(ids, results, strict=True) if result is None
            ]
            losers = [result for result in results if result is not None]
            assert len(winners) == 1
            assert [type(error) for error in losers] == [VersionConflictError]
            assert (await log_of(database))[-1] == winners[0]

        assert len(await log_of(database)) == ROUNDS + 1


@run_async
async def test_two_writers_of_one_command_commit_at_once_and_it_is_recorded_once(
    database_url: str,
) -> None:
    async with opened(database_url) as database:
        for version in range(1, ROUNDS + 1):
            cmd_id = f"c-{version}"

            results = await race(database, (cmd_id, cmd_id), version)

            assert results.count(None) == 1
            assert [type(error) for error in results if error is not None] == [
                DuplicateCommandError
            ]
            async with database.unit_of_work() as uow:
                recorded = await uow.matches.command_events(MATCH, CmdId(cmd_id))
            assert [event.seq for event in recorded] == [version + 1]

        assert len(await log_of(database)) == ROUNDS + 1


@run_async
async def test_of_many_writers_after_one_version_exactly_one_commits(
    database_url: str,
) -> None:
    async with opened(database_url) as database:
        ids = [f"c-{index}" for index in range(MANY_WRITERS)]

        results = await race(database, ids, 1)

        assert results.count(None) == 1
        assert all(
            isinstance(error, VersionConflictError)
            for error in results
            if error is not None
        )
        winner = ids[results.index(None)]
        assert await log_of(database) == [None, winner]
