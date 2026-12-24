"""Properties of the search, on positions Hypothesis draws.

The brute force below computes a 1-ply expectiminimax straight from its definition,
on the engine's own boards: every one of the 36 ordered rolls, each worth 1/36, the
engine's ``apply_play`` for every play and reply, and its ``win_level`` for finished
games. The search must agree with it. It is slow, so it runs on small positions,
with at most three checkers a side, and on a fraction of the profile's examples.
"""

import math
import pickle
from typing import Final

import strategies
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import (
    Evaluator,
    Expectiminimax,
    Position,
    SearchPolicy,
    child,
    points_won,
)
from backgammon_engine import (
    DIE_FACES,
    OFF,
    SLOTS,
    Board,
    Dice,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Play,
    Side,
    Variant,
    VariantName,
    apply_play,
    counts_from,
    legal_plays,
    win_level,
)

EVALUATOR: Final = HeuristicEvaluator()

SLOW: Final = settings(
    max_examples=max(20, settings().max_examples // 5),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fifth of the profile's examples, at least twenty: searches at 1 ply."""


def position_of(board: Board, side: Side) -> Position:
    """Return ``board`` seen by ``side``, on roll."""
    return Position(on_roll=board.counts(side), opponent=board.counts(side.opponent))


def play_request(board: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``board``, in a money game."""
    match_settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=board.variant
    )
    state = MatchState(
        settings=match_settings,
        phase=Phase.AWAITING_PLAY,
        game=GameState(board=board, turn=side, dice=dice),
        game_number=1,
    )
    return DecisionRequest(
        state=state,
        options=frozenset({Action.PLAY}),
        plays=legal_plays(board, side, dice),
    )


@st.composite
def small_variants(draw: st.DrawFn) -> Variant:
    """Draw a variant with one to three checkers a side."""
    checkers = draw(st.integers(min_value=1, max_value=3))
    return Variant(
        name=VariantName("small"),
        start_layout=counts_from({6: checkers}),
        checkers_per_side=checkers,
    )


def small_positions() -> st.SearchStrategy[tuple[Board, Side, Dice]]:
    """Draw a board of a small variant, the side to move and its roll."""
    return st.tuples(
        strategies.boards(variant=small_variants()),
        strategies.sides,
        strategies.dice_rolls,
    )


# ------------------------------------------------------------ the brute force


def won(board: Board, side: Side) -> bool:
    """Tell whether ``side`` has borne off every checker."""
    return board.counts(side)[OFF] == board.variant.checkers_per_side


def brute_force(
    evaluator: Evaluator, board: Board, side: Side, plays: tuple[Play, ...]
) -> list[float]:
    """Return each play's 1-ply value for ``side``, by the definition, on boards."""
    values = []
    for play in plays:
        after = apply_play(board, side, play)
        if won(after, side):
            values.append(float(win_level(after, side).multiplier))
            continue
        opponent = side.opponent
        expected = 0.0
        for first in DIE_FACES:
            for second in DIE_FACES:
                best = -math.inf
                for reply in legal_plays(after, opponent, Dice(first, second)):
                    final = apply_play(after, opponent, reply)
                    if won(final, opponent):
                        value = float(win_level(final, opponent).multiplier)
                    else:
                        (mine,) = evaluator.evaluate([position_of(final, side)])
                        value = -mine
                    best = max(best, value)
                expected += best / 36
        values.append(-expected)
    return values


@SLOW
@given(drawn=small_positions())
def test_at_1_ply_with_every_play_searched_the_search_is_expectiminimax(
    drawn: tuple[Board, Side, Dice],
) -> None:
    board, side, dice = drawn
    request = play_request(board, side, dice)
    plays = request.plays

    search = Expectiminimax(EVALUATOR, top_k=len(plays), variant=board.variant)

    searched = search.play_values(position_of(board, side), plays, plies=1)
    expected = brute_force(EVALUATOR, board, side, plays)
    choice = SearchPolicy(EVALUATOR, plies=1, top_k=len(plays)).choose_play(request)

    assert all(value is not None for value in searched)
    for value, exact in zip(searched, expected, strict=True):
        assert value is not None
        assert math.isclose(value, exact, rel_tol=1e-12, abs_tol=1e-12)
    assert expected[choice] >= max(expected) - 1e-12


# ------------------------------------------------------- legal and deterministic


@SLOW
@given(drawn=small_positions(), top_k=st.integers(min_value=1, max_value=8))
def test_the_choice_is_legal_and_the_same_every_time_and_in_every_copy(
    drawn: tuple[Board, Side, Dice], top_k: int
) -> None:
    request = play_request(*drawn)
    policy = SearchPolicy(EVALUATOR, plies=1, top_k=top_k)
    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made

    choice = policy.choose_play(request)

    assert 0 <= choice < len(request.plays)
    assert policy.choose_play(request) == choice
    assert copy.choose_play(request) == choice


@SLOW
@given(drawn=small_positions(), top_k=st.integers(min_value=1, max_value=8))
def test_the_filter_searches_the_k_best_plays_at_0_plies(
    drawn: tuple[Board, Side, Dice], top_k: int
) -> None:
    board, side, dice = drawn
    position = position_of(board, side)
    plays = legal_plays(board, side, dice)

    search = Expectiminimax(EVALUATOR, top_k=top_k, variant=board.variant)

    zero = search.play_values(position, plays, plies=0)
    one = search.play_values(position, plays, plies=1)

    found = [value for value in zero if value is not None]
    ranked = sorted(range(len(plays)), key=lambda play_id: (-found[play_id], play_id))
    kept = [play_id for play_id, value in enumerate(one) if value is not None]
    assert len(found) == len(plays)
    assert kept == sorted(ranked[:top_k])


@given(drawn=strategies.with_rolls(strategies.dice_rolls))
def test_at_0_plies_the_choice_is_the_first_best_0_ply_value(
    drawn: tuple[Board, Side, Dice],
) -> None:
    board, side, _ = drawn
    request = play_request(*drawn)
    assume(len(request.plays) > 1)
    position = position_of(board, side)

    values = [
        float(points_won(after))
        if points_won(after)
        else -EVALUATOR.evaluate([after])[0]
        for after in (child(position, play) for play in request.plays)
    ]

    assert SearchPolicy(EVALUATOR, plies=0).choose_play(request) == values.index(
        max(values)
    )


# ----------------------------------------------------- children and results


@given(drawn=strategies.with_rolls(strategies.dice_rolls))
def test_a_child_holds_the_counts_of_the_engines_board_after_the_play(
    drawn: tuple[Board, Side, Dice],
) -> None:
    board, side, dice = drawn
    position = position_of(board, side)

    for play in legal_plays(board, side, dice):
        after = apply_play(board, side, play)
        assert child(position, play) == position_of(after, side.opponent)


@st.composite
def finished_boards(draw: st.DrawFn) -> tuple[Board, Side]:
    """Draw a board on which one side has borne off every checker, and that side."""
    variant = draw(strategies.any_variant)
    loser = draw(strategies.spread(variant.checkers_per_side, strategies.SLOT_ORDER))
    winner = tuple(
        variant.checkers_per_side if slot == OFF else 0 for slot in range(SLOTS)
    )
    side = draw(strategies.sides)
    if side is Side.WHITE:
        return Board(white=winner, black=loser, variant=variant), side
    return Board(white=loser, black=winner, variant=variant), side


@given(finished=finished_boards())
def test_a_finished_game_scores_the_engines_level(finished: tuple[Board, Side]) -> None:
    board, winner = finished

    after_the_last_play = position_of(board, winner.opponent)

    assert points_won(after_the_last_play) == win_level(board, winner).multiplier


@given(board=strategies.boards(), side=strategies.sides)
def test_a_game_goes_on_while_the_side_that_played_has_a_checker_left(
    board: Board, side: Side
) -> None:
    assume(not won(board, side))

    assert points_won(position_of(board, side.opponent)) == 0
