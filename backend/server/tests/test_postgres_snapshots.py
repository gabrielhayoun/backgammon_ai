"""Snapshots that cannot be read are rebuilt from the log (spec BG-35, I007, Q012).

A snapshot is a cache of the fold of the match's log (ADR-004). When its schema version
is not the one the codec reads, or its JSON is damaged, reading the match folds the
whole log instead, staged events included, and leaves the row as it was.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final, LiteralString

import psycopg
import pytest
from server_builders import ALICE, BOB, DECIDER, NOW, created, run, run_async

from backgammon_engine import (
    Dice,
    MatchCreated,
    MatchState,
    PlayId,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
)
from backgammon_server.application.ids import CmdId, MatchId
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.infrastructure.postgres import CodecError, PostgresDatabase

MATCH: Final = MatchId("m-1")
CREATION: Final = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)
OPENING: Final = StartGame(opening=Dice(3, 1))
PLAY: Final = SubmitPlay(side=Side.WHITE, play_id=PlayId(0))
OPENED: Final = run(created(), OPENING)
"""The match after its opening roll, at version 3: created, started, opened."""


@asynccontextmanager
async def stored_match(url: str) -> AsyncIterator[PostgresDatabase]:
    """Store a match at version 3, its snapshot current; dispose of the store after."""
    database = PostgresDatabase(url)
    try:
        async with database.unit_of_work() as uow:
            await uow.matches.add(a_record(created(), 1))
            await uow.matches.append(
                MATCH, (CREATION,), expected_version=0, cmd_id=None, recorded_at=NOW
            )
            await uow.matches.append(
                MATCH,
                DECIDER.decide(created(), OPENING),
                expected_version=1,
                cmd_id=CmdId("c-1"),
                recorded_at=NOW,
            )
            await uow.matches.update(a_record(OPENED, 3))
            await uow.commit()
        yield database
    finally:
        await database.dispose()


def a_record(state: MatchState, version: int) -> MatchRecord:
    return MatchRecord(
        match_id=MATCH,
        seats=Seats(white=ALICE.id, black=BOB.id),
        state=state,
        version=version,
        created_at=NOW,
        updated_at=NOW,
    )


def damage(url: str, statement: LiteralString) -> None:
    """Change the stored snapshot with SQL, as an older release or a bad tool would."""
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(statement)


DAMAGES: Final[dict[str, LiteralString]] = {
    "an older schema version": "UPDATE matches SET snapshot_schema_version = 0",
    "a newer schema version": "UPDATE matches SET snapshot_schema_version = 2",
    "damaged JSON": """UPDATE matches SET snapshot = '{"phase": "lunch"}'""",
    "a snapshot that is no object": "UPDATE matches SET snapshot = '[1, 2]'",
}


@pytest.mark.parametrize("statement", DAMAGES.values(), ids=list(DAMAGES))
@run_async
async def test_an_unreadable_snapshot_is_rebuilt_from_the_log(
    database_url: str, statement: LiteralString
) -> None:
    async with stored_match(database_url) as database:
        damage(database_url, statement)

        async with database.unit_of_work() as uow:
            record = await uow.matches.get(MATCH)

    assert record == a_record(OPENED, 3)


@run_async
async def test_a_rebuild_folds_the_staged_events_too(database_url: str) -> None:
    async with stored_match(database_url) as database:
        damage(database_url, DAMAGES["damaged JSON"])

        async with database.unit_of_work() as uow:
            await uow.matches.append(
                MATCH,
                DECIDER.decide(OPENED, PLAY),
                expected_version=3,
                cmd_id=CmdId("c-2"),
                recorded_at=NOW,
            )
            record = await uow.matches.get(MATCH)

    assert record is not None
    assert (record.state, record.version) == (run(OPENED, PLAY), 4)


@run_async
async def test_reading_leaves_the_damaged_row_as_it_was(database_url: str) -> None:
    async with stored_match(database_url) as database:
        damage(database_url, DAMAGES["an older schema version"])

        async with database.unit_of_work() as uow:
            await uow.matches.get(MATCH)

    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT snapshot_schema_version FROM matches"
        ).fetchone()
    assert row == (0,)


@run_async
async def test_an_unreadable_snapshot_without_a_log_cannot_be_rebuilt(
    database_url: str,
) -> None:
    database = PostgresDatabase(database_url)
    try:
        async with database.unit_of_work() as uow:
            await uow.matches.add(a_record(created(), 1))
            await uow.commit()
        damage(database_url, DAMAGES["damaged JSON"])

        async with database.unit_of_work() as uow:
            with pytest.raises(CodecError, match="no events to rebuild it from"):
                await uow.matches.get(MATCH)
    finally:
        await database.dispose()
