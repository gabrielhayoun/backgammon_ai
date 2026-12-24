"""The fast search: the reference's values, sooner, and an answer within a budget.

:class:`FastExpectiminimax` has the reference search's API
(:class:`~backgammon_ai.search.expectiminimax.Expectiminimax`) and gives its values:
the same expectiminimax over the 21 rolls, the same top-k filter, the same exact
scores for finished games and the same ties. It differs in how it does the work
(spec BG-48):

- **batches**: the reference asks the evaluator once per decision node, for one
  roll's plays; the fast search asks once per chance node, for every play of all 21
  rolls at once: one call for the root, then one per position searched. A
  vectorised evaluator, such as the M4 network, values a batch of hundreds about as
  fast as a batch of a few (Q001);
- **a transposition table** (:mod:`~backgammon_ai.search.table`): each position is
  valued once per decision and depth, however many paths lead to it; a batch never
  holds the same position twice (Q002);
- **a time budget** (:meth:`FastExpectiminimax.deepen`): the search deepens one ply
  at a time, from 0, and when the budget runs out it answers with the deepest
  search it completed. The clock is injected, and read at the start and at each
  chance node it searches (Q005).

The values are the reference's to the last bit when the evaluator values a position
the same in any batch, as the evaluators here do; differential tests check them on
drawn positions (Q004).
"""

import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.search.expectiminimax import (
    DEFAULT_TOP_K,
    check_settings,
    child,
    points_won,
)
from backgammon_ai.search.rolls import ORDERED_ROLLS, ROLLS
from backgammon_ai.search.table import TranspositionTable, table_key
from backgammon_engine import STANDARD, Board, Play, Side, Variant, legal_plays

__all__ = [
    "MAX_PLIES",
    "Clock",
    "Deepening",
    "FastExpectiminimax",
    "check_budget",
    "check_depth",
]

type Clock = Callable[[], float]
"""A clock: each call returns the time in seconds, from any fixed origin, never going
back. :func:`time.perf_counter` unless told."""

MAX_PLIES: Final = 255
"""The deepest the fast search looks: the plies left are one byte of a table key."""

_MAX_CHECKERS: Final = 255
"""The most checkers a side may have: each count is one byte of a table key."""

_ON_ROLL: Final = Side.WHITE
"""The colour of the side on roll on the boards the search builds."""


def check_depth(plies: int) -> None:
    """Refuse a depth the fast search cannot reach.

    :param plies: How many plies to look ahead: a whole number from 0 to 255.
    :raises InvalidConfigurationError: If it is out of range or not an ``int``.
    """
    check_settings(plies, DEFAULT_TOP_K)
    if plies > MAX_PLIES:
        msg = (
            f"plies: the fast search looks at most {MAX_PLIES} plies ahead, not {plies}"
        )
        raise InvalidConfigurationError(msg)


def check_budget(budget: float) -> None:
    """Refuse a time budget that is not a positive, finite number of seconds.

    :param budget: The seconds a decision may take.
    :raises InvalidConfigurationError: If it is not such a number; ``True`` and
        ``False`` are refused too.
    """
    if type(budget) not in {int, float} or not math.isfinite(budget) or not budget > 0:
        msg = f"budget: a positive, finite number of seconds, not {budget!r}"
        raise InvalidConfigurationError(msg)


@dataclass(frozen=True, slots=True)
class Deepening:
    """What a search within a time budget found: the deepest search it completed.

    :param plies: The depth of that search, at most the one asked for.
    :param values: Its value of each play, as
        :meth:`FastExpectiminimax.play_values` gives them at that depth.
    """

    plies: int
    values: tuple[float | None, ...]


class _OutOfTimeError(Exception):
    """The budget ran out: the search in progress is abandoned."""


class FastExpectiminimax:
    """The reference search's values, with batches, a table, and a time budget.

    It holds only its settings: each call gets a new transposition table unless it is
    given one, so the same call always gives the same values.

    :param evaluator: Values the positions the search stops at.
    :param top_k: How many plays to search at a node searched 1 ply or more, chosen by
        their 0-ply values.
    :param variant: The variant of the game: at most 255 checkers a side.
    :param clock: The clock a time budget is read on.
    :raises InvalidConfigurationError: If ``top_k`` is not a whole number at least 1,
        or the variant has more than 255 checkers a side.

    >>> from backgammon_engine import Dice, legal_plays, starting_board
    >>> from backgammon_ai.evaluators import HeuristicEvaluator
    >>> from backgammon_ai.search import Expectiminimax
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(3, 1))
    >>> fast = FastExpectiminimax(HeuristicEvaluator()).play_values(
    ...     start, plays, plies=1
    ... )
    >>> fast == Expectiminimax(HeuristicEvaluator()).play_values(start, plays, plies=1)
    True
    """

    __slots__ = ("clock", "evaluator", "top_k", "variant")

    def __init__(
        self,
        evaluator: Evaluator,
        *,
        top_k: int = DEFAULT_TOP_K,
        variant: Variant = STANDARD,
        clock: Clock = time.perf_counter,
    ) -> None:
        """Check the settings and keep them."""
        check_settings(0, top_k)
        if variant.checkers_per_side > _MAX_CHECKERS:
            msg = (
                f"variant: the fast search keys its table with one byte per count, so "
                f"a side has at most {_MAX_CHECKERS} checkers, not "
                f"{variant.checkers_per_side} checkers"
            )
            raise InvalidConfigurationError(msg)
        self.evaluator = evaluator
        self.top_k = top_k
        self.variant = variant
        self.clock = clock

    def play_values(
        self,
        position: Position,
        plays: Sequence[Play],
        *,
        plies: int,
        table: TranspositionTable | None = None,
    ) -> tuple[float | None, ...]:
        """Return the value of each play for the side on roll, searched ``plies`` deep.

        The values are the reference's
        (:meth:`~backgammon_ai.search.expectiminimax.Expectiminimax.play_values`).

        :param position: The position, the side to play on roll.
        :param plays: The legal plays of its roll, in ``legal_plays()`` order.
        :param plies: How many plies to look ahead past each play: 0 to 255.
        :param table: The table to read and fill; a new one when omitted. Give one
            only to searches with the same evaluator, filter and variant.
        :return: One value per play, in order: ``None`` for a play the filter left
            out.
        :raises InvalidConfigurationError: If ``plies`` is out of range.
        """
        check_depth(plies)
        return self._run(table).play_values(position, plays, plies)

    def position_value(
        self,
        position: Position,
        *,
        plies: int,
        table: TranspositionTable | None = None,
    ) -> float:
        """Return the value of ``position`` for its side on roll, ``plies`` deep.

        The value is the reference's
        (:meth:`~backgammon_ai.search.expectiminimax.Expectiminimax.position_value`).

        :param position: The position, the side to value on roll.
        :param plies: How many plies to look ahead: 0 to 255.
        :param table: The table to read and fill; a new one when omitted.
        :return: The value, on the evaluator's scale.
        :raises InvalidConfigurationError: If ``plies`` is out of range.
        """
        check_depth(plies)
        return self._run(table).position_value(position, plies)

    def deepen(
        self,
        position: Position,
        plays: Sequence[Play],
        *,
        plies: int,
        budget: float,
    ) -> Deepening:
        """Search 0 plies, then 1, and so on up to ``plies``, within ``budget``.

        The clock is read once at the start: the budget runs from there. The 0-ply
        search always completes, with no reading of the clock. Each deeper search
        reads the clock at every chance node it searches and is abandoned once the
        budget has run out, so the answer comes at most one chance node late. The
        searches share one table, so each reuses the values of the one before.

        :param position: The position, the side to play on roll.
        :param plays: The legal plays of its roll, in ``legal_plays()`` order.
        :param plies: The deepest search wanted: 0 to 255.
        :param budget: The seconds the search may take: a positive, finite number.
        :return: The deepest search completed, and its values.
        :raises InvalidConfigurationError: If ``plies`` or ``budget`` is out of
            range.
        """
        check_depth(plies)
        check_budget(budget)
        run = self._run(None)
        deadline = self.clock() + budget
        found = Deepening(plies=0, values=run.play_values(position, plays, 0))
        run.deadline = deadline
        for depth in range(1, plies + 1):
            try:
                values = run.play_values(position, plays, depth)
            except _OutOfTimeError:
                break
            found = Deepening(plies=depth, values=values)
        return found

    def _run(self, table: TranspositionTable | None) -> "_Run":
        """Return one call's search, on ``table`` or on a new one."""
        return _Run(self, TranspositionTable() if table is None else table)


class _Run:
    """One call's search: the settings, a table, and a deadline once one is set."""

    __slots__ = ("clock", "deadline", "evaluator", "table", "top_k", "variant")

    def __init__(self, search: FastExpectiminimax, table: TranspositionTable) -> None:
        """Take the search's settings and the table; no deadline yet."""
        self.evaluator = search.evaluator
        self.top_k = search.top_k
        self.variant = search.variant
        self.clock = search.clock
        self.table = table
        self.deadline: float | None = None

    def play_values(
        self, position: Position, plays: Sequence[Play], plies: int
    ) -> tuple[float | None, ...]:
        """Return the value of each play, as the reference does, in one batch."""
        children = [child(position, play) for play in plays]
        zero = self.zero_ply_values(children)
        if plies == 0:
            return tuple(zero)
        values: list[float | None] = [None] * len(plays)
        for play_id in self.kept(zero):
            values[play_id] = -self.position_value(children[play_id], plies)
        return tuple(values)

    def kept(self, zero: Sequence[float]) -> list[int]:
        """Return the ids the filter keeps: the ``top_k`` best 0-ply values, in order.

        Of equal values the lowest ids are kept, as the reference keeps them; the
        kept ids come back in id order, the order the reference takes their maximum.
        """
        ranked = sorted(range(len(zero)), key=lambda play_id: (-zero[play_id], play_id))
        return sorted(ranked[: self.top_k])

    def position_value(self, position: Position, plies: int) -> float:
        """Return the value of a position, as the reference does, from the table.

        A chance node not in the table reads the clock first, when there is a
        deadline, and asks the evaluator once for the plays of all 21 rolls.
        """
        points = points_won(position)
        if points:
            return float(-points)
        if plies == 0:
            return -self.zero_ply_values([position])[0]
        key = table_key(position, plies)
        found = self.table.get(key)
        if found is not None:
            return found
        if self.deadline is not None and self.clock() > self.deadline:
            raise _OutOfTimeError
        board = Board(
            white=position.on_roll, black=position.opponent, variant=self.variant
        )
        children: list[Position] = []
        ends: list[int] = []
        for roll in ROLLS:
            plays = legal_plays(board, _ON_ROLL, roll.dice)
            children.extend(child(position, play) for play in plays)
            ends.append(len(children))
        zero = self.zero_ply_values(children)
        total = 0.0
        start = 0
        for roll, end in zip(ROLLS, ends, strict=True):
            if plies == 1:
                best = max(zero[start:end])
            else:
                best = max(
                    -self.position_value(children[start + play_id], plies - 1)
                    for play_id in self.kept(zero[start:end])
                )
            total += roll.ways * best
            start = end
        value = total / ORDERED_ROLLS
        self.table.put(key, value)
        return value

    def zero_ply_values(self, children: Sequence[Position]) -> list[float]:
        """Return each child's 0-ply value for the side that played into it.

        A finished child is worth the points won. The others are found in the table
        or valued in one evaluator call, each position once, and each is worth minus
        its value for the opponent then on roll.
        """
        values = [float(points_won(after)) for after in children]
        waiting: dict[bytes, list[int]] = {}
        batch: list[Position] = []
        for index, after in enumerate(children):
            if values[index]:
                continue
            key = table_key(after, 0)
            same = waiting.get(key)
            if same is not None:
                same.append(index)
                continue
            found = self.table.get(key)
            if found is None:
                waiting[key] = [index]
                batch.append(after)
            else:
                values[index] = -found
        if batch:
            evaluated = self.evaluator.evaluate(batch)
            for (key, indices), value in zip(waiting.items(), evaluated, strict=True):
                self.table.put(key, value)
                for index in indices:
                    values[index] = -value
        return values
