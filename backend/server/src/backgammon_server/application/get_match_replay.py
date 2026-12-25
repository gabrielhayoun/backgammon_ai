"""Use case: replay a match, event by event, with the match after each (FR-207, UF-10).

The log is the match (ADR-004): folding it gives the match after every event, so a
viewer can show any moment, and never computes one. A match in progress replays the
events it has so far. Only the holder of a seat reads a replay (ADR-010): no role, an
admin's included, reads another guest's match; anyone reads an exhibition between two
built-in bots (BG-67).

A replay is paged, because a log has no bound (a money session goes on): a page holds
at most :data:`MAX_REPLAY_LIMIT` frames after the ``seq`` the caller names, and says
where the next one starts. Every page folds the whole log, which costs the same as
loading a match for a reconnect (BG-24).

Each frame may carry the network's analysis of the position it shows (BG-64): the
page's distinct positions are analysed in one batch, through the
:class:`PositionAnalyser` port, after the unit of work has closed. A replay without an
analyser, or whose analyser cannot answer, has the same frames and no analysis.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from backgammon_engine import MatchState
from backgammon_server.application.access import require_viewer
from backgammon_server.application.analysis import analyse_frames
from backgammon_server.application.catch_up import FoldedEvent, fold_events
from backgammon_server.application.chances import PositionAnalysis
from backgammon_server.application.errors import MatchNotFoundError
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId
from backgammon_server.application.loading import load_players
from backgammon_server.application.matches import Player
from backgammon_server.application.ports import PositionAnalyser, UnitOfWorkFactory

__all__ = [
    "DEFAULT_REPLAY_LIMIT",
    "MAX_REPLAY_LIMIT",
    "GetMatchReplay",
    "MatchReplay",
]

DEFAULT_REPLAY_LIMIT: Final = 250
"""How many frames a page holds when the caller does not say."""

MAX_REPLAY_LIMIT: Final = 500
"""The most frames a page holds: the same bound as the protocol's."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchReplay:
    """A page of a match's replay.

    :param match_id: The match.
    :param white: The player of White.
    :param black: The player of Black.
    :param state: The match as it stands now: after the last event of the log.
    :param version: The ``seq`` of the match's last event now.
    :param frames: The events of this page, in ``seq`` order, each with the match after
        it; none when the page starts at or beyond the end.
    :param next_after: The ``seq`` that asks for the next page, or ``None`` when this
        page reaches the last event.
    :param analysis: The network's analysis of the frames of the page that show a
        position, by ``seq``; empty without an analyser or when it cannot answer.
    """

    match_id: MatchId
    white: Player
    black: Player
    state: MatchState
    version: int
    frames: tuple[FoldedEvent, ...]
    next_after: int | None
    analysis: Mapping[int, PositionAnalysis]


class GetMatchReplay:
    """Read a page of a match's replay.

    :param unit_of_work: Opens the unit of work.
    :param analyser: Values the positions of the frames; none when the server has no
        network, which leaves every frame without an analysis.
    """

    __slots__ = ("_analyser", "_unit_of_work")

    def __init__(
        self,
        *,
        unit_of_work: UnitOfWorkFactory,
        analyser: PositionAnalyser | None = None,
    ) -> None:
        """Keep the ports."""
        self._unit_of_work = unit_of_work
        self._analyser = analyser

    async def execute(
        self,
        principal: Principal,
        match_id: MatchId,
        *,
        after: int = 0,
        limit: int = DEFAULT_REPLAY_LIMIT,
    ) -> MatchReplay:
        """Return the frames after the event ``after``, at most ``limit`` of them.

        :param principal: Who reads: the holder of a seat in the match, or anyone for
            an exhibition.
        :param match_id: The match.
        :param after: The ``seq`` of the last frame the caller has; 0 for the first
            page.
        :param limit: How many frames to return, from 1 to :data:`MAX_REPLAY_LIMIT`.
        :raises ValueError: If ``after`` is negative or ``limit`` is out of range.
        :raises MatchNotFoundError: If there is no such match.
        :raises NotAParticipantError: If the principal holds no seat in it and it is no
            exhibition.
        :raises UserNotFoundError: If a seat's user is missing, which only corrupt data
            can cause.
        """
        if after < 0 or not 1 <= limit <= MAX_REPLAY_LIMIT:
            msg = (
                f"a replay starts after a seq of 0 or more and holds 1 to "
                f"{MAX_REPLAY_LIMIT} frames, not {after} and {limit}"
            )
            raise ValueError(msg)
        async with self._unit_of_work() as uow:
            record = await uow.matches.get(match_id)
            if record is None:
                msg = f"no match has id {match_id}"
                raise MatchNotFoundError(msg)
            require_viewer(principal, record)
            white, black = await load_players(uow, record)
            log = fold_events(None, await uow.matches.events(match_id))
        last = log[-1]
        frames = tuple(
            frame for frame in log if after < frame.recorded.seq <= after + limit
        )
        more = bool(frames) and frames[-1].recorded.seq < last.recorded.seq
        return MatchReplay(
            match_id=match_id,
            white=white,
            black=black,
            state=last.state,
            version=last.recorded.seq,
            frames=frames,
            next_after=frames[-1].recorded.seq if more else None,
            analysis=await analyse_frames(self._analyser, log, frames),
        )
