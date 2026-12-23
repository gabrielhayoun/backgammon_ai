"""Hypothesis strategies shared by the engine's tests.

The tests import this module as ``strategies``: the root ``pyproject.toml`` puts the
engine's tests folder on pytest's ``pythonpath``. Every board these strategies build
is valid by construction, except where a strategy says it breaks one on purpose.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import Final

from hypothesis import assume
from hypothesis import strategies as st

from backgammon_engine.board import Board
from backgammon_engine.points import BAR, OFF, POINTS, SLOTS, Counts, Point, opposite
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD, Variant, VariantName

SLOT_ORDER: Final = (*POINTS, BAR, OFF)
"""Every slot, points first: Hypothesis favours the first entries of a sample, and
checkers on points make the most interesting boards."""

sides = st.sampled_from(Side)
"""Either side."""

slots = st.sampled_from(SLOT_ORDER)
"""Any slot of a side: a point, the bar or off."""


def spread(checkers: int, over: Sequence[int]) -> st.SearchStrategy[Counts]:
    """Spread ``checkers`` checkers at random over the slots listed in ``over``.

    :param checkers: How many checkers to place.
    :param over: The slots they may go to.
    :return: A strategy for one side's 26 counts.
    """
    picks = st.lists(st.sampled_from(over), min_size=checkers, max_size=checkers)
    return picks.map(lambda chosen: tuple(chosen.count(slot) for slot in range(SLOTS)))


@st.composite
def variants(draw: st.DrawFn) -> Variant:
    """Draw a valid variant with 1 to 15 checkers per side; it is never registered.

    Of each pair of facing points (``p`` and ``25 - p``) at most one is used, so the
    layout never puts both sides on one point. Tests that use these variants cannot
    rely on 15 checkers a side.
    """
    checkers = draw(st.integers(min_value=1, max_value=15))
    choices = [
        draw(st.sampled_from((None, point, opposite(point)))) for point in POINTS[:12]
    ]
    usable = [point for point in choices if point is not None] or [BAR]
    return Variant(
        name=VariantName("generated"),
        start_layout=draw(spread(checkers, usable)),
        checkers_per_side=checkers,
    )


any_variant = st.one_of(st.just(STANDARD), variants())
"""Standard backgammon, or a generated variant."""


@st.composite
def boards(draw: st.DrawFn, variant: st.SearchStrategy[Variant] = any_variant) -> Board:
    """Draw a valid board.

    One side's checkers go anywhere. The other side's go to the slots left free: every
    point whose facing point the first side leaves empty, the bar, and off. Which of
    the two is White is drawn too.

    :param variant: The variants to draw from.
    """
    chosen = draw(variant)
    first = draw(spread(chosen.checkers_per_side, SLOT_ORDER))
    free = [*(point for point in POINTS if first[opposite(point)] == 0), BAR, OFF]
    second = draw(spread(chosen.checkers_per_side, free))
    if draw(st.booleans()):
        return Board(white=first, black=second, variant=chosen)
    return Board(white=second, black=first, variant=chosen)


@st.composite
def perturbed_counts(draw: st.DrawFn) -> tuple[Counts, Counts, Variant]:
    """Draw a valid board, perhaps break it, and return its counts and variant.

    One side is left alone, or has a checker moved to any slot (possibly onto a point
    the opponent holds), or has a slot raised or lowered by one or two (possibly below
    zero), or gains or loses a slot. Every kind of board error can come out.
    """
    board = draw(boards())
    both = [list(board.white), list(board.black)]
    changed = both[draw(st.integers(min_value=0, max_value=1))]
    change = draw(st.sampled_from(("none", "move", "adjust", "resize")))
    if change == "move":
        occupied = [slot for slot, count in enumerate(changed) if count > 0]
        changed[draw(st.sampled_from(occupied))] -= 1
        changed[draw(slots)] += 1
    elif change == "adjust":
        changed[draw(slots)] += draw(st.sampled_from((-2, -1, 1, 2)))
    elif change == "resize":
        if draw(st.booleans()):
            changed.append(0)
        else:
            changed.pop()
    white, black = both
    return tuple(white), tuple(black), board.variant


@st.composite
def relocations(draw: st.DrawFn) -> tuple[Board, Side, Point, Point]:
    """Draw a board, a side, and a move of one of its checkers toward home.

    The checker leaves a point or the bar for a lower point, or goes off. It may land
    on an opponent's blot (a hit) but never on a point the opponent holds with two or
    more checkers. Dice and the bear-off rules are ignored: this is bookkeeping for
    pips and checkers, not move generation.

    :return: The board, the side, where the checker starts and where it lands.
    """
    board = draw(boards())
    side = draw(sides)
    own, theirs = board.counts(side), board.counts(side.opponent)
    sources = [Point(slot) for slot in range(1, SLOTS) if own[slot] > 0]
    assume(sources)  # every checker of the side is already off
    source = draw(st.sampled_from(sources))
    targets = [
        OFF,
        *(point for point in POINTS if point < source and theirs[opposite(point)] < 2),
    ]
    return board, side, source, draw(st.sampled_from(targets))


def with_counts(board: Board, side: Side, counts: Counts) -> Board:
    """Return ``board`` with ``side``'s counts replaced; the result is validated.

    :param board: The board to change.
    :param side: The side whose counts change.
    :param counts: The new counts.
    """
    if side is Side.WHITE:
        return replace(board, white=counts)
    return replace(board, black=counts)


def relocate(board: Board, side: Side, source: Point, target: Point) -> Board:
    """Move one of ``side``'s checkers from ``source`` to ``target``.

    A lone opponent checker on the target is hit and goes to the opponent's bar.
    Both sides change at once, so no half-moved board is ever validated.

    :param board: The board before the move.
    :param side: The side that moves.
    :param source: Where the checker starts, in the side's numbering.
    :param target: Where it lands, in the side's numbering.
    :return: The board after the move.
    """
    own, theirs = list(board.counts(side)), list(board.counts(side.opponent))
    own[source] -= 1
    own[target] += 1
    if target != OFF and theirs[opposite(target)] == 1:
        theirs[opposite(target)] = 0
        theirs[BAR] += 1
    if side is Side.WHITE:
        return Board(white=tuple(own), black=tuple(theirs), variant=board.variant)
    return Board(white=tuple(theirs), black=tuple(own), variant=board.variant)
