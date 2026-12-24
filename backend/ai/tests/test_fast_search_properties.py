"""Properties of the fast search (BG-48), on positions Hypothesis draws.

The fast search is checked against the reference search, as the fast move generator
is checked against the reference one: on drawn positions both value every play and
every position alike, within :data:`TOLERANCE`, and choose the same play. Small
positions, with one to three checkers a side, keep even a 2-ply reference search
quick; positions of any variant are searched at 1 ply. The cheaper evaluation the
fast search relies on is checked against BG-32's full one, bit for bit.
"""

import math
from collections.abc import Sequence
from typing import Final

import strategies
from ai_test_evaluators import PipEvaluator
from ai_test_search import first_best, position_of, small_positions
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from backgammon_ai.evaluators import HeuristicEvaluator, position_score
from backgammon_ai.policies.heuristic import features_from_counts, own_terms_from_counts
from backgammon_ai.search import (
    DEFAULT_TABLE_SIZE,
    Evaluator,
    Expectiminimax,
    FastExpectiminimax,
    TranspositionTable,
)
from backgammon_engine import Board, Dice, Side, legal_plays

TOLERANCE: Final = 1e-12
"""The largest difference allowed between the two searches' values, relative or
absolute (spec BG-48, Q004): the evaluators here give the same value for a position in
any batch, so the values are in fact equal to the last bit."""

EVALUATORS: Final = st.sampled_from([HeuristicEvaluator(), PipEvaluator()])

SLOW: Final = settings(
    max_examples=max(20, settings().max_examples // 5),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fifth of the profile's examples, at least twenty: searches 1 or 2 plies deep."""


def assert_same_values(
    found: Sequence[float | None], expected: Sequence[float | None]
) -> None:
    """Assert two searches' values agree: ``None`` alike, the rest within TOLERANCE."""
    assert [value is None for value in found] == [value is None for value in expected]
    for value, exact in zip(found, expected, strict=True):
        if value is not None and exact is not None:
            assert math.isclose(value, exact, rel_tol=TOLERANCE, abs_tol=TOLERANCE)


# --------------------------------------------------------- the cheaper evaluation


@given(drawn=strategies.boards(), side=strategies.sides)
def test_the_own_terms_are_those_of_the_full_evaluation(
    drawn: Board, side: Side
) -> None:
    mine, theirs = drawn.counts(side), drawn.counts(side.opponent)
    terms = features_from_counts(mine, theirs)

    assert own_terms_from_counts(mine, theirs) == (
        terms.points + terms.prime + terms.back + terms.borne_off + terms.bear_in
    )


@given(drawn=strategies.boards(), side=strategies.sides)
def test_the_two_sided_score_is_bg_47s_to_the_last_bit(
    drawn: Board, side: Side
) -> None:
    position = position_of(drawn, side)
    mover = features_from_counts(position.opponent, position.on_roll)
    other = features_from_counts(position.on_roll, position.opponent)
    own = other.points + other.prime + other.back + other.borne_off + other.bear_in

    assert position_score(position) == mover.total - own


# --------------------------------------------------- the fast search is the reference


@SLOW
@given(
    drawn=small_positions(),
    plies=st.integers(min_value=0, max_value=2),
    top_k=st.integers(min_value=1, max_value=8),
    evaluator=EVALUATORS,
    capacity=st.sampled_from([2, 64, DEFAULT_TABLE_SIZE]),
)
def test_the_fast_search_values_and_chooses_plays_as_the_reference_does(
    drawn: tuple[Board, Side, Dice],
    plies: int,
    top_k: int,
    evaluator: Evaluator,
    capacity: int,
) -> None:
    board, side, dice = drawn
    position = position_of(board, side)
    plays = legal_plays(board, side, dice)
    reference = Expectiminimax(evaluator, top_k=top_k, variant=board.variant)
    fast = FastExpectiminimax(evaluator, top_k=top_k, variant=board.variant)

    found = fast.play_values(
        position, plays, plies=plies, table=TranspositionTable(capacity)
    )
    expected = reference.play_values(position, plays, plies=plies)

    assert_same_values(found, expected)
    assert first_best(found) == first_best(expected)


@SLOW
@given(
    drawn=small_positions(),
    plies=st.integers(min_value=0, max_value=2),
    evaluator=EVALUATORS,
)
def test_the_fast_search_values_positions_as_the_reference_does(
    drawn: tuple[Board, Side, Dice], plies: int, evaluator: Evaluator
) -> None:
    board, side, _ = drawn
    position = position_of(board, side)

    found = FastExpectiminimax(evaluator, variant=board.variant).position_value(
        position, plies=plies
    )
    expected = Expectiminimax(evaluator, variant=board.variant).position_value(
        position, plies=plies
    )

    assert math.isclose(found, expected, rel_tol=TOLERANCE, abs_tol=TOLERANCE)


@SLOW
@given(
    drawn=strategies.with_rolls(strategies.dice_rolls),
    top_k=st.integers(min_value=1, max_value=8),
)
def test_at_1_ply_the_fast_search_is_the_reference_on_any_position(
    drawn: tuple[Board, Side, Dice], top_k: int
) -> None:
    board, side, dice = drawn
    plays = legal_plays(board, side, dice)
    assume(len(plays) > 1)
    position = position_of(board, side)
    evaluator = HeuristicEvaluator()

    found = FastExpectiminimax(
        evaluator, top_k=top_k, variant=board.variant
    ).play_values(position, plays, plies=1)
    expected = Expectiminimax(
        evaluator, top_k=top_k, variant=board.variant
    ).play_values(position, plays, plies=1)

    assert_same_values(found, expected)
    assert first_best(found) == first_best(expected)
