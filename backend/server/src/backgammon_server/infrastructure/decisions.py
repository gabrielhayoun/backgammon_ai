"""The in-process decision bus: pending decisions fan out to listeners (ADR-005).

A match session hands each decision a client seat owes to the application's
``DecisionNotifier`` port, after the command that led to it. The platform runs as one
instance, so the decisions fan out inside the process, like the events of
:mod:`backgammon_server.infrastructure.events`: every listener the composition root
registers receives every decision, and picks those of the seats it serves. The
WebSocket layer (BG-24) registers one listener that turns each decision into the
protocol's ``decision_required`` and sends it to the holder's connections.

Listeners are awaited one after the other, by the match's session, so they must return
quickly and must never await a command of the same match: a listener that sends to a
socket puts the message on that connection's own queue.
"""

from typing import Protocol

from backgammon_server.application.seats import PendingDecision

__all__ = ["DecisionListener", "LocalDecisionBus"]


class DecisionListener(Protocol):
    """Something that serves client seats: it receives every pending decision."""

    async def on_decision(self, decision: PendingDecision) -> None:
        """Receive a decision that a client seat now owes its match.

        :param decision: Who must decide, for which side, on which turn, and the match
            as it stands.
        """


class LocalDecisionBus:
    """A decision notifier that hands every pending decision to its listeners, in order.

    It implements the application's ``DecisionNotifier`` port. Listeners are registered
    when the server is wired, and called in the order they were added.
    """

    __slots__ = ("_listeners",)

    def __init__(self) -> None:
        """Start without listeners."""
        self._listeners: list[DecisionListener] = []

    def add_listener(self, listener: DecisionListener) -> None:
        """Make ``listener`` receive every pending decision from now on.

        :param listener: The listener.
        """
        self._listeners.append(listener)

    def remove_listener(self, listener: DecisionListener) -> None:
        """Stop sending pending decisions to ``listener``.

        :param listener: A listener that was added.
        :raises ValueError: If it was not added.
        """
        if listener not in self._listeners:
            msg = "this listener is not listening to the bus"
            raise ValueError(msg)
        self._listeners.remove(listener)

    async def notify(self, decision: PendingDecision) -> None:
        """Hand a pending decision to every listener, one after the other.

        :param decision: The decision a client seat now owes.
        """
        for listener in tuple(self._listeners):
            await listener.on_decision(decision)
