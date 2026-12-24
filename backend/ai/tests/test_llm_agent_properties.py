"""Properties of the Claude agent, on positions Hypothesis draws.

Whatever number a fake client answers, the agent's decision is legal: Claude's play
when the number names one of the plays, the fallback's otherwise.
"""

import asyncio

import strategies
from ai_test_claude import ScriptedClaude, answer_text, play_request, reply
from hypothesis import assume, given
from hypothesis import strategies as st

from backgammon_ai.llm.agent import ClaudeAgent
from backgammon_ai.llm.settings import ClaudeSettings
from backgammon_ai.policies import HeuristicPolicy
from backgammon_ai.policy import policy_decision
from backgammon_engine import Board, Dice, Side

FALLBACK = HeuristicPolicy()


@given(
    position=strategies.positions(),
    dice=strategies.dice_rolls,
    answered=st.integers(min_value=-3, max_value=1_000),
)
def test_every_decision_is_legal_and_claudes_exactly_when_in_range(
    position: tuple[Board, Side], dice: Dice, answered: int
) -> None:
    board, side = position
    request = play_request(board, side, dice)
    assume(len(request.plays) >= 2)
    client = ScriptedClaude(reply(answer_text(answered)))
    agent = ClaudeAgent(client, settings=ClaudeSettings(), fallback=FALLBACK)

    decision = asyncio.run(agent.decide(request))

    assert request.allows(decision)
    if 0 <= answered < len(request.plays):
        assert decision.play_id == answered
    else:
        assert decision == policy_decision(FALLBACK, request)
    assert len(client.requests) == 1
