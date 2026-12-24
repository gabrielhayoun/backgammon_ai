"""Properties of the heuristic bot, on positions Hypothesis draws.

Boards and positions come from the engine tests' strategies (``strategies``), which
also draw variants with fewer than 15 checkers a side.
"""

import random
from typing import Final

import strategies
from ai_test_matches import FIVE_POINTS, SeededDice, play_match
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policies.heuristic import HeuristicPolicy, features, shots
from backgammon_ai.policies.race import in_contact
from backgammon_engine import (
    POINTS,
    Board,
    Dice,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Side,
    apply_play,
    flip,
    legal_plays,
    pip_count,
)

POLICY = HeuristicPolicy()


def play_request(board: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``board``, in a money game."""
    settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=board.variant
    )
    state = MatchState(
        settings=settings,
        phase=Phase.AWAITING_PLAY,
        game=GameState(board=board, turn=side, dice=dice),
        game_number=1,
    )
    return DecisionRequest(
        state=state,
        options=frozenset({Action.PLAY}),
        plays=legal_plays(board, side, dice),
    )


@given(board=strategies.boards(), side=strategies.sides)
def test_the_terms_keep_their_signs_and_their_modes(board: Board, side: Side) -> None:
    terms = features(board, side)

    assert terms.contact is in_contact(board.white, board.black)
    assert terms.race == pip_count(board, side.opponent) - pip_count(board, side)
    assert terms.blots <= 0
    assert terms.back <= 0
    assert terms.bear_in <= 0
    assert terms.points >= 0
    assert terms.prime >= 0
    assert terms.borne_off >= 0
    if terms.contact:
        assert terms.bear_in == 0
    else:
        assert (terms.blots, terms.points, terms.prime, terms.back, terms.bar) == (
            (0,) * 5
        )


@given(board=strategies.boards(), side=strategies.sides)
def test_the_evaluation_does_not_depend_on_the_sides_colour(
    board: Board, side: Side
) -> None:
    assert features(flip(board), side.opponent) == features(board, side)


@given(board=strategies.boards(), side=strategies.sides)
def test_shots_count_rolls_on_blots_only(board: Board, side: Side) -> None:
    counts = board.counts(side)
    for point in POINTS:
        found = shots(board, side, point)

        assert 0 <= found <= 36
        assert found == shots(flip(board), side.opponent, point)
        if counts[point] != 1:
            assert found == 0


@given(drawn=strategies.with_rolls(strategies.dice_rolls))
def test_it_always_names_one_of_the_plays_and_answers_the_same_way(
    drawn: tuple[Board, Side, Dice],
) -> None:
    request = play_request(*drawn)
    assume(len(request.plays) > 1)

    play_id = POLICY.choose_play(request)

    assert 0 <= play_id < len(request.plays)
    assert POLICY.choose_play(request) == play_id


@given(drawn=strategies.with_rolls(strategies.dice_rolls))
def test_it_plays_the_first_play_the_evaluation_scores_highest(
    drawn: tuple[Board, Side, Dice],
) -> None:
    board, side, _ = drawn
    request = play_request(*drawn)
    totals = [
        features(apply_play(board, side, play), side).total for play in request.plays
    ]

    assert POLICY.choose_play(request) == totals.index(max(totals))


MATCHES: Final = settings(
    max_examples=max(5, settings().max_examples // 40),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fortieth of the profile's examples: whole matches."""


@MATCHES
@given(dice=st.integers(0, 2**32), seed=st.integers(0, 2**32))
def test_its_matches_against_random_and_against_itself_always_end(
    dice: int, seed: int
) -> None:
    random_bot = RandomPolicy(random.Random(seed))  # noqa: S311 - reproducible play
    against_random = play_match(POLICY, random_bot, dice=SeededDice(dice))
    against_itself = play_match(
        POLICY, POLICY, dice=SeededDice(dice), settings=FIVE_POINTS
    )

    for final in (against_random, against_itself):
        assert final.phase is Phase.MATCH_OVER
        assert final.winner is not None
