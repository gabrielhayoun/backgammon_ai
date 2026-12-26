"""One connection's view of its match's log: what it has sent, and what to send next.

A client applies a match's events in ``seq`` order and remembers the last one (ADR-005),
so a connection must send each event once, in order, each with the match after it, and
must never send a decision that the events it has sent have already overtaken.
:class:`MatchFeed` keeps that promise for one connection: it remembers the ``seq`` of
the last event it sent and the match after it, and turns what reaches the connection
into the messages to send now:

- a **catch-up** (after ``hello``, or to fill a gap) asks the application's
  :class:`~backgammon_server.application.CatchUp` what was missed: up to
  :data:`REPLAY_LIMIT` events become ``event`` messages, more become one ``snapshot``;
  an event carries the commentary stored beside it (BG-66), and a snapshot the most
  recent lines, so a client that reconnects is told what it missed;
- a **batch of live events**, published after a commit: events already sent are
  skipped, the next one is folded into the match and sent, and one further on means
  that some were missed, so the feed catches up first;
- a **decision** is sent while it is current, when its turn id is the ``seq`` the feed
  has sent; one the stream has overtaken is dropped, and one ahead of it waits for a
  catch-up.

The connection's sender task owns its feed, so these steps run one at a time, in the
order of the connection's queue (spec BG-24, Q010 and Q011).
"""

from collections.abc import Sequence
from typing import Final

from backgammon_engine import MatchState
from backgammon_protocol import (
    ServerMessage,
    SnapshotMessage,
    decision_message,
    event_message,
)
from backgammon_server.api.views import commentary_views, snapshot_view
from backgammon_server.application import (
    CatchUp,
    MatchId,
    MissedEvents,
    PendingDecision,
    Principal,
    RecordedEvent,
    fold_events,
)

__all__ = ["REPLAY_LIMIT", "MatchFeed"]

REPLAY_LIMIT: Final = 200
"""How many missed events a catch-up replays; beyond that, it sends a snapshot
(ADR-005)."""


class MatchFeed:
    """What one connection has sent of its match's log, and what it sends next.

    :param catch_up: Reads what the connection missed.
    :param principal: Who the connection serves: the catch-ups read as this participant.
    :param match_id: The connection's match.
    """

    __slots__ = ("_catch_up", "_match_id", "_principal", "_seq", "_state")

    def __init__(
        self, *, catch_up: CatchUp, principal: Principal, match_id: MatchId
    ) -> None:
        """Start with nothing sent: the first catch-up comes before anything else."""
        self._catch_up = catch_up
        self._principal = principal
        self._match_id = match_id
        self._seq: int | None = None
        self._state: MatchState | None = None

    @property
    def seq(self) -> int | None:
        """The ``seq`` of the last event or snapshot sent; ``None`` at first."""
        return self._seq

    async def catch_up(self, after: int) -> list[ServerMessage]:
        """Return what the client missed since the event ``after``.

        :param after: The ``seq`` of the last event the client has.
        :return: The missed events, or the snapshot when there are too many.
        :raises ApplicationError: As :class:`~backgammon_server.application.CatchUp`
            does.
        """
        found = await self._catch_up.execute(
            self._principal, self._match_id, after=after, most=REPLAY_LIMIT
        )
        self._seq, self._state = found.version, found.state
        if isinstance(found, MissedEvents):
            return [
                event_message(
                    item.recorded.seq,
                    item.recorded.event,
                    item.state,
                    commentary_views(item.recorded.commentary),
                )
                for item in found.events
            ]
        return [
            SnapshotMessage(
                type="snapshot",
                snapshot=snapshot_view(found),
                commentary=commentary_views(found.commentary),
            )
        ]

    async def events(self, batch: Sequence[RecordedEvent]) -> list[ServerMessage]:
        """Return the ``event`` messages of a published batch that the client lacks.

        :param batch: Events a command committed, in order.
        """
        messages: list[ServerMessage] = []
        for recorded in batch:
            seq, state = self._position()
            if recorded.seq > seq + 1:
                messages += await self.catch_up(seq)
                seq, state = self._position()
            if recorded.seq == seq + 1:
                (folded,) = fold_events(state, (recorded,))
                self._seq, self._state = recorded.seq, folded.state
                messages.append(
                    event_message(
                        recorded.seq,
                        recorded.event,
                        folded.state,
                        commentary_views(recorded.commentary),
                    )
                )
        return messages

    async def decision(self, decision: PendingDecision) -> list[ServerMessage]:
        """Return the ``decision_required`` of a pending decision, if it is current.

        :param decision: A decision the connection's principal owes its match.
        :return: The decision, after the events it follows when the feed lagged
            behind it; nothing when the stream has overtaken it.
        """
        messages: list[ServerMessage] = []
        seq, _ = self._position()
        if decision.turn_id > seq:
            messages += await self.catch_up(seq)
        if decision.turn_id == self._seq:
            messages.append(
                decision_message(
                    decision.state, decision.side, turn_id=decision.turn_id
                )
            )
        return messages

    def _position(self) -> tuple[int, MatchState]:
        """Return the ``seq`` sent and the match after it.

        :raises RuntimeError: Before the first catch-up, which is a programming error:
            a connection joins its match's channel when it queues its first catch-up.
        """
        if self._seq is None or self._state is None:
            msg = "a feed catches up before any event or decision reaches it"
            raise RuntimeError(msg)
        return self._seq, self._state
