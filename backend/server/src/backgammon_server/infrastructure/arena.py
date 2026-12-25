"""The arena's seats: paced agents, in a pool of their own (spec BG-67, ADR-017).

An exhibition's bots play at a pace a person can follow, and think where a guest's bot
never waits for them:

- :class:`PacedAgent` wraps any agent, a policy in the pool or a paid model, and makes
  each of its decisions take at least the pace: the pace runs *beside* the decision, so
  a decision that takes longer than the pace takes no longer for it, and the pace never
  counts against the decision's own deadline, which the agent keeps inside its call;
- :class:`PacedSeating` wraps a seating, so that every agent it builds is paced;
- :class:`ArenaSeating` routes each seat by whether its match is an exhibition: the
  arena's seating, paced and over a pool of its own, builds the exhibitions' seats, and
  the guests' seating every other one. A restart builds a stored exhibition's seats the
  same way, since the flag is on the match's row.

A pace of 0 is no pacing: the agent itself decides, which the tests use.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_server.application.catalogue import BotSeating, SeatOptions
from backgammon_server.application.ids import UserId

__all__ = ["DEFAULT_PACE", "ArenaSeating", "PacedAgent", "PacedSeating", "Sleep"]

DEFAULT_PACE: Final = 1.5
"""Seconds each decision of an exhibition takes at least: a roll and a play are two
decisions, so a turn takes about three seconds, which a person can follow."""

type Sleep = Callable[[float], Awaitable[None]]
"""Waits for a number of seconds; :func:`asyncio.sleep`, or a test's fake."""


def _check_pace(pace: float) -> None:
    """Refuse a pace that is not a number of seconds from 0.

    :raises ValueError: If it is negative or not a number.
    """
    if not pace >= 0:
        msg = f"a pace is a number of seconds from 0, not {pace}"
        raise ValueError(msg)


class PacedAgent:
    """An agent whose every decision takes at least a pace.

    :param agent: The agent that decides.
    :param pace: The least seconds a decision takes; 0 for none.
    :param sleep: Waits for the pace; :func:`asyncio.sleep` unless a test passes a fake.
    :raises ValueError: If ``pace`` is negative.
    """

    __slots__ = ("_agent", "_pace", "_sleep")

    def __init__(
        self, agent: Agent, *, pace: float, sleep: Sleep = asyncio.sleep
    ) -> None:
        """Keep the agent and the pace."""
        _check_pace(pace)
        self._agent = agent
        self._pace = pace
        self._sleep = sleep

    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the agent's decision, once the pace has also passed.

        The agent starts thinking at once and the pace runs beside it; when the seat is
        cancelled, or the agent fails, the pace is dropped with it.

        :param request: The decision the match awaits from this seat.
        """
        if self._pace == 0:
            return await self._agent.decide(request)
        pause = asyncio.ensure_future(self._sleep(self._pace))
        try:
            decision = await self._agent.decide(request)
            await pause
        finally:
            pause.cancel()
        return decision


class PacedSeating:
    """A seating whose agents are all paced.

    :param seating: The seating that builds the agents.
    :param pace: The least seconds each decision takes.
    :param sleep: Waits for the pace; :func:`asyncio.sleep` unless a test passes a fake.
    :raises ValueError: If ``pace`` is negative.
    """

    __slots__ = ("_pace", "_seating", "_sleep")

    def __init__(
        self, seating: BotSeating, *, pace: float, sleep: Sleep = asyncio.sleep
    ) -> None:
        """Keep the seating and the pace."""
        _check_pace(pace)
        self._seating = seating
        self._pace = pace
        self._sleep = sleep

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots the wrapped seating plays."""
        return self._seating.bot_ids()

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Return the wrapped seating's agent for the seat, paced.

        :param bot_id: The bot.
        :param options: The seat's match and difficulty.
        :return: The paced agent; ``None`` for a bot without one.
        """
        agent = self._seating.agent(bot_id, options)
        if agent is None:
            return None
        return PacedAgent(agent, pace=self._pace, sleep=self._sleep)


class ArenaSeating:
    """The seating the match sessions use: the arena's for exhibitions, else a guest's.

    :param guests: Builds the seats of every match that is not an exhibition.
    :param arena: Builds the seats of the exhibitions.
    """

    __slots__ = ("_arena", "_guests")

    def __init__(self, *, guests: BotSeating, arena: BotSeating) -> None:
        """Keep both seatings."""
        self._guests = guests
        self._arena = arena

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return every bot either seating plays, once, the guests' first."""
        return tuple(dict.fromkeys((*self._guests.bot_ids(), *self._arena.bot_ids())))

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Build the agent of a seat with the seating its match belongs to.

        :param bot_id: The bot.
        :param options: The seat's options; ``exhibition`` chooses the arena's seating.
        """
        seating = self._arena if options.exhibition else self._guests
        return seating.agent(bot_id, options)
