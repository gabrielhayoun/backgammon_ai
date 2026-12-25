"""The seat and role checks every use case makes against its principal."""

from collections.abc import Callable
from dataclasses import replace

import pytest
from server_builders import (
    ADMIN,
    ALICE,
    BLACK,
    BOB,
    NOW,
    OWNER,
    RANDOM,
    SPECTATOR,
    WHITE,
    awaiting_play,
    created,
    cube_offered,
    principal,
)

from backgammon_engine import MatchState, PlayId, Side
from backgammon_server.application.access import (
    require_bot_player,
    require_human_player,
    require_participant,
    require_player,
    require_reader,
    side_for,
)
from backgammon_server.application.actions import (
    AnswerDouble,
    ChoosePlay,
    RollDice,
    StartNextGame,
    TurnAction,
)
from backgammon_server.application.errors import (
    NotAParticipantError,
    RoleRequiredError,
)
from backgammon_server.application.identity import User
from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import MatchRecord, Seats

AGAINST_THE_BOT = Seats(white=ALICE.id, black=RANDOM.id)
HOT_SEAT = Seats(white=ALICE.id, black=ALICE.id)


def a_match(seats: Seats) -> MatchRecord:
    return MatchRecord(
        match_id=MatchId("m-1"),
        seats=seats,
        state=created(),
        version=1,
        created_at=NOW,
        updated_at=NOW,
    )


@pytest.mark.parametrize("user", [ALICE, BOB, ADMIN, OWNER, RANDOM], ids=repr)
def test_users_with_the_player_role_may_play(user: User) -> None:
    require_player(principal(user))


def test_a_principal_without_the_player_role_may_not_play() -> None:
    with pytest.raises(RoleRequiredError, match="Eve \\(eve\\) needs the player role"):
        require_player(principal(SPECTATOR))


@pytest.mark.parametrize("user", [ALICE, BOB, ADMIN, OWNER], ids=repr)
def test_people_with_the_player_role_may_start_matches(user: User) -> None:
    require_human_player(principal(user))


def test_a_bot_may_not_start_a_match() -> None:
    with pytest.raises(RoleRequiredError, match=r"Bot-Random \(bot-random\) is a bot"):
        require_human_player(principal(RANDOM))


def test_a_person_without_the_player_role_may_not_start_a_match() -> None:
    with pytest.raises(RoleRequiredError, match="needs the player role"):
        require_human_player(principal(SPECTATOR))


def test_a_bot_with_the_player_role_may_use_the_bot_api() -> None:
    require_bot_player(principal(RANDOM))


@pytest.mark.parametrize("user", [ALICE, BOB, ADMIN, OWNER], ids=repr)
def test_people_may_not_use_the_bot_api(user: User) -> None:
    with pytest.raises(RoleRequiredError, match="is a person: the Bot API serves bots"):
        require_bot_player(principal(user))


def test_a_bot_without_the_player_role_may_not_use_the_bot_api() -> None:
    silent = replace(RANDOM, roles=frozenset())

    with pytest.raises(RoleRequiredError, match="needs the player role"):
        require_bot_player(principal(silent))


@pytest.mark.parametrize(
    ("seats", "user", "sides"),
    [
        (AGAINST_THE_BOT, ALICE, {WHITE}),
        (AGAINST_THE_BOT, RANDOM, {BLACK}),
        (HOT_SEAT, ALICE, {WHITE, BLACK}),
    ],
    ids=["white", "black", "hot-seat"],
)
def test_a_participant_acts_for_the_sides_it_holds(
    seats: Seats, user: User, sides: set[Side]
) -> None:
    assert require_participant(principal(user), a_match(seats)) == sides


@pytest.mark.parametrize("user", [BOB, ADMIN, OWNER], ids=repr)
def test_nobody_acts_in_a_match_without_a_seat_in_it(user: User) -> None:
    with pytest.raises(NotAParticipantError, match="holds no seat in match m-1"):
        require_participant(principal(user), a_match(AGAINST_THE_BOT))


@pytest.mark.parametrize("user", [ALICE, RANDOM, ADMIN], ids=repr)
def test_participants_and_admins_may_read_a_match(user: User) -> None:
    require_reader(principal(user), a_match(AGAINST_THE_BOT))


@pytest.mark.parametrize("user", [BOB, OWNER, SPECTATOR], ids=repr)
def test_others_may_not_read_a_match(user: User) -> None:
    with pytest.raises(NotAParticipantError, match="may not read match m-1"):
        require_reader(principal(user), a_match(AGAINST_THE_BOT))


@pytest.mark.parametrize("side", list(Side))
@pytest.mark.parametrize(
    "action", [RollDice(), AnswerDouble(take=True), StartNextGame()], ids=repr
)
def test_a_single_seat_always_acts_for_its_own_side(
    side: Side, action: TurnAction
) -> None:
    assert side_for(frozenset({side}), awaiting_play(), action) is side


@pytest.mark.parametrize(
    ("state", "action", "side"),
    [
        (awaiting_play, ChoosePlay(play_id=PlayId(0)), WHITE),
        (cube_offered, AnswerDouble(take=False), WHITE),
        (cube_offered, RollDice(), BLACK),
        (created, RollDice(), WHITE),
        (created, StartNextGame(), WHITE),
    ],
    ids=["play", "answer", "on turn", "no game", "next game"],
)
def test_hot_seat_acts_for_the_side_the_action_needs_or_white_when_none_does(
    state: Callable[[], MatchState], action: TurnAction, side: Side
) -> None:
    assert side_for(frozenset(Side), state(), action) is side


def test_a_side_needs_a_seat() -> None:
    with pytest.raises(ValueError, match="no side"):
        side_for(frozenset(), awaiting_play(), RollDice())
