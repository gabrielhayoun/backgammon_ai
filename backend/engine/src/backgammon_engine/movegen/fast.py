"""The fast move generator: a depth-first search with make and unmake.

:func:`legal_plays` returns exactly what the reference generator,
:func:`~backgammon_engine.movegen.reference.reference_plays`, returns: the same plays,
each written with the same canonical moves, in the same order. It gets there more
than ten times faster, because the AI asks for the legal plays of every position of
every game it plays and of every search it runs, and the server builds a legal-move
graph on every roll. Differential properties and the golden positions check that the two
generators agree.

The search works on one scratch copy of the position, seen from the side to move:
two lists of counts that a move changes in place (*make*) and that taking the move
back restores (*unmake*), so no board is built until the plays are returned. Three
ideas keep it short:

- **Canonical order.** A move may follow another only if it ranks no higher, ranking
  moves by their starting point, then by their die. Two moves played the other way
  round can always be swapped into this order, reaching the same position, so no
  play is lost, and a double's four moves are tried in one order instead of up to 24.
- **The first leaf wins.** Moves are tried greatest first, so the search meets the
  ends of its branches, its leaves, in decreasing order of their moves. The first
  leaf to reach a position carries the greatest sequence that reaches it, which is
  its canonical play, and the plays come out already sorted.
- **The dice rules on the way.** A leaf that uses fewer dice than the most found so
  far is dropped at once. The higher-die rule, which concerns single-die plays only,
  is applied at the end.
"""

from functools import cache
from typing import Final

from backgammon_engine.board import Board
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.play import MAX_MOVES_PER_PLAY, CheckerMove, Play
from backgammon_engine.points import BAR, OFF, POINTS, Point
from backgammon_engine.side import Side

__all__ = ["legal_plays"]

_POINT_MADE: Final = 2
"""Two or more checkers on a point close it to the opponent; one is a blot."""

_LAST_HOME_POINT: Final = 6
"""A side's home board is its points 1 to 6."""

_DICE_PER_ROLL: Final = 2
"""A roll that is not a double is played once per die."""

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""

_BAR_ONLY: Final = (BAR,)
"""Where moves start while a checker is on the bar: it enters before any other."""

_POINTS_DOWN: Final = tuple(reversed(POINTS))
"""Where moves start otherwise: the points, from 24 down to 1."""

_FIRST_BOUND: Final = (BAR + 1, 0)
"""A rank above every move's: the first move of a play may be any legal move."""


def legal_plays(board: Board, side: Side, dice: Dice) -> tuple[Play, ...]:
    """Return every legal play of ``side`` for a roll, one per final position.

    The result is exactly what
    :func:`~backgammon_engine.movegen.reference.reference_plays` returns: the same
    plays, each written with its canonical moves (the checker furthest from home
    first, and of two moves from one point the higher die first), sorted greatest
    first. Only the way it is computed differs, as the module's description explains.

    :param board: The position.
    :param side: The side to move.
    :param dice: The roll; the order of the two dice does not matter.
    :return: The legal plays. A roll that allows no move gives one play, the empty
        play.

    >>> from backgammon_engine.board import starting_board
    >>> from backgammon_engine.movegen.reference import reference_plays
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(6, 1))
    >>> len(plays)
    10
    >>> plays == reference_plays(starting_board(), Side.WHITE, Dice(6, 1))
    True
    """
    return _Search(board, side).plays(dice)


@cache
def _checker_move(source: int, die: DieFace, hit: bool) -> CheckerMove:
    """Return the move of a checker from ``source`` with ``die``.

    Checker moves are immutable, so one instance per starting point, die and hit flag
    serves every search; building and validating a new one for every move considered
    made the whole search about 60% slower (spec BG-9, Q006).
    """
    return CheckerMove(
        from_point=Point(source),
        to_point=Point(max(source - die, OFF)),
        die=die,
        hit=hit,
    )


class _Search:
    """The search for the plays of a roll, on a scratch copy of the position.

    ``mine`` and ``theirs`` hold the counts of the side to move and of its opponent,
    each in its own numbering, as :class:`~backgammon_engine.board.Board` stores
    them. Only :meth:`make` and :meth:`unmake` change them, and the search unmakes
    every move it makes.
    """

    __slots__ = (
        "_checkers",
        "_dice_count",
        "_found",
        "_most",
        "_path",
        "mine",
        "theirs",
    )

    def __init__(self, board: Board, side: Side) -> None:
        """Copy ``board`` as ``side``, the side to move, sees it."""
        self.mine = list(board.counts(side))
        self.theirs = list(board.counts(side.opponent))
        self._checkers = board.variant.checkers_per_side
        # The moves of the current branch, in the order played.
        self._path: list[CheckerMove] = []
        # How many dice the roll gives to play: 2, or 4 for a double.
        self._dice_count = _DICE_PER_ROLL
        # The most dice a leaf has used so far, and the canonical moves of each final
        # position reached with that many dice, in the order found.
        self._most = 0
        self._found: dict[tuple[int, ...], tuple[CheckerMove, ...]] = {}

    def plays(self, dice: Dice) -> tuple[Play, ...]:
        """Return the legal plays of ``dice`` from the copied position."""
        if dice.first >= dice.second:
            higher, lower = dice.first, dice.second
        else:
            higher, lower = dice.second, dice.first
        self._dice_count = MAX_MOVES_PER_PLAY if dice.is_double else _DICE_PER_ROLL
        self._most = 0
        self._found = {}
        if dice.is_double:
            self._visit((higher,) * MAX_MOVES_PER_PLAY, _FIRST_BOUND)
        else:
            self._visit((higher, lower), _FIRST_BOUND)
        found = list(self._found.values())
        if not dice.is_double and self._most == 1:
            # Only one die can be played: it must be the higher one, if it can be.
            found = [moves for moves in found if moves[0].die == higher] or found
        return tuple(Play(moves) for moves in found)

    def make(self, move: CheckerMove) -> None:
        """Play ``move``: its checker moves, and a blot it hits goes to the bar."""
        mine, theirs = self.mine, self.theirs
        mine[move.from_point] -= 1
        mine[move.to_point] += 1
        if move.hit:
            theirs[_OPPOSITE_SUM - move.to_point] -= 1
            theirs[BAR] += 1
        self._path.append(move)

    def unmake(self, move: CheckerMove) -> None:
        """Take back ``move``, the last move made: the exact inverse of :meth:`make`."""
        mine, theirs = self.mine, self.theirs
        self._path.pop()
        if move.hit:
            theirs[BAR] -= 1
            theirs[_OPPOSITE_SUM - move.to_point] += 1
        mine[move.to_point] -= 1
        mine[move.from_point] += 1

    def _visit(self, dice: tuple[DieFace, ...], bound: tuple[int, int]) -> None:
        """Play ``dice`` from the current position, in every canonical order.

        :param dice: The dice still to play, the higher first: a double's number up
            to four times, or the two numbers of a non-double.
        :param bound: The rank of the move just made, ``(from_point, die)``; the next
            move may not rank higher.
        """
        if not dice:
            self._record()  # every die is played
            return
        # The numbers left to play: a double's one number, or a non-double's two.
        moves = self._moves(dice[:1] if dice[0] == dice[-1] else dice)
        if not moves:
            self._record()  # the next die cannot be played: the branch ends here
            return
        for move in moves:
            rank = (move.from_point, move.die)
            if rank > bound:
                continue  # an earlier branch plays these moves in canonical order
            # A double spends one copy of its number; a non-double keeps its other die.
            rest = dice[1:] if move.die == dice[0] else dice[:1]
            self.make(move)
            self._visit(rest, rank)
            self.unmake(move)

    def _moves(self, faces: tuple[DieFace, ...]) -> list[CheckerMove]:
        """Return every legal move with one of ``faces``, greatest first.

        The moves come by starting point, from the bar down, and from one point the
        higher die first: the order in which the first leaf to reach a position is
        its canonical play.

        :param faces: The different numbers left to play, the higher first.
        """
        mine, theirs = self.mine, self.theirs
        moves: list[CheckerMove] = []
        highest = OFF
        for source in _BAR_ONLY if mine[BAR] else _POINTS_DOWN:
            if not mine[source]:
                continue
            if highest == OFF:
                highest = source  # the scan goes down: the first point found is highest
            for die in faces:
                target = source - die
                if target > OFF:
                    blockers = theirs[_OPPOSITE_SUM - target]
                    if blockers < _POINT_MADE:
                        moves.append(_checker_move(source, die, blockers == 1))
                elif highest <= _LAST_HOME_POINT and (
                    target == OFF or source == highest
                ):
                    # Every checker is home: off with the exact die, or with a higher
                    # one from the highest point.
                    moves.append(_checker_move(source, die, False))
        return moves

    def _record(self) -> None:
        """Note where the current branch ends: a leaf of the search."""
        mine = self.mine
        # Bearing off the last checker ends the game: the branch uses every die.
        used = self._dice_count if mine[OFF] == self._checkers else len(self._path)
        if used < self._most:
            return  # another branch uses more dice
        if used > self._most:
            self._most = used
            self._found = {}  # every play found so far uses fewer dice
        # The final position is the key: the first leaf to reach it, the greatest
        # sequence of moves that does, is its canonical play.
        self._found.setdefault((*mine, *self.theirs), tuple(self._path))
