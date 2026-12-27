"""Greedy self-play: legal, finished, seeded games, as the arena's bot plays them."""

from collections.abc import Callable, Iterator

import numpy as np
import pytest

from backgammon_ai.arena import PolicySeat
from backgammon_ai.arena import play_game as arena_game
from backgammon_ai.search import Position, SearchPolicy
from backgammon_ai.td import (
    EXPERT_INPUTS,
    INPUTS,
    InvalidNetworkError,
    TDEvaluator,
    encode,
    encode_expert_batch,
    random_network,
)
from backgammon_engine import STANDARD, Dice
from backgammon_training.errors import UnfinishedGameError
from backgammon_training.selfplay import Trajectory, game_dice, play_game

NETWORK = random_network(3, hidden_units=12, scale=0.5)
"""A seeded stand-in for a network that has learned something: it plays on."""


def rolls_of(dice: list[Dice]) -> Callable[[], Dice]:
    """Return a roll function that gives ``dice`` in order, then the seeded source."""
    iterator: Iterator[Dice] = iter(dice)
    rest = game_dice(99, 0)

    def roll() -> Dice:
        return next(iterator, None) or rest()

    return roll


def test_a_game_is_finished_and_won_by_its_last_mover() -> None:
    game = play_game(NETWORK, game_dice(1, 0))

    assert game.points in {1, 2, 3}
    assert game.moves >= 2
    assert game.inputs.shape == (game.moves, INPUTS)
    assert np.isfinite(game.inputs).all()


def test_the_first_position_is_the_start() -> None:
    game = play_game(NETWORK, game_dice(1, 1))

    start = Position(STANDARD.start_layout, STANDARD.start_layout)
    np.testing.assert_array_equal(game.inputs[0], encode(start))


def test_every_row_is_the_position_before_a_move_for_its_side_on_roll() -> None:
    """Each side keeps its 15 checkers: the inputs of a position count them all."""
    game = play_game(NETWORK, game_dice(2, 0))

    for row in game.inputs:
        # Per side: the 24 points' units plus bar and tray add up to 15 checkers.
        for half in (row[:98], row[98:]):
            points = half[:96].reshape(24, 4)
            checkers = (
                points[:, :3].sum()
                + 2 * points[:, 3].sum()
                + 2 * half[96]
                + 15 * half[97]
            )
            assert checkers == pytest.approx(15.0)


def test_a_game_is_reproducible_to_the_bit() -> None:
    first = play_game(NETWORK, game_dice(7, 3))
    second = play_game(NETWORK, game_dice(7, 3))

    np.testing.assert_array_equal(first.inputs, second.inputs)
    assert first.points == second.points


def test_games_differ_by_their_index_and_seed() -> None:
    games = {
        (seed, index): play_game(NETWORK, game_dice(seed, index))
        for seed in (1, 2)
        for index in (0, 1)
    }

    lengths = {key: game.moves for key, game in games.items()}
    assert len(set(lengths.values())) > 1


@pytest.mark.parametrize("game", range(8))
def test_a_game_is_the_one_the_arena_plays_with_the_same_dice(game: int) -> None:
    """The engine alone decides what is legal: the arena's loop, through the match
    decider, plays the same game with the 0-ply search bot on the same network."""
    seat = PolicySeat(SearchPolicy(TDEvaluator(NETWORK), plies=0))

    won = arena_game(seat, seat, roll=game_dice(11, game))

    assert play_game(NETWORK, game_dice(11, game)).points == won.points


def test_an_opening_double_is_rolled_again() -> None:
    skipped = play_game(NETWORK, rolls_of([Dice(3, 3), Dice(6, 2)]))
    plain = play_game(NETWORK, rolls_of([Dice(6, 2)]))

    np.testing.assert_array_equal(skipped.inputs, plain.inputs)


def test_a_game_that_does_not_end_is_refused() -> None:
    with pytest.raises(UnfinishedGameError, match="did not end within 3 moves"):
        play_game(NETWORK, game_dice(1, 0), most_plies=3)


def rolled(seed: int, game: int) -> list[Dice]:
    roll = game_dice(seed, game)
    return [roll() for _ in range(12)]


def test_the_dice_of_a_game_depend_on_its_seed_and_index_only() -> None:
    assert rolled(1, 0) == rolled(1, 0)
    assert rolled(1, 0) != rolled(1, 1)
    assert rolled(1, 0) != rolled(2, 0)


def test_a_trajectory_counts_its_moves() -> None:
    assert Trajectory(np.zeros((4, INPUTS)), points=2).moves == 4


# ----------------------------------------- the expert encoding, two layers (BG-87)


def test_a_game_on_the_expert_encoding_has_229_inputs_a_row() -> None:
    network = random_network(3, hidden_layers=(8, 4), inputs=EXPERT_INPUTS, scale=0.5)

    game = play_game(network, game_dice(1, 0), encoding="expert-v1")

    assert game.inputs.shape == (game.moves, EXPERT_INPUTS)
    np.testing.assert_array_equal(
        game.inputs[0],
        encode_expert_batch([Position(STANDARD.start_layout, STANDARD.start_layout)])[
            0
        ],
    )
    assert game.points in {1, 2, 3}
    again = play_game(network, game_dice(1, 0), encoding="expert-v1")
    np.testing.assert_array_equal(game.inputs, again.inputs)


def test_a_network_that_does_not_fit_the_encoding_cannot_play() -> None:
    with pytest.raises(InvalidNetworkError, match="makes 229 inputs"):
        play_game(NETWORK, game_dice(1, 0), encoding="expert-v1")
