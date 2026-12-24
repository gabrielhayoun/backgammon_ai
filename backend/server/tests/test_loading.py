"""Loading a match: its row, its snapshot, and the events the snapshot lacks."""

import pytest
from server_builders import (
    ALICE,
    DECIDER,
    NOW,
    awaiting_play,
    created,
    run_async,
)

from backgammon_engine import Dice, Event, MatchCreated, SeatId, StartGame
from backgammon_server.application.errors import MatchNotFoundError
from backgammon_server.application.ids import MatchId, TurnId
from backgammon_server.application.loading import load_match
from backgammon_server.application.matches import MatchRecord, Seats
from backgammon_server.infrastructure.memory import InMemoryDatabase

MATCH = MatchId("m-1")
CREATION: Event = MatchCreated(
    settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
)


async def a_database_with(*later: Event) -> InMemoryDatabase:
    """A database holding a new match, whose row's snapshot lags ``later`` events."""
    database = InMemoryDatabase()
    record = MatchRecord(
        match_id=MATCH,
        seats=Seats(white=ALICE.id, black=ALICE.id),
        state=created(),
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )
    async with database.unit_of_work() as uow:
        await uow.matches.add(record)
        await uow.matches.append(
            MATCH, (CREATION,), expected_version=0, cmd_id=None, recorded_at=NOW
        )
        if later:
            await uow.matches.append(
                MATCH, later, expected_version=1, cmd_id=None, recorded_at=NOW
            )
        await uow.commit()
    return database


@run_async
async def test_a_match_whose_snapshot_is_current_loads_as_its_snapshot() -> None:
    database = await a_database_with()

    async with database.unit_of_work() as uow:
        loaded = await load_match(uow.matches, MATCH)

    assert loaded.state == created()
    assert (loaded.version, loaded.turn_id) == (1, TurnId(1))
    assert loaded.record.match_id == MATCH


@run_async
async def test_a_lagging_snapshot_loads_with_the_newer_events_folded_in() -> None:
    opening = DECIDER.decide(created(), StartGame(opening=Dice(3, 1)))
    database = await a_database_with(*opening)

    async with database.unit_of_work() as uow:
        loaded = await load_match(uow.matches, MATCH)

    assert loaded.state == awaiting_play()
    assert loaded.version == 1 + len(opening)
    assert loaded.record.version == 1


@run_async
async def test_an_unknown_match_cannot_be_loaded() -> None:
    async with InMemoryDatabase().unit_of_work() as uow:
        with pytest.raises(MatchNotFoundError, match="no match has id m-9"):
            await load_match(uow.matches, MatchId("m-9"))
