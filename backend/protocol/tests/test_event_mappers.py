"""Engine events to wire events and event messages (spec BG-19, U014, U018, Q006).

Each engine event is built by hand, and its expected wire event is the hand-written
frame of ``protocol_frames``, read by the models: the mapper is never its own oracle.
The transition table's scenarios then produce a real event of every class, which
must map too.
"""

import json
import re
from typing import Final

import pytest
from match_builders import (
    BLACK,
    DECIDER,
    FIVE_POINTS,
    WHITE,
    create,
    row_scenarios,
    run,
)
from protocol_frames import EVENTS, SERVER_FRAMES
from pydantic import TypeAdapter

from backgammon_engine import (
    CheckerMove,
    CrawfordStatus,
    CubeDropped,
    CubeOffered,
    CubeTaken,
    Dice,
    DiceRolled,
    Event,
    GameStarted,
    GameWon,
    MatchCreated,
    MatchForfeited,
    MatchWon,
    OpeningRolled,
    Play,
    PlayMade,
    Point,
    ResignAccepted,
    ResignOffered,
    ResignRejected,
    Score,
    SeatId,
    StartGame,
    TurnPassed,
    WinLevel,
)
from backgammon_engine.match import events as engine_events
from backgammon_protocol.events import MatchEvent, OpeningRolledEvent
from backgammon_protocol.mappers import event_message, match_event
from backgammon_protocol.messages import EventMessage

MATCH_EVENTS: Final = TypeAdapter[MatchEvent](MatchEvent)

ENGINE_EVENTS: Final[dict[str, Event]] = {
    "match_created": MatchCreated(
        settings=FIVE_POINTS, white=SeatId("u-alice"), black=SeatId("bot-random")
    ),
    "game_started": GameStarted(number=1, score=Score(), crawford=CrawfordStatus.NONE),
    "opening_rolled": OpeningRolled(dice=Dice(6, 1), opener=WHITE),
    "dice_rolled": DiceRolled(side=BLACK, dice=Dice(5, 2)),
    "play_made": PlayMade(
        side=WHITE,
        play=Play(
            (
                CheckerMove(from_point=Point(13), to_point=Point(7), die=6),
                CheckerMove(from_point=Point(8), to_point=Point(7), die=1),
            )
        ),
    ),
    "turn_passed": TurnPassed(side=BLACK),
    "cube_offered": CubeOffered(side=BLACK),
    "cube_taken": CubeTaken(side=WHITE),
    "cube_dropped": CubeDropped(side=WHITE),
    "resign_offered": ResignOffered(side=WHITE, level=WinLevel.GAMMON),
    "resign_accepted": ResignAccepted(side=BLACK),
    "resign_rejected": ResignRejected(side=BLACK),
    "game_won": GameWon(winner=BLACK, level=WinLevel.GAMMON, points=4),
    "match_won": MatchWon(winner=BLACK),
    "match_forfeited": MatchForfeited(side=WHITE),
}
"""One engine event of every class, the facts of the frames of ``protocol_frames``."""


def snake_case(name: str) -> str:
    """Write a class name in snake case: ``CubeOffered`` becomes ``cube_offered``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


@pytest.mark.parametrize("name", list(ENGINE_EVENTS))
def test_each_engine_event_maps_to_its_hand_written_frame(name: str) -> None:
    expected = MATCH_EVENTS.validate_json(json.dumps(EVENTS[name]))

    assert match_event(ENGINE_EVENTS[name]) == expected


def test_an_opening_tie_maps_with_no_opener() -> None:
    tie = match_event(OpeningRolled(dice=Dice(4, 4), opener=None))

    assert tie == OpeningRolledEvent(type="opening_rolled", dice=(4, 4), opener=None)


def every_scenario_event() -> list[Event]:
    """Return the events of one scenario per row of the transition table."""
    return [
        event
        for state, command in row_scenarios()
        for event in DECIDER.decide(state, command)
    ]


def test_the_transition_tables_events_cover_every_engine_event_class() -> None:
    classes = {type(event).__name__ for event in every_scenario_event()}

    assert classes == set(engine_events.__all__) - {"Event"}


@pytest.mark.parametrize(
    "event", every_scenario_event(), ids=lambda event: type(event).__name__
)
def test_every_event_the_decider_produces_maps_and_reads_back(event: Event) -> None:
    mapped = match_event(event)

    assert mapped.type == snake_case(type(event).__name__)
    assert MATCH_EVENTS.validate_json(MATCH_EVENTS.dump_json(mapped)) == mapped


def test_an_event_message_carries_the_event_its_seq_and_the_match_after_it() -> None:
    after = run(create(), StartGame(opening=Dice(6, 1)))
    expected = EventMessage.model_validate_json(json.dumps(SERVER_FRAMES["event"]))

    assert event_message(4, OpeningRolled(dice=Dice(6, 1), opener=WHITE), after) == (
        expected
    )
