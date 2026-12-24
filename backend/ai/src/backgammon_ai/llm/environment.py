"""Building the Claude agent from the environment: the only code that reads the key.

The agent never reads the environment itself (ADR-014). Whoever seats it, the arena's
registry today and the server's composition root in M5, calls
:func:`claude_agent_from_environ`, which reads:

- ``BG_ANTHROPIC_API_KEY``, through :func:`client_from_environ`: with a key, a client
  on the Anthropic SDK; without one, no client, and the agent is unavailable;
- ``BG_CLAUDE_MODEL``, ``BG_CLAUDE_DIFFICULTY`` and ``BG_CLAUDE_KILL_SWITCH``, through
  :meth:`~backgammon_ai.llm.settings.ClaudeSettings.from_environ`;

and gives the agent the heuristic bot as its fallback.

>>> claude_agent_from_environ({}).availability
<Availability.NO_API_KEY: 'no_api_key'>
"""

from collections.abc import Callable, Mapping

from backgammon_ai.llm.agent import ClaudeAgent, ClaudeCall
from backgammon_ai.llm.anthropic_client import (
    AnthropicClaudeClient,
    HttpClient,
    anthropic_client,
)
from backgammon_ai.llm.settings import API_KEY_VARIABLE, ClaudeSettings
from backgammon_ai.policies import HeuristicPolicy

__all__ = ["claude_agent_from_environ", "client_from_environ"]


def client_from_environ(
    environ: Mapping[str, str], *, http_client: HttpClient | None = None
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


def claude_agent_from_environ(
    environ: Mapping[str, str],
    *,
    on_call: Callable[[ClaudeCall], None] | None = None,
    http_client: HttpClient | None = None,
) -> ClaudeAgent:
    """Build the Claude agent from environment variables, with the heuristic fallback.

    :param environ: The variables, such as :data:`os.environ`.
    :param on_call: Called with each call's record; see
        :class:`~backgammon_ai.llm.agent.ClaudeAgent`.
    :param http_client: The HTTP client the SDK sends through; the SDK's own by
        default.
    :return: The agent; unavailable without a key or with the kill switch on.
    :raises InvalidConfigurationError: If a setting's variable holds an invalid
        value; the message names it.
    """
    settings = ClaudeSettings.from_environ(environ)
    return ClaudeAgent(
        client_from_environ(environ, http_client=http_client),
        settings=settings,
        fallback=HeuristicPolicy(),
        on_call=on_call,
    )
