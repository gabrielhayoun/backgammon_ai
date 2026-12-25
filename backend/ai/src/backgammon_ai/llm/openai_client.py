"""``OpenAIResponsesClient``: the ChatGPT agent's port on the OpenAI SDK (BG-82).

This is the only module that speaks the OpenAI SDK. Each request is one call to the
Responses API (``client.responses.create``), which:

- sends the instructions as the system prompt (OpenAI caches a long enough prefix by
  itself) and the decision as the one input message;
- asks for reasoning at the request's effort, and for an answer that follows the
  request's JSON schema (structured outputs, ``text.format`` with ``strict``);
- keeps nothing server-side (``store=False``).

The answer is read by its status and its output items: a completed response whose
message is text is ``end_turn``; a refusal item, or a response cut by the content
filter, is ``refusal``; one cut by the output cap is ``max_tokens``; any other status
is reported as it is, for the agent to call invalid. A response that failed raises
:class:`~backgammon_ai.llm.errors.LlmCallError`. The tokens are read as the agent's
:class:`~backgammon_ai.llm.client.TokenUsage`: OpenAI counts the cached and cache-write
tokens inside its input tokens, so they are taken out of the input.

The SDK times out and retries by itself; :func:`openai_client` builds it with a
:data:`TIMEOUT` of 60 s per attempt and :data:`RETRIES` retry. Its errors become
:class:`~backgammon_ai.llm.errors.LlmTimeoutError` and
:class:`~backgammon_ai.llm.errors.LlmCallError`, whose messages name the status and the
request's id, never the key or the prompt.
"""

import re
from typing import Final, override

from openai import (
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    DefaultAsyncHttpxClient,
)
from openai.types.responses import Response, ResponseUsage

from backgammon_ai.llm.client import LlmClient, LlmReply, LlmRequest, TokenUsage
from backgammon_ai.llm.errors import LlmCallError, LlmTimeoutError

__all__ = [
    "RETRIES",
    "SCHEMA_NAME",
    "TIMEOUT",
    "HttpClient",
    "OpenAIResponsesClient",
    "openai_client",
]

type HttpClient = DefaultAsyncHttpxClient
"""The HTTP client the SDK sends through: the SDK's own by default, or one whose
transport is a fake Responses API in the tests."""

TIMEOUT: Final = 60.0
"""How many seconds one attempt may take before it times out."""

RETRIES: Final = 1
"""How many times the SDK retries a call that timed out or failed in a way worth
retrying (a connection error, 408, 409, 429 or a server error)."""

_CODE: Final = re.compile(r"[a-z0-9_.-]{1,64}")
"""What an error's ``code`` looks like: a short machine name such as
``insufficient_quota``, which is safe to show, unlike the error's message."""

SCHEMA_NAME: Final = "play_choice"
"""The name the answer's schema is given: the API requires one."""


class OpenAIResponsesClient(LlmClient):
    """The port on the SDK's asynchronous client: one Responses API call per request.

    :param client: The SDK client, which holds the key, the timeout and the retries;
        build it with :func:`openai_client`.
    """

    __slots__ = ("client",)

    def __init__(self, client: AsyncOpenAI) -> None:
        """Keep the SDK client."""
        self.client = client

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        """Make the call, and read what came back.

        :param request: What to send.
        :return: What came back, whatever its stop reason.
        :raises LlmTimeoutError: If the call timed out, after the SDK's retry.
        :raises LlmCallError: If the API answered with an error or a failed response,
            or could not be reached, after the SDK's retries when the error is worth
            one.
        """
        try:
            response = await self.client.responses.create(
                model=request.model,
                instructions=request.instructions,
                input=request.message,
                max_output_tokens=request.max_tokens,
                reasoning={"effort": request.effort},
                text={
                    "format": {
                        "type": "json_schema",
                        "name": SCHEMA_NAME,
                        "schema": dict(request.schema),
                        "strict": True,
                    }
                },
                store=False,
            )
        except APITimeoutError as error:
            msg = "the Responses API call timed out, after the client's retry"
            raise LlmTimeoutError(msg) from error
        except APIStatusError as error:
            request_id = error.request_id or "without an id"
            code = error.code if _CODE.fullmatch(error.code or "") else None
            kind = (
                type(error).__name__
                if code is None
                else f"{type(error).__name__}, {code}"
            )
            msg = (
                f"the Responses API answered {error.status_code} "
                f"({kind}), request {request_id}"
            )
            raise LlmCallError(msg) from error
        except APIError as error:
            msg = f"the Responses API call failed ({type(error).__name__})"
            raise LlmCallError(msg) from error
        return _reply(response)


def openai_client(
    api_key: str, *, http_client: HttpClient | None = None
) -> OpenAIResponsesClient:
    """Build the client on the SDK, with a 60 s timeout and one retry.

    :param api_key: The API key. It is handed to the SDK, which sends it with each
        call; nothing here logs or keeps it.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default. The tests give one whose transport is a fake Responses API.
    :return: The client.
    """
    return OpenAIResponsesClient(
        AsyncOpenAI(
            api_key=api_key,
            timeout=TIMEOUT,
            max_retries=RETRIES,
            http_client=http_client,
        )
    )


def _reply(response: Response) -> LlmReply:
    """Read a response: its stop reason, its text, its model and its tokens.

    :raises LlmCallError: If the response failed.
    """
    if response.status == "failed":
        code = "no code" if response.error is None else response.error.code
        msg = f"the Responses API reported a failed response ({code})"
        raise LlmCallError(msg)
    texts: list[str] = []
    refused = False
    for item in response.output:
        # The SDK builds an item or a part of a type it does not know as one of the
        # kinds it does, so each is read by its ``type``, never by its class.
        if item.type != "message":
            continue
        for part in item.content:
            if part.type == "output_text":
                texts.append(part.text)
            elif part.type == "refusal":
                refused = True
    return LlmReply(
        stop_reason=_stop_reason(response, refused=refused),
        text="" if refused else "".join(texts),
        model=response.model,
        usage=_usage(response.usage),
    )


def _stop_reason(response: Response, *, refused: bool) -> str:
    """Return why the response stopped, in the agent's words."""
    if refused:
        return "refusal"
    if response.status == "incomplete":
        details = response.incomplete_details
        reason = None if details is None else details.reason
        if reason == "content_filter":
            return "refusal"
        if reason == "max_output_tokens":
            return "max_tokens"
        return f"incomplete:{reason}"
    if response.status == "completed":
        return "end_turn"
    return str(response.status)


def _usage(usage: ResponseUsage | None) -> TokenUsage:
    """Read the tokens, taking the cached ones out of the input tokens."""
    if usage is None:
        return TokenUsage()
    cached = usage.input_tokens_details.cached_tokens
    written = usage.input_tokens_details.cache_write_tokens
    return TokenUsage(
        input_tokens=max(0, usage.input_tokens - cached - written),
        output_tokens=usage.output_tokens,
        cache_write_tokens=written,
        cache_read_tokens=cached,
    )
