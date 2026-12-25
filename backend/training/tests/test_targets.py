"""The perspective flip and the terminal targets: where TD learners go wrong."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.extra import numpy as hnp

from backgammon_ai.td import Probabilities, equities
from backgammon_training.errors import InvalidResultError
from backgammon_training.targets import flip_outputs, flip_rows, result_vector


def test_a_win_becomes_a_loss_and_a_gammon_won_a_gammon_lost() -> None:
    mine = np.array([0.75, 0.25, 0.125, 0.5, 0.0625])

    theirs = flip_outputs(mine)

    # The win is 1 - win; the gammons won and lost swap places.
    np.testing.assert_array_equal(theirs, [0.25, 0.5, 0.0625, 0.25, 0.125])


def test_the_flip_agrees_with_the_networks_probabilities() -> None:
    chances = Probabilities(0.75, 0.25, 0.125, 0.25, 0.0625)

    flipped = flip_outputs(
        np.array(
            [
                chances.win,
                chances.win_gammon,
                chances.win_backgammon,
                chances.lose_gammon,
                chances.lose_backgammon,
            ]
        )
    )

    theirs = chances.flipped()
    np.testing.assert_array_equal(
        flipped,
        [
            theirs.win,
            theirs.win_gammon,
            theirs.win_backgammon,
            theirs.lose_gammon,
            theirs.lose_backgammon,
        ],
    )


_OUTPUTS = hnp.arrays(np.float64, 5, elements=st.floats(0.0, 1.0))


@given(_OUTPUTS)
def test_flipping_twice_gives_the_outputs_back(outputs: np.ndarray) -> None:
    np.testing.assert_allclose(flip_outputs(flip_outputs(outputs)), outputs, atol=1e-15)


@given(_OUTPUTS)
def test_the_flip_negates_the_equity(outputs: np.ndarray) -> None:
    mine = float(equities(outputs))
    theirs = float(equities(flip_outputs(outputs)))

    assert theirs == pytest.approx(-mine, abs=1e-12)


def test_the_flip_of_a_batch_is_the_flip_of_its_rows() -> None:
    batch = np.random.default_rng(1).uniform(size=(4, 5))

    flipped = flip_outputs(batch)

    for row, expected in zip(batch, flipped, strict=True):
        np.testing.assert_array_equal(flip_outputs(row), expected)


def test_the_flip_does_not_change_its_argument() -> None:
    outputs = np.array([0.1, 0.2, 0.3, 0.4, 0.5])

    flip_outputs(outputs)
    flip_rows(outputs)

    np.testing.assert_array_equal(outputs, [0.1, 0.2, 0.3, 0.4, 0.5])


def test_the_rows_of_a_gradient_flip_with_the_outputs() -> None:
    rows = np.arange(10.0).reshape(5, 2)

    flipped = flip_rows(rows)

    # The gradient of 1 - win is minus the gradient of the win; the gammons swap.
    np.testing.assert_array_equal(
        flipped, [[-0.0, -1.0], [6.0, 7.0], [8.0, 9.0], [2.0, 3.0], [4.0, 5.0]]
    )


def test_the_flip_is_affine_with_the_rows_flip_as_its_linear_part() -> None:
    generator = np.random.default_rng(2)
    one, other = generator.uniform(size=5), generator.uniform(size=5)

    np.testing.assert_allclose(
        flip_outputs(one) - flip_outputs(other), flip_rows(one - other), atol=1e-15
    )


@pytest.mark.parametrize(
    ("points", "winner", "loser"),
    [
        (1, [1, 0, 0, 0, 0], [0, 0, 0, 0, 0]),
        (2, [1, 1, 0, 0, 0], [0, 0, 0, 1, 0]),
        (3, [1, 1, 1, 0, 0], [0, 0, 0, 1, 1]),
    ],
)
def test_a_finished_game_gives_the_actual_result(
    points: int, winner: list[int], loser: list[int]
) -> None:
    target = result_vector(points)

    np.testing.assert_array_equal(target, winner)
    # The loser's five-vector is the winner's, flipped.
    np.testing.assert_array_equal(flip_outputs(target), loser)
    assert float(equities(target)) == points


@pytest.mark.parametrize("points", [0, 4, -1])
def test_a_result_is_one_two_or_three_points(points: int) -> None:
    with pytest.raises(InvalidResultError, match="1, 2 or 3 points"):
        result_vector(points)
