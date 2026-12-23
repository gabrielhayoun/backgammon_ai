"""Helpers that build positions and write moves as text, for the move-generation tests.

The tests import this module as ``builders``: the root ``pyproject.toml`` puts the
engine's tests folder on pytest's ``pythonpath``.
"""

from collections.abc import Iterable, Mapping

from backgammon_engine.board import Board
from backgammon_engine.dice import DieFace
from backgammon_engine.play import CheckerMove
from backgammon_engine.points import BAR, OFF, Point, counts_from, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant


def position(
    mine: Mapping[int, int],
    theirs: Mapping[int, int] | None = None,
    *,
    side: Side = Side.WHITE,
    their_bar: int = 0,
    variant: Variant = STANDARD,
) -> Board:
    """Build a board from the point of view of the side to move.

    Every checker that is not placed is borne off, on both sides, so a test lists
    only the checkers that matter.

    :param mine: The mover's checkers, by slot in its own numbering (25 is its bar).
    :param theirs: The opponent's checkers, by the mover's point numbers: ``{7: 2}``
        puts two opposing checkers on the mover's 7-point.
    :param side: The side to move.
    :param their_bar: How many opposing checkers are on the opponent's bar.
    :param variant: The variant; standard backgammon by default.
    :return: The board, validated.
    """
    total = variant.checkers_per_side
    own = dict(mine)
    own[OFF] = own.get(OFF, 0) + total - sum(mine.values())
    other: dict[int, int] = {
        opposite(Point(point)): count for point, count in (theirs or {}).items()
    }
    other[BAR] = their_bar
    other[OFF] = total - sum(other.values())
    mover, opponent = counts_from(own), counts_from(other)
    if side is Side.WHITE:
        return Board(white=mover, black=opponent, variant=variant)
    return Board(white=opponent, black=mover, variant=variant)


def move(
    from_point: int, to_point: int, die: DieFace, *, hit: bool = False
) -> CheckerMove:
    """Build a checker move from plain numbers (25 is the bar, 0 is off).

    :param from_point: Where the checker starts.
    :param to_point: Where it ends.
    :param die: The die it uses.
    :param hit: Whether it hits a blot.
    """
    return CheckerMove(
        from_point=Point(from_point), to_point=Point(to_point), die=die, hit=hit
    )


def notation(moves: Iterable[CheckerMove]) -> str:
    """Write checker moves as text, separated by spaces: ``13/7* 8/7``.

    The bar is ``bar`` and the tray ``off``; ``*`` marks a hit. A bear-off that uses
    a die higher than its distance shows the die: ``2/off(6)``.

    :param moves: The moves, such as a play's ``moves`` or a list of legal moves.
    :return: The text; an empty string for no move.
    """
    return " ".join(_move_notation(checker_move) for checker_move in moves)


def _move_notation(checker_move: CheckerMove) -> str:
    start = "bar" if checker_move.from_point == BAR else str(checker_move.from_point)
    end = "off" if checker_move.to_point == OFF else str(checker_move.to_point)
    hit = "*" if checker_move.hit else ""
    distance = checker_move.from_point - checker_move.to_point
    die = f"({checker_move.die})" if distance != checker_move.die else ""
    return f"{start}/{end}{hit}{die}"
