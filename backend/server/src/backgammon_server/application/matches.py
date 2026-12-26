"""A match as the application holds it: its seats, its row, its log and its snapshots.

A match is an event-sourced aggregate (ADR-004), stored in two parts:

- its row, a :class:`MatchRecord`: who sits where, and the latest snapshot of its
  state, the fold of its events up to a version;
- its log: :class:`RecordedEvent` values, the engine's events numbered by a gap-free
  ``seq`` from 1, each with the id of the command that caused it.

The match's version is the ``seq`` of its last event. Readers get a
:class:`MatchSnapshot`: the state, the version and the two players.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Self

from backgammon_engine import Event, MatchState, Side
from backgammon_server.application.catalogue import Difficulty
from backgammon_server.application.commentary import Commentary
from backgammon_server.application.identity import User, UserKind
from backgammon_server.application.ids import CmdId, MatchId, TurnId, UserId

__all__ = ["MatchRecord", "MatchSnapshot", "Player", "RecordedEvent", "Seats"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Seats:
    """Who sits on each side: the users who play White and Black, and how hard.

    The same user on both sides is a hot-seat match: one person plays both sides on one
    device. A bot with levels, such as Claude, plays its side at the difficulty the
    match was started with (BG-65); every other seat has none.

    :param white: The user who plays White.
    :param black: The user who plays Black.
    :param white_difficulty: How hard White plays, if White is a bot with levels.
    :param black_difficulty: How hard Black plays, if Black is a bot with levels.

    >>> seats = Seats(white=UserId("alice"), black=UserId("bot-random"))
    >>> sorted(side.value for side in seats.sides_of(UserId("alice")))
    ['white']
    """

    white: UserId
    black: UserId
    white_difficulty: Difficulty | None = None
    black_difficulty: Difficulty | None = None

    def holder(self, side: Side) -> UserId:
        """Return the user who plays ``side``.

        :param side: The side.
        """
        return self.white if side is Side.WHITE else self.black

    def difficulty(self, side: Side) -> Difficulty | None:
        """Return how hard ``side`` plays, if its seat has a difficulty.

        :param side: The side.
        """
        return self.white_difficulty if side is Side.WHITE else self.black_difficulty

    def sides_of(self, user_id: UserId) -> frozenset[Side]:
        """Return the sides ``user_id`` plays: none, one, or both in hot-seat.

        :param user_id: The user.
        """
        return frozenset(side for side in Side if self.holder(side) == user_id)


@dataclass(frozen=True, slots=True, kw_only=True)
class Player:
    """A seat as readers see it: who plays, under which name, and whether it is a bot.

    :param user_id: The user in the seat.
    :param display_name: The user's name.
    :param kind: The user's kind.
    """

    user_id: UserId
    display_name: str
    kind: UserKind

    @classmethod
    def of(cls, user: User) -> Self:
        """Return the player that ``user`` is.

        :param user: The user in the seat.
        """
        return cls(user_id=user.id, display_name=user.display_name, kind=user.kind)


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchRecord:
    """A match's row: its seats and its latest snapshot (ADR-004's memento).

    The row is written in the same unit of work as the events, so the snapshot never
    gets ahead of the log. It may lag behind it: whoever loads a match folds the events
    after ``version`` onto ``state``.

    :param match_id: The match.
    :param seats: Who plays each side.
    :param state: The snapshot: the fold of the match's events up to ``version``.
    :param version: The ``seq`` of the last event folded into ``state``; at least 1,
        since every match starts with ``MatchCreated``.
    :param created_at: When the match was created.
    :param updated_at: When the row was last written.
    :param exhibition_by: The guest who started the match as an exhibition between two
        built-in bots (BG-67), which anyone may watch and read; ``None`` for every
        other match, which only its seats' holders read.
    :raises ValueError: If ``version`` is below 1.
    """

    match_id: MatchId
    seats: Seats
    state: MatchState
    version: int
    created_at: datetime
    updated_at: datetime
    exhibition_by: UserId | None = None

    def __post_init__(self) -> None:
        """Refuse a version before the match's creation."""
        if self.version < 1:
            msg = (
                "a match's snapshot is at least version 1, its creation, "
                f"not {self.version}"
            )
            raise ValueError(msg)

    @property
    def is_exhibition(self) -> bool:
        """Whether the match is an exhibition: public to read and to watch (BG-67)."""
        return self.exhibition_by is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class RecordedEvent:
    """An event as the match's log holds it.

    :param seq: Its place in the log: 1 for ``MatchCreated``, then one more for each
        event, without gaps.
    :param event: The engine's event.
    :param cmd_id: The command that caused it; ``None`` for ``MatchCreated``, which no
        seat's command causes.
    :param recorded_at: When it was appended.
    :param commentary: What the seat that caused it said with it (BG-66): a side record
        beside the log, not part of the event, which the stores join to it when they
        read the log; empty for most events.
    :raises ValueError: If ``seq`` is below 1.
    """

    seq: int
    event: Event
    cmd_id: CmdId | None
    recorded_at: datetime
    commentary: tuple[Commentary, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a place before the start of the log."""
        if self.seq < 1:
            msg = f"a match's log numbers its events from 1, not {self.seq}"
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSnapshot:
    """A match as its readers see it: the players, the state and its version.

    :param match_id: The match.
    :param white: The player of White.
    :param black: The player of Black.
    :param state: The match's current state.
    :param version: The ``seq`` of the match's last event.
    :param commentary: The most recent commentary, oldest first, which a catch-up that
        sends the snapshot instead of the missed events carries (BG-66); empty
        otherwise.
    """

    match_id: MatchId
    white: Player
    black: Player
    state: MatchState
    version: int
    commentary: tuple[Commentary, ...] = ()

    @property
    def turn_id(self) -> TurnId:
        """The turn id the match's next command must carry: its version."""
        return TurnId(self.version)
