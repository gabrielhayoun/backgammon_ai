"""The in-process event bus: every listener gets every publication, in order."""

from collections.abc import Sequence
from datetime import timedelta

import pytest
from server_builders import NOW, WHITE, created, run_async

from backgammon_engine import MatchCreated, ResignOffered, SeatId, WinLevel
from backgammon_server.application.ids import CmdId, MatchId
from backgammon_server.application.matches import RecordedEvent
from backgammon_server.application.ports import EventPublisher
from backgammon_server.infrastructure.events import LocalEventBus

MATCH = MatchId("m-1")
OTHER_MATCH = MatchId("m-2")
CREATION = RecordedEvent(
    seq=1,
    event=MatchCreated(
        settings=created().settings, white=SeatId("alice"), black=SeatId("bob")
    ),
    cmd_id=None,
    recorded_at=NOW,
)
OFFER = RecordedEvent(
    seq=2,
    event=ResignOffered(side=WHITE, level=WinLevel.SINGLE),
    cmd_id=CmdId("c-1"),
    recorded_at=NOW + timedelta(seconds=1),
)

type Received = list[tuple[str, MatchId, tuple[RecordedEvent, ...]]]


class Listener:
    """Writes down what it receives, under its name, in a journal it shares."""

    def __init__(self, name: str, journal: Received) -> None:
        self.name = name
        self.journal = journal

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        self.journal.append((self.name, match_id, events))


@run_async
async def test_publishing_without_listeners_does_nothing() -> None:
    bus: EventPublisher = LocalEventBus()

    await bus.publish(MATCH, (CREATION,))


@run_async
async def test_every_listener_gets_every_publication_in_order() -> None:
    journal: Received = []
    bus = LocalEventBus()
    bus.add_listener(Listener("first", journal))
    bus.add_listener(Listener("second", journal))

    await bus.publish(MATCH, [CREATION])
    await bus.publish(OTHER_MATCH, [OFFER])

    assert journal == [
        ("first", MATCH, (CREATION,)),
        ("second", MATCH, (CREATION,)),
        ("first", OTHER_MATCH, (OFFER,)),
        ("second", OTHER_MATCH, (OFFER,)),
    ]


@run_async
async def test_a_removed_listener_gets_nothing_more() -> None:
    journal: Received = []
    bus = LocalEventBus()
    leaving = Listener("leaving", journal)
    bus.add_listener(leaving)
    bus.add_listener(Listener("staying", journal))

    await bus.publish(MATCH, (CREATION,))
    bus.remove_listener(leaving)
    await bus.publish(MATCH, (OFFER,))

    assert [(name, events) for name, _, events in journal] == [
        ("leaving", (CREATION,)),
        ("staying", (CREATION,)),
        ("staying", (OFFER,)),
    ]


def test_removing_a_listener_that_was_never_added_fails() -> None:
    with pytest.raises(ValueError, match="not listening"):
        LocalEventBus().remove_listener(Listener("stranger", []))


@run_async
async def test_listeners_receive_an_immutable_copy_of_the_events() -> None:
    journal: Received = []
    bus = LocalEventBus()
    bus.add_listener(Listener("only", journal))
    events: Sequence[RecordedEvent] = [CREATION]

    await bus.publish(MATCH, events)

    assert journal[0][2] == (CREATION,)
    assert isinstance(journal[0][2], tuple)
