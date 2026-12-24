"""Match settings, the score, and the state of a game and of a match."""

from dataclasses import replace

import pytest

from backgammon_engine.board import starting_board
from backgammon_engine.cube import DEFAULT_MAX_CUBE, Cube
from backgammon_engine.dice import Dice
from backgammon_engine.errors import (
    DicePhaseError,
    InvalidSettingsError,
    InvalidStateError,
)
from backgammon_engine.points import counts_from
from backgammon_engine.side import Side
from backgammon_engine.state import (
    CrawfordStatus,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
    WinLevel,
)
from backgammon_engine.variants import STANDARD, Variant, VariantName

FIVE_POINTS = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64)
MONEY = MatchSettings(length=None, crawford=False, jacoby=True, max_cube=64)
UNROLLED = GameState(board=starting_board(), turn=Side.WHITE)
ROLLED = replace(UNROLLED, dice=Dice(6, 1))
PHASES_WITHOUT_A_PLAY = [phase for phase in Phase if phase is not Phase.AWAITING_PLAY]
PHASES_WITHOUT_DICE = [
    phase for phase in PHASES_WITHOUT_A_PLAY if phase is not Phase.RESIGN_OFFERED
]
IN_GAME_PHASES = [
    Phase.TURN_START,
    Phase.AWAITING_PLAY,
    Phase.CUBE_OFFERED,
    Phase.RESIGN_OFFERED,
]


def in_phase(phase: Phase, game: GameState | None = UNROLLED) -> MatchState:
    """Build a five-point match in ``phase``, with what that phase needs.

    A pending resignation needs its level, and a finished match its winner.
    """
    return MatchState(
        settings=FIVE_POINTS,
        phase=phase,
        game=game,
        resignation=WinLevel.SINGLE if phase is Phase.RESIGN_OFFERED else None,
        winner=Side.WHITE if phase is Phase.MATCH_OVER else None,
    )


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


def test_the_dice_stay_while_a_resignation_offered_after_rolling_is_pending() -> None:
    state = in_phase(Phase.RESIGN_OFFERED, ROLLED)

    assert state.game == ROLLED
    assert state.resignation is WinLevel.SINGLE


@pytest.mark.parametrize("phase", PHASES_WITHOUT_DICE)
def test_dice_are_refused_while_no_play_is_awaited(phase: Phase) -> None:
    with pytest.raises(DicePhaseError, match=f"not in {phase.name}$"):
        in_phase(phase, ROLLED)


@pytest.mark.parametrize("phase", PHASES_WITHOUT_A_PLAY)
def test_every_other_phase_may_have_a_game_without_dice(phase: Phase) -> None:
    state = in_phase(phase)

    assert state.phase is phase
    assert state.game == UNROLLED


def test_a_play_cannot_be_awaited_without_dice() -> None:
    with pytest.raises(DicePhaseError, match="needs dice to play"):
        MatchState(settings=FIVE_POINTS, phase=Phase.AWAITING_PLAY, game=UNROLLED)


def test_a_play_cannot_be_awaited_before_the_first_game() -> None:
    with pytest.raises(DicePhaseError, match="needs dice to play"):
        MatchState(settings=FIVE_POINTS, phase=Phase.AWAITING_PLAY)


@pytest.mark.parametrize("phase", [Phase.GAME_OVER, Phase.MATCH_OVER])
def test_between_games_or_once_over_a_match_may_have_no_game(phase: Phase) -> None:
    state = in_phase(phase, game=None)

    assert state.game is None
    assert state.score == Score()


@pytest.mark.parametrize(
    "phase", [Phase.TURN_START, Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED]
)
def test_a_turn_a_double_or_a_resignation_needs_a_game_in_progress(
    phase: Phase,
) -> None:
    with pytest.raises(InvalidStateError, match=f"{phase.name} has a game in progress"):
        in_phase(phase, game=None)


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


# --------------------------------------------------------------------- BG-12 fields


def test_a_new_match_has_played_no_game_and_has_no_offer_and_no_winner() -> None:
    state = MatchState(settings=FIVE_POINTS, phase=Phase.GAME_OVER)

    assert state.game_number == 0
    assert state.crawford is CrawfordStatus.NONE
    assert state.resignation is None
    assert state.winner is None


def test_the_settings_use_the_default_maximum_cube_unless_told_otherwise() -> None:
    settings = MatchSettings(length=7, crawford=True, jacoby=False)

    assert settings.max_cube == DEFAULT_MAX_CUBE == 64


@pytest.mark.parametrize(
    ("level", "value", "multiplier"),
    [
        (WinLevel.SINGLE, "single", 1),
        (WinLevel.GAMMON, "gammon", 2),
        (WinLevel.BACKGAMMON, "backgammon", 3),
    ],
)
def test_a_win_level_multiplies_the_cube(
    level: WinLevel, value: str, multiplier: int
) -> None:
    assert WinLevel(value) is level
    assert level.multiplier == multiplier


def test_the_crawford_statuses_of_a_game() -> None:
    assert [status.value for status in CrawfordStatus] == [
        "none",
        "crawford",
        "post_crawford",
    ]


@pytest.mark.parametrize(
    "phase", [phase for phase in Phase if phase is not Phase.RESIGN_OFFERED]
)
def test_a_resignation_level_is_recorded_only_while_one_is_pending(
    phase: Phase,
) -> None:
    with pytest.raises(InvalidStateError, match=f"pending only .* not in {phase.name}"):
        replace(
            in_phase(phase, ROLLED if phase is Phase.AWAITING_PLAY else UNROLLED),
            resignation=WinLevel.GAMMON,
        )


def test_a_pending_resignation_records_its_level() -> None:
    with pytest.raises(InvalidStateError, match="records the level"):
        MatchState(settings=FIVE_POINTS, phase=Phase.RESIGN_OFFERED, game=UNROLLED)


@pytest.mark.parametrize(
    "phase", [phase for phase in Phase if phase is not Phase.MATCH_OVER]
)
def test_a_match_has_a_winner_only_once_it_is_over(phase: Phase) -> None:
    state = in_phase(phase, ROLLED if phase is Phase.AWAITING_PLAY else UNROLLED)

    with pytest.raises(InvalidStateError, match=f"over, not in {phase.name}$"):
        replace(state, winner=Side.BLACK)


def test_a_finished_match_records_its_winner() -> None:
    with pytest.raises(InvalidStateError, match="records its winner"):
        MatchState(settings=FIVE_POINTS, phase=Phase.MATCH_OVER)


def test_the_game_number_is_never_negative() -> None:
    with pytest.raises(InvalidStateError, match=r"not -1$"):
        MatchState(settings=FIVE_POINTS, phase=Phase.GAME_OVER, game_number=-1)


@pytest.mark.parametrize(
    "status", [CrawfordStatus.CRAWFORD, CrawfordStatus.POST_CRAWFORD]
)
def test_crawford_games_happen_in_matches_with_the_crawford_rule(
    status: CrawfordStatus,
) -> None:
    state = replace(in_phase(Phase.TURN_START), crawford=status)

    assert state.crawford is status


@pytest.mark.parametrize(
    "status", [CrawfordStatus.CRAWFORD, CrawfordStatus.POST_CRAWFORD]
)
@pytest.mark.parametrize(
    "settings",
    [MONEY, MatchSettings(length=5, crawford=False, jacoby=False)],
    ids=["money", "no Crawford rule"],
)
def test_crawford_games_need_the_crawford_rule(
    status: CrawfordStatus, settings: MatchSettings
) -> None:
    with pytest.raises(InvalidStateError, match="needs a match with the Crawford"):
        MatchState(settings=settings, phase=Phase.GAME_OVER, crawford=status)


def test_the_cube_stays_centred_at_one_in_the_crawford_game() -> None:
    doubled = replace(UNROLLED, cube=Cube(value=2, owner=Side.BLACK))

    with pytest.raises(
        InvalidStateError, match=r"Crawford game.* not 2 owned by Black"
    ):
        replace(in_phase(Phase.TURN_START, doubled), crawford=CrawfordStatus.CRAWFORD)


def test_the_cube_may_be_turned_again_after_the_crawford_game() -> None:
    doubled = replace(UNROLLED, cube=Cube(value=2, owner=Side.BLACK))

    state = replace(
        in_phase(Phase.TURN_START, doubled), crawford=CrawfordStatus.POST_CRAWFORD
    )

    assert state.game == doubled
