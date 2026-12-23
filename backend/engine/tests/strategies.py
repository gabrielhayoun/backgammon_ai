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
from backgammon_engine.dice import DIE_FACES, Dice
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

faces = st.sampled_from(DIE_FACES)
"""Any face of a die."""

dice_rolls = st.builds(Dice, faces, faces)
"""Any roll, doubles included."""

non_double_rolls = st.lists(faces, min_size=2, max_size=2, unique=True).map(
    lambda pair: Dice(pair[0], pair[1])
)
"""Any roll that is not a double."""

double_rolls = faces.map(lambda face: Dice(face, face))
"""Any double."""

MOVER_AREAS: Final = (
    (*POINTS, OFF),
    (*POINTS[:6], OFF),
    (*POINTS[:9], OFF),
)
"""Where the side to move stacks the checkers that are not on its bar: anywhere;
bearing off (the home board and the tray); or nearly home, with checkers still on
points 7 to 9."""

ON_THE_BAR: Final = (0, 0, 0, 1, 2)
"""How many checkers the side to move may have on its bar: none most of the time."""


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


def stacks(
    checkers: int, over: Sequence[int], most: int = 8
) -> st.SearchStrategy[Counts]:
    """Stack ``checkers`` checkers on a few of the slots listed in ``over``.

    Stacks make closed points and empty points both common, as in real games.

    :param checkers: How many checkers to place.
    :param over: The slots they may go to.
    :param most: The most slots they may occupy.
    :return: A strategy for one side's 26 counts.
    """
    chosen = st.lists(st.sampled_from(over), min_size=1, max_size=most, unique=True)
    return chosen.flatmap(lambda chosen_slots: spread(checkers, chosen_slots))


RUNNER_REACH: Final = 12
"""How far a runner can go with one roll that is not a double: 6 + 6 pips."""


@st.composite
def positions(draw: st.DrawFn) -> tuple[Board, Side]:
    """Draw a valid board and the side to move, shaped to reach every move rule.

    The side to move may have checkers on its bar (see :data:`ON_THE_BAR`). Its other
    checkers are either stacked in one of :data:`MOVER_AREAS`, which makes bearing
    off and coming home frequent, or form a runner position: one free checker on any
    point, the others waiting on the ace point or in the tray, where they cannot
    move while the runner is outside the home board. The opponent stacks its
    checkers on free slots, in front of the runner if there is one, which closes
    points and leaves blots; runner positions therefore often allow only one die, or
    none. The variant is standard backgammon or a generated one with 1 to 15
    checkers a side.

    :return: The board and the side to move.
    """
    variant = draw(any_variant)
    on_bar = min(draw(st.sampled_from(ON_THE_BAR)), variant.checkers_per_side)
    rest = variant.checkers_per_side - on_bar
    if rest > 0 and draw(st.booleans()):
        runner = draw(st.sampled_from(POINTS))
        mover = list(draw(spread(rest - 1, (1, OFF))))
        mover[runner] += 1
        ahead = range(max(1, runner - RUNNER_REACH), runner)
    else:
        mover = list(draw(stacks(rest, draw(st.sampled_from(MOVER_AREAS)))))
        ahead = range(1, BAR)
    mover[BAR] += on_bar
    free = [*(opposite(Point(point)) for point in ahead if mover[point] == 0), BAR, OFF]
    opponent = draw(stacks(variant.checkers_per_side, free, most=12))
    side = draw(sides)
    if side is Side.WHITE:
        return Board(white=tuple(mover), black=opponent, variant=variant), side
    return Board(white=opponent, black=tuple(mover), variant=variant), side


def with_rolls(
    rolls: st.SearchStrategy[Dice],
) -> st.SearchStrategy[tuple[Board, Side, Dice]]:
    """Draw a position from :func:`positions` and a roll from ``rolls``.

    :param rolls: The rolls to draw from, such as :data:`dice_rolls`.
    :return: A strategy for the board, the side to move and its roll.
    """
    return st.tuples(positions(), rolls).map(
        lambda drawn: (drawn[0][0], drawn[0][1], drawn[1])
    )


@st.composite
def one_die_positions(draw: st.DrawFn) -> tuple[Board, Side, Dice]:
    """Draw a runner position and a roll with which the runner can use one die at most.

    The runner stands on point 13 or higher, so no roll brings it home, and the
    side's other checkers wait on the ace point or in the tray, so they cannot move.
    The opponent closes the point the runner would reach with both dice and, half of
    the time each, the points it would reach with the higher or with the lower die:
    the runner can then use either die, only the higher, only the lower, or none.

    :return: A standard board, the side to move and its roll, never a double.
    """
    dice = draw(non_double_rolls)
    higher, lower = max(dice.first, dice.second), min(dice.first, dice.second)
    runner = draw(st.sampled_from(POINTS[12:]))
    closed = {runner - higher - lower}
    if draw(st.booleans()):
        closed.add(runner - higher)
    if draw(st.booleans()):
        closed.add(runner - lower)
    checkers = STANDARD.checkers_per_side
    mover = list(draw(spread(checkers - 1, (1, OFF))))
    mover[runner] += 1
    opponent = list(draw(spread(checkers - 2 * len(closed), (BAR, OFF))))
    for point in closed:
        opponent[opposite(Point(point))] = 2
    side = draw(sides)
    if side is Side.WHITE:
        return Board(white=tuple(mover), black=tuple(opponent)), side, dice
    return Board(white=tuple(opponent), black=tuple(mover)), side, dice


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
