"""The port between the Claude agent and the Messages API (ADR-014).

The agent asks a :class:`ClaudeClient` one question per decision, as a
:class:`ClaudeRequest`, and reads a :class:`ClaudeReply`. The port knows nothing of
backgammon, and the agent nothing of the SDK:
:class:`~backgammon_ai.llm.anthropic_client.AnthropicClaudeClient` implements the
port on the Anthropic SDK, and the tests implement it in memory.

A client must:

- send ``instructions`` as the system prompt, with a cache breakpoint, and
  ``message`` as the one user message;
- ask for an answer that follows ``schema``, with the request's effort and output cap;
- retry and time out by itself, then raise
  :class:`~backgammon_ai.llm.errors.ClaudeTimeoutError` or
  :class:`~backgammon_ai.llm.errors.ClaudeCallError`;
- report the tokens of every attempt the call made.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from backgammon_ai.llm.settings import Effort

__all__ = ["ClaudeClient", "ClaudeReply", "ClaudeRequest", "TokenUsage"]


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeRequest:
    """One call to Claude: what to send, and how.

    :param model: The model asked.
    :param effort: How much effort Claude puts into the answer.
    :param max_tokens: The most tokens the answer may hold, its thinking included.
    :param instructions: The system prompt, the same for every call, which the client
        caches.
    :param message: The user message: one decision, as game state.
    :param schema: The JSON schema the answer must follow.
    """

    model: str
    effort: Effort
    max_tokens: int
    instructions: str
    message: str
    schema: Mapping[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class TokenUsage:
    """The tokens one call used, over all its attempts.

    A call is billed for each attempt it made: one normally, and two when a model
    declined and the server-side fallback answered. The input is counted in three
    parts, as the API reports it.

    :param input_tokens: The input tokens read in full.
    :param output_tokens: The output tokens written, thinking included.
    :param cache_creation_input_tokens: The input tokens written to the cache.
    :param cache_read_input_tokens: The input tokens read from the cache.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaudeReply:
    """What came back from one call.

    :param stop_reason: Why the answer stopped, as the API says it: ``end_turn`` for a
        complete answer, ``refusal``, ``max_tokens``, or another reason.
    :param text: The answer's text, after any switch to a fallback model: the JSON
        object, when the answer is complete.
    :param model: The model that answered, which differs from the one asked when the
        server-side fallback served the call.
    :param usage: The tokens of every attempt.
    :param refusal_category: For a refusal, the policy category the API names, if
        any.
    """

    stop_reason: str
    text: str
    model: str
    usage: TokenUsage
    refusal_category: str | None = None


class ClaudeClient(Protocol):
    """What the Claude agent asks: one call, answered or failed."""

    __slots__ = ()

    async def ask(self, request: ClaudeRequest) -> ClaudeReply:
        """Make one call to Claude, retrying and timing out as the client does.

        :param request: What to send.
        :return: What came back, whatever its stop reason.
        :raises ClaudeTimeoutError: If the call timed out, after the client's retry.
        :raises ClaudeCallError: If the call failed in any other way.
        """
        ...
