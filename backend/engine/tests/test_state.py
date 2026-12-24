"""Match settings, the score, and the state of a game and of a match."""

from dataclasses import replace

import pytest

from backgammon_engine.board import starting_board
from backgammon_engine.cube import Cube
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    DicePhaseError,
    InvalidSettingsError,
    InvalidStateError,
)
from backgammon_engine.points import counts_from
from backgammon_engine.side import Side
from backgammon_engine.state import GameState, MatchSettings, MatchState, Phase, Score
from backgammon_engine.variants import STANDARD, Variant, VariantName

FIVE_POINTS = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64)
UNROLLED = GameState(board=starting_board(), turn=Side.WHITE)
ROLLED = replace(UNROLLED, dice=Dice(6, 1))
PHASES_WITHOUT_A_PLAY = [phase for phase in Phase if phase is not Phase.AWAITING_PLAY]

# --------------------------------------------------------------------- phases


def test_a_match_is_always_in_one_of_the_six_phases_of_adr_004() -> None:
    assert [phase.name for phase in Phase] == [
        "TURN_START",
        "AWAITING_PLAY",
        "CUBE_OFFERED",
        "RESIGN_OFFERED",
        "GAME_OVER",
        "MATCH_OVER",
    ]


# --------------------------------------------------------------------- score


@pytest.mark.parametrize("side", list(Side))
def test_a_match_starts_with_no_points_for_either_side(side: Side) -> None:
    assert Score().of(side) == 0


@pytest.mark.parametrize(("side", "points"), [(Side.WHITE, 3), (Side.BLACK, 5)])
def test_the_score_gives_each_sides_points(side: Side, points: int) -> None:
    assert Score(white=3, black=5).of(side) == points


@pytest.mark.parametrize(
    ("white", "black", "message"),
    [(-1, 0, "White's score .* -1$"), (0, -2, "Black's score .* -2$")],
)
def test_a_score_is_never_negative(white: int, black: int, message: str) -> None:
    with pytest.raises(InvalidStateError, match=message):
        Score(white=white, black=black)


# --------------------------------------------------------------------- settings


@pytest.mark.parametrize("length", [1, 5, 25])
def test_a_match_is_played_to_a_number_of_points(length: int) -> None:
    settings = MatchSettings(length=length, crawford=True, jacoby=False, max_cube=64)

    assert settings.length == length
    assert settings.crawford
    assert settings.variant is STANDARD


def test_a_match_may_be_played_without_the_crawford_rule() -> None:
    settings = MatchSettings(length=7, crawford=False, jacoby=False, max_cube=64)

    assert not settings.crawford


@pytest.mark.parametrize("jacoby", [True, False])
def test_a_money_game_has_no_length_and_may_use_the_jacoby_rule(
    *, jacoby: bool
) -> None:
    settings = MatchSettings(length=None, crawford=False, jacoby=jacoby, max_cube=64)

    assert settings.length is None
    assert settings.jacoby is jacoby


def test_a_maximum_cube_of_one_turns_doubling_off() -> None:
    settings = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)

    assert settings.max_cube == 1


@pytest.mark.parametrize(
    ("length", "crawford", "jacoby", "max_cube", "message"),
    [
        pytest.param(0, False, False, 64, "not 0$", id="a match to zero points"),
        pytest.param(-3, False, False, 64, "not -3$", id="a negative length"),
        pytest.param(None, True, False, 64, "Crawford", id="Crawford in money"),
        pytest.param(5, False, True, 64, "Jacoby .* 5 points", id="Jacoby in a match"),
        pytest.param(5, True, False, 0, "not 0$", id="a maximum cube of zero"),
        pytest.param(5, True, False, 48, "not 48$", id="a maximum cube of 48"),
    ],
)
def test_contradictory_or_out_of_range_settings_are_refused(
    length: int | None, *, crawford: bool, jacoby: bool, max_cube: int, message: str
) -> None:
    with pytest.raises(InvalidSettingsError, match=message):
        MatchSettings(
            length=length, crawford=crawford, jacoby=jacoby, max_cube=max_cube
        )


# --------------------------------------------------------------------- game state


def test_a_game_starts_with_the_cube_centred_and_no_dice() -> None:
    game = GameState(board=starting_board(), turn=Side.BLACK)

    assert game.turn is Side.BLACK
    assert game.cube == Cube()
    assert game.dice is None


# --------------------------------------------------------------------- dice and phase


def test_a_play_is_awaited_with_the_dice_on_the_board() -> None:
    state = MatchState(settings=FIVE_POINTS, phase=Phase.AWAITING_PLAY, game=ROLLED)

    assert state.game == ROLLED


@pytest.mark.parametrize("phase", PHASES_WITHOUT_A_PLAY)
def test_dice_are_refused_while_no_play_is_awaited(phase: Phase) -> None:
    with pytest.raises(DicePhaseError, match=f"not in {phase.name}$"):
        MatchState(settings=FIVE_POINTS, phase=phase, game=ROLLED)


@pytest.mark.parametrize("phase", PHASES_WITHOUT_A_PLAY)
def test_every_other_phase_has_no_dice(phase: Phase) -> None:
    state = MatchState(settings=FIVE_POINTS, phase=phase, game=UNROLLED)

    assert state.phase is phase


def test_a_play_cannot_be_awaited_without_dice() -> None:
    with pytest.raises(DicePhaseError, match="needs dice to play"):
        MatchState(settings=FIVE_POINTS, phase=Phase.AWAITING_PLAY, game=UNROLLED)


def test_a_play_cannot_be_awaited_before_the_first_game() -> None:
    with pytest.raises(DicePhaseError, match="needs dice to play"):
        MatchState(settings=FIVE_POINTS, phase=Phase.AWAITING_PLAY)


@pytest.mark.parametrize("phase", PHASES_WITHOUT_A_PLAY)
def test_before_the_first_game_a_match_has_no_game_and_no_points(
    phase: Phase,
) -> None:
    state = MatchState(settings=FIVE_POINTS, phase=phase)

    assert state.game is None
    assert state.score == Score()


# --------------------------------------------------------------------- consistency


def test_the_board_must_belong_to_the_matchs_variant() -> None:
    three_checkers = Variant(
        name=VariantName("three"),
        start_layout=counts_from({24: 1, 23: 1, 22: 1}),
        checkers_per_side=3,
    )
    game = GameState(board=starting_board(three_checkers), turn=Side.WHITE)

    with pytest.raises(InvalidStateError, match="three variant, but the match plays"):
        MatchState(settings=FIVE_POINTS, phase=Phase.TURN_START, game=game)


def test_the_cube_may_reach_the_matchs_maximum() -> None:
    game = replace(UNROLLED, cube=Cube(value=64, owner=Side.BLACK))

    state = MatchState(settings=FIVE_POINTS, phase=Phase.TURN_START, game=game)

    assert state.game == game


def test_the_cube_may_not_pass_the_matchs_maximum() -> None:
    game = replace(UNROLLED, cube=Cube(value=128, owner=Side.BLACK))

    with pytest.raises(InvalidStateError, match="128, above the maximum of 64"):
        MatchState(settings=FIVE_POINTS, phase=Phase.TURN_START, game=game)
