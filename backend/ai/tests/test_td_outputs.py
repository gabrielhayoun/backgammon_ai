"""The network's five outputs: the clamp, the equity and the probabilities (BG-53).

The outputs are the side on roll's chances of a win, of a gammon or better, of a
backgammon, of losing a gammon or worse and of losing a backgammon. The clamp makes
them consistent; the equity is BG-47's cubeless equity (spec Q004).
"""

import math
from typing import Final

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from backgammon_ai.td import (
    OUTPUT_NAMES,
    OUTPUTS,
    InvalidNetworkError,
    Probabilities,
    clamp_outputs,
    equities,
)

EVEN: Final = Probabilities(0.5, 0.0, 0.0, 0.0, 0.0)

raw_outputs = arrays(
    np.float64,
    st.integers(min_value=0, max_value=6).map(lambda rows: (rows, OUTPUTS)),
    elements=st.floats(min_value=0, max_value=1),
)
"""Raw outputs of a batch, any values a sigmoid can give, consistent or not."""

consistent = st.builds(
    lambda chances: Probabilities(*clamp_outputs(np.array(chances)).tolist()),
    st.lists(st.floats(min_value=0, max_value=1), min_size=5, max_size=5),
)
"""Probabilities as the evaluator gives them: clamped outputs."""


def test_the_outputs_are_named_in_their_order() -> None:
    assert OUTPUTS == 5
    assert OUTPUT_NAMES == (
        "win",
        "win_gammon",
        "win_backgammon",
        "lose_gammon",
        "lose_backgammon",
    )


# ------------------------------------------------------------------ the clamp


@pytest.mark.parametrize(
    ("raw", "clamped"),
    [
        ([0.4, 0.5, 0.1, 0.1, 0.0], [0.4, 0.4, 0.1, 0.1, 0.0]),  # a gammon above a win
        ([0.4, 0.3, 0.35, 0.1, 0.0], [0.4, 0.3, 0.3, 0.1, 0.0]),  # backgammon above it
        ([0.4, 0.5, 0.6, 0.1, 0.0], [0.4, 0.4, 0.4, 0.1, 0.0]),  # both
        ([0.75, 0.1, 0.0, 0.3, 0.1], [0.75, 0.1, 0.0, 0.25, 0.1]),  # above the loss
        ([0.75, 0.1, 0.0, 0.2, 0.22], [0.75, 0.1, 0.0, 0.2, 0.2]),  # above its gammon
        ([0.75, 0.1, 0.0, 0.3, 0.27], [0.75, 0.1, 0.0, 0.25, 0.25]),  # both
    ],
)
def test_the_clamp_makes_each_result_at_most_the_one_it_is_a_kind_of(
    raw: list[float], clamped: list[float]
) -> None:
    assert clamp_outputs(np.array(raw)).tolist() == clamped


def test_consistent_outputs_go_through_the_clamp_unchanged() -> None:
    raw = np.array([[0.6, 0.2, 0.05, 0.1, 0.01], [0.3, 0.3, 0.3, 0.7, 0.7]])

    assert np.array_equal(clamp_outputs(raw), raw)


@given(raw=raw_outputs)
def test_clamped_outputs_are_always_consistent(raw: np.ndarray) -> None:
    clamped = clamp_outputs(raw)

    assert clamped.shape == raw.shape
    for row in clamped.tolist():
        Probabilities(*row)  # raises if they are not


@pytest.mark.parametrize("shape", [(4,), (2, 6), (0,)])
def test_the_clamp_refuses_anything_but_five_outputs_a_row(
    shape: tuple[int, ...],
) -> None:
    with pytest.raises(InvalidNetworkError, match="5 outputs"):
        clamp_outputs(np.zeros(shape))


# ----------------------------------------------------------------- the equity


@pytest.mark.parametrize(
    ("chances", "equity"),
    [
        ((1, 0, 0, 0, 0), 1.0),  # a certain single win
        ((1, 1, 0, 0, 0), 2.0),  # a certain gammon
        ((1, 1, 1, 0, 0), 3.0),  # a certain backgammon
        ((0, 0, 0, 0, 0), -1.0),  # a certain single loss
        ((0, 0, 0, 1, 0), -2.0),  # a certain gammon lost
        ((0, 0, 0, 1, 1), -3.0),  # a certain backgammon lost
        ((0.5, 0, 0, 0, 0), 0.0),  # an even game without gammons
        ((0.5, 0.25, 0, 0.25, 0), 0.0),  # gammons that cancel
        ((0.75, 0.25, 0.0, 0.0, 0.0), 0.75),  # 2(0.75) - 1 + 0.25
    ],
)
def test_the_equity_counts_each_result_at_its_points(
    chances: tuple[float, ...], equity: float
) -> None:
    probabilities = Probabilities(*chances)

    assert probabilities.equity == equity
    assert equities(np.array([chances], dtype=np.float64)).tolist() == [equity]


@given(raw=raw_outputs)
def test_the_array_equity_is_the_probabilities_equity_to_the_last_bit(
    raw: np.ndarray,
) -> None:
    clamped = clamp_outputs(raw)

    values = equities(clamped).tolist()

    assert values == [Probabilities(*row).equity for row in clamped.tolist()]
    assert all(-3 <= value <= 3 for value in values)


# ---------------------------------------------------------- the probabilities


def test_the_chance_of_a_loss_is_what_a_win_leaves() -> None:
    assert Probabilities(0.625, 0.25, 0.0, 0.125, 0.0).lose == 0.375


@pytest.mark.parametrize(
    ("chances", "message"),
    [
        ((1.5, 0, 0, 0, 0), "between 0 and 1"),
        ((0.5, -0.1, 0, 0, 0), "between 0 and 1"),
        ((0.5, 0, 0, 0, math.nan), "between 0 and 1"),
        ((0.5, 0.6, 0, 0, 0), "a win at least a gammon"),
        ((0.5, 0.2, 0.3, 0, 0), "a win at least a gammon"),
        ((0.5, 0, 0, 0.6, 0), "a loss at least a gammon"),
        ((0.5, 0, 0, 0.2, 0.3), "a loss at least a gammon"),
    ],
)
def test_probabilities_refuse_chances_that_contradict_each_other(
    chances: tuple[float, ...], message: str
) -> None:
    with pytest.raises(InvalidNetworkError, match=message):
        Probabilities(*chances)


def test_flipping_gives_the_same_chances_for_the_other_side() -> None:
    probabilities = Probabilities(0.75, 0.25, 0.125, 0.125, 0.0625)

    assert probabilities.flipped() == Probabilities(0.25, 0.125, 0.0625, 0.25, 0.125)
    assert probabilities.flipped().flipped() == probabilities
    assert EVEN.flipped() == EVEN


@given(probabilities=consistent)
def test_flipping_twice_restores_the_chances_and_negates_the_equity_once(
    probabilities: Probabilities,
) -> None:
    flipped = probabilities.flipped()
    back = flipped.flipped()

    assert flipped.equity == pytest.approx(-probabilities.equity, abs=1e-15)
    for name in OUTPUT_NAMES:
        assert getattr(back, name) == pytest.approx(
            getattr(probabilities, name), abs=1e-15
        )


def test_flipping_a_win_that_is_all_gammons_keeps_the_chances_valid() -> None:
    probabilities = Probabilities(0.1, 0.1, 0.1, 0.9, 0.9)

    flipped = probabilities.flipped()

    assert flipped.win == 1 - 0.1
    assert flipped.lose_gammon <= flipped.lose
    assert flipped.lose_backgammon <= flipped.lose_gammon
    assert flipped.lose_gammon == pytest.approx(0.1, abs=1e-15)
