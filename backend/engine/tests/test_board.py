"""The board: both sides' checkers, each side in its own pip numbers."""

import pytest

from backgammon_engine.board import Board, flip, pip_count, starting_board
from backgammon_engine.errors import (
    CheckerCountError,
    InvalidBoardError,
    NegativeCountError,
    SharedPointError,
)
from backgammon_engine.points import BAR, OFF, Counts, Point, counts_from, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant, VariantName

START = counts_from({24: 2, 13: 5, 8: 3, 6: 5})

# One checker on each of the 24, 23 and 22 points; never registered.
THREE_CHECKERS = Variant(
    name=VariantName("three"),
    start_layout=counts_from({24: 1, 23: 1, 22: 1}),
    checkers_per_side=3,
)


def board_with(side: Side, counts: Counts, *, others: Counts = START) -> Board:
    """Build a board where ``side`` has ``counts`` and its opponent ``others``."""
    if side is Side.WHITE:
        return Board(white=counts, black=others)
    return Board(white=others, black=counts)


# --------------------------------------------------------------------- construction


@pytest.mark.parametrize("side", list(Side))
def test_each_side_starts_on_its_own_24_13_8_and_6_points(side: Side) -> None:
    board = starting_board()

    assert board.counts(side) == START
    assert board.variant is STANDARD


def test_counts_returns_each_sides_own_tuple() -> None:
    white = counts_from({6: 15})
    black = counts_from({OFF: 15})

    board = Board(white=white, black=black)

    assert board.counts(Side.WHITE) == white
    assert board.counts(Side.BLACK) == black


def test_a_board_of_another_variant_holds_that_variants_checkers() -> None:
    board = starting_board(THREE_CHECKERS)

    assert board.variant is THREE_CHECKERS
    assert board.counts(Side.WHITE) == counts_from({24: 1, 23: 1, 22: 1})


@pytest.mark.parametrize("slot", [BAR, OFF])
def test_the_bar_and_the_borne_off_tray_are_not_shared(slot: Point) -> None:
    both = counts_from({slot: 1, 6: 14})

    board = Board(white=both, black=both)

    assert board.counts(Side.WHITE)[slot] == 1
    assert board.counts(Side.BLACK)[slot] == 1


# --------------------------------------------------------------------- invariants


@pytest.mark.parametrize("side", list(Side))
@pytest.mark.parametrize("slots", [25, 27])
def test_each_side_has_exactly_26_slots(side: Side, slots: int) -> None:
    counts = (*START, 0)[:slots]

    with pytest.raises(InvalidBoardError, match=f"has {slots} slots"):
        board_with(side, counts)


@pytest.mark.parametrize("side", list(Side))
@pytest.mark.parametrize("slot", [OFF, 1, 24, BAR])
def test_no_slot_holds_a_negative_number_of_checkers(side: Side, slot: int) -> None:
    counts = list(counts_from({6: 16}))
    counts[slot] = -1

    with pytest.raises(NegativeCountError, match=f"-1 checkers in slot {slot};"):
        board_with(side, tuple(counts))


@pytest.mark.parametrize("side", list(Side))
@pytest.mark.parametrize("total", [0, 14, 16])
def test_each_side_has_exactly_the_variants_checkers(side: Side, total: int) -> None:
    every_checker_off = counts_from({OFF: total})

    with pytest.raises(CheckerCountError, match=f"has {total} checkers, .* needs 15"):
        board_with(side, every_checker_off)


def test_the_number_of_checkers_comes_from_the_variant() -> None:
    with pytest.raises(CheckerCountError, match="the three variant needs 3"):
        Board(white=START, black=START, variant=THREE_CHECKERS)


@pytest.mark.parametrize("point", [1, 6, 12, 13, 24])
def test_no_point_holds_checkers_of_both_sides(point: int) -> None:
    white = counts_from({point: 1, OFF: 14})
    black = counts_from({opposite(Point(point)): 1, OFF: 14})

    with pytest.raises(
        SharedPointError, match=f"White's point {point} is Black's point {25 - point},"
    ):
        Board(white=white, black=black)


def test_a_negative_count_is_reported_before_a_wrong_total() -> None:
    counts = list(counts_from({6: 3}))
    counts[8] = -1

    with pytest.raises(NegativeCountError):
        Board(white=tuple(counts), black=START)


# --------------------------------------------------------------------- flip

# White has just been hit: one checker on the bar, and a blot on its 5-point.
MIDGAME = Board(
    white=counts_from({BAR: 1, 24: 1, 13: 4, 8: 3, 6: 5, 5: 1}),
    black=counts_from({24: 2, 13: 5, 8: 3, 6: 4, 5: 1}),
)


def test_the_starting_position_is_its_own_flip() -> None:
    assert flip(starting_board()) == starting_board()


def test_flipping_swaps_the_two_sides() -> None:
    flipped = flip(MIDGAME)

    assert flipped.counts(Side.WHITE) == MIDGAME.counts(Side.BLACK)
    assert flipped.counts(Side.BLACK) == MIDGAME.counts(Side.WHITE)


def test_flipping_twice_gives_back_the_same_board() -> None:
    assert flip(flip(MIDGAME)) == MIDGAME


def test_flipping_keeps_the_variant() -> None:
    assert flip(starting_board(THREE_CHECKERS)).variant is THREE_CHECKERS


# --------------------------------------------------------------------- pip counts


@pytest.mark.parametrize("side", list(Side))
def test_each_side_needs_167_pips_at_the_start(side: Side) -> None:
    assert pip_count(starting_board(), side) == 167


@pytest.mark.parametrize(("side", "pips"), [(Side.WHITE, 160), (Side.BLACK, 166)])
def test_a_checker_on_the_bar_counts_25_pips(side: Side, pips: int) -> None:
    assert pip_count(MIDGAME, side) == pips


def test_a_side_with_every_checker_borne_off_needs_no_pips() -> None:
    board = Board(white=counts_from({OFF: 15}), black=START)

    assert pip_count(board, Side.WHITE) == 0


def test_a_side_with_every_checker_on_the_bar_needs_25_pips_a_checker() -> None:
    board = Board(white=START, black=counts_from({BAR: 15}))

    assert pip_count(board, Side.BLACK) == 15 * 25
