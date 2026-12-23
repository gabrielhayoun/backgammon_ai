"""Checker moves and plays: one checker moved by one die, and the moves of a turn.

Both are written in the mover's own pip numbers (see :mod:`backgammon_engine.points`).
They refuse only what no board allows. Whether a play is legal in a given position
(entering from the bar first, using as many dice as possible, the bear-off rules) is
decided by move generation.
"""

from dataclasses import dataclass
from typing import Final

from backgammon_engine.dice import DieFace
from backgammon_engine.errors import InvalidMoveError
from backgammon_engine.points import BAR, OFF, Point

__all__ = ["MAX_MOVES_PER_PLAY", "CheckerMove", "Play"]

MAX_MOVES_PER_PLAY: Final = 4
"""The most checker moves a turn can have: a double played in full."""

_MOVES_PER_ORDINARY_ROLL: Final = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckerMove:
    """One checker moved by one die, in the mover's own pip numbers.

    A checker moves from a point or the bar (25) to a lower point, or off the board
    (0). The distance equals the die, except when bearing off, where a higher die may
    be used. ``hit`` records whether the move sends an opponent's blot to the bar.
    These are the fields of an edge of the legal-move graph (ADR-003).

    :param from_point: Where the checker starts: a point (1 to 24) or the bar (25).
    :param to_point: Where it ends: a point (1 to 24) or off the board (0).
    :param die: The die the move uses.
    :param hit: Whether the move hits an opponent's blot.
    :raises InvalidMoveError: If no board allows the move.

    >>> CheckerMove(from_point=Point(13), to_point=Point(7), die=6)
    CheckerMove(from_point=13, to_point=7, die=6, hit=False)
    >>> CheckerMove(from_point=Point(3), to_point=OFF, die=5).to_point
    0
    """

    from_point: Point
    to_point: Point
    die: DieFace
    hit: bool = False

    def __post_init__(self) -> None:
        """Refuse a move that no board allows."""
        if not OFF < self.from_point <= BAR:
            msg = (
                "a checker moves from a point (1 to 24) or the bar (25), "
                f"not from {self.from_point}"
            )
            raise InvalidMoveError(msg)
        if not OFF <= self.to_point < BAR:
            msg = (
                "a checker moves to a point (1 to 24) or off the board (0), "
                f"not to {self.to_point}"
            )
            raise InvalidMoveError(msg)
        if self.to_point >= self.from_point:
            msg = (
                "a checker only moves forward, toward its own 0, so it cannot go "
                f"from {self.from_point} to {self.to_point}"
            )
            raise InvalidMoveError(msg)
        distance = self.from_point - self.to_point
        if self.to_point == OFF:
            if distance > self.die:
                msg = (
                    f"bearing off from point {self.from_point} needs a die of at "
                    f"least {self.from_point}, not {self.die}"
                )
                raise InvalidMoveError(msg)
            if self.hit:
                msg = "bearing off cannot hit: no checker stands off the board"
                raise InvalidMoveError(msg)
        elif distance != self.die:
            msg = (
                f"moving from {self.from_point} to {self.to_point} covers {distance} "
                f"pips, not the die's {self.die}"
            )
            raise InvalidMoveError(msg)


@dataclass(frozen=True, slots=True)
class Play:
    """The checker moves of one turn, in the order they are played.

    A roll that allows no move gives the empty play. Otherwise a play has one or two
    moves, or up to four when every move uses the same number (a double).

    :param moves: The checker moves, in order.
    :raises InvalidMoveError: If there are more than four moves, or more than two
        that use different numbers.

    >>> opening = Play(
    ...     (
    ...         CheckerMove(from_point=Point(8), to_point=Point(5), die=3),
    ...         CheckerMove(from_point=Point(6), to_point=Point(5), die=1),
    ...     )
    ... )
    >>> len(opening.moves)
    2
    >>> Play().moves
    ()
    """

    moves: tuple[CheckerMove, ...] = ()

    def __post_init__(self) -> None:
        """Refuse more than four moves, or more than two that mix numbers."""
        if len(self.moves) > MAX_MOVES_PER_PLAY:
            msg = (
                f"a play has at most {MAX_MOVES_PER_PLAY} checker moves, "
                f"not {len(self.moves)}"
            )
            raise InvalidMoveError(msg)
        numbers = sorted({move.die for move in self.moves})
        if len(self.moves) > _MOVES_PER_ORDINARY_ROLL and len(numbers) > 1:
            msg = (
                "only a double gives more than two moves, and they all use the same "
                f"number; this play uses {numbers}"
            )
            raise InvalidMoveError(msg)
