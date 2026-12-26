"""The seats that say something about their plays: the network bots' analysis (BG-66).

A network bot (TD 0-ply, 1-ply, 2-ply) comments with its own numbers, never in prose:
after each play, :class:`AnalysingSeat` asks BG-64's analyser what the position the play
leaves is worth to the bot's side and says it in a fixed template, ``TD 2-ply: wins 61%,
gammon 18%``, as the ``analysis`` :class:`~backgammon_ai.decisions.Comment` of the
decision. The other built-in bots have no numbers of their own and stay silent (PRD
OQ-09); Claude's comment is the model's own, and its notice is said by the seats of
:mod:`~backgammon_server.infrastructure.llm`.

The seat plays the chosen play on the request's state with the engine's decider, as the
use case will, so no rule is written twice. It never fails or delays a decision beyond
one evaluation: a network that is missing, or raises, leaves the decision as it was.

:func:`with_analysis` wraps the seat of every catalogue entry marked ``analysed``, so
the guests' seating and the arena's both say it.
"""

import logging
from dataclasses import replace
from typing import Final, override

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Comment, Decision, DecisionKind, DecisionRequest
from backgammon_ai.pool import PolicyPool
from backgammon_engine import MatchDecider, MatchState, SubmitPlay
from backgammon_server.application.analysis import analyse_state
from backgammon_server.application.catalogue import SeatOptions
from backgammon_server.application.commentary import analysis_line
from backgammon_server.application.logs import event
from backgammon_server.application.ports import PositionAnalyser
from backgammon_server.infrastructure.catalogue import (
    BotTuning,
    CatalogueEntry,
    SeatFactory,
)

__all__ = ["AnalysingSeat", "with_analysis"]

_LOGGER: Final = logging.getLogger(__name__)

_DECIDER: Final = MatchDecider()
"""The engine's decider; it holds no state, so one serves every seat."""


class AnalysingSeat(Agent):
    """A seat that says the network's chances after each play its agent makes.

    :param agent: The agent that decides; its decisions are the seat's.
    :param analyser: The port to the network.
    :param name: The bot's name, which the template carries.
    """

    __slots__ = ("_agent", "_analyser", "_name")

    def __init__(self, agent: Agent, *, analyser: PositionAnalyser, name: str) -> None:
        """Keep the agent, the analyser and the name."""
        self._agent = agent
        self._analyser = analyser
        self._name = name

    @property
    def agent(self) -> Agent:
        """The agent that decides, which the seat wraps."""
        return self._agent

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the agent's decision; a play comes with the analysis of its position.

        :param request: The decision the match awaits from this seat.
        :return: The agent's decision, with an ``analysis`` comment when it plays and
            the network values the position the play leaves: not when the play ends the
            game, when the network cannot answer, or when the agent already commented.
        """
        decision = await self._agent.decide(request)
        if (
            request.kind is not DecisionKind.PLAY
            or decision.play_id is None
            or decision.comment is not None
        ):
            return decision
        try:
            analysis = await analyse_state(self._analyser, _after(request, decision))
        except Exception:  # a comment must never cost the seat its decision
            _LOGGER.exception(
                "%s: the position after its play cannot be analysed; it says nothing",
                self._name,
                extra=event("commentary.failed"),
            )
            return decision
        if analysis is None:
            return decision
        line = analysis_line(self._name, analysis.of(request.side))
        return replace(decision, comment=Comment(kind="analysis", text=line))


def _after(request: DecisionRequest, decision: Decision) -> MatchState:
    """Return the match after the play the decision makes.

    :raises UnknownPlayError: If the decision names no play of the request.
    """
    assert decision.play_id is not None  # noqa: S101 (the caller checked)
    events = _DECIDER.decide(
        request.state, SubmitPlay(side=request.side, play_id=decision.play_id)
    )
    return _DECIDER.fold(events, request.state)


def with_analysis(
    entries: tuple[CatalogueEntry, ...], analyser: PositionAnalyser
) -> tuple[CatalogueEntry, ...]:
    """Return the entries, with the seat of each ``analysis`` one saying its numbers.

    :param entries: The catalogue's entries.
    :param analyser: The port to the network.
    :return: The same entries; the network bots' seats are wrapped in an
        :class:`AnalysingSeat`.
    """
    return tuple(
        replace(entry, seat=_analysing(entry, analyser))
        if entry.commentary == "analysis"
        else entry
        for entry in entries
    )


def _analysing(entry: CatalogueEntry, analyser: PositionAnalyser) -> SeatFactory:
    """Return the seat factory of ``entry``, wrapped to say its numbers."""

    def seat(pool: PolicyPool, tuning: BotTuning, options: SeatOptions) -> Agent:
        """Build the entry's agent, and wrap it."""
        return AnalysingSeat(
            entry.seat(pool, tuning, options),
            analyser=analyser,
            name=entry.display_name,
        )

    return seat
