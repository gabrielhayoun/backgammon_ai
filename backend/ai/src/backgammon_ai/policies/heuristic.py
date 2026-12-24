"""The heuristic bot: a hand-written evaluation of the position after each play.

The evaluation (:func:`features`) looks at a position from the side that has just
played, its opponent about to roll, and estimates in pips of race how well it stands.
Every term is measured in pips, so the weights compare: a made 5-point is worth 7
pips of race, and a blot costs its chance to be hit times what a hit would cost.

In contact, while a hit or a block is still possible:

===========  ==========================================================  ==========
Term         What it counts                                              Pips
===========  ==========================================================  ==========
race         the opponent's pip count minus the side's                   1 per pip
blots        each blot's chance to be hit (:func:`shots` / 36), times    minus that
             the pips its checker has travelled (``25 - point``) plus
             the cost of entering against the opponent's home board
points       each made point (two checkers or more), by its value        0 to 7
prime        the longest run of made points with an opposing checker     0 to 16
             behind it, by its length
back         each checker in the opponent's home board (points 19-24)    minus 3
bar          each opposing checker on the bar, at the cost of entering   both ways
             against the side's home board; each of the side's own, at
             the cost of entering against the opponent's
borne_off    each checker borne off                                      plus 2
===========  ==========================================================  ==========

In a race, nothing can be hit or blocked any more, so only ``race`` and
``borne_off`` remain, with ``bear_in``: minus the Keith count's wastage
(:func:`~backgammon_ai.policies.race.wastage`) and minus 1 pip for each checker
still outside the home board.

The values of the made points, by point number, are 1, 2, 3, 5, 7 and 6 for the
home board's 1- to 6-points; 5 for the bar point; 3, 2, 1 and 1 for the 8- to
11-points; 0 from the 12-point to the 17-point; and 2, 2, 4, 3, 1, 1 and 1 for the
18- to 24-points, the anchors. A prime of 2 to 6 points is worth 1, 3, 6, 10 or 16
pips. Entering against ``k`` closed home points fails with probability
``p = (k/6)**2`` and loses ``p / (1 - p)`` turns of 49/6 pips each: 0.2, 1.0, 2.7, 6.5
and 18.6 pips for one to five points; a closed board counts three average rolls,
24.5 pips.

:class:`HeuristicPolicy` plays the legal play whose position scores best.
"""

import math
from dataclasses import dataclass
from typing import Final, override

from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.race import in_contact, wastage
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_engine import (
    BAR,
    DIE_FACES,
    MAX_MOVES_PER_PLAY,
    OFF,
    POINTS,
    Board,
    Counts,
    Play,
    PlayId,
    Point,
    Side,
)

__all__ = [
    "Features",
    "HeuristicPolicy",
    "features",
    "features_from_counts",
    "own_terms_from_counts",
    "shots",
]

_POINT_MADE: Final = 2
"""Two or more checkers on a point close it to the opponent; one is a blot."""

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""

_EDGE: Final = 0
"""Where the opponent's checkers on the bar shoot from, in the blot owner's
numbering: they enter on its home board, a die's number away from point 0."""

_HOME_POINTS: Final = POINTS[:6]
"""A side's home board: its points 1 to 6."""

_OUTSIDE_POINTS: Final = POINTS[6:]
"""The points outside a side's home board: 7 to 24."""

_BACK_POINTS: Final = POINTS[18:]
"""The opponent's home board, in the side's own numbering: points 19 to 24."""

_ROLLS: Final = 36
"""The rolls of two dice, each order of a non-double counted apart."""

_SLOT_NUMBERS: Final = range(BAR + 1)
"""Each slot's number, 0 (borne off) to 25 (the bar): the pips a checker there needs."""

_AVERAGE_ROLL: Final = 49 / 6
"""The pips of an average roll, a double counting four times its number."""

_POINT_VALUES: Final = (
    0,  # slot 0, borne off: no point
    *(1, 2, 3, 5, 7, 6),  # the home board: the 5-point first, then the 6
    *(5, 3, 2, 1, 1, 0),  # the bar point, then the outfield
    *(0, 0, 0, 0, 0, 2),  # the opponent's outfield, then its bar point
    *(2, 4, 3, 1, 1, 1),  # anchors in the opponent's home board: its 5 and 4 first
)
"""The pips a made point is worth, by its number: home points block entering and
contain hit checkers, points in front of the opponent's back checkers block them, and
anchors give the side's back checkers a landing spot."""

_PRIME_VALUES: Final = (0, 0, 1, 3, 6, 10, 16)
"""The pips the longest prime is worth, by its length from 0 to 6 points; a longer
run counts as a full prime."""

_BACK_CHECKER_COST: Final = 3
"""Pips each checker in the opponent's home board costs: the hardest to bring home,
and the first to be trapped."""

_BORNE_OFF_VALUE: Final = 2
"""Pips each borne-off checker is worth: of two plays that move as many pips, the
one that takes a checker off finishes sooner."""

_OUTSIDE_COST: Final = 1
"""Pips each checker outside the home board costs in a race: it must come in before
any checker can be borne off."""

_CLOSED_BOARD_ROLLS: Final = 3
"""A closed board holds a checker on the bar until a point opens: three average
rolls, by convention."""


def _entry_cost(closed: int) -> float:
    """Return the pips a checker on the bar expects to lose against ``closed`` points.

    With ``closed`` of the six entry points closed, a roll fails to enter with
    probability ``p = (closed / 6) ** 2``, and the checker expects to miss
    ``p / (1 - p)`` turns, each worth an average roll.
    """
    if closed == len(_HOME_POINTS):
        return _CLOSED_BOARD_ROLLS * _AVERAGE_ROLL
    dance = (closed / len(_HOME_POINTS)) ** 2
    return _AVERAGE_ROLL * dance / (1 - dance)


_ENTRY_COSTS: Final = tuple(_entry_cost(closed) for closed in range(7))
"""The cost of entering against 0 to 6 closed home points, in pips."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Features:
    """The terms of the heuristic evaluation of a position, each in pips.

    The evaluation looks at the position from the side that has just played, its
    opponent about to roll. Each numeric field is a signed term, and :attr:`total`
    adds them up; the module's description gives the weights. Build it with
    :func:`features`.

    :param contact: Whether the sides are in contact; if not, they are racing.
    :param race: The opponent's pip count minus the side's.
    :param blots: Minus the pips the side expects to lose to hits on its blots (in
        contact; 0 in a race).
    :param points: The values of the side's made points (in contact).
    :param prime: The value of its longest prime with an opposing checker behind it
        (in contact).
    :param back: Minus 3 pips for each of its checkers in the opponent's home board
        (in contact).
    :param bar: The entry costs of the opponent's checkers on the bar, minus those of
        the side's own (in contact).
    :param borne_off: 2 pips for each of the side's checkers borne off.
    :param bear_in: Minus the side's wastage and its checkers outside the home board
        (in a race; 0 in contact).
    """

    contact: bool
    race: int
    blots: float
    points: float
    prime: float
    back: float
    bar: float
    borne_off: float
    bear_in: float

    @property
    def total(self) -> float:
        """The evaluation: the sum of the terms, in pips."""
        return (
            self.race
            + self.blots
            + self.points
            + self.prime
            + self.back
            + self.bar
            + self.borne_off
            + self.bear_in
        )


class HeuristicPolicy(Policy):
    """Plays the legal play whose position the hand-written evaluation scores best.

    For each legal play, it works out the position after the play and adds up the
    terms of :func:`features`: the play with the highest total wins and, of plays
    with equal totals, the one with the lowest id. Its cube decisions follow the
    baseline rule (:mod:`~backgammon_ai.policies.cube_baseline`); resignation offers
    are answered by the rule every policy bot shares (ADR-012), and it never offers
    to resign.

    It has no configuration and keeps no state, so a copy in a worker process decides
    exactly as the original, and the same request always gets the same answer.

    >>> from backgammon_ai.decisions import pending_decision
    >>> from backgammon_ai.notation import play_notation
    >>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
    >>> from backgammon_engine import SeatId, StartGame
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=1, crawford=False, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> state = decider.fold(decider.decide(None, create))
    >>> state = decider.fold(
    ...     decider.decide(state, StartGame(opening=Dice(3, 1))), state
    ... )
    >>> request = pending_decision(state)
    >>> play_notation(request.plays[HeuristicPolicy().choose_play(request)])
    '8/5 6/5'
    """

    __slots__ = ()

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id of the play whose position scores best; the lowest of ties."""
        side = request.side
        board = request.game.board
        mine = board.counts(side)
        theirs = board.counts(side.opponent)
        best_id = 0
        best_total = -math.inf
        for play_id, play in enumerate(request.plays):
            total = _features(*_after(mine, theirs, play)).total
            if total > best_total:
                best_id, best_total = play_id, total
        return PlayId(best_id)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Double or roll by the baseline cube rule."""
        return baseline_cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take or drop by the baseline cube rule."""
        return baseline_double_response(request)


def _after(mine: Counts, theirs: Counts, play: Play) -> tuple[Counts, Counts]:
    """Return both sides' counts once the side of ``mine`` has played ``play``.

    The play is one of the legal plays, so its moves are applied as they are, as the
    engine's fast generator does: a checker leaves ``from_point`` for ``to_point``,
    and a hit sends the opposing checker on that point to its bar.
    """
    mover = list(mine)
    other = list(theirs)
    for move in play.moves:
        mover[move.from_point] -= 1
        mover[move.to_point] += 1
        if move.hit:
            other[_OPPOSITE_SUM - move.to_point] -= 1
            other[BAR] += 1
    return tuple(mover), tuple(other)


def features(board: Board, side: Side) -> Features:
    """Evaluate ``board`` for ``side``, the side that has just played.

    :param board: The position, its opponent about to roll.
    :param side: The side to evaluate it for.
    :return: The terms of the evaluation; their :attr:`~Features.total` is the score
        the heuristic bot maximises.

    >>> from backgammon_engine import starting_board
    >>> start = features(starting_board(), Side.WHITE)
    >>> start.contact, start.race, start.points  # the 6-, 8- and 24-points
    (True, 0, 10.0)
    """
    return _features(board.counts(side), board.counts(side.opponent))


def features_from_counts(mine: Counts, theirs: Counts) -> Features:
    """Evaluate ``mine`` against ``theirs`` on counts, ``mine`` having just played.

    The same evaluation as :func:`features`, on the two sides' counts, each in its
    own numbering, for callers that hold counts rather than a board, such as the
    search's positions (:mod:`backgammon_ai.search`). Counts carry no variant: the
    evaluation needs none.

    :param mine: The counts of the side that has just played.
    :param theirs: The counts of its opponent, about to roll.
    :return: The terms of the evaluation.

    >>> from backgammon_engine import STANDARD, starting_board
    >>> start = STANDARD.start_layout
    >>> features_from_counts(start, start) == features(starting_board(), Side.WHITE)
    True
    """
    return _features(mine, theirs)


def own_terms_from_counts(mine: Counts, theirs: Counts) -> float:
    """Return the terms of ``mine``'s evaluation that describe only its own checkers.

    They are its made points, its prime, its back checkers, its borne-off checkers
    and, in a race, its bear-in: the sum of those fields of
    :func:`features_from_counts`, to the last bit, without working out the blots,
    the bar and the race, which only the side that has just played needs. The search
    asks it of the side on roll, whose own assets count against the side that has
    just played (:func:`~backgammon_ai.evaluators.position_score`; spec BG-48, Q003).

    :param mine: The counts of the side whose own terms these are.
    :param theirs: The counts of its opponent, whose rearmost checker a prime must
        stand in front of.
    :return: The sum of those terms, in pips.

    >>> from backgammon_engine import STANDARD
    >>> start = STANDARD.start_layout
    >>> own_terms_from_counts(start, start)  # the 6-, 8- and 24-points, two back
    4.0
    """
    borne_off = _BORNE_OFF_VALUE * mine[OFF]
    if not in_contact(mine, theirs):
        outside = sum(mine[point] for point in _OUTSIDE_POINTS)
        return float(borne_off - wastage(mine) - _OUTSIDE_COST * outside)
    rearmost = _rearmost_shooter(theirs)
    points = run = prime = 0
    for point in POINTS:
        if mine[point] >= _POINT_MADE:
            points += _POINT_VALUES[point]
            if point > rearmost:
                run += 1
                prime = max(prime, run)
        else:
            run = 0
    back = _BACK_CHECKER_COST * sum(mine[point] for point in _BACK_POINTS)
    prime_value = _PRIME_VALUES[min(prime, len(_PRIME_VALUES) - 1)]
    return float(points + prime_value - back + borne_off)


def _features(mine: Counts, theirs: Counts) -> Features:
    """Evaluate the position of ``mine`` against ``theirs``, each in its numbering."""
    race = _pips(theirs) - _pips(mine)
    borne_off = float(_BORNE_OFF_VALUE * mine[OFF])
    if not in_contact(mine, theirs):
        outside = sum(mine[point] for point in _OUTSIDE_POINTS)
        return Features(
            contact=False,
            race=race,
            blots=0.0,
            points=0.0,
            prime=0.0,
            back=0.0,
            bar=0.0,
            borne_off=borne_off,
            bear_in=-float(wastage(mine) + _OUTSIDE_COST * outside),
        )
    shooters = _shooters(theirs)
    rearmost = shooters[0]  # in contact, the opponent has a checker left to shoot
    points = 0
    open_points = 0
    blot_points: list[int] = []
    run = prime = 0
    for point in POINTS:
        count = mine[point]
        if count >= _POINT_MADE:
            points += _POINT_VALUES[point]
            if point > rearmost:
                run += 1
                prime = max(prime, run)
        else:
            open_points |= 1 << point
            run = 0
            if count:
                blot_points.append(point)
    my_home = _made_home_points(mine)
    their_entry = _ENTRY_COSTS[_made_home_points(theirs)]
    blots = 0.0
    for blot in blot_points:
        hits = _hitting_rolls(shooters, open_points, blot).bit_count()
        blots -= hits / _ROLLS * (_OPPOSITE_SUM - blot + their_entry)
    return Features(
        contact=True,
        race=race,
        blots=blots,
        points=float(points),
        prime=float(_PRIME_VALUES[min(prime, len(_PRIME_VALUES) - 1)]),
        back=-float(_BACK_CHECKER_COST * sum(mine[point] for point in _BACK_POINTS)),
        bar=_ENTRY_COSTS[my_home] * theirs[BAR] - their_entry * mine[BAR],
        borne_off=borne_off,
        bear_in=0.0,
    )


def _pips(counts: Counts) -> int:
    """Return a side's pip count: each checker its slot number, 25 on the bar.

    ``math.sumprod`` adds the products in C: the evaluation's costliest line when it
    was a generator expression (spec BG-48, Q003). On whole numbers it returns a whole
    number, which ``int`` only tells the type checker.
    """
    return int(math.sumprod(counts, _SLOT_NUMBERS))


def _made_home_points(counts: Counts) -> int:
    """Return how many of its home points a side has made."""
    return sum(1 for point in _HOME_POINTS if counts[point] >= _POINT_MADE)


def _roll_bit(first: int, second: int) -> int:
    """Return the bit that stands for one of the 36 ordered rolls."""
    return 1 << (len(DIE_FACES) * (first - 1) + (second - 1))


def _ways_to_hit() -> tuple[tuple[tuple[int, int], ...], ...]:
    """Return, for each distance from 0 to 24, every way a roll covers it.

    A way is a pair of bit masks: the rolls that take it, and the points where the
    checker lands on the way, counted from its starting point, which must be open.
    A direct shot lands nowhere on the way; a non-double's two dice land after either
    die first, which makes two ways; a double lands after each of its steps.
    """
    ways: list[list[tuple[int, int]]] = [[] for _ in range(BAR)]
    for die in DIE_FACES:
        with_die = 0
        for other in DIE_FACES:
            with_die |= _roll_bit(die, other) | _roll_bit(other, die)
        ways[die].append((with_die, 0))
    for first in DIE_FACES:
        for second in DIE_FACES:
            if first < second:
                both = _roll_bit(first, second) | _roll_bit(second, first)
                ways[first + second].append((both, 1 << first))
                ways[first + second].append((both, 1 << second))
    for die in DIE_FACES:
        for steps in range(2, MAX_MOVES_PER_PLAY + 1):
            landings = sum(1 << (die * step) for step in range(1, steps))
            ways[die * steps].append((_roll_bit(die, die), landings))
    return tuple(tuple(found) for found in ways)


_WAYS: Final = _ways_to_hit()
"""The ways to hit from each distance, from 0 to 24 (spec BG-32, L002)."""


def shots(board: Board, side: Side, point: Point) -> int:
    """Return how many rolls let the opponent of ``side`` hit its blot on ``point``.

    An opposing checker hits a blot it reaches with one die, or with both dice of a
    roll, landing first on a point that does not hold two or more of ``side``'s
    checkers, or with a double, landing on an open point after each step. While the
    opponent has a checker on the bar, only its checkers on the bar shoot: the others
    must wait until it has entered. Each of the 36 rolls counts once, however many
    checkers it lets hit, and a non-double counts twice, once per order of its dice.

    :param board: The position.
    :param side: The side whose blot may be hit; its opponent is about to roll.
    :param point: The blot's point, in ``side``'s numbering.
    :return: The rolls, out of 36, that hit it: 0 unless ``point`` is one of the 24
        points and holds exactly one checker of ``side``.

    >>> from backgammon_engine import counts_from
    >>> position = Board(
    ...     white=counts_from({24: 1, 0: 14}), black=counts_from({7: 1, 0: 14})
    ... )
    >>> shots(position, Side.WHITE, Point(24))  # 6 away, every point open
    17
    """
    mine = board.counts(side)
    if point not in POINTS or mine[point] != 1:
        return 0
    theirs = board.counts(side.opponent)
    return _hitting_rolls(_shooters(theirs), _open_points(mine), point).bit_count()


def _shooters(theirs: Counts) -> tuple[int, ...]:
    """Return where the opposing checkers that may shoot stand, nearest the edge first.

    They are given in the numbering of the side they shoot at; the edge, for checkers
    on the bar, is point 0. While a checker is on the bar, only the bar shoots.
    """
    if theirs[BAR]:
        return (_EDGE,)
    return tuple(
        _OPPOSITE_SUM - their_point
        for their_point in reversed(POINTS)
        if theirs[their_point]
    )


def _rearmost_shooter(theirs: Counts) -> int:
    """Return where the rearmost opposing checker that may shoot stands.

    It is the first of :func:`_shooters`, without the others: the edge, point 0,
    while the opponent has a checker on the bar. In contact the opponent has a
    checker on the board or the bar, so there is one.
    """
    if theirs[BAR]:
        return _EDGE
    return next(
        _OPPOSITE_SUM - their_point
        for their_point in reversed(POINTS)
        if theirs[their_point]
    )


def _open_points(mine: Counts) -> int:
    """Return a bit mask of the points where an opposing checker may land.

    Bit ``p`` is set when ``mine`` has fewer than two checkers on its point ``p``.
    """
    return sum(1 << point for point in POINTS if mine[point] < _POINT_MADE)


def _hitting_rolls(shooters: tuple[int, ...], open_points: int, point: int) -> int:
    """Return the bit mask of the rolls with which a shooter reaches ``point``."""
    rolls = 0
    for shooter in shooters:
        if shooter >= point:
            break
        landings = open_points >> shooter
        for way, needed in _WAYS[point - shooter]:
            if landings & needed == needed:
                rolls |= way
    return rolls
