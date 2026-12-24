"""The search: the roll table, positions and their children, and expectiminimax.

The evaluators come from ``ai_test_evaluators``: a constant one, which leaves only
finished games to tell plays apart, so that a test can work the values out by hand,
and one that counts pips.
"""

import math
from collections.abc import Sequence
from fractions import Fraction
from typing import Final, override

import pytest
from ai_test_evaluators import ConstantEvaluator, PipEvaluator
from ai_test_matches import board

from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.search.evaluator import Evaluator, Position
from backgammon_ai.search.expectiminimax import (
    DEFAULT_TOP_K,
    Expectiminimax,
    check_settings,
    child,
    points_won,
)
from backgammon_ai.search.rolls import ORDERED_ROLLS, ROLLS, Roll
from backgammon_engine import (
    DIE_FACES,
    STANDARD,
    Board,
    CheckerMove,
    Dice,
    DieFace,
    Play,
    Point,
    Side,
    Variant,
    VariantName,
    counts_from,
    legal_plays,
    starting_board,
)

WHITE: Final = Side.WHITE


def position_of(position: Board, side: Side = WHITE) -> Position:
    """Return ``position`` seen by ``side``, on roll."""
    return Position(
        on_roll=position.counts(side), opponent=position.counts(side.opponent)
    )


def move(source: int, target: int, die: DieFace, *, hit: bool = False) -> CheckerMove:
    """Return the move of a checker from ``source`` to ``target`` with ``die``."""
    return CheckerMove(
        from_point=Point(source), to_point=Point(target), die=die, hit=hit
    )


# --------------------------------------------------------------------- the rolls


def test_there_are_21_rolls_each_pair_of_faces_once() -> None:
    faces = [tuple(sorted((roll.dice.first, roll.dice.second))) for roll in ROLLS]

    assert len(ROLLS) == 21
    assert sorted(faces) == [
        (low, high) for low in DIE_FACES for high in DIE_FACES if low <= high
    ]


def test_a_double_counts_once_and_any_other_roll_twice() -> None:
    for roll in ROLLS:
        assert roll.ways == (1 if roll.dice.is_double else 2)


def test_the_weights_sum_to_one() -> None:
    assert sum(roll.ways for roll in ROLLS) == ORDERED_ROLLS == 36
    assert sum(Fraction(roll.ways, ORDERED_ROLLS) for roll in ROLLS) == 1
    assert math.fsum(roll.weight for roll in ROLLS) == 1.0


def test_the_rolls_come_in_a_fixed_order_from_1_1_to_6_6() -> None:
    assert ROLLS[0] == Roll(dice=Dice(1, 1), ways=1)
    assert ROLLS[1] == Roll(dice=Dice(1, 2), ways=2)
    assert ROLLS[6] == Roll(dice=Dice(2, 2), ways=1)
    assert ROLLS[-1] == Roll(dice=Dice(6, 6), ways=1)


def test_a_weight_is_the_share_of_the_36_ordered_rolls() -> None:
    assert Roll(dice=Dice(3, 3), ways=1).weight == 1 / 36
    assert Roll(dice=Dice(5, 2), ways=2).weight == 2 / 36


# --------------------------------------------------------- positions and children

START: Final = position_of(starting_board())


def test_a_position_names_the_side_on_roll_first() -> None:
    position = position_of(board({24: 1, 0: 14}, {6: 15}))

    assert position.on_roll == counts_from({24: 1, 0: 14})
    assert position.opponent == counts_from({6: 15})
    assert position == (position.on_roll, position.opponent)


def test_a_child_is_seen_by_the_next_side_on_roll() -> None:
    after = child(START, Play((move(13, 7, 6), move(8, 7, 1))))

    assert after.opponent == counts_from({24: 2, 13: 4, 8: 2, 7: 2, 6: 5})
    assert after.on_roll == STANDARD.start_layout


def test_a_hit_sends_the_opposing_checker_to_its_bar() -> None:
    position = position_of(board({8: 1, 0: 14}, {20: 1, 0: 14}))

    after = child(position, Play((move(8, 5, 3, hit=True),)))

    assert after.opponent == counts_from({5: 1, 0: 14})
    assert after.on_roll == counts_from({25: 1, 0: 14})


def test_bearing_off_moves_a_checker_to_the_tray() -> None:
    position = position_of(board({2: 1, 0: 14}, {24: 15}))

    after = child(position, Play((move(2, 0, 6),)))

    assert after.opponent == counts_from({0: 15})


def test_the_empty_play_only_hands_the_roll_over() -> None:
    position = position_of(board({6: 15}, {5: 15}))

    assert child(position, Play(())) == Position(
        on_roll=position.opponent, opponent=position.on_roll
    )


# --------------------------------------------------------------- finished games


def finished(winner: dict[int, int], loser: dict[int, int]) -> Position:
    """Return the position after the winner's last play: the loser on roll."""
    return Position(on_roll=counts_from(loser), opponent=counts_from(winner))


def test_a_game_in_progress_is_worth_nothing_yet() -> None:
    assert points_won(START) == 0
    assert points_won(finished({0: 14, 1: 1}, {6: 15})) == 0


@pytest.mark.parametrize(
    ("loser", "points"),
    [
        ({0: 1, 18: 14}, 1),  # the loser has borne off a checker: a single game
        ({6: 15}, 2),  # none off, none in the winner's home board: a gammon
        ({18: 14, 25: 1}, 3),  # one on the bar: a backgammon
        ({18: 14, 22: 1}, 3),  # one in the winner's home board: a backgammon
        ({18: 14, 19: 1}, 3),  # the winner's home board starts at the loser's 19
    ],
)
def test_a_finished_game_scores_its_exact_result(
    loser: dict[int, int], points: int
) -> None:
    assert points_won(finished({0: 15}, loser)) == points


# ------------------------------------------------------------------ 0 plies


def plays_of(position: Position, dice: Dice) -> tuple[Play, ...]:
    """Return the legal plays of ``dice`` for the side on roll of ``position``."""
    return legal_plays(
        Board(white=position.on_roll, black=position.opponent), WHITE, dice
    )


HITS: Final = position_of(
    board({24: 2, 13: 5, 8: 3, 6: 5}, {24: 1, 23: 1, 14: 1, 13: 4, 8: 3, 6: 5})
)
"""The start, after Black's 6-4 played 24/14: White can hit the runner on its 11 with
a 2, or not."""

HITS_ROLL: Final = Dice(6, 2)


def test_at_0_plies_a_play_is_worth_minus_its_childs_value() -> None:
    plays = plays_of(HITS, HITS_ROLL)
    evaluator = PipEvaluator()

    values = Expectiminimax(evaluator).play_values(HITS, plays, plies=0)

    assert values == tuple(
        -evaluator.evaluate([child(HITS, play)])[0] for play in plays
    )
    assert len(set(values)) > 1  # hits and quiet plays differ


def test_at_0_plies_every_play_is_valued_whatever_the_filter() -> None:
    plays = plays_of(HITS, HITS_ROLL)

    values = Expectiminimax(PipEvaluator(), top_k=1).play_values(HITS, plays, plies=0)

    assert None not in values


def test_a_play_that_bears_off_the_last_checker_scores_its_exact_result() -> None:
    position = position_of(board({1: 1, 2: 1, 0: 13}, {18: 14, 22: 1}))
    plays = plays_of(position, Dice(2, 1))
    finishing = [
        play_id
        for play_id, play in enumerate(plays)
        if points_won(child(position, play))
    ]

    for plies in (0, 1):
        values = Expectiminimax(PipEvaluator()).play_values(
            position, plays, plies=plies
        )
        assert finishing == [0]
        assert values[0] == 3  # a backgammon: Black has a checker in White's home


class RecordingEvaluator(Evaluator):
    """Values every position at 0 and remembers every position it was asked about.

    It keeps state, so it suits in-process tests only.
    """

    def __init__(self) -> None:
        """Start with nothing seen."""
        self.seen: list[Position] = []
        self.calls = 0

    @override
    def evaluate(self, positions: Sequence[Position]) -> list[float]:
        """Remember the positions; value each at 0."""
        self.calls += 1
        self.seen.extend(positions)
        return [0.0] * len(positions)


def test_the_evaluator_never_sees_a_finished_game() -> None:
    position = position_of(board({1: 1, 6: 1, 0: 13}, {6: 2, 0: 13}))
    recording = RecordingEvaluator()

    for dice in (Dice(2, 1), Dice(1, 1), Dice(6, 5)):
        search = Expectiminimax(recording, top_k=36)
        search.play_values(position, plays_of(position, dice), plies=1)

    assert recording.seen
    assert not [seen for seen in recording.seen if points_won(seen)]


def test_when_every_play_finishes_the_evaluator_is_not_asked() -> None:
    position = position_of(board({1: 2, 0: 13}, {6: 15}))
    recording = RecordingEvaluator()

    values = Expectiminimax(recording).play_values(
        position, plays_of(position, Dice(6, 6)), plies=1
    )

    assert values == (2.0,)  # bearing both checkers off wins a gammon
    assert recording.calls == 0


# ------------------------------------------------------------------ n plies

BEAR_OFF_RACE: Final = position_of(board({0: 1, 6: 14}, {0: 13, 6: 2}))
"""No contact: Black bears off its last two checkers, on its 6-point, only with 3-3,
4-4, 5-5 or 6-6, four of the 36 rolls; White, with a checker off, then loses a
single game. White cannot win first: it has 14 checkers left."""


@pytest.mark.parametrize("plies", [1, 2])
def test_one_ply_by_hand_the_opponent_wins_with_four_rolls_in_36(plies: int) -> None:
    plays = plays_of(BEAR_OFF_RACE, Dice(2, 1))

    search = Expectiminimax(ConstantEvaluator(), top_k=36)

    values = search.play_values(BEAR_OFF_RACE, plays, plies=plies)

    assert len(plays) > 1
    assert values == (-4 / 36,) * len(plays)


def test_a_position_is_worth_the_average_of_its_rolls_best_plays() -> None:
    black_on_roll = Position(
        on_roll=BEAR_OFF_RACE.opponent, opponent=BEAR_OFF_RACE.on_roll
    )

    search = Expectiminimax(ConstantEvaluator())

    assert search.position_value(black_on_roll, plies=1) == 4 / 36


def test_at_0_plies_a_position_is_worth_its_evaluation_or_its_result() -> None:
    search = Expectiminimax(ConstantEvaluator(0.25))
    lost = finished({0: 15}, {6: 15})

    assert search.position_value(START, plies=0) == 0.25
    assert search.position_value(lost, plies=0) == -2
    assert search.position_value(lost, plies=2) == -2


def test_the_filter_keeps_the_k_best_plays_at_0_plies_the_lowest_ids_first() -> None:
    plays = plays_of(HITS, HITS_ROLL)
    evaluator = PipEvaluator()
    zero = Expectiminimax(evaluator).play_values(HITS, plays, plies=0)
    found = [value for value in zero if value is not None]
    ranked = sorted(range(len(plays)), key=lambda play_id: (-found[play_id], play_id))

    for top_k in (1, 3, len(plays), len(plays) + 5):
        search = Expectiminimax(evaluator, top_k=top_k)
        values = search.play_values(HITS, plays, plies=1)
        kept = [play_id for play_id, value in enumerate(values) if value is not None]
        assert kept == sorted(ranked[:top_k])


def test_a_variant_with_fewer_checkers_is_searched_with_its_own_boards() -> None:
    three = Variant(
        name=VariantName("three"),
        start_layout=counts_from({6: 2, 5: 1}),
        checkers_per_side=3,
    )
    position = Position(
        on_roll=counts_from({2: 1, 1: 1, 0: 1}), opponent=counts_from({6: 3})
    )
    plays = legal_plays(
        Board(white=position.on_roll, black=position.opponent, variant=three),
        WHITE,
        Dice(2, 1),
    )

    search = Expectiminimax(ConstantEvaluator(), variant=three)

    values = search.play_values(position, plays, plies=1)

    assert max(value for value in values if value is not None) == 2  # a gammon


# ---------------------------------------------------------------- settings


@pytest.mark.parametrize("plies", [-1, True, 1.5])
def test_the_search_refuses_a_depth_it_cannot_work_with(plies: int) -> None:
    search = Expectiminimax(PipEvaluator())
    plays = plays_of(HITS, HITS_ROLL)

    with pytest.raises(InvalidConfigurationError, match="plies"):
        search.play_values(HITS, plays, plies=plies)
    with pytest.raises(InvalidConfigurationError, match="plies"):
        search.position_value(HITS, plies=plies)
    with pytest.raises(InvalidConfigurationError, match="plies"):
        check_settings(plies, 8)


@pytest.mark.parametrize("top_k", [0, -3, True, 2.0])
def test_the_search_refuses_a_filter_it_cannot_work_with(top_k: int) -> None:
    with pytest.raises(InvalidConfigurationError, match="top_k"):
        Expectiminimax(PipEvaluator(), top_k=top_k)
    with pytest.raises(InvalidConfigurationError, match="top_k"):
        check_settings(1, top_k)


def test_a_search_keeps_only_its_settings() -> None:
    search = Expectiminimax(PipEvaluator(), top_k=3)

    assert not hasattr(search, "__dict__")
    assert (search.top_k, search.variant) == (3, STANDARD)
    assert Expectiminimax(PipEvaluator()).top_k == DEFAULT_TOP_K == 8
