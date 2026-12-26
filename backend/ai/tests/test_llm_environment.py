"""Building the Claude agent from the environment, and running it without a network.

The end-to-end tests build the agent as the arena and M5 will, from environment
variables, with a placeholder key, and give the SDK a fake transport: the real SDK
runs, and nothing leaves the process.
"""

import asyncio
import os

import pytest
from ai_test_claude import (
    ARENA,
    PLACEHOLDER_KEY,
    FakeMessagesApi,
    answer_text,
    answering,
    message,
    request_for,
    text_block,
    thinking_block,
    timing_out,
)
from ai_test_matches import awaiting_play
from ai_test_openai import (
    PLACEHOLDER_OPENAI_KEY,
    FakeResponsesApi,
    refusal_item,
    response_body,
    text_item,
)

from backgammon_ai.decisions import Action, Comment
from backgammon_ai.llm.agent import Availability, FallbackReason, LlmCall
from backgammon_ai.llm.anthropic_client import AnthropicClaudeClient
from backgammon_ai.llm.environment import (
    claude_agent_from_environ,
    client_from_environ,
    openai_agent_from_environ,
    openai_client_from_environ,
)
from backgammon_ai.llm.openai_client import OpenAIResponsesClient
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message
from backgammon_ai.llm.settings import ClaudeSettings, Difficulty, OpenAISettings
from backgammon_ai.policies import HeuristicPolicy
from backgammon_ai.policy import policy_decision
from backgammon_engine import PlayId

KEY = {"BG_ANTHROPIC_API_KEY": PLACEHOLDER_KEY}
"""An environment with a key: a placeholder only ever handed to fake transports."""

OPENING = request_for(awaiting_play(ARENA))
"""White's opening 6-1 in an arena game: ten plays."""


def test_the_tests_run_without_the_key_and_with_the_sdk_pointed_nowhere() -> None:
    assert "BG_ANTHROPIC_API_KEY" not in os.environ
    assert os.environ["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:9"


@pytest.mark.parametrize("environ", [{}, {"BG_ANTHROPIC_API_KEY": "  "}])
def test_no_key_gives_no_client(environ: dict[str, str]) -> None:
    assert client_from_environ(environ) is None


def test_a_key_gives_a_client_on_the_sdk() -> None:
    client = client_from_environ({"BG_ANTHROPIC_API_KEY": f" {PLACEHOLDER_KEY} "})

    assert isinstance(client, AnthropicClaudeClient)
    assert client.client.api_key == PLACEHOLDER_KEY


@pytest.mark.parametrize(
    ("environ", "availability"),
    [
        ({}, Availability.NO_API_KEY),
        (KEY, Availability.AVAILABLE),
        ({**KEY, "BG_CLAUDE_KILL_SWITCH": "true"}, Availability.SWITCHED_OFF),
        ({"BG_CLAUDE_KILL_SWITCH": "true"}, Availability.SWITCHED_OFF),
    ],
    ids=["no-key", "key", "switched-off", "switched-off-without-key"],
)
def test_the_agent_from_the_environment_is_available_as_the_key_and_switch_say(
    environ: dict[str, str], availability: Availability
) -> None:
    agent = claude_agent_from_environ(environ)

    assert agent.availability is availability
    assert isinstance(agent.fallback, HeuristicPolicy)


def test_the_agent_takes_its_settings_from_the_variables() -> None:
    environ = {
        **KEY,
        "BG_CLAUDE_MODEL": "claude-sonnet-5-5",
        "BG_CLAUDE_DIFFICULTY": "easy",
    }

    agent = claude_agent_from_environ(environ)

    assert agent.settings == ClaudeSettings(
        model="claude-sonnet-5-5", difficulty=Difficulty.EASY
    )


def test_end_to_end_the_wire_carries_the_cached_prompt_and_the_effort() -> None:
    calls: list[LlmCall] = []
    body = message(thinking_block(), text_block(answer_text(7, "Bar point made.")))
    api = FakeMessagesApi(answering(body))
    agent = claude_agent_from_environ(
        {**KEY, "BG_CLAUDE_DIFFICULTY": "hard"},
        on_call=calls.append,
        http_client=api.http_client(),
    )

    decision = asyncio.run(agent.decide(OPENING))

    assert (decision.action, decision.play_id) == (Action.PLAY, PlayId(7))
    assert decision.comment == Comment(kind="comment", text="Bar point made.")
    sent = api.body()
    assert isinstance(sent, dict)
    assert sent["system"] == [
        {
            "type": "text",
            "text": SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        }
    ]
    assert sent["messages"] == [{"role": "user", "content": decision_message(OPENING)}]
    assert sent["output_config"]["effort"] == "high"
    assert calls[0].comment == "Bar point made."


def test_end_to_end_a_timeout_after_the_retry_plays_the_heuristic_move() -> None:
    calls: list[LlmCall] = []
    api = FakeMessagesApi(timing_out, timing_out)
    agent = claude_agent_from_environ(
        KEY, on_call=calls.append, http_client=api.http_client()
    )

    decision = asyncio.run(agent.decide(OPENING))

    assert decision == policy_decision(HeuristicPolicy(), OPENING)
    assert len(api.requests) == 2
    assert [call.fallback for call in calls] == [FallbackReason.TIMEOUT]


OPENAI_KEY = {"BG_OPENAI_API_KEY": PLACEHOLDER_OPENAI_KEY}
"""An environment with OpenAI's key: a placeholder handed to fake transports only."""


def test_the_tests_run_without_openais_key_and_with_its_sdk_pointed_nowhere() -> None:
    assert "BG_OPENAI_API_KEY" not in os.environ
    assert os.environ["OPENAI_BASE_URL"] == "http://127.0.0.1:9/v1"


@pytest.mark.parametrize("environ", [{}, {"BG_OPENAI_API_KEY": "  "}])
def test_no_openai_key_gives_no_client(environ: dict[str, str]) -> None:
    assert openai_client_from_environ(environ) is None


def test_an_openai_key_gives_a_client_on_the_sdk() -> None:
    client = openai_client_from_environ(
        {"BG_OPENAI_API_KEY": f" {PLACEHOLDER_OPENAI_KEY} "}
    )

    assert isinstance(client, OpenAIResponsesClient)
    assert client.client.api_key == PLACEHOLDER_OPENAI_KEY


@pytest.mark.parametrize(
    ("environ", "availability"),
    [
        ({}, Availability.NO_API_KEY),
        (OPENAI_KEY, Availability.AVAILABLE),
        ({**OPENAI_KEY, "BG_OPENAI_KILL_SWITCH": "true"}, Availability.SWITCHED_OFF),
        # The Claude key and switch are not the ChatGPT agent's.
        ({**KEY, "BG_CLAUDE_KILL_SWITCH": "true"}, Availability.NO_API_KEY),
    ],
    ids=["no-key", "key", "switched-off", "claudes-variables"],
)
def test_the_chatgpt_agent_is_available_as_its_own_key_and_switch_say(
    environ: dict[str, str], availability: Availability
) -> None:
    agent = openai_agent_from_environ(environ)

    assert agent.availability is availability
    assert isinstance(agent.fallback, HeuristicPolicy)


def test_a_model_given_replaces_the_one_the_variable_names() -> None:
    environ = {"BG_OPENAI_MODEL": "gpt-6.2-sol", "BG_OPENAI_DIFFICULTY": "hard"}

    agent = openai_agent_from_environ(environ, model="gpt-6-luna")
    claude = claude_agent_from_environ(
        {"BG_CLAUDE_MODEL": "x"}, model="claude-haiku-5-5"
    )

    assert agent.settings == OpenAISettings(
        model="gpt-6-luna", difficulty=Difficulty.HARD
    )
    assert claude.settings == ClaudeSettings(model="claude-haiku-5-5")


def test_end_to_end_chatgpt_asks_the_responses_api_and_its_play_stands() -> None:
    calls: list[LlmCall] = []
    body = response_body(text_item(answer_text(7, "Bar point made.")))
    api = FakeResponsesApi(answering(body))
    agent = openai_agent_from_environ(
        {**OPENAI_KEY, "BG_OPENAI_DIFFICULTY": "hard"},
        on_call=calls.append,
        http_client=api.openai_http_client(),
        model="gpt-6-luna",
    )

    decision = asyncio.run(agent.decide(OPENING))

    assert (decision.action, decision.play_id) == (Action.PLAY, PlayId(7))
    assert decision.comment == Comment(kind="comment", text="Bar point made.")
    sent = api.body()
    assert isinstance(sent, dict)
    assert sent["model"] == "gpt-6-luna"
    assert sent["instructions"] == SYSTEM_PROMPT
    assert sent["input"] == decision_message(OPENING)
    assert sent["reasoning"] == {"effort": "high"}
    (call,) = calls
    assert (call.comment, call.fallback) == ("Bar point made.", None)
    assert call.cost_usd is not None
    assert call.cost_usd > 0


def test_end_to_end_a_refusal_plays_the_heuristic_move() -> None:
    calls: list[LlmCall] = []
    api = FakeResponsesApi(answering(response_body(refusal_item())))
    agent = openai_agent_from_environ(
        OPENAI_KEY, on_call=calls.append, http_client=api.openai_http_client()
    )

    decision = asyncio.run(agent.decide(OPENING))

    assert decision == policy_decision(HeuristicPolicy(), OPENING)
    assert [call.fallback for call in calls] == [FallbackReason.REFUSAL]
