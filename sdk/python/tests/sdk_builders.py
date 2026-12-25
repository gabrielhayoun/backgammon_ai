"""Builders of the wire values the SDK's tests use, written as the server writes them.

The tests import this module as ``sdk_builders``. Every value is read from JSON text by
the protocol's own strict models, so a builder that makes something the protocol refuses
fails at once. The position is the opening one from the golden fixtures; a test that
needs another phase asks for it.
"""

import json
from collections.abc import Mapping
from typing import Final
from uuid import UUID

from backgammon_bot.ids import uuid7
from backgammon_protocol import (
    BotAckMessage,
    BotDecision,
    BotErrorMessage,
    MatchSnapshot,
    PlayView,
    RollMessage,
    SubmitPlayMessage,
)

MATCH: Final = "m-01a2a7ed"
"""The id of the match the builders make, unless told another."""

_BOARD: Final = [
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
]

_ACTIONS: Final = {
    "turn": ["roll", "offer_double", "offer_resign"],
    "play": ["submit_play", "offer_resign"],
    "double": ["respond_double"],
    "resignation": ["respond_resign"],
    "next_game": ["ready"],
}

_PHASES: Final = {
    "turn": "turn_start",
    "play": "awaiting_play",
    "double": "cube_offered",
    "resignation": "resign_offered",
    "next_game": "game_over",
}

PLAYS: Final = [
    {"id": 0, "moves": [{"from": 24, "to": 18, "die": 6, "hit": False}]},
    {"id": 1, "moves": [{"from": 13, "to": 7, "die": 6, "hit": False}]},
    {"id": 2, "moves": [{"from": 8, "to": 2, "die": 6, "hit": True}]},
]
"""Three legal plays, for a play decision."""


def view(
    phase: str = "turn_start",
    *,
    winner: str | None = None,
    white: int = 0,
    black: int = 0,
) -> dict[str, object]:
    """Return a match view as a dictionary, in ``phase``."""
    return {
        "settings": {
            "length": 3,
            "crawford": True,
            "jacoby": False,
            "max_cube": 64,
            "variant": "standard",
        },
        "phase": phase,
        "score": {"white": white, "black": black},
        "game_number": 1,
        "crawford": "none",
        "game": {
            "board": {"white": _BOARD, "black": _BOARD},
            "turn": "white",
            "cube": {"value": 1, "owner": None},
            "dice": [6, 1] if phase == "awaiting_play" else None,
            "position_id": "4HPwATDgc/ABMA",
        },
        "resignation": "single" if phase == "resign_offered" else None,
        "winner": winner,
    }


def decision(  # noqa: PLR0913 (the knobs of a test value, all keyword-only)
    kind: str = "turn",
    *,
    match_id: str = MATCH,
    turn_id: int = 1,
    side: str = "white",
    actions: list[str] | None = None,
    plays: list[dict[str, object]] | None = None,
) -> BotDecision:
    """Return a decision of ``kind``, with the actions and plays that kind has."""
    listed = _ACTIONS[kind] if actions is None else actions
    legal = (PLAYS if plays is None else plays) if kind == "play" else None
    frame = {
        "type": "decision",
        "match_id": match_id,
        "turn_id": turn_id,
        "side": side,
        "kind": kind,
        "actions": listed,
        "state": view(_PHASES[kind]),
        "plays": legal,
        "deadline": None,
    }
    return BotDecision.model_validate_json(json.dumps(frame))


def snapshot(  # noqa: PLR0913 (the knobs of a test value, all keyword-only)
    match_id: str = MATCH,
    *,
    phase: str = "turn_start",
    winner: str | None = None,
    bot_id: str = "bot-sparring",
    bot_side: str = "white",
    white: int = 0,
    black: int = 0,
) -> MatchSnapshot:
    """Return a match as the server reads it, with the bot on ``bot_side``."""
    bot = {"id": bot_id, "display_name": "Sparring Partner", "kind": "bot"}
    random = {"id": "bot-random", "display_name": "Random", "kind": "bot"}
    seats = {"white": bot, "black": random}
    if bot_side == "black":
        seats = {"white": random, "black": bot}
    frame = {
        "match_id": match_id,
        "seq": 1,
        "seats": seats,
        "state": view(phase, winner=winner, white=white, black=black),
    }
    return MatchSnapshot.model_validate_json(json.dumps(frame))


def ack(match_id: str, cmd_id: UUID, *, duplicate: bool = False) -> BotAckMessage:
    """Return the ``ack`` the server answers a command with."""
    frame = {
        "type": "ack",
        "match_id": match_id,
        "cmd_id": str(cmd_id),
        "duplicate": duplicate,
    }
    return BotAckMessage.model_validate_json(json.dumps(frame))


def error(
    code: str,
    *,
    match_id: str | None = MATCH,
    cmd_id: UUID | None = None,
    retry_after: int | None = None,
    message: str = "refused",
) -> BotErrorMessage:
    """Return an ``error`` frame of the bot socket."""
    frame = {
        "type": "error",
        "match_id": match_id,
        "cmd_id": None if cmd_id is None else str(cmd_id),
        "code": code,
        "message": message,
        "retry_after": retry_after,
    }
    return BotErrorMessage.model_validate_json(json.dumps(frame))


def roll(turn_id: int = 1) -> RollMessage:
    """Return a ``roll`` command with a new id."""
    return RollMessage(type="roll", cmd_id=uuid7(), turn_id=turn_id)


def play_command(play_id: int = 0, turn_id: int = 1) -> SubmitPlayMessage:
    """Return a ``submit_play`` command with a new id."""
    return SubmitPlayMessage(
        type="submit_play", cmd_id=uuid7(), turn_id=turn_id, play_id=play_id
    )


def plays_of(item: BotDecision) -> Mapping[int, PlayView]:
    """Return a play decision's plays by id."""
    return {play.id: play for play in item.plays or ()}
