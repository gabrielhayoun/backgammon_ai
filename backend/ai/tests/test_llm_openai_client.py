"""The OpenAI adapter: the real SDK client, over a fake Responses API."""

import asyncio

import pytest
from ai_test_claude import answer_text, answering, timing_out, unreachable
from ai_test_openai import (
    OPENAI_USAGE,
    PLACEHOLDER_OPENAI_KEY,
    FakeResponsesApi,
    failing_openai,
    reasoning_item,
    refusal_item,
    response_body,
    text_item,
)

from backgammon_ai.llm.client import LlmReply, LlmRequest, TokenUsage
from backgammon_ai.llm.errors import LlmCallError, LlmTimeoutError
from backgammon_ai.llm.openai_client import (
    RETRIES,
    SCHEMA_NAME,
    TIMEOUT,
    OpenAIResponsesClient,
    openai_client,
)
from backgammon_ai.llm.prompt import reply_schema

REQUEST = LlmRequest(
    model="gpt-6-luna",
    effort="low",
    max_tokens=8_000,
    instructions="The instructions, every call the same.",
    message="One decision.",
    schema=reply_schema(),
)


def ask(api: FakeResponsesApi, request: LlmRequest = REQUEST) -> LlmReply:
    """Make one call through a client built by ``openai_client`` on ``api``."""
    client = openai_client(PLACEHOLDER_OPENAI_KEY, http_client=api.openai_http_client())
    return asyncio.run(client.ask(request))


def test_the_builder_sets_a_60_second_timeout_and_one_retry() -> None:
    client = openai_client(PLACEHOLDER_OPENAI_KEY)

    assert isinstance(client, OpenAIResponsesClient)
    assert client.client.timeout == TIMEOUT == 60.0
    assert client.client.max_retries == RETRIES == 1


def test_one_call_sends_the_instructions_the_decision_and_the_settings() -> None:
    api = FakeResponsesApi(answering(response_body(text_item(answer_text(3)))))

    ask(api)

    (sent,) = api.requests
    assert sent.method == "POST"
    assert sent.url.path == "/v1/responses"
    assert api.body() == {
        "model": "gpt-6-luna",
        "instructions": "The instructions, every call the same.",
        "input": "One decision.",
        "max_output_tokens": 8_000,
        "reasoning": {"effort": "low"},
        "text": {
            "format": {
                "type": "json_schema",
                "name": SCHEMA_NAME,
                "schema": reply_schema(),
                "strict": True,
            }
        },
        "store": False,
    }
    assert PLACEHOLDER_OPENAI_KEY in sent.headers["authorization"]


def test_a_complete_answer_is_read_with_the_cached_tokens_taken_out() -> None:
    body = response_body(reasoning_item(), text_item(answer_text(3)))

    answer = ask(FakeResponsesApi(answering(body)))

    assert answer == LlmReply(
        stop_reason="end_turn",
        text=answer_text(3),
        model="gpt-6-luna",
        usage=TokenUsage(
            input_tokens=400,
            output_tokens=180,
            cache_write_tokens=0,
            cache_read_tokens=800,
        ),
    )


def test_cache_write_tokens_are_taken_out_of_the_input_too() -> None:
    usage = {
        **OPENAI_USAGE,
        "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 300},
    }
    body = response_body(text_item(answer_text(1)), usage=usage)

    answer = ask(FakeResponsesApi(answering(body)))

    assert answer.usage == TokenUsage(
        input_tokens=800,
        output_tokens=180,
        cache_write_tokens=300,
        cache_read_tokens=100,
    )


def test_a_response_without_usage_has_no_tokens() -> None:
    body = response_body(text_item(answer_text(1)), usage=None)

    assert ask(FakeResponsesApi(answering(body))).usage == TokenUsage()


def test_a_snapshot_model_is_reported_as_served() -> None:
    body = response_body(text_item(answer_text(1)), model="gpt-6-luna-2026-03-17")

    assert ask(FakeResponsesApi(answering(body))).model == "gpt-6-luna-2026-03-17"


def test_a_refusal_item_is_a_refusal_with_no_text() -> None:
    answer = ask(FakeResponsesApi(answering(response_body(refusal_item()))))

    assert (answer.stop_reason, answer.text) == ("refusal", "")


@pytest.mark.parametrize(
    ("incomplete", "stop_reason"),
    [
        ("max_output_tokens", "max_tokens"),
        ("content_filter", "refusal"),
        ("steered", "incomplete:steered"),
        (None, "incomplete:None"),
    ],
)
def test_an_incomplete_response_says_why_it_stopped(
    incomplete: str | None, stop_reason: str
) -> None:
    body = response_body(status="incomplete", incomplete=incomplete)

    assert ask(FakeResponsesApi(answering(body))).stop_reason == stop_reason


def test_a_response_that_is_still_running_is_reported_by_its_status() -> None:
    body = response_body(status="in_progress")

    assert ask(FakeResponsesApi(answering(body))).stop_reason == "in_progress"


def test_a_failed_response_is_an_error_naming_its_code_never_its_message() -> None:
    error = {"code": "server_error", "message": "a secret detail"}
    body = response_body(status="failed", error=error)

    with pytest.raises(LlmCallError, match="server_error") as raised:
        ask(FakeResponsesApi(answering(body)))

    assert "secret" not in str(raised.value)


def test_a_failed_response_without_a_code_is_still_an_error() -> None:
    with pytest.raises(LlmCallError, match="no code"):
        ask(FakeResponsesApi(answering(response_body(status="failed"))))


def test_an_error_status_is_retried_once_then_names_the_status_and_request() -> None:
    api = FakeResponsesApi(failing_openai(500), failing_openai(500))

    with pytest.raises(LlmCallError, match=r"answered 500.*req_fake_500") as raised:
        ask(api)

    assert len(api.requests) == 2
    assert PLACEHOLDER_OPENAI_KEY not in str(raised.value)


def test_a_client_error_is_not_retried() -> None:
    api = FakeResponsesApi(failing_openai(400))

    with pytest.raises(LlmCallError, match="answered 400"):
        ask(api)

    assert len(api.requests) == 1


def test_a_call_that_keeps_timing_out_raises_a_timeout() -> None:
    api = FakeResponsesApi(timing_out, timing_out)

    with pytest.raises(LlmTimeoutError, match="timed out"):
        ask(api)

    assert len(api.requests) == 2


def test_a_connection_that_cannot_be_made_raises_a_call_error() -> None:
    api = FakeResponsesApi(unreachable, unreachable)

    with pytest.raises(LlmCallError, match="failed") as raised:
        ask(api)

    assert not isinstance(raised.value, LlmTimeoutError)


def test_an_item_or_a_part_of_a_type_the_sdk_does_not_know_is_skipped() -> None:
    unknown_part = {
        "id": "msg_x",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "mystery"}],
    }
    unknown_item = {"id": "x_1", "type": "mystery"}
    body = response_body(
        unknown_item, unknown_part, reasoning_item(), text_item(answer_text(2))
    )

    answer = ask(FakeResponsesApi(answering(body)))

    assert (answer.stop_reason, answer.text) == ("end_turn", answer_text(2))


def test_an_error_code_that_is_a_machine_name_is_shown_and_never_the_message() -> None:
    api = FakeResponsesApi(failing_openai(400, "insufficient_quota"))

    with pytest.raises(LlmCallError) as raised:
        ask(api)

    assert "insufficient_quota" in str(raised.value)
    assert "private" not in str(raised.value)


def test_an_error_code_that_is_not_a_machine_name_is_not_shown() -> None:
    api = FakeResponsesApi(failing_openai(400, "Your key sk-123 is bad!"))

    with pytest.raises(LlmCallError) as raised:
        ask(api)

    assert "sk-123" not in str(raised.value)
    assert "(BadRequestError)" in str(raised.value)
