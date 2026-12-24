"""The reference move generator: slow, and written to be obviously right.

This module is the yardstick of move generation. It follows the rules of backgammon
as they are written, one small function per rule, and favours clarity over speed
(PY600). The fast generator and the legal-move graph are checked against it, and it
is checked against hand-verified golden positions.

Everything is worked out for one side, in that side's own pip numbers (see
:mod:`backgammon_engine.points`): its home board is points 1 to 6, its bar is slot 25,
and its borne-off checkers are in slot 0. The module answers three questions:

- what may one checker do with one die (:func:`legal_moves`);
- what does a move do to the board (:func:`apply_move`, :func:`apply_play`);
- which plays may a side make with a roll (:func:`reference_plays`).
"""

from dataclasses import dataclass
from typing import Final

from backgammon_engine.board import Board
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.errors import IllegalMoveError
from backgammon_engine.keys import PositionKey, position_key
from backgammon_engine.play import MAX_MOVES_PER_PLAY, CheckerMove, Play
from backgammon_engine.points import BAR, OFF, POINTS, SLOTS, Counts, Point, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import Variant

__all__ = ["apply_move", "apply_play", "legal_moves", "reference_plays"]

_POINT_MADE: Final = 2
"""Two or more checkers on a point close it to the opponent; one is a blot."""

_LAST_HOME_POINT: Final = 6
"""A side's home board is its points 1 to 6."""

_DICE_PER_ROLL: Final = 2
"""A roll that is not a double is played once per die."""


@dataclass(frozen=True, slots=True)
class _Position:
    """A position seen from the side to move.

    ``mine`` holds the side's counts and ``theirs`` its opponent's, each in its own
    numbering, as :class:`~backgammon_engine.board.Board` stores them.
    """

    mine: Counts
    theirs: Counts


def _position(board: Board, side: Side) -> _Position:
    """Return ``board`` seen from ``side``."""
    return _Position(mine=board.counts(side), theirs=board.counts(side.opponent))


def _board(position: _Position, side: Side, variant: Variant) -> Board:
    """Return the board of ``position``, where ``side`` is the side to move.

    Building the board checks its invariants, so a checker lost or duplicated by a
    bug would raise here.
    """
    if side is Side.WHITE:
        return Board(white=position.mine, black=position.theirs, variant=variant)
    return Board(white=position.theirs, black=position.mine, variant=variant)


# --------------------------------------------------------------- one checker move


def legal_moves(board: Board, side: Side, die: DieFace) -> tuple[CheckerMove, ...]:
    """Return every checker move ``side`` may make with one die.

    The rest of the roll is ignored: whether a move fits into a legal play is the
    question :func:`reference_plays` answers. The rules applied are:

    - a side with a checker on the bar may only enter it, on the opponent's home
      board, at point ``25 - die``;
    - no checker lands on a point that holds two or more opposing checkers, and a
      checker that lands on a single opposing checker hits it;
    - a checker bears off only when every checker of the side is in its home board,
      with the exact die, or with a higher die from the highest occupied point.

    :param board: The position.
    :param side: The side that moves.
    :param die: The die to play.
    :return: The legal moves, from the highest starting point down.

    >>> from backgammon_engine.board import starting_board
    >>> moves = legal_moves(starting_board(), Side.WHITE, 6)
    >>> [(move.from_point, move.to_point) for move in moves]
    [(24, 18), (13, 7), (8, 2)]
    """
    return tuple(_moves(_position(board, side), die))


def _moves(position: _Position, die: DieFace) -> list[CheckerMove]:
    """Return every checker move the side to move may make with ``die``."""
    mine = position.mine
    if mine[BAR] > 0:
        sources = [BAR]  # a checker on the bar enters before any other checker moves
    else:
        sources = [point for point in reversed(POINTS) if mine[point] > 0]
    moves: list[CheckerMove] = []
    for source in sources:
        target = source - die
        if target > OFF:
            opposing = position.theirs[opposite(Point(target))]
            if opposing < _POINT_MADE:
                moves.append(
                    CheckerMove(
                        from_point=source,
                        to_point=Point(target),
                        die=die,
                        hit=opposing == 1,
                    )
                )
        elif _may_bear_off(mine, source, die):
            moves.append(CheckerMove(from_point=source, to_point=OFF, die=die))
    return moves


def _may_bear_off(mine: Counts, source: Point, die: DieFace) -> bool:
    """Tell whether the checker on ``source`` may bear off with ``die``.

    The die reaches the tray or beyond. Bearing off needs every checker in the home
    board, those on the bar included, then either the exact die, or a higher die
    used on the highest occupied point.
    """
    if any(mine[slot] > 0 for slot in range(_LAST_HOME_POINT + 1, SLOTS)):
        return False
    exact = die == source
    from_highest_point = source == max(point for point in POINTS if mine[point] > 0)
    return exact or from_highest_point


# --------------------------------------------------------------- applying moves


def _after(position: _Position, move: CheckerMove) -> _Position:
    """Return the position once the side to move has played ``move``.

    The checker leaves ``from_point`` for ``to_point`` (slot 0 when it bears off); a
    hit sends the opposing checker on that point to its own bar.
    """
    mine = list(position.mine)
    theirs = list(position.theirs)
    mine[move.from_point] -= 1
    mine[move.to_point] += 1
    if move.hit:
        theirs[opposite(move.to_point)] -= 1
        theirs[BAR] += 1
    return _Position(mine=tuple(mine), theirs=tuple(theirs))


def apply_move(board: Board, side: Side, move: CheckerMove) -> Board:
    """Return the board after ``side`` plays one checker move.

    The move must be one of :func:`legal_moves` for its die, its ``hit`` flag
    included. A hit sends the opposing checker to its bar.

    :param board: The position before the move.
    :param side: The side that moves.
    :param move: The checker move, in ``side``'s numbering.
    :return: The position after the move.
    :raises IllegalMoveError: If the rules do not allow the move in this position;
        the message lists the moves they allow with the same die.

    >>> from backgammon_engine.board import starting_board
    >>> move = CheckerMove(from_point=Point(13), to_point=Point(7), die=6)
    >>> apply_move(starting_board(), Side.WHITE, move).counts(Side.WHITE)[7]
    1
    """
    allowed = legal_moves(board, side, move.die)
    if move not in allowed:
        listed = ", ".join(_describe(legal) for legal in allowed) or "nothing"
        msg = (
            f"{side.name.title()} cannot play {_describe(move)} with a {move.die} "
            f"here; with a {move.die} it may play: {listed}"
        )
        raise IllegalMoveError(msg)
    return _board(_after(_position(board, side), move), side, board.variant)


def apply_play(board: Board, side: Side, play: Play) -> Board:
    """Return the board after ``side`` plays the moves of ``play``, in order.

    Each move goes through :func:`apply_move`. Whether the play suits a given roll
    (the number of dice, the higher die) is :func:`reference_plays`'s question.

    :param board: The position before the play.
    :param side: The side that plays.
    :param play: The play; the empty play leaves the board as it is.
    :return: The position after the play.
    :raises IllegalMoveError: If one of the moves is not legal where it is played.

    >>> from backgammon_engine.board import starting_board
    >>> opening = Play(
    ...     (
    ...         CheckerMove(from_point=Point(8), to_point=Point(5), die=3),
    ...         CheckerMove(from_point=Point(6), to_point=Point(5), die=1),
    ...     )
    ... )
    >>> apply_play(starting_board(), Side.WHITE, opening).counts(Side.WHITE)[5]
    2
    """
    for move in play.moves:
        board = apply_move(board, side, move)
    return board


def _describe(move: CheckerMove) -> str:
    """Write a move for an error message: ``13/7``, ``bar/22*``, ``6/off``."""
    start = "bar" if move.from_point == BAR else str(move.from_point)
    end = "off" if move.to_point == OFF else str(move.to_point)
    return f"{start}/{end}{'*' if move.hit else ''}"


# --------------------------------------------------------------- whole plays


@dataclass(frozen=True, slots=True)
class _Branch:
    """One way to play a roll: the moves played, and the position they lead to."""

    moves: tuple[CheckerMove, ...]
    position: _Position


def reference_plays(board: Board, side: Side, dice: Dice) -> tuple[Play, ...]:
    """Return every legal play of ``side`` for a roll, one per final position.

    The generator tries every order of the dice (both orders of a non-double, four
    times the same number for a double) and plays them one at a time, in every way
    :func:`legal_moves` allows. A branch ends when the dice run out, or when the next
    die cannot be played. Then the rules of the whole roll apply:

    - only the branches that use the most dice are legal; one that bears off the
      side's last checker counts as using every die;
    - when only one die of a non-double can be used, only the branches that use the
      higher die are legal, if there are any.

    Branches that end in the same position, compared by
    :func:`~backgammon_engine.keys.position_key`, are one play. Its moves are the
    greatest sequence that reaches that position, comparing moves by their starting
    point, then by their die: the checker furthest from home moves first, and the
    higher die comes before the lower. The plays are sorted the same way, greatest
    first.

    Two partial branches that reach the same position with the same dice still to
    play can continue in exactly the same ways, so the search keeps only the greater
    of the two. That saves time and changes nothing else.

    :param board: The position.
    :param side: The side to move.
    :param dice: The roll; the order of the two dice does not matter.
    :return: The legal plays. A roll that allows no move gives one play, the empty
        play.

    >>> from backgammon_engine.board import starting_board
    >>> plays = reference_plays(starting_board(), Side.WHITE, Dice(6, 1))
    >>> len(plays)
    10
    >>> [(move.from_point, move.to_point) for move in plays[0].moves]
    [(24, 18), (24, 23)]
    """
    start = _position(board, side)
    branches = [
        branch for order in _die_orders(dice) for branch in _branches(start, order)
    ]
    return _canonical_plays(_dice_rules(branches, dice), side, board.variant)


def _dice_count(dice: Dice) -> int:
    """Return how many dice a roll gives to play: four for a double, otherwise two."""
    return MAX_MOVES_PER_PLAY if dice.is_double else _DICE_PER_ROLL


def _die_orders(dice: Dice) -> tuple[tuple[DieFace, ...], ...]:
    """Return the orders in which the dice of a roll may be played."""
    if dice.is_double:
        return ((dice.first,) * _dice_count(dice),)
    return ((dice.first, dice.second), (dice.second, dice.first))


def _branches(start: _Position, order: tuple[DieFace, ...]) -> list[_Branch]:
    """Return every way to play the dice of ``order``, one die after the other.

    A branch ends when the dice run out or when the next die has no legal move. The
    search goes one die at a time, so the partial branches of one step have the same
    dice left to play; those that reach the same position can continue in exactly
    the same ways, and only the greater sequence of moves is kept.
    """
    finished: list[_Branch] = []
    layer: dict[_Position, tuple[CheckerMove, ...]] = {start: ()}
    for die in order:
        next_layer: dict[_Position, tuple[CheckerMove, ...]] = {}
        for position, moves in layer.items():
            options = _moves(position, die)
            if not options:
                finished.append(_Branch(moves=moves, position=position))
            for move in options:
                after = _after(position, move)
                longer = (*moves, move)
                kept = next_layer.get(after)
                if kept is None or _rank(longer) > _rank(kept):
                    next_layer[after] = longer
        layer = next_layer
    finished.extend(
        _Branch(moves=moves, position=position) for position, moves in layer.items()
    )
    return finished


def _dice_rules(branches: list[_Branch], dice: Dice) -> list[_Branch]:
    """Keep the branches that use the dice as the rules require.

    First the branches that use the most dice; then, when that is a single die of a
    non-double, those that use the higher die, if there are any.
    """
    most = max(_dice_used(branch, dice) for branch in branches)
    legal = [branch for branch in branches if _dice_used(branch, dice) == most]
    if dice.is_double or most != 1:
        return legal
    higher = max(dice.first, dice.second)
    with_higher = [branch for branch in legal if branch.moves[0].die == higher]
    return with_higher or legal


def _dice_used(branch: _Branch, dice: Dice) -> int:
    """Return how many dice a branch uses.

    A branch that bears off the side's last checker ends the game, and counts as
    using every die of the roll.
    """
    mine = branch.position.mine
    if mine[OFF] == sum(mine):
        return _dice_count(dice)
    return len(branch.moves)


def _canonical_plays(
    branches: list[_Branch], side: Side, variant: Variant
) -> tuple[Play, ...]:
    """Merge the branches that end in the same position, and return their plays.

    Each position keeps the greatest sequence of moves that reaches it, and the
    plays come greatest first.
    """
    greatest: dict[PositionKey, tuple[CheckerMove, ...]] = {}
    for branch in branches:
        key = position_key(_board(branch.position, side, variant), side)
        kept = greatest.get(key)
        if kept is None or _rank(branch.moves) > _rank(kept):
            greatest[key] = branch.moves
    ordered = sorted(greatest.values(), key=_rank, reverse=True)
    return tuple(Play(moves) for moves in ordered)


def _rank(moves: tuple[CheckerMove, ...]) -> tuple[tuple[int, int], ...]:
    """Return what orders move sequences: each move's starting point, then its die."""
    return tuple((move.from_point, move.die) for move in moves)
