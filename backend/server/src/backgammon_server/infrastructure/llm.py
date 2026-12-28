"""The seats of the bots whose plays are paid calls: guarded, timed, recorded (BG-65).

A metered bot decides by calling a paid model's API: the three Claude bots, one per
model (:data:`CLAUDE_MODELS`, BG-65), and the two ChatGPT bots (:data:`OPENAI_MODELS`,
BG-84). Nothing here names a provider's SDK: the composition root builds the agent that
calls the model, and this module seats it, the same way for every provider.

- :class:`MeteredSeat` builds the agent of each decision with a gate, which the agent
  calls just before it calls its model (BG-82's ``before_call``), and nowhere else. The
  seat first refreshes the operator's guard
  (:class:`~backgammon_server.application.llm_guards.LlmGuard`); then the gate lets the
  call start, holding its bound against the day's budget, or stops it: while the kill
  switch is on, or the call would take the day past the budget, the heuristic bot plays,
  and the seat tells its notice sink once. A call that starts runs within the seat's
  deadline: past it, the call is dropped, the heuristic bot plays, and the call is
  recorded at its bound, since a dropped request may still be billed. A call cancelled
  in flight, as at a shutdown, is recorded the same way.
- :class:`StandbySeat` stands in for a metered bot that this server cannot call (no
  key, or no ``llm`` extra): its stored matches go on, with the heuristic bot's moves
  and one notice.

Each seat says its notice with the decision it returns when it tells its sink, as a
``notice`` :class:`~backgammon_ai.decisions.Comment` (BG-66): the match session stores
it beside the event of that decision, once, and the clients show it. The sink still
logs it.

Neither seat ever raises out of ``decide`` but for its cancellation: a guard or an
agent that fails ends in the heuristic bot's decision, so a seat never stalls its
match.
"""

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final, override

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Comment, Decision, DecisionRequest
from backgammon_ai.fallbacks import report_fallback
from backgammon_ai.policies import HeuristicPolicy
from backgammon_ai.policy import Policy, policy_decision
from backgammon_server.application.ids import MatchId, UserId
from backgammon_server.application.llm_guards import (
    FallbackNotice,
    GuardRefusal,
    LlmGuard,
    NoticeReason,
    NoticeSink,
    Reservation,
    UsageRecorder,
)
from backgammon_server.application.llm_usage import CallOutcome, LlmUsage
from backgammon_server.application.logs import event
from backgammon_server.application.ports import Clock

__all__ = [
    "ANTHROPIC",
    "CLAUDE_MODELS",
    "OPENAI",
    "OPENAI_MODELS",
    "PAID_MODELS",
    "AgentFor",
    "LlmModel",
    "MeteredSeat",
    "StandbySeat",
    "notice_text",
]

_LOGGER: Final = logging.getLogger(__name__)

ANTHROPIC: Final = "anthropic"
"""The provider of the Claude models, as the usage records name it."""

OPENAI: Final = "openai"
"""The provider of the ChatGPT models, as the usage records name it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmModel:
    """A paid model the server can seat, as one bot of the catalogue.

    :param bot_id: The bot's user id.
    :param display_name: The name players see.
    :param summary: One line about how it plays.
    :param provider: Who serves the model, as the usage records name it.
    :param model: The model id asked.
    """

    bot_id: UserId
    display_name: str
    summary: str
    provider: str
    model: str


CLAUDE_MODELS: Final[tuple[LlmModel, ...]] = (
    LlmModel(
        bot_id=UserId("bot-claude-haiku-5-5"),
        display_name="Claude Haiku 5.5",
        summary=(
            "Anthropic's fastest Claude chooses each play and says why in one line. "
            "Its cube decisions are the heuristic bot's."
        ),
        provider=ANTHROPIC,
        model="claude-haiku-5-5",
    ),
    LlmModel(
        bot_id=UserId("bot-claude-sonnet-5-5"),
        display_name="Claude Sonnet 5.5",
        summary=(
            "Claude Sonnet chooses each play and says why in one line. Its cube "
            "decisions are the heuristic bot's."
        ),
        provider=ANTHROPIC,
        model="claude-sonnet-5-5",
    ),
    LlmModel(
        bot_id=UserId("bot-claude-opus-5-5"),
        display_name="Claude Opus 5.5",
        summary=(
            "Anthropic's strongest Claude here chooses each play and says why in one "
            "line; it takes the longest. Its cube decisions are the heuristic bot's."
        ),
        provider=ANTHROPIC,
        model="claude-opus-5-5",
    ),
)
"""The Claude bots, one per model, presumably weakest first (spec BG-65, Q001)."""

OPENAI_MODELS: Final[tuple[LlmModel, ...]] = (
    LlmModel(
        bot_id=UserId("bot-gpt-6-luna"),
        display_name="GPT-6 Luna",
        summary=(
            "OpenAI's small GPT chooses each play and says why in one line. Its cube "
            "decisions are the heuristic bot's."
        ),
        provider=OPENAI,
        model="gpt-6-luna",
    ),
    LlmModel(
        bot_id=UserId("bot-gpt-6-3-astra"),
        display_name="GPT-6.3 Astra",
        summary=(
            "OpenAI's flagship GPT here chooses each play and says why in one line; it "
            "takes the longest. Its cube decisions are the heuristic bot's."
        ),
        provider=OPENAI,
        model="gpt-6.3-astra",
    ),
)
"""The ChatGPT bots, one for each OpenAI model of the price table, weakest first (spec
BG-84, Q001). Their ids are ``bot-`` and the arena's name for the model."""

PAID_MODELS: Final[tuple[LlmModel, ...]] = (*CLAUDE_MODELS, *OPENAI_MODELS)
"""Every paid bot, in the order the catalogue lists them: Claude's, then ChatGPT's."""


_NOTICES: Final[Mapping[NoticeReason, str]] = MappingProxyType(
    {
        "switched_off": (
            "{name} is switched off by the operator: the heuristic bot plays for now."
        ),
        "budget_spent": (
            "{name} is resting: the day's budget is spent. "
            "The heuristic bot plays until it recovers."
        ),
        "not_configured": (
            "{name} cannot be called on this server: the heuristic bot plays."
        ),
    }
)
"""The line each reason says, with the bot's name to fill in: at most 200 characters."""


def notice_text(name: str, reason: NoticeReason) -> str:
    """Say in a line why the seat of ``name`` falls back, and who plays now (BG-66).

    :param name: The bot's name, as players see it.
    :param reason: Why the seat falls back.
    """
    return _NOTICES[reason].format(name=name)


type AgentFor = Callable[[Callable[[], None]], Agent]
"""Builds the agent of one decision, given the gate it calls just before its call."""


class _Refused(Exception):  # noqa: N818 (a signal through the agent, never shown)
    """The guard refused a call: raised by the gate, through the agent, to the seat.

    :param reason: Why.
    """

    def __init__(self, reason: GuardRefusal) -> None:
        """Keep the reason."""
        super().__init__(reason)
        self.reason: GuardRefusal = reason


class MeteredSeat(Agent):
    """The seat of a bot whose plays are paid calls: guarded, timed and recorded.

    :param agent_for: Builds the agent of each decision, with the gate it must call
        just before it calls its model; the agent records each call it makes.
    :param bot_id: The seat's bot.
    :param match_id: The seat's match, which its notices and records name.
    :param provider: Who serves the model.
    :param model: The model asked.
    :param effort: The effort its calls take, if the model takes one.
    :param bound_usd: The most one call can cost, held against the budget while it runs.
    :param guard: The operator's kill switch and daily budget.
    :param recorder: Records the calls the seat drops.
    :param deadline: Seconds a call may take before the seat drops it.
    :param notices: Takes the seat's notice when it falls back for the switch or the
        budget.
    :param clock: Tells when a dropped call ended.
    :param fallback: The policy that plays when the model is not called, or too slow.
    :param name: The bot's name in the seat's notice; "Claude" unless given.
    :raises ValueError: If the deadline is not a positive number of seconds.
    """

    __slots__ = (
        "_agent_for",
        "_bot_id",
        "_bound",
        "_clock",
        "_deadline",
        "_effort",
        "_fallback",
        "_guard",
        "_match_id",
        "_model",
        "_name",
        "_noticed",
        "_notices",
        "_provider",
        "_recorder",
    )

    def __init__(  # noqa: PLR0913 (one seat's parts, all keyword-only but the agent's)
        self,
        agent_for: AgentFor,
        *,
        bot_id: UserId,
        match_id: MatchId | None,
        provider: str,
        model: str,
        effort: str | None,
        bound_usd: float,
        guard: LlmGuard,
        recorder: UsageRecorder,
        deadline: float,
        notices: NoticeSink,
        clock: Clock,
        fallback: Policy | None = None,
        name: str = "Claude",
    ) -> None:
        """Keep the seat's parts; no notice given yet."""
        if not deadline > 0:
            msg = f"a seat's deadline is a positive number of seconds, not {deadline}"
            raise ValueError(msg)
        self._agent_for = agent_for
        self._bot_id = bot_id
        self._match_id = match_id
        self._provider = provider
        self._model = model
        self._effort = effort
        self._bound = bound_usd
        self._guard = guard
        self._recorder = recorder
        self._deadline = deadline
        self._notices = notices
        self._clock = clock
        self._fallback = HeuristicPolicy() if fallback is None else fallback
        self._name = name
        self._noticed = False

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the agent's decision, or the fallback's when the model may not play.

        The first fallback for the switch or the budget carries the seat's notice as its
        comment; the agent's own decision carries Claude's.

        :param request: The decision the match awaits from this seat.
        :return: A decision ``request`` allows.
        """
        notice: Comment | None = None
        try:
            await self._guard.refresh()
        except Exception:  # a guard that fails must not stall the match
            _LOGGER.exception(
                "match %s: the guard of %s cannot be read",
                self._match_id,
                self._model,
                extra=event(
                    "llm.guard_failed", provider=self._provider, model=self._model
                ),
            )
        permits: list[Reservation] = []

        def gate() -> None:
            """Let the call start, holding its bound, or stop it."""
            permit = self._guard.permit(self._bound)
            if not isinstance(permit, Reservation):
                raise _Refused(permit)
            permits.append(permit)
            self._noticed = False

        try:
            async with asyncio.timeout(self._deadline):
                return await self._agent_for(gate).decide(request)
        except _Refused as refused:
            report_fallback(refused.reason)
            notice = self._notice(refused.reason)
        except TimeoutError:
            _LOGGER.warning(
                "match %s: %s did not answer within %s s; the heuristic bot plays",
                self._match_id,
                self._model,
                self._deadline,
                extra=event(
                    "llm.timeout",
                    provider=self._provider,
                    model=self._model,
                    duration_ms=self._deadline * 1000,
                ),
            )
            report_fallback("deadline")
            self._record_dropped(permits, "deadline")
        except asyncio.CancelledError:
            self._record_dropped(permits, "cancelled")
            raise
        except Exception:  # an agent that fails must not stall the match
            _LOGGER.exception(
                "match %s: the agent of %s failed; the heuristic bot plays",
                self._match_id,
                self._model,
                extra=event(
                    "llm.agent_failed", provider=self._provider, model=self._model
                ),
            )
            report_fallback("agent_failed")
        finally:
            for permit in permits:
                self._guard.release(permit)
        decision = policy_decision(self._fallback, request)
        return decision if notice is None else replace(decision, comment=notice)

    def _record_dropped(self, permits: list[Reservation], outcome: CallOutcome) -> None:
        """Record a call the seat dropped, at its bound, if the call had started."""
        if not permits:
            return
        self._recorder.record(
            LlmUsage(
                recorded_at=self._clock.now(),
                provider=self._provider,
                model=self._model,
                cost_usd=self._bound,
                outcome=outcome,
                match_id=self._match_id,
                effort=self._effort,
            )
        )

    def _notice(self, reason: NoticeReason) -> Comment | None:
        """Tell the sink once that the seat falls back, until the model plays again.

        :return: The notice to say with the decision; ``None`` when it was given
            already.
        """
        if self._noticed:
            return None
        self._noticed = True
        self._notices(
            FallbackNotice(match_id=self._match_id, bot_id=self._bot_id, reason=reason)
        )
        return Comment(kind="notice", text=notice_text(self._name, reason))


class StandbySeat(Agent):
    """The seat of a metered bot that this server cannot call: the heuristic bot plays.

    It tells its notice sink once, at its first decision.

    :param bot_id: The seat's bot.
    :param match_id: The seat's match.
    :param notices: Takes the seat's notice.
    :param fallback: The policy that plays every decision.
    :param name: The bot's name in the seat's notice; "Claude" unless given.
    """

    __slots__ = ("_bot_id", "_fallback", "_match_id", "_name", "_noticed", "_notices")

    def __init__(
        self,
        *,
        bot_id: UserId,
        match_id: MatchId | None,
        notices: NoticeSink,
        fallback: Policy | None = None,
        name: str = "Claude",
    ) -> None:
        """Keep the seat's parts; no notice given yet."""
        self._bot_id = bot_id
        self._match_id = match_id
        self._notices = notices
        self._fallback = HeuristicPolicy() if fallback is None else fallback
        self._name = name
        self._noticed = False

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return the fallback's decision, with the notice the first time.

        :param request: The decision the match awaits from this seat.
        """
        report_fallback("not_configured")
        decision = policy_decision(self._fallback, request)
        if self._noticed:
            return decision
        self._noticed = True
        self._notices(
            FallbackNotice(
                match_id=self._match_id, bot_id=self._bot_id, reason="not_configured"
            )
        )
        notice = Comment(kind="notice", text=notice_text(self._name, "not_configured"))
        return replace(decision, comment=notice)
