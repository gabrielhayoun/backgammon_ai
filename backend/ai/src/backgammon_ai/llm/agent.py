"""``LlmAgent``: an LLM opponent, as a seat (BG-34, BG-82, ADR-014).

The agent implements :class:`~backgammon_ai.agent.Agent` by asking a model for each
play with a real choice, in one call through its injected
:class:`~backgammon_ai.llm.client.LlmClient`, and lets its fallback policy, the
heuristic bot in production, decide everything else. It serves both providers:
:class:`ClaudeAgent` and :class:`OpenAIAgent` only name theirs, for the logs, and
the prompt, the answer check and the fallbacks are the same for both:

- a forced decision is made at once, with no call;
- cube and resignation decisions are the fallback's, with no call: Claude is asked
  only for plays;
- while the agent is unavailable (no API key, or the kill switch on), its fallback
  plays, with no call;
- otherwise one call: Claude's play stands when its answer is complete, valid and
  names one of the plays; on a refusal, a ``max_tokens`` stop, any other incomplete
  or invalid answer, a number out of range, a timeout or any other failed call, the
  fallback plays instead.

Every call yields a :class:`LlmCall`, given to the ``on_call`` callback: the model
that answered, the effort, the tokens, the latency, the cost, and the model's play and
comment or the reason it did not stand. The comment also rides on the decision the agent
returns (:class:`~backgammon_ai.decisions.Comment`, BG-66), so the seat's owner can show
it; the fallback's decisions carry none. A ``before_call`` gate runs before every call
and may stop it by raising: the arena's spend guard (BG-82). The logs name the reason
of every fallback, never the prompt, the answer or the key.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import ClassVar, Final, override

from backgammon_ai.advice import Advisor, ExampleSource, RankedPlay
from backgammon_ai.agent import Agent
from backgammon_ai.decisions import (
    Action,
    Comment,
    Decision,
    DecisionKind,
    DecisionRequest,
    forced_decision,
)
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.fallbacks import report_fallback
from backgammon_ai.llm.client import (
    LlmClient,
    LlmReply,
    LlmRequest,
    TokenUsage,
)
from backgammon_ai.llm.errors import (
    InvalidReplyError,
    LlmCallError,
    LlmTimeoutError,
)
from backgammon_ai.llm.pricing import UnknownPriceError, call_cost
from backgammon_ai.llm.prompt import (
    advice_text,
    decision_message,
    examples_text,
    reply_schema,
    system_prompt,
)
from backgammon_ai.llm.reply import read_choice
from backgammon_ai.llm.settings import Effort, LlmSettings
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.llm.strategy.corpus import (
    CorpusError,
    load_external_corpus,
)
from backgammon_ai.llm.strategy.retriever import Retriever, notes_for
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import PlayId

__all__ = [
    "Availability",
    "ClaudeAgent",
    "FallbackReason",
    "LlmAgent",
    "LlmCall",
    "OpenAIAgent",
]

_LOGGER: Final = logging.getLogger(__name__)

_COMPLETE: Final = "end_turn"
_REFUSAL: Final = "refusal"
_MAX_TOKENS: Final = "max_tokens"

_ADVISED: Final = frozenset({"advice", "explain"})
"""The strategies that rank each decision's plays with the advisor (BG-91)."""
"""The stop reasons the agent tells apart: a complete answer, a refusal, the cap."""


class Availability(Enum):
    """Whether an LLM opponent can play, and if not, why.

    The product hides the bot unless it is :attr:`AVAILABLE`.
    """

    AVAILABLE = "available"
    """A client is configured and the kill switch is off."""

    NO_API_KEY = "no_api_key"
    """No client: the provider's API key (``BG_ANTHROPIC_API_KEY`` or
    ``BG_OPENAI_API_KEY``) is not set."""

    SWITCHED_OFF = "switched_off"
    """The operator's kill switch is on, whatever the key."""


class FallbackReason(Enum):
    """Why Claude's play did not stand, so the fallback played instead."""

    REFUSAL = "refusal"
    """The call was declined, after the server-side fallback too (Claude), or the
    answer is a refusal or was stopped by the content filter (ChatGPT)."""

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
class LlmCall:
    """One call to a model, as the caller sees it: what it cost, and what came of it.

    A call either stands, with a play and a comment, or falls back, with a reason;
    the agent builds it, so it is always one or the other.

    :param model: The model that answered, or the one asked when nothing came back.
    :param effort: The effort the call was made at.
    :param usage: The tokens of every attempt; ``None`` when nothing came back.
    :param play_id: The model's play, when it stands.
    :param comment: The model's one-line comment on its play, when it stands.
    :param fallback: Why the fallback played, when the model's play did not stand.
    :param latency: Seconds the client took to answer or fail, retries included.
    :param cost_usd: What the tokens cost in US dollars, from the price table; ``None``
        when nothing came back, or when neither the model asked nor the one that
        answered has a price.
    :param asked: The model asked, when it differs from ``model``.
    """

    model: str
    effort: Effort
    usage: TokenUsage | None
    play_id: PlayId | None = None
    comment: str | None = None
    fallback: FallbackReason | None = None
    latency: float | None = None
    cost_usd: float | None = None
    asked: str | None = None


class LlmAgent(Agent):
    """An agent that asks a model for each play, and lets its fallback decide the rest.

    It never stalls a match and never answers with an illegal decision: every path
    that does not end in the model's valid play ends in the fallback's decision,
    decided in-process. The fallback must therefore be quick: the heuristic bot in
    production. Cancelling a call to :meth:`decide` cancels the call; nothing falls
    back.

    The agent never reads the environment: whoever builds it reads the key and the
    settings (:mod:`backgammon_ai.llm.environment`).

    :param client: The client that makes the calls; ``None`` when no API key is
        configured, which makes the agent unavailable.
    :param settings: The model, the difficulty, the kill switch and the output cap.
        They are read at every decision.
    :param fallback: The policy that decides whenever the model does not: cube and
        resignation decisions, and every play the model cannot make.
    :param on_call: Called with each call's :class:`LlmCall`; nothing is recorded
        when it is ``None``.
    :param before_call: Called before every call, which it stops by raising: the
        exception is not caught, so it ends the decision and the game. Nothing is
        called when it is ``None``.
    :param clock: Reads the time in seconds, for the calls' latency; the monotonic
        performance counter by default.
    :param strategy: What strategy knowledge the prompt holds (BG-86): ``none`` (the
        default) nothing, ``rag`` the notes that fit each position, in the decision's
        message, ``primer`` the whole corpus, in the system prompt.
    :param strategy_corpus: A folder of ``NN-topic.md`` sections that ``rag`` looks in
        instead of the packaged notes (BG-90), such as a book the owner keeps on their
        own machine; the prompt's wording is the same. Only ``rag`` takes one.
    :param advisor: Ranks each decision's plays by an engine's equity, for the
        ``advice`` and ``explain`` strategies (BG-91): ``advice`` shows the model the
        engine's top plays and lets it choose; ``explain`` plays the engine's first
        play, whatever the model answers or if it does not, and keeps the model's
        comment, which explains the play.
    :param examples: Finds solved positions like each decision's, for the
        ``examples`` strategy (BG-91).
    :raises InvalidConfigurationError: If ``strategy_corpus`` is given with another
        strategy, or is not a corpus folder; or if ``advice`` or ``explain`` has no
        advisor, or ``examples`` no source of examples.
    """

    provider: ClassVar[str] = "LLM"
    """What the logs call the provider: ``Claude`` or ``ChatGPT``."""

    __slots__ = (
        "advisor",
        "before_call",
        "client",
        "clock",
        "examples",
        "fallback",
        "on_call",
        "retriever",
        "settings",
        "strategy",
        "strategy_corpus",
    )

    def __init__(  # noqa: PLR0913 (an agent's parts, all keyword-only)
        self,
        client: LlmClient | None,
        *,
        settings: LlmSettings,
        fallback: Policy,
        on_call: Callable[[LlmCall], None] | None = None,
        before_call: Callable[[], None] | None = None,
        clock: Callable[[], float] = time.perf_counter,
        strategy: Strategy = "none",
        strategy_corpus: Path | None = None,
        advisor: Advisor | None = None,
        examples: ExampleSource | None = None,
    ) -> None:
        """Keep the client, the settings, the fallback, the callbacks, the strategy."""
        if strategy in _ADVISED and advisor is None:
            msg = f"the {strategy} strategy needs an advisor"
            raise InvalidConfigurationError(msg)
        if strategy == "examples" and examples is None:
            msg = "the examples strategy needs a source of examples"
            raise InvalidConfigurationError(msg)
        self.advisor = advisor
        self.examples = examples
        self.client = client
        self.settings = settings
        self.fallback = fallback
        self.on_call = on_call
        self.before_call = before_call
        self.clock = clock
        self.strategy = strategy
        self.strategy_corpus = strategy_corpus
        self.retriever: Retriever | None = None
        if strategy_corpus is not None:
            if strategy != "rag":
                msg = "a strategy corpus goes with the rag strategy, not " + strategy
                raise InvalidConfigurationError(msg)
            try:
                self.retriever = Retriever(
                    load_external_corpus(strategy_corpus).sections
                )
            except CorpusError as error:
                raise InvalidConfigurationError(str(error)) from error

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
                "the %s agent is unavailable (%s); %s plays instead",
                self.provider,
                availability.value,
                type(self.fallback).__name__,
            )
            report_fallback(availability.value)
            return policy_decision(self.fallback, request)
        settings = self.settings
        ranking = (
            None
            if self.advisor is None or self.strategy not in _ADVISED
            else self.advisor.rank(request)
        )
        call = LlmRequest(
            model=settings.model,
            effort=settings.effort,
            max_tokens=settings.max_tokens,
            instructions=system_prompt(self.strategy),
            message=decision_message(request, self._aid(request, ranking)),
            schema=reply_schema(),
        )
        if self.before_call is not None:
            self.before_call()
        started = self.clock()
        try:
            answer = await client.ask(call)
        except LlmTimeoutError as error:
            reason, detail = FallbackReason.TIMEOUT, str(error)
        except LlmCallError as error:
            reason, detail = FallbackReason.API_ERROR, str(error)
        else:
            decision = self._answered(request, call, answer, self.clock() - started)
            return self._engine_play(decision, ranking)
        decision = self._fall_back(
            request, call, reason, detail, latency=self.clock() - started
        )
        return self._engine_play(decision, ranking)

    def _aid(
        self, request: DecisionRequest, ranking: Sequence[RankedPlay] | None
    ) -> str:
        """Return what the strategy adds to the decision's message, if anything."""
        if self.strategy == "rag":
            return notes_for(request, retriever=self.retriever)
        if ranking is not None and self.advisor is not None:
            return advice_text(request, ranking, self.advisor.label)
        if self.strategy == "examples" and self.examples is not None:
            return examples_text(self.examples.similar(request))
        return ""

    def _engine_play(
        self, decision: Decision, ranking: Sequence[RankedPlay] | None
    ) -> Decision:
        """Play the engine's first play under ``explain``, keeping any comment."""
        if self.strategy != "explain" or not ranking:
            return decision
        return replace(decision, play_id=PlayId(ranking[0].play_id))

    def _answered(
        self,
        request: DecisionRequest,
        call: LlmRequest,
        answer: LlmReply,
        latency: float,
    ) -> Decision:
        """Return the model's play if its answer stands, else the fallback's."""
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
                    return self._stands(
                        request, call, answer, decision, choice.comment, latency
                    )
                count = len(request.plays)
                reason = FallbackReason.OUT_OF_RANGE
                detail = (
                    f"play {choice.play_id} names none of the {count} plays, numbered "
                    f"0 to {count - 1}"
                )
        return self._fall_back(
            request, call, reason, detail, answer=answer, latency=latency
        )

    def _stands(  # noqa: PLR0913, PLR0917 (a call's parts, all needed to record it)
        self,
        request: DecisionRequest,
        call: LlmRequest,
        answer: LlmReply,
        decision: Decision,
        comment: str,
        latency: float,
    ) -> Decision:
        """Log and record the model's play, then return it with its comment."""
        usage = answer.usage
        _LOGGER.info(
            "%s chose play %s of %d at effort %s; tokens: %d input, %d cache-write, "
            "%d cache-read, %d output",
            answer.model,
            decision.play_id,
            len(request.plays),
            call.effort,
            usage.input_tokens,
            usage.cache_write_tokens,
            usage.cache_read_tokens,
            usage.output_tokens,
        )
        self._record(
            LlmCall(
                model=answer.model,
                effort=call.effort,
                usage=usage,
                play_id=decision.play_id,
                comment=comment,
                latency=latency,
                cost_usd=_cost(call, answer),
                asked=_asked(call, answer),
            )
        )
        if comment:
            return replace(decision, comment=Comment(kind="comment", text=comment))
        return decision

    def _fall_back(  # noqa: PLR0913 (a call's parts, all needed to record it)
        self,
        request: DecisionRequest,
        call: LlmRequest,
        reason: FallbackReason,
        detail: str,
        *,
        latency: float,
        answer: LlmReply | None = None,
    ) -> Decision:
        """Log why the model's play does not stand, record the call, then fall back.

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
        report_fallback(reason.value)
        self._record(
            LlmCall(
                model=model,
                effort=call.effort,
                usage=usage,
                fallback=reason,
                latency=latency,
                cost_usd=None if answer is None else _cost(call, answer),
                asked=None if answer is None else _asked(call, answer),
            )
        )
        return policy_decision(self.fallback, request)

    def _record(self, call: LlmCall) -> None:
        """Give the call to the callback, if there is one."""
        if self.on_call is not None:
            self.on_call(call)


class ClaudeAgent(LlmAgent):
    """The Claude opponent: an :class:`LlmAgent` whose logs say Claude."""

    provider = "Claude"
    __slots__ = ()


class OpenAIAgent(LlmAgent):
    """The ChatGPT opponent: an :class:`LlmAgent` whose logs say ChatGPT."""

    provider = "ChatGPT"
    __slots__ = ()


def _cost(call: LlmRequest, answer: LlmReply) -> float | None:
    """Return what the answer's tokens cost, or ``None`` when no price is set."""
    try:
        return call_cost(call.model, answer.usage, served=answer.model)
    except UnknownPriceError:
        return None


def _asked(call: LlmRequest, answer: LlmReply) -> str | None:
    """Return the model asked when another one answered, else ``None``."""
    return call.model if answer.model != call.model else None


def _play(play_id: int, request: DecisionRequest) -> Decision | None:
    """Return the play ``play_id`` names among the request's plays, or ``None``."""
    if play_id < 0:
        return None
    decision = Decision(action=Action.PLAY, play_id=PlayId(play_id))
    return decision if request.allows(decision) else None
