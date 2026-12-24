"""How a policy answers any request: ``policy_decision``."""

import pytest
from ai_test_matches import (
    BLACK,
    awaiting_play,
    cube_offered,
    resign_offered,
    single_play,
    turn_start,
    turn_start_with,
)
from ai_test_policies import BadAnswerPolicy, FailingPolicy, ScriptedPolicy

from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.errors import InvalidDecisionError
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import Cube, MatchState, PlayId


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


@pytest.mark.parametrize(
    ("state", "policy", "decision"),
    [
        pytest.param(
            turn_start(),
            ScriptedPolicy(cube=Action.DOUBLE),
            Decision(action=Action.DOUBLE),
            id="double",
        ),
        pytest.param(
            turn_start(),
            ScriptedPolicy(cube=Action.ROLL),
            Decision(action=Action.ROLL),
            id="no-double",
        ),
        pytest.param(
            awaiting_play(),
            ScriptedPolicy(play=3),
            Decision(action=Action.PLAY, play_id=PlayId(3)),
            id="play",
        ),
        pytest.param(
            awaiting_play(),
            ScriptedPolicy(play=-1),
            Decision(action=Action.PLAY, play_id=PlayId(9)),
            id="last-play",
        ),
        pytest.param(
            cube_offered(),
            ScriptedPolicy(response=Action.DROP),
            Decision(action=Action.DROP),
            id="drop",
        ),
        pytest.param(
            cube_offered(),
            ScriptedPolicy(response=Action.TAKE),
            Decision(action=Action.TAKE),
            id="take",
        ),
    ],
)
def test_each_kind_of_decision_is_asked_of_its_method(
    state: MatchState, policy: Policy, decision: Decision
) -> None:
    assert policy_decision(policy, request_for(state)) == decision


@pytest.mark.parametrize(
    ("state", "decision"),
    [
        pytest.param(
            turn_start_with(Cube(value=2, owner=BLACK)),
            Decision(action=Action.ROLL),
            id="forced-roll",
        ),
        pytest.param(
            single_play(),
            Decision(action=Action.PLAY, play_id=PlayId(0)),
            id="forced-play",
        ),
        pytest.param(
            resign_offered(), Decision(action=Action.REJECT), id="resignation"
        ),
    ],
)
def test_decisions_that_need_no_policy_never_ask_it(
    state: MatchState, decision: Decision
) -> None:
    assert policy_decision(FailingPolicy(), request_for(state)) == decision


@pytest.mark.parametrize(
    ("state", "message"),
    [
        pytest.param(
            awaiting_play(), "play id 10 names no play", id="play-out-of-range"
        ),
        pytest.param(
            turn_start(),
            "a roll request allows roll or double; take is not one of them",
            id="take-at-turn-start",
        ),
        pytest.param(
            cube_offered(),
            "a respond_double request allows take or drop; roll is not one of them",
            id="roll-on-a-double",
        ),
    ],
)
def test_an_answer_the_request_does_not_allow_is_refused(
    state: MatchState, message: str
) -> None:
    with pytest.raises(InvalidDecisionError, match=message):
        policy_decision(BadAnswerPolicy(), request_for(state))


def test_a_negative_play_id_is_refused_by_the_decision_itself() -> None:
    with pytest.raises(InvalidDecisionError, match="numbered from 0, not -1"):
        policy_decision(ScriptedPolicy(play=-11), request_for(awaiting_play()))
