"""The match as a client sees it: the match view and the snapshot (spec BG-19, M005).

A :class:`MatchView` mirrors the engine's match state field for field: the settings,
the phase, the score, the game number, the Crawford status, the game in progress or
just ended, a pending resignation and the winner. Every ``event`` message carries the
view after its event, and a :class:`MatchSnapshot` (the view, the last ``seq`` folded
into it, the seats and the match's id) answers a reconnect after a long gap and the
REST request that loads a match. Clients never compute a view: they replace theirs
with the server's (Q006).

Every key is always present: a value that does not apply is ``null``.
"""

from typing import Annotated, Final

from pydantic import Field

from backgammon_protocol.base import WireModel
from backgammon_protocol.vocabulary import (
    CrawfordStatus,
    DieFace,
    Identifier,
    Phase,
    PositionId,
    Side,
    SlotCounts,
    UserKind,
    WinLevel,
)

__all__ = [
    "MAX_DISPLAY_NAME_LENGTH",
    "CheckerCounts",
    "CubeView",
    "GameView",
    "MatchSnapshot",
    "MatchView",
    "ScoreView",
    "SeatsView",
    "SettingsView",
    "UserView",
]

MAX_DISPLAY_NAME_LENGTH: Final = 64
"""The longest name a user is shown under."""


class SettingsView(WireModel):
    """How a match is played: its length, its rules, its cube limit and its variant."""

    length: Annotated[int, Field(ge=1)] | None
    """The points a side needs to win the match, or ``null`` for a money session."""

    crawford: bool
    """Whether the Crawford rule applies; matches only."""

    jacoby: bool
    """Whether the Jacoby rule applies; money sessions only."""

    max_cube: int = Field(ge=1)
    """The highest value the cube may reach, a power of two; 1 turns doubling off."""

    variant: str = Field(min_length=1)
    """The name of the variant played, such as ``standard``."""


class CheckerCounts(WireModel):
    """Where every checker is: each side's 26 counts, in that side's own pip numbers.

    White's point ``p`` is Black's point ``25 - p``; each side has its own bar (slot 25)
    and its own borne-off tray (slot 0).
    """

    white: SlotCounts
    """White's checkers, in White's numbering."""

    black: SlotCounts
    """Black's checkers, in Black's numbering."""


class CubeView(WireModel):
    """The doubling cube: the value it shows and the side that owns it."""

    value: int = Field(ge=1)
    """The value shown: 1, 2, 4, 8 and so on."""

    owner: Side | None
    """The side that owns the cube, or ``null`` while it is centred."""


class ScoreView(WireModel):
    """The points each side has won so far in the match."""

    white: int = Field(ge=0)
    """White's points."""

    black: int = Field(ge=0)
    """Black's points."""


class GameView(WireModel):
    """One game: the position, the side on turn, the cube and the dice."""

    board: CheckerCounts
    """The position."""

    turn: Side
    """The side on turn: it rolls, plays, doubles and resigns. While a double or a
    resignation is pending, it is the side that offered it, and its opponent answers."""

    cube: CubeView
    """The doubling cube."""

    dice: tuple[DieFace, DieFace] | None
    """The dice to play, as rolled, or ``null`` before the roll. After the opening roll
    they are White's die then Black's, and the side on turn plays both."""

    position_id: PositionId
    """GNU Backgammon's Position ID of ``board`` with ``turn`` on roll."""


class MatchView(WireModel):
    """A match: its settings, its phase, the score and the game being played.

    A client shows this view as it is; the server sends a new one with every event.
    """

    settings: SettingsView
    """How the match is played."""

    phase: Phase
    """The phase the match is in."""

    score: ScoreView
    """The points each side has won."""

    game_number: int = Field(ge=0)
    """The number of the current or last game, from 1; 0 before the first game."""

    crawford: CrawfordStatus
    """Where the current or last game stands under the Crawford rule."""

    game: GameView | None
    """The game in progress or just ended; ``null`` before the first game, and while
    a new game waits for its opening roll."""

    resignation: WinLevel | None
    """The level offered while a resignation is pending, ``null`` otherwise."""

    winner: Side | None
    """The side that won the match once it is over, ``null`` before."""


class UserView(WireModel):
    """A user as others see them: a guest, an account or a bot."""

    id: Identifier
    """The user's id, chosen by the server."""

    display_name: str = Field(min_length=1, max_length=MAX_DISPLAY_NAME_LENGTH)
    """The name the user is shown under."""

    kind: UserKind
    """Whether the user is a guest, has an account, or is a bot."""


class SeatsView(WireModel):
    """Who sits on each side; in hot-seat, one user holds both seats."""

    white: UserView
    """The user who plays White."""

    black: UserView
    """The user who plays Black."""


class MatchSnapshot(WireModel):
    """The whole match at a point of its log: what a client needs to show it.

    The ``snapshot`` message carries one after a reconnect that missed too many events,
    and the REST endpoints that start and load a match return one.
    """

    match_id: Identifier
    """The match's id, chosen by the server."""

    seq: int = Field(ge=1)
    """The ``seq`` of the last event folded into ``state``; the next event the client
    applies is ``seq + 1``."""

    seats: SeatsView
    """Who sits on each side."""

    state: MatchView
    """The match after that event."""
