"""The Claude opponent: an agent that asks Claude for each play (BG-34, ADR-014).

This package is the ``llm`` extra's: it needs the Anthropic SDK, which
``pip install "backgammon-ai[llm]"`` installs. Inside the AI package only the arena's
registry imports it, and inside it only :mod:`~backgammon_ai.llm.anthropic_client`
imports the SDK.

- :class:`ClaudeAgent` implements the ``Agent`` contract: one Messages API call per
  play with a real choice, and its fallback policy, the heuristic bot, decides
  everything else and every play Claude cannot make. It reports whether it can play
  (:class:`Availability`), and gives the caller a :class:`ClaudeCall` per call, with
  its tokens.
- :class:`ClaudeSettings` holds the model, the difficulty (:class:`Difficulty`), the
  kill switch and the output cap, read from ``BG_CLAUDE_*`` variables.
- :mod:`~backgammon_ai.llm.prompt` writes what a call sends: the cached
  :data:`SYSTEM_PROMPT` and :func:`decision_message`; :func:`read_choice` reads the
  answer.
- :class:`ClaudeClient` is the agent's port, and :class:`AnthropicClaudeClient` its
  implementation on the SDK, with a 60 s timeout, one retry and the server-side
  refusal fallback.
- :func:`claude_agent_from_environ` builds the agent from the environment: the only
  code that reads ``BG_ANTHROPIC_API_KEY``.

Every public name of the modules is importable from here. The package root does not
re-export them: importing ``backgammon_ai`` never needs the extra.

>>> claude_agent_from_environ({"BG_CLAUDE_KILL_SWITCH": "on"}).available
False
"""

from backgammon_ai.llm.agent import (
    Availability,
    ClaudeAgent,
    ClaudeCall,
    FallbackReason,
)
from backgammon_ai.llm.anthropic_client import (
    REFUSAL_FALLBACK_BETA,
    RETRIES,
    TIMEOUT,
    AnthropicClaudeClient,
    HttpClient,
    anthropic_client,
)
from backgammon_ai.llm.client import (
    ClaudeClient,
    ClaudeReply,
    ClaudeRequest,
    TokenUsage,
)
from backgammon_ai.llm.environment import (
    claude_agent_from_environ,
    client_from_environ,
)
from backgammon_ai.llm.errors import (
    ClaudeCallError,
    ClaudeError,
    ClaudeTimeoutError,
    InvalidReplyError,
)
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message, reply_schema
from backgammon_ai.llm.reply import MAX_COMMENT_LENGTH, Choice, read_choice
from backgammon_ai.llm.settings import (
    API_KEY_VARIABLE,
    DEFAULT_MODEL,
    DIFFICULTY_VARIABLE,
    KILL_SWITCH_VARIABLE,
    MAX_TOKENS,
    MODEL_VARIABLE,
    ClaudeSettings,
    Difficulty,
    Effort,
)

__all__ = [
    "API_KEY_VARIABLE",
    "DEFAULT_MODEL",
    "DIFFICULTY_VARIABLE",
    "KILL_SWITCH_VARIABLE",
    "MAX_COMMENT_LENGTH",
    "MAX_TOKENS",
    "MODEL_VARIABLE",
    "REFUSAL_FALLBACK_BETA",
    "RETRIES",
    "SYSTEM_PROMPT",
    "TIMEOUT",
    "AnthropicClaudeClient",
    "Availability",
    "Choice",
    "ClaudeAgent",
    "ClaudeCall",
    "ClaudeCallError",
    "ClaudeClient",
    "ClaudeError",
    "ClaudeReply",
    "ClaudeRequest",
    "ClaudeSettings",
    "ClaudeTimeoutError",
    "Difficulty",
    "Effort",
    "FallbackReason",
    "HttpClient",
    "InvalidReplyError",
    "TokenUsage",
    "anthropic_client",
    "claude_agent_from_environ",
    "client_from_environ",
    "decision_message",
    "read_choice",
    "reply_schema",
]
