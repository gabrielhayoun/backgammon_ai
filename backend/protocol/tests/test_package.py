"""Packaging and public-API tests for :mod:`backgammon_protocol`."""

import re
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files
from typing import Final

import pytest

import backgammon_protocol
from backgammon_protocol.base import WireModel

MODULES: Final = [
    "analysis",
    "arena",
    "base",
    "bot",
    "bot_matches",
    "catalogue",
    "commentary",
    "errors",
    "events",
    "graph",
    "history",
    "mappers",
    "messages",
    "rest",
    "schema",
    "snapshot",
    "vocabulary",
]


def public_names() -> set[str]:
    """Return the public names of every module of the package."""
    return {
        name
        for module in MODULES
        for name in import_module(f"backgammon_protocol.{module}").__all__
    }


def wire_models() -> list[type[WireModel]]:
    """Return every public model of the package, the base excluded."""
    exported = [
        getattr(backgammon_protocol, name) for name in backgammon_protocol.__all__
    ]
    return [
        value
        for value in exported
        if isinstance(value, type)
        and issubclass(value, WireModel)
        and value is not WireModel
    ]


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_protocol.__version__ == version("backgammon-protocol")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_protocol").joinpath("py.typed").is_file()


def test_the_protocol_depends_on_the_engine_and_pydantic_only() -> None:
    declared = requires("backgammon-protocol") or []
    names = {
        re.split(r"[\s<>=!~;\[]", requirement, maxsplit=1)[0]
        for requirement in declared
    }

    assert names == {"backgammon-engine", "pydantic"}


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    assert set(backgammon_protocol.__all__) == public_names() | {"__version__"}
    for name in backgammon_protocol.__all__:
        assert hasattr(backgammon_protocol, name), name


def test_the_models_below_are_the_packages_whole_wire() -> None:
    names = {model.__name__ for model in wire_models()}

    assert {
        "HelloMessage",
        "DecisionRequiredMessage",
        "MatchSnapshot",
        "PlayGraphView",
        "GameWonEvent",
        "CreateMatchRequest",
    } <= names


@pytest.mark.parametrize("model", wire_models(), ids=lambda model: model.__name__)
def test_every_model_is_a_strict_frozen_closed_value(model: type[WireModel]) -> None:
    config = model.model_config

    assert config.get("strict") is True
    assert config.get("frozen") is True
    assert config.get("extra") == "forbid"
    assert config.get("serialize_by_alias") is True
