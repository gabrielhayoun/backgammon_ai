"""The in-process decision bus: every listener gets every pending decision, in order."""

from typing import Final

import pytest
from server_builders import ALICE, BLACK, RANDOM, WHITE, awaiting_play, run_async
from server_builders import turn_start as black_on_turn

from backgammon_server.application.ids import MatchId, TurnId
from backgammon_server.application.ports import DecisionNotifier
from backgammon_server.application.seats import PendingDecision
from backgammon_server.infrastructure.decisions import LocalDecisionBus

PLAY: Final = PendingDecision(
    match_id=MatchId("m-1"),
    user_id=ALICE.id,
    side=WHITE,
    turn_id=TurnId(3),
    state=awaiting_play(),
)
ROLL: Final = PendingDecision(
    match_id=MatchId("m-2"),
    user_id=RANDOM.id,
    side=BLACK,
    turn_id=TurnId(4),
    state=black_on_turn(),
)

type Received = list[tuple[str, PendingDecision]]


class Listener:
    """Writes down what it receives, under its name, in a journal it shares."""

    def __init__(self, name: str, journal: Received) -> None:
        self.name = name
        self.journal = journal

    async def on_decision(self, decision: PendingDecision) -> None:
        self.journal.append((self.name, decision))


@run_async
async def test_notifying_without_listeners_does_nothing() -> None:
    bus: DecisionNotifier = LocalDecisionBus()

    await bus.notify(PLAY)


@run_async
async def test_every_listener_gets_every_decision_in_order() -> None:
    journal: Received = []
    bus = LocalDecisionBus()
    bus.add_listener(Listener("first", journal))
    bus.add_listener(Listener("second", journal))

    await bus.notify(PLAY)
    await bus.notify(ROLL)

    assert journal == [
        ("first", PLAY),
        ("second", PLAY),
        ("first", ROLL),
        ("second", ROLL),
    ]


@run_async
async def test_a_removed_listener_gets_nothing_more() -> None:
    journal: Received = []
    bus = LocalDecisionBus()
    leaving = Listener("leaving", journal)
    bus.add_listener(leaving)
    bus.add_listener(Listener("staying", journal))

    await bus.notify(PLAY)
    bus.remove_listener(leaving)
    await bus.notify(ROLL)

    assert journal == [("leaving", PLAY), ("staying", PLAY), ("staying", ROLL)]


def test_removing_a_listener_that_was_never_added_fails() -> None:
    with pytest.raises(ValueError, match="not listening"):
        LocalDecisionBus().remove_listener(Listener("stranger", []))
