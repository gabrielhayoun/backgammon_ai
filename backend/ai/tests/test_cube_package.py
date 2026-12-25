"""The cube package: its public names, and that its values are frozen."""

import dataclasses
from importlib import import_module

import pytest

import backgammon_ai.cube
from backgammon_ai.cube import Chances, CubeSituation

MODULES = (
    "chances",
    "equity_table",
    "janowski",
    "match",
    "situation",
    "standard",
    "strategy",
)
"""Every module of the package but the data file, whose names are not re-exported."""


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_ai.cube.{module}").__all__
    }

    assert set(backgammon_ai.cube.__all__) == public
    for name in backgammon_ai.cube.__all__:
        assert hasattr(backgammon_ai.cube, name), name


@pytest.mark.parametrize("value", [Chances(0.5, 0.0, 0.0, 0.0, 0.0), CubeSituation()])
def test_the_values_of_the_package_are_frozen_and_slotted(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)
    assert not hasattr(value, "__dict__")
