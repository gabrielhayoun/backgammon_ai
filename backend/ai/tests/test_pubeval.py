"""Tesauro's PubEval: the published weights, the reference's numbers, and the bot.

The reference vectors in ``pubeval_vectors.json`` come from the compiled reference,
Tesauro's ``pubeval.c`` of 1993, fed with positions converted from the engine's
boards by a generator that never imported this package's code (spec BG-33, Q015):

- 136 positions, each with its ``pos[]`` array, its race flag, the reference's
  score with each weight set, and its non-zero inputs;
- 116 requests to play, each with the reference's score of every legal play and the
  play it chooses.

Together they make every input non-zero and pin down all 244 weights. The reference
computes in single precision and the policy in double, so scores are compared within
a tolerance a third of which covers the largest difference measured (spec Q009);
choices must be identical.
"""

import asyncio
import io
import json
import math
import multiprocessing
import pickle
import random
import re
from pathlib import Path
from typing import Final, TypedDict

import pytest
from ai_test_matches import (
    board,
    cube_offered,
    game_on,
    hand_built,
    resign_offered,
    single_play,
    turn_start,
)
from hypothesis import given
from strategies import boards, dice_rolls, sides, with_rolls

import backgammon_ai
import backgammon_ai.policies
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.games import Series, bot_source, play_series
from backgammon_ai.arena.registry import REGISTRY, PolicyBot
from backgammon_ai.arena.report import summarize
from backgammon_ai.arena.seats import PolicySeat
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_ai.notation import play_notation
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.pubeval import (
    PubEvalPolicy,
    is_race,
    play_scores,
    pubeval_inputs,
    pubeval_position,
    pubeval_score,
)
from backgammon_ai.policies.pubeval_weights import CONTACT_WEIGHTS, INPUTS, RACE_WEIGHTS
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.pool import PolicyPool
from backgammon_ai.resignation import answer_resignation
from backgammon_engine import (
    DIE_FACES,
    Board,
    Dice,
    MatchSettings,
    MatchState,
    Phase,
    Side,
    WinLevel,
    apply_play,
    decode_position_id,
    flip,
    legal_plays,
    starting_board,
)

WHITE = Side.WHITE
BLACK = Side.BLACK

# ------------------------------------------------------------ the reference vectors


class ReferencePosition(TypedDict):
    """A position the compiled reference scored, from the side to play's view."""

    name: str
    position_id: str
    side: str
    pos: list[int]
    race: bool
    contact_score: float
    race_score: float
    inputs: dict[str, float]


class ReferenceChoice(TypedDict):
    """A request to play: the reference's score of every legal play, and its choice."""

    name: str
    position_id: str
    side: str
    dice: list[int]
    race: bool
    play_id: int
    play: str
    scores: list[float]


class ReferenceVectors(TypedDict):
    """The whole file: how it was made, the positions and the requests."""

    about: list[str]
    positions: list[ReferencePosition]
    choices: list[ReferenceChoice]


VECTORS_FILE: Final = Path(__file__).with_name("pubeval_vectors.json")
"""The compiled reference's vectors, next to this module."""

VECTORS: Final[ReferenceVectors] = json.loads(VECTORS_FILE.read_text(encoding="utf-8"))

POSITIONS: Final = VECTORS["positions"]
CHOICES: Final = VECTORS["choices"]

INPUT_TOLERANCE: Final = 1e-7
"""Inputs are exact, but for k/15, which the reference rounds to single precision."""


ROLLS: Final[dict[tuple[int, int], Dice]] = {
    (first, second): Dice(first, second) for first in DIE_FACES for second in DIE_FACES
}
"""Every roll, by its two faces."""


def board_of(vector: ReferencePosition | ReferenceChoice) -> Board:
    """Return the board a vector describes, from its Position ID."""
    return decode_position_id(vector["position_id"], Side(vector["side"]))


def dice_of(vector: ReferenceChoice) -> Dice:
    """Return the roll a request was made with."""
    first, second = vector["dice"]
    return ROLLS[first, second]


def dense(inputs: dict[str, float]) -> list[float]:
    """Return the 122 inputs, with the zeros the file leaves out."""
    return [inputs.get(str(index), 0.0) for index in range(INPUTS)]


def by_name(vectors: list[ReferencePosition] | list[ReferenceChoice]) -> list[object]:
    """Return one test case per vector, named after it."""
    return [pytest.param(vector, id=vector["name"]) for vector in vectors]


def test_the_vectors_cover_the_cases_the_ticket_names() -> None:
    names = {vector["name"] for vector in POSITIONS}

    assert {"opening", "race", "bar-both-sides", "bear-off", "all-off"} <= names
    assert len(POSITIONS) == 136
    assert len(CHOICES) == 116
    assert any(vector["race"] for vector in POSITIONS)
    assert not all(vector["race"] for vector in POSITIONS)


# ------------------------------------------------------------------ the weights


def test_each_set_holds_one_weight_per_input() -> None:
    assert INPUTS == 122
    assert len(RACE_WEIGHTS) == len(CONTACT_WEIGHTS) == INPUTS


@pytest.mark.parametrize(
    ("weights", "index", "published"),
    [
        pytest.param(RACE_WEIGHTS, 0, 0.0, id="race-first"),
        pytest.param(RACE_WEIGHTS, 1, -0.17160, id="race-24-point-blot"),
        pytest.param(RACE_WEIGHTS, 94, 5.35000, id="race-6-point-stack"),
        pytest.param(RACE_WEIGHTS, 119, -12.32252, id="race-ace-point-stack"),
        pytest.param(RACE_WEIGHTS, 121, 3.42040, id="race-borne-off"),
        pytest.param(CONTACT_WEIGHTS, 0, 0.25696, id="contact-first"),
        pytest.param(CONTACT_WEIGHTS, 97, 4.37655, id="contact-5-point-made"),
        pytest.param(CONTACT_WEIGHTS, 120, 5.62596, id="contact-opponents-bar"),
        pytest.param(CONTACT_WEIGHTS, 121, -2.75800, id="contact-borne-off"),
    ],
)
def test_the_weights_are_the_published_ones(
    weights: tuple[float, ...], index: int, published: float
) -> None:
    assert weights[index] == published


def test_only_the_race_weights_ignore_the_opponents_blots_and_bar() -> None:
    # In a race nothing can be hit, and Tesauro's race weights say so: the first input
    # of every point (an opponent's blot) and the opponent's bar weigh nothing.
    assert RACE_WEIGHTS[0:120:5] == (0.0,) * 24
    assert RACE_WEIGHTS[120] == 0.0
    assert all(weight != 0.0 for weight in CONTACT_WEIGHTS)


# ------------------------------------------------------------ the position array


def array_of(slots: dict[int, int]) -> tuple[int, ...]:
    """Return a position array with these counts, and zeros in the other slots."""
    return tuple(slots.get(slot, 0) for slot in range(28))


START_ARRAY: Final = array_of({24: 2, 13: 5, 8: 3, 6: 5, 1: -2, 12: -5, 17: -3, 19: -5})
"""The start, as the reference's comment describes it: the side's checkers positive on
its 24, 13, 8 and 6-points, the opponent's negative on the side's 1, 12, 17 and
19-points."""

BARS_AND_TRAYS: Final = board(
    {25: 2, 13: 4, 6: 5, 0: 4}, {25: 1, 24: 2, 8: 3, 6: 5, 0: 4}
)
"""White has two checkers on the bar and four off; Black one on the bar and four off."""


@pytest.mark.parametrize("side", [WHITE, BLACK])
def test_the_start_is_the_same_array_for_either_side(side: Side) -> None:
    assert pubeval_position(starting_board(), side) == START_ARRAY


@pytest.mark.parametrize(
    ("side", "expected"),
    [
        pytest.param(
            WHITE,
            {0: -1, 1: -2, 6: 5, 13: 4, 17: -3, 19: -5, 25: 2, 26: 4, 27: -4},
            id="white",
        ),
        pytest.param(
            BLACK,
            {0: -2, 6: 5, 8: 3, 12: -4, 19: -5, 24: 2, 25: 1, 26: 4, 27: -4},
            id="black",
        ),
    ],
)
def test_the_bars_and_the_trays_have_their_own_slots(
    side: Side, expected: dict[int, int]
) -> None:
    # Slot 25 is the side's bar and slot 0 the opponent's, negative; slot 26 holds the
    # side's checkers borne off and slot 27 the opponent's, negative.
    assert pubeval_position(BARS_AND_TRAYS, side) == array_of(expected)


@pytest.mark.parametrize("vector", by_name(POSITIONS))
def test_each_reference_position_is_the_array_its_board_gives(
    vector: ReferencePosition,
) -> None:
    assert pubeval_position(board_of(vector), Side(vector["side"])) == tuple(
        vector["pos"]
    )


@given(boards(), sides)
def test_a_flipped_board_seen_by_the_other_side_gives_the_same_array(
    drawn: Board, side: Side
) -> None:
    array = pubeval_position(drawn, side)
    checkers = drawn.variant.checkers_per_side

    assert pubeval_position(flip(drawn), side.opponent) == array
    assert len(array) == 28
    assert sum(count for count in array if count > 0) == checkers
    assert sum(count for count in array if count < 0) == -checkers


# ------------------------------------------------------------------ the inputs


@pytest.mark.parametrize("vector", by_name(POSITIONS))
def test_the_inputs_are_the_references(vector: ReferencePosition) -> None:
    inputs = pubeval_inputs(vector["pos"])

    assert inputs == pytest.approx(dense(vector["inputs"]), abs=INPUT_TOLERANCE)


def test_the_inputs_of_the_start() -> None:
    inputs = pubeval_inputs(START_ARRAY)

    # The 24-point holds two (input 2); the 13-point five (inputs 57 and 59, (5-3)/2);
    # the 8-point three (82 and 83); the 6-point five (92 and 94). The opponent's
    # points are made, and the reference sees only its blots: none here.
    assert {index: value for index, value in enumerate(inputs) if value} == {
        2: 1.0,
        57: 1.0,
        59: 1.0,
        82: 1.0,
        83: 1.0,
        92: 1.0,
        94: 1.0,
    }


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        pytest.param(-2, (0.0, 0.0, 0.0, 0.0, 0.0), id="opponents-point"),
        pytest.param(-1, (1.0, 0.0, 0.0, 0.0, 0.0), id="opponents-blot"),
        pytest.param(0, (0.0, 0.0, 0.0, 0.0, 0.0), id="empty"),
        pytest.param(1, (0.0, 1.0, 0.0, 0.0, 0.0), id="blot"),
        pytest.param(2, (0.0, 0.0, 1.0, 0.0, 0.0), id="two"),
        pytest.param(3, (0.0, 0.0, 1.0, 1.0, 0.0), id="three"),
        pytest.param(4, (0.0, 0.0, 1.0, 0.0, 0.5), id="four"),
        pytest.param(15, (0.0, 0.0, 1.0, 0.0, 6.0), id="fifteen"),
    ],
)
def test_each_point_has_five_inputs(count: int, expected: tuple[float, ...]) -> None:
    array = [0] * 28
    array[24] = count  # the side's 24-point: the first five inputs

    assert pubeval_inputs(array)[:5] == expected


def test_the_last_two_inputs_count_the_opponents_bar_and_the_sides_tray() -> None:
    array = [0] * 28
    array[0] = -3  # three of the opponent's checkers on the bar
    array[25] = 2  # two of the side's on the bar: not an input
    array[26] = 7  # seven of the side's borne off
    array[27] = -5  # five of the opponent's borne off: not an input

    inputs = pubeval_inputs(array)

    assert inputs[120:] == (1.5, 7 / 15)
    assert not any(inputs[:120])


# ------------------------------------------------------- race or contact, and the score

REL: Final = 1e-6
"""A score's relative tolerance: a millionth, which also covers the all-off score,
whose single-precision return value the reference rounds to 100,000,000."""

ABS: Final = 1e-5
"""A score's absolute tolerance near zero: three times the largest difference measured
between the reference's single precision and this code's double precision."""

ALL_OFF: Final = 99_999_999.0
"""The reference's score once all 15 of the side's checkers are off."""


@pytest.mark.parametrize("vector", by_name(POSITIONS))
def test_the_scores_are_the_references(vector: ReferencePosition) -> None:
    position = vector["pos"]

    assert pubeval_score(position, race=False) == pytest.approx(
        vector["contact_score"], rel=REL, abs=ABS
    )
    assert pubeval_score(position, race=True) == pytest.approx(
        vector["race_score"], rel=REL, abs=ABS
    )


@pytest.mark.parametrize("race", [True, False])
def test_all_fifteen_off_is_the_best_possible_score(race: bool) -> None:
    array = [0] * 28
    array[26] = 15
    array[13] = -15

    assert pubeval_score(array, race=race) == ALL_OFF


def test_a_score_is_the_dot_product_of_the_weights_and_the_inputs() -> None:
    inputs = pubeval_inputs(START_ARRAY)

    for weights, race in ((RACE_WEIGHTS, True), (CONTACT_WEIGHTS, False)):
        expected = sum(w * x for w, x in zip(weights, inputs, strict=True))
        assert pubeval_score(START_ARRAY, race=race) == pytest.approx(expected)


@pytest.mark.parametrize("vector", by_name(POSITIONS))
def test_the_race_flag_is_the_generators(vector: ReferencePosition) -> None:
    # The reference takes the flag as an argument; the generator worked it out from
    # the reference's definition, "a race (i.e. no contact)", on its own.
    assert is_race(vector["pos"]) is vector["race"]


@pytest.mark.parametrize(
    ("white", "black", "race"),
    [
        pytest.param(
            {24: 2, 13: 5, 8: 3, 6: 5}, {24: 2, 13: 5, 8: 3, 6: 5}, False, id="start"
        ),
        pytest.param({6: 5, 5: 5, 4: 5}, {6: 5, 5: 5, 4: 5}, True, id="home-boards"),
        pytest.param({12: 1, 6: 14}, {12: 1, 6: 14}, True, id="passed-face-to-face"),
        pytest.param({13: 1, 6: 14}, {13: 1, 6: 14}, False, id="one-point-apart"),
        pytest.param({24: 1, 6: 14}, {6: 15}, False, id="a-back-checker"),
        pytest.param({25: 1, 6: 14}, {6: 15}, False, id="the-sides-bar"),
        pytest.param({6: 15}, {25: 1, 6: 14}, False, id="the-opponents-bar"),
        pytest.param({0: 15}, {25: 1, 6: 14}, True, id="nothing-left-to-meet"),
    ],
)
def test_a_race_is_a_position_without_contact(
    white: dict[int, int], black: dict[int, int], race: bool
) -> None:
    position = pubeval_position(board(white, black), WHITE)

    assert is_race(position) is race


# ------------------------------------------------------------ the plays of a roll


@pytest.mark.parametrize("vector", by_name(CHOICES))
def test_every_plays_score_is_the_references(vector: ReferenceChoice) -> None:
    position = board_of(vector)
    side = Side(vector["side"])
    plays = legal_plays(position, side, dice_of(vector))

    scores = play_scores(position, side, plays)

    assert scores == pytest.approx(vector["scores"], rel=REL, abs=ABS)


@given(with_rolls(dice_rolls))
def test_the_scores_are_those_of_the_boards_the_engine_plays_to(
    drawn: tuple[Board, Side, Dice],
) -> None:
    position, side, dice = drawn
    plays = legal_plays(position, side, dice)
    race = is_race(pubeval_position(position, side))
    after = [apply_play(position, side, play) for play in plays]

    expected = tuple(
        pubeval_score(pubeval_position(result, side), race=race) for result in after
    )

    assert play_scores(position, side, plays) == expected


def test_a_play_that_breaks_contact_is_still_scored_with_the_contact_weights() -> None:
    # White's last checker back, on its 20-point, has Black's checkers on White's
    # 19-point ahead of it; 6-5 lets it run past them.
    before = board({20: 1, 6: 14}, {6: 15})
    plays = legal_plays(before, WHITE, Dice(6, 5))
    after = [pubeval_position(apply_play(before, WHITE, play), WHITE) for play in plays]

    assert not is_race(pubeval_position(before, WHITE))
    assert any(is_race(position) for position in after)
    assert play_scores(before, WHITE, plays) == tuple(
        pubeval_score(position, race=False) for position in after
    )


# ------------------------------------------------------------------ the policy


def request_to_play(position: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``position``, in a money session."""
    settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=position.variant
    )
    game = game_on(position, turn=side, dice=dice)
    request = pending_decision(hand_built(Phase.AWAITING_PLAY, game, settings=settings))
    assert request is not None
    return request


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


@pytest.mark.parametrize("vector", by_name(CHOICES))
def test_it_chooses_the_references_play(vector: ReferenceChoice) -> None:
    request = request_to_play(board_of(vector), Side(vector["side"]), dice_of(vector))

    play_id = PubEvalPolicy().choose_play(request)

    assert play_id == vector["play_id"]
    assert play_notation(request.plays[play_id]) == vector["play"]


@pytest.mark.parametrize(
    ("dice", "play"),
    [
        pytest.param(Dice(3, 1), "8/5 6/5", id="3-1"),
        pytest.param(Dice(4, 2), "8/4 6/4", id="4-2"),
        pytest.param(Dice(6, 1), "13/7 8/7", id="6-1"),
        pytest.param(Dice(5, 3), "8/3 6/3", id="5-3"),
        pytest.param(Dice(6, 5), "24/18 18/13", id="6-5"),
    ],
)
def test_its_opening_plays_make_a_point_or_run(dice: Dice, play: str) -> None:
    request = request_to_play(starting_board(), WHITE, dice)

    assert play_notation(request.plays[PubEvalPolicy().choose_play(request)]) == play


def test_it_subclasses_the_policy_protocol_and_keeps_no_state() -> None:
    policy: Policy = PubEvalPolicy()  # the type checker checks the protocol here

    assert Policy in type(policy).__mro__
    assert not hasattr(policy, "__dict__")


def test_it_follows_the_baseline_cube_rule() -> None:
    roll = request_for(turn_start())
    double = request_for(cube_offered())

    assert PubEvalPolicy().cube_action(roll) is baseline_cube_action(roll)
    assert PubEvalPolicy().respond_double(double) is baseline_double_response(double)
    assert PubEvalPolicy().cube_action(roll) is Action.ROLL
    assert PubEvalPolicy().respond_double(double) is Action.TAKE


def test_a_single_play_is_play_zero() -> None:
    request = request_for(single_play())
    assert len(request.plays) == 1

    assert PubEvalPolicy().choose_play(request) == 0


@pytest.mark.parametrize("level", list(WinLevel))
def test_it_answers_a_resignation_by_the_rule_every_policy_bot_shares(
    level: WinLevel,
) -> None:
    request = request_for(resign_offered(level))

    assert policy_decision(PubEvalPolicy(), request) == answer_resignation(request)


@given(with_rolls(dice_rolls))
def test_it_plays_the_first_of_the_best_plays_the_same_way_every_time(
    drawn: tuple[Board, Side, Dice],
) -> None:
    position, side, dice = drawn
    request = request_to_play(position, side, dice)
    policy = PubEvalPolicy()
    scores = play_scores(position, side, request.plays)

    choice = policy.choose_play(request)

    assert request.allows(Decision(action=Action.PLAY, play_id=choice))
    assert scores[choice] == max(scores)
    assert max(scores[:choice], default=-math.inf) < scores[choice]
    assert policy.choose_play(request) == choice
    assert PubEvalPolicy().choose_play(request) == choice
    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made
    assert copy.choose_play(request) == choice


def test_a_spawned_worker_decides_as_the_policy_does_in_process() -> None:
    policy = PubEvalPolicy()
    request = request_to_play(starting_board(), WHITE, Dice(6, 4))

    with PolicyPool(workers=1) as pool:
        decision = asyncio.run(pool.decide(policy, request, deadline=60.0))

    assert decision == policy_decision(policy, request)
    assert not multiprocessing.active_children(), "the closed pool left a worker"


# ------------------------------------------------------- the package and the arena


def run_arena(*argv: str) -> tuple[int, str]:
    """Run ``backgammon-arena`` with ``argv``; return its status and its output."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdin=io.StringIO(), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue()


def test_the_package_exports_the_bot() -> None:
    assert backgammon_ai.PubEvalPolicy is PubEvalPolicy
    assert "PubEvalPolicy" in backgammon_ai.__all__
    assert "PubEvalPolicy" in backgammon_ai.policies.__all__


def test_the_arena_knows_it_as_pubeval() -> None:
    bot = REGISTRY.get("pubeval")

    assert isinstance(bot, PolicyBot)
    assert "PubEval" in bot.summary
    assert isinstance(bot.build(random.Random(1)), PubEvalPolicy)  # noqa: S311


def test_the_arenas_help_lists_it() -> None:
    status, output = run_arena("--help")

    assert status == 0
    assert re.search(r"^  pubeval +Plays the play that Tesauro's PubEval", output, re.M)


def test_a_short_arena_run_against_random() -> None:
    status, output = run_arena("pubeval", "random", "--games", "10", "--seed", "1")

    assert status == 0
    assert output.startswith("pubeval against random: 10 games from seed 1.\n")


def test_a_short_duplicate_run_against_random() -> None:
    status, output = run_arena(
        "pubeval", "random", "--games", "4", "--seed", "1", "--duplicate"
    )

    assert status == 0
    assert "Each pair of games has the same dice, with the sides swapped." in output
    assert output.endswith("Points interval: normal approximation over 2 pairs.\n")


def test_it_beats_random_with_95_percent_confidence_over_50_games() -> None:
    first = PolicySeat(PubEvalPolicy())
    second = PolicySeat(RandomPolicy(bot_source(1, 2)))
    series = Series(games=50, seed=1)

    summary = summarize(list(play_series(first, second, series)), series)

    assert summary.win_interval.low > 0.5
