"""The live arena: exhibitions between two bots, and the watcher's socket (BG-67).

A guest starts an **exhibition**, a match between two bots of the catalogue
(:class:`StartExhibitionRequest`, ``POST /api/v1/arena/matches``), and lists the live
and recent ones (:class:`Exhibitions` of :class:`ExhibitionSummary` lines,
``GET /api/v1/arena/matches``). Anyone with a session may watch an exhibition on the
match's socket, ``/ws/matches/{match_id}``, as a **watcher**: a connection without a
seat. It speaks a :data:`WatcherMessage`:

- ``welcome`` first, after the watcher's ``hello``: the role, the fixed perspective the
  board is drawn from and the two players, which a watcher has no other way to learn;
- then the ``snapshot`` or the missed ``event`` messages, the ``presence`` and each new
  ``event``, as a player's socket sends them (:mod:`backgammon_protocol.messages`);
- an ``error`` for every command it sends: a watcher sends ``hello`` and nothing else,
  and the server refuses any command with ``FORBIDDEN`` without applying it.

A watcher never receives ``decision_required``: no seat is its own. The union is new
beside :data:`~backgammon_protocol.messages.ServerMessage`, which players' clients parse
and which does not change, so the protocol's version stays the same.

>>> welcome = parse_watcher_message(
...     '{"type": "welcome", "role": "watcher", "perspective": "white", '
...     '"white": {"id": "bot-random", "display_name": "Random", "kind": "bot"}, '
...     '"black": {"id": "bot-heuristic", "display_name": "Heuristic", "kind": "bot"}}'
... )
>>> type(welcome).__name__, welcome.perspective
('WelcomeMessage', 'white')
"""

from typing import Annotated, Final, Literal, Self

from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from backgammon_protocol.base import WireModel
from backgammon_protocol.messages import (
    ErrorMessage,
    EventMessage,
    PresenceMessage,
    SnapshotMessage,
    parse_frame,
)
from backgammon_protocol.rest import MatchFormat
from backgammon_protocol.snapshot import ScoreView, UserView
from backgammon_protocol.vocabulary import Difficulty, Identifier, MatchStatus, Side

__all__ = [
    "MAX_EXHIBITIONS_PAGE",
    "ExhibitionSummary",
    "Exhibitions",
    "StartExhibitionRequest",
    "WatcherMessage",
    "WelcomeMessage",
    "parse_watcher_message",
]

MAX_EXHIBITIONS_PAGE: Final = 50
"""The most exhibitions one list holds."""


class WelcomeMessage(WireModel):
    """What a watcher is told first: that it watches, from where, and whom."""

    type: Literal["welcome"]
    role: Literal["watcher"]
    """What the connection is: a watcher, who sees the match and cannot act in it."""

    perspective: Side
    """The side drawn at the bottom of the board: the same for every watcher."""

    white: UserView
    """The player of White."""

    black: UserView
    """The player of Black."""


type WatcherMessage = Annotated[
    WelcomeMessage | SnapshotMessage | EventMessage | ErrorMessage | PresenceMessage,
    Field(discriminator="type"),
]
"""Every message the server sends a watcher, discriminated on ``type``."""

_WATCHER_MESSAGES: Final = TypeAdapter[WatcherMessage](WatcherMessage)


def parse_watcher_message(data: str | bytes) -> WatcherMessage:
    """Read a frame the server sent a watcher.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the watcher's
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return parse_frame(_WATCHER_MESSAGES, data, "watcher message")


class StartExhibitionRequest(WireModel):
    """Start an exhibition: ``POST /api/v1/arena/matches``."""

    white: Identifier
    """The bot that plays White, by its id in ``GET /api/v1/bots``."""

    black: Identifier
    """The bot that plays Black; it may be the bot that plays White."""

    format: MatchFormat
    """How the match is scored, as people's matches are."""

    white_difficulty: Difficulty | None
    """How hard White plays, for a bot that has levels; ``null`` for its default, and
    ignored for any other bot."""

    black_difficulty: Difficulty | None
    """How hard Black plays; ``null`` for its default."""


class ExhibitionSummary(WireModel):
    """One exhibition: who plays, how, and how it stands or ended."""

    match_id: Identifier
    """The match's id: its socket is ``/ws/matches/{match_id}``, and anyone with a
    session reads it and its replay."""

    white: UserView
    """The player of White."""

    black: UserView
    """The player of Black."""

    white_difficulty: Difficulty | None
    """How hard White plays, if it is a bot with levels."""

    black_difficulty: Difficulty | None
    """How hard Black plays, if it is a bot with levels."""

    format: MatchFormat
    """How the match is scored."""

    score: ScoreView
    """The points each side has won so far."""

    status: MatchStatus
    """Whether the match is still being played."""

    winner: Side | None
    """The side that won, once the match is finished; ``null`` before."""

    paid: bool
    """Whether a paid model plays in it, under the operator's daily money cap."""

    started_at: AwareDatetime
    """When the match was created."""

    finished_at: AwareDatetime | None
    """When the match ended, or ``null`` while it is played."""

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        """Refuse a line that disagrees with itself about whether the match is over."""
        over = self.status == "finished"
        if over != (self.winner is not None):
            msg = "a finished match has a winner, and a match in progress has none"
            raise ValueError(msg)
        if over != (self.finished_at is not None):
            msg = "a finished match has an end time, and a match in progress has none"
            raise ValueError(msg)
        return self


class Exhibitions(WireModel):
    """The exhibitions, newest first: ``GET /api/v1/arena/matches``'s answer."""

    matches: tuple[ExhibitionSummary, ...] = Field(max_length=MAX_EXHIBITIONS_PAGE)
    """The live and the recent exhibitions, newest first."""
