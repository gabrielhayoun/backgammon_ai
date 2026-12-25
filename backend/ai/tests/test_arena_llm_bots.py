"""The arena's LLM bots: one for each model, refused unless they can be priced."""

import asyncio
import random

import pytest
from ai_test_claude import (
    ARENA,
    PLACEHOLDER_KEY,
    LastPlayClaude,
    request_for,
)
from ai_test_matches import awaiting_play
from ai_test_openai import PLACEHOLDER_OPENAI_KEY

from backgammon_ai.arena.errors import SpendLimitReachedError
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_bots import SPECS, LlmBotSpec, build_agent, installed
from backgammon_ai.arena.recording import CallCollector
from backgammon_ai.arena.registry import REGISTRY, AgentBot
from backgammon_ai.arena.spend import SpendLedger
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm import ClaudeAgent, LlmAgent, OpenAIAgent, price_of

OPENING = request_for(awaiting_play(ARENA))
SOURCE = random.Random(0)  # noqa: S311 - not a secret
KEYS = {
    "BG_ANTHROPIC_API_KEY": PLACEHOLDER_KEY,
    "BG_OPENAI_API_KEY": PLACEHOLDER_OPENAI_KEY,
}


def spec(name: str) -> LlmBotSpec:
    """Return the bot's spec."""
    return next(spec for spec in SPECS if spec.name == name)


def test_every_bot_names_its_model_and_every_fixed_model_has_a_price() -> None:
    models = {spec.name: spec.model for spec in SPECS}

    assert models == {
        "claude": None,
        "claude-opus-5-5": "claude-opus-5-5",
        "claude-sonnet-5-5": "claude-sonnet-5-5",
        "claude-haiku-5-5": "claude-haiku-5-5",
        "claude-fable-5-2": "claude-fable-5-2",
        "chatgpt": None,
        "gpt-6-3-astra": "gpt-6.3-astra",
        "gpt-6-luna": "gpt-6-luna",
    }
    for model in models.values():
        if model is not None:
            assert price_of(model).input > 0


def test_every_bot_is_in_the_registry_as_an_agent_bot_that_can_be_measured() -> None:
    for item in SPECS:
        bot = REGISTRY.get(item.name)

        assert isinstance(bot, AgentBot)
        assert bot.instrumented is not None
        assert bot.summary == item.summary
        assert installed(item)


@pytest.mark.parametrize("item", SPECS, ids=lambda item: item.name)
def test_a_bot_without_its_key_says_which_variable_to_set(item: LlmBotSpec) -> None:
    variable = (
        "BG_ANTHROPIC_API_KEY" if item.provider == "claude" else "BG_OPENAI_API_KEY"
    )

    with pytest.raises(InvalidConfigurationError, match=f"set {variable}"):
        build_agent(item, SOURCE, environ={})


@pytest.mark.parametrize(
    ("name", "switch"),
    [
        ("claude-haiku-5-5", "BG_CLAUDE_KILL_SWITCH"),
        ("gpt-6-luna", "BG_OPENAI_KILL_SWITCH"),
    ],
)
def test_a_bot_whose_kill_switch_is_on_says_so(name: str, switch: str) -> None:
    with pytest.raises(InvalidConfigurationError, match=switch):
        build_agent(spec(name), SOURCE, environ={**KEYS, switch: "true"})


def test_a_fixed_bot_asks_its_model_whatever_the_variable_says() -> None:
    environ = {
        **KEYS,
        "BG_CLAUDE_MODEL": "claude-opus-5-5",
        "BG_CLAUDE_DIFFICULTY": "hard",
    }

    agent = build_agent(spec("claude-haiku-5-5"), SOURCE, environ=environ)

    assert isinstance(agent, ClaudeAgent)
    assert (agent.settings.model, agent.settings.effort) == ("claude-haiku-5-5", "high")


def test_the_generic_bots_ask_the_model_their_variable_names() -> None:
    environ = {
        **KEYS,
        "BG_OPENAI_MODEL": "gpt-6-luna",
        "BG_CLAUDE_MODEL": "claude-sonnet-5-5",
    }

    chatgpt = build_agent(spec("chatgpt"), SOURCE, environ=environ)
    claude = build_agent(spec("claude"), SOURCE, environ=environ)

    assert isinstance(chatgpt, OpenAIAgent)
    assert chatgpt.settings.model == "gpt-6-luna"
    assert isinstance(claude, ClaudeAgent)
    assert claude.settings.model == "claude-sonnet-5-5"


@pytest.mark.parametrize(
    ("name", "variable"),
    [("claude", "BG_CLAUDE_MODEL"), ("chatgpt", "BG_OPENAI_MODEL")],
)
def test_a_model_with_no_price_is_refused_so_no_run_spends_unmeasured_money(
    name: str, variable: str
) -> None:
    environ = {**KEYS, variable: "some-model-9"}

    with pytest.raises(InvalidConfigurationError, match="no price is set") as error:
        build_agent(spec(name), SOURCE, environ=environ)

    assert "some-model-9" in str(error.value)
    assert PLACEHOLDER_KEY not in str(error.value)


def test_an_invalid_difficulty_is_refused_by_name() -> None:
    with pytest.raises(InvalidConfigurationError, match="BG_OPENAI_DIFFICULTY"):
        build_agent(
            spec("gpt-6-luna"), SOURCE, environ={**KEYS, "BG_OPENAI_DIFFICULTY": "x"}
        )


def test_a_measured_bot_reports_each_call_charges_it_and_stops_at_the_cap() -> None:
    ledger = SpendLedger(0.01)
    collector = CallCollector()
    agent = build_agent(
        spec("claude-haiku-5-5"),
        SOURCE,
        Instruments(collector=collector, ledger=ledger),
        environ=KEYS,
    )
    assert isinstance(agent, LlmAgent)
    agent.client = LastPlayClaude()

    asyncio.run(agent.decide(OPENING))

    (call,) = collector.drain()
    assert call.model == "claude-opus-5-5"  # what the fake client's reply says
    assert call.requested == "claude-haiku-5-5"
    assert call.comment == "Last but not least."
    assert call.cost_usd is not None
    assert call.spent_usd == pytest.approx(ledger.spent_usd)
    assert ledger.spent_usd == pytest.approx(call.cost_usd)
    ledger.charge(1.0)
    with pytest.raises(SpendLimitReachedError):
        asyncio.run(agent.decide(OPENING))
    assert collector.drain() == []


def test_a_measured_bot_without_a_ledger_still_reports_its_calls() -> None:
    collector = CallCollector()
    agent = build_agent(
        spec("gpt-6-luna"), SOURCE, Instruments(collector=collector), environ=KEYS
    )
    assert isinstance(agent, LlmAgent)
    agent.client = LastPlayClaude(time_out_every=1)

    asyncio.run(agent.decide(OPENING))

    (call,) = collector.drain()
    assert (call.fallback, call.spent_usd, call.cost_usd) == ("timeout", None, None)
    assert (call.input_tokens, call.output_tokens) == (0, 0)
