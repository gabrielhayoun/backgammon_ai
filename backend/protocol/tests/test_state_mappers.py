"""Engine states to match views and snapshots (spec BG-19, U013, U018, Q010, Q011).

Every state is reached as the server reaches it, by commands through the decider
(``match_builders``), and every expected view is written out by hand.
"""

from dataclasses import replace
from enum import Enum
from typing import Final

import pytest
from match_builders import (
    BLACK,
    FIVE_POINTS,
    JACOBY,
    SPRINT,
    WHITE,
    black_to_roll,
    create,
    opened,
    run,
)
from protocol_frames import START

from backgammon_engine import (
    CrawfordStatus,
    Forfeit,
    MatchSettings,
    OfferDouble,
    OfferResignation,
    Phase,
    Score,
    Side,
    TakeDouble,
    WinLevel,
)
from backgammon_protocol.mappers import (
    CRAWFORD_STATUSES,
    PHASES,
    SIDES,
    WIN_LEVELS,
    game_view,
    match_snapshot,
    match_view,
    settings_view,
)
from backgammon_protocol.snapshot import (
    CheckerCounts,
    CubeView,
    GameView,
    MatchView,
    ScoreView,
    SeatsView,
    SettingsView,
    UserView,
)

MATCH_OF_FIVE: Final = SettingsView(
    length=5, crawford=True, jacoby=False, max_cube=64, variant="standard"
)
NO_POINTS: Final = ScoreView(white=0, black=0)
OPENING_BOARD: Final = CheckerCounts(white=START, black=START)

AFTER_WHITES_3_1: Final = CheckerCounts(
    white=(
        0,
        0,
        0,
        0,
        0,
        2,
        4,
        0,
        2,
        0,
        0,
        0,
        0,
        5,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        2,
        0,
    ),
    black=START,
)
"""White opened 3-1 with 8/5 6/5: two on its 5, four on its 6, two on its 8."""


@pytest.mark.parametrize(
    ("table", "engine_enum"),
    [
        (SIDES, Side),
        (PHASES, Phase),
        (WIN_LEVELS, WinLevel),
        (CRAWFORD_STATUSES, CrawfordStatus),
    ],
    ids=["sides", "phases", "win-levels", "crawford-statuses"],
)
def test_every_engine_value_has_its_wire_name(
    table: dict[Enum, str], engine_enum: type[Enum]
) -> None:
    assert dict(table) == {member: member.value for member in engine_enum}


def test_a_new_match_has_no_game_yet() -> None:
    assert match_view(create()) == MatchView(
        settings=MATCH_OF_FIVE,
        phase="game_over",
        score=NO_POINTS,
        game_number=0,
        crawford="none",
        game=None,
        resignation=None,
        winner=None,
    )


def test_a_match_awaiting_whites_opening_play_shows_the_dice_and_the_board() -> None:
    assert match_view(opened()) == MatchView(
        settings=MATCH_OF_FIVE,
        phase="awaiting_play",
        score=NO_POINTS,
        game_number=1,
        crawford="none",
        game=GameView(
            board=OPENING_BOARD,
            turn="white",
            cube=CubeView(value=1, owner=None),
            dice=(3, 1),
            position_id="4HPwATDgc/ABMA",
        ),
        resignation=None,
        winner=None,
    )


def test_a_cube_taken_by_white_is_owned_by_white() -> None:
    offered = run(black_to_roll(), OfferDouble(side=BLACK))
    view = match_view(run(offered, TakeDouble(side=WHITE)))

    assert view.phase == "turn_start"
    assert view.game == GameView(
        board=AFTER_WHITES_3_1,
        turn="black",
        cube=CubeView(value=2, owner="white"),
        dice=None,
        position_id="sGfwATDgc/ABMA",
    )


def test_a_resignation_offered_after_rolling_keeps_the_dice() -> None:
    view = match_view(
        run(opened(), OfferResignation(side=WHITE, level=WinLevel.GAMMON))
    )

    assert view.phase == "resign_offered"
    assert view.resignation == "gammon"
    assert view.game is not None
    assert view.game.dice == (3, 1)


def test_a_money_session_has_no_length_and_may_use_the_jacoby_rule() -> None:
    assert match_view(create(JACOBY)).settings == SettingsView(
        length=None, crawford=False, jacoby=True, max_cube=64, variant="standard"
    )


def test_the_crawford_game_is_marked_so() -> None:
    crawford_game = replace(
        opened(), crawford=CrawfordStatus.CRAWFORD, score=Score(white=4)
    )
    view = match_view(crawford_game)

    assert view.crawford == "crawford"
    assert view.score == ScoreView(white=4, black=0)


def test_a_forfeited_match_has_a_winner_and_no_game() -> None:
    view = match_view(run(create(), Forfeit(side=WHITE)))

    assert (view.phase, view.winner, view.game) == ("match_over", "black", None)


def test_the_settings_name_their_variant_and_their_cube_limit() -> None:
    sprint = MatchSettings(
        length=3, crawford=False, jacoby=False, max_cube=8, variant=SPRINT
    )

    assert settings_view(sprint) == SettingsView(
        length=3, crawford=False, jacoby=False, max_cube=8, variant="sprint"
    )


def test_a_games_position_id_puts_the_side_on_turn_on_roll() -> None:
    game = black_to_roll().game
    assert game is not None

    assert game_view(game).position_id == "sGfwATDgc/ABMA"


def test_a_snapshot_wraps_the_view_with_its_seq_its_seats_and_its_match_id() -> None:
    seats = SeatsView(
        white=UserView(id="u-alice", display_name="Alice", kind="guest"),
        black=UserView(id="bot-random", display_name="Random", kind="bot"),
    )
    state = opened()

    snapshot = match_snapshot("m-0190a29b", 4, seats, state)

    assert (snapshot.match_id, snapshot.seq, snapshot.seats) == ("m-0190a29b", 4, seats)
    assert snapshot.state == match_view(state)


def test_the_five_point_settings_of_the_engine_tests_are_a_match_of_five() -> None:
    assert settings_view(FIVE_POINTS) == MATCH_OF_FIVE
