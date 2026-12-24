"""Point numbering: the 26 slots of a side, and the opponent's numbers."""

import pytest

from backgammon_engine.errors import InvalidPointError
from backgammon_engine.points import (
    BAR,
    OFF,
    POINTS,
    SLOTS,
    Point,
    counts_from,
    opposite,
)


def test_the_slots_run_from_off_through_the_points_to_the_bar() -> None:
    assert OFF == 0
    assert tuple(range(1, 25)) == POINTS
    assert BAR == 25
    assert SLOTS == 26


@pytest.mark.parametrize(
    ("mine", "theirs"), [(1, 24), (6, 19), (12, 13), (13, 12), (24, 1)]
)
def test_my_point_is_the_opponents_point_twenty_five_minus_it(
    mine: int, theirs: int
) -> None:
    assert opposite(Point(mine)) == theirs


@pytest.mark.parametrize("point", POINTS)
def test_the_opposite_of_the_opposite_is_the_point_itself(point: Point) -> None:
    assert opposite(opposite(point)) == point


@pytest.mark.parametrize("slot", [OFF, BAR, -1, 26])
def test_the_bar_and_the_borne_off_tray_have_no_opposite(slot: int) -> None:
    with pytest.raises(InvalidPointError, match=f"not {slot}$"):
        opposite(Point(slot))


def test_counts_from_puts_the_checkers_in_the_listed_slots() -> None:
    counts = counts_from({BAR: 1, 24: 2, OFF: 3})

    assert len(counts) == SLOTS
    assert counts[BAR] == 1
    assert counts[24] == 2
    assert counts[OFF] == 3
    assert sum(counts) == 6


def test_counts_from_nothing_is_an_empty_side() -> None:
    assert counts_from({}) == (0,) * SLOTS


@pytest.mark.parametrize("slot", [-1, 26, 100])
def test_counts_from_refuses_slots_outside_the_board(slot: int) -> None:
    with pytest.raises(InvalidPointError, match=rf"\[{slot}\]"):
        counts_from({6: 1, slot: 1})
