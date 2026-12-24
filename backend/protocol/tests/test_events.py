"""The match events on the wire: one DTO per engine event (spec BG-19, M006).

The frames are written by hand (``protocol_frames``). A test also ties the wire's
event types to the engine's event classes, so an engine event without a wire
counterpart fails here.
"""

import json
import re
from typing import Final, get_args

import pytest
from protocol_frames import EVENTS, changed, without
from pydantic import TypeAdapter, ValidationError

from backgammon_engine.match import events as engine_events
from backgammon_protocol.events import MatchEvent

MATCH_EVENTS: Final = TypeAdapter[object](MatchEvent)


def snake_case(name: str) -> str:
    """Write a class name in snake case: ``CubeOffered`` becomes ``cube_offered``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


@pytest.mark.parametrize("frame", list(EVENTS.values()), ids=list(EVENTS))
def test_every_event_reads_and_writes_the_same_json(frame: dict[str, object]) -> None:
    parsed = MATCH_EVENTS.validate_json(json.dumps(frame))

    assert json.loads(MATCH_EVENTS.dump_json(parsed)) == frame


def test_the_wire_has_one_event_type_per_engine_event() -> None:
    engine_types = {
        snake_case(name) for name in engine_events.__all__ if name != "Event"
    }
    wire_types = {
        get_args(member.model_fields["type"].annotation)[0]
        for member in get_args(get_args(MatchEvent.__value__)[0])
    }

    assert wire_types == engine_types == set(EVENTS)


def test_an_opening_tie_has_no_opener() -> None:
    tie = {"type": "opening_rolled", "dice": [4, 4], "opener": None}
    parsed = MATCH_EVENTS.validate_json(json.dumps(tie))

    assert json.loads(MATCH_EVENTS.dump_json(parsed)) == tie


@pytest.mark.parametrize(
    "frame",
    [
        changed(EVENTS["dice_rolled"], "type", "dice_thrown"),
        without(EVENTS["dice_rolled"], "type"),
        changed(EVENTS["game_won"], "points", 0),
        changed(EVENTS["game_started"], "number", 0),
        changed(EVENTS["dice_rolled"], "dice", [5]),
        changed(
            EVENTS["play_made"],
            "moves",
            [{"from": 6, "to": 5, "die": 1, "hit": False}] * 5,
        ),
    ],
    ids=["unknown-type", "no-type", "no-points", "game-zero", "one-die", "five-moves"],
)
def test_an_invalid_event_is_refused(frame: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MATCH_EVENTS.validate_json(json.dumps(frame))
