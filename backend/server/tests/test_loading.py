"""Loading a match: its row, its snapshot, the events it lacks, and its players."""

import pytest
from server_builders import (
    ALICE,
    DECIDER,
    NOW,
    RANDOM,
    awaiting_play,
    created,
    run_async,
)

from backgammon_engine import Dice, Event, MatchCreated, SeatId, StartGame
from backgammon_server.application.errors import MatchNotFoundError, UserNotFoundError
from backgammon_server.application.ids import MatchId, TurnId, UserId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.matches import MatchRecord, Player, Seats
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


def a_record(white: UserId, black: UserId) -> MatchRecord:
    """A match's row seating ``white`` and ``black``, before its first game."""
    return MatchRecord(
        match_id=MATCH,
        seats=Seats(white=white, black=black),
        state=created(),
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )


@run_async
async def test_the_players_are_the_users_of_white_s_seat_then_black_s() -> None:
    database = InMemoryDatabase(users=(ALICE, RANDOM))

    async with database.unit_of_work() as uow:
        players = await load_players(uow, a_record(RANDOM.id, ALICE.id))

    assert players == (Player.of(RANDOM), Player.of(ALICE))


@run_async
async def test_a_seat_whose_user_is_missing_is_corrupt_data() -> None:
    database = InMemoryDatabase(users=(ALICE,))

    async with database.unit_of_work() as uow:
        with pytest.raises(
            UserNotFoundError, match="match m-1 seats user ghost, who does not exist"
        ):
            await load_players(uow, a_record(ALICE.id, UserId("ghost")))
