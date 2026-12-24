"""The events of a match: the facts its log records, named in the past tense.

The decider (:class:`~backgammon_engine.match.decider.MatchDecider`) returns them
from ``decide`` and applies them with ``evolve``; the state of a match is the fold of
its events (ADR-004). An event is never checked again: it records what happened, with
the facts that the next state, a replay or a reader of the log needs. The dice are
events too, recorded before anyone sees them, so a replay never rolls again.

Events carry no sequence number: the store numbers a match's events as it appends
them.
"""

from dataclasses import dataclass

from backgammon_engine.dice import Dice
from backgammon_engine.match.commands import SeatId
from backgammon_engine.play import Play
from backgammon_engine.side import Side
from backgammon_engine.state import CrawfordStatus, MatchSettings, Score, WinLevel

__all__ = [
    "CubeDropped",
    "CubeOffered",
    "CubeTaken",
    "DiceRolled",
    "Event",
    "GameStarted",
    "GameWon",
    "MatchCreated",
    "MatchForfeited",
    "MatchWon",
    "OpeningRolled",
    "PlayMade",
    "ResignAccepted",
    "ResignOffered",
    "ResignRejected",
    "TurnPassed",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchCreated:
    """A match was created; it starts between games, before its first one.

    :param settings: How the match is played.
    :param white: Who plays White.
    :param black: Who plays Black.
    """

    settings: MatchSettings
    white: SeatId
    black: SeatId


@dataclass(frozen=True, slots=True, kw_only=True)
class GameStarted:
    """A new game of the match started; its opening roll follows.

    :param number: The game's number in the match, from 1.
    :param score: The score before the game.
    :param crawford: Where the game stands under the Crawford rule.
    """

    number: int
    score: Score
    crawford: CrawfordStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class OpeningRolled:
    """Each side rolled one die to decide who moves first.

    :param dice: The opening roll: White's die first, Black's second.
    :param opener: The side with the higher die, which moves first and plays both
        dice; ``None`` when the dice tie, which starts nothing.
    """

    dice: Dice
    opener: Side | None


@dataclass(frozen=True, slots=True, kw_only=True)
class DiceRolled:
    """The side on turn rolled its dice.

    :param side: The side that rolled.
    :param dice: The dice, as rolled.
    """

    side: Side
    dice: Dice


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayMade:
    """The side on turn played its dice.

    :param side: The side that played.
    :param play: The canonical play, as
        :func:`~backgammon_engine.movegen.fast.legal_plays` writes it.
    """

    side: Side
    play: Play


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnPassed:
    """A turn ended without a play, because the roll allowed no move.

    :param side: The side whose turn ended; its opponent's turn starts.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class CubeOffered:
    """The side on turn doubled, before rolling.

    :param side: The doubler.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class CubeTaken:
    """The double was taken: the cube is worth twice as much, and the taker owns it.

    :param side: The taker.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class CubeDropped:
    """The double was dropped: the game is over, and the doubler wins it.

    :param side: The side that dropped.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class ResignOffered:
    """The side on turn offered to resign.

    :param side: The resigning side.
    :param level: What it concedes: a single game, a gammon or a backgammon.
    """

    side: Side
    level: WinLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class ResignAccepted:
    """The resignation was accepted: the game is over.

    :param side: The side that accepted, which wins the game.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class ResignRejected:
    """The resignation was rejected: play goes on where it stopped.

    :param side: The side that rejected.
    """

    side: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class GameWon:
    """A game ended, by bearing off, by a dropped double or by a resignation.

    :param winner: The side that won it.
    :param level: How much it was won by.
    :param points: What the winner scores: the cube's value times the level's
        multiplier, or the cube's value alone under the Jacoby rule.
    """

    winner: Side
    level: WinLevel
    points: int


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchWon:
    """A side reached the match's length: the match is over.

    :param winner: The side that won the match.
    """

    winner: Side


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchForfeited:
    """A side gave the match up: the match is over, and its opponent wins it.

    :param side: The side that forfeited.
    """

    side: Side


type Event = (
    MatchCreated
    | GameStarted
    | OpeningRolled
    | DiceRolled
    | PlayMade
    | TurnPassed
    | CubeOffered
    | CubeTaken
    | CubeDropped
    | ResignOffered
    | ResignAccepted
    | ResignRejected
    | GameWon
    | MatchWon
    | MatchForfeited
)
"""Every event a match's log can hold."""
