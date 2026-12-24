"""The Claude agent's package: its public names, its values, and the ``llm`` extra."""

import dataclasses
from importlib import import_module
from importlib.metadata import requires

import pytest
from ai_test_claude import USAGE, reply

import backgammon_ai
from backgammon_ai import llm
from backgammon_ai.llm import (
    Choice,
    ClaudeAgent,
    ClaudeCall,
    ClaudeRequest,
    ClaudeSettings,
    claude_agent_from_environ,
)

MODULES = ["agent", "anthropic_client", "client", "environment", "errors", "prompt"]
MODULES += ["reply", "settings"]

VALUE_OBJECTS = [
    pytest.param(ClaudeSettings(), id="ClaudeSettings"),
    pytest.param(
        ClaudeRequest(
            model="claude-opus-5-5",
            effort="medium",
            max_tokens=8_000,
            instructions="I.",
            message="M.",
            schema={},
        ),
        id="ClaudeRequest",
    ),
    pytest.param(reply("{}"), id="ClaudeReply"),
    pytest.param(USAGE, id="TokenUsage"),
    pytest.param(Choice(play_id=0, comment=""), id="Choice"),
    pytest.param(
        ClaudeCall(model="claude-opus-5-5", effort="medium", usage=None),
        id="ClaudeCall",
    ),
]


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_ai.llm.{module}").__all__
    }

    assert set(llm.__all__) == public
    for name in llm.__all__:
        assert hasattr(llm, name), name


def test_the_ticket_names_are_exported() -> None:
    assert ClaudeAgent.__module__ == "backgammon_ai.llm.agent"
    assert callable(claude_agent_from_environ)


def test_the_package_root_leaves_the_claude_agent_to_its_package() -> None:
    assert not set(llm.__all__) & set(backgammon_ai.__all__)


def test_the_llm_extra_brings_the_anthropic_sdk() -> None:
    extras = [line for line in requires("backgammon-ai") or [] if "extra" in line]

    assert len(extras) == 1
    assert extras[0].startswith("anthropic>=2.19.0,<2.20")
    assert "extra == 'llm'" in extras[0]


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")
