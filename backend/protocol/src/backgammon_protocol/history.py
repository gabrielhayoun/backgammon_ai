"""A guest's match history and the replay of a match (spec BG-44, M002 to M005).

A guest lists its own matches, newest first, page by page (:class:`MatchHistory` of
:class:`MatchSummary` lines), and replays any of them (:class:`MatchReplay` of
:class:`ReplayFrame` values). A frame is an ``event`` message without its ``type``: the
event, its ``seq`` and the match view after it, so a viewer shows any moment as it is
and computes nothing (ADR-003, BG-19 Q006), and the network's analysis of the position,
when the server has one (BG-64).

Both bodies are bounded: a page lists at most :data:`MAX_HISTORY_PAGE` matches and a
replay holds at most :data:`MAX_REPLAY_PAGE` frames, however long the match.
"""

from typing import Annotated, Final, Self

from pydantic import AwareDatetime, Field, model_validator

from backgammon_protocol.analysis import PositionAnalysis
from backgammon_protocol.base import WireModel
from backgammon_protocol.commentary import (
    MAX_EVENT_COMMENTARY,
    CommentaryView,
    check_commentary_seqs,
)
from backgammon_protocol.events import MatchEvent
from backgammon_protocol.rest import MatchFormat
from backgammon_protocol.snapshot import (
    MatchView,
    ScoreView,
    SeatsView,
    SettingsView,
    UserView,
)
from backgammon_protocol.vocabulary import Identifier, MatchResult, MatchStatus, Side

__all__ = [
    "MAX_CURSOR_LENGTH",
    "MAX_HISTORY_PAGE",
    "MAX_REPLAY_PAGE",
    "MatchHistory",
    "MatchReplay",
    "MatchSummary",
    "PageCursor",
    "ReplayFrame",
]

MAX_HISTORY_PAGE: Final = 100
"""The most matches one page of the history lists."""

MAX_REPLAY_PAGE: Final = 500
"""The most frames one page of a replay holds."""

MAX_CURSOR_LENGTH: Final = 200
"""The longest page cursor: an opaque text the server writes and a client sends back."""


type PageCursor = Annotated[str, Field(min_length=1, max_length=MAX_CURSOR_LENGTH)]
"""An opaque page cursor."""


class MatchSummary(WireModel):
    """One line of a guest's history: who it played, how, and how it stands or ended."""

    match_id: Identifier
    """The match's id; ``GET /api/v1/matches/{match_id}/replay`` replays it."""

    seats: SeatsView
    """Who sat on each side; in hot-seat, the guest holds both."""

    opponent: UserView | None
    """The user on the other side; ``null`` in hot-seat, where the guest plays both."""

    format: MatchFormat
    """How the match is scored."""

    score: ScoreView
    """The points each side has won so far."""

    status: MatchStatus
    """Whether the match is still being played."""

    winner: Side | None
    """The side that won, once the match is finished; ``null`` before."""

    result: MatchResult | None
    """Whether the guest won or lost; ``null`` while the match is played, and in
    hot-seat, where the guest plays both sides and ``winner`` says which won."""

    started_at: AwareDatetime
    """When the match was created."""

    finished_at: AwareDatetime | None
    """When the match ended, or ``null`` while it is played."""


class MatchHistory(WireModel):
    """A page of a guest's matches, newest first."""

    matches: tuple[MatchSummary, ...] = Field(max_length=MAX_HISTORY_PAGE)
    """The matches of this page, newest first."""

    next_cursor: PageCursor | None
    """What to send as ``cursor`` to get the next, older page; ``null`` on the last."""


class ReplayFrame(WireModel):
    """One step of a replay: an event of the match's log, and the match after it."""

    seq: int = Field(ge=1)
    """The event's position in the match's log, from 1, without gaps."""

    event: MatchEvent
    """What happened."""

    state: MatchView
    """The match after the event: a viewer shows it as it is."""

    analysis: PositionAnalysis | None
    """The TD network's cubeless chances in the position this frame shows: the board of
    the game in progress with the side on turn about to roll (spec BG-64). The ending
    of a game carries its exact result. ``null`` when the frame has no position (before
    a game starts, a forfeit), or when the server has no network to ask. Like every key
    of the protocol it is always written, so a client reads one shape."""

    commentary: tuple[CommentaryView, ...] = Field(max_length=MAX_EVENT_COMMENTARY)
    """What the bot that caused the event said with it (spec BG-66): the same lines the
    live ``event`` message carried, plain text to be rendered as text. Always written,
    and empty for most events."""

    @model_validator(mode="after")
    def _check_commentary(self) -> Self:
        """Refuse a line that belongs to another event."""
        check_commentary_seqs(self.commentary, seq=self.seq, exact=True)
        return self


class MatchReplay(WireModel):
    """A page of a match's replay: its frames in ``seq`` order, after the ``seq`` asked.

    The first frame of a match is its ``match_created`` event, whose state is the match
    before its first game. A match in progress replays the events it has so far.
    """

    match_id: Identifier
    """The match's id."""

    seats: SeatsView
    """Who sat on each side."""

    settings: SettingsView
    """How the match is played."""

    status: MatchStatus
    """Whether the match is still being played."""

    version: int = Field(ge=1)
    """The ``seq`` of the match's last event now: the replay's length so far."""

    frames: tuple[ReplayFrame, ...] = Field(max_length=MAX_REPLAY_PAGE)
    """This page's frames, in ``seq`` order; none past the end."""

    next_after: Annotated[int, Field(ge=1)] | None
    """What to send as ``after`` to get the next page, or ``null`` on the last."""
