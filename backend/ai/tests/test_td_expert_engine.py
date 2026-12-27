"""The fast shots and escapes against the engine's ``legal_plays`` (BG-87, Q003).

For positions from real games, each side in turn rolls all 21 distinct rolls through
the engine's move generator, and the roll counts as a hit if some legal play puts a
checker of the other side on the bar, and as an escape if some legal play moves the
rearmost checker from its point past the other side's made points in front of it, in
that side's home and outer boards (a path of the play's moves, followed move by move).
The fast bit-mask count must match.

Escapes match exactly. Hits match but for one rule, which the count does not model: a
player must use both dice when any play can, so a hit with one die is illegal when the
other die can then not be played and another play uses both. The fast count then says
"hit" and the engine says "no": it can only over-count, never under-count. The rate of
agreement is asserted, and recorded in the spec (BG-87, Q003).
"""

import random
from collections.abc import Sequence
from typing import Final

import numpy as np
import pytest

from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import Position, child, points_won
from backgammon_ai.search.rolls import ROLLS
from backgammon_ai.td import position_counts, shots_and_escapes
from backgammon_engine import STANDARD, Board, CheckerMove, Counts, Side, legal_plays

START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)
OUTER: Final = 13
"""The first point, in the mover's numbering, of the target's home and outer boards."""
GREEDY_AGREEMENT: Final = 0.995
"""The share of side-views of greedy games whose exposure the fast count gets right."""
RANDOM_AGREEMENT: Final = 0.985
"""The same for random games, whose positions are wilder: more bars, more bear-offs."""


def games(seed: int, count: int, *, greedy: bool) -> list[Position]:
    """Return every position of ``count`` seeded games, before each move.

    :param greedy: Whether each side plays the play the heuristic evaluator likes
        best (positions like a real game's), or a random legal play (wilder ones).
    """
    source = random.Random(seed)  # noqa: S311 - reproducible games
    evaluator = HeuristicEvaluator()
    positions: list[Position] = []
    for _ in range(count):
        position = START
        for _ in range(300):
            dice = ROLLS[source.randrange(len(ROLLS))].dice
            board = Board(white=position.on_roll, black=position.opponent)
            plays = legal_plays(board, Side.WHITE, dice)
            positions.append(position)
            children = [child(position, play) for play in plays]
            won = [points_won(after) for after in children]
            if greedy and len(plays) > 1 and not any(won):
                values = evaluator.evaluate(children)
                chosen = min(range(len(children)), key=values.__getitem__)
            elif greedy and any(won):
                chosen = won.index(max(won))
            else:
                chosen = source.randrange(len(children))
            if won[chosen]:
                break
            position = children[chosen]
    return positions


def reachable(moves: Sequence[CheckerMove], start: int) -> set[int]:
    """Return every point a checker can end on by following ``moves`` from ``start``."""
    ends: set[int] = set()

    def follow(here: int, used: frozenset[int]) -> None:
        for index, move in enumerate(moves):
            if index not in used and move.from_point == here:
                ends.add(move.to_point)
                follow(move.to_point, used | {index})

    follow(start, frozenset())
    return ends


def exact(mover: Counts, target: Counts) -> tuple[float, float]:
    """Return the share of rolls that hit and that escape, by the engine's plays."""
    board = Board(white=mover, black=target)
    occupied = [point for point in range(1, 26) if mover[point] > 0]
    rearmost = max(occupied) if occupied else 0
    ahead = [
        point
        for point in range(OUTER, 25)
        if point < rearmost and target[25 - point] >= 2
    ]
    first = min(ahead) if ahead else None
    hits = escapes = 0
    for roll in ROLLS:
        plays = legal_plays(board, Side.WHITE, roll.dice)
        hit = any(move.hit for play in plays for move in play.moves)
        escaped = first is None or any(
            end < first for play in plays for end in reachable(play.moves, rearmost)
        )
        hits += roll.ways * hit
        escapes += roll.ways * escaped
    return hits / 36, escapes / 36


def compare(positions: Sequence[Position]) -> tuple[int, int, int, int]:
    """Return the side-views compared, and the mismatches of hits, of escapes, and
    those in which the fast count is below the engine's."""
    counts = position_counts(positions)
    exposure, escapes = shots_and_escapes(counts)
    views = hit_misses = escape_misses = under = 0
    for index, position in enumerate(positions):
        for side, (mover, target) in enumerate(
            (
                (position.on_roll, position.opponent),
                (position.opponent, position.on_roll),
            )
        ):
            hits, escaped = exact(mover, target)
            fast_hits = exposure[index, 1 - side]
            views += 1
            hit_misses += abs(fast_hits - hits) > 1e-12
            under += fast_hits < hits - 1e-12
            escape_misses += abs(escapes[index, side] - escaped) > 1e-12
    return views, int(hit_misses), int(escape_misses), int(under)


def sample(positions: list[Position], seed: int, size: int) -> list[Position]:
    """Return ``size`` positions drawn without repeats, in a seeded order."""
    return random.Random(seed).sample(positions, size)  # noqa: S311


def test_greedy_games_agree_with_the_engine() -> None:
    views, hit_misses, escape_misses, under = compare(
        sample(games(3, 60, greedy=True), 3, 500)
    )

    assert views == 1000
    assert escape_misses == 0
    assert under == 0
    assert 1 - hit_misses / views >= GREEDY_AGREEMENT


def test_random_games_agree_with_the_engine() -> None:
    views, hit_misses, escape_misses, under = compare(
        sample(games(1, 60, greedy=False), 1, 500)
    )

    assert views == 1000
    assert escape_misses == 0
    assert under == 0
    assert 1 - hit_misses / views >= RANDOM_AGREEMENT


def test_a_hit_that_leaves_the_other_die_unplayable_is_the_known_over_count() -> None:
    # 1-5: the 1 hits the blot on 3 from the 4, but then no 5 can be played, and the one
    # play that uses both dice, 24-23-18, does not hit. The engine says no.
    mover = np.zeros(26, dtype=int)
    mover[[2, 4, 5, 6, 24]] = (3, 3, 4, 3, 2)
    target = np.zeros(26, dtype=int)
    target[[3, 4, 5, 6, 8, 22, 24]] = (3, 2, 2, 3, 2, 1, 2)
    position = Position(tuple(mover.tolist()), tuple(target.tolist()))

    fast = shots_and_escapes(position_counts([position]))[0][0, 1]
    hits, _ = exact(position.on_roll, position.opponent)

    assert fast - hits == pytest.approx(2 / 36)
    assert fast > hits
