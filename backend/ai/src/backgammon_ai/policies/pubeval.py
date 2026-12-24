"""PubEval, Gerald Tesauro's published evaluation function, and the bot that uses it.

Tesauro published PubEval in 1993 as a common benchmark opponent for backgammon
programs: a linear function of the board, quick and of intermediate strength. Every
later bot of the ladder is measured against it. This module follows the reference
C code, ``pubeval.c``, step by step:

- :func:`pubeval_position` writes a board as the reference's position array,
  ``pos[]``, seen from the side to play;
- :func:`pubeval_inputs` encodes that array into 122 inputs, as the reference's
  ``setx()`` does;
- :func:`pubeval_score` scores it, as the reference's ``pubeval()`` does, with the race
  weights or the contact weights of :mod:`~backgammon_ai.policies.pubeval_weights`;
- :func:`is_race` tells which of the two sets a position calls for.

:func:`play_scores` scores the position after each legal play of a roll, and
:class:`PubEvalPolicy` plays the best one.

The reference computes in single precision; these functions compute the same linear
function in double precision, so their scores agree with the reference's to about a
millionth (spec BG-33, Q009).
"""

import math
from collections.abc import Sequence
from typing import Final, override

from backgammon_ai.decisions import DecisionRequest
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.pubeval_weights import CONTACT_WEIGHTS, RACE_WEIGHTS
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy
from backgammon_engine import BAR, OFF, POINTS, Board, Play, PlayId, Side

__all__ = [
    "PubEvalPolicy",
    "PubEvalPosition",
    "is_race",
    "play_scores",
    "pubeval_inputs",
    "pubeval_position",
    "pubeval_score",
]

type PubEvalPosition = tuple[int, ...]
"""The reference's position array, ``pos[]``: 28 counts, seen from the side to play.

=======  ================================================================
Slot     Holds
=======  ================================================================
0        the opponent's checkers on the bar, as a negative number
1 to 24  each point, numbered from the side to play: its checkers as a
         positive number, the opponent's as a negative one
25       the side's checkers on the bar
26       the side's checkers borne off
27       the opponent's checkers borne off, as a negative number
=======  ================================================================

The side to play moves from its 24-point down to its 1-point, as in the engine's own
numbering, and the opponent the other way.
"""

_OPPONENT_BAR: Final = 0
"""The slot of the opponent's checkers on the bar (negative)."""

_SIDE_BAR: Final = 25
"""The slot of the side's checkers on the bar."""

_SIDE_OFF: Final = 26
"""The slot of the side's checkers borne off."""

_FACING: Final = 25
"""A point's two numbers add up to 25: the side's point ``p`` is the opponent's
``25 - p``."""

_INPUTS_PER_POINT: Final = 5
"""Each point has five inputs: an opponent's blot, one checker, two or more, exactly
three, and how far a stack of four or more goes past three."""

_POINT_INPUTS: Final = 24 * _INPUTS_PER_POINT
"""The inputs of the 24 points; input 120 is the opponent's bar, 121 the side's tray."""

_STACK_START: Final = 3
"""A stack's last input counts its checkers past the third."""

_STACK_STEP: Final = 2.0
"""Each checker past the third adds a half: four checkers give 0.5, five give 1."""

_BAR_STEP: Final = 2.0
"""The opponent's checkers on the bar count a half each."""

_CHECKERS: Final = 15
"""The checkers of a side, in the game PubEval was made for."""

_ALL_OFF: Final = 99_999_999.0
"""The reference's score once all the side's checkers are off: "best possible move"."""

_SIDE_SLOTS: Final = range(1, _SIDE_BAR + 1)
"""Where the side's checkers can be on the board: the points and its bar."""

_OPPONENT_SLOTS: Final = range(_OPPONENT_BAR, _SIDE_BAR)
"""Where the opponent's checkers can be on the board: its bar and the points."""


def pubeval_position(board: Board, side: Side) -> PubEvalPosition:
    """Return ``board`` as the reference's position array, with ``side`` to play.

    ``side`` is the reference's "computer": its checkers count positive and the
    opponent's negative, on the points numbered from ``side``'s point of view, which
    the engine already uses for ``side``'s own counts (see :data:`PubEvalPosition`).

    :param board: The position.
    :param side: The side to play.
    :return: The 28 slots of ``pos[]``.

    >>> from backgammon_engine import starting_board
    >>> start = pubeval_position(starting_board(), Side.WHITE)
    >>> start[24], start[13], start[8], start[6]
    (2, 5, 3, 5)
    >>> start[1], start[12], start[17], start[19]
    (-2, -5, -3, -5)
    """
    mine = board.counts(side)
    theirs = board.counts(side.opponent)
    return (
        -theirs[BAR],
        *(mine[point] - theirs[_FACING - point] for point in POINTS),
        mine[BAR],
        mine[OFF],
        -theirs[OFF],
    )


def pubeval_inputs(position: Sequence[int]) -> tuple[float, ...]:
    """Return the 122 inputs of ``position``, as the reference's ``setx()`` sets them.

    For each ``j`` from 1 to 24, the point ``n = position[25 - j]`` sets five inputs,
    from ``5 * (j - 1)``: so the first five describe the side's 24-point and the
    last five its 1-point.

    - ``n = -1``, an opponent's blot: the first input is 1;
    - ``n = 1``, a blot of the side's: the second is 1;
    - ``n ≥ 2``, a point made: the third is 1, and the fourth is 1 when ``n = 3``,
      or the fifth is ``(n - 3) / 2`` when ``n ≥ 4``.

    The opponent's made points set nothing. Input 120 is half the opponent's
    checkers on the bar, and input 121 the side's checkers borne off, in fifteenths.
    The side's checkers on the bar and the opponent's borne off are not inputs.

    :param position: A position array, as :func:`pubeval_position` returns.
    :return: The 122 inputs.

    At the start, the side has two checkers on its 24-point (input 2), five on its
    13-point (57, and 59 for the two past the third), three on its 8-point (82, 83)
    and five on its 6-point (92, 94); the opponent has no blot:

    >>> from backgammon_engine import starting_board
    >>> inputs = pubeval_inputs(pubeval_position(starting_board(), Side.WHITE))
    >>> {index: value for index, value in enumerate(inputs) if value}
    {2: 1.0, 57: 1.0, 59: 1.0, 82: 1.0, 83: 1.0, 92: 1.0, 94: 1.0}
    """
    inputs = [0.0] * (_POINT_INPUTS + 2)
    for first, count in zip(
        range(0, _POINT_INPUTS, _INPUTS_PER_POINT),
        reversed(position[1:_SIDE_BAR]),
        strict=True,
    ):
        if count == -1:
            inputs[first] = 1.0
        elif count == 1:
            inputs[first + 1] = 1.0
        elif count > 1:
            inputs[first + 2] = 1.0
            if count == _STACK_START:
                inputs[first + 3] = 1.0
            elif count > _STACK_START:
                inputs[first + 4] = (count - _STACK_START) / _STACK_STEP
    inputs[_POINT_INPUTS] = -position[_OPPONENT_BAR] / _BAR_STEP
    inputs[_POINT_INPUTS + 1] = position[_SIDE_OFF] / _CHECKERS
    return tuple(inputs)


def is_race(position: Sequence[int]) -> bool:
    """Tell whether ``position`` is a race: whether no checker can meet another.

    The reference scores a race with its race weights and any other position with its
    contact weights, and decides which "based on the INITIAL position BEFORE the
    move". It is a race when every checker of the side to play, its bar included,
    has passed every checker of the opponent, its bar included: the highest slot
    that holds one of the side's checkers is below the lowest slot that holds one of
    the opponent's (the side moves down, from its bar at 25, and the opponent up,
    from its bar at 0). A side with no checker left to move meets nothing.

    :param position: A position array, as :func:`pubeval_position` returns.
    :return: Whether the race weights apply.

    >>> from backgammon_engine import starting_board
    >>> is_race(pubeval_position(starting_board(), Side.WHITE))
    False
    """
    side = [slot for slot in _SIDE_SLOTS if position[slot] > 0]
    opponent = [slot for slot in _OPPONENT_SLOTS if position[slot] < 0]
    return not side or not opponent or max(side) < min(opponent)


def pubeval_score(position: Sequence[int], *, race: bool) -> float:
    """Return the reference's score of ``position``: the higher, the better the play.

    The score is the dot product of the 122 inputs (:func:`pubeval_inputs`) with
    :data:`~backgammon_ai.policies.pubeval_weights.RACE_WEIGHTS` when ``race`` is
    true, and with
    :data:`~backgammon_ai.policies.pubeval_weights.CONTACT_WEIGHTS` otherwise. A
    position where all 15 of the side's checkers are off scores 99,999,999, the
    reference's "best possible move".

    :param position: The position after a play, as :func:`pubeval_position` returns.
    :param race: Whether the position *before* the play was a race (:func:`is_race`).
    :return: The score, in double precision.

    >>> from backgammon_engine import starting_board
    >>> start = pubeval_position(starting_board(), Side.WHITE)
    >>> round(pubeval_score(start, race=False), 5)
    6.84055
    >>> round(pubeval_score(start, race=True), 5)
    9.93903
    """
    if position[_SIDE_OFF] == _CHECKERS:
        return _ALL_OFF
    weights = RACE_WEIGHTS if race else CONTACT_WEIGHTS
    return math.sumprod(weights, pubeval_inputs(position))


def play_scores(board: Board, side: Side, plays: Sequence[Play]) -> tuple[float, ...]:
    """Return the reference's score of the position after each of ``plays``, in order.

    Every play is scored with the weights the position *before* the plays calls for
    (:func:`is_race`), as the reference requires, even a play that breaks contact.
    Each position after a play is the array before it with the play's moves applied:
    a checker leaves its starting slot and lands on its destination, or in the tray,
    and a move the engine marks as a hit first sends the opponent's blot to its bar.
    The moves are the engine's legal plays, so nothing is checked again; that makes
    this about ten times faster than building each board with
    :func:`~backgammon_engine.movegen.reference.apply_play`, which gives the same
    scores.

    :param board: The position before the plays.
    :param side: The side to play.
    :param plays: Legal plays of ``side`` on ``board``, such as a request's plays.
    :return: One score per play, the higher the better.

    >>> from backgammon_engine import Dice, legal_plays, starting_board
    >>> plays = legal_plays(starting_board(), Side.WHITE, Dice(3, 1))
    >>> scores = play_scores(starting_board(), Side.WHITE, plays)
    >>> best = max(range(len(plays)), key=scores.__getitem__)
    >>> [(move.from_point, move.to_point) for move in plays[best].moves]
    [(8, 5), (6, 5)]
    """
    start = pubeval_position(board, side)
    race = is_race(start)
    return tuple(pubeval_score(_after(start, play), race=race) for play in plays)


class PubEvalPolicy(Policy):
    """Plays the legal play whose resulting position PubEval scores best.

    It scores every legal play of the request with :func:`play_scores` and chooses
    the highest score; of equal scores, the lowest play id, the first in
    ``legal_plays()`` order. It holds no state and needs no configuration: the
    weights are module constants, which a spawned worker imports with the class, so
    a pickled copy decides exactly as the original (ADR-012).

    PubEval judges plays only: "it can only be used for move selection, not doubling
    decisions", in Tesauro's words. Its cube decisions follow the baseline rule of
    the M2 policy bots (:mod:`~backgammon_ai.policies.cube_baseline`): it never
    doubles and takes every double. Resignation offers are answered by the rule
    every policy bot shares.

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
    >>> play_notation(request.plays[PubEvalPolicy().choose_play(request)])
    '8/5 6/5'
    """

    __slots__ = ()

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Return the id of the play with the highest score, the first of equals."""
        scores = play_scores(request.game.board, request.side, request.plays)
        return PlayId(max(range(len(scores)), key=scores.__getitem__))

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Answer as the shared cube baseline does (:mod:`.cube_baseline`)."""
        return baseline_cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Answer as the shared cube baseline does (:mod:`.cube_baseline`)."""
        return baseline_double_response(request)


def _after(start: PubEvalPosition, play: Play) -> list[int]:
    """Return the position array after ``play``, a legal play of the side to play."""
    array = list(start)
    for move in play.moves:
        array[move.from_point] -= 1
        destination = move.to_point
        if destination == OFF:
            array[_SIDE_OFF] += 1
            continue
        if move.hit:
            array[destination] = 0
            array[_OPPONENT_BAR] -= 1
        array[destination] += 1
    return array
