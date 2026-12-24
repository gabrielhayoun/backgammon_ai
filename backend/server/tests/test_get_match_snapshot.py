"""Reading a match: what BG-23 serves and BG-24 sends on reconnect."""

from dataclasses import replace

import pytest
from server_builders import (
    ADMIN,
    ALICE,
    BOB,
    NOW,
    OWNER,
    RANDOM,
    SPECTATOR,
    created,
    principal,
    run_async,
)
from server_fakes import ScriptedDice
from server_harness import Harness

from backgammon_engine import PlayId
from backgammon_server.application.actions import ChoosePlay, StartNextGame
from backgammon_server.application.errors import (
    MatchNotFoundError,
    NotAParticipantError,
    UserNotFoundError,
)
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId, TurnId, UserId
from backgammon_server.application.matches import (
    MatchRecord,
    MatchSnapshot,
    Player,
    Seats,
)

ALICE_PLAYS = principal(ALICE)


@run_async
async def test_a_participant_reads_the_match_as_it_stands() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    await harness.act(ALICE_PLAYS, match, StartNextGame())
    played = await harness.act(ALICE_PLAYS, match, ChoosePlay(play_id=PlayId(0)))

    snapshot = await harness.get_match_snapshot.execute(ALICE_PLAYS, match)

    assert snapshot == MatchSnapshot(
        match_id=match,
        white=Player.of(ALICE),
        black=Player.of(ALICE),
        state=played.state,
        version=played.version,
    )
    assert snapshot.turn_id == TurnId(played.version)


@pytest.mark.parametrize("reader", [ALICE, RANDOM, ADMIN], ids=repr)
@run_async
async def test_both_seats_and_admins_read_a_match_with_its_players(
    reader: User,
) -> None:
    harness = Harness()
    match = await harness.against_bot()

    snapshot = await harness.get_match_snapshot.execute(principal(reader), match)

    assert (snapshot.white, snapshot.black) == (Player.of(ALICE), Player.of(RANDOM))


@pytest.mark.parametrize("reader", [BOB, OWNER, SPECTATOR], ids=repr)
@run_async
async def test_nobody_else_reads_a_match(reader: User) -> None:
    harness = Harness()
    match = await harness.against_bot()

    with pytest.raises(NotAParticipantError, match="may not read match match-1"):
        await harness.get_match_snapshot.execute(principal(reader), match)


@run_async
async def test_an_unknown_match_cannot_be_read() -> None:
    harness = Harness()

    with pytest.raises(MatchNotFoundError):
        await harness.get_match_snapshot.execute(ALICE_PLAYS, MatchId("match-9"))


@run_async
async def test_a_lagging_snapshot_still_reads_as_the_match_stands() -> None:
    harness = Harness(dice=ScriptedDice((3, 1)))
    match = await harness.hot_seat()
    started = await harness.act(ALICE_PLAYS, match, StartNextGame())
    record = await harness.record(match)
    assert record is not None
    async with harness.database.unit_of_work() as uow:
        await uow.matches.update(replace(record, state=created(), version=1))
        await uow.commit()

    snapshot = await harness.get_match_snapshot.execute(ALICE_PLAYS, match)

    assert (snapshot.state, snapshot.version) == (started.state, started.version)


@run_async
async def test_a_seat_without_a_user_is_corrupt_data() -> None:
    harness = Harness()
    async with harness.database.unit_of_work() as uow:
        await uow.matches.add(
            MatchRecord(
                match_id=MatchId("broken"),
                seats=Seats(white=ALICE.id, black=UserId("ghost")),
                state=created(),
                version=1,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        await uow.commit()

    with pytest.raises(UserNotFoundError, match="user ghost, who does not exist"):
        await harness.get_match_snapshot.execute(ALICE_PLAYS, MatchId("broken"))
