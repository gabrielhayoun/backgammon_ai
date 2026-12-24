"""How much a game is won by, and the points it scores."""

import pytest
from builders import position

from backgammon_engine.cube import Cube
from backgammon_engine.match.scoring import game_points, win_level
from backgammon_engine.points import counts_from
from backgammon_engine.side import Side
from backgammon_engine.state import MatchSettings, WinLevel
from backgammon_engine.variants import Variant, VariantName

THREE_CHECKERS = Variant(
    name=VariantName("three"),
    start_layout=counts_from({24: 1, 23: 1, 22: 1}),
    checkers_per_side=3,
)

# Boards are written from the winner's side, which has borne off every checker:
# ``theirs`` places the loser's checkers by the winner's point numbers, and every
# checker left unplaced is borne off.
WIN_LEVELS = [
    pytest.param({7: 14}, 0, WinLevel.SINGLE, id="the loser has borne one off"),
    pytest.param({24: 1}, 0, WinLevel.SINGLE, id="one off, one in the far corner"),
    pytest.param({7: 15}, 0, WinLevel.GAMMON, id="none off, all outside"),
    pytest.param({19: 15}, 0, WinLevel.GAMMON, id="none off, all in its own home"),
    pytest.param({7: 14}, 1, WinLevel.BACKGAMMON, id="none off, one on the bar"),
    *(
        pytest.param(
            {7: 14, point: 1},
            0,
            WinLevel.BACKGAMMON,
            id=f"none off, one on the winner's {point}-point",
        )
        for point in range(1, 7)
    ),
    pytest.param({7: 13, 6: 1}, 1, WinLevel.BACKGAMMON, id="on the bar and at home"),
]


@pytest.mark.parametrize(("theirs", "on_bar", "level"), WIN_LEVELS)
@pytest.mark.parametrize("winner", list(Side))
def test_a_win_is_single_gammon_or_backgammon_by_where_the_losers_checkers_are(
    theirs: dict[int, int], on_bar: int, level: WinLevel, winner: Side
) -> None:
    board = position({}, theirs, side=winner, their_bar=on_bar)

    assert win_level(board, winner) is level


@pytest.mark.parametrize(
    ("theirs", "level"),
    [
        ({7: 2}, WinLevel.SINGLE),
        ({7: 3}, WinLevel.GAMMON),
        ({3: 3}, WinLevel.BACKGAMMON),
    ],
)
def test_the_levels_count_the_variants_checkers(
    theirs: dict[int, int], level: WinLevel
) -> None:
    board = position({}, theirs, variant=THREE_CHECKERS)

    assert win_level(board, Side.WHITE) is level


MATCH = MatchSettings(length=5, crawford=True, jacoby=False)
MONEY = MatchSettings(length=None, crawford=False, jacoby=False)
JACOBY = MatchSettings(length=None, crawford=False, jacoby=True)
WHITE_OWNS = Cube(value=2, owner=Side.WHITE)

POINTS = [
    pytest.param(MATCH, Cube(), WinLevel.SINGLE, 1, id="match, single"),
    pytest.param(MATCH, Cube(), WinLevel.GAMMON, 2, id="match, gammon"),
    pytest.param(MATCH, Cube(), WinLevel.BACKGAMMON, 3, id="match, backgammon"),
    pytest.param(MATCH, WHITE_OWNS, WinLevel.GAMMON, 4, id="match, gammon on a 2"),
    pytest.param(
        MATCH,
        Cube(value=4, owner=Side.BLACK),
        WinLevel.BACKGAMMON,
        12,
        id="match, backgammon on a 4",
    ),
    pytest.param(
        MATCH,
        Cube(value=64, owner=Side.WHITE),
        WinLevel.BACKGAMMON,
        192,
        id="match, backgammon on a 64",
    ),
    pytest.param(MONEY, Cube(), WinLevel.SINGLE, 1, id="money, single"),
    pytest.param(MONEY, Cube(), WinLevel.GAMMON, 2, id="money, gammon"),
    pytest.param(
        MONEY,
        Cube(value=8, owner=Side.BLACK),
        WinLevel.BACKGAMMON,
        24,
        id="money, backgammon on an 8",
    ),
    pytest.param(JACOBY, Cube(), WinLevel.SINGLE, 1, id="Jacoby, single"),
    pytest.param(JACOBY, Cube(), WinLevel.GAMMON, 1, id="Jacoby, gammon, centred"),
    pytest.param(
        JACOBY, Cube(), WinLevel.BACKGAMMON, 1, id="Jacoby, backgammon, centred"
    ),
    pytest.param(
        JACOBY, WHITE_OWNS, WinLevel.GAMMON, 4, id="Jacoby, gammon, cube turned"
    ),
    pytest.param(
        JACOBY,
        Cube(value=2, owner=Side.BLACK),
        WinLevel.BACKGAMMON,
        6,
        id="Jacoby, backgammon, cube turned",
    ),
    pytest.param(
        JACOBY,
        Cube(value=64, owner=Side.WHITE),
        WinLevel.SINGLE,
        64,
        id="Jacoby, single on a 64",
    ),
    pytest.param(
        JACOBY, Cube(value=2), WinLevel.GAMMON, 2, id="Jacoby, centred cube on 2"
    ),
]


@pytest.mark.parametrize(("settings", "cube", "level", "points"), POINTS)
def test_a_game_scores_the_cube_times_its_level_except_under_the_jacoby_rule(
    settings: MatchSettings, cube: Cube, level: WinLevel, points: int
) -> None:
    assert game_points(settings, cube, level) == points
