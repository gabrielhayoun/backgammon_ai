"""The ``claude`` bot in the arena: registered with the extra, refused when unavailable.

The runs that play ``claude`` replace the built-in entry with one on an in-memory
client (``ai_test_claude``): the built-in entry is only ever built here, never asked
to decide, so no test reaches the API.
"""

import io
import random
import subprocess
import sys

import pytest
from ai_test_claude import PLACEHOLDER_KEY, LastPlayClaude

from backgammon_ai.agent import Agent
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.registry import REGISTRY, AgentBot, Registry
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm import (
    ClaudeAgent,
    ClaudeSettings,
    FallbackReason,
    LlmCall,
    LlmClient,
)
from backgammon_ai.model_names import PLIES, bot_name, installed_models
from backgammon_ai.policies import HeuristicPolicy


def run_cli(*argv: str, registry: Registry = REGISTRY) -> tuple[int, str, str]:
    """Run the command with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        list(argv),
        registry=registry,
        stdin=io.StringIO(""),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def with_fake_claude(client: LlmClient, calls: list[LlmCall]) -> Registry:
    """Return the built-in bots, with ``claude`` on ``client`` instead of the API."""

    def build(_source: random.Random) -> Agent:
        """Build the agent on the fake client, recording its calls."""
        return ClaudeAgent(
            client,
            settings=ClaudeSettings(),
            fallback=HeuristicPolicy(),
            on_call=calls.append,
        )

    others = [bot for bot in REGISTRY.bots if bot.name != "claude"]
    fake = AgentBot(name="claude", summary="Claude, on a fake client.", build=build)
    return Registry([*others, fake])


POLICY_BOTS = (
    "random",
    "heuristic",
    "pubeval",
    "heuristic-0ply",
    "heuristic-1ply",
    "heuristic-2ply",
    "td-0ply",
    "td-1ply",
    "td-2ply",
    "td-0ply-baseline",
    "td-1ply-baseline",
    *(bot_name(name, plies) for name in installed_models() for plies in PLIES),
)
"""The built-in policy bots, which come before Claude in the registry: the three bots of
each named TD model (BG-87) come after the ladder's."""


LLM_BOTS = (
    "claude",
    "claude-opus-5-5",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-fable-5-2",
    "chatgpt",
    "gpt-6-3-astra",
    "gpt-6-luna",
)
"""The LLM bots, which come after the policy bots in the registry, `claude` first."""


def test_claude_is_the_first_llm_bot_and_an_agent_bot_after_the_policy_bots() -> None:
    bot = REGISTRY.get("claude")

    assert REGISTRY.names == (*POLICY_BOTS, *LLM_BOTS)
    assert isinstance(bot, AgentBot)
    assert "BG_ANTHROPIC_API_KEY" in bot.summary


def test_the_help_lists_claude() -> None:
    _, output, _ = run_cli("--help")

    assert "  claude " in output
    assert "Asks Claude to choose each play" in output


def test_building_claude_without_a_key_says_which_variable_to_set() -> None:
    with pytest.raises(InvalidConfigurationError, match="set BG_ANTHROPIC_API_KEY"):
        REGISTRY.get("claude").build(random.Random(0))  # noqa: S311


def test_building_claude_with_the_kill_switch_on_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    monkeypatch.setenv("BG_CLAUDE_KILL_SWITCH", "true")

    with pytest.raises(InvalidConfigurationError, match="BG_CLAUDE_KILL_SWITCH"):
        REGISTRY.get("claude").build(random.Random(0))  # noqa: S311


def test_with_a_key_claude_is_built_available_and_is_never_asked_here(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BG_ANTHROPIC_API_KEY", PLACEHOLDER_KEY)
    monkeypatch.setenv("BG_CLAUDE_DIFFICULTY", "easy")

    agent = REGISTRY.get("claude").build(random.Random(0))  # noqa: S311

    assert isinstance(agent, ClaudeAgent)
    assert agent.available
    assert agent.settings.effort == "low"
    assert isinstance(agent.fallback, HeuristicPolicy)


def test_the_command_refuses_claude_without_a_key() -> None:
    status, output, errors = run_cli("claude", "heuristic", "--games", "1")

    assert status == 2
    assert output == ""
    assert errors.startswith("backgammon-arena: error: the claude bot ")
    assert "BG_ANTHROPIC_API_KEY" in errors


def test_claude_plays_heuristic_through_the_command_line_on_a_fake_client() -> None:
    client = LastPlayClaude()
    calls: list[LlmCall] = []

    status, output, _ = run_cli(
        "claude",
        "heuristic",
        "--games",
        "2",
        "--seed",
        "1",
        registry=with_fake_claude(client, calls),
    )

    assert status == 0
    assert output.startswith("claude against heuristic: 2 games from seed 1.\n")
    assert client.requests
    assert len(calls) == len(client.requests)
    assert all(call.fallback is None for call in calls)
    assert all(call.comment == "Last but not least." for call in calls)
    assert {request.effort for request in client.requests} == {"medium"}


def test_a_run_goes_on_when_calls_time_out() -> None:
    client = LastPlayClaude(time_out_every=3)
    calls: list[LlmCall] = []

    status, output, _ = run_cli(
        "claude",
        "heuristic",
        "--games",
        "2",
        "--seed",
        "1",
        registry=with_fake_claude(client, calls),
    )

    assert status == 0
    assert "2 games from seed 1." in output
    reasons = [call.fallback for call in calls]
    assert reasons.count(FallbackReason.TIMEOUT) == len(calls) // 3
    assert reasons.count(None) == len(calls) - len(calls) // 3


def test_without_the_sdk_the_registry_imports_and_lists_no_claude() -> None:
    code = (
        "import sys\n"
        "sys.modules['anthropic'] = None\n"
        "from backgammon_ai.arena.registry import REGISTRY\n"
        "print(' '.join(REGISTRY.names))\n"
    )

    finished = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert tuple(finished.stdout.split()) == (
        *POLICY_BOTS,
        "chatgpt",
        "gpt-6-3-astra",
        "gpt-6-luna",
    )


def test_without_the_openai_sdk_the_claude_bots_stay_and_the_gpt_bots_go() -> None:
    code = (
        "import sys\n"
        "sys.modules['openai'] = None\n"
        "from backgammon_ai.arena.registry import REGISTRY\n"
        "print(' '.join(REGISTRY.names))\n"
    )

    finished = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert tuple(finished.stdout.split()) == (*POLICY_BOTS, *LLM_BOTS[:5])
