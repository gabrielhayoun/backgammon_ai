"""The seats of the paid models: guarded, timed and recorded (spec BG-65, U006).

The seat wraps BG-34's real Claude agent over fake clients: the gate runs only before a
call, the switch and the budget make the heuristic bot play with one notice, the
deadline drops a slow call and records it at its bound, and nothing that fails stalls
the seat.
"""

import asyncio
import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import Final, override

import pytest
from ai_test_claude import (
    ARENA,
    ScriptedClaude,
    answer_text,
    play_request,
    reply,
    request_for,
)
from server_builders import run_async
from server_fakes import ManualClock

from backgammon_ai.agent import Agent
from backgammon_ai.decisions import Action, Comment, Decision, DecisionRequest
from backgammon_ai.llm.agent import ClaudeAgent
from backgammon_ai.llm.client import LlmClient, LlmReply, LlmRequest
from backgammon_ai.llm.settings import ClaudeSettings
from backgammon_ai.policies import HeuristicPolicy
from backgammon_ai.policy import policy_decision
from backgammon_engine import (
    Dice,
    GameState,
    MatchState,
    Phase,
    PlayId,
    Side,
    starting_board,
)
from backgammon_server.application import (
    LLM_KILL_SWITCH,
    DailyBudget,
    FallbackNotice,
    KillSwitch,
    LlmGuard,
    LlmUsage,
    MatchId,
    OperatorSetting,
    UsageRecorder,
    UserId,
    is_plain,
)
from backgammon_server.infrastructure.llm import MeteredSeat, StandbySeat, notice_text
from backgammon_server.infrastructure.memory import InMemoryDatabase

NOW: Final = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)
BOT: Final = UserId("bot-claude-opus-5-5")
MATCH: Final = MatchId("m-claude")
BOUND: Final = 0.42
PLAY: Final = play_request(starting_board(), Side.WHITE, Dice(3, 1))
"""White's opening 3-1: a real choice among 16 plays, so the agent calls Claude."""

ROLL: Final = request_for(
    MatchState(
        settings=ARENA,
        phase=Phase.TURN_START,
        game=GameState(board=starting_board(), turn=Side.WHITE),
        game_number=1,
    )
)
"""A roll that the cube cannot turn into a double: forced, so no call."""


class SlowClaude(LlmClient):
    """Answers only after a long time: longer than any test's deadline."""

    @override
    async def ask(self, request: LlmRequest) -> LlmReply:
        await asyncio.sleep(30)
        return reply(answer_text(0))


class Rig:
    """A seat over a fake client, the real guard and recorder, in memory."""

    def __init__(
        self,
        client: LlmClient,
        *,
        limit: float = 1.0,
        deadline: float = 5.0,
        guard: LlmGuard | None = None,
    ) -> None:
        self.database = InMemoryDatabase()
        self.clock = ManualClock(NOW)
        self.budget = DailyBudget(
            usage=self.database.llm_usage, clock=self.clock, limit_usd=limit
        )
        self.guard = guard or LlmGuard(
            switch=KillSwitch(
                settings=self.database.operator_settings,
                clock=self.clock,
                initial=False,
            ),
            budget=self.budget,
        )
        self.recorder = UsageRecorder(usage=self.database.llm_usage, budget=self.budget)
        self.notices: list[FallbackNotice] = []
        self.client = client
        self.gates = 0
        self.seat = MeteredSeat(
            self.agent_for,
            bot_id=BOT,
            match_id=MATCH,
            provider="anthropic",
            model="claude-opus-5-5",
            effort="medium",
            bound_usd=BOUND,
            guard=self.guard,
            recorder=self.recorder,
            deadline=deadline,
            notices=self.notices.append,
            clock=self.clock,
            name="Claude Opus 5.5",
        )

    def agent_for(self, gate: object) -> Agent:
        assert callable(gate)

        def counted() -> None:
            self.gates += 1
            gate()

        return ClaudeAgent(
            self.client,
            settings=ClaudeSettings(),
            fallback=HeuristicPolicy(),
            before_call=counted,
        )

    async def switch(self, *, on: bool) -> None:
        await self.database.operator_settings.put(
            OperatorSetting(
                key=LLM_KILL_SWITCH, value="true" if on else "false", updated_at=NOW
            )
        )

    async def records(self) -> list[LlmUsage]:
        await self.recorder.close()
        totals: list[LlmUsage] = list(self.database.llm_usage._records)
        return totals


def heuristic(request: DecisionRequest) -> Decision:
    return policy_decision(HeuristicPolicy(), request)


def claude_play(play_id: int) -> Decision:
    """Claude's play: the play, with the comment its answer carried."""
    return Decision(
        action=Action.PLAY,
        play_id=PlayId(play_id),
        comment=Comment(kind="comment", text="A sound play."),
    )


def noticed(decision: Decision, text: str) -> Decision:
    """The decision as the seat returns it when it gives its notice with it (BG-66)."""
    return replace(decision, comment=Comment(kind="notice", text=text))


SWITCHED_OFF: Final = (
    "Claude Opus 5.5 is switched off by the operator: the heuristic bot plays for now."
)
BUDGET_SPENT: Final = (
    "Claude Opus 5.5 is resting: the day's budget is spent. The heuristic bot plays "
    "until it recovers."
)
NOT_CONFIGURED: Final = (
    "Claude Opus 5.5 cannot be called on this server: the heuristic bot plays."
)


@run_async
async def test_a_play_with_a_real_choice_goes_through_the_gate_and_stands() -> None:
    rig = Rig(ScriptedClaude(reply(answer_text(2))))

    decision = await rig.seat.decide(PLAY)

    assert decision == claude_play(2)
    assert rig.gates == 1
    assert rig.budget.reserved_usd == 0.0
    assert rig.notices == []


@run_async
async def test_a_decision_that_calls_no_model_never_meets_the_guard() -> None:
    rig = Rig(ScriptedClaude())
    await rig.switch(on=True)

    decision = await rig.seat.decide(ROLL)

    assert decision == Decision(action=Action.ROLL)
    assert (rig.gates, rig.notices) == (0, [])


@run_async
async def test_with_the_switch_on_the_heuristic_bot_plays_and_one_notice_is_given() -> (
    None
):
    client = ScriptedClaude(reply(answer_text(2)))
    rig = Rig(client)
    await rig.switch(on=True)

    first = await rig.seat.decide(PLAY)
    second = await rig.seat.decide(PLAY)

    assert first == noticed(heuristic(PLAY), SWITCHED_OFF)
    assert second == heuristic(PLAY)
    assert second.comment is None
    assert client.requests == []
    assert rig.notices == [
        FallbackNotice(match_id=MATCH, bot_id=BOT, reason="switched_off")
    ]


@run_async
async def test_claude_plays_again_once_the_switch_is_off_and_a_new_notice_follows() -> (
    None
):
    rig = Rig(ScriptedClaude(reply(answer_text(2))))
    await rig.switch(on=True)
    await rig.seat.decide(PLAY)
    await rig.switch(on=False)
    rig.clock.advance(rig.guard.switch._refresh)

    played = await rig.seat.decide(PLAY)
    await rig.switch(on=True)
    rig.clock.advance(rig.guard.switch._refresh)
    again = await rig.seat.decide(PLAY)

    assert played == claude_play(2)
    assert again.comment == Comment(kind="notice", text=SWITCHED_OFF)
    assert [notice.reason for notice in rig.notices] == ["switched_off"] * 2


@run_async
async def test_a_spent_budget_makes_the_heuristic_bot_play_with_a_notice() -> None:
    rig = Rig(ScriptedClaude(reply(answer_text(2))), limit=BOUND - 0.01)

    decision = await rig.seat.decide(PLAY)

    assert decision == noticed(heuristic(PLAY), BUDGET_SPENT)
    assert rig.notices == [
        FallbackNotice(match_id=MATCH, bot_id=BOT, reason="budget_spent")
    ]


@run_async
async def test_a_call_past_the_deadline_is_dropped_and_recorded_at_its_bound(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = Rig(SlowClaude(), deadline=0.05)

    with caplog.at_level(logging.WARNING):
        decision = await rig.seat.decide(PLAY)
    records = await rig.records()

    assert decision == heuristic(PLAY)
    assert [(record.outcome, record.cost_usd) for record in records] == [
        ("deadline", BOUND)
    ]
    assert records[0].match_id == MATCH
    assert (records[0].tokens, records[0].effort) == (None, "medium")
    assert rig.budget.reserved_usd == 0.0
    assert "claude-opus-5-5 did not answer within 0.05 s" in caplog.text


@run_async
async def test_a_call_cancelled_in_flight_is_recorded_and_the_cancel_goes_on() -> None:
    rig = Rig(SlowClaude())
    task = asyncio.create_task(rig.seat.decide(PLAY))
    await asyncio.sleep(0.01)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    records = await rig.records()

    assert [record.outcome for record in records] == ["cancelled"]
    assert rig.budget.reserved_usd == 0.0


@run_async
async def test_a_decision_cancelled_before_any_call_records_nothing() -> None:
    rig = Rig(ScriptedClaude())

    class Waiting(Agent):
        async def decide(self, request: DecisionRequest) -> Decision:
            await asyncio.sleep(30)
            return heuristic(request)

    seat = MeteredSeat(
        lambda _gate: Waiting(),
        bot_id=BOT,
        match_id=MATCH,
        provider="anthropic",
        model="claude-opus-5-5",
        effort=None,
        bound_usd=BOUND,
        guard=rig.guard,
        recorder=rig.recorder,
        deadline=0.05,
        notices=rig.notices.append,
        clock=rig.clock,
    )

    decision = await seat.decide(PLAY)

    assert decision == heuristic(PLAY)
    assert await rig.records() == []


@run_async
async def test_an_agent_that_fails_is_answered_by_the_heuristic_bot(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = Rig(ScriptedClaude())

    class Broken(Agent):
        async def decide(self, request: DecisionRequest) -> Decision:
            del request
            msg = "a bug in the agent"
            raise RuntimeError(msg)

    seat = MeteredSeat(
        lambda _gate: Broken(),
        bot_id=BOT,
        match_id=MATCH,
        provider="anthropic",
        model="claude-opus-5-5",
        effort="low",
        bound_usd=BOUND,
        guard=rig.guard,
        recorder=rig.recorder,
        deadline=5.0,
        notices=rig.notices.append,
        clock=rig.clock,
    )

    with caplog.at_level(logging.ERROR):
        decision = await seat.decide(PLAY)

    assert decision == heuristic(PLAY)
    assert "the agent of claude-opus-5-5 failed" in caplog.text


@run_async
async def test_a_guard_that_cannot_refresh_refuses_and_the_heuristic_bot_plays(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Unreadable(LlmGuard):
        async def refresh(self) -> None:
            msg = "the database does not answer"
            raise ConnectionError(msg)

    database = InMemoryDatabase()
    clock = ManualClock(NOW)
    guard = Unreadable(
        switch=KillSwitch(
            settings=database.operator_settings, clock=clock, initial=False
        ),
        budget=DailyBudget(usage=database.llm_usage, clock=clock, limit_usd=1.0),
    )
    rig = Rig(ScriptedClaude(reply(answer_text(2))), guard=guard)

    with caplog.at_level(logging.ERROR):
        decision = await rig.seat.decide(PLAY)

    assert decision == noticed(heuristic(PLAY), BUDGET_SPENT)
    assert [notice.reason for notice in rig.notices] == ["budget_spent"]
    assert "the guard of claude-opus-5-5 cannot be read" in caplog.text


def test_a_seat_s_deadline_is_a_positive_number_of_seconds() -> None:
    rig = Rig(ScriptedClaude())

    with pytest.raises(ValueError, match="positive number of seconds"):
        MeteredSeat(
            rig.agent_for,
            bot_id=BOT,
            match_id=MATCH,
            provider="anthropic",
            model="claude-opus-5-5",
            effort="medium",
            bound_usd=BOUND,
            guard=rig.guard,
            recorder=rig.recorder,
            deadline=0,
            notices=rig.notices.append,
            clock=rig.clock,
        )


@run_async
async def test_a_standby_seat_plays_the_heuristic_bot_s_moves_with_one_notice() -> None:
    notices: list[FallbackNotice] = []
    seat = StandbySeat(
        bot_id=BOT, match_id=MATCH, notices=notices.append, name="Claude Opus 5.5"
    )

    decisions = [await seat.decide(ROLL), await seat.decide(PLAY)]

    assert decisions == [
        noticed(Decision(action=Action.ROLL), NOT_CONFIGURED),
        heuristic(PLAY),
    ]
    assert notices == [
        FallbackNotice(match_id=MATCH, bot_id=BOT, reason="not_configured")
    ]


@pytest.mark.parametrize("reason", ["switched_off", "budget_spent", "not_configured"])
def test_every_notice_is_a_plain_line_that_fits_the_wire(reason: str) -> None:
    text = notice_text("Claude Opus 5.5", reason)  # type: ignore[arg-type]

    assert is_plain(text)
    assert text.startswith("Claude Opus 5.5 ")


def test_the_seats_name_defaults_to_claude() -> None:
    seat = StandbySeat(bot_id=BOT, match_id=MATCH, notices=lambda _notice: None)

    decision = asyncio.run(seat.decide(ROLL))

    assert decision.comment == Comment(
        kind="notice",
        text="Claude cannot be called on this server: the heuristic bot plays.",
    )
