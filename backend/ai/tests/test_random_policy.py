"""The random bot: uniform, seeded and stateless play, and no cube."""

import pickle
import random
from collections import Counter

import pytest
from ai_test_matches import (
    OPENING,
    awaiting_play,
    cube_offered,
    new_match,
    run,
    turn_start,
)

from backgammon_ai.decisions import Action, DecisionRequest, pending_decision
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.policy import Policy
from backgammon_engine import DIE_FACES, Dice, MatchState, PlayId, StartGame

OPENINGS = [Dice(high, low) for high in DIE_FACES for low in DIE_FACES if high > low]
"""The 15 opening rolls White wins: each gives White a play request."""


def seeded(seed: int) -> RandomPolicy:
    """Return a random policy whose source is seeded with ``seed``."""
    return RandomPolicy(random.Random(seed))  # noqa: S311 - reproducible play


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


def opening_requests() -> list[DecisionRequest]:
    """Return White's play request after each opening roll it wins."""
    return [
        request_for(run([StartGame(opening=dice)], new_match())) for dice in OPENINGS
    ]


def choices(policy: Policy, requests: list[DecisionRequest]) -> list[PlayId]:
    """Return the play ``policy`` chooses for each request."""
    return [policy.choose_play(request) for request in requests]


def test_it_subclasses_the_policy_protocol_explicitly() -> None:
    policy: Policy = seeded(1)  # the type checker checks the protocol here

    assert Policy in type(policy).__mro__


def test_the_same_seed_gives_the_same_choices() -> None:
    requests = opening_requests()

    assert choices(seeded(42), requests) == choices(seeded(42), requests)


def test_different_seeds_give_different_choices() -> None:
    requests = opening_requests()

    assert choices(seeded(1), requests) != choices(seeded(2), requests)


@pytest.mark.parametrize("seed", [0, 1, 2**64, -5])
def test_every_choice_is_one_of_the_requests_plays(seed: int) -> None:
    for request in opening_requests():
        assert 0 <= seeded(seed).choose_play(request) < len(request.plays)


def test_the_same_policy_answers_the_same_request_the_same_way() -> None:
    policy = seeded(5)
    request = request_for(awaiting_play())

    assert len({policy.choose_play(request) for _ in range(10)}) == 1


def test_each_play_is_chosen_about_equally_often() -> None:
    request = request_for(awaiting_play())
    assert request.game.dice == OPENING
    assert len(request.plays) == 10

    counts = Counter(seeded(seed).choose_play(request) for seed in range(2_000))

    # 200 picks each are expected; 60 is more than four standard deviations.
    assert sorted(counts) == list(range(10))
    assert all(140 <= count <= 260 for count in counts.values()), counts


def test_it_never_doubles() -> None:
    assert seeded(3).cube_action(request_for(turn_start())) is Action.ROLL


def test_it_always_takes() -> None:
    assert seeded(3).respond_double(request_for(cube_offered())) is Action.TAKE


def test_a_pickled_copy_makes_the_same_choices() -> None:
    policy = seeded(9)
    requests = opening_requests()

    copy = pickle.loads(pickle.dumps(policy))  # noqa: S301 - bytes this test made

    assert choices(copy, requests) == choices(policy, requests)


def test_it_keeps_no_instance_dictionary() -> None:
    assert not hasattr(seeded(0), "__dict__")
