"""Packaging and public-API tests for :mod:`backgammon_ai`."""

import dataclasses
import random
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files

import pytest
from ai_test_matches import awaiting_play

import backgammon_ai
from backgammon_ai import (
    Action,
    Agent,
    Decision,
    DecisionRequest,
    Policy,
    PolicyAgent,
    PolicyPool,
    RandomPolicy,
    pending_decision,
)

MODULES = ["agent", "decisions", "errors", "policies", "policy", "policy_agent"]
MODULES += ["notation", "pool", "resignation"]


def a_request() -> DecisionRequest:
    """Return a real request: White's play after its opening 6-1."""
    request = pending_decision(awaiting_play())
    assert request is not None
    return request


VALUE_OBJECTS = [
    pytest.param(Decision(action=Action.ROLL), id="Decision"),
    pytest.param(a_request(), id="DecisionRequest"),
]


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_ai.__version__ == version("backgammon-ai")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_ai").joinpath("py.typed").is_file()


def test_the_runtime_dependencies_are_the_engine_and_numpy() -> None:
    # numpy serves the TD network (BG-53); the Anthropic SDK is optional: the llm
    # extra's (BG-34).
    required = [line for line in requires("backgammon-ai") or [] if "extra" not in line]

    assert required == ["backgammon-engine", "numpy==2.5.5"]


@pytest.mark.parametrize(
    "name",
    [
        "Policy",
        "Agent",
        "DecisionRequest",
        "Decision",
        "DecisionKind",
        "Action",
        "RandomPolicy",
        "PolicyAgent",
        "PolicyPool",
        "pending_decision",
        "policy_decision",
        "answer_resignation",
    ],
)
def test_the_ticket_names_are_exported_from_the_package(name: str) -> None:
    assert name in backgammon_ai.__all__


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_ai.{module}").__all__
    }

    assert set(backgammon_ai.__all__) == public | {"__version__"}
    for name in backgammon_ai.__all__:
        assert hasattr(backgammon_ai, name), name


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")


def test_the_packages_classes_follow_their_protocols() -> None:
    # The annotations are the test: the type checker checks each assignment.
    policy: Policy = RandomPolicy(random.Random(0))  # noqa: S311 - reproducible play
    with PolicyPool(workers=1) as pool:
        agent: Agent = PolicyAgent(policy, pool=pool, fallback=policy, deadline=1)

        assert agent.decide is not None
