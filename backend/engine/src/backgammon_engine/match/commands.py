"""The commands of a match: what a seat, or the server, asks the match to do.

A command is a request, not a fact. The decider
(:class:`~backgammon_engine.match.decider.MatchDecider`) checks it against the
match's phase, the side that sends it and the rules, and answers with the events it
causes or with a domain error (ADR-004). Commands carry no command id and no turn id:
those belong to the protocol (ADR-005), which maps its messages onto these values
one to one.

Every command that acts within a game names the ``side`` that sends it, which is the
engine's notion of a seat; the application checks which principal holds which side.
Dice arrive in commands too, drawn by the application from its dice source: the
decider never rolls.
"""

from dataclasses import dataclass
from typing import NewType

from backgammon_engine.dice import Dice
from backgammon_engine.movegen.graph import PlayId
from backgammon_engine.side import Side
from backgammon_engine.state import MatchSettings, WinLevel

__all__ = [
    "AcceptResignation",
    "Command",
    "CreateMatch",
    "DropDouble",
    "Forfeit",
    "OfferDouble",
    "OfferResignation",
    "RejectResignation",
    "Roll",
    "SeatId",
    "StartGame",
    "SubmitPlay",
    "TakeDouble",
]

SeatId = NewType("SeatId", str)
"""Who sits on a side: an opaque id that the application chooses, such as a user's or
a bot's. The match records it and never reads it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateMatch:
    """Create a match: how it is played, and who sits on each side.

    It is the only command a match accepts before it exists.

    :param settings: How the match is played.
    :param white: Who plays White.
    :param black: Who plays Black; the same id as White in a hot-seat match.
    """

    settings: MatchSettings
    white: SeatId
    black: SeatId


@dataclass(frozen=True, slots=True, kw_only=True)
class StartGame:
    """Start the next game with an opening roll, one die for each side.

    The side with the higher die moves first and plays both dice. Equal dice are a
    tie, which starts nothing: the next ``StartGame`` rolls again.

    :param opening: The opening roll: White's die first, Black's second.
    """

    opening: Dice


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """Roll the dice, at the start of the side's turn.

    :param side: The side that rolls: the side on turn.
    :param dice: The dice drawn for it.
    """

    side: Side
    dice: Dice


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmitPlay:
    """Play the dice: choose one of the legal plays of the roll by its id.

    :param side: The side that plays: the side on turn.
    :param play_id: The play's index in
        :func:`~backgammon_engine.movegen.fast.legal_plays`, which is also its leaf's
        play id in the turn's :class:`~backgammon_engine.movegen.graph.PlayGraph`
        (ADR-003).
    """

    side: Side
    play_id: PlayId


@dataclass(frozen=True, slots=True, kw_only=True)
class OfferDouble:
    """Double: offer the opponent the cube at twice its value, before rolling.

    :param side: The side that doubles: the side on turn.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class TakeDouble:
    """Take the double: play on at twice the stake, and own the cube.

    :param side: The side that takes: the opponent of the doubler.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class DropDouble:
    """Drop the double: concede the game at the cube's value before the double.

    :param side: The side that drops: the opponent of the doubler.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class OfferResignation:
    """Offer to resign: concede the game at a level, on one's own turn.

    A side may offer before rolling or after; offered after rolling, the dice stay on
    the board until the opponent answers.

    :param side: The side that resigns: the side on turn.
    :param level: What it concedes: a single game, a gammon or a backgammon.
    """

    side: Side
    level: WinLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class AcceptResignation:
    """Accept the resignation: win the game at the level offered.

    :param side: The side that accepts: the opponent of the resigning side.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class RejectResignation:
    """Reject the resignation: play goes on where it stopped.

    :param side: The side that rejects: the opponent of the resigning side.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class Forfeit:
    """Give the match up, at any time before it is over: the opponent wins it.

    The server sends it when a player abandons the match or leaves a money session,
    and later when a clock runs out.

    :param side: The side that forfeits: either side.
    """

    side: Side


type Command = (
    CreateMatch
    | StartGame
    | Roll
    | SubmitPlay
    | OfferDouble
    | TakeDouble
    | DropDouble
    | OfferResignation
    | AcceptResignation
    | RejectResignation
    | Forfeit
)
"""Every command a match understands."""
