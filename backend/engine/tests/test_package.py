"""Packaging and public-API tests for :mod:`backgammon_engine`."""

import dataclasses
from importlib import import_module
from importlib.metadata import requires, version
from importlib.resources import files

import pytest

import backgammon_engine
from backgammon_engine import (
    STANDARD,
    TRANSITIONS,
    CheckerMove,
    CreateMatch,
    Cube,
    Dice,
    GameState,
    GameWon,
    GraphEdge,
    GraphNode,
    MatchSettings,
    MatchState,
    NodeId,
    OpeningRolled,
    Phase,
    Play,
    PlayGraph,
    PlayId,
    Point,
    Roll,
    Score,
    SeatId,
    Side,
    WinLevel,
    starting_board,
)

MODULES = ["board", "codecs", "cube", "dice", "errors", "keys", "match", "movegen"]
MODULES += ["play", "points", "side", "state", "variants"]

SETTINGS = MatchSettings(length=5, crawford=True, jacoby=False, max_cube=64)
GAME = GameState(board=starting_board(), turn=Side.WHITE)
LEAF = GraphNode(id=NodeId(0), play_id=PlayId(0))
VALUE_OBJECTS = [
    pytest.param(Dice(3, 1), id="Dice"),
    pytest.param(
        CheckerMove(from_point=Point(8), to_point=Point(5), die=3), id="CheckerMove"
    ),
    pytest.param(Play(), id="Play"),
    pytest.param(starting_board(), id="Board"),
    pytest.param(Cube(), id="Cube"),
    pytest.param(STANDARD, id="Variant"),
    pytest.param(Score(), id="Score"),
    pytest.param(SETTINGS, id="MatchSettings"),
    pytest.param(GAME, id="GameState"),
    pytest.param(
        MatchState(settings=SETTINGS, phase=Phase.TURN_START, game=GAME),
        id="MatchState",
    ),
    pytest.param(
        GraphEdge(
            move=CheckerMove(from_point=Point(8), to_point=Point(5), die=3),
            target=NodeId(1),
        ),
        id="GraphEdge",
    ),
    pytest.param(LEAF, id="GraphNode"),
    pytest.param(PlayGraph(nodes=(LEAF,), plays=(Play(),)), id="PlayGraph"),
    pytest.param(
        CreateMatch(settings=SETTINGS, white=SeatId("alice"), black=SeatId("bob")),
        id="CreateMatch",
    ),
    pytest.param(Roll(side=Side.WHITE, dice=Dice(3, 1)), id="Roll"),
    pytest.param(OpeningRolled(dice=Dice(3, 1), opener=Side.WHITE), id="OpeningRolled"),
    pytest.param(
        GameWon(winner=Side.BLACK, level=WinLevel.GAMMON, points=2), id="GameWon"
    ),
    pytest.param(TRANSITIONS[0], id="Transition"),
]


def test_exposes_the_installed_distribution_version() -> None:
    assert backgammon_engine.__version__ == version("backgammon-engine")


def test_ships_the_py_typed_marker_so_type_checkers_trust_it() -> None:
    assert files("backgammon_engine").joinpath("py.typed").is_file()


def test_the_engine_declares_no_runtime_dependency() -> None:
    assert not requires("backgammon-engine")


@pytest.mark.parametrize(
    "name",
    [
        "Side",
        "Dice",
        "CheckerMove",
        "Play",
        "Board",
        "Cube",
        "MatchSettings",
        "GameState",
        "MatchState",
    ],
)
def test_the_ticket_value_objects_are_exported_from_the_package(name: str) -> None:
    assert name in backgammon_engine.__all__


@pytest.mark.parametrize(
    "name",
    [
        "reference_plays",
        "legal_plays",
        "legal_moves",
        "apply_move",
        "apply_play",
        "position_key",
        "PositionKey",
        "IllegalMoveError",
        "play_graph",
        "PlayGraph",
        "GraphNode",
        "GraphEdge",
        "NodeId",
        "PlayId",
        "InvalidGraphError",
        "UnknownPlayError",
    ],
)
def test_the_move_generation_names_are_exported_from_the_package(name: str) -> None:
    assert name in backgammon_engine.__all__


@pytest.mark.parametrize(
    "name",
    [
        "MatchDecider",
        "Command",
        "Event",
        "CreateMatch",
        "StartGame",
        "SubmitPlay",
        "OfferDouble",
        "TakeDouble",
        "DropDouble",
        "OfferResignation",
        "AcceptResignation",
        "RejectResignation",
        "Forfeit",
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
        "TRANSITIONS",
        "Transition",
        "accepted_commands",
        "state_diagram",
        "win_level",
        "game_points",
        "WinLevel",
        "CrawfordStatus",
        "DEFAULT_MAX_CUBE",
        "IllegalCommandError",
        "WrongPhaseError",
        "WrongSideError",
        "CubeUnavailableError",
    ],
)
def test_the_match_names_are_exported_from_the_package(name: str) -> None:
    assert name in backgammon_engine.__all__


@pytest.mark.parametrize(
    "name",
    [
        "PositionId",
        "MatchId",
        "encode_position_id",
        "decode_position_id",
        "encode_match_id",
        "decode_match_id",
        "InvalidPositionIdError",
        "InvalidMatchIdError",
    ],
)
def test_the_codec_names_are_exported_from_the_package(name: str) -> None:
    assert name in backgammon_engine.__all__


def test_the_package_exports_exactly_the_public_names_of_its_modules() -> None:
    public = {
        name
        for module in MODULES
        for name in import_module(f"backgammon_engine.{module}").__all__
    }

    assert set(backgammon_engine.__all__) == public | {"__version__"}
    for name in backgammon_engine.__all__:
        assert hasattr(backgammon_engine, name), name


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_cannot_be_changed_in_place(value: object) -> None:
    assert dataclasses.is_dataclass(value)
    first_field = dataclasses.fields(value)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(value, first_field, None)


@pytest.mark.parametrize("value", VALUE_OBJECTS)
def test_value_objects_use_slots_instead_of_an_instance_dict(value: object) -> None:
    assert not hasattr(value, "__dict__")


def test_sides_cannot_be_changed_either() -> None:
    with pytest.raises(AttributeError):
        Side.WHITE.value = "red"  # type: ignore[misc]  # on purpose: it is read-only
