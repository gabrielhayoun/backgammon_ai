"""The Claude agent: one call per real play, and the heuristic move on every failure.

Every test uses an in-memory client (``ai_test_claude``): no call leaves the process.
"""

import asyncio
import logging
from collections.abc import Callable

import pytest
from ai_test_claude import (
    ARENA,
    USAGE,
    ScriptedClaude,
    answer_text,
    reply,
    request_for,
)
from ai_test_matches import (
    FIVE_POINTS,
    awaiting_play,
    cube_offered,
    resign_offered,
    single_play,
    turn_start,
)
from ai_test_policies import ScriptedPolicy

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Comment, Decision, DecisionRequest
from backgammon_ai.fallbacks import watching_fallbacks
from backgammon_ai.llm.agent import (
    Availability,
    ClaudeAgent,
    FallbackReason,
    LlmCall,
    OpenAIAgent,
)
from backgammon_ai.llm.client import LlmClient, LlmReply
from backgammon_ai.llm.errors import LlmCallError, LlmError, LlmTimeoutError
from backgammon_ai.llm.pricing import call_cost
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message, reply_schema
from backgammon_ai.llm.settings import (
    ClaudeSettings,
    Difficulty,
    Effort,
    OpenAISettings,
)
from backgammon_ai.policy import Policy, policy_decision
from backgammon_engine import MatchState, PlayId

FALLBACK = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)
"""A fallback whose every answer is recognisable: the last play, double, drop."""

COST = call_cost("claude-opus-5-5", USAGE)
"""What the tests' fake usage costs at Opus 5.5's prices: 0.005452 dollars."""

OPENING = request_for(awaiting_play(ARENA))
"""White's opening 6-1 in an arena game: ten plays, ids 0 to 9."""


class Ticking:
    """A clock that advances by a quarter of a second each time it is read."""

    def __init__(self) -> None:
        """Start at zero."""
        self.now = 0.0

    def __call__(self) -> float:
        """Return the time, then let a quarter of a second pass."""
        self.now += 0.25
        return self.now


def agent_with(
    client: LlmClient | None,
    *,
    settings: ClaudeSettings | None = None,
    fallback: Policy = FALLBACK,
    before_call: Callable[[], None] | None = None,
) -> tuple[ClaudeAgent, list[LlmCall]]:
    """Return an agent on ``client``, and the list its calls are recorded in."""
    calls: list[LlmCall] = []
    agent = ClaudeAgent(
        client,
        settings=settings or ClaudeSettings(),
        fallback=fallback,
        on_call=calls.append,
        before_call=before_call,
        clock=Ticking(),
    )
    return agent, calls


def decide(agent: Agent, request: DecisionRequest) -> Decision:
    """Run the agent's decision to completion."""
    return asyncio.run(agent.decide(request))


def play(play_id: int) -> Decision:
    """Return the decision to make the play ``play_id``, as a fallback makes it."""
    return Decision(action=Action.PLAY, play_id=PlayId(play_id))


def claude(play_id: int, comment: str = "A sound play.") -> Decision:
    """Return the decision of Claude's own play: the play and its comment."""
    return Decision(
        action=Action.PLAY,
        play_id=PlayId(play_id),
        comment=Comment(kind="comment", text=comment),
    )


@pytest.mark.parametrize(
    "state", [single_play(), turn_start(ARENA)], ids=["single-play", "roll-only"]
)
def test_a_forced_decision_makes_no_call(state: MatchState) -> None:
    client = ScriptedClaude()
    agent, calls = agent_with(client)
    request = request_for(state)

    decision = decide(agent, request)

    assert request.allows(decision)
    assert client.requests == []
    assert calls == []


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (turn_start(FIVE_POINTS), Action.DOUBLE),
        (cube_offered(), Action.DROP),
        # The shared rule: a backgammon is still reachable, so a single is rejected.
        (resign_offered(), Action.REJECT),
    ],
    ids=["roll-or-double", "respond-double", "respond-resign"],
)
def test_cube_and_resignation_decisions_are_the_fallbacks_without_a_call(
    state: MatchState, expected: Action
) -> None:
    client = ScriptedClaude()
    agent, calls = agent_with(client)
    request = request_for(state)

    decision = decide(agent, request)

    assert decision == policy_decision(FALLBACK, request)
    assert decision.action is expected
    assert client.requests == []
    assert calls == []


def test_a_real_choice_makes_one_call_and_claudes_play_stands() -> None:
    client = ScriptedClaude(reply(answer_text(7, "Making my bar point.")))
    agent, calls = agent_with(client)

    decision = decide(agent, OPENING)

    assert decision == claude(7, "Making my bar point.")
    (sent,) = client.requests
    assert sent.model == "claude-opus-5-5"
    assert sent.effort == "medium"
    assert sent.max_tokens == 8_000
    assert sent.instructions == SYSTEM_PROMPT
    assert sent.message == decision_message(OPENING)
    assert sent.schema == reply_schema()
    assert calls == [
        LlmCall(
            model="claude-opus-5-5",
            effort="medium",
            usage=USAGE,
            play_id=PlayId(7),
            comment="Making my bar point.",
            latency=0.25,
            cost_usd=COST,
        )
    ]


@pytest.mark.parametrize(
    ("difficulty", "effort"),
    [
        (Difficulty.EASY, "low"),
        (Difficulty.MEDIUM, "medium"),
        (Difficulty.HARD, "high"),
    ],
)
def test_the_effort_is_always_sent_from_the_difficulty(
    difficulty: Difficulty, effort: Effort
) -> None:
    client = ScriptedClaude(reply(answer_text(0)))
    agent, calls = agent_with(client, settings=ClaudeSettings(difficulty=difficulty))

    decide(agent, OPENING)

    assert client.requests[0].effort == effort
    assert calls[0].effort == effort


def test_the_settings_choose_the_model_and_the_output_cap() -> None:
    client = ScriptedClaude(reply(answer_text(0), model="claude-sonnet-5-5"))
    settings = ClaudeSettings(model="claude-sonnet-5-5", max_tokens=4_096)
    agent, _ = agent_with(client, settings=settings)

    decide(agent, OPENING)

    assert client.requests[0].model == "claude-sonnet-5-5"
    assert client.requests[0].max_tokens == 4_096


def test_a_comment_that_is_empty_adds_no_comment_to_the_decision() -> None:
    client = ScriptedClaude(reply(answer_text(3, "")))
    agent, calls = agent_with(client)

    decision = decide(agent, OPENING)

    assert decision == play(3)
    assert decision.comment is None
    assert calls[0].comment == ""


def test_a_play_served_by_the_fallback_model_stands_and_names_that_model() -> None:
    client = ScriptedClaude(reply(answer_text(2), model="claude-opus-4-8"))
    agent, calls = agent_with(client)

    decision = decide(agent, OPENING)

    assert decision == claude(2)
    assert calls[0].model == "claude-opus-4-8"
    assert calls[0].asked == "claude-opus-5-5"
    assert calls[0].cost_usd == pytest.approx(0.005452)
    assert calls[0].cost_usd == COST


ANSWERED_FAILURES = [
    pytest.param(
        reply("", stop_reason="refusal", refusal_category="cyber"),
        FallbackReason.REFUSAL,
        "cyber",
        id="refusal",
    ),
    pytest.param(
        reply('{"play_id": 3, "comm', stop_reason="max_tokens"),
        FallbackReason.MAX_TOKENS,
        "max_tokens",
        id="max-tokens",
    ),
    pytest.param(
        reply(answer_text(3), stop_reason="pause_turn"),
        FallbackReason.INVALID_REPLY,
        "pause_turn",
        id="other-stop-reason",
    ),
    pytest.param(reply(""), FallbackReason.INVALID_REPLY, "not JSON", id="empty"),
    pytest.param(
        reply("I choose play 3."), FallbackReason.INVALID_REPLY, "not JSON", id="prose"
    ),
    pytest.param(
        reply(answer_text(10)), FallbackReason.OUT_OF_RANGE, "play 10", id="too-large"
    ),
    pytest.param(
        reply(answer_text(-1)), FallbackReason.OUT_OF_RANGE, "play -1", id="negative"
    ),
]


@pytest.mark.parametrize(("answer", "reason", "detail"), ANSWERED_FAILURES)
def test_an_answer_that_cannot_stand_falls_back_and_is_recorded_with_its_usage(
    answer: LlmReply,
    reason: FallbackReason,
    detail: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    agent, calls = agent_with(ScriptedClaude(answer))

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.llm.agent"):
        decision = decide(agent, OPENING)

    assert decision == policy_decision(FALLBACK, OPENING) == play(9)
    assert calls == [
        LlmCall(
            model=answer.model,
            effort="medium",
            usage=USAGE,
            fallback=reason,
            latency=0.25,
            cost_usd=COST,
        )
    ]
    assert reason.value in caplog.text
    assert detail in caplog.text


FAILED_CALLS = [
    pytest.param(
        LlmTimeoutError("the call timed out after its retry"),
        FallbackReason.TIMEOUT,
        id="timeout",
    ),
    pytest.param(
        LlmCallError("the Messages API answered 500 (InternalServerError)"),
        FallbackReason.API_ERROR,
        id="api-error",
    ),
]


@pytest.mark.parametrize(("error", "reason"), FAILED_CALLS)
def test_a_call_that_fails_falls_back_and_is_recorded_without_usage(
    error: LlmError, reason: FallbackReason, caplog: pytest.LogCaptureFixture
) -> None:
    agent, calls = agent_with(ScriptedClaude(error))

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.llm.agent"):
        decision = decide(agent, OPENING)

    assert decision == play(9)
    assert calls == [
        LlmCall(
            model="claude-opus-5-5",
            effort="medium",
            usage=None,
            fallback=reason,
            latency=0.25,
        )
    ]
    assert reason.value in caplog.text
    assert str(error) in caplog.text


@pytest.mark.parametrize(("error", "reason"), FAILED_CALLS)
def test_a_fallback_reports_why_to_whoever_watches(
    error: LlmError, reason: FallbackReason
) -> None:
    agent, _ = agent_with(ScriptedClaude(error))

    with watching_fallbacks() as reasons:
        decide(agent, OPENING)

    assert reasons == [reason.value]


def test_a_play_that_stands_and_an_unavailable_agent_report_accordingly() -> None:
    agent, _ = agent_with(ScriptedClaude(reply(answer_text(0))))
    unavailable, _ = agent_with(None)

    with watching_fallbacks() as reasons:
        decide(agent, OPENING)
    with watching_fallbacks() as unavailable_reasons:
        decide(unavailable, OPENING)

    assert reasons == []
    assert unavailable_reasons == [unavailable.availability.value]


@pytest.mark.parametrize(
    "answer",
    [*(param.values[0] for param in ANSWERED_FAILURES), reply(answer_text(4))],
)
def test_the_logs_never_hold_the_prompt(
    answer: LlmReply, caplog: pytest.LogCaptureFixture
) -> None:
    agent, _ = agent_with(ScriptedClaude(answer))

    with caplog.at_level(logging.DEBUG, logger="backgammon_ai.llm"):
        decide(agent, OPENING)

    assert caplog.records
    for line in decision_message(OPENING).splitlines():
        assert line not in caplog.text
    assert "Making" not in caplog.text
    assert "A sound play." not in caplog.text


def test_a_call_that_stands_is_logged_with_its_play_and_tokens(
    caplog: pytest.LogCaptureFixture,
) -> None:
    agent, _ = agent_with(ScriptedClaude(reply(answer_text(4))))

    with caplog.at_level(logging.INFO, logger="backgammon_ai.llm.agent"):
        decide(agent, OPENING)

    assert "claude-opus-5-5 chose play 4 of 10 at effort medium" in caplog.text
    assert "420 input, 0 cache-write, 860 cache-read, 180 output" in caplog.text


@pytest.mark.parametrize(
    ("has_client", "kill_switch", "availability"),
    [
        (True, False, Availability.AVAILABLE),
        (False, False, Availability.NO_API_KEY),
        (True, True, Availability.SWITCHED_OFF),
        (False, True, Availability.SWITCHED_OFF),
    ],
    ids=["available", "no-key", "switched-off", "both"],
)
def test_the_agent_reports_whether_it_can_play(
    has_client: bool, kill_switch: bool, availability: Availability
) -> None:
    client = ScriptedClaude() if has_client else None
    agent, _ = agent_with(client, settings=ClaudeSettings(kill_switch=kill_switch))

    assert agent.availability is availability
    assert agent.available is (availability is Availability.AVAILABLE)


@pytest.mark.parametrize(
    ("has_client", "kill_switch"),
    [(False, False), (True, True)],
    ids=["no-key", "switched-off"],
)
def test_an_unavailable_agent_asked_anyway_plays_the_fallbacks_move_without_a_call(
    has_client: bool, kill_switch: bool, caplog: pytest.LogCaptureFixture
) -> None:
    client = ScriptedClaude(reply(answer_text(0)))
    agent, calls = agent_with(
        client if has_client else None,
        settings=ClaudeSettings(kill_switch=kill_switch),
    )

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.llm.agent"):
        decision = decide(agent, OPENING)

    assert decision == play(9)
    assert client.requests == []
    assert calls == []
    assert agent.availability.value in caplog.text


def test_the_availability_is_read_at_every_decision() -> None:
    client = ScriptedClaude(reply(answer_text(0)), reply(answer_text(1)))
    agent, _ = agent_with(client)

    first = decide(agent, OPENING)
    agent.settings = ClaudeSettings(kill_switch=True)
    second = decide(agent, OPENING)

    assert (first, second) == (claude(0), play(9))
    assert len(client.requests) == 1


def test_without_a_recorder_the_agent_decides_the_same() -> None:
    agent = ClaudeAgent(
        ScriptedClaude(reply(answer_text(5))),
        settings=ClaudeSettings(),
        fallback=FALLBACK,
    )

    assert decide(agent, OPENING) == claude(5)


def test_the_agent_follows_the_agent_contract() -> None:
    # The annotation is the test: the type checker checks the assignment.
    agent: Agent = ClaudeAgent(None, settings=ClaudeSettings(), fallback=FALLBACK)

    assert not hasattr(agent, "__dict__")


class StopRequested(Exception):  # noqa: N818 - a test's own stop signal
    """What a spend guard raises to stop a call."""


def test_the_gate_runs_before_each_call_and_what_it_raises_ends_the_decision() -> None:
    client = ScriptedClaude(reply(answer_text(1)))
    seen: list[int] = []

    def gate() -> None:
        seen.append(len(client.requests))
        if len(seen) > 1:
            raise StopRequested

    agent, calls = agent_with(client, before_call=gate)

    assert decide(agent, OPENING) == claude(1)
    with pytest.raises(StopRequested):
        decide(agent, OPENING)

    assert seen == [0, 1]
    assert len(client.requests) == 1
    assert len(calls) == 1


def test_a_forced_decision_does_not_run_the_gate() -> None:
    agent, _ = agent_with(ScriptedClaude(), before_call=lambda: pytest.fail("gate"))

    assert decide(agent, request_for(single_play())).action is Action.PLAY


def test_a_model_without_a_price_is_recorded_with_no_cost() -> None:
    client = ScriptedClaude(reply(answer_text(1), model="claude-other-9"))
    agent, calls = agent_with(client, settings=ClaudeSettings(model="claude-other-9"))

    decide(agent, OPENING)

    assert calls[0].cost_usd is None
    assert calls[0].usage == USAGE


def test_the_chatgpt_agent_says_chatgpt_in_its_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    agent = OpenAIAgent(None, settings=OpenAISettings(), fallback=FALLBACK)

    with caplog.at_level(logging.WARNING, logger="backgammon_ai.llm.agent"):
        decide(agent, OPENING)

    assert "the ChatGPT agent is unavailable (no_api_key)" in caplog.text
    assert agent.availability is Availability.NO_API_KEY
