"""The TD network's encoding: Tesauro's 196 inputs, from the side on roll (BG-53).

Each side has 98 inputs, the side on roll's first, in its own numbering: four units
for each of its 24 points (input ``4 (p - 1) + u`` of the side), then its bar, then
its borne-off checkers (spec Q002). The hand-written vectors below follow Tesauro's
description, not the code.
"""

from collections.abc import Mapping, Sequence
from typing import Final

import numpy as np
import pytest
import strategies
from ai_test_td import decoded, drawn_positions, position_of, reference_inputs
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.search import Position
from backgammon_ai.td import (
    BAR_INPUT,
    ENCODING_ID,
    INPUTS,
    OFF_INPUT,
    SIDE_INPUTS,
    UNITS_PER_POINT,
    InvalidNetworkError,
    encode,
    encode_batch,
)
from backgammon_engine import STANDARD, Board, Side, counts_from, flip

START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)


def side_inputs(
    points: Mapping[int, Sequence[float]], *, bar: float = 0.0, off: float = 0.0
) -> list[float]:
    """Return one side's 98 inputs, written out: each listed point's four units."""
    inputs = [0.0] * SIDE_INPUTS
    for point, units in points.items():
        inputs[4 * (point - 1) : 4 * point] = units
    inputs[96] = bar
    inputs[97] = off
    return inputs


START_SIDE: Final = side_inputs(
    {
        24: [1, 1, 0, 0],  # two checkers
        13: [1, 1, 1, 1],  # five: the fourth unit is (5 - 3) / 2
        8: [1, 1, 1, 0],  # three
        6: [1, 1, 1, 1],  # five
    }
)


# ------------------------------------------------------- the layout, by hand


def test_the_encoding_has_an_id_and_196_inputs_in_two_halves() -> None:
    assert ENCODING_ID == "tesauro-196-v1"
    assert (UNITS_PER_POINT, BAR_INPUT, OFF_INPUT) == (4, 96, 97)
    assert SIDE_INPUTS == 98
    assert INPUTS == 2 * SIDE_INPUTS == 196


def test_the_starting_position_lights_the_same_units_on_both_sides() -> None:
    inputs = encode(START)

    assert inputs.shape == (INPUTS,)
    assert inputs.dtype == np.float64
    assert inputs.tolist() == START_SIDE + START_SIDE


def test_a_checker_on_the_bar_is_half_an_input() -> None:
    on_roll = counts_from({25: 1, 24: 2, 13: 4, 8: 3, 6: 5})
    opponent = counts_from({25: 3, 13: 5, 8: 3, 6: 4})

    inputs = encode(Position(on_roll, opponent))

    assert inputs.tolist() == side_inputs(
        {24: [1, 1, 0, 0], 13: [1, 1, 1, 0.5], 8: [1, 1, 1, 0], 6: [1, 1, 1, 1]},
        bar=0.5,
    ) + side_inputs(
        {13: [1, 1, 1, 1], 8: [1, 1, 1, 0], 6: [1, 1, 1, 0.5]},
        bar=1.5,
    )


def test_a_point_of_seven_holds_two_in_its_fourth_unit() -> None:
    opponent = counts_from({13: 5, 8: 3, 6: 7})

    inputs = encode(Position(STANDARD.start_layout, opponent))

    assert inputs[SIDE_INPUTS:].tolist() == side_inputs(
        {13: [1, 1, 1, 1], 8: [1, 1, 1, 0], 6: [1, 1, 1, 2]}
    )


def test_a_bear_off_counts_the_checkers_off_over_15() -> None:
    on_roll = counts_from({0: 12, 2: 1, 1: 2})
    opponent = counts_from({0: 5, 4: 6, 3: 4})

    inputs = encode(Position(on_roll, opponent))

    assert inputs.tolist() == side_inputs(
        {2: [1, 0, 0, 0], 1: [1, 1, 0, 0]}, off=12 / 15
    ) + side_inputs({4: [1, 1, 1, 1.5], 3: [1, 1, 1, 0.5]}, off=5 / 15)


@pytest.mark.parametrize(
    ("checkers", "units"),
    [
        (0, [0, 0, 0, 0]),
        (1, [1, 0, 0, 0]),
        (2, [1, 1, 0, 0]),
        (3, [1, 1, 1, 0]),
        (4, [1, 1, 1, 0.5]),
        (5, [1, 1, 1, 1]),
        (15, [1, 1, 1, 6]),
    ],
)
@pytest.mark.parametrize("half", [0, 1], ids=["on roll", "opponent"])
def test_each_unit_turns_on_at_its_boundary(
    checkers: int, units: list[float], half: int
) -> None:
    counts = counts_from({9: checkers, 0: 15 - checkers})
    empty = counts_from({0: 15})
    position = Position(counts, empty) if half == 0 else Position(empty, counts)
    start = half * SIDE_INPUTS + 4 * (9 - 1)

    inputs = encode(position)

    assert inputs[start : start + 4].tolist() == units


@pytest.mark.parametrize("checkers", range(16))
def test_the_bar_and_the_tray_are_scaled_counts(checkers: int) -> None:
    counts = counts_from({25: checkers, 0: 15 - checkers})

    inputs = encode(Position(counts, counts))

    assert inputs[BAR_INPUT] == inputs[SIDE_INPUTS + BAR_INPUT] == checkers / 2
    assert inputs[OFF_INPUT] == inputs[SIDE_INPUTS + OFF_INPUT] == (15 - checkers) / 15


def test_a_lone_checker_lights_the_first_unit_of_its_point_and_side() -> None:
    for half in (0, 1):
        for point in range(1, 25):
            counts = counts_from({point: 1})
            empty = counts_from({})
            position = Position(counts, empty) if half == 0 else Position(empty, counts)

            lit = encode(position).nonzero()[0].tolist()

            assert lit == [half * SIDE_INPUTS + 4 * (point - 1)]


def test_the_encoding_is_the_reference_on_hand_built_positions() -> None:
    on_roll = counts_from({25: 2, 20: 7, 3: 4, 0: 2})
    opponent = counts_from({1: 15})

    position = Position(on_roll, opponent)

    assert encode(position).tolist() == reference_inputs(position)


# ------------------------------------------------------------- properties


@given(position=drawn_positions())
def test_every_position_is_196_finite_inputs_equal_to_the_reference(
    position: Position,
) -> None:
    inputs = encode(position)

    assert inputs.shape == (INPUTS,)
    assert np.isfinite(inputs).all()
    assert inputs.tolist() == reference_inputs(position)


@given(position=drawn_positions())
def test_the_units_of_a_point_are_binary_then_the_halved_excess(
    position: Position,
) -> None:
    points = encode(position).reshape(2, SIDE_INPUTS)[:, :BAR_INPUT].reshape(2, 24, 4)

    assert set(points[..., :3].ravel().tolist()) <= {0.0, 1.0}
    assert (points[..., 0] >= points[..., 1]).all()
    assert (points[..., 1] >= points[..., 2]).all()
    assert (points[..., 3] >= 0).all()
    assert (points[..., 2][points[..., 3] > 0] == 1).all()


@given(board=strategies.boards(), side=strategies.sides)
def test_the_inputs_count_every_checker_and_decode_to_the_position(
    board: Board, side: Side
) -> None:
    position = position_of(board, side)
    inputs = encode(position).tolist()

    for start in (0, SIDE_INPUTS):
        half = inputs[start : start + SIDE_INPUTS]
        on_points = sum(
            half[unit] + half[unit + 1] + half[unit + 2] + 2 * half[unit + 3]
            for unit in range(0, BAR_INPUT, 4)
        )
        total = on_points + 2 * half[BAR_INPUT] + 15 * half[OFF_INPUT]
        assert total == pytest.approx(board.variant.checkers_per_side)
    assert decoded(inputs) == position


@given(board=strategies.boards(variant=st.just(STANDARD)), side=strategies.sides)
def test_a_standard_position_keeps_every_input_in_its_range(
    board: Board, side: Side
) -> None:
    halves = encode(position_of(board, side)).reshape(2, SIDE_INPUTS)
    points = halves[:, :BAR_INPUT].reshape(2, 24, 4)

    assert ((points[..., 3] >= 0) & (points[..., 3] <= 6)).all()
    assert ((halves[:, BAR_INPUT] >= 0) & (halves[:, BAR_INPUT] <= 7.5)).all()
    assert ((halves[:, OFF_INPUT] >= 0) & (halves[:, OFF_INPUT] <= 1)).all()


@given(board=strategies.boards(), side=strategies.sides)
def test_with_the_other_side_on_roll_the_two_halves_swap(
    board: Board, side: Side
) -> None:
    mine = encode(position_of(board, side))
    theirs = encode(position_of(board, side.opponent))

    assert theirs.tolist() == [*mine[SIDE_INPUTS:], *mine[:SIDE_INPUTS]]


@given(board=strategies.boards(), side=strategies.sides)
def test_the_colours_do_not_matter_only_the_side_on_roll(
    board: Board, side: Side
) -> None:
    assert np.array_equal(
        encode(position_of(board, side)),
        encode(position_of(flip(board), side.opponent)),
    )


@given(positions=st.lists(drawn_positions(), max_size=12))
def test_a_batch_is_one_matrix_of_its_positions_inputs(
    positions: list[Position],
) -> None:
    matrix = encode_batch(positions)

    assert matrix.shape == (len(positions), INPUTS)
    for row, position in zip(matrix, positions, strict=True):
        assert np.array_equal(row, encode(position))


def test_an_empty_batch_is_a_matrix_of_no_rows() -> None:
    assert encode_batch([]).shape == (0, INPUTS)


@pytest.mark.parametrize("count", [-1, 256])
def test_a_count_outside_0_to_255_is_refused(count: int) -> None:
    counts = (count, *STANDARD.start_layout[1:])

    with pytest.raises(InvalidNetworkError, match="between 0 and 255"):
        encode_batch([START, Position(counts, STANDARD.start_layout)])


def test_the_most_a_count_may_be_is_255() -> None:
    counts = counts_from({0: 255})

    inputs = encode(Position(counts, counts))

    assert inputs[OFF_INPUT] == 255 / 15
