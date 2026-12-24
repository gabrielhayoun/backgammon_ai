"""The evaluators: BG-32's heuristic and BG-33's PubEval behind the search's contract.

Each evaluator values a position for its side on roll, as a cubeless equity
(spec BG-47, Q001). The heuristic's value is a calibrated transform of a two-sided
score (Q002); PubEval's, a transform of its score that keeps its choices at 0 plies
(Q003).
"""

import math
import pickle
from typing import Final

import pytest
import strategies
from ai_test_matches import board
from hypothesis import assume, given

from backgammon_ai.decisions import Action, DecisionRequest
from backgammon_ai.evaluators import (
    HeuristicEvaluator,
    PubEvalEvaluator,
    position_score,
    pubeval_array,
)
from backgammon_ai.evaluators import heuristic as heuristic_module
from backgammon_ai.evaluators import pubeval as pubeval_module
from backgammon_ai.policies import PubEvalPolicy
from backgammon_ai.policies.heuristic import features, features_from_counts
from backgammon_ai.policies.pubeval import is_race, pubeval_position, pubeval_score
from backgammon_ai.search import Position, SearchPolicy, child
from backgammon_engine import (
    STANDARD,
    Board,
    Dice,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Side,
    counts_from,
    flip,
    legal_plays,
)

HEURISTIC: Final = HeuristicEvaluator()
PUBEVAL: Final = PubEvalEvaluator()


def after_play_by(position: Board, side: Side) -> Position:
    """Return ``position`` once ``side`` has played: its opponent on roll."""
    return Position(
        on_roll=position.counts(side.opponent), opponent=position.counts(side)
    )


def play_request(position: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``position``, in a money game."""
    settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=position.variant
    )
    state = MatchState(
        settings=settings,
        phase=Phase.AWAITING_PLAY,
        game=GameState(board=position, turn=side, dice=dice),
        game_number=1,
    )
    return DecisionRequest(
        state=state,
        options=frozenset({Action.PLAY}),
        plays=legal_plays(position, side, dice),
    )


# ------------------------------------------------- the heuristic on counts (BG-32)


@given(drawn=strategies.boards(), side=strategies.sides)
def test_the_heuristic_on_counts_is_the_heuristic_on_the_board(
    drawn: Board, side: Side
) -> None:
    assert features_from_counts(
        drawn.counts(side), drawn.counts(side.opponent)
    ) == features(drawn, side)


# --------------------------------------------------------- the two-sided score

START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)


def test_the_start_scores_nothing_either_way() -> None:
    # The side that has just played: 10 pips of made points, minus 6 for its back
    # checkers, and no race; the opponent's own terms are the same.
    assert position_score(START) == 0


def test_a_race_lead_and_borne_off_checkers_count_for_the_side_that_played() -> None:
    # White, which has just played, has borne off 2 of 15 checkers: 12 pips ahead
    # and 4 pips for the tray; both sides waste 2 pips on the empty 4- and 5-points.
    race = after_play_by(board({6: 13, 0: 2}, {6: 15}), Side.WHITE)

    assert position_score(race) == 16


def test_the_opponents_own_terms_count_against_the_side_that_played() -> None:
    # Black, about to roll, has made its 24-, 8-, 6- and 5-points (1, 3, 6 and 7
    # pips), its 6- and 5-points make a 2-point prime in front of White's back
    # checkers (1 pip), and its two back checkers cost 6: its own terms are worth
    # 12 pips, which White's score loses.
    black = {24: 2, 13: 4, 8: 3, 6: 4, 5: 2}
    position = after_play_by(board({24: 2, 13: 5, 8: 3, 6: 5}, black), Side.WHITE)
    mover = features_from_counts(position.opponent, position.on_roll)

    assert position_score(position) == mover.total - 12


@given(drawn=strategies.boards(), side=strategies.sides)
def test_the_score_is_the_movers_evaluation_minus_the_opponents_own_terms(
    drawn: Board, side: Side
) -> None:
    mover = features(drawn, side)
    other = features(drawn, side.opponent)
    own = other.points + other.prime + other.back + other.borne_off + other.bear_in

    assert position_score(after_play_by(drawn, side)) == pytest.approx(
        mover.total - own, abs=1e-9
    )


# -------------------------------------------------------- the heuristic equity


def test_the_side_on_roll_is_the_favourite_in_an_even_position() -> None:
    (value,) = HEURISTIC.evaluate([START])

    expected = math.tanh(heuristic_module.ROLL_VALUE / (2 * heuristic_module.SCALE))
    assert value == pytest.approx(expected)
    assert 0 < value < 0.1


@given(drawn=strategies.boards(), side=strategies.sides)
def test_the_equity_is_a_calibrated_chance_of_winning(drawn: Board, side: Side) -> None:
    position = after_play_by(drawn, side)
    score = position_score(position)

    (value,) = HEURISTIC.evaluate([position])

    win = 1 / (
        1 + math.exp(-(score - heuristic_module.ROLL_VALUE) / heuristic_module.SCALE)
    )
    assert -1 <= value <= 1
    assert value == pytest.approx(1 - 2 * win, abs=1e-9)


def test_the_equity_falls_as_the_side_that_played_gets_ahead() -> None:
    behind = after_play_by(board({6: 15}, {6: 13, 0: 2}), Side.WHITE)
    level = after_play_by(board({6: 15}, {6: 15}), Side.WHITE)
    ahead = after_play_by(board({6: 13, 0: 2}, {6: 15}), Side.WHITE)

    values = HEURISTIC.evaluate([behind, level, ahead])

    assert values[0] > values[1] > values[2]


def test_a_batch_keeps_its_order_and_may_be_empty() -> None:
    positions = [
        after_play_by(board({6: 15}, {6: 13, 0: 2}), Side.WHITE),
        START,
    ]

    assert list(HEURISTIC.evaluate(positions)) == [
        HEURISTIC.evaluate([position])[0] for position in positions
    ]
    assert list(HEURISTIC.evaluate([])) == []


# ------------------------------------------------------------------- PubEval


@given(drawn=strategies.boards(), side=strategies.sides)
def test_pubevals_array_on_counts_is_the_references_on_the_board(
    drawn: Board, side: Side
) -> None:
    assert pubeval_array(after_play_by(drawn, side)) == pubeval_position(drawn, side)


@given(drawn=strategies.boards(), side=strategies.sides)
def test_pubevals_equity_falls_as_its_score_rises(drawn: Board, side: Side) -> None:
    position = after_play_by(drawn, side)
    array = pubeval_array(position)
    score = pubeval_score(array, race=is_race(array))

    (value,) = PUBEVAL.evaluate([position])

    assert value == pytest.approx(
        math.tanh((pubeval_module.CENTRE - score) / (2 * pubeval_module.SCALE))
    )


@given(drawn=strategies.with_rolls(strategies.dice_rolls))
def test_at_0_plies_the_pubeval_search_plays_as_pubeval_unless_contact_breaks(
    drawn: tuple[Board, Side, Dice],
) -> None:
    position, side, _ = drawn
    request = play_request(*drawn)
    assume(len(request.plays) > 1)
    before = Position(position.counts(side), position.counts(side.opponent))
    race_before = is_race(pubeval_position(position, side))
    assume(
        all(
            is_race(pubeval_array(child(before, play))) == race_before
            for play in request.plays
        )
    )

    search = SearchPolicy(PUBEVAL, plies=0)

    assert search.choose_play(request) == PubEvalPolicy().choose_play(request)


def test_an_unfinished_variant_position_is_valued_too() -> None:
    # PubEval was made for 15 checkers; its array and score take any number.
    position = Position(counts_from({6: 3}), counts_from({1: 1, 0: 2}))

    (value,) = PUBEVAL.evaluate([position])

    assert -1 < value < 1


# ---------------------------------------------------------------- the values


@pytest.mark.parametrize("evaluator", [HEURISTIC, PUBEVAL])
def test_an_evaluator_keeps_no_state_and_pickles(
    evaluator: HeuristicEvaluator | PubEvalEvaluator,
) -> None:
    positions = [START, after_play_by(flip(board({6: 13, 0: 2}, {6: 15})), Side.BLACK)]
    copy = pickle.loads(pickle.dumps(evaluator))  # noqa: S301 - bytes this test made

    assert not hasattr(evaluator, "__dict__")
    assert type(evaluator).__slots__ == ()
    assert list(copy.evaluate(positions)) == list(evaluator.evaluate(positions))
