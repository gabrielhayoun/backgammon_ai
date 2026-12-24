"""The storage codec: events and states as versioned JSON (BG-35, U004 to U007, U009).

Every value goes through ``json.dumps`` and ``json.loads``, as ``jsonb`` would take it,
before it is decoded. The pinned formats below are the stored contract: a change to one
must come with a new schema version and an upcaster, never as an edit of the expected
JSON (ADR-009).
"""

import json
from dataclasses import replace
from typing import Any, Final, get_args

import pytest
from server_builders import BLACK, WHITE, awaiting_play, created, run
from server_stores import every_event, states_of_every_phase

from backgammon_engine import (
    CheckerMove,
    CrawfordStatus,
    Cube,
    CubeDropped,
    CubeOffered,
    CubeTaken,
    Dice,
    DiceRolled,
    Event,
    GameStarted,
    GameState,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchSettings,
    MatchState,
    MatchWon,
    OpeningRolled,
    Phase,
    Play,
    PlayId,
    PlayMade,
    Point,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    Score,
    SeatId,
    SubmitPlay,
    TurnPassed,
    Variant,
    VariantName,
    WinLevel,
    counts_from,
    encode_match_id,
    encode_position_id,
    starting_board,
)
from backgammon_server.infrastructure.postgres.codec import (
    EVENT_SCHEMA_VERSIONS,
    SNAPSHOT_SCHEMA_VERSION,
    EncodedEvent,
    GnubgIds,
    decode_event,
    decode_state,
    encode_event,
    encode_state,
    gnubg_ids,
)
from backgammon_server.infrastructure.postgres.readers import CodecError

START: Final = [0] * 6 + [5, 0, 3, 0, 0, 0, 0, 5] + [0] * 10 + [2, 0]
"""The standard start, one side's 26 counts, as a snapshot stores them."""

NINE_POINTS: Final = MatchSettings(length=9, crawford=True, jacoby=False)

GNUBG_EXAMPLE: Final = MatchState(
    settings=NINE_POINTS,
    phase=Phase.AWAITING_PLAY,
    score=Score(white=2, black=4),
    game=GameState(
        board=starting_board(),
        turn=BLACK,
        cube=Cube(value=2, owner=WHITE),
        dice=Dice(5, 2),
    ),
    game_number=3,
)
"""GNU Backgammon's own example of a Match ID: 2-4 in a 9-point match, White owning a
2-cube, Black to play 5-2."""


def through_json(value: object) -> object:
    """Return ``value`` as ``jsonb`` gives it back: dumped to text, then loaded."""
    loaded: object = json.loads(json.dumps(value))
    return loaded


def editable_snapshot(state: MatchState) -> dict[str, Any]:
    """Return the stored JSON of ``state``, loaded, for a test to damage."""
    loaded: dict[str, Any] = json.loads(json.dumps(encode_state(state)))
    return loaded


def round_trip(event: Event) -> Event:
    encoded = encode_event(event)
    return decode_event(
        encoded.event_type, encoded.schema_version, through_json(encoded.payload)
    )


# --------------------------------------------------------------------- events


@pytest.mark.parametrize("event", every_event(), ids=lambda event: type(event).__name__)
def test_every_event_reads_back_equal_through_json(event: Event) -> None:
    decoded = round_trip(event)

    assert decoded == event
    assert type(decoded) is type(event)


@pytest.mark.parametrize("event", every_event(), ids=lambda event: type(event).__name__)
def test_an_event_is_stored_under_its_type_at_its_schema_version(event: Event) -> None:
    encoded = encode_event(event)

    assert encoded.event_type == type(event).__name__
    assert encoded.schema_version == EVENT_SCHEMA_VERSIONS[encoded.event_type] == 1


def test_every_event_type_of_the_engine_has_a_schema_version() -> None:
    names = {kind.__name__ for kind in get_args(Event.__value__)}

    assert set(EVENT_SCHEMA_VERSIONS) == names
    assert len(names) == 15


def test_an_encoded_event_is_a_frozen_value() -> None:
    encoded = encode_event(TurnPassed(side=WHITE))

    assert encoded == EncodedEvent(
        event_type="TurnPassed", schema_version=1, payload={"side": "white"}
    )
    with pytest.raises(AttributeError):
        encoded.event_type = "CubeOffered"  # type: ignore[misc]


# --------------------------------------------------------------------- states


@pytest.mark.parametrize(
    "state", states_of_every_phase().values(), ids=list(states_of_every_phase())
)
def test_states_of_every_phase_read_back_equal_through_json(state: MatchState) -> None:
    assert decode_state(through_json(encode_state(state))) == state


def test_the_snapshot_format_is_at_version_one() -> None:
    assert SNAPSHOT_SCHEMA_VERSION == 1


# --------------------------------------------------------------------- pinned formats

PLAY: Final = Play(
    (
        CheckerMove(from_point=Point(8), to_point=Point(5), die=3),
        CheckerMove(from_point=Point(6), to_point=Point(5), die=1, hit=True),
    )
)

PINNED_EVENTS: Final[list[tuple[Event, dict[str, object]]]] = [
    (
        MatchCreated(
            settings=MatchSettings(
                length=None, crawford=False, jacoby=True, max_cube=8
            ),
            white=SeatId("alice"),
            black=SeatId("bot-random"),
        ),
        {
            "settings": {
                "length": None,
                "crawford": False,
                "jacoby": True,
                "max_cube": 8,
                "variant": "standard",
            },
            "white": "alice",
            "black": "bot-random",
        },
    ),
    (
        GameStarted(
            number=4, score=Score(white=2, black=3), crawford=CrawfordStatus.CRAWFORD
        ),
        {"number": 4, "score": {"white": 2, "black": 3}, "crawford": "crawford"},
    ),
    (OpeningRolled(dice=Dice(2, 2), opener=None), {"dice": [2, 2], "opener": None}),
    (OpeningRolled(dice=Dice(3, 1), opener=WHITE), {"dice": [3, 1], "opener": "white"}),
    (DiceRolled(side=BLACK, dice=Dice(6, 4)), {"side": "black", "dice": [6, 4]}),
    (
        PlayMade(side=WHITE, play=PLAY),
        {
            "side": "white",
            "play": [
                {"from": 8, "to": 5, "die": 3, "hit": False},
                {"from": 6, "to": 5, "die": 1, "hit": True},
            ],
        },
    ),
    (PlayMade(side=BLACK, play=Play()), {"side": "black", "play": []}),
    (TurnPassed(side=BLACK), {"side": "black"}),
    (CubeOffered(side=WHITE), {"side": "white"}),
    (CubeTaken(side=BLACK), {"side": "black"}),
    (CubeDropped(side=BLACK), {"side": "black"}),
    (
        ResignOffered(side=WHITE, level=WinLevel.GAMMON),
        {"side": "white", "level": "gammon"},
    ),
    (ResignAccepted(side=BLACK), {"side": "black"}),
    (ResignRejected(side=BLACK), {"side": "black"}),
    (
        GameWon(winner=BLACK, level=WinLevel.BACKGAMMON, points=6),
        {"winner": "black", "level": "backgammon", "points": 6},
    ),
    (MatchWon(winner=WHITE), {"winner": "white"}),
    (MatchForfeited(side=WHITE), {"side": "white"}),
]


@pytest.mark.parametrize(
    ("event", "payload"),
    PINNED_EVENTS,
    ids=[type(event).__name__ for event, _ in PINNED_EVENTS],
)
def test_each_event_type_keeps_its_stored_format(
    event: Event, payload: dict[str, object]
) -> None:
    assert through_json(encode_event(event).payload) == payload
    assert decode_event(type(event).__name__, 1, payload) == event


def test_a_snapshot_between_games_keeps_its_stored_format() -> None:
    assert through_json(encode_state(created())) == {
        "settings": {
            "length": 5,
            "crawford": True,
            "jacoby": False,
            "max_cube": 64,
            "variant": "standard",
        },
        "phase": "game_over",
        "score": {"white": 0, "black": 0},
        "game": None,
        "game_number": 0,
        "crawford": "none",
        "resignation": None,
        "winner": None,
    }


def test_a_snapshot_in_a_game_keeps_its_stored_format() -> None:
    assert through_json(encode_state(GNUBG_EXAMPLE)) == {
        "settings": {
            "length": 9,
            "crawford": True,
            "jacoby": False,
            "max_cube": 64,
            "variant": "standard",
        },
        "phase": "awaiting_play",
        "score": {"white": 2, "black": 4},
        "game": {
            "board": {"white": START, "black": START, "variant": "standard"},
            "turn": "black",
            "cube": {"value": 2, "owner": "white"},
            "dice": [5, 2],
        },
        "game_number": 3,
        "crawford": "none",
        "resignation": None,
        "winner": None,
    }


# --------------------------------------------------------------------- refusals


def test_an_unknown_event_type_is_refused_naming_it() -> None:
    with pytest.raises(CodecError, match="no event type is called 'CheckersExploded'"):
        decode_event("CheckersExploded", 1, {})


@pytest.mark.parametrize("version", [0, 2])
def test_an_unknown_schema_version_is_refused_naming_both_versions(
    version: int,
) -> None:
    with pytest.raises(CodecError) as raised:
        decode_event("DiceRolled", version, {"side": "white", "dice": [3, 1]})

    message = str(raised.value)
    assert f"DiceRolled events of schema version {version}" in message
    assert "reads version 1" in message


@pytest.mark.parametrize(
    ("event_type", "payload", "expected"),
    [
        ("TurnPassed", ["white"], "the TurnPassed event: expected an object, not list"),
        ("DiceRolled", {"side": "white"}, "the DiceRolled event has no 'dice'"),
        (
            "DiceRolled",
            {"side": "white", "dice": "31"},
            "the DiceRolled event.dice: expected a list, not str",
        ),
        (
            "DiceRolled",
            {"side": "purple", "dice": [3, 1]},
            "the DiceRolled event.side: expected one of 'white', 'black', not 'purple'",
        ),
        (
            "DiceRolled",
            {"side": "white", "dice": [7, 1]},
            r"the DiceRolled event.dice\[0\]: expected a die from 1 to 6, not 7",
        ),
        (
            "DiceRolled",
            {"side": "white", "dice": [3]},
            "the DiceRolled event.dice: expected two dice, not 1",
        ),
        (
            "GameWon",
            {"winner": "black", "level": "single", "points": True},
            "the GameWon event.points: expected a whole number, not bool",
        ),
        (
            "PlayMade",
            {"side": "white", "play": [{"from": 8, "to": 5, "die": 3, "hit": 0}]},
            r"the PlayMade event.play\[0\].hit: expected true or false, not int",
        ),
        (
            "PlayMade",
            {"side": "white", "play": [{"from": 8, "to": 4, "die": 3, "hit": False}]},
            "the PlayMade event: moving from 8 to 4 covers 4 pips",
        ),
        (
            "MatchCreated",
            {
                "settings": {
                    "length": 5,
                    "crawford": True,
                    "jacoby": False,
                    "max_cube": 64,
                    "variant": "nackgammon",
                },
                "white": "alice",
                "black": "bob",
            },
            "the MatchCreated event: no variant is called 'nackgammon'",
        ),
        (
            "OpeningRolled",
            {"dice": [3, 1], "opener": 1},
            "the OpeningRolled event.opener: expected one of 'white', 'black', not 1",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) and " " not in value else None,
)
def test_a_malformed_payload_is_refused_naming_the_place(
    event_type: str, payload: object, expected: str
) -> None:
    with pytest.raises(CodecError, match=expected):
        decode_event(event_type, 1, payload)


def test_an_engine_refusal_while_decoding_is_kept_as_the_cause() -> None:
    payload = {"side": "white", "play": [{"from": 8, "to": 4, "die": 3, "hit": False}]}

    with pytest.raises(CodecError) as raised:
        decode_event("PlayMade", 1, payload)

    assert raised.value.__cause__ is not None


def test_a_snapshot_must_be_an_object() -> None:
    with pytest.raises(CodecError, match="the snapshot: expected an object, not list"):
        decode_state([1, 2])


def test_a_snapshot_the_engine_refuses_is_refused_naming_the_rule() -> None:
    snapshot = editable_snapshot(awaiting_play())
    snapshot["game"]["board"]["white"] = [*START[:6], 4, *START[7:]]

    with pytest.raises(CodecError, match="White has 14 checkers") as raised:
        decode_state(snapshot)

    assert raised.value.__cause__ is not None


def test_a_snapshot_without_dice_while_a_play_is_awaited_is_refused() -> None:
    snapshot = editable_snapshot(awaiting_play())
    snapshot["game"]["dice"] = None

    with pytest.raises(CodecError, match="needs dice to play"):
        decode_state(snapshot)


def test_a_board_must_hold_whole_numbers() -> None:
    snapshot = editable_snapshot(awaiting_play())
    snapshot["game"]["board"]["black"][6] = "5"

    with pytest.raises(
        CodecError,
        match=r"the snapshot.game.board.black\[6\]: expected a whole number, not str",
    ):
        decode_state(snapshot)


# --------------------------------------------------------------------- GNUBG IDs


def test_a_game_stores_its_position_id_and_the_match_id() -> None:
    ids = gnubg_ids(GNUBG_EXAMPLE)

    assert ids == GnubgIds(
        position_id=encode_position_id(starting_board(), BLACK),
        match_id=encode_match_id(GNUBG_EXAMPLE),
    )
    assert ids.match_id == "QYkqASAAIAAA"


def test_the_opening_position_has_gnu_backgammons_id() -> None:
    assert gnubg_ids(awaiting_play()).position_id == "4HPwATDgc/ABMA"


def test_between_games_there_is_a_match_id_but_no_position_id() -> None:
    state = created()

    assert gnubg_ids(state) == GnubgIds(
        position_id=None, match_id=encode_match_id(state)
    )


def test_a_game_before_rolling_has_both_ids_too() -> None:
    state = run(awaiting_play(), SubmitPlay(side=WHITE, play_id=PlayId(0)))

    ids = gnubg_ids(state)

    assert state.phase is Phase.TURN_START
    assert state.game is not None
    assert ids.position_id == encode_position_id(state.game.board, BLACK)
    assert ids.match_id == encode_match_id(state)


def test_a_match_too_long_for_a_match_id_stores_none() -> None:
    state = MatchState(
        settings=MatchSettings(length=40_000, crawford=True, jacoby=False),
        phase=Phase.GAME_OVER,
    )

    assert gnubg_ids(state) == GnubgIds(position_id=None, match_id=None)


def test_a_variant_too_large_for_a_position_id_stores_none() -> None:
    sixteen = Variant(
        name=VariantName("sixteen"),
        start_layout=counts_from({24: 2, 13: 5, 8: 4, 6: 5}),
        checkers_per_side=16,
    )
    state = MatchState(
        settings=replace(NINE_POINTS, variant=sixteen),
        phase=Phase.TURN_START,
        game=GameState(board=starting_board(sixteen), turn=WHITE),
        game_number=1,
    )

    ids = gnubg_ids(state)

    assert ids.position_id is None
    assert ids.match_id == encode_match_id(state)
