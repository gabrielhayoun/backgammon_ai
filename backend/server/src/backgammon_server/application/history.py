"""A guest's history: the matches where it holds a seat, as list lines (FR-207, US-10).

A guest's history is the matches where it holds a seat, bot matches and hot-seat
matches included: the session cookie is its only key (ADR-010). The store keeps one
:class:`HistoryEntry` per match and seat holder, a read model written in the unit of
work that changes the match (ADR-004, ADR-009); the use case
:class:`~backgammon_server.application.list_my_matches.ListMyMatches` adds the players'
names and what the line says from the principal's side, in a :class:`MatchSummary`.

Pages are keyset pages: a :class:`HistoryCursor` names the last match of a page by its
start time and id, which never change, so a match started between two requests shifts
nothing. :func:`newest_first` is the order and the cut that both stores apply.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Self

from backgammon_engine import Score, Side
from backgammon_server.application.ids import MatchId
from backgammon_server.application.matches import MatchRecord, Player, Seats

__all__ = [
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "HistoryCursor",
    "HistoryEntry",
    "HistoryPage",
    "MatchResult",
    "MatchSummary",
    "newest_first",
]

DEFAULT_PAGE_SIZE: Final = 20
"""How many matches a page lists when the caller does not say."""

MAX_PAGE_SIZE: Final = 100
"""The most matches a page lists: the same bound as the protocol's."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryCursor:
    """Where a page of the history ends: the match it ended with.

    :param started_at: When that match was created.
    :param match_id: That match's id, which orders the matches created at the same time.
    """

    started_at: datetime
    match_id: MatchId


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryEntry:
    """A match's line in the history of each user who holds a seat in it.

    It is the history read model's row: everything a list line says, without the match's
    snapshot. Its seats, length, Jacoby flag and start never change; the score, the
    winner and the last write follow the match.

    :param match_id: The match.
    :param seats: Who plays each side.
    :param length: The points a side needs to win, or ``None`` for a money session.
    :param jacoby: Whether a money session plays the Jacoby rule.
    :param score: The points each side has won so far.
    :param winner: The side that won the match, or ``None`` while it is played.
    :param started_at: When the match was created.
    :param updated_at: When its row was last written: the end of a finished match.
    """

    match_id: MatchId
    seats: Seats
    length: int | None
    jacoby: bool
    score: Score
    winner: Side | None
    started_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, record: MatchRecord) -> Self:
        """Return the entry of a match's row.

        :param record: The match's row.
        """
        state = record.state
        return cls(
            match_id=record.match_id,
            seats=record.seats,
            length=state.settings.length,
            jacoby=state.settings.jacoby,
            score=state.score,
            winner=state.winner,
            started_at=record.created_at,
            updated_at=record.updated_at,
        )

    @property
    def finished(self) -> bool:
        """Whether a side has won the match: the engine sets a winner exactly then."""
        return self.winner is not None

    @property
    def cursor(self) -> HistoryCursor:
        """The cursor of the page that ends with this match."""
        return HistoryCursor(started_at=self.started_at, match_id=self.match_id)


def newest_first(
    entries: Iterable[HistoryEntry], *, before: HistoryCursor | None, limit: int
) -> tuple[HistoryEntry, ...]:
    """Return the newest of ``entries``, strictly before the cursor, in order.

    The order is the start time, then the match id, both descending, so that the
    matches created at the same time keep one order from page to page.

    :param entries: The entries to choose from, in any order.
    :param before: The cursor of the previous page, or ``None`` for the first page.
    :param limit: How many to keep.
    """
    ordered = sorted(
        entries, key=lambda entry: (entry.started_at, entry.match_id), reverse=True
    )
    if before is not None:
        edge = (before.started_at, before.match_id)
        ordered = [
            entry for entry in ordered if (entry.started_at, entry.match_id) < edge
        ]
    return tuple(ordered[:limit])


class MatchResult(StrEnum):
    """How a finished match ended for a user who held one of its seats."""

    WON = "won"
    LOST = "lost"


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSummary:
    """A line of a user's history, with the players and the user's side.

    :param entry: The match's history entry.
    :param white: The player of White.
    :param black: The player of Black.
    :param sides: The sides the user holds: one, or both in hot-seat.
    """

    entry: HistoryEntry
    white: Player
    black: Player
    sides: frozenset[Side]

    @property
    def finished(self) -> bool:
        """Whether a side has won the match."""
        return self.entry.finished

    @property
    def finished_at(self) -> datetime | None:
        """When the match ended: its last write once finished, ``None`` before."""
        return self.entry.updated_at if self.entry.finished else None

    @property
    def opponent(self) -> Player | None:
        """The player on the other side; ``None`` in hot-seat: the user plays both."""
        if len(self.sides) != 1:
            return None
        return self.black if Side.WHITE in self.sides else self.white

    @property
    def result(self) -> MatchResult | None:
        """Whether the user won or lost; ``None`` while played, and in hot-seat."""
        winner = self.entry.winner
        if winner is None or len(self.sides) != 1:
            return None
        return MatchResult.WON if winner in self.sides else MatchResult.LOST


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryPage:
    """A page of a user's history.

    :param matches: The summaries, newest first.
    :param next_cursor: Where the next, older page starts; ``None`` on the last page.
    """

    matches: tuple[MatchSummary, ...]
    next_cursor: HistoryCursor | None
