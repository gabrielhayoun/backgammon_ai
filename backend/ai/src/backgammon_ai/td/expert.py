"""The expert inputs: hand-crafted measures of a position, beside the raw 196 (BG-87).

Tesauro's 196 inputs say where the checkers are, and a network must learn what that
means. TD-Gammon 2.0 added hand-crafted inputs to the raw ones, and so does
:data:`EXPERT_ID`, ``expert-v1`` (ADR-019): the 196 raw inputs, then 33 more, 15 for
each side and 3 shared, all from the side on roll's point of view:

- the side on roll's 15 (:data:`SIDE_FEATURES`), then its opponent's 15, each in that
  side's own numbering (point 1 is its ace point, 24 the opponent's ace point, 25
  the bar);
- the 3 shared (:data:`SHARED_FEATURES`): contact, the race lead and the pip ratio.

Every input is a number from 0 to 1, a few from -1 to 1, so the network's inputs stay
of one size. Swapping the two sides swaps the two blocks, and negates or flips the
shared ones: :func:`encode_expert_batch` on ``Position(a, b)`` and on
``Position(b, a)`` give the same numbers with the blocks exchanged.

**The shots and the escapes** are counted exactly as the rules play them out, over
the 36 rolls of two dice, without a Python loop for each position or each roll. A
position's checkers become bit masks, one bit for each point, and the dice move a
whole mask at once: a shift. For a side that rolls (the *mover*) and a side that is
looked at (the *target*), in the mover's numbering:

- a roll **hits** when some play puts a checker on a blot of the target: one die
  from a checker, both dice through an open point, or a double in up to four steps
  through open points. A point is *open* to the mover unless the target holds two or
  more checkers on it. A mover with checkers on the bar enters them first, as the
  rules say: with one on the bar, one die enters and the other is played freely;
  with two or more, the dice enter and nothing else moves (a double enters up to
  four, and plays what is left);
- a roll **escapes** when the mover's rearmost checker (a checker on the bar is
  rearmost) can reach a point beyond every point the target has made in front of it
  in the target's home and outer boards (the mover's points 13 to 24), by the same
  paths. The target's points deeper than that, such as an anchor in the mover's own
  home board, trap nothing. With no such point in front there is nothing to escape,
  and every roll does.

The count agrees with the engine's ``legal_plays`` on 99.9% of the positions of real
games and in every case but the ones the module's last paragraph names (spec BG-87,
Q003; ``test_td_expert_engine.py`` measures it). Those cases are rare and the same:
the rule that forces a player to use both dice, which can make a hit with one die
illegal, and the bear-off rule that forbids a larger die while a checker stands on a
higher point, which only the first move of a chain is checked against.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from backgammon_ai.search.evaluator import Position
from backgammon_ai.td.encoding import (
    INPUTS as RAW_INPUTS,
)
from backgammon_ai.td.encoding import (
    FloatArray,
    position_counts,
    raw_inputs,
)
from backgammon_engine import BAR

__all__ = [
    "EXPERT_ID",
    "EXPERT_INPUTS",
    "EXPERT_SIDE_INPUTS",
    "SHARED_FEATURES",
    "SIDE_FEATURES",
    "Feature",
    "encode_expert_batch",
    "expert_features",
    "shots_and_escapes",
]

type UIntArray = npt.NDArray[np.uint64]
type CountArray = npt.NDArray[np.uint8]


@dataclass(frozen=True, slots=True)
class Feature:
    """One expert input: its name, what it measures and the range it stays in.

    :param name: The input's name, as the documentation's table lists it.
    :param meaning: What it measures, in a sentence.
    :param low: The least value it takes.
    :param high: The greatest value it takes.
    """

    name: str
    meaning: str
    low: float
    high: float


PIP_SCALE: Final = 200.0
"""The pip count is divided by this: the start is 167 pips, so 0.835."""

_PIP_MOST: Final = 25 * 15
"""The most pips a side can have: 15 checkers on the bar."""

_LEAD_SCALE: Final = 100.0
"""The race lead is the pip difference over this, kept between -1 and 1."""

SIDE_FEATURES: Final = (
    Feature("pips", "pip count over 200", 0.0, _PIP_MOST / PIP_SCALE),
    Feature("blots", "blots (points with one checker), at most 4, over 4", 0.0, 1.0),
    Feature(
        "exposure",
        "share of the opponent's 36 rolls that hit at least one of its blots",
        0.0,
        1.0,
    ),
    Feature(
        "escapes",
        "share of its 36 rolls that take its rearmost checker past the "
        "opponent's made points in its home and outer boards (its points 13 to 24)",
        0.0,
        1.0,
    ),
    Feature("prime", "longest run of made points, at most 6, over 6", 0.0, 1.0),
    Feature("home_points", "made points among its points 1 to 6, over 6", 0.0, 1.0),
    Feature(
        "anchors",
        "made points in the opponent's home board (its points 19 to 24), over 6",
        0.0,
        1.0,
    ),
    Feature(
        "advanced_anchor",
        "1 if it holds the opponent's 4-point or 5-point (its points 21, 20)",
        0.0,
        1.0,
    ),
    Feature(
        "back", "checkers in the opponent's home board or on the bar, over 15", 0.0, 1.0
    ),
    Feature("home", "checkers on its points 1 to 6, over 15", 0.0, 1.0),
    Feature("spares", "checkers beyond two on made points, over 13", 0.0, 1.0),
    Feature("stack", "checkers on its fullest point, over 15", 0.0, 1.0),
    Feature("made_points", "points with two or more checkers, over 7", 0.0, 1.0),
    Feature("rearmost", "its rearmost point (the bar is 25) over 25", 0.0, 1.0),
    Feature(
        "crossovers",
        "board quarters its checkers still cross, summed (bar 4), over 60",
        0.0,
        1.0,
    ),
)
"""The inputs of each side, in order: 15."""

SHARED_FEATURES: Final = (
    Feature(
        "contact", "1 while the sides' checkers can still hit each other", 0.0, 1.0
    ),
    Feature(
        "race_lead",
        "opponent's pips minus the side on roll's, over 100, kept in -1 to 1",
        -1.0,
        1.0,
    ),
    Feature(
        "pip_ratio",
        "the side on roll's pips over both sides' pips (0.5 when level)",
        0.0,
        1.0,
    ),
)
"""The inputs the sides share, in order: 3."""

EXPERT_ID: Final = "expert-v1"
"""The encoding's name in a model's manifest."""

EXPERT_SIDE_INPUTS: Final = len(SIDE_FEATURES)
"""Expert inputs for each side: 15."""

EXPERT_INPUTS: Final = RAW_INPUTS + 2 * EXPERT_SIDE_INPUTS + len(SHARED_FEATURES)
"""Inputs of an expert position: 196 raw, 30 for the sides, 3 shared: 229."""

_BIAS: Final = 24
"""Bit ``k + 24`` of a mask stands for point ``k`` of the mover: a checker that bears
off lands on a point below 1, and its bit must exist."""

_HOME: Final = 6
"""The last point of a side's home board."""

_OPPONENT_HOME: Final = 18
"""The index (from 0) of a side's point 19, the first of the opponent's home board."""

_ADVANCED: Final = (19, 20)
"""The indices of a side's points 20 and 21: the opponent's 5-point and 4-point."""

_MOST_BLOTS: Final = 4
"""Blots counted: more are as bad as four."""

_FULL_PRIME: Final = 6
"""A prime of this many points is complete: a longer run counts the same."""

_LONGEST_RUN: Final = 8
"""The most doublings of a run mask that a longest run of 7 points takes, plus one."""

_OUTER: Final = 13
"""The first point of the target's home and outer boards, in the mover's numbering:
its points 1 to 12 are the mover's 24 down to 13."""

_ROLLS: Final = 36
"""The ordered rolls of two dice."""

_FIRST: Final = np.array([a for a in range(1, 7) for b in range(a, 7)], dtype=np.intp)
"""The lower die of each of the 21 distinct rolls, in the search's order."""

_SECOND: Final = np.array([b for a in range(1, 7) for b in range(a, 7)], dtype=np.intp)
"""The higher die of each of the 21 distinct rolls."""

_WAYS: Final = np.where(_FIRST == _SECOND, 1, 2).astype(np.int64)
"""How many of the 36 ordered rolls give each distinct roll: 1 for a double, else 2."""

_DOUBLES: Final = np.flatnonzero(_FIRST == _SECOND)
"""The columns of the doubles among the 21 rolls."""

_DOUBLE_DIE: Final = _FIRST[_DOUBLES] - 1
"""The die of each double, from 0."""

_ONE: Final = np.uint64(1)

_DIE: Final = np.arange(1, 7, dtype=np.uint64)
"""A die's value as a shift: a single move."""

_PAIR_TOTAL: Final = (_DIE[:, None] + _DIE[None, :]).astype(np.uint64)
"""The shift of two dice played one after the other: their sum, ``[a - 1, b - 1]``."""

_PAIR_FIRST: Final = np.broadcast_to(np.arange(1, 7)[:, None], (6, 6)).copy()
"""The first die of each pair, as the column of the shifted open mask."""

_DIE_INDEX: Final = np.arange(1, 7)
_TWICE: Final = 2 * _DIE_INDEX
_THRICE: Final = 3 * _DIE_INDEX
_TRIPLE: Final = (3 * _DIE).astype(np.uint64)
_QUAD: Final = (4 * _DIE).astype(np.uint64)

_SHIFTS: Final = np.arange(19, dtype=np.uint64)
"""The shifts of the open mask a path needs: up to three dice of six."""

_POINT_BITS: Final = np.array([1 << (k + _BIAS) for k in range(1, 25)], dtype=np.int64)
"""The bit of each of the points 1 to 24."""

_POINT_NUMBERS: Final = np.arange(1, 25)

_QUARTERS: Final = np.array([(point + 5) // 6 for point in range(1, 25)] + [4])
"""Board quarters a checker on each of the points 1 to 24, and the bar, still crosses:
the quarter it stands in, from 1 (home) to 4."""

_POWERS: Final = 2 ** np.arange(24, dtype=np.int64)

_ENTRY_FIRST: Final = (_BIAS + 25 - _FIRST).astype(np.uint64)
_ENTRY_SECOND: Final = (_BIAS + 25 - _SECOND).astype(np.uint64)
_ENTRY_BOTH: Final = (_BIAS + 25 - _FIRST - _SECOND).astype(np.uint64)
_ENTRY_ONE: Final = (_BIAS + 25 - _FIRST).astype(np.uint64)
_ENTRY_TWO: Final = (_BIAS + 25 - 2 * _FIRST).astype(np.uint64)
_ENTRY_THREE: Final = (_BIAS + 25 - 3 * _FIRST).astype(np.uint64)
_ENTRY_FOUR: Final = (_BIAS + 25 - 4 * _FIRST).astype(np.uint64)

_ROLL_DIE_FIRST: Final = _FIRST - 1
_ROLL_DIE_SECOND: Final = _SECOND - 1


def encode_expert_batch(positions: Sequence[Position]) -> FloatArray:
    """Return the expert inputs of each position: one row each, in order.

    The 196 raw inputs of :func:`~backgammon_ai.td.encoding.encode_batch`, bit for bit,
    then the 33 of :func:`expert_features`.

    :param positions: Positions, each seen by its side on roll; any number of them.
    :return: An array of shape ``(len(positions), 229)``.
    :raises InvalidNetworkError: If a count lies outside 0 to 255.

    >>> from backgammon_engine import STANDARD
    >>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
    >>> encode_expert_batch([start]).shape
    (1, 229)
    """
    counts = position_counts(positions)
    inputs = np.empty((counts.shape[0], EXPERT_INPUTS))
    inputs[:, :RAW_INPUTS] = raw_inputs(counts)
    inputs[:, RAW_INPUTS:] = expert_features(counts)
    return inputs


def expert_features(counts: CountArray) -> FloatArray:
    """Return the 33 hand-crafted inputs of each position.

    :param counts: Each position's counts: shape ``(n, 2, 26)``, the side on roll's
        26 counts first (slot 0 borne off, 1 to 24 the points, 25 the bar).
    :return: An array of shape ``(n, 33)``: the side on roll's 15
        (:data:`SIDE_FEATURES`), its opponent's 15, then the 3 shared
        (:data:`SHARED_FEATURES`).

    >>> from backgammon_engine import STANDARD
    >>> start = np.array([[STANDARD.start_layout, STANDARD.start_layout]], np.uint8)
    >>> features = expert_features(start)
    >>> float(features[0, 0]), float(features[0, 30])  # the pips and the contact
    (0.835, 1.0)
    """
    rows = counts.shape[0]
    points = counts[:, :, 1:25].astype(np.int64)
    bar = counts[:, :, BAR].astype(np.int64)
    made = points >= 2  # noqa: PLR2004 - a made point holds two checkers
    pips = points @ _POINT_NUMBERS + 25 * bar
    rearmost = _rearmost(counts)
    exposure, escapes = shots_and_escapes(counts)
    features = np.empty((rows, 2, EXPERT_SIDE_INPUTS))
    features[:, :, 0] = pips / PIP_SCALE
    features[:, :, 1] = np.minimum((points == 1).sum(axis=2), _MOST_BLOTS) / _MOST_BLOTS
    features[:, :, 2] = exposure
    features[:, :, 3] = escapes
    features[:, :, 4] = np.minimum(_longest_run(made), _FULL_PRIME) / _FULL_PRIME
    features[:, :, 5] = made[:, :, :_HOME].sum(axis=2) / _HOME
    features[:, :, 6] = made[:, :, _OPPONENT_HOME:].sum(axis=2) / 6
    features[:, :, 7] = made[:, :, list(_ADVANCED)].any(axis=2)
    features[:, :, 8] = (points[:, :, _OPPONENT_HOME:].sum(axis=2) + bar) / 15
    features[:, :, 9] = points[:, :, :_HOME].sum(axis=2) / 15
    features[:, :, 10] = np.maximum(points - 2, 0).sum(axis=2) / 13
    features[:, :, 11] = points.max(axis=2) / 15
    features[:, :, 12] = made.sum(axis=2) / 7
    features[:, :, 13] = rearmost / 25
    features[:, :, 14] = (points @ _QUARTERS[:24] + bar * _QUARTERS[24]) / 60
    own, theirs = pips[:, 0], pips[:, 1]
    total = own + theirs
    shared = np.empty((rows, len(SHARED_FEATURES)))
    shared[:, 0] = rearmost[:, 0] + rearmost[:, 1] > 25  # noqa: PLR2004
    shared[:, 1] = np.clip((theirs - own) / _LEAD_SCALE, -1.0, 1.0)
    shared[:, 2] = np.where(total > 0, own / np.maximum(total, 1), 0.5)
    out = np.empty((rows, 2 * EXPERT_SIDE_INPUTS + len(SHARED_FEATURES)))
    out[:, : 2 * EXPERT_SIDE_INPUTS] = features.reshape(rows, 2 * EXPERT_SIDE_INPUTS)
    out[:, 2 * EXPERT_SIDE_INPUTS :] = shared
    return out


def shots_and_escapes(counts: CountArray) -> tuple[FloatArray, FloatArray]:
    """Return each side's exposure and escapes: the shares of 36 rolls.

    The exposure of a side is the share of its *opponent's* rolls that hit at least one
    of its blots; its escapes, the share of *its own* rolls that take its rearmost
    checker past the opponent's made points in front of it (module docstring).

    :param counts: Each position's counts, shape ``(n, 2, 26)``.
    :return: Two arrays of shape ``(n, 2)``: the exposure and the escapes of the side
        on roll, then of its opponent.

    >>> from backgammon_engine import STANDARD
    >>> start = np.array([[STANDARD.start_layout, STANDARD.start_layout]], np.uint8)
    >>> exposure, escapes = shots_and_escapes(start)
    >>> exposure.tolist(), escapes[0].tolist()
    ([[0.0, 0.0]], [0.4166666666666667, 0.4166666666666667])
    """
    rows = counts.shape[0]
    movers = np.concatenate([counts[:, 0], counts[:, 1]])
    targets = np.concatenate([counts[:, 1], counts[:, 0]])
    hits, escapes = _mover_view(movers, targets)
    exposure = np.empty((rows, 2))
    exposure[:, 1] = hits[:rows]  # side 0 rolls: side 1's blots are shot at
    exposure[:, 0] = hits[rows:]
    out = np.empty((rows, 2))
    out[:, 0] = escapes[:rows]
    out[:, 1] = escapes[rows:]
    return exposure, out


def _rearmost(counts: CountArray) -> npt.NDArray[np.int64]:
    """Return each side's rearmost point: the bar is 25, an empty side is 0."""
    occupied = counts[:, :, 1:26] > 0
    furthest = 25 - occupied[:, :, ::-1].argmax(axis=2)
    return np.where(occupied.any(axis=2), furthest, 0).astype(np.int64)


def _longest_run(made: npt.NDArray[np.bool_]) -> npt.NDArray[np.int64]:
    """Return the longest run of consecutive made points, of each side of each row."""
    mask = made @ _POWERS
    longest = np.zeros(mask.shape, dtype=np.int64)
    for _ in range(_LONGEST_RUN):
        longest += mask != 0
        mask = mask & (mask >> 1)
    return longest


def _bit(mask: UIntArray, shift: UIntArray) -> npt.NDArray[np.bool_]:
    """Return, for each row and each roll, whether the mask has the bit of a shift."""
    bits: npt.NDArray[np.bool_] = ((mask[:, None] >> shift[None, :]) & _ONE) != 0
    return bits


def _reach(
    landing: UIntArray, opened: UIntArray
) -> tuple[UIntArray, UIntArray, UIntArray, UIntArray]:
    """Return, for each row and roll, the starts whose paths end on ``landing``.

    A path is one die, two dice one after the other, or three or four steps of a
    double; every point it passes must be open. A start ``q`` has the bit ``q`` of the
    result when it has such a path to a landing point.

    :param landing: Each row's bit mask of the points to reach.
    :param opened: Each row's open mask, shifted by 0 to 18.
    :return: The starts for the 21 rolls, then those of a single die, of two dice and of
        three steps, which the bar's rules reuse.
    """
    base: UIntArray = landing[:, None]
    single: UIntArray = base << _DIE
    pair: UIntArray = (base[:, :, None] << _PAIR_TOTAL) & opened[:, _PAIR_FIRST]
    triple: UIntArray = (base << _TRIPLE) & opened[:, _DIE_INDEX] & opened[:, _TWICE]
    quad: UIntArray = (
        (base << _QUAD) & opened[:, _DIE_INDEX] & opened[:, _TWICE] & opened[:, _THRICE]
    )
    starts: UIntArray = (
        single[:, _ROLL_DIE_FIRST]
        | single[:, _ROLL_DIE_SECOND]
        | pair[:, _ROLL_DIE_FIRST, _ROLL_DIE_SECOND]
        | pair[:, _ROLL_DIE_SECOND, _ROLL_DIE_FIRST]
    )
    starts[:, _DOUBLES] |= triple[:, _DOUBLE_DIE] | quad[:, _DOUBLE_DIE]
    return starts, single, pair, triple


def _mover_view(
    movers: CountArray, targets: CountArray
) -> tuple[FloatArray, FloatArray]:
    """Return the share of the mover's rolls that hit, and that escape, for each row."""
    hits, escapes, trapped = roll_outcomes(movers, targets)
    share_hits = (hits @ _WAYS) / _ROLLS
    share_escapes = np.where(trapped, (escapes @ _WAYS) / _ROLLS, 1.0)
    return share_hits, share_escapes


def roll_outcomes(
    movers: CountArray, targets: CountArray
) -> tuple[npt.NDArray[np.bool_], npt.NDArray[np.bool_], npt.NDArray[np.bool_]]:
    """Return, for each row and each of the 21 distinct rolls, what the mover can do.

    :param movers: The mover's counts, shape ``(n, 26)``, in its own numbering.
    :param targets: The target's counts, shape ``(n, 26)``, in the target's numbering.
    :return: Whether the roll hits a blot of the target, whether it takes the mover's
        rearmost checker past the target's made points in front of it (both ``(n, 21)``)
        and whether there are such points to pass, so that escaping means something
        (``(n,)``). The rolls are the search's 21, from 1-1 to 6-6.
    """
    reverse = targets[:, ::-1][:, 1:25]  # the target's point k, in the mover's numbers
    blots = ((reverse == 1) @ _POINT_BITS).astype(np.uint64)
    open_ = ((reverse < 2) @ _POINT_BITS).astype(np.uint64)  # noqa: PLR2004
    present = ((movers[:, 1:25] > 0) @ _POINT_BITS).astype(np.uint64)
    barred = movers[:, BAR].astype(np.int64)
    rearmost = _rearmost(movers[:, None, :])[:, 0]
    made_ahead = (
        (reverse >= 2)  # noqa: PLR2004
        & (_POINT_NUMBERS[None, :] < rearmost[:, None])
        & (_POINT_NUMBERS[None, :] >= _OUTER)
    )
    first_made = made_ahead.argmax(axis=1) + 1
    below = (_ONE << (first_made + _BIAS).astype(np.uint64)) - _ONE
    past = below & open_  # a landing point must be open
    opened_by = open_[:, None] << _SHIFTS
    starts, single, pair, triple = _reach(blots, opened_by)
    hits = (starts & present[:, None]) != 0
    starts_past, _, _, _ = _reach(past, opened_by)
    rear_bit = _ONE << (rearmost + _BIAS).astype(np.uint64)
    escapes = (starts_past & rear_bit[:, None]) != 0
    bar_rows = np.flatnonzero(barred > 0)
    if bar_rows.size:
        hits[bar_rows] = _barred_hits(
            barred[bar_rows],
            blots=blots[bar_rows],
            open_=open_[bar_rows],
            present=present[bar_rows],
            single=single[bar_rows],
            pair=pair[bar_rows],
            triple=triple[bar_rows],
        )
        escapes[bar_rows] = _barred_escapes(
            barred[bar_rows], open_[bar_rows], past[bar_rows]
        )
    return hits, escapes, made_ahead.any(axis=1) & (rearmost > 0)


def _barred_hits(  # noqa: PLR0913 - the masks the rules read
    barred: npt.NDArray[np.int64],
    *,
    blots: UIntArray,
    open_: UIntArray,
    present: UIntArray,
    single: UIntArray,
    pair: UIntArray,
    triple: UIntArray,
) -> npt.NDArray[np.bool_]:
    """Return which rolls hit, for rows that have checkers on the bar."""
    entry_first = _bit(open_, _ENTRY_FIRST)
    entry_second = _bit(open_, _ENTRY_SECOND)
    shot_after_first = (single[:, _ROLL_DIE_SECOND] & present[:, None]) != 0
    shot_after_second = (single[:, _ROLL_DIE_FIRST] & present[:, None]) != 0
    one = (
        entry_first
        & (_bit(blots, _ENTRY_FIRST) | shot_after_first | _bit(blots, _ENTRY_BOTH))
    ) | (
        entry_second
        & (_bit(blots, _ENTRY_SECOND) | shot_after_second | _bit(blots, _ENTRY_BOTH))
    )
    several = _bit(blots, _ENTRY_FIRST) | _bit(blots, _ENTRY_SECOND)
    left = np.maximum(0, 4 - barred)[:, None]
    after_one = (single[:, _ROLL_DIE_FIRST] & present[:, None]) != 0
    after_two = (pair[:, _ROLL_DIE_FIRST, _ROLL_DIE_FIRST] & present[:, None]) != 0
    after_three = (triple[:, _ROLL_DIE_FIRST] & present[:, None]) != 0
    inner = (
        _bit(blots, _ENTRY_ONE)
        | ((left >= 1) & (after_one | _bit(blots, _ENTRY_TWO)))
        | (
            (left >= 2)  # noqa: PLR2004
            & (after_two | (_bit(open_, _ENTRY_TWO) & _bit(blots, _ENTRY_THREE)))
        )
        | (
            (left >= 3)  # noqa: PLR2004
            & (
                after_three
                | (
                    _bit(open_, _ENTRY_TWO)
                    & _bit(open_, _ENTRY_THREE)
                    & _bit(blots, _ENTRY_FOUR)
                )
            )
        )
    )
    double = _bit(open_, _ENTRY_ONE) & inner
    plain = np.where((barred == 1)[:, None], one, several)
    return np.where(_is_double(), double, plain)


def _barred_escapes(
    barred: npt.NDArray[np.int64], open_: UIntArray, past: UIntArray
) -> npt.NDArray[np.bool_]:
    """Return which rolls escape, for rows that have checkers on the bar."""
    one = (
        _bit(open_, _ENTRY_FIRST) & (_bit(past, _ENTRY_FIRST) | _bit(past, _ENTRY_BOTH))
    ) | (
        _bit(open_, _ENTRY_SECOND)
        & (_bit(past, _ENTRY_SECOND) | _bit(past, _ENTRY_BOTH))
    )
    several = _bit(past, _ENTRY_FIRST) | _bit(past, _ENTRY_SECOND)
    left = np.maximum(0, 4 - barred)[:, None]
    inner = (
        _bit(past, _ENTRY_ONE)
        | ((left >= 1) & _bit(past, _ENTRY_TWO))
        | (
            (left >= 2)  # noqa: PLR2004
            & _bit(open_, _ENTRY_TWO)
            & _bit(past, _ENTRY_THREE)
        )
        | (
            (left >= 3)  # noqa: PLR2004
            & _bit(open_, _ENTRY_TWO)
            & _bit(open_, _ENTRY_THREE)
            & _bit(past, _ENTRY_FOUR)
        )
    )
    double = _bit(open_, _ENTRY_ONE) & inner
    plain = np.where((barred == 1)[:, None], one, several)
    return np.where(_is_double(), double, plain)


def _is_double() -> npt.NDArray[np.bool_]:
    """Return which of the 21 rolls are doubles, as a row to broadcast."""
    doubles: npt.NDArray[np.bool_] = (_FIRST == _SECOND)[None, :]
    return doubles
