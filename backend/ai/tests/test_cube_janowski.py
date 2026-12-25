"""Janowski's model for money games: take points, double points and the Jacoby rule.

The numbers are worked by hand from the model (spec BG-58, "The model"). Units are the
cube's value before the double; ``W`` and ``L`` are the average points of a win and of a
loss. With the cube-life index ``x``, the cubeful equity is ``(1 - x)`` times the
dead-cube equity plus ``x`` times the live-cube equity, and without gammons:

- the take point is ``1 / (4 + x)``: 25% for a dead cube, 20% for a live one;
- the doubling point of a centred cube solves ``(4 + x) p - (2 + x) = (p - 1/2)
  (2 + 4x / 3)``, and that of an owned cube ``(4 + x) p - (2 + x) = (2 + x / 2) p - 1``;
- the cash point, where a double is dropped, is ``(3 + x) / (4 + x)``.
"""

from typing import Final

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from backgammon_ai.cube import Chances, CubeSituation, JanowskiStrategy, take_point
from backgammon_ai.errors import InvalidConfigurationError, InvalidRequestError
from backgammon_engine import CrawfordStatus

MONEY: Final = CubeSituation()
OWNED: Final = CubeSituation(centred=False)
JACOBY: Final = CubeSituation(jacoby=True)
DEFAULT: Final = JanowskiStrategy()


def chances(
    win: float,
    *,
    won: float = 0.0,
    lost: float = 0.0,
    won_back: float = 0.0,
    lost_back: float = 0.0,
) -> Chances:
    """Return chances of ``win`` with the given shares: of the wins that are gammons, of
    the losses that are gammons, and of the gammons that are backgammons."""
    win_gammon = won * win
    lose_gammon = lost * (1.0 - win)
    return Chances(
        win,
        win_gammon,
        won_back * win_gammon,
        lose_gammon,
        lost_back * lose_gammon,
    )


# ----------------------------------------------------------------------- settings


def test_the_default_cube_life_is_janowskis_068() -> None:
    assert JanowskiStrategy().cube_life == 0.68


@pytest.mark.parametrize("cube_life", [-0.1, 1.1, float("nan")])
def test_a_cube_life_outside_zero_and_one_is_refused(cube_life: float) -> None:
    with pytest.raises(InvalidConfigurationError, match="cube-life"):
        JanowskiStrategy(cube_life)


def test_it_plays_money_games_only() -> None:
    match = CubeSituation(length=5, crawford_rule=True)

    with pytest.raises(InvalidRequestError, match="money"):
        DEFAULT.should_take(match, chances(0.5))
    with pytest.raises(InvalidRequestError, match="money"):
        DEFAULT.should_double(match, chances(0.5))


# ------------------------------------------------------------------- take points


@pytest.mark.parametrize(
    ("win_value", "lose_value", "cube_life", "expected"),
    [
        (1.0, 1.0, 0.0, 0.25),
        (1.0, 1.0, 1.0, 0.2),
        (1.0, 1.0, 0.68, 1 / 4.68),
        (1.5, 1.5, 0.0, 1 / 3),
        (1.5, 1.5, 0.68, 1 / 3.34),
        (1.0, 1.5, 0.0, 1 / 2.5),
    ],
)
def test_the_take_points_of_the_textbooks(
    win_value: float, lose_value: float, cube_life: float, expected: float
) -> None:
    assert take_point(win_value, lose_value, cube_life) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("cube_life", "point"), [(0.0, 0.25), (1.0, 0.2), (0.68, 1 / 4.68)]
)
def test_a_double_is_taken_at_and_above_the_take_point_and_dropped_below(
    cube_life: float, point: float
) -> None:
    strategy = JanowskiStrategy(cube_life)

    assert strategy.should_take(MONEY, chances(point + 0.0005))
    assert not strategy.should_take(MONEY, chances(point - 0.0005))


def test_without_gammons_and_a_dead_cube_the_take_point_is_exactly_a_quarter() -> None:
    strategy = JanowskiStrategy(0.0)

    assert strategy.should_take(MONEY, chances(0.25))
    assert not strategy.should_take(MONEY, chances(0.2499))


def test_gammons_raise_the_take_point_to_a_third() -> None:
    gammonish = {"won": 0.5, "lost": 0.5}
    strategy = JanowskiStrategy(0.0)

    assert strategy.should_take(MONEY, chances(0.334, **gammonish))
    assert not strategy.should_take(MONEY, chances(0.332, **gammonish))
    # The same win chance without gammons is a take.
    assert strategy.should_take(MONEY, chances(0.334))


def test_the_taker_keeps_the_cube_so_the_jacoby_rule_does_not_move_its_take_point() -> (
    None
):
    gammonish = chances(0.334, won=0.5, lost=0.5)

    assert DEFAULT.should_take(JACOBY, gammonish) is DEFAULT.should_take(
        MONEY, gammonish
    )


@given(
    cube=st.sampled_from([1, 2, 4, 8, 16]),
    point=st.floats(0.0, 1.0),
    won=st.floats(0.0, 0.5),
    lost=st.floats(0.0, 0.5),
)
def test_a_money_take_does_not_depend_on_the_cubes_value(
    cube: int, point: float, won: float, lost: float
) -> None:
    here = CubeSituation(cube=cube, centred=cube == 1)

    assert DEFAULT.should_take(here, chances(point, won=won, lost=lost)) is (
        DEFAULT.should_take(MONEY, chances(point, won=won, lost=lost))
    )


def test_a_double_to_the_maximum_leaves_the_taker_no_recube_so_it_needs_a_quarter() -> (
    None
):
    last = CubeSituation(cube=32, centred=False, max_cube=64)
    earlier = CubeSituation(cube=16, centred=False, max_cube=64)

    assert DEFAULT.should_take(earlier, chances(0.22))
    assert not DEFAULT.should_take(last, chances(0.24))
    assert DEFAULT.should_take(last, chances(0.26))


@given(
    low=st.floats(0.0, 1.0),
    high=st.floats(0.0, 1.0),
    cube_life=st.floats(0.0, 1.0),
    won=st.floats(0.0, 0.5),
    lost=st.floats(0.0, 0.5),
)
def test_a_side_that_takes_at_some_chance_takes_at_every_higher_one(
    low: float, high: float, cube_life: float, won: float, lost: float
) -> None:
    low, high = min(low, high), max(low, high)
    assume(high - low > 1e-9)
    strategy = JanowskiStrategy(cube_life)

    if strategy.should_take(MONEY, chances(low, won=won, lost=lost)):
        assert strategy.should_take(MONEY, chances(high, won=won, lost=lost))


# ------------------------------------------------------------------- double points


def test_the_double_points_at_cube_life_068() -> None:
    x = 0.68
    centred = (1 + x / 3) / (2 - x / 3)
    owned = (1 + x) / (2 + x / 2)

    assert (centred, owned) == pytest.approx((0.6917, 0.7179), abs=1e-4)
    for situation, point in ((MONEY, centred), (OWNED, owned)):
        assert DEFAULT.should_double(situation, chances(point + 0.002))
        assert not DEFAULT.should_double(situation, chances(point - 0.002))


def test_a_centred_cube_is_doubled_before_an_owned_one() -> None:
    assert DEFAULT.should_double(MONEY, chances(0.70))
    assert not DEFAULT.should_double(OWNED, chances(0.70))


def test_a_live_cube_is_doubled_at_the_last_moment_at_the_cash_point() -> None:
    strategy = JanowskiStrategy(1.0)

    assert strategy.should_double(MONEY, chances(0.81))
    assert not strategy.should_double(MONEY, chances(0.79))


def test_a_dead_cube_is_doubled_at_the_take_point_of_the_other_side() -> None:
    strategy = JanowskiStrategy(0.0)

    # The doubler's equity 4p - 2 against the dead equity 2p - 1 after the take.
    assert strategy.should_double(MONEY, chances(0.51))
    assert not strategy.should_double(MONEY, chances(0.49))


def test_a_position_that_loses_is_not_doubled() -> None:
    assert not DEFAULT.should_double(MONEY, chances(0.3))
    assert not DEFAULT.should_double(OWNED, chances(0.0))


def test_a_position_too_good_to_double_is_played_on_for_the_gammon() -> None:
    lopsided = chances(0.9, won=0.5)

    # The cubeful equity of playing on, 1.08, passes the 1 a drop would give.
    assert not DEFAULT.should_double(MONEY, lopsided)
    assert not DEFAULT.should_double(OWNED, lopsided)
    # Without the gammons it is an ordinary cash.
    assert DEFAULT.should_double(MONEY, chances(0.9))


def test_the_jacoby_rule_makes_a_gammonish_position_a_double() -> None:
    lopsided = chances(0.9, won=0.5)

    # Gammons do not count while the cube is centred, so playing on is worth less than
    # the cash it would be.
    assert DEFAULT.should_double(JACOBY, lopsided)
    assert not DEFAULT.should_double(
        CubeSituation(centred=False, jacoby=True), lopsided
    )


def test_a_double_the_maximum_forbids_is_never_offered() -> None:
    at_maximum = CubeSituation(cube=64, centred=False, max_cube=64)
    one_below = CubeSituation(cube=32, centred=False, max_cube=64)

    assert not DEFAULT.should_double(at_maximum, chances(0.75))
    assert DEFAULT.should_double(one_below, chances(0.75))


@given(
    cube=st.sampled_from([1, 2, 4, 8, 64]),
    point=st.floats(0.0, 1.0),
    won=st.floats(0.0, 0.5),
    lost=st.floats(0.0, 0.5),
    cube_life=st.floats(0.0, 1.0),
)
def test_a_double_is_offered_only_when_the_cube_may_be_turned(
    cube: int, point: float, won: float, lost: float, cube_life: float
) -> None:
    situation = CubeSituation(cube=cube, centred=False, max_cube=cube)

    assert not JanowskiStrategy(cube_life).should_double(
        situation, chances(point, won=won, lost=lost)
    )


def test_the_crawford_rule_is_of_matches_only() -> None:
    with pytest.raises(InvalidRequestError, match="Crawford"):
        CubeSituation(crawford=CrawfordStatus.CRAWFORD)
