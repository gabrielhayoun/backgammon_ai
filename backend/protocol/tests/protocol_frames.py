"""Frames written by hand, as a client or the server sends them (spec BG-19, T001).

The protocol's tests import this module as ``protocol_frames``: the root
``pyproject.toml`` puts the protocol's tests folder on pytest's ``pythonpath``. Its
name carries the package's prefix, so it never shadows a helper of the engine's tests,
which share the path.

The frames are independent of the mappers: they are what the wire carries, written out
by hand, so the models can be checked against them rather than against themselves.
"""

import json
from typing import Final

COMMAND_ID: Final = "01940b2e-6a00-7123-8456-0123456789ab"
"""A UUIDv7, written canonically: version digit 7, variant digit 8."""

OTHER_COMMAND_ID: Final = "01940b2e-6a00-7124-9fed-cba987654321"
"""Another UUIDv7, a millisecond later: variant digit 9."""

START: Final = (
    0,
    0,
    0,
    0,
    0,
    0,
    5,
    0,
    3,
    0,
    0,
    0,
    0,
    5,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    0,
    2,
    0,
)
"""A side's counts at the start of a game: 2 on its 24, 5 on its 13, 3 on its 8 and 5
on its 6."""

FIVE_POINTS: Final[dict[str, object]] = {
    "length": 5,
    "crawford": True,
    "jacoby": False,
    "max_cube": 64,
    "variant": "standard",
}
"""A 5-point match with the Crawford rule."""

AWAITING_WHITES_OPENING: Final[dict[str, object]] = {
    "settings": FIVE_POINTS,
    "phase": "awaiting_play",
    "score": {"white": 0, "black": 0},
    "game_number": 1,
    "crawford": "none",
    "game": {
        "board": {"white": list(START), "black": list(START)},
        "turn": "white",
        "cube": {"value": 1, "owner": None},
        "dice": [6, 1],
        "position_id": "4HPwATDgc/ABMA",
    },
    "resignation": None,
    "winner": None,
}
"""The view of a match whose first game has just started: White plays 6-1."""

NEW_MONEY_SESSION: Final[dict[str, object]] = {
    "settings": {
        "length": None,
        "crawford": False,
        "jacoby": True,
        "max_cube": 64,
        "variant": "standard",
    },
    "phase": "game_over",
    "score": {"white": 0, "black": 0},
    "game_number": 0,
    "crawford": "none",
    "game": None,
    "resignation": None,
    "winner": None,
}
"""The view of a money session with the Jacoby rule, before its first game."""

SEATS: Final[dict[str, object]] = {
    "white": {"id": "u-alice", "display_name": "Alice", "kind": "guest"},
    "black": {"id": "bot-random", "display_name": "Random", "kind": "bot"},
}
"""Alice, a guest, against the Random bot."""

SNAPSHOT: Final[dict[str, object]] = {
    "match_id": "m-0190a29b",
    "seq": 4,
    "seats": SEATS,
    "state": AWAITING_WHITES_OPENING,
}
"""A snapshot of the match after its fourth event."""

THIRTEEN_EIGHT: Final[dict[str, object]] = {"from": 13, "to": 8, "die": 5, "hit": False}
NINE_THREE: Final[dict[str, object]] = {"from": 9, "to": 3, "die": 6, "hit": False}

DEAD_END_GRAPH: Final[dict[str, object]] = {
    "nodes": [
        {
            "id": 0,
            "dice_left": [6, 5],
            "play_id": None,
            "edges": [{**THIRTEEN_EIGHT, "target": 1}, {**NINE_THREE, "target": 2}],
        },
        {
            "id": 1,
            "dice_left": [6],
            "play_id": None,
            "edges": [{**NINE_THREE, "target": 3}],
        },
        {
            "id": 2,
            "dice_left": [5],
            "play_id": None,
            "edges": [{**THIRTEEN_EIGHT, "target": 3}],
        },
        {"id": 3, "dice_left": [], "play_id": 0, "edges": []},
    ],
    "plays": [{"id": 0, "moves": [THIRTEEN_EIGHT, NINE_THREE]}],
}
"""The graph of the golden ``maximum-dice-avoid-the-dead-end``, as the contracts README
shows it: White plays 6-5, 13/8 and 9/3 in either order."""

EVENTS: Final[dict[str, dict[str, object]]] = {
    "match_created": {
        "type": "match_created",
        "settings": FIVE_POINTS,
        "white": "u-alice",
        "black": "bot-random",
    },
    "game_started": {
        "type": "game_started",
        "number": 1,
        "score": {"white": 0, "black": 0},
        "crawford": "none",
    },
    "opening_rolled": {"type": "opening_rolled", "dice": [6, 1], "opener": "white"},
    "dice_rolled": {"type": "dice_rolled", "side": "black", "dice": [5, 2]},
    "play_made": {
        "type": "play_made",
        "side": "white",
        "moves": [
            {"from": 13, "to": 7, "die": 6, "hit": False},
            {"from": 8, "to": 7, "die": 1, "hit": False},
        ],
    },
    "turn_passed": {"type": "turn_passed", "side": "black"},
    "cube_offered": {"type": "cube_offered", "side": "black"},
    "cube_taken": {"type": "cube_taken", "side": "white"},
    "cube_dropped": {"type": "cube_dropped", "side": "white"},
    "resign_offered": {"type": "resign_offered", "side": "white", "level": "gammon"},
    "resign_accepted": {"type": "resign_accepted", "side": "black"},
    "resign_rejected": {"type": "resign_rejected", "side": "black"},
    "game_won": {"type": "game_won", "winner": "black", "level": "gammon", "points": 4},
    "match_won": {"type": "match_won", "winner": "black"},
    "match_forfeited": {"type": "match_forfeited", "side": "white"},
}
"""One frame per event type."""

CLIENT_FRAMES: Final[dict[str, dict[str, object]]] = {
    "hello": {"type": "hello", "protocol_version": 1, "last_seq": 0},
    "roll": {"type": "roll", "cmd_id": COMMAND_ID, "turn_id": 7},
    "submit_play": {
        "type": "submit_play",
        "cmd_id": COMMAND_ID,
        "turn_id": 4,
        "play_id": 5,
    },
    "offer_double": {"type": "offer_double", "cmd_id": COMMAND_ID, "turn_id": 7},
    "respond_double": {
        "type": "respond_double",
        "cmd_id": COMMAND_ID,
        "turn_id": 8,
        "response": "take",
    },
    "offer_resign": {
        "type": "offer_resign",
        "cmd_id": COMMAND_ID,
        "turn_id": 9,
        "level": "gammon",
    },
    "respond_resign": {
        "type": "respond_resign",
        "cmd_id": COMMAND_ID,
        "turn_id": 10,
        "accept": False,
    },
    "ready": {"type": "ready", "cmd_id": COMMAND_ID, "turn_id": 1},
}
"""One frame per client message type."""

SERVER_FRAMES: Final[dict[str, dict[str, object]]] = {
    "snapshot": {"type": "snapshot", "snapshot": SNAPSHOT, "commentary": []},
    "event": {
        "type": "event",
        "seq": 4,
        "event": EVENTS["opening_rolled"],
        "state": AWAITING_WHITES_OPENING,
        "commentary": [],
    },
    "ack": {"type": "ack", "cmd_id": COMMAND_ID, "duplicate": False},
    "error": {
        "type": "error",
        "cmd_id": COMMAND_ID,
        "code": "STALE_TURN",
        "message": "the command answers turn 3, but the current turn is 4",
    },
    "presence": {"type": "presence", "white": "online", "black": "offline"},
    "decision_required": {
        "type": "decision_required",
        "turn_id": 4,
        "side": "white",
        "kind": "play",
        "actions": ["submit_play", "offer_resign"],
        "graph": DEAD_END_GRAPH,
        "deadline": "2026-12-24T12:00:30Z",
    },
}
"""One frame per server message type."""

BOT_CLIENT_FRAMES: Final[dict[str, dict[str, object]]] = {
    "hello": {"type": "hello", "protocol_version": 2},
    "command": {
        "type": "command",
        "match_id": "m-0190a29b",
        "command": CLIENT_FRAMES["submit_play"],
    },
}
"""One frame per message a bot sends on its socket (BG-50)."""

BOT_SERVER_FRAMES: Final[dict[str, dict[str, object]]] = {
    "decision": {
        "type": "decision",
        "match_id": "m-0190a29b",
        "turn_id": 4,
        "side": "white",
        "kind": "play",
        "actions": ["submit_play", "offer_resign"],
        "state": AWAITING_WHITES_OPENING,
        "plays": DEAD_END_GRAPH["plays"],
        "deadline": None,
    },
    "ack": {
        "type": "ack",
        "match_id": "m-0190a29b",
        "cmd_id": COMMAND_ID,
        "duplicate": True,
    },
    "error": {
        "type": "error",
        "match_id": "m-0190a29b",
        "cmd_id": COMMAND_ID,
        "code": "LIMIT_REACHED",
        "message": "too many calls: at most 1200 a minute for each token",
        "retry_after": 3,
    },
}
"""One frame per message the server sends on a bot socket (BG-50)."""


def changed(data: dict[str, object], path: str, value: object) -> dict[str, object]:
    """Return a deep copy of ``data`` with the value at ``path`` replaced.

    :param data: A frame.
    :param path: Dotted keys, such as ``game.cube.value``; a key of digits indexes a
        list.
    :param value: The new value.
    """
    copy: dict[str, object] = json.loads(json.dumps(data))
    *parents, last = path.split(".")
    target: object = copy
    for key in parents:
        target = target[int(key)] if isinstance(target, list) else _object(target)[key]
    if isinstance(target, list):
        target[int(last)] = value
    else:
        _object(target)[last] = value
    return copy


def without(data: dict[str, object], key: str) -> dict[str, object]:
    """Return a copy of ``data`` without the top-level ``key``."""
    return {name: item for name, item in data.items() if name != key}


def _object(value: object) -> dict[str, object]:
    """Return ``value``, which must be a JSON object."""
    assert isinstance(value, dict), value
    return value
