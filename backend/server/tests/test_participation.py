"""A participant's place in a match: its sides and the players (spec BG-24, U003)."""

import pytest
from server_builders import (
    ADMIN,
    ALICE,
    BLACK,
    BOB,
    RANDOM,
    WHITE,
    principal,
    run_async,
)
from server_harness import Harness

from backgammon_server.application.errors import (
    MatchNotFoundError,
    NotAParticipantError,
)
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import Player
from backgammon_server.application.participation import (
    GetParticipation,
    Participation,
)


def participation_of(harness: Harness) -> GetParticipation:
    return GetParticipation(unit_of_work=harness.unit_of_work)


@run_async
async def test_a_person_against_the_bot_holds_white_and_sees_both_players() -> None:
    harness = Harness()
    match = await harness.against_bot()

    found = await participation_of(harness).execute(principal(ALICE), match)

    assert found == Participation(
        match_id=match,
        sides=frozenset({WHITE}),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
    )


@run_async
async def test_the_bot_holds_the_other_side() -> None:
    harness = Harness()
    match = await harness.against_bot(side=BLACK)

    found = await participation_of(harness).execute(principal(RANDOM), match)

    assert found.sides == frozenset({WHITE})
    assert (found.white, found.black) == (Player.of(RANDOM), Player.of(ALICE))


@run_async
async def test_one_person_in_hot_seat_holds_both_sides() -> None:
    harness = Harness()
    match = await harness.hot_seat()

    found = await participation_of(harness).execute(principal(ALICE), match)

    assert found.sides == frozenset({WHITE, BLACK})
    assert found.white == found.black == Player.of(ALICE)


@pytest.mark.parametrize("stranger", [BOB, ADMIN], ids=["a-player", "an-admin"])
@run_async
async def test_whoever_holds_no_seat_has_no_place_in_the_match(stranger: User) -> None:
    harness = Harness()
    match = await harness.against_bot()

    with pytest.raises(NotAParticipantError, match="holds no seat in match match-1"):
        await participation_of(harness).execute(principal(stranger), match)


@run_async
async def test_an_unknown_match_has_no_participants() -> None:
    with pytest.raises(MatchNotFoundError, match="no match has id m-9"):
        await participation_of(Harness()).execute(principal(ALICE), MatchId("m-9"))
