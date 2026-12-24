"""Expectiminimax: the value of each play, looking ahead over the rolls to come.

Backgammon alternates two kinds of node: a side **chooses** one of the plays its roll
allows, and the dice **draw** the next roll. Expectiminimax values the first by the
best of its plays and the second by the average over the rolls, weighted by their
chances (:mod:`~backgammon_ai.search.rolls`). Every value is for the side on roll,
on the evaluator's scale (:mod:`~backgammon_ai.search.evaluator`), so the value of a
play for the side that makes it is minus the value of the position it leads to, for
the opponent then on roll.

Searched ``n`` plies deep:

- **0 plies**: a play is worth what the evaluator says of the position it leads to,
  for its side, so the search at 0 plies plays the evaluator's own choice;
- **n plies**: a play is worth minus the value of its position for the opponent,
  which is the average, over the opponent's 21 rolls, of its best reply searched
  ``n - 1`` plies deep.

Three rules complete the search:

- **finished games** score their exact cubeless result, +1, +2 or +3 for the side
  that bears off its last checker, at every depth: the evaluator never sees them;
- **the top-k filter**: at a node searched one ply or more, only the ``top_k`` plays
  with the best 0-ply values are searched; the others are left out, since a value
  searched deeper cannot be compared with a 0-ply one;
- **ties** among plays go to the lowest play id, the first in ``legal_plays()``
  order, and the filter keeps, of equal 0-ply values, the lowest ids.

:class:`Expectiminimax` is the reference search, written to be plainly right rather
than fast: one recursion between its :meth:`~Expectiminimax.play_values` and its
:meth:`~Expectiminimax.position_value`, the engine's move generator at every node, and
one evaluator call per node, for the positions its plays lead to. A faster search is
checked against it.

Positions carry no colour, so the boards built for the move generator put the side
on roll on White: the rules are the same for both colours.
"""

from collections.abc import Sequence
from typing import Final

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.search.rolls import ORDERED_ROLLS, ROLLS
from backgammon_engine import (
    BAR,
    OFF,
    POINTS,
    STANDARD,
    Board,
    Play,
    Side,
    Variant,
    WinLevel,
    legal_plays,
)

__all__ = ["DEFAULT_TOP_K", "Expectiminimax", "check_settings", "child", "points_won"]

DEFAULT_TOP_K: Final = 8
"""How many plays a search keeps at each node searched deeper, unless told."""

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""

_WINNERS_HOME: Final = POINTS[18:]
"""The winner's home board, in the loser's numbering: its points 19 to 24."""

_ON_ROLL: Final = Side.WHITE
"""The colour of the side on roll on the boards the search builds."""


def check_settings(plies: int, top_k: int) -> None:
    """Refuse a depth or a filter the search cannot work with.

    :param plies: How many plies to look ahead: a whole number, 0 or more.
    :param top_k: How many plays the filter keeps: a whole number, 1 or more.
    :raises InvalidConfigurationError: If either is out of range or not an ``int``;
        ``True`` and ``False`` are refused too.
    """
    _check_plies(plies)
    _check_top_k(top_k)


def _check_plies(plies: int) -> None:
    """Refuse ``plies`` unless it is a whole number, 0 or more."""
    if type(plies) is not int or plies < 0:
        msg = (
            "plies: the search looks a whole number of plies ahead, 0 or more, not "
            f"{plies!r}"
        )
        raise InvalidConfigurationError(msg)


def _check_top_k(top_k: int) -> None:
    """Refuse ``top_k`` unless it is a whole number, 1 or more."""
    if type(top_k) is not int or top_k < 1:
        msg = (
            f"top_k: the filter keeps a whole number of plays, 1 or more, not {top_k!r}"
        )
        raise InvalidConfigurationError(msg)


def child(position: Position, play: Play) -> Position:
    """Return the position after the side on roll plays ``play``.

    A checker leaves ``from_point`` for ``to_point`` (0 is the tray), and a hit
    sends the opposing checker on that point to its bar. The play comes from the
    engine's move generator, so nothing is checked again. The result is seen by the
    next side on roll: the counts swap places.

    :param position: The position before the play.
    :param play: A legal play of the side on roll.
    :return: The position after it, the opponent on roll.

    >>> from backgammon_engine import CheckerMove, Point, STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> moves = (CheckerMove(from_point=Point(24), to_point=Point(18), die=6),)
    >>> after = child(start, Play(moves))
    >>> after.on_roll == STANDARD.start_layout, after.opponent[18]
    (True, 1)
    """
    mover = list(position.on_roll)
    other = list(position.opponent)
    for move in play.moves:
        mover[move.from_point] -= 1
        mover[move.to_point] += 1
        if move.hit:
            other[_OPPOSITE_SUM - move.to_point] -= 1
            other[BAR] += 1
    return Position(on_roll=tuple(other), opponent=tuple(mover))


def points_won(position: Position) -> int:
    """Return the points the side that has just played has won, if it has.

    The side that has just played, ``position.opponent``, has won when it has borne
    off its last checker. It wins by the engine's levels
    (:func:`~backgammon_engine.win_level`): a single game if the loser has borne off
    a checker, a backgammon if it has not and still has one on its bar or in the
    winner's home board, and a gammon otherwise.

    :param position: A position, the loser on roll if the game is over.
    :return: 1, 2 or 3 for a single game, a gammon or a backgammon; 0 while the game
        goes on.

    >>> from backgammon_engine import STANDARD, counts_from
    >>> points_won(Position(STANDARD.start_layout, STANDARD.start_layout))
    0
    >>> points_won(Position(counts_from({6: 15}), counts_from({0: 15})))  # a gammon
    2
    """
    winner = position.opponent
    if winner[OFF] < sum(winner):
        return 0
    loser = position.on_roll
    if loser[OFF]:
        level = WinLevel.SINGLE
    elif loser[BAR] or any(loser[point] for point in _WINNERS_HOME):
        level = WinLevel.BACKGAMMON
    else:
        level = WinLevel.GAMMON
    return level.multiplier


class Expectiminimax:
    """The reference search: expectiminimax over the 21 rolls, with a top-k filter.

    It values plays (:meth:`play_values`) and positions (:meth:`position_value`) to
    any depth, which each call names. It holds only its settings, so one search
    serves any number of calls, and the same call always gives the same values.

    :param evaluator: Values the positions the search stops at.
    :param top_k: How many plays to search at a node searched 1 ply or more, chosen by
        their 0-ply values.
    :param variant: The variant of the game, whose boards the move generator needs.
    :raises InvalidConfigurationError: If ``top_k`` is not a whole number at least 1.

    >>> from backgammon_engine import Dice, Side, legal_plays, starting_board
    >>> from backgammon_ai.evaluators import HeuristicEvaluator
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(3, 1))
    >>> search = Expectiminimax(HeuristicEvaluator(), top_k=8)
    >>> values = search.play_values(start, plays, plies=1)
    >>> sum(value is not None for value in values), len(values)
    (8, 16)
    """

    __slots__ = ("evaluator", "top_k", "variant")

    def __init__(
        self,
        evaluator: Evaluator,
        *,
        top_k: int = DEFAULT_TOP_K,
        variant: Variant = STANDARD,
    ) -> None:
        """Check the filter and keep the settings."""
        _check_top_k(top_k)
        self.evaluator = evaluator
        self.top_k = top_k
        self.variant = variant

    def play_values(
        self, position: Position, plays: Sequence[Play], *, plies: int
    ) -> tuple[float | None, ...]:
        """Return the value of each play for the side on roll, searched ``plies`` deep.

        A play that bears off the side's last checker is worth its exact result. At
        0 plies every other play is worth minus the evaluator's value of the
        position it leads to. Deeper, only the ``top_k`` plays with the best 0-ply
        values are searched, each worth minus :meth:`position_value` of its
        position, searched ``plies`` deep; the others are left out.

        :param position: The position, the side to play on roll.
        :param plays: The legal plays of its roll, in ``legal_plays()`` order: a
            play's id is its index.
        :param plies: How many plies to look ahead past each play: 0 or more.
        :return: One value per play, in order: ``None`` for a play the filter left
            out.
        :raises InvalidConfigurationError: If ``plies`` is not a whole number at
            least 0.
        """
        _check_plies(plies)
        return self._play_values(position, plays, plies)

    def position_value(self, position: Position, *, plies: int) -> float:
        """Return the value of ``position`` for its side on roll, ``plies`` deep.

        A finished game is worth minus the points the other side has won. At 0
        plies a position is worth the evaluator's value; deeper, the average over
        the 21 rolls, each weighted by its chance, of the best of the roll's plays,
        valued by :meth:`play_values` at ``plies - 1``.

        :param position: The position, the side to value on roll.
        :param plies: How many plies to look ahead: 0 or more.
        :return: The value, on the evaluator's scale.
        :raises InvalidConfigurationError: If ``plies`` is not a whole number at
            least 0.
        """
        _check_plies(plies)
        return self._position_value(position, plies)

    def _play_values(
        self, position: Position, plays: Sequence[Play], plies: int
    ) -> tuple[float | None, ...]:
        """Return the value of each play, as :meth:`play_values` describes."""
        children = [child(position, play) for play in plays]
        zero = self._zero_ply_values(children)
        if plies == 0:
            return tuple(zero)
        ranked = sorted(
            range(len(plays)), key=lambda play_id: (-zero[play_id], play_id)
        )
        values: list[float | None] = [None] * len(plays)
        for play_id in ranked[: self.top_k]:
            values[play_id] = -self._position_value(children[play_id], plies)
        return tuple(values)

    def _position_value(self, position: Position, plies: int) -> float:
        """Return the value of a position, as :meth:`position_value` describes."""
        points = points_won(position)
        if points:
            return float(-points)
        if plies == 0:
            return self.evaluator.evaluate([position])[0]
        board = Board(
            white=position.on_roll, black=position.opponent, variant=self.variant
        )
        total = 0.0
        for roll in ROLLS:
            plays = legal_plays(board, _ON_ROLL, roll.dice)
            values = self._play_values(position, plays, plies - 1)
            total += roll.ways * max(value for value in values if value is not None)
        return total / ORDERED_ROLLS

    def _zero_ply_values(self, children: Sequence[Position]) -> list[float]:
        """Return each child's 0-ply value for the side that played into it.

        A finished child is worth the points won; the others are evaluated in one
        call, and each is worth minus its value for the opponent on roll.
        """
        values = [float(points_won(after)) for after in children]
        unfinished = [index for index, value in enumerate(values) if not value]
        if unfinished:
            evaluated = self.evaluator.evaluate([children[i] for i in unfinished])
            for index, value in zip(unfinished, evaluated, strict=True):
                values[index] = -value
        return values
