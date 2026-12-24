"""Turn actions, commands and outcomes, and the side each action is sent for."""

from collections.abc import Callable

import pytest
from server_builders import (
    BLACK,
    NOW,
    WHITE,
    awaiting_play,
    between_games,
    created,
    cube_offered,
    match_over,
    resign_offered,
    turn_start,
)

from backgammon_engine import MatchCreated, MatchState, PlayId, SeatId, Side, WinLevel
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    Resign,
    RollDice,
    StartNextGame,
    TurnAction,
    TurnOutcome,
    acting_side,
)
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.matches import RecordedEvent

ON_TURN: list[TurnAction] = [
    RollDice(),
    ChoosePlay(play_id=PlayId(0)),
    Double(),
    Resign(level=WinLevel.GAMMON),
]
"""The actions the side on turn sends."""

ANSWERS: list[TurnAction] = [
    AnswerDouble(take=True),
    AnswerDouble(take=False),
    AnswerResignation(accept=True),
    AnswerResignation(accept=False),
]
"""The actions the opponent of the side on turn sends."""

IN_GAME: list[tuple[str, Callable[[], MatchState], Side]] = [
    ("AWAITING_PLAY", awaiting_play, WHITE),
    ("TURN_START", turn_start, BLACK),
    ("CUBE_OFFERED", cube_offered, BLACK),
    ("RESIGN_OFFERED", resign_offered, BLACK),
]
"""The phases with a game in progress, and the side on turn in each."""

NO_GAME: list[tuple[str, Callable[[], MatchState]]] = [
    ("GAME_OVER before the first game", created),
    ("GAME_OVER between games", between_games),
    ("MATCH_OVER", match_over),
]
"""The phases without a game in progress."""


@pytest.mark.parametrize("action", ON_TURN, ids=repr)
@pytest.mark.parametrize(
    ("phase", "state", "turn"), IN_GAME, ids=[p for p, *_ in IN_GAME]
)
def test_the_side_on_turn_rolls_plays_doubles_and_resigns(
    phase: str, state: Callable[[], MatchState], turn: Side, action: TurnAction
) -> None:
    assert acting_side(state(), action) is turn, phase


@pytest.mark.parametrize("action", ANSWERS, ids=repr)
@pytest.mark.parametrize(
    ("phase", "state", "turn"), IN_GAME, ids=[p for p, *_ in IN_GAME]
)
def test_the_opponent_of_the_side_on_turn_answers_offers(
    phase: str, state: Callable[[], MatchState], turn: Side, action: TurnAction
) -> None:
    assert acting_side(state(), action) is turn.opponent, phase


@pytest.mark.parametrize("action", [*ON_TURN, *ANSWERS], ids=repr)
@pytest.mark.parametrize(("phase", "state"), NO_GAME, ids=[p for p, _ in NO_GAME])
def test_no_side_acts_in_a_game_when_no_game_is_in_progress(
    phase: str, state: Callable[[], MatchState], action: TurnAction
) -> None:
    assert acting_side(state(), action) is None, phase


@pytest.mark.parametrize(
    "state",
    [created, awaiting_play, turn_start, between_games, match_over],
)
def test_starting_the_next_game_is_sent_for_no_side(
    state: Callable[[], MatchState],
) -> None:
    assert acting_side(state(), StartNextGame()) is None


def test_actions_are_values() -> None:
    assert RollDice() == RollDice()
    assert ChoosePlay(play_id=PlayId(2)) != ChoosePlay(play_id=PlayId(3))
    assert AnswerDouble(take=True) != AnswerDouble(take=False)


def test_an_outcomes_turn_id_is_the_version_after_it() -> None:
    created_event = MatchCreated(
        settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
    )
    recorded = RecordedEvent(seq=1, event=created_event, cmd_id=None, recorded_at=NOW)

    outcome = TurnOutcome(
        match_id=MatchId("m-1"),
        cmd_id=CmdId("c-1"),
        events=(recorded,),
        state=created(),
        version=1,
        duplicate=False,
    )

    assert outcome.turn_id == TurnId(1)
