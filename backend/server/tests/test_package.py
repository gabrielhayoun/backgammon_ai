"""Packaging and public-API tests for :mod:`backgammon_server`."""

import dataclasses
import re
from datetime import timedelta
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files

import pytest
from ai_test_policies import ScriptedPolicy
from server_builders import ALICE, NOW, RANDOM, created
from server_sessions import InstantAgent, SessionRig

import backgammon_server
from backgammon_engine import MatchCreated, PlayId, SeatId, Side, WinLevel
from backgammon_server import application
from backgammon_server.application import (
    ActingSeat,
    AgainstBot,
    AgentSeat,
    AnswerDouble,
    AnswerResignation,
    AuthenticatedBot,
    BotEntry,
    BotToken,
    BotTokenId,
    ChoosePlay,
    CleanUpReport,
    ClientSeat,
    CmdId,
    Double,
    FoldedEvent,
    GuestSession,
    HotSeat,
    IssuedToken,
    LoadedMatch,
    MatchId,
    MatchRecord,
    MatchSeats,
    MatchSnapshot,
    MissedEvents,
    NewMatch,
    NewToken,
    Participation,
    PendingDecision,
    Player,
    Principal,
    RecordedEvent,
    RemovedGuests,
    Resign,
    ResolvedSession,
    RollDice,
    Seats,
    Session,
    SessionGrant,
    SessionId,
    SessionPolicy,
    StartNextGame,
    TokenHash,
    TurnCommand,
    TurnId,
    TurnOutcome,
)

MODULES = [
    "access",
    "actions",
    "analysis",
    "bot_decisions",
    "bot_matches",
    "bot_tokens",
    "catalogue",
    "catch_up",
    "chances",
    "clean_up_guests",
    "commentary",
    "create_guest",
    "errors",
    "exhibitions",
    "get_bot_match",
    "get_match_replay",
    "get_match_snapshot",
    "handle_turn_command",
    "history",
    "identity",
    "ids",
    "list_bot_matches",
    "list_my_matches",
    "llm_guards",
    "llm_usage",
    "loading",
    "match_session",
    "match_sessions",
    "matches",
    "operator_bots",
    "operator_llm",
    "participation",
    "ports",
    "resolve_principal",
    "seats",
    "set_up_bot_match",
    "start_bot_match",
    "start_match",
    "summaries",
    "verify_bot_token",
]

SEATS = Seats(white=ALICE.id, black=RANDOM.id)
CLIENT_SEAT = ClientSeat(user_id=ALICE.id)
AGENT_SEAT = AgentSeat(
    principal=Principal.of(RANDOM), agent=InstantAgent(ScriptedPolicy())
)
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
    token_hash=TokenHash("digest-1"),
    user_id=ALICE.id,
    created_at=NOW,
    expires_at=NOW + timedelta(days=1),
)
GRANT = SessionGrant(secret=SessionId("s-1"), max_age=timedelta(days=30))
TOKEN = BotToken(
    id=BotTokenId("t-1"),
    bot_id=RANDOM.id,
    label=None,
    prefix="bgb_abcdefgh",
    token_hash=TokenHash("digest"),
    created_at=NOW,
)
VALUE_OBJECTS = [
    ALICE,
    SESSION,
    TOKEN,
    NewToken(secret="s", prefix="p", token_hash=TokenHash("h")),  # noqa: S106
    IssuedToken(token=TOKEN, secret="s"),  # noqa: S106
    AuthenticatedBot(principal=Principal.of(RANDOM), token_id=BotTokenId("t-1")),
    BotEntry(bot=RANDOM, tokens=(TOKEN,), built_in=True),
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
    GuestSession(
        principal=Principal.of(ALICE),
        session=SESSION,
        grant=GRANT,
    ),
    GRANT,
    SessionPolicy(),
    ResolvedSession(principal=Principal.of(ALICE), grant=GRANT),
    RemovedGuests(guests=1, sessions=2),
    CleanUpReport(guests=1, sessions=2, cutoff=NOW),
    LoadedMatch(record=RECORD, state=created(), version=1),
    CLIENT_SEAT,
    AGENT_SEAT,
    MatchSeats(white=CLIENT_SEAT, black=AGENT_SEAT),
    ActingSeat(side=Side.WHITE, seat=CLIENT_SEAT),
    PendingDecision(
        match_id=MatchId("m-1"),
        user_id=ALICE.id,
        side=Side.WHITE,
        turn_id=TurnId(1),
        state=created(),
    ),
    SessionRig().ports,
    Participation(
        match_id=MatchId("m-1"),
        sides=frozenset({Side.WHITE}),
        white=Player.of(ALICE),
        black=Player.of(RANDOM),
    ),
    FoldedEvent(recorded=EVENT, state=created()),
    MissedEvents(
        events=(FoldedEvent(recorded=EVENT, state=created()),),
        state=created(),
        version=1,
    ),
]


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_server.__version__ == version("backgammon-server")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_server").joinpath("py.typed").is_file()


def test_the_runtime_dependencies_are_the_ones_the_layers_need() -> None:
    def name(requirement: str) -> str:
        found = re.match(r"[A-Za-z0-9._-]+", requirement)
        assert found is not None, requirement
        return found.group()

    names = {name(requirement) for requirement in requires("backgammon-server") or []}

    assert names == {
        "alembic",
        "backgammon-ai",
        "backgammon-engine",
        "backgammon-protocol",
        "fastapi",
        "prometheus-client",
        "psycopg",
        "pydantic",
        "sqlalchemy",
        "starlette",
        "uvicorn",
        "websockets",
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
