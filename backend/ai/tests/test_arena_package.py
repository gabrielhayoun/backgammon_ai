"""The arena's public API and its console script."""

import dataclasses
import random
from importlib import import_module
from importlib.metadata import entry_points

import pytest

from backgammon_ai import arena
from backgammon_ai.arena import (
    REGISTRY,
    GameRecord,
    Interval,
    MatchRecord,
    MatchSeries,
    Pairing,
    PolicyBot,
    RoundRobin,
    Series,
    Summary,
    Tally,
    main,
)
from backgammon_ai.policies import RandomPolicy
from backgammon_engine import MatchSettings, Side, WinLevel

MODULES = ["cli", "errors", "games", "match_log", "match_report", "matches"]
MODULES += ["pubeval", "registry", "report", "roundrobin", "seats", "stats"]
MODULES += ["terminal", "instruments", "recording", "spend"]

THREE_POINTS = MatchSettings(length=3, crawford=True, jacoby=False)

TALLY = Tally(wins=1, gammons=0, backgammons=0, points=1)

VALUE_OBJECTS = [
    pytest.param(Series(games=2, seed=1), id="Series"),
    pytest.param(
        GameRecord(
            index=0,
            first=Side.WHITE,
            winner=Side.WHITE,
            level=WinLevel.SINGLE,
            points=1,
        ),
        id="GameRecord",
    ),
    pytest.param(TALLY, id="Tally"),
    pytest.param(
        Summary(
            games=1,
            units=1,
            first=TALLY,
            second=TALLY,
            win_rate=1.0,
            win_interval=Interval(low=0.2, high=1.0),
            points_per_game=1.0,
            points_interval=None,
        ),
        id="Summary",
    ),
    pytest.param(Interval(low=0.0, high=1.0), id="Interval"),
    pytest.param(
        MatchSeries(matches=2, seed=1, settings=THREE_POINTS), id="MatchSeries"
    ),
    pytest.param(
        MatchRecord(
            index=0,
            first=Side.WHITE,
            winner=Side.WHITE,
            first_score=3,
            second_score=0,
            games=(),
        ),
        id="MatchRecord",
    ),
    pytest.param(Pairing(first="a", second="b", seed=1), id="Pairing"),
    pytest.param(
        RoundRobin(names=("a", "b"), matches=2, seed=1, settings=THREE_POINTS),
        id="RoundRobin",
    ),
    pytest.param(
        PolicyBot(name="random", summary="At random.", build=RandomPolicy),
        id="PolicyBot",
    ),
]


def test_the_arena_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_ai.arena.{module}").__all__
    }

    assert set(arena.__all__) == public
    for name in arena.__all__:
        assert hasattr(arena, name), name


def test_the_command_is_installed_as_backgammon_arena() -> None:
    (script,) = entry_points(group="console_scripts", name="backgammon-arena")

    assert script.value == "backgammon_ai.arena.cli:main"
    assert script.load() is main


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")


def test_the_built_in_bots_build_from_a_seeded_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The LLM bots are built only with a key: placeholders, as no bot decides here.
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", "test-placeholder-not-an-api-key")
    monkeypatch.setenv("BG_OPENAI_API_KEY", "test-placeholder-not-an-openai-key")
    for bot in REGISTRY.bots:
        assert bot.build(random.Random(1)) is not None  # noqa: S311 - reproducible
