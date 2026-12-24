"""Properties of the board over generated positions (Y414).

Three families, as the ticket asks: checker conservation, pip arithmetic and mirror
symmetry. The number of examples comes from the active Hypothesis profile (see
``backend/conftest.py``): 100 locally, 2,000 in CI and 100,000 at night.
"""

import pytest
from hypothesis import event, given
from hypothesis import strategies as st
from strategies import (
    boards,
    perturbed_counts,
    relocate,
    relocations,
    sides,
    slots,
    with_counts,
)

from backgammon_engine.board import Board, flip, pip_count
from backgammon_engine.errors import CheckerCountError, EngineError
from backgammon_engine.points import BAR, OFF, SLOTS, Counts, Point, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import Variant

type Relocation = tuple[Board, Side, Point, Point]


def outcome(white: Counts, black: Counts, variant: Variant) -> str:
    """Build a board and name the error it raises, or ``"valid"``."""
    try:
        Board(white=white, black=black, variant=variant)
    except EngineError as error:
        return type(error).__name__
    return "valid"


# ------------------------------------------------------------ checker conservation


@given(boards())
def test_conservation_each_side_holds_exactly_its_variants_checkers(
    board: Board,
) -> None:
    for side in Side:
        assert sum(board.counts(side)) == board.variant.checkers_per_side


@given(relocations())
def test_conservation_moving_or_hitting_keeps_every_checker(
    relocation: Relocation,
) -> None:
    board, side, source, target = relocation

    moved = relocate(board, side, source, target)

    for each in Side:
        assert sum(moved.counts(each)) == board.variant.checkers_per_side


@given(boards(), sides, st.data())
def test_conservation_a_checker_more_or_less_is_refused(
    board: Board, side: Side, data: st.DataObject
) -> None:
    counts = list(board.counts(side))
    if data.draw(st.booleans(), label="add a checker"):
        counts[data.draw(slots, label="where")] += 1
    else:
        occupied = [slot for slot, count in enumerate(counts) if count > 0]
        counts[data.draw(st.sampled_from(occupied), label="from where")] -= 1

    with pytest.raises(CheckerCountError):
        with_counts(board, side, tuple(counts))


# ------------------------------------------------------------ pip arithmetic


@given(boards())
def test_pip_arithmetic_the_count_adds_up_every_checkers_own_number(
    board: Board,
) -> None:
    for side in Side:
        counts = board.counts(side)
        checkers = [slot for slot in range(SLOTS) for _ in range(counts[slot])]

        assert pip_count(board, side) == sum(checkers)


@given(boards())
def test_pip_arithmetic_the_count_is_zero_exactly_when_every_checker_is_off(
    board: Board,
) -> None:
    for side in Side:
        pips = pip_count(board, side)
        all_off = board.counts(side)[OFF] == board.variant.checkers_per_side

        assert 0 <= pips <= BAR * board.variant.checkers_per_side
        assert (pips == 0) is all_off


@given(relocations())
def test_pip_arithmetic_a_move_saves_its_distance_and_a_hit_costs_its_point(
    relocation: Relocation,
) -> None:
    board, side, source, target = relocation
    hit = target != OFF and board.counts(side.opponent)[opposite(target)] == 1
    event("hit" if hit else "no hit")

    moved = relocate(board, side, source, target)

    assert pip_count(moved, side) == pip_count(board, side) - (source - target)
    sent_back = target if hit else 0
    assert pip_count(moved, side.opponent) == (
        pip_count(board, side.opponent) + sent_back
    )


# ------------------------------------------------------------ mirror symmetry


@given(boards())
def test_mirror_symmetry_flipping_twice_gives_back_the_board(board: Board) -> None:
    assert flip(flip(board)) == board


@given(boards())
def test_mirror_symmetry_flipping_swaps_the_sides_and_their_pip_counts(
    board: Board,
) -> None:
    flipped = flip(board)

    for side in Side:
        assert flipped.counts(side) == board.counts(side.opponent)
        assert pip_count(flipped, side) == pip_count(board, side.opponent)


@given(relocations())
def test_mirror_symmetry_the_other_side_makes_the_mirrored_move_on_the_flip(
    relocation: Relocation,
) -> None:
    board, side, source, target = relocation

    mirrored = relocate(flip(board), side.opponent, source, target)

    assert mirrored == flip(relocate(board, side, source, target))


@given(perturbed_counts())
def test_mirror_symmetry_a_board_and_its_mirror_are_valid_or_invalid_together(
    perturbed: tuple[Counts, Counts, Variant],
) -> None:
    white, black, variant = perturbed
    result = outcome(white, black, variant)
    event(result)

    assert outcome(black, white, variant) == result
