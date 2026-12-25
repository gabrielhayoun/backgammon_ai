"""``AnthropicClaudeClient``: the Claude agent's port on the Anthropic SDK (ADR-014).

This is the only module that speaks the SDK. Each request is one call to the
Messages API (``client.beta.messages.create``), which:

- sends the instructions as one system block with a cache breakpoint, so every call
  after the first reads them from the cache, and the decision as the one user message;
- asks for adaptive thinking at the request's effort, and for an answer that follows
  the request's JSON schema (structured outputs, ``output_config.format``): no tool
  and no forced ``tool_choice``;
- turns on the server-side refusal fallback (``fallbacks="default"``, under the
  :data:`REFUSAL_FALLBACK_BETA` beta): a request a safety classifier declines runs
  again, inside the same call, on the model Anthropic recommends for that category.
  Anthropic documents no server-side fallback for Claude Haiku models, so a Haiku
  request carries neither the beta nor the parameter (BG-82).

The answer is read by block type: the text after any fallback switch, and the tokens
of every attempt. The SDK times out and retries by itself; :func:`anthropic_client`
builds it with a :data:`TIMEOUT` of 60 s per attempt and :data:`RETRIES` retry. Its
errors become :class:`~backgammon_ai.llm.errors.LlmTimeoutError` and
:class:`~backgammon_ai.llm.errors.LlmCallError`, whose messages name the status and
the request's id, never the key or the prompt.
"""

from typing import Final, override

from anthropic import (
    APIError,
    APIStatusError,
    APITimeoutError,
    AsyncAnthropic,
    DefaultAsyncHttpxClient,
    omit,
)
from anthropic.types.beta import (
    BetaFallbackBlock,
    BetaMessage,
    BetaTextBlock,
    BetaUsage,
)

from backgammon_ai.llm.client import (
    LlmClient,
    LlmReply,
    LlmRequest,
    TokenUsage,
)
from backgammon_ai.llm.errors import LlmCallError, LlmTimeoutError

__all__ = [
    "REFUSAL_FALLBACK_BETA",
    "RETRIES",
    "TIMEOUT",
    "AnthropicClaudeClient",
    "HttpClient",
    "anthropic_client",
]

type HttpClient = DefaultAsyncHttpxClient
"""The HTTP client the SDK sends through: the SDK's own by default, or one whose
transport is a fake Messages API in the tests."""

TIMEOUT: Final = 60.0
"""How many seconds one attempt may take before it times out."""

RETRIES: Final = 1
"""How many times the SDK retries a call that timed out or failed in a way worth
retrying (a connection error, 408, 409, 429 or a server error)."""

REFUSAL_FALLBACK_BETA: Final = "server-side-fallback-2026-07-01"
"""The beta under which ``fallbacks="default"`` turns on the server-side fallback."""


class AnthropicClaudeClient(LlmClient):
    """The port on the SDK's asynchronous client: one Messages API call per request.

    :param client: The SDK client, which holds the key, the timeout and the retries;
        build it with :func:`anthropic_client`.
    """

    __slots__ = ("client",)

    def __init__(self, client: AsyncAnthropic) -> None:
        """Keep the SDK client."""
        self.client = client

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        """Make the call, and read what came back.

        :param request: What to send.
        :return: What came back, whatever its stop reason.
        :raises LlmTimeoutError: If the call timed out, after the SDK's retry.
        :raises LlmCallError: If the API answered with an error, or could not be
            reached, after the SDK's retries when the error is worth one.
        """
        fallback = _has_server_fallback(request.model)
        try:
            message = await self.client.beta.messages.create(
                model=request.model,
                max_tokens=request.max_tokens,
                system=[
                    {
                        "type": "text",
                        "text": request.instructions,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=[{"role": "user", "content": request.message}],
                thinking={"type": "adaptive"},
                output_config={
                    "effort": request.effort,
                    "format": {"type": "json_schema", "schema": dict(request.schema)},
                },
                betas=[REFUSAL_FALLBACK_BETA] if fallback else omit,
                fallbacks="default" if fallback else omit,
            )
        except APITimeoutError as error:
            msg = "the Messages API call timed out, after the client's retry"
            raise LlmTimeoutError(msg) from error
        except APIStatusError as error:
            request_id = error.request_id or "without an id"
            msg = (
                f"the Messages API answered {error.status_code} "
                f"({type(error).__name__}), request {request_id}"
            )
            raise LlmCallError(msg) from error
        except APIError as error:
            msg = f"the Messages API call failed ({type(error).__name__})"
            raise LlmCallError(msg) from error
        return _reply(message)


def _has_server_fallback(model: str) -> bool:
    """Whether Anthropic's server-side refusal fallback exists for ``model``."""
    return not model.startswith("claude-haiku")


def anthropic_client(
    api_key: str, *, http_client: HttpClient | None = None
) -> AnthropicClaudeClient:
    """Build the client on the SDK, with a 60 s timeout and one retry.

    :param api_key: The API key. It is handed to the SDK, which sends it with each
        call; nothing here logs or keeps it.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default. The tests give one whose transport is a fake Messages API.
    :return: The client.
    """
    return AnthropicClaudeClient(
        AsyncAnthropic(
            api_key=api_key,
            timeout=TIMEOUT,
            max_retries=RETRIES,
            http_client=http_client,
        )
    )


def _reply(message: BetaMessage) -> LlmReply:
    """Read a message: its text after any fallback switch, every attempt's tokens."""
    texts: list[str] = []
    for block in message.content:
        if isinstance(block, BetaFallbackBlock):
            texts = []
        elif isinstance(block, BetaTextBlock):
            texts.append(block.text)
    details = message.stop_details
    return LlmReply(
        stop_reason=message.stop_reason or "",
        text="".join(texts),
        model=message.model,
        usage=_usage(message.usage),
        refusal_category=None if details is None else details.category,
    )


def _usage(usage: BetaUsage) -> TokenUsage:
    """Add up the tokens of every attempt the API lists, else read the totals."""
    attempts = usage.iterations
    if attempts:
        return TokenUsage(
            input_tokens=sum(attempt.input_tokens for attempt in attempts),
            output_tokens=sum(attempt.output_tokens for attempt in attempts),
            cache_write_tokens=sum(
                attempt.cache_creation_input_tokens for attempt in attempts
            ),
            cache_read_tokens=sum(
                attempt.cache_read_input_tokens for attempt in attempts
            ),
        )
    return TokenUsage(
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_write_tokens=usage.cache_creation_input_tokens or 0,
        cache_read_tokens=usage.cache_read_input_tokens or 0,
    )
