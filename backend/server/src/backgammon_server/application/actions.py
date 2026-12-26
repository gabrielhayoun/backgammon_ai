"""What a seat asks during a match: turn actions, turn commands and their outcomes.

A seat never names its side and never rolls: the application works out the side from
the seats and the state, and draws the dice from its dice source. So the actions carry
less than the engine's commands, and map onto them, and onto the protocol's messages
(ADR-005), one to one:

==================  ==========================  ==============================
Protocol message    Action                      Engine command
==================  ==========================  ==============================
``ready``           :class:`StartNextGame`      ``StartGame``, ties re-rolled
``roll``            :class:`RollDice`           ``Roll``
``submit_play``     :class:`ChoosePlay`         ``SubmitPlay``
``offer_double``    :class:`Double`             ``OfferDouble``
``respond_double``  :class:`AnswerDouble`       ``TakeDouble``, ``DropDouble``
``offer_resign``    :class:`Resign`             ``OfferResignation``
``respond_resign``  :class:`AnswerResignation`  ``AcceptResignation``,
                                                ``RejectResignation``
==================  ==========================  ==============================

A :class:`TurnCommand` wraps an action with the match, the command's id and the turn
it acts on; a :class:`TurnOutcome` says what it recorded.
"""

from dataclasses import dataclass
from typing import Final

from backgammon_ai.decisions import Comment
from backgammon_engine import MatchState, Phase, PlayId, Side, WinLevel
from backgammon_server.application.ids import CmdId, MatchId, TurnId
from backgammon_server.application.matches import RecordedEvent

__all__ = [
    "AnswerDouble",
    "AnswerResignation",
    "ChoosePlay",
    "Double",
    "Resign",
    "RollDice",
    "StartNextGame",
    "TurnAction",
    "TurnCommand",
    "TurnOutcome",
    "acting_side",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class StartNextGame:
    """Start the next game: the server rolls the opening until it is not a tie."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RollDice:
    """Roll, at the start of the turn: the server draws the dice."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ChoosePlay:
    """Play the dice: choose a leaf of the turn's legal-move graph.

    :param play_id: The play's id: its index in the engine's ``legal_plays()``, and its
        leaf's play id in the turn's ``PlayGraph`` (ADR-003).
    """

    play_id: PlayId


@dataclass(frozen=True, slots=True, kw_only=True)
class Double:
    """Offer the opponent the cube at twice its value, before rolling."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerDouble:
    """Answer a double.

    :param take: ``True`` to take it and play on at twice the stake; ``False`` to drop
        it and concede the game.
    """

    take: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Resign:
    """Offer to resign the game, on one's own turn.

    :param level: What is conceded: a single game, a gammon or a backgammon.
    """

    level: WinLevel


@dataclass(frozen=True, slots=True, kw_only=True)
class AnswerResignation:
    """Answer an offer to resign.

    :param accept: ``True`` to accept it and win the game at its level; ``False`` to
        reject it and play on.
    """

    accept: bool


type TurnAction = (
    StartNextGame
    | RollDice
    | ChoosePlay
    | Double
    | AnswerDouble
    | Resign
    | AnswerResignation
)
"""Every action a seat may send during a match."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnCommand:
    """A seat's action, as it reaches the application (ADR-005).

    :param match_id: The match it acts on.
    :param cmd_id: Its id, chosen by the sender: the same id sent again is the same
        command, answered as a duplicate.
    :param turn_id: The turn it acts on: the turn id of the decision the sender saw.
    :param action: What the seat asks.
    :param comment: What the seat says with it (BG-66): only a match session sets it, as
        the bot's command, from the agent's decision. The delivery layer builds every
        other command from a message that has no such field, so nobody else can speak
        for a seat. The use case cleans it and stores it beside the first event.
    """

    match_id: MatchId
    cmd_id: CmdId
    turn_id: TurnId
    action: TurnAction
    comment: Comment | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnOutcome:
    """What a turn command recorded, and where the match stands after it.

    :param match_id: The match.
    :param cmd_id: The command.
    :param events: The events the command recorded, in order. For a duplicate, the
        events it recorded the first time.
    :param state: The match's state after the command; for a duplicate, its current
        state.
    :param version: The match's version after the command; for a duplicate, its
        current version.
    :param duplicate: Whether the command had already been recorded, so that nothing
        was done this time.
    """

    match_id: MatchId
    cmd_id: CmdId
    events: tuple[RecordedEvent, ...]
    state: MatchState
    version: int
    duplicate: bool

    @property
    def turn_id(self) -> TurnId:
        """The turn id the match's next command must carry: its version."""
        return TurnId(self.version)


_IN_GAME: Final = frozenset(
    {Phase.TURN_START, Phase.AWAITING_PLAY, Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED}
)
"""The phases with a game in progress."""


def acting_side(state: MatchState, action: TurnAction) -> Side | None:
    """Return the side that would send ``action`` now, if any.

    The side on turn rolls, plays, doubles and resigns; its opponent answers a double
    or a resignation. No side sends ``StartNextGame``, and no side acts in a game when
    none is in progress. Whether the phase accepts the action is the engine's question:
    this only says who would ask.

    :param state: The match.
    :param action: The action.
    :return: The side, or ``None``.

    >>> from backgammon_engine import CreateMatch, Dice, MatchDecider, MatchSettings
    >>> from backgammon_engine import SeatId, StartGame
    >>> decider = MatchDecider()
    >>> settings = MatchSettings(length=5, crawford=True, jacoby=False)
    >>> create = CreateMatch(settings=settings, white=SeatId("a"), black=SeatId("b"))
    >>> new = decider.fold(decider.decide(None, create))
    >>> opened = decider.fold(decider.decide(new, StartGame(opening=Dice(3, 1))), new)
    >>> acting_side(opened, RollDice()), acting_side(opened, AnswerDouble(take=True))
    (<Side.WHITE: 'white'>, <Side.BLACK: 'black'>)
    """
    game = state.game
    if isinstance(action, StartNextGame) or game is None or state.phase not in _IN_GAME:
        return None
    if isinstance(action, AnswerDouble | AnswerResignation):
        return game.turn.opponent
    return game.turn
