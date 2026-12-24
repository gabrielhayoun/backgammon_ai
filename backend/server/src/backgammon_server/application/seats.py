"""Who decides for each side of a match, and who must decide now (ADR-005, ADR-012).

Each seat of a match decides in one of two ways:

- a :class:`ClientSeat` decides from outside the server: a person in a browser, the same
  person for both sides in hot-seat, and from M3 an external bot. The match session
  tells its holder what to decide, as a :class:`PendingDecision`, through the
  :class:`~backgammon_server.application.ports.DecisionNotifier` port;
- an :class:`AgentSeat` decides inside the server: the match session asks the bot's
  :class:`~backgammon_ai.agent.Agent`, and sends the decision as the bot's principal,
  through the same queue as every other command.

:func:`acting_seats` is the one rule for who must act in a state, and
:func:`agent_action` turns an agent's decision into the turn action it stands for.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Decision
from backgammon_engine import MatchState, Phase, Side
from backgammon_server.application.actions import (
    AnswerDouble,
    AnswerResignation,
    ChoosePlay,
    Double,
    RollDice,
    TurnAction,
)
from backgammon_server.application.identity import Principal
from backgammon_server.application.ids import MatchId, TurnId, UserId

__all__ = [
    "ActingSeat",
    "AgentSeat",
    "ClientSeat",
    "MatchSeats",
    "PendingDecision",
    "Seat",
    "acting_seats",
    "agent_action",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class ClientSeat:
    """A seat whose holder decides from outside the server, and is told what to decide.

    A person in a browser holds one; in hot-seat, the same person holds both. From M3 an
    external bot holds one too, and learns its decisions the same way.

    :param user_id: The seat's holder.
    """

    user_id: UserId


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentSeat:
    """A bot's seat, whose decisions the match session asks of an agent in the server.

    :param principal: The bot's principal: the session sends the agent's decisions as
        this principal, so they meet the same checks as anyone's.
    :param agent: The agent that decides for the bot.
    """

    principal: Principal
    agent: Agent

    @property
    def user_id(self) -> UserId:
        """The seat's holder: the bot's user."""
        return self.principal.user_id


type Seat = ClientSeat | AgentSeat
"""How a seat decides: from outside the server, or by an agent inside it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MatchSeats:
    """How each side of a match decides.

    The same client seat on both sides is a hot-seat match: one person plays both sides
    on one device.

    :param white: White's seat.
    :param black: Black's seat.
    """

    white: Seat
    black: Seat

    def of(self, side: Side) -> Seat:
        """Return the seat of ``side``.

        :param side: The side.
        """
        return self.white if side is Side.WHITE else self.black


@dataclass(frozen=True, slots=True, kw_only=True)
class ActingSeat:
    """A seat that must act now, and the side it acts for.

    :param side: The side the seat acts for.
    :param seat: The seat.
    """

    side: Side
    seat: Seat


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingDecision:
    """A decision a client seat owes its match: who decides, for which side, and when.

    The delivery layer turns it into the protocol's ``decision_required``, with the
    graph of a play, from the state it carries (BG-24): the application never builds a
    protocol message itself (ADR-002).

    :param match_id: The match.
    :param user_id: Who must decide: the seat's holder.
    :param side: The side it decides for; in hot-seat, the holder holds both.
    :param turn_id: The decision's turn id, which the command that answers it carries.
    :param state: The match when the decision was issued.
    """

    match_id: MatchId
    user_id: UserId
    side: Side
    turn_id: TurnId
    state: MatchState


_ON_TURN: Final = frozenset({Phase.TURN_START, Phase.AWAITING_PLAY})
"""The phases in which the side on turn acts: it rolls, doubles, resigns or plays."""

_ANSWERS: Final = frozenset({Phase.CUBE_OFFERED, Phase.RESIGN_OFFERED})
"""The phases in which the opponent of the side on turn answers its offer."""


def acting_seats(state: MatchState, seats: MatchSeats) -> tuple[ActingSeat, ...]:
    """Return the seats that must act in ``state``, each with the side it acts for.

    - In a game, one seat: the side on turn rolls, doubles, resigns and plays; its
      opponent answers a double or a resignation.
    - Between games, when an agent holds a seat, that seat alone, White's first: the
      session starts the next game itself. Otherwise every holder is asked to be ready,
      once, for its own side, or for White when it holds both.
    - Once the match is over, nobody.

    :param state: The match.
    :param seats: How each side decides.
    :return: The acting seats, in side order.

    >>> from backgammon_engine import MatchSettings
    >>> settings = MatchSettings(length=3, crawford=True, jacoby=False)
    >>> new_match = MatchState(settings=settings, phase=Phase.GAME_OVER)
    >>> alice = ClientSeat(user_id=UserId("alice"))
    >>> acting_seats(new_match, MatchSeats(white=alice, black=alice))
    (ActingSeat(side=<Side.WHITE: 'white'>, seat=ClientSeat(user_id='alice')),)
    """
    game = state.game
    if game is not None and state.phase in _ON_TURN | _ANSWERS:
        side = game.turn.opponent if state.phase in _ANSWERS else game.turn
        return (ActingSeat(side=side, seat=seats.of(side)),)
    if state.phase is not Phase.GAME_OVER:
        return ()
    everyone = tuple(ActingSeat(side=side, seat=seats.of(side)) for side in Side)
    agents = tuple(acting for acting in everyone if isinstance(acting.seat, AgentSeat))
    if agents:
        return agents[:1]
    holders: dict[UserId, ActingSeat] = {}
    for acting in everyone:
        holders.setdefault(acting.seat.user_id, acting)
    return tuple(holders.values())


_ACTIONS: Final[Mapping[Action, TurnAction]] = MappingProxyType(
    {
        Action.ROLL: RollDice(),
        Action.DOUBLE: Double(),
        Action.TAKE: AnswerDouble(take=True),
        Action.DROP: AnswerDouble(take=False),
        Action.ACCEPT: AnswerResignation(accept=True),
        Action.REJECT: AnswerResignation(accept=False),
    }
)
"""The turn action of every action that names no play."""


def agent_action(decision: Decision) -> TurnAction:
    """Return the turn action that an agent's ``decision`` stands for.

    The match session sends it as the bot's command, so the use case draws the dice of
    a roll and the engine checks the decision again.

    :param decision: The agent's decision.

    >>> agent_action(Decision(action=Action.TAKE))
    AnswerDouble(take=True)
    """
    if decision.play_id is not None:
        return ChoosePlay(play_id=decision.play_id)
    return _ACTIONS[decision.action]
