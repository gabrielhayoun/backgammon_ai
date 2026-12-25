"""The SDK adapter: the real Anthropic SDK client, over a fake transport.

Every request goes to ``ai_test_claude.FakeMessagesApi`` through
``httpx2.MockTransport``: the tests read what would have gone on the wire, and count
the SDK's attempts, without a socket.
"""

import asyncio
import re

import pytest
from ai_test_claude import (
    PLACEHOLDER_KEY,
    USAGE,
    ApiStep,
    FakeMessagesApi,
    answer_text,
    answering,
    failing,
    fallback_block,
    message,
    text_block,
    thinking_block,
    timing_out,
    unreachable,
)

from backgammon_ai.llm.anthropic_client import (
    REFUSAL_FALLBACK_BETA,
    RETRIES,
    TIMEOUT,
    AnthropicClaudeClient,
    anthropic_client,
)
from backgammon_ai.llm.client import LlmReply, LlmRequest, TokenUsage
from backgammon_ai.llm.errors import LlmCallError, LlmTimeoutError
from backgammon_ai.llm.prompt import reply_schema

REQUEST = LlmRequest(
    model="claude-opus-5-5",
    effort="low",
    max_tokens=8_000,
    instructions="The instructions, every call the same.",
    message="One decision.",
    schema=reply_schema(),
)


def ask(api: FakeMessagesApi, request: LlmRequest = REQUEST) -> LlmReply:
    """Make one call through a client built by ``anthropic_client`` on ``api``."""
    client = anthropic_client(PLACEHOLDER_KEY, http_client=api.http_client())
    return asyncio.run(client.ask(request))


def test_the_builder_sets_a_60_second_timeout_and_one_retry() -> None:
    client = anthropic_client(PLACEHOLDER_KEY)

    assert isinstance(client, AnthropicClaudeClient)
    assert client.client.timeout == TIMEOUT == 60.0
    assert client.client.max_retries == RETRIES == 1


def test_one_call_sends_the_cached_instructions_the_decision_and_the_settings() -> None:
    api = FakeMessagesApi(answering(message(text_block(answer_text(3)))))

    ask(api)

    (sent,) = api.requests
    assert sent.method == "POST"
    assert sent.url.path == "/v1/messages"
    assert api.body() == {
        "model": "claude-opus-5-5",
        "max_tokens": 8_000,
        "system": [
            {
                "type": "text",
                "text": "The instructions, every call the same.",
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": [{"role": "user", "content": "One decision."}],
        "thinking": {"type": "adaptive"},
        "output_config": {
            "effort": "low",
            "format": {"type": "json_schema", "schema": reply_schema()},
        },
        "fallbacks": "default",
    }
    assert sent.headers["anthropic-beta"] == REFUSAL_FALLBACK_BETA
    assert REFUSAL_FALLBACK_BETA == "server-side-fallback-2026-07-01"


def test_the_answer_is_read_by_block_type() -> None:
    body = message(thinking_block(), text_block(answer_text(3)))

    answer = ask(FakeMessagesApi(answering(body)))

    assert answer == LlmReply(
        stop_reason="end_turn",
        text=answer_text(3),
        model="claude-opus-5-5",
        usage=USAGE,
    )


def test_after_a_fallback_the_serving_models_answer_and_all_attempts_count() -> None:
    body = message(
        text_block("a partial answer the declined model wrote"),
        fallback_block("claude-opus-5-5", "claude-opus-4-8", "cyber"),
        thinking_block(),
        text_block(answer_text(2)),
        model="claude-opus-4-8",
        usage={
            "input_tokens": 1_300,
            "output_tokens": 210,
            "cache_creation_input_tokens": 1_260,
            "cache_read_input_tokens": 0,
            "iterations": [
                {
                    "type": "message",
                    "model": "claude-opus-5-5",
                    "input_tokens": 400,
                    "output_tokens": 50,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 860,
                },
                {
                    "type": "fallback_message",
                    "model": "claude-opus-4-8",
                    "input_tokens": 1_300,
                    "output_tokens": 210,
                    "cache_creation_input_tokens": 1_260,
                    "cache_read_input_tokens": 0,
                },
            ],
        },
    )

    answer = ask(FakeMessagesApi(answering(body)))

    assert answer.text == answer_text(2)
    assert answer.model == "claude-opus-4-8"
    assert answer.usage == TokenUsage(
        input_tokens=1_700,
        output_tokens=260,
        cache_write_tokens=1_260,
        cache_read_tokens=860,
    )


def test_a_refusal_comes_back_with_its_category() -> None:
    details = {"type": "refusal", "category": "cyber", "explanation": None}
    body = message(stop_reason="refusal", stop_details=details)

    answer = ask(FakeMessagesApi(answering(body)))

    assert answer.stop_reason == "refusal"
    assert answer.text == ""
    assert answer.refusal_category == "cyber"


def test_a_missing_stop_reason_and_missing_cache_counts_read_as_nothing() -> None:
    body = message(
        text_block("{}"),
        stop_reason=None,
        usage={"input_tokens": 9, "output_tokens": 4},
    )

    answer = ask(FakeMessagesApi(answering(body)))

    assert answer.stop_reason == ""
    assert answer.usage == TokenUsage(input_tokens=9, output_tokens=4)


def test_a_timeout_is_retried_once_then_reported() -> None:
    api = FakeMessagesApi(timing_out, timing_out)

    with pytest.raises(LlmTimeoutError, match="timed out") as raised:
        ask(api)

    assert len(api.requests) == 1 + RETRIES
    assert PLACEHOLDER_KEY not in str(raised.value)


@pytest.mark.parametrize(
    ("steps", "attempts", "message_part"),
    [
        (
            (failing(500), failing(500)),
            2,
            "500 (InternalServerError), request req_fake_500",
        ),
        ((failing(529), failing(529)), 2, "529"),
        ((failing(429), failing(429)), 2, "429 (RateLimitError)"),
        ((failing(400),), 1, "400 (BadRequestError)"),
        ((failing(401),), 1, "401 (AuthenticationError)"),
        ((unreachable, unreachable), 2, "APIConnectionError"),
    ],
    ids=[
        "server-error",
        "overloaded",
        "rate-limited",
        "bad-request",
        "no-auth",
        "unreachable",
    ],
)
def test_any_other_failure_is_reported_after_the_sdks_retries(
    steps: tuple[ApiStep, ...], attempts: int, message_part: str
) -> None:
    api = FakeMessagesApi(*steps)

    with pytest.raises(LlmCallError, match=re.escape(message_part)) as raised:
        ask(api)

    assert not isinstance(raised.value, LlmTimeoutError)
    assert len(api.requests) == attempts
    assert PLACEHOLDER_KEY not in str(raised.value)


def test_a_call_that_fails_once_succeeds_on_its_retry() -> None:
    body = message(text_block(answer_text(1)))
    api = FakeMessagesApi(failing(529), answering(body))

    answer = ask(api)

    assert answer.text == answer_text(1)
    assert len(api.requests) == 2
    assert api.body(0) == api.body(1)


def test_a_haiku_request_carries_no_server_side_fallback() -> None:
    api = FakeMessagesApi(answering(message(text_block(answer_text(3)))))
    haiku = LlmRequest(
        model="claude-haiku-5-5",
        effort="low",
        max_tokens=8_000,
        instructions="The instructions.",
        message="One decision.",
        schema=reply_schema(),
    )

    ask(api, haiku)

    (sent,) = api.requests
    body = api.body()
    assert isinstance(body, dict)
    assert "fallbacks" not in body
    assert "anthropic-beta" not in sent.headers
