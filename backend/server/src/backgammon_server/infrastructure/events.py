"""The in-process event bus: committed events fan out to listeners (ADR-005).

The use cases publish a command's events after its commit. The platform runs as one
instance, so the events fan out inside the process, with no broker: every listener the
composition root registers receives every publication, with the match's id, and picks
what concerns it. The WebSocket layer (BG-24) registers one listener that routes the
events to the sockets of each match.

Listeners are awaited one after the other, so they must return quickly: a listener that
sends to a socket puts the message on that connection's own queue.
"""

from collections.abc import Sequence
from typing import Protocol

from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import RecordedEvent

__all__ = ["EventListener", "LocalEventBus"]


class EventListener(Protocol):
    """Something that follows matches: it receives every committed command's events."""

    async def on_events(
        self, match_id: MatchId, events: tuple[RecordedEvent, ...]
    ) -> None:
        """Receive the events a command has just committed.

        :param match_id: The match.
        :param events: The command's events, in order.
        """


class LocalEventBus:
    """An event publisher that hands every publication to its listeners, in order.

    It implements the application's ``EventPublisher`` port. Listeners are registered
    when the server is wired, and called in the order they were added.
    """

    __slots__ = ("_listeners",)

    def __init__(self) -> None:
        """Start without listeners."""
        self._listeners: list[EventListener] = []

    def add_listener(self, listener: EventListener) -> None:
        """Make ``listener`` receive every publication from now on.

        :param listener: The listener.
        """
        self._listeners.append(listener)

    def remove_listener(self, listener: EventListener) -> None:
        """Stop sending publications to ``listener``.

        :param listener: A listener that was added.
        :raises ValueError: If it was not added.
        """
        if listener not in self._listeners:
            msg = "this listener is not listening to the bus"
            raise ValueError(msg)
        self._listeners.remove(listener)

    async def publish(self, match_id: MatchId, events: Sequence[RecordedEvent]) -> None:
        """Hand a command's committed events to every listener, one after the other.

        :param match_id: The match.
        :param events: The command's events, in order.
        """
        batch = tuple(events)
        for listener in tuple(self._listeners):
            await listener.on_events(match_id, batch)
