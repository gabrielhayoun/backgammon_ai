"""Building the LLM agents from the environment: the only code that reads the keys.

The agents never read the environment themselves (ADR-014). Whoever seats them, the
arena's LLM bots today and the server's composition root in M5, calls
:func:`claude_agent_from_environ` or :func:`openai_agent_from_environ`, which read:

- the provider's key, ``BG_ANTHROPIC_API_KEY`` or ``BG_OPENAI_API_KEY``, through
  :func:`client_from_environ` or :func:`openai_client_from_environ`: with a key, a
  client on the provider's SDK; without one, no client, and the agent is unavailable;
- the provider's model, difficulty and kill switch (``BG_CLAUDE_*``, ``BG_OPENAI_*``),
  through :meth:`~backgammon_ai.llm.settings.ClaudeSettings.from_environ` and
  :meth:`~backgammon_ai.llm.settings.OpenAISettings.from_environ`;

and give the agent the heuristic bot as its fallback. A key is never logged, never in
an error message and never kept in a setting.

>>> claude_agent_from_environ({}).availability
<Availability.NO_API_KEY: 'no_api_key'>
>>> openai_agent_from_environ({}).availability
<Availability.NO_API_KEY: 'no_api_key'>
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from backgammon_ai.advice import Advisor, ExampleSource
from backgammon_ai.llm.agent import ClaudeAgent, LlmCall, OpenAIAgent
from backgammon_ai.llm.anthropic_client import AnthropicClaudeClient, anthropic_client
from backgammon_ai.llm.anthropic_client import HttpClient as AnthropicHttpClient
from backgammon_ai.llm.openai_client import HttpClient as OpenAIHttpClient
from backgammon_ai.llm.openai_client import OpenAIResponsesClient, openai_client
from backgammon_ai.llm.settings import (
    API_KEY_VARIABLE,
    OPENAI_API_KEY_VARIABLE,
    ClaudeSettings,
    OpenAISettings,
)
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.policies import HeuristicPolicy

__all__ = [
    "claude_agent_from_environ",
    "client_from_environ",
    "openai_agent_from_environ",
    "openai_client_from_environ",
]


def client_from_environ(
    environ: Mapping[str, str],
    *,
    http_client: AnthropicHttpClient | None = None,
) -> AnthropicClaudeClient | None:
    """Build the client from ``BG_ANTHROPIC_API_KEY``, if it holds a key.

    :param environ: The variables, such as :data:`os.environ`.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default.
    :return: A client with a 60 s timeout and one retry, or ``None`` when the
        variable is unset or blank.
    """
    key = environ.get(API_KEY_VARIABLE, "").strip()
    if not key:
        return None
    return anthropic_client(key, http_client=http_client)


def openai_client_from_environ(
    environ: Mapping[str, str],
    *,
    http_client: OpenAIHttpClient | None = None,
) -> OpenAIResponsesClient | None:
    """Build the client from ``BG_OPENAI_API_KEY``, if it holds a key.

    :param environ: The variables, such as :data:`os.environ`.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default.
    :return: A client with a 60 s timeout and one retry, or ``None`` when the
        variable is unset or blank.
    """
    key = environ.get(OPENAI_API_KEY_VARIABLE, "").strip()
    if not key:
        return None
    return openai_client(key, http_client=http_client)


def claude_agent_from_environ(  # noqa: PLR0913 (an agent's parts, all keyword-only)
    environ: Mapping[str, str],
    *,
    on_call: Callable[[LlmCall], None] | None = None,
    before_call: Callable[[], None] | None = None,
    http_client: AnthropicHttpClient | None = None,
    model: str | None = None,
    strategy: Strategy = "none",
    strategy_corpus: Path | None = None,
    advisor: Advisor | None = None,
    examples: ExampleSource | None = None,
) -> ClaudeAgent:
    """Build the Claude agent from environment variables, with the heuristic fallback.

    :param environ: The variables, such as :data:`os.environ`.
    :param on_call: Called with each call's record; see
        :class:`~backgammon_ai.llm.agent.LlmAgent`.
    :param before_call: Called before each call, which it stops by raising.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default.
    :param model: The model to ask, instead of ``BG_CLAUDE_MODEL``'s: the arena's
        bot for one model fixes it.
    :param strategy: The strategy knowledge the prompt holds (BG-86); ``none`` by
        default.
    :param strategy_corpus: The folder of sections ``rag`` looks in instead of the
        packaged notes (BG-90); see :class:`~backgammon_ai.llm.agent.LlmAgent`.
    :param advisor: The engine that ranks the plays for ``advice`` and ``explain``
        (BG-91).
    :param examples: The source of solved positions for ``examples`` (BG-91).
    :return: The agent; unavailable without a key or with the kill switch on.
    :raises InvalidConfigurationError: If a setting's variable holds an invalid
        value; the message names it.
    """
    settings = ClaudeSettings.from_environ(environ)
    if model is not None:
        settings = ClaudeSettings(
            model=model,
            difficulty=settings.difficulty,
            kill_switch=settings.kill_switch,
            max_tokens=settings.max_tokens,
        )
    return ClaudeAgent(
        client_from_environ(environ, http_client=http_client),
        settings=settings,
        fallback=HeuristicPolicy(),
        on_call=on_call,
        before_call=before_call,
        strategy=strategy,
        strategy_corpus=strategy_corpus,
        advisor=advisor,
        examples=examples,
    )


def openai_agent_from_environ(  # noqa: PLR0913 (an agent's parts, all keyword-only)
    environ: Mapping[str, str],
    *,
    on_call: Callable[[LlmCall], None] | None = None,
    before_call: Callable[[], None] | None = None,
    http_client: OpenAIHttpClient | None = None,
    model: str | None = None,
    strategy: Strategy = "none",
    strategy_corpus: Path | None = None,
    advisor: Advisor | None = None,
    examples: ExampleSource | None = None,
) -> OpenAIAgent:
    """Build the ChatGPT agent from environment variables, with the heuristic fallback.

    :param environ: The variables, such as :data:`os.environ`.
    :param on_call: Called with each call's record; see
        :class:`~backgammon_ai.llm.agent.LlmAgent`.
    :param before_call: Called before each call, which it stops by raising.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default.
    :param model: The model to ask, instead of ``BG_OPENAI_MODEL``'s.
    :param strategy: The strategy knowledge the prompt holds (BG-86); ``none`` by
        default.
    :param strategy_corpus: The folder of sections ``rag`` looks in instead of the
        packaged notes (BG-90); see :class:`~backgammon_ai.llm.agent.LlmAgent`.
    :param advisor: The engine that ranks the plays for ``advice`` and ``explain``
        (BG-91).
    :param examples: The source of solved positions for ``examples`` (BG-91).
    :return: The agent; unavailable without a key or with the kill switch on.
    :raises InvalidConfigurationError: If a setting's variable holds an invalid
        value; the message names it.
    """
    settings = OpenAISettings.from_environ(environ)
    if model is not None:
        settings = OpenAISettings(
            model=model,
            difficulty=settings.difficulty,
            kill_switch=settings.kill_switch,
            max_tokens=settings.max_tokens,
        )
    return OpenAIAgent(
        openai_client_from_environ(environ, http_client=http_client),
        settings=settings,
        fallback=HeuristicPolicy(),
        on_call=on_call,
        before_call=before_call,
        strategy=strategy,
        strategy_corpus=strategy_corpus,
        advisor=advisor,
        examples=examples,
    )
