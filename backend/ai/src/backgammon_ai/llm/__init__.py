"""The LLM opponents: agents that ask Claude or ChatGPT for each play (ADR-014, BG-82).

This package is the ``llm`` extra's: it needs the Anthropic and OpenAI SDKs, which
``pip install "backgammon-ai[llm]"`` installs. Inside the AI package only the arena's
LLM bots (:mod:`backgammon_ai.arena.llm_bots`) import it, and inside it only
:mod:`~backgammon_ai.llm.anthropic_client` imports the Anthropic SDK and
:mod:`~backgammon_ai.llm.openai_client` the OpenAI SDK.

- :class:`LlmAgent` implements the ``Agent`` contract: one API call per play with a
  real choice, and its fallback policy, the heuristic bot, decides everything else and
  every play the model cannot make. :class:`ClaudeAgent` and :class:`OpenAIAgent` are
  the two providers' agents. It reports whether it can play (:class:`Availability`),
  and gives the caller an :class:`LlmCall` per call, with its tokens, latency and cost.
- :class:`ClaudeSettings` and :class:`OpenAISettings` hold the model, the difficulty
  (:class:`Difficulty`), the kill switch and the output cap, read from ``BG_CLAUDE_*``
  and ``BG_OPENAI_*`` variables.
- :mod:`~backgammon_ai.llm.prompt` writes what a call sends, the same for both: the
  cached :data:`SYSTEM_PROMPT` (:func:`system_prompt` adds the strategy's) and
  :func:`decision_message`; :func:`read_choice` reads the answer.
- :mod:`~backgammon_ai.llm.strategy` holds the strategy notes, the retriever and the
  ``none``, ``rag`` and ``primer`` strategies of the agents (BG-86); it imports no SDK.
- :class:`LlmClient` is the agent's port; :class:`AnthropicClaudeClient` and
  :class:`OpenAIResponsesClient` implement it on the SDKs, each with a 60 s timeout
  and one retry.
- :mod:`~backgammon_ai.llm.pricing` holds the price of each model's tokens, and
  :func:`call_cost` prices a call.
- :func:`claude_agent_from_environ` and :func:`openai_agent_from_environ` build the
  agents from the environment: the only code that reads the keys.

Every public name of the modules is importable from here, loaded on first use: the
package imports no module, so :mod:`~backgammon_ai.llm.pricing`,
:mod:`~backgammon_ai.llm.agent` and the other modules that do not speak an SDK import
without either SDK, and a provider's SDK is imported only when its client is. The
package root does not re-export them: importing ``backgammon_ai`` never needs the
extra.

>>> claude_agent_from_environ({"BG_CLAUDE_KILL_SWITCH": "on"}).available
False
"""

from importlib import import_module
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from backgammon_ai.llm.agent import (
        Availability,
        ClaudeAgent,
        FallbackReason,
        LlmAgent,
        LlmCall,
        OpenAIAgent,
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
        LlmClient,
        LlmReply,
        LlmRequest,
        TokenUsage,
    )
    from backgammon_ai.llm.environment import (
        claude_agent_from_environ,
        client_from_environ,
        openai_agent_from_environ,
        openai_client_from_environ,
    )
    from backgammon_ai.llm.errors import (
        InvalidReplyError,
        LlmCallError,
        LlmError,
        LlmTimeoutError,
    )
    from backgammon_ai.llm.openai_client import (
        SCHEMA_NAME,
        OpenAIResponsesClient,
        openai_client,
    )
    from backgammon_ai.llm.pricing import (
        PRICES,
        PRICES_DATED,
        ModelPrice,
        UnknownPriceError,
        call_cost,
        cost_usd,
        price_of,
    )
    from backgammon_ai.llm.prompt import (
        ADVICE_PLAYS,
        SYSTEM_PROMPT,
        advice_text,
        decision_message,
        examples_text,
        reply_schema,
        system_prompt,
    )
    from backgammon_ai.llm.reply import MAX_COMMENT_LENGTH, Choice, read_choice
    from backgammon_ai.llm.settings import (
        API_KEY_VARIABLE,
        DEFAULT_MODEL,
        DIFFICULTY_VARIABLE,
        KILL_SWITCH_VARIABLE,
        MAX_TOKENS,
        MODEL_VARIABLE,
        OPENAI_API_KEY_VARIABLE,
        OPENAI_DEFAULT_MODEL,
        OPENAI_DIFFICULTY_VARIABLE,
        OPENAI_KILL_SWITCH_VARIABLE,
        OPENAI_MODEL_VARIABLE,
        ClaudeSettings,
        Difficulty,
        Effort,
        LlmSettings,
        OpenAISettings,
    )
    from backgammon_ai.llm.strategy import (
        STRATEGIES,
        ExternalCorpus,
        Strategy,
        load_external_corpus,
        parse_strategy,
    )

_HOME: Final = {
    "ADVICE_PLAYS": "prompt",
    "API_KEY_VARIABLE": "settings",
    "AnthropicClaudeClient": "anthropic_client",
    "Availability": "agent",
    "Choice": "reply",
    "ClaudeAgent": "agent",
    "ExternalCorpus": "strategy",
    "ClaudeSettings": "settings",
    "DEFAULT_MODEL": "settings",
    "DIFFICULTY_VARIABLE": "settings",
    "Difficulty": "settings",
    "Effort": "settings",
    "FallbackReason": "agent",
    "HttpClient": "anthropic_client",
    "InvalidReplyError": "errors",
    "KILL_SWITCH_VARIABLE": "settings",
    "LlmAgent": "agent",
    "LlmCall": "agent",
    "LlmCallError": "errors",
    "LlmClient": "client",
    "LlmError": "errors",
    "LlmReply": "client",
    "LlmRequest": "client",
    "LlmSettings": "settings",
    "LlmTimeoutError": "errors",
    "MAX_COMMENT_LENGTH": "reply",
    "MAX_TOKENS": "settings",
    "MODEL_VARIABLE": "settings",
    "ModelPrice": "pricing",
    "OPENAI_API_KEY_VARIABLE": "settings",
    "OPENAI_DEFAULT_MODEL": "settings",
    "OPENAI_DIFFICULTY_VARIABLE": "settings",
    "OPENAI_KILL_SWITCH_VARIABLE": "settings",
    "OPENAI_MODEL_VARIABLE": "settings",
    "OpenAIAgent": "agent",
    "OpenAIResponsesClient": "openai_client",
    "OpenAISettings": "settings",
    "PRICES": "pricing",
    "PRICES_DATED": "pricing",
    "REFUSAL_FALLBACK_BETA": "anthropic_client",
    "RETRIES": "anthropic_client",
    "SCHEMA_NAME": "openai_client",
    "STRATEGIES": "strategy",
    "SYSTEM_PROMPT": "prompt",
    "TIMEOUT": "anthropic_client",
    "Strategy": "strategy",
    "TokenUsage": "client",
    "UnknownPriceError": "pricing",
    "anthropic_client": "anthropic_client",
    "call_cost": "pricing",
    "claude_agent_from_environ": "environment",
    "client_from_environ": "environment",
    "cost_usd": "pricing",
    "advice_text": "prompt",
    "decision_message": "prompt",
    "examples_text": "prompt",
    "load_external_corpus": "strategy",
    "openai_agent_from_environ": "environment",
    "openai_client": "openai_client",
    "openai_client_from_environ": "environment",
    "parse_strategy": "strategy",
    "price_of": "pricing",
    "read_choice": "reply",
    "reply_schema": "prompt",
    "system_prompt": "prompt",
}
"""The module each public name lives in: names found by the first module that lists
them, so ``RETRIES``, ``TIMEOUT`` and ``HttpClient`` are the Anthropic adapter's."""


def __getattr__(name: str) -> object:
    """Load the module of a public name the first time it is asked for."""
    module = _HOME.get(name)
    if module is None:
        msg = f"module {__name__!r} has no attribute {name!r}"
        raise AttributeError(msg)
    value = getattr(import_module(f"{__name__}.{module}"), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """List the public names, loaded or not."""
    return sorted(__all__)


__all__ = [
    "ADVICE_PLAYS",
    "API_KEY_VARIABLE",
    "DEFAULT_MODEL",
    "DIFFICULTY_VARIABLE",
    "KILL_SWITCH_VARIABLE",
    "MAX_COMMENT_LENGTH",
    "MAX_TOKENS",
    "MODEL_VARIABLE",
    "OPENAI_API_KEY_VARIABLE",
    "OPENAI_DEFAULT_MODEL",
    "OPENAI_DIFFICULTY_VARIABLE",
    "OPENAI_KILL_SWITCH_VARIABLE",
    "OPENAI_MODEL_VARIABLE",
    "PRICES",
    "PRICES_DATED",
    "REFUSAL_FALLBACK_BETA",
    "RETRIES",
    "SCHEMA_NAME",
    "STRATEGIES",
    "SYSTEM_PROMPT",
    "TIMEOUT",
    "AnthropicClaudeClient",
    "Availability",
    "Choice",
    "ClaudeAgent",
    "ClaudeSettings",
    "Difficulty",
    "Effort",
    "ExternalCorpus",
    "FallbackReason",
    "HttpClient",
    "InvalidReplyError",
    "LlmAgent",
    "LlmCall",
    "LlmCallError",
    "LlmClient",
    "LlmError",
    "LlmReply",
    "LlmRequest",
    "LlmSettings",
    "LlmTimeoutError",
    "ModelPrice",
    "OpenAIAgent",
    "OpenAIResponsesClient",
    "OpenAISettings",
    "Strategy",
    "TokenUsage",
    "UnknownPriceError",
    "advice_text",
    "anthropic_client",
    "call_cost",
    "claude_agent_from_environ",
    "client_from_environ",
    "cost_usd",
    "decision_message",
    "examples_text",
    "load_external_corpus",
    "openai_agent_from_environ",
    "openai_client",
    "openai_client_from_environ",
    "parse_strategy",
    "price_of",
    "read_choice",
    "reply_schema",
    "system_prompt",
]
