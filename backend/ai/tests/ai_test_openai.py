"""A fake Responses API for the ChatGPT agent's tests: the real SDK over no socket.

Like ``ai_test_claude.FakeMessagesApi``, :class:`FakeResponsesApi` answers the real
OpenAI SDK client through ``httpx2.MockTransport``, so the adapter's tests see the
request that would go on the wire, and the SDK's own retry. Nothing here reaches the
network, and the key is a placeholder that is only ever handed to the fake transport.
"""

from collections.abc import Mapping
from typing import Final

import httpx2
import openai
from ai_test_claude import ApiStep, FakeMessagesApi

PLACEHOLDER_OPENAI_KEY: Final = "test-placeholder-not-an-openai-key"
"""What the SDK client is built with in the tests: never a key."""

OPENAI_USAGE: Final = {
    "input_tokens": 1_200,
    "input_tokens_details": {"cached_tokens": 800, "cache_write_tokens": 0},
    "output_tokens": 180,
    "output_tokens_details": {"reasoning_tokens": 100},
    "total_tokens": 1_380,
}
"""The tokens a fake response reports: 400 read in full, 800 from the cache."""


class FakeResponsesApi(FakeMessagesApi):
    """A fake Responses API: each request the SDK sends gets the next step."""

    def openai_http_client(self) -> openai.DefaultAsyncHttpxClient:
        """Return an HTTP client for the SDK whose transport is this fake API."""
        return openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(self))


def failing_openai(status: int, code: str | None = None) -> ApiStep:
    """Answer with an API error of ``status``, asking for a retry after 1 ms."""

    def step(_request: httpx2.Request) -> httpx2.Response:
        """Return the error."""
        error = {
            "error": {
                "message": "a private detail",
                "type": "server_error",
                "code": code,
            }
        }
        headers = {"retry-after-ms": "1", "x-request-id": f"req_fake_{status}"}
        return httpx2.Response(status, json=error, headers=headers)

    return step


def text_item(text: str) -> dict[str, object]:
    """Return an assistant message that holds one text part."""
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def refusal_item(refusal: str = "I cannot help with that.") -> dict[str, object]:
    """Return an assistant message that holds a refusal."""
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "refusal", "refusal": refusal}],
    }


def reasoning_item() -> dict[str, object]:
    """Return a reasoning item, as the API lists it before the message."""
    return {"id": "rs_fake", "type": "reasoning", "summary": []}


def response_body(
    *output: Mapping[str, object],
    status: str = "completed",
    model: str = "gpt-6-luna",
    usage: Mapping[str, object] | None = OPENAI_USAGE,
    incomplete: str | None = None,
    error: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Return a Responses API response, as JSON."""
    return {
        "id": "resp_fake",
        "object": "response",
        "created_at": 0,
        "model": model,
        "status": status,
        "output": list(output),
        "usage": usage,
        "incomplete_details": None if incomplete is None else {"reason": incomplete},
        "error": error,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
    }
