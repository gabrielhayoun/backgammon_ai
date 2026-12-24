"""Requests, fake Claude clients and a fake Messages API for the Claude agent's tests.

The tests import this module as ``ai_test_claude``: the root ``pyproject.toml`` puts
the AI's tests folder on pytest's ``pythonpath``. Nothing here reaches the network:

- :class:`ScriptedClaude` and :class:`LastPlayClaude` are small, real implementations
  of the port the agent uses;
- :class:`FakeMessagesApi` answers the real Anthropic SDK client through a fake
  transport (``httpx2.MockTransport``), so the adapter's tests see the request that
  would go on the wire, and the SDK's own retry, without a socket.
"""

import json
from collections.abc import Callable, Mapping
from typing import Final, override

import anthropic
import httpx2

from backgammon_ai.decisions import Action, DecisionRequest, pending_decision
from backgammon_ai.llm.client import (
    ClaudeClient,
    ClaudeReply,
    ClaudeRequest,
    TokenUsage,
)
from backgammon_ai.llm.errors import ClaudeError, ClaudeTimeoutError
from backgammon_ai.llm.settings import DEFAULT_MODEL
from backgammon_engine import (
    Board,
    Dice,
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Side,
    legal_plays,
)

ARENA: Final = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)
"""The arena's money game, whose cube cannot be turned."""

USAGE: Final = TokenUsage(
    input_tokens=420,
    output_tokens=180,
    cache_creation_input_tokens=0,
    cache_read_input_tokens=860,
)
"""The tokens a fake call reports: the system prompt read from the cache."""


def play_request(board: Board, side: Side, dice: Dice) -> DecisionRequest:
    """Return the request to play ``dice`` on ``board``, in a money game."""
    settings = MatchSettings(
        length=None, crawford=False, jacoby=False, variant=board.variant
    )
    state = MatchState(
        settings=settings,
        phase=Phase.AWAITING_PLAY,
        game=GameState(board=board, turn=side, dice=dice),
        game_number=1,
    )
    return DecisionRequest(
        state=state,
        options=frozenset({Action.PLAY}),
        plays=legal_plays(board, side, dice),
    )


def request_for(state: MatchState) -> DecisionRequest:
    """Return the request ``state`` awaits; it must await one."""
    request = pending_decision(state)
    assert request is not None
    return request


def answer_text(play_id: object, comment: object = "A sound play.") -> str:
    """Write an answer as Claude's structured output would."""
    return json.dumps({"play_id": play_id, "comment": comment})


def reply(
    text: str,
    *,
    stop_reason: str = "end_turn",
    model: str = DEFAULT_MODEL,
    usage: TokenUsage = USAGE,
    refusal_category: str | None = None,
) -> ClaudeReply:
    """Build what a call brings back: a complete answer, unless told otherwise."""
    return ClaudeReply(
        stop_reason=stop_reason,
        text=text,
        model=model,
        usage=usage,
        refusal_category=refusal_category,
    )


def listed_plays(message: str) -> list[str]:
    """Return the play lines of a decision message, in order."""
    lines = message.splitlines()
    return lines[lines.index("Legal plays:") + 1 :]


class ScriptedClaude(ClaudeClient):
    """Answers each call with the next step of its script: a reply, or an error.

    It records every request it is asked, so a test can tell how many calls were
    made and what they sent.

    :param script: The replies to return and the errors to raise, in order.
    """

    def __init__(self, *script: ClaudeReply | ClaudeError) -> None:
        """Keep the script; no call made yet."""
        self.script = list(script)
        self.requests: list[ClaudeRequest] = []

    @override
    async def ask(self, request: ClaudeRequest) -> ClaudeReply:
        """Record the request, then play the next step of the script."""
        self.requests.append(request)
        step = self.script.pop(0)
        if isinstance(step, ClaudeError):
            raise step
        return step


class LastPlayClaude(ClaudeClient):
    """Chooses the last play of every message; every few calls, it times out.

    :param time_out_every: Every this many calls, the call times out instead of
        answering; ``None`` for never.
    """

    def __init__(self, *, time_out_every: int | None = None) -> None:
        """Keep the timing-out rhythm; no call made yet."""
        self.time_out_every = time_out_every
        self.requests: list[ClaudeRequest] = []

    @override
    async def ask(self, request: ClaudeRequest) -> ClaudeReply:
        """Record the request; time out, or choose the last play listed."""
        self.requests.append(request)
        every = self.time_out_every
        if every is not None and len(self.requests) % every == 0:
            msg = "the fake call timed out, after its retry"
            raise ClaudeTimeoutError(msg)
        last = len(listed_plays(request.message)) - 1
        return reply(answer_text(last, "Last but not least."))


PLACEHOLDER_KEY: Final = "test-placeholder-not-an-api-key"
"""What the SDK client is built with in the tests: never a key, and only ever handed
to a fake transport."""

type ApiStep = Callable[[httpx2.Request], httpx2.Response]
"""How the fake Messages API answers one request: a response, or a transport error."""


class FakeMessagesApi:
    """A fake Messages API: each request the SDK sends gets the next step.

    It records every request, so a test can read what would have gone on the wire and
    count the attempts the SDK made.

    :param steps: How to answer each request, in order; one per expected attempt.
    """

    def __init__(self, *steps: ApiStep) -> None:
        """Keep the steps; no request seen yet."""
        self.steps = list(steps)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        """Record the request and answer it with the next step."""
        self.requests.append(request)
        return self.steps.pop(0)(request)

    def http_client(self) -> anthropic.DefaultAsyncHttpxClient:
        """Return an HTTP client for the SDK whose transport is this fake API."""
        return anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(self))

    def body(self, attempt: int = 0) -> object:
        """Return the JSON body of one attempt's request."""
        body: object = json.loads(self.requests[attempt].content)
        return body


def answering(body: Mapping[str, object]) -> ApiStep:
    """Answer with a message: HTTP 200 and ``body``."""

    def step(_request: httpx2.Request) -> httpx2.Response:
        """Return the message."""
        return httpx2.Response(200, json=body)

    return step


def failing(status: int) -> ApiStep:
    """Answer with an API error of ``status``, asking for a retry after 1 ms."""

    def step(_request: httpx2.Request) -> httpx2.Response:
        """Return the error."""
        error = {"type": "error", "error": {"type": "api_error", "message": "fake"}}
        headers = {"retry-after-ms": "1", "request-id": f"req_fake_{status}"}
        return httpx2.Response(status, json=error, headers=headers)

    return step


def timing_out(request: httpx2.Request) -> httpx2.Response:
    """Time out, as a read that never ends would."""
    msg = "the fake read timed out"
    raise httpx2.ReadTimeout(msg, request=request)


def unreachable(request: httpx2.Request) -> httpx2.Response:
    """Fail to connect."""
    msg = "the fake connection failed"
    raise httpx2.ConnectError(msg, request=request)


def message(
    *content: Mapping[str, object],
    stop_reason: str | None = "end_turn",
    model: str = DEFAULT_MODEL,
    usage: Mapping[str, object] | None = None,
    stop_details: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Return a Messages API message, as JSON: ``content``, and USAGE's tokens."""
    tokens = usage or {
        "input_tokens": USAGE.input_tokens,
        "output_tokens": USAGE.output_tokens,
        "cache_creation_input_tokens": USAGE.cache_creation_input_tokens,
        "cache_read_input_tokens": USAGE.cache_read_input_tokens,
    }
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": list(content),
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "stop_details": stop_details,
        "usage": tokens,
    }


def text_block(text: str) -> dict[str, object]:
    """Return a text block."""
    return {"type": "text", "text": text}


def thinking_block() -> dict[str, object]:
    """Return a thinking block as Claude Opus 5.5 returns it by default: empty."""
    return {"type": "thinking", "thinking": "", "signature": "fake-signature"}


def fallback_block(declined: str, serving: str, category: str) -> dict[str, object]:
    """Return the block that marks a switch from a model that declined to another."""
    return {
        "type": "fallback",
        "from": {"model": declined},
        "to": {"model": serving},
        "trigger": {"type": "refusal", "category": category},
    }
