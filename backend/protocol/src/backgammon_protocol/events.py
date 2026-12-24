"""The match events on the wire: what happened, one DTO per engine event (M006).

The engine records a match as a log of events (ADR-004); the server sends each one, in
an ``event`` message with its ``seq`` and the match view after it. The event says what
happened, for animations, sounds and the move list; the view says where the match now
stands, so a client never applies an event itself (spec BG-19, Q006).

Each DTO's ``type`` is the engine event's name in snake case, and :data:`MatchEvent` is
their union, discriminated on ``type``. Sides, levels and Crawford statuses are the
wire's vocabulary; dice are two faces in the order rolled.
"""

from typing import Annotated, Literal

from pydantic import Field

from backgammon_protocol.base import WireModel
from backgammon_protocol.graph import MAX_MOVES, CheckerMoveView
from backgammon_protocol.snapshot import ScoreView, SettingsView
from backgammon_protocol.vocabulary import (
    CrawfordStatus,
    DieFace,
    Identifier,
    Side,
    WinLevel,
)

__all__ = [
    "CubeDroppedEvent",
    "CubeOfferedEvent",
    "CubeTakenEvent",
    "DiceRolledEvent",
    "GameStartedEvent",
    "GameWonEvent",
    "MatchCreatedEvent",
    "MatchEvent",
    "MatchForfeitedEvent",
    "MatchWonEvent",
    "OpeningRolledEvent",
    "PlayMadeEvent",
    "ResignAcceptedEvent",
    "ResignOfferedEvent",
    "ResignRejectedEvent",
    "TurnPassedEvent",
]


class MatchCreatedEvent(WireModel):
    """A match was created; it starts between games, before its first one."""

    type: Literal["match_created"]
    settings: SettingsView
    """How the match is played."""

    white: Identifier
    """Who plays White: the seat's id."""

    black: Identifier
    """Who plays Black: the seat's id, the same as White's in hot-seat."""


class GameStartedEvent(WireModel):
    """A new game of the match started; its opening roll follows."""

    type: Literal["game_started"]
    number: int = Field(ge=1)
    """The game's number in the match, from 1."""

    score: ScoreView
    """The score before the game."""

    crawford: CrawfordStatus
    """Where the game stands under the Crawford rule."""


class OpeningRolledEvent(WireModel):
    """Each side rolled one die to decide who moves first."""

    type: Literal["opening_rolled"]
    dice: tuple[DieFace, DieFace]
    """The opening roll: White's die, then Black's."""

    opener: Side | None
    """The side with the higher die, which moves first and plays both dice; ``null``
    when the dice tie, which starts nothing."""


class DiceRolledEvent(WireModel):
    """The side on turn rolled its dice."""

    type: Literal["dice_rolled"]
    side: Side
    """The side that rolled."""

    dice: tuple[DieFace, DieFace]
    """The dice, as rolled."""


class PlayMadeEvent(WireModel):
    """The side on turn played its dice."""

    type: Literal["play_made"]
    side: Side
    """The side that played."""

    moves: tuple[CheckerMoveView, ...] = Field(max_length=MAX_MOVES)
    """The canonical play, in the mover's own pip numbers: the moves the match records,
    which may come in another order than the player entered them."""


class _SideEvent(WireModel):
    """The base of the events whose only fact is the side they concern."""

    type: str
    side: Side
    """The side the event concerns; each event says which."""


class TurnPassedEvent(_SideEvent):
    """A turn ended without a play, because the roll allowed no move.

    ``side`` is the side whose turn ended; its opponent's turn starts.
    """

    type: Literal["turn_passed"]


class CubeOfferedEvent(_SideEvent):
    """The side on turn doubled, before rolling. ``side`` is the doubler."""

    type: Literal["cube_offered"]


class CubeTakenEvent(_SideEvent):
    """The double was taken: the cube is worth twice as much, and the taker owns it.

    ``side`` is the taker.
    """

    type: Literal["cube_taken"]


class CubeDroppedEvent(_SideEvent):
    """The double was dropped: the game is over, and the doubler wins it.

    ``side`` is the side that dropped.
    """

    type: Literal["cube_dropped"]


class ResignOfferedEvent(WireModel):
    """The side on turn offered to resign."""

    type: Literal["resign_offered"]
    side: Side
    """The resigning side."""

    level: WinLevel
    """What it concedes: a single game, a gammon or a backgammon."""


class ResignAcceptedEvent(_SideEvent):
    """The resignation was accepted: the game is over.

    ``side`` is the side that accepted, which wins the game.
    """

    type: Literal["resign_accepted"]


class ResignRejectedEvent(_SideEvent):
    """The resignation was rejected: play goes on where it stopped.

    ``side`` is the side that rejected.
    """

    type: Literal["resign_rejected"]


class GameWonEvent(WireModel):
    """A game ended, by bearing off, by a dropped double or by a resignation."""

    type: Literal["game_won"]
    winner: Side
    """The side that won it."""

    level: WinLevel
    """How much it was won by."""

    points: int = Field(ge=1)
    """What the winner scores."""


class MatchWonEvent(WireModel):
    """A side reached the match's length: the match is over."""

    type: Literal["match_won"]
    winner: Side
    """The side that won the match."""


class MatchForfeitedEvent(_SideEvent):
    """A side gave the match up: the match is over, and its opponent wins it.

    ``side`` is the side that forfeited.
    """

    type: Literal["match_forfeited"]


type MatchEvent = Annotated[
    MatchCreatedEvent
    | GameStartedEvent
    | OpeningRolledEvent
    | DiceRolledEvent
    | PlayMadeEvent
    | TurnPassedEvent
    | CubeOfferedEvent
    | CubeTakenEvent
    | CubeDroppedEvent
    | ResignOfferedEvent
    | ResignAcceptedEvent
    | ResignRejectedEvent
    | GameWonEvent
    | MatchWonEvent
    | MatchForfeitedEvent,
    Field(discriminator="type"),
]
"""Every event a match's log can hold, discriminated on ``type``."""
