"""The heuristic bot: the shot model, the evaluation's terms, and its choices.

Positions are written from White's side, each side's checkers in its own numbering
(``ai_test_matches.board``); White's point ``p`` is Black's ``25 - p``. Checkers that
play no part are borne off.
"""

import asyncio
import dataclasses
import io
import pickle
import re
import time
from collections.abc import Iterator, Mapping
from typing import Final

import pytest
from ai_test_matches import (
    MONEY,
    board,
    game_on,
    hand_built,
    new_match,
    resign_offered,
    run,
    single_play,
)

import backgammon_ai
import backgammon_ai.policies
from backgammon_ai.arena import main
from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.notation import play_notation
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policies.heuristic import (
    Features,
    HeuristicPolicy,
    features,
    shots,
)
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.pool import PolicyPool
from backgammon_ai.resignation import answer_resignation
from backgammon_engine import (
    DIE_FACES,
    Board,
    Dice,
    MatchState,
    Phase,
    Point,
    Side,
    StartGame,
    apply_play,
    starting_board,
)

WHITE = Side.WHITE
BLACK = Side.BLACK

AVERAGE_ROLL: Final = 49 / 6
"""The pips of an average roll, doubles counted four times."""


def entry(closed: int) -> float:
    """Return the documented cost of entering against ``closed`` home points."""
    if closed == 6:
        return 3 * AVERAGE_ROLL
    dance = (closed / 6) ** 2
    return AVERAGE_ROLL * dance / (1 - dance)


SHOT_TABLE: Final[Mapping[int, int]] = {
    1: 11,
    2: 12,
    3: 14,
    4: 15,
    5: 15,
    6: 17,
    7: 6,
    8: 6,
    9: 5,
    10: 3,
    11: 2,
    12: 3,
    15: 1,
    16: 1,
    18: 1,
    20: 1,
    24: 1,
}
"""The standard shot table: the rolls, out of 36, that hit a blot from each distance
when nothing stands in the way."""


def white_blot_on_24(black: Mapping[int, int]) -> int:
    """Return the shots on White's blot on its 24-point, Black placed by ``black``."""
    position = board({24: 1, 0: 14}, black)
    return shots(position, WHITE, Point(24))


@pytest.mark.parametrize("distance", range(1, 25))
def test_one_shooter_hits_from_each_distance_as_the_shot_table_says(
    distance: int,
) -> None:
    shooter = 24 - distance  # White's point; 0 is Black's bar
    black = {25: 1} if shooter == 0 else {25 - shooter: 1}

    assert white_blot_on_24({**black, 0: 14}) == SHOT_TABLE.get(distance, 0)


def test_made_points_block_indirect_shots() -> None:
    # 8 away, from White's 16: 4-4 lands on 20 and 2-2 on 18, both made; 6-2 and 2-6
    # still land on 22, and 5-3 and 3-5 on 19 or 21.
    position = board({24: 1, 20: 2, 18: 2, 0: 10}, {9: 1, 0: 14})

    assert shots(position, WHITE, Point(24)) == 4


def test_two_shooters_count_each_roll_once() -> None:
    # 1 and 2 away: every roll with a 1 or a 2, 36 - 4 * 4 = 20, not 11 + 12.
    assert white_blot_on_24({2: 1, 3: 1, 0: 13}) == 20


@pytest.mark.parametrize(
    "point",
    [pytest.param(20, id="a made point"), pytest.param(21, id="an empty point")],
)
def test_a_point_without_a_blot_cannot_be_hit(point: int) -> None:
    position = board({24: 1, 20: 2, 0: 12}, {9: 1, 0: 14})

    assert shots(position, WHITE, Point(point)) == 0


@pytest.mark.parametrize("slot", [0, 25], ids=["borne off", "on the bar"])
def test_checkers_off_the_points_cannot_be_hit(slot: int) -> None:
    position = board({slot: 1, 24: 1, 0: 13} if slot else {24: 1, 0: 14}, {9: 1, 0: 14})

    assert shots(position, WHITE, Point(slot)) == 0


def test_a_checker_on_the_bar_shoots_as_it_enters() -> None:
    # Entering on White's 5-point: a 5, or 4-1 and 3-2 through open entry points.
    position = board({5: 1, 0: 14}, {25: 1, 0: 14})

    assert shots(position, WHITE, Point(5)) == SHOT_TABLE[5]


def test_while_a_checker_is_on_the_bar_only_the_bar_shoots() -> None:
    # Black's checker 1 away must wait: only 6-6 from the bar reaches the 24-point.
    assert white_blot_on_24({25: 1, 2: 1, 0: 13}) == 1


def test_nothing_enters_a_closed_board_so_nothing_is_hit() -> None:
    closed = {6: 2, 5: 2, 4: 2, 3: 2, 2: 2, 1: 2}
    position = board({**closed, 10: 1, 0: 2}, {25: 1, 0: 14})

    assert shots(position, WHITE, Point(10)) == 0


def test_the_race_is_the_opponents_pip_count_minus_the_sides() -> None:
    assert features(starting_board(), WHITE).race == 0
    # 15 on White's 6-point: 90 pips; Black has 167, and 1 more with a checker on
    # the bar instead of its 24-point.
    position = board({6: 15}, {25: 1, 24: 1, 13: 5, 8: 3, 6: 5})

    assert features(position, WHITE).race == 168 - 90
    assert features(position, BLACK).race == 90 - 168


def test_a_blot_costs_its_chance_to_be_hit_times_its_pips_and_the_entry() -> None:
    # White's blot on its 18-point is 6 away from Black's checker on White's 12: 17
    # shots, and a hit loses 7 pips. Black's home points, already past the blot, add
    # nothing but the cost of entering against them.
    open_board = board({18: 1, 0: 14}, {13: 1, 0: 14})
    two_points = board({18: 1, 0: 14}, {13: 1, 6: 2, 5: 2, 0: 10})

    assert features(open_board, WHITE).blots == pytest.approx(-17 / 36 * 7)
    assert features(two_points, WHITE).blots == pytest.approx(-17 / 36 * (7 + entry(2)))


def test_a_blot_further_from_the_edge_loses_more_pips() -> None:
    # One away, 11 shots; on the 8-point a hit loses 17 pips.
    position = board({8: 1, 13: 2, 0: 12}, {18: 1, 0: 14})

    assert features(position, WHITE).blots == pytest.approx(-11 / 36 * 17)


def test_made_points_count_their_documented_values() -> None:
    # The 5- and 6-points, 7 and 6 pips, and the anchor on Black's 5-point, 4 pips.
    position = board({20: 2, 6: 2, 5: 2, 0: 9}, {24: 2, 0: 13})

    assert features(position, WHITE).points == 7 + 6 + 4


def test_a_prime_counts_its_length_with_an_opposing_checker_behind_it() -> None:
    # White's 5- to 8-points hold Black's two checkers on White's 1-point.
    behind = board({8: 2, 7: 2, 6: 2, 5: 2, 0: 7}, {24: 2, 0: 13})
    # A 7-point run counts as a full prime.
    full = board({8: 2, 7: 2, 6: 2, 5: 2, 4: 2, 3: 2, 2: 2, 0: 1}, {24: 2, 0: 13})

    assert features(behind, WHITE).prime == 6
    assert features(full, WHITE).prime == 16


def test_a_prime_with_nothing_behind_it_counts_nothing() -> None:
    # Black's checkers on White's 15-point have passed the prime; White's back
    # checker keeps the sides in contact.
    position = board({24: 1, 8: 2, 7: 2, 6: 2, 5: 2, 0: 6}, {10: 2, 0: 13})

    assert features(position, WHITE).contact
    assert features(position, WHITE).prime == 0


def test_each_checker_in_the_opponents_home_board_costs_3_pips() -> None:
    position = board({24: 2, 19: 1, 0: 12}, {13: 2, 0: 13})

    assert features(position, WHITE).back == -9


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        pytest.param(
            board({6: 2, 5: 2, 4: 2, 0: 9}, {25: 1, 0: 14}),
            entry(3),
            id="Black on the bar against 3 points",
        ),
        pytest.param(
            board({25: 1, 0: 14}, {6: 2, 5: 2, 0: 11}),
            -entry(2),
            id="White on the bar against 2 points",
        ),
        pytest.param(
            board({6: 2, 5: 2, 4: 2, 3: 2, 2: 2, 1: 2, 0: 3}, {25: 2, 0: 13}),
            2 * entry(6),
            id="two of Black's on the bar against a closed board",
        ),
        pytest.param(
            board({25: 1, 6: 2, 0: 12}, {25: 1, 6: 2, 5: 2, 4: 2, 0: 8}),
            entry(1) - entry(3),
            id="both on the bar",
        ),
    ],
)
def test_checkers_on_the_bar_cost_their_entry(position: Board, expected: float) -> None:
    assert features(position, WHITE).bar == pytest.approx(expected)


def test_every_checker_borne_off_is_worth_2_pips_in_contact_and_in_a_race() -> None:
    contact = board({24: 1, 6: 4, 0: 10}, {13: 2, 0: 13})
    race = board({6: 5, 0: 10}, {6: 2, 0: 13})

    assert features(contact, WHITE).borne_off == 20
    assert features(race, WHITE).borne_off == 20


def test_a_race_counts_the_wastage_and_the_checkers_still_outside() -> None:
    # No wastage, three checkers on the 8-point.
    bearing_in = board({8: 3, 6: 3, 5: 3, 4: 3, 3: 3}, {6: 15})
    # Stacks on the 1- and 2-points (4 + 2 pips) and empty 4- and 5-points (2).
    stacked = board({6: 6, 3: 3, 2: 3, 1: 3}, {6: 15})

    assert features(bearing_in, WHITE).bear_in == -3
    assert features(stacked, WHITE).bear_in == -8


def test_in_a_race_only_the_race_terms_count() -> None:
    race = features(board({8: 1, 6: 2, 5: 2, 2: 1, 0: 9}, {6: 15}), WHITE)

    assert not race.contact
    assert (race.blots, race.points, race.prime, race.back, race.bar) == (0,) * 5
    assert race.bear_in < 0


def test_in_contact_the_race_terms_stay_out() -> None:
    contact = features(starting_board(), WHITE)

    assert contact.contact
    assert contact.bear_in == 0


def test_the_total_is_the_sum_of_the_terms() -> None:
    terms = Features(
        contact=True,
        race=5,
        blots=-1.5,
        points=13,
        prime=1,
        back=-6,
        bar=2.5,
        borne_off=4,
        bear_in=0,
    )

    assert terms.total == 5 - 1.5 + 13 + 1 - 6 + 2.5 + 4 + 0


POLICY: Final = HeuristicPolicy()
"""The heuristic bot: it has no configuration, so one serves every test."""


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


def opening(dice: Dice) -> DecisionRequest:
    """Return White's request to play the opening roll ``dice``, which White wins."""
    return request_for(run([StartGame(opening=dice)], new_match()))


def to_play(position: Board, dice: Dice) -> DecisionRequest:
    """Return White's request to play ``dice`` in a money game on ``position``."""
    return request_for(
        hand_built(Phase.AWAITING_PLAY, game_on(position, dice=dice), settings=MONEY)
    )


def chosen(request: DecisionRequest) -> Board:
    """Return the board after the heuristic bot's play."""
    play = request.plays[POLICY.choose_play(request)]
    return apply_play(request.game.board, request.side, play)


def test_it_subclasses_the_policy_protocol_explicitly() -> None:
    policy: Policy = POLICY  # the type checker checks the protocol here

    assert Policy in type(policy).__mro__


@pytest.mark.parametrize(
    ("dice", "expected"),
    [
        pytest.param(Dice(3, 1), "8/5 6/5", id="3-1 makes the 5-point"),
        pytest.param(Dice(4, 2), "8/4 6/4", id="4-2 makes the 4-point"),
        pytest.param(Dice(6, 1), "13/7 8/7", id="6-1 makes the bar point"),
        pytest.param(Dice(5, 3), "8/3 6/3", id="5-3 makes the 3-point"),
        pytest.param(Dice(6, 5), "24/18 18/13", id="6-5 runs a back checker"),
    ],
)
def test_it_plays_the_classic_openings(dice: Dice, expected: str) -> None:
    request = opening(dice)

    assert play_notation(request.plays[POLICY.choose_play(request)]) == expected


def test_it_makes_a_point_on_an_opposing_blot() -> None:
    # Black's blot on White's bar point: 6-4 hits it and makes the point there.
    position = board({13: 5, 11: 2, 8: 3, 6: 5}, {18: 1, 24: 2, 13: 5, 8: 3, 6: 4})
    request = to_play(position, Dice(6, 4))

    assert play_notation(request.plays[POLICY.choose_play(request)]) == "13/7* 11/7"


def test_it_covers_its_blots_rather_than_leave_a_shot() -> None:
    # Black's anchor on White's 1-point aims at the 7- and 9-points; 3-1 brings both
    # blots home safely, to the 6-point.
    after = chosen(
        to_play(board({9: 1, 7: 1, 6: 2, 0: 11}, {24: 2, 0: 13}), Dice(3, 1))
    )

    assert after.white == board({6: 4, 0: 11}, {24: 2, 0: 13}).white


def test_in_a_race_it_bears_checkers_off_rather_than_moving_them_inside() -> None:
    # 2-1 from the 3-, 2- and 1-points: 2/off 1/off leaves one checker, not two.
    after = chosen(to_play(board({3: 1, 2: 1, 1: 1, 0: 12}, {6: 15}), Dice(2, 1)))

    assert after.white == board({3: 1, 0: 14}, {6: 15}).white


BEAR_IN: Final = board({7: 1, 6: 4, 5: 4, 4: 3, 3: 2, 0: 1}, {6: 15})
"""White bears in, its last checker outside on the 7-point; Black is far ahead."""


def test_in_a_race_it_brings_its_last_checker_home() -> None:
    after = chosen(to_play(BEAR_IN, Dice(2, 1)))

    assert after.white[7] == 0


def test_a_tie_goes_to_the_lowest_play_id() -> None:
    # Several plays bring the checker home without wastage, and score the same.
    request = to_play(BEAR_IN, Dice(2, 1))
    totals = [
        features(apply_play(BEAR_IN, WHITE, play), WHITE).total
        for play in request.plays
    ]
    best = max(totals)

    assert totals.count(best) > 1
    assert POLICY.choose_play(request) == totals.index(best)


def test_a_single_play_is_play_0() -> None:
    assert POLICY.choose_play(request_for(single_play())) == 0


def test_the_empty_play_of_a_side_that_cannot_move_is_play_0() -> None:
    # White on the bar against a closed board: 6-6 cannot enter.
    closed = board({25: 1, 0: 14}, {6: 2, 5: 2, 4: 2, 3: 2, 2: 2, 1: 2, 0: 3})
    request = to_play(closed, Dice(6, 6))

    assert request.plays[0].moves == ()
    assert POLICY.choose_play(request) == 0


R70_AGAINST_O80: Final = board(
    {6: 5, 5: 4, 4: 3, 3: 2, 2: 1}, {9: 2, 6: 4, 5: 4, 4: 3, 3: 2}
)
"""A race White leads by 70 pips to 80: White doubles, and Black drops."""


def test_its_cube_decisions_are_the_baseline_rules() -> None:
    roll = request_for(
        hand_built(Phase.TURN_START, game_on(R70_AGAINST_O80), settings=MONEY)
    )
    doubled = request_for(
        hand_built(Phase.CUBE_OFFERED, game_on(R70_AGAINST_O80), settings=MONEY)
    )

    assert POLICY.cube_action(roll) is baseline_cube_action(roll) is Action.DOUBLE
    assert POLICY.respond_double(doubled) is baseline_double_response(doubled)
    assert POLICY.respond_double(doubled) is Action.DROP


def test_it_answers_resignation_offers_by_the_shared_rule() -> None:
    request = request_for(resign_offered())

    assert policy_decision(POLICY, request) == answer_resignation(request)


def test_a_pickled_copy_makes_the_same_choices() -> None:
    requests = [
        opening(Dice(high, low))
        for high in DIE_FACES
        for low in DIE_FACES
        if high > low
    ]
    copy = pickle.loads(pickle.dumps(POLICY))  # noqa: S301 - bytes this test made

    assert [copy.choose_play(r) for r in requests] == [
        POLICY.choose_play(r) for r in requests
    ]


def test_it_keeps_no_state() -> None:
    assert not hasattr(POLICY, "__dict__")
    assert type(POLICY).__slots__ == ()


WORST_CASE: Final = board(
    dict.fromkeys(range(10, 25), 1),
    {**{25 - point: 1 for point in range(1, 10)}, 0: 6},
)
"""Fifteen White blots on its 10- to 24-points, facing nine Black checkers spread
over White's 1- to 9-points: 1-1 gives White 1,654 plays, each leaving blots that
many checkers can hit, the most work an evaluation of this bot can be given."""

GENEROUS_BOUND: Final = 2.5
"""Seconds: half the server's 5 s deadline for a bot, and about twenty times the
worst case measured (spec BG-32, Q008)."""


def seconds_to_decide(request: DecisionRequest) -> float:
    """Return how long the heuristic bot takes to choose its play."""
    start = time.perf_counter()
    POLICY.choose_play(request)
    return time.perf_counter() - start


def test_the_worst_case_decides_well_inside_the_deadline() -> None:
    request = to_play(WORST_CASE, Dice(1, 1))
    assert len(request.plays) == 1_654

    fastest = min(seconds_to_decide(request) for _ in range(3))

    assert fastest < GENEROUS_BOUND


NEW_NAMES: Final = (
    "Features",
    "HeuristicPolicy",
    "baseline_cube_action",
    "baseline_double_response",
    "features",
    "in_contact",
    "keith_count",
    "shots",
    "wastage",
)
"""The public names this ticket adds to the policies and to the package."""


@pytest.mark.parametrize("name", NEW_NAMES)
def test_the_policies_and_the_package_export_the_new_names(name: str) -> None:
    assert name in backgammon_ai.policies.__all__
    assert name in backgammon_ai.__all__
    assert getattr(backgammon_ai, name) is getattr(backgammon_ai.policies, name)


def test_features_are_a_frozen_slotted_value() -> None:
    terms = features(starting_board(), WHITE)

    assert not hasattr(terms, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        terms.race = 1  # type: ignore[misc]  # on purpose


def run_arena(*argv: str) -> tuple[int, str]:
    """Run ``backgammon-arena`` with ``argv``; return its status and its report."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdin=io.StringIO(), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue()


def test_the_heuristic_bot_beats_random_in_a_short_arena_run() -> None:
    argv = ("heuristic", "random", "--games", "50", "--seed", "3")

    status, report = run_arena(*argv)

    wins = re.search(r"^heuristic +(\d+) ", report, re.MULTILINE)
    assert status == 0
    assert wins is not None
    assert int(wins.group(1)) >= 45
    assert run_arena(*argv) == (status, report)


GENEROUS: Final = 60.0
"""Seconds: a deadline no healthy decision comes near, even on a cold pool."""


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool shared by the module's tests."""
    with PolicyPool(workers=1) as one:
        yield one


def test_a_worker_decides_exactly_as_the_policy_does_in_process(
    pool: PolicyPool,
) -> None:
    requests = [
        *(
            opening(Dice(high, low))
            for high in DIE_FACES
            for low in DIE_FACES
            if high > low
        ),
        to_play(WORST_CASE, Dice(1, 1)),
        request_for(
            hand_built(Phase.TURN_START, game_on(R70_AGAINST_O80), settings=MONEY)
        ),
        request_for(
            hand_built(Phase.CUBE_OFFERED, game_on(R70_AGAINST_O80), settings=MONEY)
        ),
        request_for(resign_offered()),
    ]

    async def in_the_pool() -> list[Decision]:
        return [
            await pool.decide(POLICY, request, deadline=GENEROUS)
            for request in requests
        ]

    assert asyncio.run(in_the_pool()) == [
        policy_decision(POLICY, request) for request in requests
    ]
