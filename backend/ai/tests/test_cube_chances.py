"""The values a cube strategy reads: the chances and the cube's situation.

Both are plain numbers (spec BG-58, Q002): the chances of the side on roll as the
network gives them, cubeless, and the cube and the score as the side that decides sees
them.
"""

from dataclasses import dataclass
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.cube import (
    MAX_BACKGAMMON_SHARE,
    MAX_GAMMON_SHARE,
    Chances,
    CubeSituation,
)
from backgammon_ai.errors import InvalidRequestError
from backgammon_engine import CrawfordStatus


@st.composite
def chances(draw: st.DrawFn) -> Chances:
    """Return any consistent chances: each at most the one it is a kind of."""
    win = draw(st.floats(0.0, 1.0))
    win_gammon = draw(st.floats(0.0, 1.0)) * win
    win_backgammon = draw(st.floats(0.0, 1.0)) * win_gammon
    lose_gammon = draw(st.floats(0.0, 1.0)) * (1.0 - win)
    lose_backgammon = draw(st.floats(0.0, 1.0)) * lose_gammon
    return Chances(win, win_gammon, win_backgammon, lose_gammon, lose_backgammon)


# ----------------------------------------------------------------------- chances


def test_chances_keep_their_five_values_and_the_chance_of_losing() -> None:
    values = Chances(0.75, 0.25, 0.0, 0.125, 0.0)

    assert (values.win, values.win_gammon, values.win_backgammon) == (0.75, 0.25, 0.0)
    assert (values.lose_gammon, values.lose_backgammon) == (0.125, 0.0)
    assert values.lose == 0.25


@pytest.mark.parametrize(
    "arguments",
    [
        (1.5, 0.0, 0.0, 0.0, 0.0),
        (0.5, -0.1, 0.0, 0.0, 0.0),
        (0.5, 0.6, 0.0, 0.0, 0.0),
        (0.5, 0.3, 0.4, 0.0, 0.0),
        (0.5, 0.0, 0.0, 0.6, 0.0),
        (0.5, 0.0, 0.0, 0.3, 0.4),
    ],
)
def test_chances_that_contradict_each_other_are_refused(
    arguments: tuple[float, float, float, float, float],
) -> None:
    with pytest.raises(InvalidRequestError, match=r"chances|gammon"):
        Chances(*arguments)


def test_flipped_chances_are_those_of_the_other_side() -> None:
    theirs = Chances(0.75, 0.25, 0.0, 0.125, 0.0).flipped()

    assert theirs == Chances(0.25, 0.125, 0.0, 0.25, 0.0)


@given(chances())
def test_flipping_twice_gives_the_chances_back_up_to_rounding(values: Chances) -> None:
    again = values.flipped().flipped()

    assert again.win == pytest.approx(values.win, abs=1e-12)
    assert again.win_gammon == pytest.approx(values.win_gammon, abs=1e-12)
    assert again.lose_gammon == pytest.approx(values.lose_gammon, abs=1e-12)


@dataclass(frozen=True)
class Values:
    """Anything with the five chances, as the network's ``Probabilities`` is."""

    win: float
    win_gammon: float
    win_backgammon: float
    lose_gammon: float
    lose_backgammon: float


def test_chances_are_read_from_anything_that_holds_the_five_values() -> None:
    assert Chances.of(Values(0.6, 0.2, 0.1, 0.1, 0.0)) == Chances(
        0.6, 0.2, 0.1, 0.1, 0.0
    )


def test_a_win_is_worth_its_gammons_and_a_loss_its_own() -> None:
    values = Chances(0.5, 0.25, 0.125, 0.25, 0.0)

    assert values.win_value == (0.5 + 0.25 + 0.125) / 0.5
    assert values.lose_value == (0.5 + 0.25 + 0.0) / 0.5


def test_a_result_that_cannot_happen_counts_as_a_single_game() -> None:
    assert Chances(0.0, 0.0, 0.0, 0.0, 0.0).win_value == 1.0
    assert Chances(1.0, 0.0, 0.0, 0.0, 0.0).lose_value == 1.0


GAMMONISH: Final = Chances(0.875, 0.75, 0.625, 0.125, 0.0625)


def test_bounded_chances_cut_the_gammons_and_the_backgammons() -> None:
    bounded = GAMMONISH.bounded()

    assert bounded.win == 0.875
    assert bounded.win_gammon == MAX_GAMMON_SHARE * 0.875
    assert bounded.win_backgammon == MAX_BACKGAMMON_SHARE * bounded.win_gammon
    assert bounded.lose_gammon == MAX_GAMMON_SHARE * bounded.lose
    assert bounded.lose_backgammon == MAX_BACKGAMMON_SHARE * bounded.lose_gammon


def test_chances_within_the_bounds_are_left_alone() -> None:
    values = Chances(0.5, 0.125, 0.0125, 0.125, 0.0125)

    assert values.bounded() == values


@given(chances())
def test_bounding_keeps_chances_consistent_and_never_raises_a_gammon(
    values: Chances,
) -> None:
    bounded = values.bounded()

    assert bounded.win == values.win
    assert bounded.win_backgammon <= bounded.win_gammon <= values.win_gammon
    assert bounded.lose_backgammon <= bounded.lose_gammon <= values.lose_gammon
    assert bounded.win_gammon <= MAX_GAMMON_SHARE * values.win + 1e-15


# --------------------------------------------------------------------- situations


def test_a_money_situation_is_a_centred_cube_at_one_by_default() -> None:
    situation = CubeSituation()

    assert (situation.cube, situation.centred, situation.length) == (1, True, None)
    assert (situation.my_score, situation.their_score) == (0, 0)
    assert situation.crawford is CrawfordStatus.NONE


def test_a_match_situation_knows_the_points_each_side_needs() -> None:
    situation = CubeSituation(length=7, my_score=2, their_score=5, crawford_rule=True)

    assert (situation.my_away, situation.their_away) == (5, 2)


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"cube": 3}, "powers of two"),
        ({"max_cube": 6}, "powers of two"),
        ({"cube": 8, "max_cube": 4}, "passes the maximum"),
        ({"my_score": 1}, "money game"),
        ({"crawford": CrawfordStatus.CRAWFORD}, "Crawford"),
        ({"jacoby": True, "length": 5}, "Jacoby"),
        ({"length": 5, "my_score": 5}, "below the length"),
        ({"length": 5, "their_score": -1}, "below the length"),
        ({"length": 0}, "at least 1 point"),
        (
            {"length": 5, "crawford": CrawfordStatus.CRAWFORD, "crawford_rule": False},
            "Crawford",
        ),
    ],
)
def test_a_situation_that_cannot_arise_is_refused(
    fields: dict[str, object], message: str
) -> None:
    with pytest.raises(InvalidRequestError, match=message):
        CubeSituation(**fields)  # type: ignore[arg-type]


def test_the_scores_of_a_money_game_have_no_away() -> None:
    with pytest.raises(InvalidRequestError, match="money game"):
        _ = CubeSituation().my_away
