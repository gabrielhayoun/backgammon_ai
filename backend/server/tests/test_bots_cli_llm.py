"""The operator's hand on the paid models: ``backgammon-bots llm`` (spec BG-65, I003).

The commands run over an in-memory operator, with captured output: the kill switch off
and on, the status with the day's spend per model, the clean-up, and the refusal
without a database. The server reads the switch from the same store
(``test_claude_wiring``).
"""

import asyncio
from datetime import timedelta

import pytest
from server_builders import NOW
from server_fakes import ManualClock

from backgammon_server.application import (
    LLM_KILL_SWITCH,
    LlmUsage,
    MatchId,
    OperatorSetting,
    TokenCounts,
)
from backgammon_server.bots_cli import LLM_ACTIONS, build_parser, execute, main
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.main import Operator, build_operator

DAY = timedelta(days=1)


class Rig:
    """An operator over memory, with a manual clock."""

    def __init__(self) -> None:
        self.clock = ManualClock(NOW)
        self.database = InMemoryDatabase()
        self.operator: Operator = build_operator(
            database=self.database, clock=self.clock
        )

    def run(self, *argv: str, settings: Settings | None = None) -> int:
        arguments = build_parser().parse_args(argv)
        return asyncio.run(execute(self.operator, arguments, settings))

    def record(
        self,
        *,
        cost: float,
        model: str,
        days_ago: float = 0,
        provider: str = "anthropic",
    ) -> None:
        asyncio.run(
            self.database.llm_usage.add(
                LlmUsage(
                    recorded_at=NOW - days_ago * DAY,
                    provider=provider,
                    model=model,
                    cost_usd=cost,
                    outcome="played",
                    match_id=MatchId("m-1"),
                    effort="medium",
                    tokens=TokenCounts(input=300, output=100),
                )
            )
        )

    def switch(self) -> OperatorSetting | None:
        return asyncio.run(self.database.operator_settings.get(LLM_KILL_SWITCH))


def test_the_actions_are_off_on_status_and_clean_up() -> None:
    assert LLM_ACTIONS == ("off", "on", "status", "clean-up")
    with pytest.raises(SystemExit):
        build_parser().parse_args(["llm", "pause"])


def test_off_turns_the_switch_on_and_says_what_follows(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()

    status = rig.run("llm", "off")

    out = capsys.readouterr().out
    assert status == 0
    assert rig.switch() == OperatorSetting(
        key=LLM_KILL_SWITCH, value="true", updated_at=NOW
    )
    assert "The paid models are off: the kill switch is on." in out
    assert "stops offering Claude and ChatGPT" in out
    assert "fall back to the heuristic bot" in out
    assert "backgammon-bots llm on" in out


def test_on_turns_the_switch_off_within_this_environment_s_budget(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.run("llm", "off")
    rig.clock.advance(timedelta(minutes=2))

    status = rig.run("llm", "on", settings=Settings(llm_daily_budget_usd=25.0))

    out = capsys.readouterr().out
    assert status == 0
    switch = rig.switch()
    assert switch is not None
    assert (switch.value, switch.updated_at) == ("false", NOW + timedelta(minutes=2))
    assert "within the daily budget of $25.00" in out


def test_the_status_shows_the_switch_and_the_day_s_spend_per_model(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.record(cost=0.25, model="claude-opus-5-5")
    rig.record(cost=0.05, model="claude-haiku-5-5")
    rig.record(cost=9.0, model="claude-opus-5-5", days_ago=1)
    rig.run("llm", "off")
    capsys.readouterr()

    status = rig.run("llm", "status")

    lines = capsys.readouterr().out.splitlines()
    assert status == 0
    assert lines == [
        "Kill switch: on (set 2026-12-24 12:00 UTC).",
        "Spent on 2026-12-24 (UTC): $0.3000 of $100.00 (BG_LLM_DAILY_BUDGET_USD here).",
        "    anthropic claude-haiku-5-5: 1 calls, $0.0500",
        "    anthropic claude-opus-5-5: 1 calls, $0.2500",
    ]


def test_the_status_says_when_chatgpt_alone_is_off_in_this_environment(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.record(cost=0.25, model="gpt-6-luna", provider="openai")

    rig.run("llm", "status", settings=Settings(openai_kill_switch=True))

    lines = capsys.readouterr().out.splitlines()
    assert "    openai gpt-6-luna: 1 calls, $0.2500" in lines
    assert lines[-1] == (
        "ChatGPT: off by BG_OPENAI_KILL_SWITCH in this environment, whatever the "
        "switch above says; Claude is not affected."
    )


def test_the_status_says_nothing_of_chatgpt_when_its_own_switch_is_off(
    capsys: pytest.CaptureFixture[str],
) -> None:
    Rig().run("llm", "status", settings=Settings(openai_kill_switch=False))

    assert "ChatGPT" not in capsys.readouterr().out


@pytest.mark.parametrize(("initial", "word"), [(False, "off"), (True, "on")])
def test_a_switch_never_set_goes_by_the_environment(
    capsys: pytest.CaptureFixture[str], initial: bool, word: str
) -> None:
    rig = Rig()

    rig.run("llm", "status", settings=Settings(claude_kill_switch=initial))

    out = capsys.readouterr().out
    assert (
        "Kill switch: not set: the server goes by BG_CLAUDE_KILL_SWITCH, which is "
        f"{word} in this environment."
    ) in out
    assert "Spent on 2026-12-24 (UTC): $0.0000 of $100.00" in out


def test_the_clean_up_removes_the_records_past_the_retention(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    rig.record(cost=0.1, model="claude-opus-5-5", days_ago=91)
    rig.record(cost=0.1, model="claude-opus-5-5", days_ago=89)

    status = rig.run("llm", "clean-up")

    assert status == 0
    assert capsys.readouterr().out == (
        "Removed 1 records of paid calls older than 90 days.\n"
    )


def test_the_commands_need_the_database_the_server_uses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["llm", "off"], environ={})

    assert status == 1
    assert "BG_DATABASE_URL is not set" in capsys.readouterr().err
