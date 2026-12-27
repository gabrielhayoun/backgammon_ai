"""Greedy self-play: one network plays both sides, and the game is kept for the learner.

A game starts from the standard position. Each side, on roll, takes the play whose
resulting position its network values best, at 0 plies: the legal plays come from the
engine's fast generator, every position they lead to is encoded and valued in one batch,
and the play with the best value for the mover is played (spec BG-54, Q004; ADR-013
decision 6). A play that bears off the last checker is worth its exact points, as in the
search; the lowest play id wins a tie, as in
:class:`~backgammon_ai.search.SearchPolicy`.
The values are the evaluator's: the network's clamped outputs, as an equity.

:func:`play_game` returns the game as a :class:`Trajectory`: the inputs of the position
before each move, which is all the learner needs. The dice come from a seeded source,
one
for each game, so a game depends only on its weights and its index
(:func:`game_dice`).
"""

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np

from backgammon_ai.arena import dice_roller
from backgammon_ai.search import Position, child, points_won
from backgammon_ai.td import (
    ENCODING_ID,
    FloatArray,
    InvalidNetworkError,
    TDNetwork,
    clamp_outputs,
    equities,
    get_encoding,
)
from backgammon_engine import STANDARD, Board, Dice, Side, legal_plays
from backgammon_training.errors import UnfinishedGameError

__all__ = ["MOST_PLIES", "Trajectory", "game_dice", "play_game"]

MOST_PLIES: Final = 10_000
"""The most moves a game may take: greedy games take tens to a few hundred."""

_START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)
"""Where every game starts: both sides in the standard start layout."""


@dataclass(frozen=True, slots=True, eq=False)
class Trajectory:
    """A finished game, as the learner replays it.

    :param inputs: The network's inputs for the position before each move, ``x_0`` to
        ``x_{T-1}``: shape ``(T, I)``, with ``I`` 196 for Tesauro's encoding and 229 for
        the expert one, each row for the side on roll. The sides alternate, from the one
        that opened the game.
    :param points: What the last mover won: 1, 2 or 3. The last mover is the winner.
    """

    inputs: FloatArray
    points: int

    @property
    def moves(self) -> int:
        """How many moves the game took."""
        return int(self.inputs.shape[0])


def game_dice(seed: int, game: int) -> Callable[[], Dice]:
    """Return the dice of one game: a seeded source of its own.

    :param seed: The run's seed.
    :param game: The game's index in the run, from 0.
    :return: A function that draws two dice each time it is called. The same seed and
        index always give the same rolls, whatever the games around them.

    >>> game_dice(1, 0)() == game_dice(1, 0)()
    True
    """
    source = random.Random(f"{seed}/train/{game}")  # noqa: S311 - reproducible dice
    return dice_roller(source)


def play_game(
    network: TDNetwork,
    roll: Callable[[], Dice],
    *,
    most_plies: int = MOST_PLIES,
    encoding: str = ENCODING_ID,
) -> Trajectory:
    """Play one game of ``network`` against itself, greedily at 0 plies.

    The opening roll is drawn again after a double, as the rules ask.

    :param network: The network that values the positions, for both sides.
    :param roll: Draws the dice of every roll.
    :param most_plies: How many moves the game may take.
    :param encoding: The name of the encoding the network reads.
    :return: The game.
    :raises UnfinishedGameError: If the game has not ended after ``most_plies`` moves.
    :raises ~backgammon_ai.td.InvalidNetworkError: If the encoding makes another number
        of inputs than the network reads.
    """
    chosen = get_encoding(encoding)
    if network.inputs != chosen.inputs:
        msg = (
            f"encoding {encoding!r} makes {chosen.inputs} inputs, but the network "
            f"reads {network.inputs}"
        )
        raise InvalidNetworkError(msg)
    encode_batch = chosen.encode_batch
    position = _START
    rows = [encode_batch([position])[0]]
    dice = roll()
    while dice.is_double:
        dice = roll()
    for _ in range(most_plies):
        board = Board(white=position.on_roll, black=position.opponent)
        plays = legal_plays(board, Side.WHITE, dice)
        children = [child(position, play) for play in plays]
        won = [points_won(after) for after in children]
        inputs = encode_batch(children)
        best = _best(network, inputs, won) if len(children) > 1 else 0
        if won[best]:
            return Trajectory(np.stack(rows), won[best])
        position = children[best]
        rows.append(inputs[best])
        dice = roll()
    msg = f"the game did not end within {most_plies} moves"
    raise UnfinishedGameError(msg)


def _best(network: TDNetwork, inputs: FloatArray, won: list[int]) -> int:
    """Return the index of the child whose value is best for the side that played it.

    A child where the game is won is worth its points; any other is worth minus its
    equity for the opponent, now on roll. The first of equal values wins.
    """
    values = -equities(clamp_outputs(network.forward(inputs)))
    exact = np.array(won)
    values = np.where(exact > 0, exact, values)
    return int(np.argmax(values))
