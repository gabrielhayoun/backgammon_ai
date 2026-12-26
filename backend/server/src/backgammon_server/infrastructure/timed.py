"""Agents that time their decisions for the metrics (BG-74, ADR-018).

A :class:`TimedAgent` wraps the agent of a built-in bot and reports each decision to the
metrics port: how long the agent itself took, and the reason of the fallback if one
decided. It is the agent's own time on purpose: an exhibition's pace
(:class:`~backgammon_server.infrastructure.arena.PacedAgent`) runs outside it, so the
histogram answers "how long does this bot think" whatever the show's tempo, while
BG-73's ``bot.decided`` line keeps the time the session waited.

The fallbacks the agent reports on :mod:`backgammon_ai.fallbacks` are collected for the
decision and reported again to whoever watches outside, so the match session's own line
still says why a fallback played. :class:`TimedSeating` wraps every agent that a seating
builds.
"""

import time
from collections.abc import Callable
from typing import Final

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.fallbacks import report_fallback, watching_fallbacks
from backgammon_server.application.catalogue import BotSeating, SeatOptions
from backgammon_server.application.ids import UserId
from backgammon_server.application.metrics import Metrics

__all__ = ["TimedAgent", "TimedSeating"]

_CLOCK: Final = time.perf_counter


class TimedAgent:
    """An agent whose every decision is timed and reported to the metrics.

    :param agent: The agent that decides.
    :param bot_id: The bot it decides for, as the metrics label it.
    :param metrics: Takes each decision's time and fallback.
    :param clock: Reads the time in seconds; the performance counter unless a test
        passes a fake.
    """

    __slots__ = ("_agent", "_bot_id", "_clock", "_metrics")

    def __init__(
        self,
        agent: Agent,
        *,
        bot_id: str,
        metrics: Metrics,
        clock: Callable[[], float] = _CLOCK,
    ) -> None:
        """Keep the agent and where it reports."""
        self._agent = agent
        self._bot_id = bot_id
        self._metrics = metrics
        self._clock = clock

    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the agent's decision, reporting its time and its fallback.

        A decision that fails reports nothing: the error goes on to whoever asked.

        :param request: The decision the match awaits from this seat.
        """
        started = self._clock()
        with watching_fallbacks() as fallbacks:
            decision = await self._agent.decide(request)
        seconds = self._clock() - started
        for reason in fallbacks:
            report_fallback(reason)
        self._metrics.bot_decided(
            self._bot_id, seconds, fallback=fallbacks[0] if fallbacks else None
        )
        return decision


class TimedSeating:
    """A seating whose agents are all timed.

    :param seating: The seating that builds the agents.
    :param metrics: Takes each decision's time and fallback.
    """

    __slots__ = ("_metrics", "_seating")

    def __init__(self, seating: BotSeating, *, metrics: Metrics) -> None:
        """Keep the seating and where its agents report."""
        self._seating = seating
        self._metrics = metrics

    def bot_ids(self) -> tuple[UserId, ...]:
        """Return the bots the wrapped seating plays."""
        return self._seating.bot_ids()

    def agent(self, bot_id: UserId, options: SeatOptions) -> Agent | None:
        """Return the wrapped seating's agent for the seat, timed.

        :param bot_id: The bot.
        :param options: The seat's match and difficulty.
        :return: The timed agent; ``None`` for a bot without one.
        """
        agent = self._seating.agent(bot_id, options)
        if agent is None:
            return None
        return TimedAgent(agent, bot_id=str(bot_id), metrics=self._metrics)
