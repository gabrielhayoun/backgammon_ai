"""Use case: catch a participant up on its match, after it connects again (ADR-005).

A watcher of an exhibition (BG-67) is caught up the same way.

A client remembers the ``seq`` of the last event it applied. When it connects, or sees a
gap, it asks for what it missed, and :class:`CatchUp` answers one of two ways:

- :class:`MissedEvents`, when it missed few enough events: each of them, in order, with
  the match after it, so that the client can play them and show each state as it is;
- the match's :class:`~backgammon_server.application.matches.MatchSnapshot`, when it
  missed more than the caller's limit, or names a ``seq`` the log does not reach (a
  client that outlived the server's memory): it starts again from the match as it
  stands, with the most recent commentary (BG-66), so that what was just said is not
  lost with the events it skipped. The missed events carry their own.

The limit is the delivery layer's (ADR-005 replays up to 200 events). The states come
from the engine's fold (ADR-004): :func:`fold_events` gives each event of a log the
match after it, and the delivery layer uses it too, for the events it sends live.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from backgammon_engine import MatchDecider, MatchState
from backgammon_server.application.access import require_viewer
from backgammon_server.application.commentary import RECENT_COMMENTARY
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_match, load_players
from backgammon_server.application.matches import MatchSnapshot, RecordedEvent
from backgammon_server.application.ports import UnitOfWorkFactory

__all__ = ["CatchUp", "FoldedEvent", "MissedEvents", "fold_events"]

_DECIDER: Final = MatchDecider()
"""The engine's decider; it holds no state, so one serves every match."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FoldedEvent:
    """An event of a match's log, and the match after it.

    :param recorded: The event, as the log holds it.
    :param state: The match after the event: the fold of the log up to its ``seq``.
    """

    recorded: RecordedEvent
    state: MatchState


@dataclass(frozen=True, slots=True, kw_only=True)
class MissedEvents:
    """The events a participant missed, each with the match after it.

    :param events: The events after the ``seq`` the participant named, in order; none if
        it missed nothing.
    :param state: The match now: after the last event.
    :param version: The match's version now: the ``seq`` of its last event.
    """

    events: tuple[FoldedEvent, ...]
    state: MatchState
    version: int


def fold_events(
    state: MatchState | None, events: Iterable[RecordedEvent]
) -> tuple[FoldedEvent, ...]:
    """Return each event with the match after it, folding from ``state``.

    :param state: The match before the first event; ``None`` before ``MatchCreated``.
    :param events: The events, in the order of the log, from the one right after
        ``state``.
    :return: The events, each with the state the engine's ``evolve`` gives it.
    """
    folded: list[FoldedEvent] = []
    for recorded in events:
        state = _DECIDER.evolve(state, recorded.event)
        folded.append(FoldedEvent(recorded=recorded, state=state))
    return tuple(folded)


class CatchUp:
    """Tell a participant what it missed: the events, or the match itself.

    :param unit_of_work: Opens the unit of work.
    """

    __slots__ = ("_unit_of_work",)

    def __init__(self, *, unit_of_work: UnitOfWorkFactory) -> None:
        """Keep the port."""
        self._unit_of_work = unit_of_work

    async def execute(
        self, principal: Principal, match_id: MatchId, *, after: int, most: int
    ) -> MissedEvents | MatchSnapshot:
        """Return what the principal missed since the event ``after``.

        :param principal: Who asks: a participant.
        :param match_id: The match.
        :param after: The ``seq`` of the last event the participant has; 0 for none.
        :param most: How many missed events may be replayed; beyond that, or when
            ``after`` is beyond the log, the answer is the match's snapshot.
        :return: The missed events, or the snapshot of the match as it stands.
        :raises ValueError: If ``after`` or ``most`` is negative.
        :raises MatchNotFoundError: If there is no such match.
        :raises NotAParticipantError: If the principal holds no seat in it and it is no
            exhibition.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        if after < 0 or most < 0:
            msg = f"a seq and a limit count from 0, not {after} and {most}"
            raise ValueError(msg)
        async with self._unit_of_work() as uow:
            loaded = await load_match(uow.matches, match_id)
            require_viewer(principal, loaded.record)
            if after <= loaded.version and loaded.version - after <= most:
                log = fold_events(None, await uow.matches.events(match_id))
                last = log[-1]
                return MissedEvents(
                    events=tuple(item for item in log if item.recorded.seq > after),
                    state=last.state,
                    version=last.recorded.seq,
                )
            white, black = await load_players(uow, loaded.record)
            commentary = await uow.matches.recent_commentary(
                match_id, limit=RECENT_COMMENTARY
            )
        return MatchSnapshot(
            match_id=match_id,
            white=white,
            black=black,
            state=loaded.state,
            version=loaded.version,
            commentary=commentary,
        )
