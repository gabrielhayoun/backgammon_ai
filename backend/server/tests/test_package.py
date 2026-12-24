"""Packaging and public-API tests for :mod:`backgammon_server`."""

import dataclasses
import re
from datetime import timedelta
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files

import pytest
from server_builders import ALICE, NOW, RANDOM, created

import backgammon_server
from backgammon_engine import MatchCreated, PlayId, SeatId, WinLevel
from backgammon_server import application
from backgammon_server.application import (
    AgainstBot,
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    CmdId,
    Double,
    GuestSession,
    HotSeat,
    LoadedMatch,
    MatchId,
    MatchRecord,
    MatchSnapshot,
    NewMatch,
    Player,
    Principal,
    RecordedEvent,
    Resign,
    RollDice,
    Seats,
    Session,
    SessionId,
    StartNextGame,
    TurnCommand,
    TurnId,
    TurnOutcome,
)

MODULES = [
    "access",
    "actions",
    "create_guest",
    "errors",
    "get_match_snapshot",
    "handle_turn_command",
    "identity",
    "ids",
    "loading",
    "matches",
    "ports",
    "resolve_principal",
    "start_match",
]

SEATS = Seats(white=ALICE.id, black=RANDOM.id)
RECORD = MatchRecord(
    match_id=MatchId("m-1"),
    seats=SEATS,
    state=created(),
    version=1,
    created_at=NOW,
    updated_at=NOW,
)
EVENT = RecordedEvent(
    seq=1,
    event=MatchCreated(
        settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
    ),
    cmd_id=None,
    recorded_at=NOW,
)
SESSION = Session(
    id=SessionId("s-1"),
    user_id=ALICE.id,
    created_at=NOW,
    expires_at=NOW + timedelta(days=1),
)
VALUE_OBJECTS = [
    ALICE,
    SESSION,
    Principal.of(ALICE),
    SEATS,
    Player.of(ALICE),
    RECORD,
    EVENT,
    MatchSnapshot(
        match_id=MatchId("m-1"),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
        state=created(),
        version=1,
    ),
    StartNextGame(),
    RollDice(),
    ChoosePlay(play_id=PlayId(0)),
    Double(),
    AnswerDouble(take=True),
    Resign(level=WinLevel.SINGLE),
    AnswerResignation(accept=False),
    TurnCommand(
        match_id=MatchId("m-1"), cmd_id=CmdId("c-1"), turn_id=TurnId(1), action=Double()
    ),
    TurnOutcome(
        match_id=MatchId("m-1"),
        cmd_id=CmdId("c-1"),
        events=(EVENT,),
        state=created(),
        version=1,
        duplicate=False,
    ),
    AgainstBot(bot_id=RANDOM.id),
    HotSeat(),
    NewMatch(settings=created().settings, opponent=HotSeat()),
    GuestSession(principal=Principal.of(ALICE), session=SESSION),
    LoadedMatch(record=RECORD, state=created(), version=1),
]


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_server.__version__ == version("backgammon-server")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_server").joinpath("py.typed").is_file()


def test_the_runtime_dependencies_are_the_engine_the_protocol_and_the_web() -> None:
    def name(requirement: str) -> str:
        found = re.match(r"[A-Za-z0-9._-]+", requirement)
        assert found is not None, requirement
        return found.group()

    names = {name(requirement) for requirement in requires("backgammon-server") or []}

    assert names == {
        "backgammon-engine",
        "backgammon-protocol",
        "fastapi",
        "pydantic",
        "starlette",
        "uvicorn",
    }


def test_the_application_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_server.application.{module}").__all__
    }

    assert set(application.__all__) == public
    assert len(application.__all__) == len(public)
    for name in application.__all__:
        assert hasattr(application, name), name


@pytest.mark.parametrize("value", VALUE_OBJECTS, ids=lambda value: type(value).__name__)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    fields = dataclasses.fields(value)
    name = fields[0].name if fields else "anything"

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, name, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS, ids=lambda value: type(value).__name__)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")
