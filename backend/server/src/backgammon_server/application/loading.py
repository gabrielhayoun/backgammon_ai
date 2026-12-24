"""Loading a match for a command or a read: its row, and its state now.

A match's row holds a snapshot of its state at some version (ADR-004's memento). The
snapshot may lag behind the log, so loading folds the events recorded after it: the
answer is the same whether the snapshot is current or not, and folding the whole log
from the start would give it too.
"""

from dataclasses import dataclass
from typing import Final

from backgammon_engine import MatchDecider, MatchState
from backgammon_server.application.errors import MatchNotFoundError
from backgammon_server.application.ids import MatchId, TurnId
from backgammon_server.application.matches import MatchRecord
from backgammon_server.application.ports import MatchRepository

__all__ = ["LoadedMatch", "load_match"]

_DECIDER: Final = MatchDecider()
"""The engine's decider; it holds no state, so one serves every match."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LoadedMatch:
    """A match as a use case loads it: its row, and its state and version now.

    :param record: The match's row: its seats and its stored snapshot.
    :param state: The state now: the snapshot with the newer events folded in.
    :param version: The ``seq`` of the match's last event.
    """

    record: MatchRecord
    state: MatchState
    version: int

    @property
    def turn_id(self) -> TurnId:
        """The turn id the match's next command must carry: its version."""
        return TurnId(self.version)


async def load_match(matches: MatchRepository, match_id: MatchId) -> LoadedMatch:
    """Load a match: its row, and its snapshot with the newer events folded in.

    :param matches: The repository of the unit of work in progress.
    :param match_id: The match.
    :raises MatchNotFoundError: If there is no such match.
    """
    record = await matches.get(match_id)
    if record is None:
        msg = f"no match has id {match_id}"
        raise MatchNotFoundError(msg)
    newer = await matches.events(match_id, after=record.version)
    state = _DECIDER.fold((recorded.event for recorded in newer), record.state)
    version = newer[-1].seq if newer else record.version
    return LoadedMatch(record=record, state=state, version=version)
