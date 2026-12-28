"""The TD bots of the ladder: the champion's search, loaded once (BG-56).

:func:`~backgammon_ai.td.td_policy` builds a :class:`~backgammon_ai.search.SearchPolicy`
over a :class:`~backgammon_ai.td.TDEvaluator` on the committed champion, which
:func:`~backgammon_ai.td.champion_evaluator` loads once for the process. These tests
check that the bot is the champion's, that a model which cannot be read is refused
when the bot is built, that a pickled copy decides as the original, that the fast
search on the champion is the reference search within the tolerance (spec BG-48, Q004),
and that a real pool seats the bot within the server's 5 s deadline, with no fallback.
"""

import asyncio
import io
import logging
import pickle
import random
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest
from ai_test_matches import (
    MONEY,
    board,
    cube_offered,
    game_on,
    hand_built,
    new_match,
    resign_offered,
    run,
    turn_start,
)
from ai_test_search import first_best, position_of, small_positions
from ai_test_td import SEEDED_GATING, TOLERANCE, tamper, write_seeded_model
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import backgammon_ai.td.bots
from backgammon_ai.arena import REGISTRY, PolicyBot, main
from backgammon_ai.cube import STANDARD_STRATEGY, Chances
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.model_names import (
    CHAMPION_NAME,
    PLIES,
    bot_name,
    installed_models,
)
from backgammon_ai.notation import play_notation
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_ai.policy import Policy, policy_decision
from backgammon_ai.policy_agent import PolicyAgent
from backgammon_ai.pool import PolicyPool
from backgammon_ai.resignation import answer_resignation
from backgammon_ai.search import (
    DEFAULT_TOP_K,
    CubePlayer,
    Expectiminimax,
    FastExpectiminimax,
    Position,
    SearchPolicy,
    situation_of,
)
from backgammon_ai.td import (
    DEADLINE_BUDGET,
    ChampionPolicy,
    ModelPolicy,
    TDEvaluator,
    champion_evaluator,
    load_champion,
    td_policy,
    warm_champion,
    warm_models,
)
from backgammon_engine import (
    STANDARD,
    Board,
    Dice,
    MatchState,
    Phase,
    Side,
    StartGame,
    legal_plays,
)

START: Final = Position(STANDARD.start_layout, STANDARD.start_layout)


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


# ------------------------------------------------------ the champion's evaluator


def test_the_champions_evaluator_is_the_committed_champion() -> None:
    evaluator = champion_evaluator()

    assert isinstance(evaluator, TDEvaluator)
    assert evaluator.evaluate([START]) == TDEvaluator(load_champion().network).evaluate(
        [START]
    )


def test_the_champion_is_loaded_once_and_shared_by_every_bot() -> None:
    assert champion_evaluator() is champion_evaluator()
    assert td_policy(0).evaluator is td_policy(2).evaluator is champion_evaluator()


def test_another_folder_gives_its_own_evaluator_loaded_once(tmp_path: Path) -> None:
    folder = write_seeded_model(tmp_path / "other", gating=SEEDED_GATING)

    other = champion_evaluator(folder)

    assert other is champion_evaluator(folder)
    assert other is not champion_evaluator()
    assert other.evaluate([START]) != champion_evaluator().evaluate([START])


def test_a_folder_without_a_model_is_refused_when_the_bot_is_built(
    tmp_path: Path,
) -> None:
    with pytest.raises(backgammon_ai.td.ModelFormatError, match=r"manifest\.json"):
        td_policy(1, folder=tmp_path / "missing")


def test_a_model_that_has_passed_no_gate_is_no_champion_for_a_bot(
    tmp_path: Path,
) -> None:
    folder = write_seeded_model(tmp_path / "ungated")

    with pytest.raises(backgammon_ai.td.ModelFormatError, match="no gating summary"):
        td_policy(1, folder=folder)


def test_a_corrupt_model_is_refused_when_the_bot_is_built(tmp_path: Path) -> None:
    folder = write_seeded_model(tmp_path / "corrupt", gating=SEEDED_GATING)
    tamper(folder, weights=b"not an archive", rehash=False)

    with pytest.raises(backgammon_ai.td.ModelChecksumError, match="SHA-256"):
        td_policy(1, folder=folder)


def test_a_failed_load_is_not_remembered(tmp_path: Path) -> None:
    folder = tmp_path / "later"
    with pytest.raises(backgammon_ai.td.ModelFileError):
        champion_evaluator(folder)

    write_seeded_model(folder, gating=SEEDED_GATING)

    assert champion_evaluator(folder).evaluate([START])


def test_the_committed_folder_is_read_when_no_folder_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = write_seeded_model(tmp_path / "stand-in", gating=SEEDED_GATING)
    monkeypatch.setattr(backgammon_ai.td.bots, "CHAMPION_FOLDER", folder)

    assert champion_evaluator() is champion_evaluator(folder)


# ------------------------------------------------------------------- the policy


@pytest.mark.parametrize(
    ("plies", "top_k", "budget"), [(0, DEFAULT_TOP_K, None), (2, 4, None), (2, 4, 4.0)]
)
def test_a_td_policy_is_the_search_over_the_champion(
    plies: int, top_k: int, budget: float | None
) -> None:
    policy = (
        td_policy(plies, top_k=top_k)
        if budget is None
        else td_policy(plies, top_k=top_k, budget=budget)
    )

    assert isinstance(policy, SearchPolicy)
    assert policy.evaluator is champion_evaluator()
    assert (policy.plies, policy.top_k, policy.budget) == (plies, top_k, budget)


def test_a_server_seats_budget_leaves_a_second_before_the_deadline() -> None:
    assert DEADLINE_BUDGET == DEADLINE - 1.0


def test_a_td_policy_searches_8_plays_unless_told() -> None:
    assert td_policy(1).top_k == DEFAULT_TOP_K == 8


def test_a_td_policy_refuses_the_settings_the_search_refuses() -> None:
    with pytest.raises(InvalidConfigurationError, match="plies"):
        td_policy(-1)


def test_a_pickled_td_policy_decides_as_the_original() -> None:
    policy = td_policy(1)
    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made
    requests = [opening(Dice(6, 1)), opening(Dice(4, 3)), opening(Dice(5, 2))]

    assert [policy_decision(copy, request) for request in requests] == [
        policy_decision(policy, request) for request in requests
    ]


RACE: Final = board({6: 5, 5: 4, 4: 3, 3: 2, 2: 1}, {9: 2, 6: 4, 5: 4, 4: 3, 3: 2})
"""A race White leads by 70 pips to 80: by the baseline, White doubles and Black
drops."""


@pytest.mark.parametrize("plies", [0, 1, 2])
def test_the_td_policies_decide_the_cube_by_the_strategy_on_the_champions_chances(
    plies: int,
) -> None:
    policy = td_policy(plies)
    roll = request_for(hand_built(Phase.TURN_START, game_on(RACE), settings=MONEY))
    doubled = request_for(hand_built(Phase.CUBE_OFFERED, game_on(RACE), settings=MONEY))
    [raw] = champion_evaluator().probabilities(
        [Position(RACE.counts(Side.WHITE), RACE.counts(Side.BLACK))]
    )
    chances = Chances.of(raw)

    assert isinstance(policy.cube, CubePlayer)
    assert policy.cube.strategy is STANDARD_STRATEGY
    assert policy.cube.chances is champion_evaluator()
    assert (
        policy.cube_action(roll) is Action.DOUBLE
    ) is STANDARD_STRATEGY.should_double(situation_of(roll), chances)
    # White, the doubler, is on turn in the race; Black answers with its own chances.
    assert (policy.respond_double(doubled) is Action.TAKE) is (
        STANDARD_STRATEGY.should_take(situation_of(doubled), chances.flipped())
    )


@pytest.mark.parametrize("plies", [0, 1, 2])
def test_a_td_policy_without_a_strategy_follows_the_baseline_rule(plies: int) -> None:
    policy = td_policy(plies, cube_strategy=None)
    roll = request_for(hand_built(Phase.TURN_START, game_on(RACE), settings=MONEY))
    doubled = request_for(hand_built(Phase.CUBE_OFFERED, game_on(RACE), settings=MONEY))

    assert policy.cube is None
    assert policy.cube_action(roll) is baseline_cube_action(roll) is Action.DOUBLE
    assert policy.respond_double(doubled) is baseline_double_response(doubled)


@pytest.mark.parametrize("plies", [0, 1, 2])
def test_the_resignation_answers_are_the_baselines_with_or_without_the_strategy(
    plies: int,
) -> None:
    resignation = request_for(resign_offered())

    for policy in (td_policy(plies), td_policy(plies, cube_strategy=None)):
        assert policy_decision(policy, resignation) == answer_resignation(resignation)


def test_a_td_policy_with_the_strategy_pickles_and_decides_as_the_original() -> None:
    policy = td_policy(0)
    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made
    roll = request_for(hand_built(Phase.TURN_START, game_on(RACE), settings=MONEY))
    doubled = request_for(hand_built(Phase.CUBE_OFFERED, game_on(RACE), settings=MONEY))

    assert copy.cube_action(roll) is policy.cube_action(roll)
    assert copy.respond_double(doubled) is policy.respond_double(doubled)


def test_the_champion_plays_the_classic_opening_points() -> None:
    request = opening(Dice(3, 1))
    policy = td_policy(0)

    assert play_notation(request.plays[policy.choose_play(request)]) == "8/5 6/5"


# ------------------------------------------------- the fast search on the champion


SLOW: Final = settings(
    max_examples=max(20, settings().max_examples // 5),
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
"""A fifth of the profile's examples, at least twenty: searches 1 or 2 plies deep."""


@SLOW
@given(
    drawn=small_positions(),
    plies=st.integers(min_value=0, max_value=2),
    top_k=st.integers(min_value=1, max_value=8),
)
def test_the_fast_search_on_the_champion_gives_the_reference_values(
    drawn: tuple[Board, Side, Dice], plies: int, top_k: int
) -> None:
    board_, side, dice = drawn
    position = position_of(board_, side)
    plays = legal_plays(board_, side, dice)
    evaluator = champion_evaluator()
    reference = Expectiminimax(evaluator, top_k=top_k, variant=board_.variant)
    fast = FastExpectiminimax(evaluator, top_k=top_k, variant=board_.variant)

    found = fast.play_values(position, plays, plies=plies)
    expected = reference.play_values(position, plays, plies=plies)

    assert [value is None for value in found] == [value is None for value in expected]
    for value, exact in zip(found, expected, strict=True):
        if value is not None and exact is not None:
            assert value == pytest.approx(exact, abs=TOLERANCE, rel=TOLERANCE)
    # A value that moves with its batch may swap two plays within the tolerance of each
    # other (spec BG-48, Q004): the same play is chosen unless the best is that close.
    best = first_best(expected)
    best_value = expected[best]
    assert best_value is not None
    runners_up = [
        value
        for play_id, value in enumerate(expected)
        if value is not None and play_id != best
    ]
    if all(best_value - value > TOLERANCE for value in runners_up):
        assert first_best(found) == best


# ------------------------------------------------------------------- the pool


DEADLINE: Final = 5.0
"""Seconds: the server's deadline for a built-in bot's decision (ADR-012)."""

LOGGER: Final = "backgammon_ai.policy_agent"

HEAVY: Final = board(
    {4: 2, 5: 2, 6: 2, 7: 3, 8: 2, 11: 1, 13: 2, 22: 1},
    {2: 2, 6: 4, 8: 3, 13: 5, 22: 1},
)
"""A middle game where 5-2 gives White 40 plays."""

TYPICAL: Final = board(
    {24: 1, 18: 1, 13: 4, 9: 1, 8: 2, 6: 4, 5: 2}, {24: 2, 13: 4, 9: 2, 8: 2, 6: 5}
)
"""A middle game with blots on both sides: 6-4 gives White 17 plays."""

POSITIONS: Final = [
    opening(Dice(6, 1)),
    opening(Dice(4, 3)),
    opening(Dice(5, 3)),
    to_play(TYPICAL, Dice(6, 4)),
    to_play(HEAVY, Dice(5, 2)),
]
"""A fixed set: three openings, a middle game and the heaviest position."""


@pytest.fixture(scope="module")
def pool() -> Iterator[PolicyPool]:
    """Return a one-worker pool shared by the module's tests, its worker started.

    A worker's start-up counts against a decision's deadline, and on a busy machine it
    alone could outlast the deadline the tests measure, so the fixture makes one
    untimed decision first, which also loads the champion in the worker.
    """
    with PolicyPool(workers=1) as one:
        warm_up = td_policy(0)
        asyncio.run(one.decide(warm_up, POSITIONS[0], deadline=60.0))
        yield one


def agent_for(policy: Policy, pool: PolicyPool) -> PolicyAgent:
    """Return an agent for ``policy`` in ``pool``, with the server's deadline."""
    fallback = RandomPolicy(random.Random(56))  # noqa: S311 - not a secret
    return PolicyAgent(policy, pool=pool, fallback=fallback, deadline=DEADLINE)


def test_td_1_ply_decides_in_a_real_pool_within_the_deadline_without_the_fallback(
    pool: PolicyPool, caplog: pytest.LogCaptureFixture
) -> None:
    policy = td_policy(1)
    agent = agent_for(policy, pool)

    async def decide_all() -> list[Decision]:
        return [await agent.decide(request) for request in POSITIONS]

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        decisions = asyncio.run(decide_all())

    assert not [record for record in caplog.records if record.name == LOGGER]
    assert decisions == [policy_decision(policy, request) for request in POSITIONS]


def test_a_budgeted_2_ply_seat_meets_the_deadline_without_the_fallback(
    pool: PolicyPool, caplog: pytest.LogCaptureFixture
) -> None:
    policy = td_policy(2, top_k=4, budget=DEADLINE_BUDGET)
    agent = agent_for(policy, pool)

    async def decide_all() -> list[Decision]:
        return [await agent.decide(request) for request in POSITIONS]

    with caplog.at_level(logging.WARNING, logger=LOGGER):
        decisions = asyncio.run(decide_all())

    assert not [record for record in caplog.records if record.name == LOGGER]
    assert all(
        request.allows(decision)
        for request, decision in zip(POSITIONS, decisions, strict=True)
    )


# ------------------------------------------------------ the server's seat (BG-63)


@pytest.mark.parametrize(
    ("plies", "top_k", "budget"), [(0, DEFAULT_TOP_K, None), (1, DEFAULT_TOP_K, None)]
)
def test_a_champion_seat_decides_as_the_td_bot_of_its_settings(
    plies: int, top_k: int, budget: float | None
) -> None:
    seat = ChampionPolicy(plies, top_k=top_k, budget=budget)
    bot = td_policy(plies, top_k=top_k, budget=budget)

    for request in POSITIONS:
        assert policy_decision(seat, request) == policy_decision(bot, request)


def test_a_champion_seat_answers_the_cube_as_the_td_bot_of_its_settings() -> None:
    seat = ChampionPolicy(1)
    bot = td_policy(1)

    for state in (turn_start(), cube_offered()):
        request = request_for(state)
        assert policy_decision(seat, request) == policy_decision(bot, request)


def test_a_champion_seat_pickles_as_its_settings_without_the_network() -> None:
    seat = ChampionPolicy(2, top_k=4, budget=DEADLINE_BUDGET)

    copy = pickle.loads(pickle.dumps(seat))  # noqa: S301 - our own bytes

    assert len(pickle.dumps(seat)) < 200 < len(pickle.dumps(td_policy(2, top_k=4)))
    assert (copy.plies, copy.top_k, copy.budget) == (2, 4, DEADLINE_BUDGET)


@pytest.mark.parametrize(
    "settings",
    [{"plies": -1}, {"plies": 1, "top_k": 0}, {"plies": 1, "budget": 0.0}],
)
def test_a_champion_seat_checks_its_settings_before_it_reads_the_champion(
    settings: dict[str, float],
) -> None:
    with pytest.raises(InvalidConfigurationError):
        ChampionPolicy(**settings)  # type: ignore[arg-type]


def test_a_champion_seat_builds_its_bot_once_per_process() -> None:
    seat = ChampionPolicy(0)
    backgammon_ai.td.bots._seat_bot.cache_clear()

    for _ in range(3):
        policy_decision(seat, POSITIONS[0])

    info = backgammon_ai.td.bots._seat_bot.cache_info()
    assert (info.misses, info.hits) == (1, 2)


def test_warming_the_champion_loads_it_and_does_not_load_it_again() -> None:
    backgammon_ai.td.bots._evaluator.cache_clear()

    warm_champion()
    warm_champion()

    info = backgammon_ai.td.bots._evaluator.cache_info()
    assert (info.misses, info.hits, info.currsize) == (1, 1, 1)


def test_warming_a_champion_that_cannot_be_loaded_logs_and_does_not_raise(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(backgammon_ai.td.bots, "CHAMPION_FOLDER", tmp_path / "gone")

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.td.bots"):
        warm_champion()

    assert "cannot load the TD champion" in caplog.text


def test_champion_seats_decide_in_a_pool_whose_workers_warm_the_champion() -> None:
    seat = ChampionPolicy(1)
    with PolicyPool(workers=1, initializer=warm_champion) as one:
        agent = agent_for(seat, one)

        async def decide_all() -> list[Decision]:
            return [await agent.decide(request) for request in POSITIONS]

        decisions = asyncio.run(decide_all())

    assert decisions == [
        policy_decision(td_policy(1), request) for request in POSITIONS
    ]


# ------------------------------------------------------ a named model's seat (BG-88)


@pytest.fixture
def models(tmp_path: Path) -> Path:
    """Return a folder of models that holds one gated model, ``td-mine``."""
    write_seeded_model(tmp_path / "td-mine", gating=SEEDED_GATING)
    return tmp_path


@pytest.mark.parametrize("plies", [0, 1])
def test_a_model_seat_decides_as_the_td_bot_on_that_models_folder(
    models: Path, plies: int
) -> None:
    seat = ModelPolicy("td-mine", plies, models=models)
    bot = td_policy(plies, folder=models / "td-mine")

    for request in POSITIONS:
        assert policy_decision(seat, request) == policy_decision(bot, request)


def test_a_model_seat_answers_the_cube_as_the_td_bot_of_its_model(
    models: Path,
) -> None:
    seat = ModelPolicy("td-mine", 1, models=models)
    bot = td_policy(1, folder=models / "td-mine")

    for state in (turn_start(), cube_offered()):
        request = request_for(state)
        assert policy_decision(seat, request) == policy_decision(bot, request)


def test_the_champions_name_is_a_model_seat_that_plays_as_the_champion() -> None:
    seat = ModelPolicy("td-raw-80", 1)

    for request in POSITIONS:
        assert policy_decision(seat, request) == policy_decision(
            ChampionPolicy(1), request
        )


def test_a_model_seat_pickles_as_its_name_and_settings_without_the_network(
    models: Path,
) -> None:
    seat = ModelPolicy("td-mine", 2, top_k=4, budget=DEADLINE_BUDGET, models=models)

    copy = pickle.loads(pickle.dumps(seat))  # noqa: S301 - our own bytes

    assert len(pickle.dumps(seat)) < 1000 < len(pickle.dumps(td_policy(2, top_k=4)))
    assert (copy.model, copy.plies, copy.top_k, copy.budget, copy.models) == (
        "td-mine",
        2,
        4,
        DEADLINE_BUDGET,
        models,
    )


@pytest.mark.parametrize(
    "settings",
    [
        {"model": "champion", "plies": 1},
        {"model": "td-mine-1ply", "plies": 1},
        {"model": "td-mine", "plies": -1},
        {"model": "td-mine", "plies": 1, "top_k": 0},
        {"model": "td-mine", "plies": 1, "budget": 0.0},
    ],
)
def test_a_model_seat_checks_its_name_and_settings_before_it_reads_the_model(
    settings: dict[str, object],
) -> None:
    with pytest.raises(InvalidConfigurationError):
        ModelPolicy(**settings)  # type: ignore[arg-type]


def test_a_model_seat_builds_its_bot_once_per_model_and_process(models: Path) -> None:
    seat = ModelPolicy("td-mine", 0, models=models)
    backgammon_ai.td.bots._model_bot.cache_clear()

    for _ in range(3):
        policy_decision(seat, POSITIONS[0])

    info = backgammon_ai.td.bots._model_bot.cache_info()
    assert (info.misses, info.hits) == (1, 2)


def test_a_model_seat_whose_model_is_missing_fails_at_its_first_decision(
    tmp_path: Path,
) -> None:
    seat = ModelPolicy("td-mine", 0, models=tmp_path)

    with pytest.raises(backgammon_ai.td.ModelFileError):
        seat.choose_play(POSITIONS[0])


def test_warming_the_models_loads_the_champion_and_each_installed_model(
    models: Path,
) -> None:
    backgammon_ai.td.bots._evaluator.cache_clear()

    warm_models(models)
    warm_models(models)

    info = backgammon_ai.td.bots._evaluator.cache_info()
    assert (info.misses, info.hits, info.currsize) == (2, 2, 2)


def test_warming_a_model_that_cannot_be_loaded_logs_and_does_not_raise(
    models: Path, caplog: pytest.LogCaptureFixture
) -> None:
    tamper(models / "td-mine", weights=b"not an archive", rehash=False)

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.td.bots"):
        warm_models(models)

    assert "cannot load the TD model td-mine" in caplog.text


def test_model_seats_decide_in_a_pool_whose_workers_warm_the_models() -> None:
    seat = ModelPolicy("td-raw-80", 1)
    with PolicyPool(workers=1, initializer=warm_models) as one:
        agent = agent_for(seat, one)

        async def decide_all() -> list[Decision]:
            return [await agent.decide(request) for request in POSITIONS]

        decisions = asyncio.run(decide_all())

    assert decisions == [
        policy_decision(td_policy(1), request) for request in POSITIONS
    ]


# ------------------------------------------------------------------- the arena


def run_arena(*argv: str) -> tuple[int, str, str]:
    """Run ``backgammon-arena`` with ``argv``; return its status, report and errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdin=io.StringIO(), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue(), stderr.getvalue()


@pytest.mark.parametrize(
    ("name", "plies", "top_k", "strategy"),
    [
        ("td-0ply", 0, 8, True),
        ("td-1ply", 1, 8, True),
        ("td-2ply", 2, 4, True),
        ("td-0ply-baseline", 0, 8, False),
        ("td-1ply-baseline", 1, 8, False),
    ],
)
def test_the_td_bots_are_registered_as_the_search_on_the_champion(
    name: str, plies: int, top_k: int, *, strategy: bool
) -> None:
    bot = REGISTRY.get(name)
    assert isinstance(bot, PolicyBot)
    assert bot.summary

    policy = bot.build(random.Random(0))  # noqa: S311 - not a secret

    assert isinstance(policy, SearchPolicy)
    assert policy.evaluator is champion_evaluator()
    assert (policy.plies, policy.top_k, policy.budget) == (plies, top_k, None)
    assert isinstance(policy.cube, CubePlayer) is strategy


def test_the_td_bots_follow_the_heuristic_bots_and_the_llm_bots_come_last() -> None:
    names = REGISTRY.names
    start = names.index("heuristic-2ply") + 1

    assert names[start : start + 5] == (
        "td-0ply",
        "td-1ply",
        "td-2ply",
        "td-0ply-baseline",
        "td-1ply-baseline",
    )
    models = [bot_name(model, plies) for model in installed_models() for plies in PLIES]
    assert names[start + 5 : start + 5 + len(models)] == tuple(models)
    assert names[start + 5 + len(models)] == "claude"
    assert names[-1] == "gpt-6-luna"


def test_the_help_lists_the_td_bots() -> None:
    status, output, _ = run_arena("--help")

    assert status == 0
    assert re.search(r"^  td-0ply +Plays the play the champion", output, re.M)
    assert re.search(r"^  td-1ply +Looks one roll ahead", output, re.M)
    assert re.search(r"^  td-2ply +Looks two rolls ahead", output, re.M)
    assert re.search(r"^  td-0ply-baseline +td-0ply with the baseline", output, re.M)
    assert re.search(r"^  td-1ply-baseline +td-1ply with the baseline", output, re.M)


def test_a_champion_that_cannot_be_loaded_is_a_usage_error_naming_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backgammon_ai.td.bots, "CHAMPION_FOLDER", tmp_path / "gone")

    status, report, errors = run_arena("td-0ply", "random", "--games", "2")

    assert status == 2
    assert report == ""
    assert "td bots need the committed champion" in errors
    assert "manifest.json" in errors


@pytest.mark.parametrize(
    ("name", "games"), [("td-0ply", 20), ("td-1ply", 10), ("td-2ply", 2)]
)
def test_each_td_bot_wins_nearly_every_short_duplicate_game_against_random(
    name: str, games: int
) -> None:
    argv = f"{name} random --games {games} --seed 56 --duplicate"

    status, report, _ = run_arena(*argv.split())

    won = re.search(rf"^{name} +(\d+) ", report, re.M)
    assert status == 0
    assert won is not None
    assert int(won.group(1)) >= games - 1


@pytest.mark.parametrize("plies", [0, 1])
@pytest.mark.parametrize(
    "model", [name for name in installed_models() if name != CHAMPION_NAME]
)
def test_each_promoted_models_bots_win_nearly_every_short_series_against_random(
    model: str, plies: int
) -> None:
    """The arena's bot of each committed variant plays, and plays well (BG-88)."""
    name = bot_name(model, plies)
    games = 10

    status, report, _ = run_arena(
        name, "random", "--games", str(games), "--seed", "88", "--duplicate"
    )

    won = re.search(rf"^{name} +(\d+) ", report, re.M)
    assert status == 0
    assert won is not None
    assert int(won.group(1)) >= games - 1
