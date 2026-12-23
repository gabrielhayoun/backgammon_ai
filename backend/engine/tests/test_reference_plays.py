"""The reference generator's plays: every legal play of a roll, one per position.

Each test isolates one rule on a small position built from the mover's point of view
(see ``builders.position``: checkers that are not placed are borne off). Plays are
compared as text, so the tests also pin the canonical form of each play and the order
of the plays: moves from the highest point first, and the higher die first.
"""

from collections.abc import Mapping

import pytest
from builders import notation, position

from backgammon_engine.board import Board, starting_board
from backgammon_engine.dice import Dice
from backgammon_engine.movegen import reference_plays
from backgammon_engine.points import BAR, counts_from
from backgammon_engine.side import Side
from backgammon_engine.variants import Variant, VariantName

THREE_CHECKERS = Variant(
    name=VariantName("three"),
    start_layout=counts_from({24: 1, 23: 1, 22: 1}),
    checkers_per_side=3,
)


def plays_of(board: Board, dice: Dice, side: Side = Side.WHITE) -> list[str]:
    """Return the reference plays of a roll, written as text."""
    return [notation(play.moves) for play in reference_plays(board, side, dice)]


def test_the_opening_6_5_has_seven_plays_in_canonical_order() -> None:
    # 13/2 can be played 13/7/2, 13/8/2 or 8/2 13/8: one play, written 13/7 7/2.
    assert plays_of(starting_board(), Dice(6, 5)) == [
        "24/18 18/13",
        "24/18 13/8",
        "24/18 8/3",
        "13/7 13/8",
        "13/7 8/3",
        "13/7 7/2",
        "8/2 8/3",
    ]


def test_the_order_of_the_dice_does_not_matter() -> None:
    board = starting_board()

    assert reference_plays(board, Side.WHITE, Dice(5, 6)) == reference_plays(
        board, Side.WHITE, Dice(6, 5)
    )


def test_black_gets_the_same_plays_in_its_own_numbering() -> None:
    board = starting_board()

    assert reference_plays(board, Side.BLACK, Dice(6, 5)) == reference_plays(
        board, Side.WHITE, Dice(6, 5)
    )


def test_as_many_dice_as_possible_must_be_used() -> None:
    # 13/10 is a legal 3, but after it no 6 can be played (10/4 is closed), while
    # other plays use both dice: 13/10 alone is not a legal play.
    board = position({13: 1, 10: 1, 1: 13}, {4: 2})

    assert plays_of(board, Dice(6, 3)) == ["13/7 10/7", "10/7 7/1"]


@pytest.mark.parametrize(
    ("theirs", "expected"),
    [
        pytest.param({13: 2}, ["24/18"], id="either die but not both: the higher"),
        pytest.param({13: 2, 18: 2}, ["24/19"], id="the higher die cannot move"),
    ],
)
def test_when_only_one_die_can_be_used_the_higher_is_played(
    theirs: Mapping[int, int], expected: list[str]
) -> None:
    board = position({24: 1, 1: 14}, theirs)

    assert plays_of(board, Dice(6, 5)) == expected


def test_a_double_is_played_four_times() -> None:
    assert plays_of(starting_board(), Dice(5, 5)) == [
        "13/8 13/8 13/8 13/8",
        "13/8 13/8 13/8 8/3",
        "13/8 13/8 8/3 8/3",
        "13/8 8/3 8/3 8/3",
    ]


@pytest.mark.parametrize(
    ("mine", "theirs", "dice", "expected"),
    [
        pytest.param({BAR: 1, 1: 14}, {17: 2}, Dice(4, 4), ["bar/21"], id="one move"),
        pytest.param({13: 1, 1: 14}, {7: 2}, Dice(2, 2), ["13/11 11/9"], id="two"),
        pytest.param(
            {13: 1, 10: 1, 1: 13}, {4: 2}, Dice(3, 3), ["13/10 10/7 10/7"], id="three"
        ),
        pytest.param({13: 1, 1: 14}, {7: 2}, Dice(6, 6), [""], id="none"),
    ],
)
def test_a_double_that_cannot_be_played_four_times_is_played_as_far_as_it_can(
    mine: Mapping[int, int],
    theirs: Mapping[int, int],
    dice: Dice,
    expected: list[str],
) -> None:
    assert plays_of(position(mine, theirs), dice) == expected


@pytest.mark.parametrize(
    ("mine", "theirs", "dice"),
    [
        pytest.param({BAR: 1, 13: 2}, {19: 2, 21: 2}, Dice(6, 4), id="dancing"),
        pytest.param({13: 1, 1: 14}, {7: 2, 12: 2}, Dice(6, 1), id="blocked"),
        pytest.param({}, {}, Dice(6, 5), id="every checker already off"),
    ],
)
def test_a_roll_with_no_legal_move_gives_only_the_empty_play(
    mine: Mapping[int, int], theirs: Mapping[int, int], dice: Dice
) -> None:
    assert plays_of(position(mine, theirs), dice) == [""]


def test_two_checkers_on_the_bar_and_one_die_that_enters() -> None:
    board = position({BAR: 2, 1: 13}, {20: 2})

    assert plays_of(board, Dice(5, 2)) == ["bar/23"]


@pytest.mark.parametrize(
    ("mine", "dice", "expected"),
    [
        pytest.param({2: 1}, Dice(6, 5), ["2/off(6)"], id="either die: the 6"),
        pytest.param({5: 1}, Dice(6, 1), ["5/off(6)"], id="one die or two"),
        pytest.param(
            {3: 1, 1: 1}, Dice(4, 4), ["3/off(4) 1/off(4)"], id="two of four moves"
        ),
    ],
)
def test_bearing_off_the_last_checker_ends_the_play(
    mine: Mapping[int, int], dice: Dice, expected: list[str]
) -> None:
    assert plays_of(position(mine), dice) == expected


def test_plays_on_the_same_points_that_hit_different_blots_are_different() -> None:
    # Black has blots on White's 10 and 5 points: 13/10*/5* hits both, 13/8/5*
    # hits one. White's checkers end on the same points, but the positions differ.
    board = position({13: 1, 1: 14}, {10: 1, 5: 1})

    assert plays_of(board, Dice(5, 3)) == ["13/8 8/5*", "13/10* 10/5*"]


def test_a_hit_belongs_to_the_first_checker_that_lands_on_the_blot() -> None:
    # A Black blot on White's 7-point. 13/7* 8/7 and 8/7* 13/7 are one play, written
    # with the furthest checker first. 13/7*/6 and 13/12/6 leave White's checkers on
    # the same points, as do 8/7*/1 and 8/2/1, but only one of each pair hits.
    board = position({13: 1, 8: 1, 1: 13}, {7: 1})

    assert plays_of(board, Dice(6, 1)) == [
        "13/7* 8/7",
        "13/7* 7/6",
        "13/12 12/6",
        "13/12 8/2",
        "8/2 2/1",
        "8/7* 7/1",
    ]


def test_other_variants_follow_the_same_rules() -> None:
    # Three checkers a side, one already off.
    board = position({3: 1, 2: 1}, variant=THREE_CHECKERS)

    assert plays_of(board, Dice(3, 2)) == ["3/off 2/off", "3/1 2/off(3)"]
