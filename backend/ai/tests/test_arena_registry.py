"""The arena's seats, and the registry of bots by name."""

import asyncio
import random
from collections.abc import Iterator

import pytest
from ai_test_arena import InlineAgent
from ai_test_matches import awaiting_play, turn_start
from ai_test_policies import ScriptedPolicy

from backgammon_ai.agent import Agent
from backgammon_ai.arena.errors import UnknownBotError
from backgammon_ai.arena.registry import (
    HUMAN,
    RATINGS,
    REGISTRY,
    ROUND_ROBIN,
    AgentBot,
    PolicyBot,
    Registry,
    bot_seat,
)
from backgammon_ai.arena.seats import AgentSeat, PolicySeat, Seat
from backgammon_ai.decisions import Action, Decision, DecisionRequest, pending_decision
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.policies import HeuristicPolicy, PubEvalPolicy, RandomPolicy
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import MatchSettings, MatchState


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


PLAY = request_for(awaiting_play())
"""White's play after its opening 6-1: ten plays to choose from."""

CUBELESS = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
"""A money session without the cube, like the arena's: every roll is forced."""


def scripted(play: int) -> PolicyBot:
    """Return a bot that always plays the play with index ``play``."""
    return PolicyBot(
        name=f"play-{play}",
        summary="Always the same play.",
        build=lambda _: ScriptedPolicy(play=play),
    )


@pytest.fixture
def runner() -> Iterator[asyncio.Runner]:
    """An event loop runner for agent seats, closed after the test."""
    with asyncio.Runner() as opened:
        yield opened


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("random", RandomPolicy),
        ("heuristic", HeuristicPolicy),
        ("pubeval", PubEvalPolicy),
    ],
)
def test_the_built_in_bots_are_registered_with_a_summary(
    name: str, kind: type[Policy]
) -> None:
    bot = REGISTRY.get(name)

    assert isinstance(bot, PolicyBot)
    assert bot.summary
    assert isinstance(bot.build(random.Random(0)), kind)  # noqa: S311


def test_the_built_in_bots_come_in_ladder_order() -> None:
    assert REGISTRY.names[:11] == (
        "random",
        "heuristic",
        "pubeval",
        "heuristic-0ply",
        "heuristic-1ply",
        "heuristic-2ply",
        "td-0ply",
        "td-1ply",
        "td-2ply",
        "td-0ply-baseline",
        "td-1ply-baseline",
    )


def test_a_registry_keeps_its_bots_in_order() -> None:
    registry = Registry([scripted(2), scripted(0), scripted(1)])

    assert registry.names == ("play-2", "play-0", "play-1")
    assert [bot.name for bot in registry.bots] == ["play-2", "play-0", "play-1"]


def test_an_unknown_name_is_refused_with_the_names_to_choose_from() -> None:
    registry = Registry([scripted(0), scripted(1)])

    with pytest.raises(UnknownBotError, match=r"'gnubg'.*play-0, play-1"):
        registry.get("gnubg")


def test_an_empty_registry_says_that_no_bot_is_registered() -> None:
    with pytest.raises(UnknownBotError, match="no bot is registered"):
        Registry([]).get("random")


def test_a_name_is_registered_once() -> None:
    with pytest.raises(InvalidConfigurationError, match="two bots are named play-0"):
        Registry([scripted(0), scripted(0)])


def test_the_name_of_a_person_at_the_terminal_is_reserved() -> None:
    bot = PolicyBot(name=HUMAN, summary="A bot in disguise.", build=RandomPolicy)

    with pytest.raises(InvalidConfigurationError, match="reserved"):
        Registry([bot])


def test_the_name_of_the_round_robin_command_is_reserved() -> None:
    bot = PolicyBot(name=ROUND_ROBIN, summary="A bot in disguise.", build=RandomPolicy)

    with pytest.raises(InvalidConfigurationError, match="round-robin command"):
        Registry([bot])


def test_the_name_of_the_ratings_command_is_reserved() -> None:
    bot = PolicyBot(name=RATINGS, summary="A bot in disguise.", build=RandomPolicy)

    with pytest.raises(InvalidConfigurationError, match="ratings command"):
        Registry([bot])


@pytest.mark.parametrize("name", ["", "Random", "two words", "1st", "-dash", "a_b"])
def test_a_name_must_be_typeable_on_a_command_line(name: str) -> None:
    bot = PolicyBot(name=name, summary="Badly named.", build=RandomPolicy)

    with pytest.raises(InvalidConfigurationError, match="lower-case word"):
        Registry([bot])


def test_adding_a_bot_gives_a_new_registry_and_leaves_the_old_one_alone() -> None:
    built_in = REGISTRY.names

    added = REGISTRY.with_bot(scripted(0))

    assert added.names == (*built_in, "play-0")
    assert REGISTRY.names == built_in


def test_adding_a_name_twice_is_refused() -> None:
    with pytest.raises(InvalidConfigurationError, match="two bots are named random"):
        REGISTRY.with_bot(
            PolicyBot(name="random", summary="Again.", build=RandomPolicy)
        )


def test_a_policy_seat_decides_as_its_policy_does_in_process() -> None:
    policy = RandomPolicy(random.Random(7))  # noqa: S311 - reproducible play
    seat: Seat = PolicySeat(policy)

    assert seat.decide(PLAY) == policy_decision(policy, PLAY)


def test_a_policy_seat_settles_forced_decisions_without_its_policy() -> None:
    seat = PolicySeat(ScriptedPolicy(cube=Action.DOUBLE))
    cubeless_roll = request_for(turn_start(CUBELESS))

    assert seat.decide(cubeless_roll) == Decision(action=Action.ROLL)


def test_an_agent_seat_runs_every_decision_on_its_runners_loop(
    runner: asyncio.Runner,
) -> None:
    agent = InlineAgent(ScriptedPolicy(play=3))
    seat: Seat = AgentSeat(agent, runner)

    decisions = [seat.decide(PLAY) for _ in range(3)]

    assert {decision.play_id for decision in decisions} == {3}
    assert agent.loops == [runner.get_loop()] * 3


def test_a_policy_bot_is_built_from_the_source_it_is_given(
    runner: asyncio.Runner,
) -> None:
    sources: list[random.Random] = []

    def build(source: random.Random) -> Policy:
        sources.append(source)
        return RandomPolicy(source)

    source = random.Random(11)  # noqa: S311 - reproducible play
    bot = PolicyBot(name="recorded", summary="Records its source.", build=build)

    seat = bot_seat(bot, source=source, runner=runner)

    assert sources == [source]
    expected = policy_decision(RandomPolicy(random.Random(11)), PLAY)  # noqa: S311
    assert seat.decide(PLAY) == expected


def test_an_agent_bot_gets_a_seat_on_the_runners_loop(runner: asyncio.Runner) -> None:
    agents: list[InlineAgent] = []

    def build(_: random.Random) -> Agent:
        agents.append(InlineAgent(ScriptedPolicy(play=5)))
        return agents[-1]

    bot = AgentBot(name="inline", summary="Decides on the loop.", build=build)

    seat = bot_seat(bot, source=random.Random(0), runner=runner)  # noqa: S311

    assert seat.decide(PLAY).play_id == 5
    assert agents[0].loops == [runner.get_loop()]
