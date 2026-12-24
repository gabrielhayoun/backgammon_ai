"""The baseline cube rule of the M2 policy bots: never double, always take."""

import pytest
from ai_test_matches import (
    FIVE_POINTS,
    JACOBY,
    MONEY,
    WHITE,
    cube_offered,
    turn_start,
    turn_start_with,
)

from backgammon_ai.decisions import (
    Action,
    DecisionKind,
    DecisionRequest,
    pending_decision,
)
from backgammon_ai.policies.cube_baseline import (
    baseline_cube_action,
    baseline_double_response,
)
from backgammon_engine import Cube, MatchSettings, MatchState

SETTINGS = [
    pytest.param(MONEY, id="money"),
    pytest.param(JACOBY, id="jacoby"),
    pytest.param(FIVE_POINTS, id="five-point-match"),
]


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits, which the test knows exists."""
    request = pending_decision(state)
    assert request is not None
    return request


@pytest.mark.parametrize("settings", SETTINGS)
def test_it_never_doubles(settings: MatchSettings) -> None:
    request = request_for(turn_start(settings))
    assert Action.DOUBLE in request.options

    assert baseline_cube_action(request) is Action.ROLL


def test_it_never_redoubles_with_a_cube_it_owns() -> None:
    request = request_for(turn_start_with(Cube(value=2, owner=WHITE)))
    assert request.kind is DecisionKind.ROLL
    assert Action.DOUBLE in request.options

    assert baseline_cube_action(request) is Action.ROLL


@pytest.mark.parametrize("settings", SETTINGS)
def test_it_always_takes(settings: MatchSettings) -> None:
    request = request_for(cube_offered(settings))

    assert baseline_double_response(request) is Action.TAKE
