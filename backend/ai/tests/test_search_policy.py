"""``SearchPolicy``: the search as a bot, in the arena and in the process pool.

Positions are written from White's side, each side's checkers in its own numbering
(``ai_test_matches.board``); White's point ``p`` is Black's ``25 - p``.
"""

import asyncio
import io
import pickle
import random
import re
import time
from collections.abc import Iterator
from importlib import import_module
from types import ModuleType
from typing import Final

import pytest
from ai_test_evaluators import ConstantEvaluator, PipEvaluator
from ai_test_matches import (
    MONEY,
    board,
    game_on,
    hand_built,
    new_match,
    resign_offered,
    run,
)

import backgammon_ai
import backgammon_ai.evaluators
import backgammon_ai.search
from backgammon_ai.arena import REGISTRY, PolicyBot, main
from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.notation import play_notation
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.pool import PolicyPool
from backgammon_ai.resignation import answer_resignation
from backgammon_ai.search import (
    DEFAULT_PLIES,
    DEFAULT_TOP_K,
    SearchPolicy,
)
from backgammon_engine import Board, Dice, MatchState, Phase, StartGame

ONE_PLY: Final = SearchPolicy(HeuristicEvaluator(), plies=1)
ZERO_PLY: Final = SearchPolicy(HeuristicEvaluator(), plies=0)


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


def notation(policy: Policy, request: DecisionRequest) -> str:
    """Return the play ``policy`` chooses, in notation."""
    return play_notation(request.plays[policy.choose_play(request)])


# ------------------------------------------------------------- the settings


def test_it_subclasses_the_policy_protocol_explicitly() -> None:
    policy: Policy = ONE_PLY  # the type checker checks the protocol here

    assert Policy in type(policy).__mro__


def test_it_looks_one_ply_ahead_with_a_top_8_filter_unless_told() -> None:
    policy = SearchPolicy(PipEvaluator())

    assert (policy.plies, policy.top_k) == (DEFAULT_PLIES, DEFAULT_TOP_K) == (1, 8)


@pytest.mark.parametrize(
    ("plies", "top_k", "message"),
    [(-1, 8, "plies"), (1, 0, "top_k"), (False, 8, "plies"), (1, 2.0, "top_k")],
)
def test_it_refuses_settings_the_search_cannot_work_with(
    plies: int, top_k: int, message: str
) -> None:
    with pytest.raises(InvalidConfigurationError, match=message):
        SearchPolicy(PipEvaluator(), plies=plies, top_k=top_k)


# --------------------------------------------------------------- the choices


@pytest.mark.parametrize(
    ("dice", "expected"),
    [
        (Dice(3, 1), "8/5 6/5"),
        (Dice(4, 2), "8/4 6/4"),
        (Dice(6, 1), "13/7 8/7"),
        (Dice(5, 3), "8/3 6/3"),
    ],
)
def test_it_makes_the_classic_opening_points(dice: Dice, expected: str) -> None:
    request = opening(dice)

    assert notation(ONE_PLY, request) == expected
    assert notation(ZERO_PLY, request) == expected


BAR_BLIND_SPOT: Final = board(
    {6: 6, 5: 2, 4: 2, 3: 2, 9: 1, 15: 1, 18: 1}, {25: 1, 14: 1, 0: 13}
)
"""Black has a checker on the bar and a runner on White's 11-point. While Black is on
the bar, BG-32's shot model counts only the bar's checker as a shooter, so White's
blots in front of the runner look safe; in fact Black enters with one die and hits
with the other."""


def test_one_ply_avoids_the_blots_that_0_ply_leaves() -> None:
    request = to_play(BAR_BLIND_SPOT, Dice(5, 3))

    assert notation(ZERO_PLY, request) == "18/13 15/12"  # two blots 1 and 2 away
    assert notation(ONE_PLY, request) == "18/15 9/4"  # no blot at all


def test_plays_of_equal_value_go_to_the_lowest_id() -> None:
    request = opening(Dice(6, 5))

    for plies in (0, 1):
        assert SearchPolicy(ConstantEvaluator(), plies=plies).choose_play(request) == 0


def test_a_play_left_out_by_the_filter_is_never_chosen() -> None:
    request = opening(Dice(6, 4))
    best_at_0_ply = ZERO_PLY.choose_play(request)

    assert (
        SearchPolicy(HeuristicEvaluator(), plies=1, top_k=1).choose_play(request)
        == best_at_0_ply
    )


# ------------------------------------------------- cube, resignations, values

R70_AGAINST_O80: Final = board(
    {6: 5, 5: 4, 4: 3, 3: 2, 2: 1}, {9: 2, 6: 4, 5: 4, 4: 3, 3: 2}
)
"""A race White leads by 70 pips to 80: by the baseline, White doubles and Black
drops."""


def test_its_cube_decisions_are_the_baseline_rules() -> None:
    roll = request_for(
        hand_built(Phase.TURN_START, game_on(R70_AGAINST_O80), settings=MONEY)
    )
    doubled = request_for(
        hand_built(Phase.CUBE_OFFERED, game_on(R70_AGAINST_O80), settings=MONEY)
    )

    assert ONE_PLY.cube_action(roll) is baseline_cube_action(roll) is Action.DOUBLE
    assert ONE_PLY.respond_double(doubled) is baseline_double_response(doubled)


def test_it_answers_resignation_offers_by_the_shared_rule() -> None:
    request = request_for(resign_offered())

    assert policy_decision(ONE_PLY, request) == answer_resignation(request)


def test_it_keeps_only_its_settings_and_a_pickled_copy_decides_the_same() -> None:
    requests = [
        opening(Dice(2, 1)),
        opening(Dice(6, 4)),
        to_play(BAR_BLIND_SPOT, Dice(5, 3)),
    ]
    copy = pickle.loads(pickle.dumps(ONE_PLY))  # noqa: S301 - bytes this test made

    assert not hasattr(ONE_PLY, "__dict__")
    assert [copy.choose_play(r) for r in requests] == [
        ONE_PLY.choose_play(r) for r in requests
    ]


# --------------------------------------------------- the arena and the package


def test_the_search_exports_exactly_the_public_names_of_its_modules() -> None:
    modules = (
        "cube_play",
        "evaluator",
        "expectiminimax",
        "fast",
        "policy",
        "rolls",
        "table",
    )
    public = {
        name
        for module in modules
        for name in import_module(f"backgammon_ai.search.{module}").__all__
    }

    assert set(backgammon_ai.search.__all__) == public
    for name in public:
        assert hasattr(backgammon_ai.search, name), name


def test_the_evaluators_export_their_classes_and_functions() -> None:
    names = {
        "HeuristicEvaluator",
        "PubEvalEvaluator",
        "position_score",
        "pubeval_array",
    }

    assert set(backgammon_ai.evaluators.__all__) == names


@pytest.mark.parametrize(
    "package",
    [backgammon_ai.search, backgammon_ai.evaluators],
    ids=["search", "evaluators"],
)
def test_the_package_root_leaves_the_search_to_its_own_packages(
    package: ModuleType,
) -> None:
    assert not set(package.__all__) & set(backgammon_ai.__all__)


@pytest.mark.parametrize(
    ("name", "plies"), [("heuristic-0ply", 0), ("heuristic-1ply", 1)]
)
def test_the_search_bots_are_registered_on_the_heuristic_evaluator(
    name: str, plies: int
) -> None:
    bot = REGISTRY.get(name)
    assert isinstance(bot, PolicyBot)
    policy = bot.build(random.Random(0))  # noqa: S311 - not a secret

    assert isinstance(policy, SearchPolicy)
    assert isinstance(policy.evaluator, HeuristicEvaluator)
    assert (policy.plies, policy.top_k) == (plies, DEFAULT_TOP_K)
    assert REGISTRY.names.index(name) > REGISTRY.names.index("pubeval")


def run_arena(*argv: str) -> tuple[int, str]:
    """Run ``backgammon-arena`` with ``argv``; return its status and its report."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdin=io.StringIO(), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue()


def test_the_help_lists_the_search_bots() -> None:
    status, output = run_arena("--help")

    assert status == 0
    assert re.search(r"^  heuristic-0ply +Plays the play the two-sided", output, re.M)
    assert re.search(r"^  heuristic-1ply +Looks one roll ahead", output, re.M)


def test_a_short_duplicate_run_plays_1_ply_against_0_ply() -> None:
    argv = "heuristic-1ply heuristic-0ply --games 2 --seed 47 --duplicate"

    status, report = run_arena(*argv.split())

    wins = [
        int(found)
        for found in re.findall(r"^heuristic-[01]ply +(\d+) ", report, re.MULTILINE)
    ]
    assert status == 0
    assert len(wins) == 2
    assert sum(wins) == 2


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
        opening(Dice(6, 1)),
        opening(Dice(4, 3)),
        to_play(BAR_BLIND_SPOT, Dice(5, 3)),
        request_for(
            hand_built(Phase.TURN_START, game_on(R70_AGAINST_O80), settings=MONEY)
        ),
        request_for(resign_offered()),
    ]

    async def in_the_pool() -> list[Decision]:
        return [
            await pool.decide(ONE_PLY, request, deadline=GENEROUS)
            for request in requests
        ]

    assert asyncio.run(in_the_pool()) == [
        policy_decision(ONE_PLY, request) for request in requests
    ]


TYPICAL: Final = board(
    {24: 1, 18: 1, 13: 4, 9: 1, 8: 2, 6: 4, 5: 2}, {24: 2, 13: 4, 9: 2, 8: 2, 6: 5}
)
"""A middle game with blots on both sides: 6-4 gives White 17 plays."""

GENEROUS_BOUND: Final = 2.5
"""Seconds: half the agent's deadline, and far above the measured time of a typical
1-ply decision (spec BG-47, N002), so that a busy machine cannot make the test fail."""


def test_a_typical_1_ply_decision_is_well_inside_the_deadline() -> None:
    request = to_play(TYPICAL, Dice(6, 4))

    def seconds() -> float:
        start = time.perf_counter()
        ONE_PLY.choose_play(request)
        return time.perf_counter() - start

    assert min(seconds() for _ in range(3)) < GENEROUS_BOUND
