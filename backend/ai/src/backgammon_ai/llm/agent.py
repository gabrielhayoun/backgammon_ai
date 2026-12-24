"""``ClaudeAgent``: the Claude opponent, as a seat (BG-34, ADR-014).

The agent implements :class:`~backgammon_ai.agent.Agent` by asking Claude for each
play with a real choice, in one call through its injected
:class:`~backgammon_ai.llm.client.ClaudeClient`, and lets its fallback policy, the
heuristic bot in production, decide everything else:

- a forced decision is made at once, with no call;
- cube and resignation decisions are the fallback's, with no call: Claude is asked
  only for plays;
- while the agent is unavailable (no API key, or the kill switch on), its fallback
  plays, with no call;
- otherwise one call: Claude's play stands when its answer is complete, valid and
  names one of the plays; on a refusal, a ``max_tokens`` stop, any other incomplete
  or invalid answer, a number out of range, a timeout or any other failed call, the
  fallback plays instead.

Every call yields a :class:`ClaudeCall`, given to the ``on_call`` callback: the model
that answered, the effort, the tokens, and Claude's play and comment or the reason it
did not stand. The logs name the reason of every fallback, never the prompt, the
answer or the key.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Final, override

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Action,
    Decision,
    DecisionKind,
    DecisionRequest,
    forced_decision,
)
from backgammon_ai.llm.client import (
    ClaudeClient,
    ClaudeReply,
    ClaudeRequest,
    TokenUsage,
)
from backgammon_ai.llm.errors import (
    ClaudeCallError,
    ClaudeTimeoutError,
    InvalidReplyError,
)
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message, reply_schema
from backgammon_ai.llm.reply import read_choice
from backgammon_ai.llm.settings import ClaudeSettings, Effort
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import PlayId

__all__ = ["Availability", "ClaudeAgent", "ClaudeCall", "FallbackReason"]

_LOGGER: Final = logging.getLogger(__name__)

_COMPLETE: Final = "end_turn"
_REFUSAL: Final = "refusal"
_MAX_TOKENS: Final = "max_tokens"
"""The stop reasons the agent tells apart: a complete answer, a refusal, the cap."""


class Availability(Enum):
    """Whether the Claude opponent can play, and if not, why.

    The product hides the bot unless it is :attr:`AVAILABLE`.
    """

    AVAILABLE = "available"
    """A client is configured and the kill switch is off."""

    NO_API_KEY = "no_api_key"
    """No client: ``BG_ANTHROPIC_API_KEY`` is not set."""

    SWITCHED_OFF = "switched_off"
    """The operator's kill switch is on, whatever the key."""


class FallbackReason(Enum):
    """Why Claude's play did not stand, so the fallback played instead."""

    REFUSAL = "refusal"
    """The call was declined, after the server-side fallback too."""

    MAX_TOKENS = "max_tokens"
    """The answer reached the output cap before it was complete."""

    INVALID_REPLY = "invalid_reply"
    """The answer stopped for another reason, or is not the JSON object asked for."""

    OUT_OF_RANGE = "out_of_range"
    """The answer's number names none of the plays."""

    TIMEOUT = "timeout"
    """The call timed out, after its retry."""

    API_ERROR = "api_error"
    """The call failed in any other way, after its retry."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeCall:
    """One call to Claude, as the caller sees it: what it cost, and what came of it.

    A call either stands, with a play and a comment, or falls back, with a reason;
    the agent builds it, so it is always one or the other.

    :param model: The model that answered, or the one asked when nothing came back.
    :param effort: The effort the call was made at.
    :param usage: The tokens of every attempt; ``None`` when nothing came back.
    :param play_id: Claude's play, when it stands.
    :param comment: Claude's one-line comment on its play, when it stands.
    :param fallback: Why the fallback played, when Claude's play did not stand.
    """

    model: str
    effort: Effort
    usage: TokenUsage | None
    play_id: PlayId | None = None
    comment: str | None = None
    fallback: FallbackReason | None = None


class ClaudeAgent(Agent):
    """An agent that asks Claude for each play, and lets its fallback decide the rest.

    It never stalls a match and never answers with an illegal decision: every path
    that does not end in Claude's valid play ends in the fallback's decision, decided
    in-process. The fallback must therefore be quick: the heuristic bot in
    production. Cancelling a call to :meth:`decide` cancels the call; nothing falls
    back.

    The agent never reads the environment: whoever builds it reads the key and the
    settings (:mod:`backgammon_ai.llm.environment`).

    :param client: The client that makes the calls; ``None`` when no API key is
        configured, which makes the agent unavailable.
    :param settings: The model, the difficulty, the kill switch and the output cap.
        They are read at every decision.
    :param fallback: The policy that decides whenever Claude does not: cube and
        resignation decisions, and every play Claude cannot make.
    :param on_call: Called with each call's :class:`ClaudeCall`; nothing is recorded
        when it is ``None``.
    """

    __slots__ = ("client", "fallback", "on_call", "settings")

    def __init__(
        self,
        client: ClaudeClient | None,
        *,
        settings: ClaudeSettings,
        fallback: Policy,
        on_call: Callable[[ClaudeCall], None] | None = None,
    ) -> None:
        """Keep the client, the settings, the fallback and the callback."""
        self.client = client
        self.settings = settings
        self.fallback = fallback
        self.on_call = on_call

    @property
    def availability(self) -> Availability:
        """Whether the agent can play now: the kill switch first, then the key."""
        if self.settings.kill_switch:
            return Availability.SWITCHED_OFF
        if self.client is None:
            return Availability.NO_API_KEY
        return Availability.AVAILABLE

    @property
    def available(self) -> bool:
        """Whether the agent can play now, so the product may offer it."""
        return self.availability is Availability.AVAILABLE

    @override
    async def decide(self, request: DecisionRequest) -> Decision:
        """Return Claude's play, or the fallback's decision when Claude does not play.

        :param request: The decision the match awaits from this seat.
        :return: A decision ``request`` allows.
        """
        forced = forced_decision(request)
        if forced is not None:
            return forced
        if request.kind is not DecisionKind.PLAY:
            return policy_decision(self.fallback, request)
        client = self.client
        availability = self.availability
        if client is None or availability is not Availability.AVAILABLE:
            _LOGGER.warning(
                "the Claude agent is unavailable (%s); %s plays instead",
                availability.value,
                type(self.fallback).__name__,
            )
            return policy_decision(self.fallback, request)
        settings = self.settings
        call = ClaudeRequest(
            model=settings.model,
            effort=settings.effort,
            max_tokens=settings.max_tokens,
            instructions=SYSTEM_PROMPT,
            message=decision_message(request),
            schema=reply_schema(),
        )
        try:
            answer = await client.ask(call)
        except ClaudeTimeoutError as error:
            reason, detail = FallbackReason.TIMEOUT, str(error)
        except ClaudeCallError as error:
            reason, detail = FallbackReason.API_ERROR, str(error)
        else:
            return self._answered(request, call, answer)
        return self._fall_back(request, call, reason, detail)

    def _answered(
        self, request: DecisionRequest, call: ClaudeRequest, answer: ClaudeReply
    ) -> Decision:
        """Return Claude's play if its answer stands, else the fallback's decision."""
        if answer.stop_reason == _REFUSAL:
            reason = FallbackReason.REFUSAL
            detail = f"category {answer.refusal_category or 'none given'}"
        elif answer.stop_reason == _MAX_TOKENS:
            reason = FallbackReason.MAX_TOKENS
            detail = f"the cap of {call.max_tokens} tokens was reached"
        elif answer.stop_reason != _COMPLETE:
            reason = FallbackReason.INVALID_REPLY
            detail = f"the answer stopped on {answer.stop_reason!r}"
        else:
            try:
                choice = read_choice(answer.text)
            except InvalidReplyError as error:
                reason, detail = FallbackReason.INVALID_REPLY, str(error)
            else:
                decision = _play(choice.play_id, request)
                if decision is not None:
                    return self._stands(request, call, answer, decision, choice.comment)
                count = len(request.plays)
                reason = FallbackReason.OUT_OF_RANGE
                detail = (
                    f"play {choice.play_id} names none of the {count} plays, numbered "
                    f"0 to {count - 1}"
                )
        return self._fall_back(request, call, reason, detail, answer=answer)

    def _stands(
        self,
        request: DecisionRequest,
        call: ClaudeRequest,
        answer: ClaudeReply,
        decision: Decision,
        comment: str,
    ) -> Decision:
        """Log and record Claude's play, then return it."""
        usage = answer.usage
        _LOGGER.info(
            "%s chose play %s of %d at effort %s; tokens: %d input, %d cache-write, "
            "%d cache-read, %d output",
            answer.model,
            decision.play_id,
            len(request.plays),
            call.effort,
            usage.input_tokens,
            usage.cache_creation_input_tokens,
            usage.cache_read_input_tokens,
            usage.output_tokens,
        )
        self._record(
            ClaudeCall(
                model=answer.model,
                effort=call.effort,
                usage=usage,
                play_id=decision.play_id,
                comment=comment,
            )
        )
        return decision

    def _fall_back(
        self,
        request: DecisionRequest,
        call: ClaudeRequest,
        reason: FallbackReason,
        detail: str,
        *,
        answer: ClaudeReply | None = None,
    ) -> Decision:
        """Log why Claude's play does not stand, record the call, then fall back.

        Without an answer, nothing came back: the record names the model asked, and
        holds no usage.
        """
        model = call.model if answer is None else answer.model
        usage = None if answer is None else answer.usage
        _LOGGER.warning(
            "%s did not choose the play (%s: %s); %s plays instead",
            model,
            reason.value,
            detail,
            type(self.fallback).__name__,
        )
        self._record(
            ClaudeCall(model=model, effort=call.effort, usage=usage, fallback=reason)
        )
        return policy_decision(self.fallback, request)

    def _record(self, call: ClaudeCall) -> None:
        """Give the call to the callback, if there is one."""
        if self.on_call is not None:
            self.on_call(call)


def _play(play_id: int, request: DecisionRequest) -> Decision | None:
    """Return the play ``play_id`` names among the request's plays, or ``None``."""
    if play_id < 0:
        return None
    decision = Decision(action=Action.PLAY, play_id=PlayId(play_id))
    return decision if request.allows(decision) else None
