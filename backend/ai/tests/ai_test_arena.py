"""Agents, seats, dice and observers for the arena's tests.

The tests import this module as ``ai_test_arena``: the root ``pyproject.toml`` puts
the AI's tests folder on pytest's ``pythonpath``. Nothing here is a mock: each helper
is a small, real implementation of a contract the arena uses.
"""

import asyncio
import random
from collections.abc import Callable, Iterable, Sequence
from typing import override

from backgammon_ai.agent import Agent
from backgammon_ai.arena.games import Observer
from backgammon_ai.arena.seats import Seat
from backgammon_ai.decisions import Action, Decision, DecisionRequest
from backgammon_ai.policy import CubeAction, DoubleResponse, Policy, policy_decision
from backgammon_engine import Dice, Event, MatchState, PlayId, Side


class InlineAgent(Agent):
    """An agent that lets a policy decide, after yielding once to its event loop.

    It records the event loop of each decision, so that a test can tell which loop
    ran it.

    :param policy: The policy that decides.
    """

    def __init__(self, policy: Policy) -> None:
        """Keep the policy; no decision made yet."""
        self.policy = policy
        self.loops: list[asyncio.AbstractEventLoop] = []

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Yield to the loop, note it, then return the policy's decision."""
        await asyncio.sleep(0)
        self.loops.append(asyncio.get_running_loop())
        return policy_decision(self.policy, request)


class RecordingSeat(Seat):
    """A seat that lets another decide, and records every request it is asked.

    :param seat: The seat that decides.
    """

    def __init__(self, seat: Seat) -> None:
        """Keep the seat; nothing asked yet."""
        self.seat = seat
        self.requests: list[DecisionRequest] = []

    @override
    def decide(self, request: DecisionRequest) -> Decision:
        """Record the request, then let the other seat decide."""
        self.requests.append(request)
        return self.seat.decide(request)


class SpyObserver(Observer):
    """An observer that records what it is told: games started, events and states.

    ``games`` holds the events of each game of a series, split where a game starts.
    """

    def __init__(self) -> None:
        """Start with nothing seen."""
        self.started: list[tuple[int, Side]] = []
        self.events: list[Event] = []
        self.states: list[MatchState] = []
        self.games: list[list[Event]] = []

    @override
    def game_started(self, index: int, first: Side) -> None:
        """Record the game's index and the first seat's colour."""
        self.started.append((index, first))
        self.games.append([])

    @override
    def events_recorded(self, events: Sequence[Event], state: MatchState) -> None:
        """Record the events and the state they lead to."""
        self.events.extend(events)
        self.states.append(state)
        if self.games:
            self.games[-1].extend(events)


def scripted_roll(dice: Iterable[Dice], then: Callable[[], Dice]) -> Callable[[], Dice]:
    """Return a roll function that draws ``dice`` in order, then from ``then``.

    :param dice: The first rolls, openings included.
    :param then: Where the rolls come from once ``dice`` runs out.
    """
    scripted = iter(dice)

    def roll() -> Dice:
        """Draw the next scripted roll, or one from ``then``."""
        drawn = next(scripted, None)
        return then() if drawn is None else drawn

    return roll


class CountingPolicy(Policy):
    """A policy that lets another choose, and counts the plays it is asked for.

    It keeps a count, which no policy run in a worker could; the arena runs its
    policies in-process.

    :param policy: The policy that decides.
    """

    def __init__(self, policy: Policy) -> None:
        """Keep the policy; no play asked yet."""
        self.policy = policy
        self.plays = 0

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Count the play, then let the other policy choose it."""
        self.plays += 1
        return self.policy.choose_play(request)

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Let the other policy decide."""
        return self.policy.cube_action(request)

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Let the other policy answer."""
        return self.policy.respond_double(request)


class InterruptingPolicy(CountingPolicy):
    """A policy that is interrupted, as by Ctrl-C, when asked for one play too many.

    :param policy: The policy that decides until then.
    :param plays: How many plays it makes before the interruption.
    """

    def __init__(self, policy: Policy, plays: int) -> None:
        """Keep the policy and the number of plays it makes."""
        super().__init__(policy)
        self.most = plays

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Choose, or raise :class:`KeyboardInterrupt` past the last play."""
        if self.plays == self.most:
            raise KeyboardInterrupt
        return super().choose_play(request)


class EagerPolicy(Policy):
    """A policy that plays at random and turns the cube by chance, for cube tests.

    Everything it decides comes from its source, so a seed gives the same bot.

    :param source: The seeded source its choices are drawn from.
    :param double: The chance that it doubles when it may.
    :param take: The chance that it takes a double.
    """

    def __init__(
        self, source: random.Random, *, double: float = 0.5, take: float = 0.75
    ) -> None:
        """Keep the source and the chances."""
        self.source = source
        self.double = double
        self.take = take

    @override
    def choose_play(self, request: DecisionRequest) -> PlayId:
        """Choose a legal play at random."""
        return PlayId(self.source.randrange(len(request.plays)))

    @override
    def cube_action(self, request: DecisionRequest) -> CubeAction:
        """Double with the given chance, else roll."""
        return Action.DOUBLE if self.source.random() < self.double else Action.ROLL

    @override
    def respond_double(self, request: DecisionRequest) -> DoubleResponse:
        """Take with the given chance, else drop."""
        return Action.TAKE if self.source.random() < self.take else Action.DROP
