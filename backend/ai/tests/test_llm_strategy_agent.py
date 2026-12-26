"""The strategy option of the LLM agent (BG-86): what each mode puts in the prompt.

Every test uses an in-memory client (``ai_test_claude``): no call leaves the process.
"""

import asyncio

from ai_test_claude import (
    ARENA,
    PLACEHOLDER_KEY,
    ScriptedClaude,
    answer_text,
    listed_plays,
    play_request,
    reply,
    request_for,
)
from ai_test_matches import awaiting_play, single_play
from ai_test_policies import ScriptedPolicy

from backgammon_ai.decisions import Action
from backgammon_ai.llm.agent import ClaudeAgent, OpenAIAgent
from backgammon_ai.llm.environment import (
    claude_agent_from_environ,
    openai_agent_from_environ,
)
from backgammon_ai.llm.prompt import SYSTEM_PROMPT, decision_message, system_prompt
from backgammon_ai.llm.settings import ClaudeSettings
from backgammon_ai.llm.strategy import Strategy
from backgammon_ai.llm.strategy.corpus import corpus_text
from backgammon_ai.llm.strategy.retriever import NOTES_HEADING, notes_for
from backgammon_engine import Dice, Side, starting_board

OPENING = request_for(awaiting_play(ARENA))
"""White's opening 6-1 in an arena game."""

FALLBACK = ScriptedPolicy(play=-1, cube=Action.DOUBLE, response=Action.DROP)


def ask(strategy: Strategy | None, *, forced: bool = False) -> ScriptedClaude:
    """Run one decision at ``strategy`` against a client that records the request."""
    client = ScriptedClaude(reply(answer_text(0)))
    agent = (
        ClaudeAgent(client, settings=ClaudeSettings(), fallback=FALLBACK)
        if strategy is None
        else ClaudeAgent(
            client, settings=ClaudeSettings(), fallback=FALLBACK, strategy=strategy
        )
    )
    request = request_for(single_play()) if forced else OPENING
    asyncio.run(agent.decide(request))
    return client


def test_none_is_the_default_and_sends_exactly_what_it_always_did() -> None:
    for client in (ask(None), ask("none")):
        (sent,) = client.requests
        assert sent.instructions == SYSTEM_PROMPT
        assert sent.message == decision_message(OPENING)
        assert "Strategy notes" not in sent.instructions + sent.message


def test_none_leaves_the_system_prompt_and_the_message_byte_for_byte() -> None:
    assert system_prompt() is SYSTEM_PROMPT
    assert system_prompt("none") is SYSTEM_PROMPT
    assert decision_message(OPENING, "") == decision_message(OPENING)
    assert decision_message(OPENING).splitlines()[:6] == [
        "Game: money game, without the Jacoby rule.",
        "Cube: 1, in the middle. It cannot be turned in this game.",
        "Your checkers: 24:2 13:5 8:3 6:5. Bar: 0. Borne off: 0. Pip count: 167.",
        "Your opponent's checkers: 19:5 17:3 12:5 1:2. Bar: 0. Borne off: 0. "
        "Pip count: 167.",
        "Dice: 6-1.",
        "Legal plays:",
    ]


def test_rag_puts_the_best_sections_between_the_dice_and_the_legal_plays() -> None:
    (sent,) = ask("rag").requests

    lines = sent.message.splitlines()
    notes = notes_for(OPENING).splitlines()
    assert lines[:5] == decision_message(OPENING).splitlines()[:5]
    assert lines[5 : 5 + len(notes)] == notes
    assert lines[5 + len(notes)] == "Legal plays:"
    assert listed_plays(sent.message) == listed_plays(decision_message(OPENING))
    assert any(line.startswith("- Opening 6-1: Play 13/7 8/7") for line in notes)


def test_rag_adds_a_paragraph_about_the_notes_to_the_system_prompt() -> None:
    (sent,) = ask("rag").requests

    assert sent.instructions.startswith(SYSTEM_PROMPT)
    extra = sent.instructions[len(SYSTEM_PROMPT) :]
    assert extra.startswith("\nStrategy notes\n")
    assert "keyword search" in extra
    assert "advice, not rules" in extra
    assert len(extra) < 800
    assert NOTES_HEADING.startswith("Strategy notes")


def test_primer_puts_the_corpus_in_the_system_prompt_only() -> None:
    (sent,) = ask("primer").requests

    assert sent.instructions == system_prompt("primer")
    assert sent.instructions.startswith(SYSTEM_PROMPT)
    assert sent.instructions.endswith(corpus_text())
    assert "advice, not rules" in sent.instructions
    assert sent.message == decision_message(OPENING)


def test_the_system_prompts_are_frozen_text_the_client_can_cache() -> None:
    for strategy in ("none", "rag", "primer"):
        prompt = system_prompt(strategy)
        assert prompt is system_prompt(strategy)
        assert "{" not in prompt
        assert "}" not in prompt
    assert len(system_prompt("primer")) > 6 * len(SYSTEM_PROMPT)


def test_a_forced_decision_makes_no_call_in_any_mode() -> None:
    for strategy in ("none", "rag", "primer"):
        assert ask(strategy, forced=True).requests == []


def test_the_notes_follow_the_position_of_each_decision() -> None:
    other = play_request(starting_board(), Side.WHITE, Dice(3, 1))

    assert "- Opening 3-1: " in notes_for(other)
    assert notes_for(other) != notes_for(OPENING)


def test_the_factories_pass_the_strategy_to_the_agent() -> None:
    keyed = {"BG_ANTHROPIC_API_KEY": PLACEHOLDER_KEY}

    assert claude_agent_from_environ(keyed).strategy == "none"
    assert claude_agent_from_environ(keyed, strategy="rag").strategy == "rag"
    agent = claude_agent_from_environ(
        keyed, model="claude-haiku-5-5", strategy="primer"
    )
    assert (agent.strategy, agent.settings.model) == ("primer", "claude-haiku-5-5")
    assert openai_agent_from_environ({}).strategy == "none"
    chat = openai_agent_from_environ({}, strategy="rag")
    assert isinstance(chat, OpenAIAgent)
    assert chat.strategy == "rag"
