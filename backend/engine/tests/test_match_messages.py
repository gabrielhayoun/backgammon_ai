"""The match's commands and events: frozen values, and the unions that list them."""

import dataclasses
from typing import get_args

import pytest

from backgammon_engine.dice import Dice
from backgammon_engine.match.commands import (
    AcceptResignation,
    Command,
    CreateMatch,
    DropDouble,
    Forfeit,
    OfferDouble,
    OfferResignation,
    RejectResignation,
    Roll,
    SeatId,
    StartGame,
    SubmitPlay,
    TakeDouble,
)
from backgammon_engine.match.events import (
    CubeDropped,
    CubeOffered,
    CubeTaken,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchWon,
    OpeningRolled,
    PlayMade,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    TurnPassed,
)
from backgammon_engine.movegen.graph import PlayId
from backgammon_engine.play import Play
from backgammon_engine.side import Side
from backgammon_engine.state import CrawfordStatus, MatchSettings, Score, WinLevel

SETTINGS = MatchSettings(length=5, crawford=True, jacoby=False)
WHITE, BLACK = Side.WHITE, Side.BLACK

COMMANDS: list[tuple[object, list[str]]] = [
    (
        CreateMatch(settings=SETTINGS, white=SeatId("alice"), black=SeatId("bob")),
        ["settings", "white", "black"],
    ),
    (StartGame(opening=Dice(3, 1)), ["opening"]),
    (Roll(side=WHITE, dice=Dice(6, 5)), ["side", "dice"]),
    (SubmitPlay(side=WHITE, play_id=PlayId(0)), ["side", "play_id"]),
    (OfferDouble(side=WHITE), ["side"]),
    (TakeDouble(side=BLACK), ["side"]),
    (DropDouble(side=BLACK), ["side"]),
    (OfferResignation(side=WHITE, level=WinLevel.GAMMON), ["side", "level"]),
    (AcceptResignation(side=BLACK), ["side"]),
    (RejectResignation(side=BLACK), ["side"]),
    (Forfeit(side=WHITE), ["side"]),
]

EVENTS: list[tuple[object, list[str]]] = [
    (
        MatchCreated(settings=SETTINGS, white=SeatId("alice"), black=SeatId("bob")),
        ["settings", "white", "black"],
    ),
    (
        GameStarted(number=1, score=Score(), crawford=CrawfordStatus.NONE),
        ["number", "score", "crawford"],
    ),
    (OpeningRolled(dice=Dice(3, 1), opener=WHITE), ["dice", "opener"]),
    (DiceRolled(side=WHITE, dice=Dice(6, 5)), ["side", "dice"]),
    (PlayMade(side=WHITE, play=Play()), ["side", "play"]),
    (TurnPassed(side=WHITE), ["side"]),
    (CubeOffered(side=WHITE), ["side"]),
    (CubeTaken(side=BLACK), ["side"]),
    (CubeDropped(side=BLACK), ["side"]),
    (ResignOffered(side=WHITE, level=WinLevel.SINGLE), ["side", "level"]),
    (ResignAccepted(side=BLACK), ["side"]),
    (ResignRejected(side=BLACK), ["side"]),
    (
        GameWon(winner=WHITE, level=WinLevel.GAMMON, points=2),
        ["winner", "level", "points"],
    ),
    (MatchWon(winner=WHITE), ["winner"]),
    (MatchForfeited(side=BLACK), ["side"]),
]

TICKET_EVENTS = [
    "MatchCreated",
    "GameStarted",
    "OpeningRolled",
    "DiceRolled",
    "PlayMade",
    "TurnPassed",
    "CubeOffered",
    "CubeTaken",
    "CubeDropped",
    "ResignOffered",
    "ResignAccepted",
    "ResignRejected",
    "GameWon",
    "MatchWon",
    "MatchForfeited",
]


def test_the_command_union_lists_every_command() -> None:
    assert list(get_args(Command.__value__)) == [type(value) for value, _ in COMMANDS]


def test_the_event_union_lists_exactly_the_events_of_the_ticket() -> None:
    names = [event.__name__ for event in get_args(Event.__value__)]

    assert names == TICKET_EVENTS
    assert names == [type(value).__name__ for value, _ in EVENTS]


@pytest.mark.parametrize(
    ("value", "fields"),
    [pytest.param(value, fields, id=type(value).__name__) for value, fields in COMMANDS]
    + [
        pytest.param(value, fields, id=type(value).__name__) for value, fields in EVENTS
    ],
)
def test_commands_and_events_are_frozen_keyword_only_values(
    value: object, fields: list[str]
) -> None:
    assert dataclasses.is_dataclass(value)
    assert [field.name for field in dataclasses.fields(value)] == fields
    assert all(field.kw_only for field in dataclasses.fields(value))
    assert not hasattr(value, "__dict__")
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, fields[0], None)


def test_a_tied_opening_roll_names_no_opener() -> None:
    assert OpeningRolled(dice=Dice(4, 4), opener=None).opener is None
