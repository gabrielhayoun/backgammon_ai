"""Who decides for each side, and who must act now (spec BG-22, U001 to U003).

The states come from the engine's decider, through ``server_builders``: White wins the
opening with 3-1 and plays; Black, on turn, doubles or offers to resign; White drops the
double and the first game ends; Black forfeits the match.
"""

from typing import Final, override

import pytest
from server_builders import (
    ALICE,
    BOB,
    RANDOM,
    a_user,
    awaiting_play,
    between_games,
    created,
    cube_offered,
    match_over,
    principal,
    resign_offered,
    turn_start,
)

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Decision, DecisionRequest
from backgammon_engine import MatchState, PlayId, Side
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    RollDice,
    TurnAction,
)
from backgammon_server.application.identity import UserKind
from backgammon_server.application.seats import (
    ActingSeat,
    AgentSeat,
    ClientSeat,
    MatchSeats,
    acting_seats,
    agent_action,
)

WHITE: Final = Side.WHITE
BLACK: Final = Side.BLACK


class NeverAsked(Agent):
    """An agent these tests never ask: who acts is decided without asking anyone."""

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        raise AssertionError("acting_seats never asks an agent")


ALICE_SEAT: Final = ClientSeat(user_id=ALICE.id)
BOB_SEAT: Final = ClientSeat(user_id=BOB.id)
BOT_SEAT: Final = AgentSeat(principal=principal(RANDOM), agent=NeverAsked())
OTHER_BOT_SEAT: Final = AgentSeat(
    principal=principal(a_user("bot-other", kind=UserKind.BOT)), agent=NeverAsked()
)

AGAINST_THE_BOT: Final = MatchSeats(white=ALICE_SEAT, black=BOT_SEAT)
BOT_PLAYS_WHITE: Final = MatchSeats(white=BOT_SEAT, black=ALICE_SEAT)
TWO_PEOPLE: Final = MatchSeats(white=ALICE_SEAT, black=BOB_SEAT)
HOT_SEAT: Final = MatchSeats(white=ALICE_SEAT, black=ALICE_SEAT)
TWO_BOTS: Final = MatchSeats(white=BOT_SEAT, black=OTHER_BOT_SEAT)
EVERY_TABLE: Final = [AGAINST_THE_BOT, BOT_PLAYS_WHITE, TWO_PEOPLE, HOT_SEAT, TWO_BOTS]


# --------------------------------------------------------------------- in a game


@pytest.mark.parametrize(
    ("state", "side"),
    [
        pytest.param(awaiting_play(), WHITE, id="the side on turn plays"),
        pytest.param(turn_start(), BLACK, id="the side on turn rolls or doubles"),
        pytest.param(cube_offered(), WHITE, id="the opponent answers a double"),
        pytest.param(resign_offered(), WHITE, id="the opponent answers a resignation"),
    ],
)
@pytest.mark.parametrize("seats", EVERY_TABLE)
def test_in_a_game_the_seat_of_the_side_the_phase_waits_for_acts_alone(
    state: MatchState, side: Side, seats: MatchSeats
) -> None:
    assert acting_seats(state, seats) == (ActingSeat(side=side, seat=seats.of(side)),)


# --------------------------------------------------------------------- between games


@pytest.mark.parametrize("state", [created(), between_games()], ids=["new", "after"])
@pytest.mark.parametrize(
    ("seats", "expected"),
    [
        pytest.param(
            AGAINST_THE_BOT, [ActingSeat(side=BLACK, seat=BOT_SEAT)], id="the bot"
        ),
        pytest.param(
            BOT_PLAYS_WHITE,
            [ActingSeat(side=WHITE, seat=BOT_SEAT)],
            id="the bot, on either side",
        ),
        pytest.param(
            TWO_BOTS, [ActingSeat(side=WHITE, seat=BOT_SEAT)], id="White's bot first"
        ),
        pytest.param(
            TWO_PEOPLE,
            [
                ActingSeat(side=WHITE, seat=ALICE_SEAT),
                ActingSeat(side=BLACK, seat=BOB_SEAT),
            ],
            id="every person",
        ),
        pytest.param(
            HOT_SEAT,
            [ActingSeat(side=WHITE, seat=ALICE_SEAT)],
            id="the holder of both seats once, for White",
        ),
    ],
)
def test_between_games_an_agent_starts_the_next_game_or_the_people_are_asked(
    state: MatchState, seats: MatchSeats, expected: list[ActingSeat]
) -> None:
    assert list(acting_seats(state, seats)) == expected


@pytest.mark.parametrize("seats", EVERY_TABLE)
def test_nobody_acts_once_the_match_is_over(seats: MatchSeats) -> None:
    assert acting_seats(match_over(), seats) == ()


# --------------------------------------------------------------------- the seats


def test_a_match_s_seats_name_the_seat_of_each_side() -> None:
    assert (AGAINST_THE_BOT.of(WHITE), AGAINST_THE_BOT.of(BLACK)) == (
        ALICE_SEAT,
        BOT_SEAT,
    )


def test_an_agent_seat_is_held_by_its_bot_s_user() -> None:
    assert BOT_SEAT.user_id == RANDOM.id
    assert ALICE_SEAT.user_id == ALICE.id


# --------------------------------------------------------------------- agent decisions


@pytest.mark.parametrize(
    ("decision", "action"),
    [
        pytest.param(Decision(action=Action.ROLL), RollDice(), id="roll"),
        pytest.param(Decision(action=Action.DOUBLE), Double(), id="double"),
        pytest.param(
            Decision(action=Action.PLAY, play_id=PlayId(3)),
            ChoosePlay(play_id=PlayId(3)),
            id="play",
        ),
        pytest.param(Decision(action=Action.TAKE), AnswerDouble(take=True), id="take"),
        pytest.param(Decision(action=Action.DROP), AnswerDouble(take=False), id="drop"),
        pytest.param(
            Decision(action=Action.ACCEPT), AnswerResignation(accept=True), id="accept"
        ),
        pytest.param(
            Decision(action=Action.REJECT), AnswerResignation(accept=False), id="reject"
        ),
    ],
)
def test_an_agent_s_decision_is_the_turn_action_it_stands_for(
    decision: Decision, action: TurnAction
) -> None:
    assert agent_action(decision) == action


def test_every_action_an_agent_may_decide_has_a_turn_action() -> None:
    decisions = [
        Decision(action=action, play_id=PlayId(0) if action is Action.PLAY else None)
        for action in Action
    ]

    assert len({agent_action(decision) for decision in decisions}) == len(Action)
