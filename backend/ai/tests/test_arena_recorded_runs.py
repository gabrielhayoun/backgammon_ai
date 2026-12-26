"""Recorded runs with LLM bots on fake clients: recording, the spend guard and the keys.

Every LLM bot here is the real one of the arena (``llm_bots.build_agent``), built from
a dotenv file of placeholder keys, with its client replaced by an in-memory one: no
call leaves the process, and nothing here holds a real key.
"""

import io
import json
import logging
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ai_test_claude import PLACEHOLDER_KEY, LastPlayClaude
from ai_test_openai import PLACEHOLDER_OPENAI_KEY

from backgammon_ai.agent import Agent
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.errors import SpendLimitReachedError
from backgammon_ai.arena.instruments import Instruments
from backgammon_ai.arena.llm_bots import SPECS, build_agent
from backgammon_ai.arena.recording import check_session, read_record
from backgammon_ai.arena.registry import REGISTRY, AgentBot, Registry
from backgammon_ai.arena.roundrobin import (
    LLM_WORKERS,
    FixtureStoppedError,
    RoundRobin,
    choose_thread_workers,
    ordered_thread_results,
    run_fixture,
    schedule,
)
from backgammon_ai.arena.roundrobin import _run_in_worker as run_in_worker
from backgammon_ai.arena.spend import DailySpend
from backgammon_ai.decisions import Decision, DecisionRequest
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.llm import LlmAgent
from backgammon_engine import MatchSettings

HAIKU = next(spec for spec in SPECS if spec.name == "claude-haiku-5-5")
LUNA = next(spec for spec in SPECS if spec.name == "gpt-6-luna")

DOTENV = (
    "# the operator's keys, placeholders here\n"
    f"BG_ANTHROPIC_API_KEY={PLACEHOLDER_KEY}\n"
    f"BG_OPENAI_API_KEY={PLACEHOLDER_OPENAI_KEY}\n"
    "UNRELATED=ignored\n"
)
SECRETS = (PLACEHOLDER_KEY, PLACEHOLDER_OPENAI_KEY)


def fake_llm(
    name: str, client: Callable[[], LastPlayClaude] = LastPlayClaude
) -> AgentBot:
    """Return an LLM bot of the arena whose client is in memory."""

    def build(source: object, instruments: Instruments | None = None) -> Agent:
        agent = build_agent(HAIKU, source, instruments)  # type: ignore[arg-type]
        assert isinstance(agent, LlmAgent)
        agent.client = client()
        return agent

    return AgentBot(name=name, summary="A fake.", build=build, instrumented=build)


@pytest.fixture
def dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write a dotenv file of placeholder keys; restore the environment afterwards."""
    for name in ("BG_ANTHROPIC_API_KEY", "BG_OPENAI_API_KEY"):
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    path = tmp_path / "keys.env"
    path.write_text(DOTENV, encoding="utf-8")
    return path


def run(*argv: str, registry: Registry | None = None) -> tuple[int, str, str]:
    """Run the arena with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        list(argv),
        registry=registry or REGISTRY.with_bot(fake_llm("fake")),
        stdin=io.StringIO(),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def options(tmp_path: Path, dotenv: Path, *extra: str) -> list[str]:
    """Return the options every recorded run here shares."""
    return [
        "--env-file",
        str(dotenv),
        "--record",
        str(tmp_path / "rec"),
        "--spend-ledger",
        str(tmp_path / "ledger.json"),
        *extra,
    ]


def record_files(tmp_path: Path) -> list[Path]:
    """Return the record files of a run, in name order."""
    return sorted((tmp_path / "rec").glob("*.jsonl.gz"))


def all_lines(tmp_path: Path) -> list[dict[str, object]]:
    """Return every line of every record file."""
    return [
        dict(line)
        for path in record_files(tmp_path)
        for line in read_record(path).lines
    ]


def test_a_recorded_series_writes_every_game_with_its_calls_and_total(
    tmp_path: Path, dotenv: Path
) -> None:
    status, output, errors = run(
        "fake",
        "heuristic",
        "--games",
        "2",
        "--seed",
        "1",
        *options(tmp_path, dotenv),
    )

    assert status == 0
    assert output.startswith("fake against heuristic: 2 games from seed 1.\n")
    (path,) = record_files(tmp_path)
    assert path.name == "fake-vs-heuristic-seed1-001.jsonl.gz"
    recorded = read_record(path)
    assert recorded.header["kind"] == "series"
    assert recorded.header["bots"] == ["fake", "heuristic"]
    sessions = list(recorded.sessions())
    assert [session["index"] for session, _ in sessions] == [0, 1]
    assert [session["white"] for session, _ in sessions] == ["fake", "heuristic"]
    calls: list[dict[str, Any]] = []
    for _, lines in sessions:
        check_session(recorded.settings, lines)
        assert lines[-1]["complete"] is True
        for line in lines:
            if line["type"] == "step":
                step_calls = line["calls"]
                assert isinstance(step_calls, list)
                calls += step_calls
    assert calls
    assert all(call["fallback"] is None and call["cost_usd"] for call in calls)
    totals = [call["spent_usd"] for call in calls]
    assert totals == sorted(totals)
    assert totals[-1] == pytest.approx(sum(call["cost_usd"] for call in calls))
    assert errors.splitlines()[-1].startswith(f"Spent {totals[-1]:.4f} dollars on ")
    today = DailySpend(tmp_path / "ledger.json", today=lambda: datetime.now(UTC).date())
    assert today.spent_today() == pytest.approx(totals[-1])


def test_a_recorded_series_of_matches_replays_each_match(
    tmp_path: Path, dotenv: Path
) -> None:
    status, _, _ = run(
        "fake",
        "heuristic",
        "--length",
        "1",
        "--games",
        "2",
        "--seed",
        "3",
        *options(tmp_path, dotenv),
    )

    assert status == 0
    recorded = read_record(record_files(tmp_path)[0])
    assert recorded.settings == MatchSettings(
        length=1, crawford=True, jacoby=False, max_cube=1
    )
    for _, lines in recorded.sessions():
        replay = check_session(recorded.settings, lines)
        assert replay.won


def test_a_bot_that_plays_no_llm_is_recorded_without_a_ledger(tmp_path: Path) -> None:
    status, _, errors = run(
        "random",
        "heuristic",
        "--games",
        "2",
        "--seed",
        "1",
        "--record",
        str(tmp_path / "rec"),
    )

    assert status == 0
    assert "Spent" not in errors
    steps = [line for line in all_lines(tmp_path) if line["type"] == "step"]
    assert steps
    assert all(step["calls"] == [] for step in steps)
    ends = [line for line in all_lines(tmp_path) if line["type"] == "end"]
    assert [end["spent_usd"] for end in ends] == [None, None]


def test_the_cap_stops_scheduling_when_another_game_would_pass_it(
    tmp_path: Path, dotenv: Path
) -> None:
    common = ["fake", "heuristic", "--games", "4", "--seed", "1"]
    run(*common, *options(tmp_path, dotenv))
    first_game = next(
        line["spent_usd"] for line in all_lines(tmp_path) if line["type"] == "end"
    )
    assert isinstance(first_game, float)

    other = tmp_path / "second"
    status, output, errors = run(
        *common,
        "--env-file",
        str(dotenv),
        "--record",
        str(other / "rec"),
        "--spend-ledger",
        str(other / "ledger.json"),
        "--max-spend-usd",
        str(first_game * 1.5),
    )

    assert status == 3
    assert "Stopped after 1 complete game of 4." in output
    assert "stopped by the spend cap: no new game starts" in errors
    ends = [
        line
        for path in sorted((other / "rec").glob("*.gz"))
        for line in read_record(path).lines
        if line["type"] == "end"
    ]
    assert [end["complete"] for end in ends] == [True]


def test_the_cap_stops_a_game_in_progress_and_records_it_as_incomplete(
    tmp_path: Path, dotenv: Path
) -> None:
    status, output, errors = run(
        "fake",
        "heuristic",
        "--games",
        "4",
        "--seed",
        "1",
        "--max-spend-usd",
        "0.02",
        *options(tmp_path, dotenv),
    )

    assert status == 3
    assert "No game was completed." in output
    assert "stopped by the spend cap: the spend cap is reached" in errors
    (path,) = record_files(tmp_path)
    ((_, lines),) = read_record(path).sessions()
    assert lines[-1]["complete"] is False
    assert len([line for line in lines if line["type"] == "step"]) > 1


def test_what_earlier_runs_of_the_day_spent_counts_against_the_cap(
    tmp_path: Path, dotenv: Path
) -> None:
    ledger = tmp_path / "ledger.json"
    DailySpend(ledger, today=lambda: datetime.now(UTC).date()).add(5.0)

    status, output, errors = run(
        "fake",
        "heuristic",
        "--games",
        "2",
        "--seed",
        "1",
        "--max-spend-usd",
        "5",
        *options(tmp_path, dotenv),
    )

    assert status == 3
    assert "No game was completed." in output
    assert "earlier runs today 5.00" in errors
    assert errors.splitlines()[-1].startswith("Spent 0.0000 dollars on 0 LLM calls;")


def test_a_match_series_is_stopped_by_the_cap_too(tmp_path: Path, dotenv: Path) -> None:
    status, output, errors = run(
        "fake",
        "heuristic",
        "--length",
        "3",
        "--games",
        "2",
        "--seed",
        "3",
        "--max-spend-usd",
        "0.02",
        *options(tmp_path, dotenv),
    )

    assert status == 3
    assert "No match was completed." in output
    assert "stopped by the spend cap" in errors


def test_a_match_series_that_cannot_start_a_unit_stops_before_it(
    tmp_path: Path, dotenv: Path
) -> None:
    common = ["fake", "heuristic", "--length", "1", "--games", "4", "--seed", "3"]
    run(*common, *options(tmp_path, dotenv))
    first = next(
        line["spent_usd"] for line in all_lines(tmp_path) if line["type"] == "end"
    )
    assert isinstance(first, float)

    status, output, _ = run(
        *common,
        "--env-file",
        str(dotenv),
        "--spend-ledger",
        str(tmp_path / "other.json"),
        "--max-spend-usd",
        str(first * 1.5),
    )

    assert status == 3
    assert "Stopped after 1 complete match of 4." in output


def test_the_keys_never_reach_the_output_the_record_or_the_logs(
    tmp_path: Path, dotenv: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        _, output, errors = run(
            "fake",
            "heuristic",
            "--games",
            "1",
            "--seed",
            "1",
            *options(tmp_path, dotenv),
        )

    blobs = [output, errors, caplog.text]
    blobs += [json.dumps(line) for line in all_lines(tmp_path)]
    blobs += [path.read_bytes().decode("latin-1") for path in record_files(tmp_path)]
    for secret in SECRETS:
        assert os.environ.get("BG_ANTHROPIC_API_KEY") == PLACEHOLDER_KEY
        assert all(secret not in blob for blob in blobs)


def test_an_env_file_that_cannot_be_read_is_a_usage_error_naming_the_file(
    tmp_path: Path,
) -> None:
    status, output, errors = run(
        "random", "heuristic", "--env-file", str(tmp_path / "no")
    )

    assert status == 2
    assert output == ""
    assert errors.startswith(
        "backgammon-arena: error: cannot read the environment file"
    )


def test_an_env_file_with_a_malformed_line_does_not_echo_it(tmp_path: Path) -> None:
    bad = tmp_path / "bad.env"
    bad.write_text(f"BG_X=1\nthis is {PLACEHOLDER_KEY}\n", encoding="utf-8")

    status, _, errors = run("random", "heuristic", "--env-file", str(bad))

    assert status == 2
    assert "line 2" in errors
    assert PLACEHOLDER_KEY not in errors


def test_a_daily_ledger_that_is_not_one_is_a_usage_error(
    tmp_path: Path, dotenv: Path
) -> None:
    ledger = tmp_path / "ledger.json"
    ledger.write_text("not a ledger", encoding="utf-8")

    status, _, errors = run(
        "fake", "heuristic", "--games", "1", *options(tmp_path, dotenv)
    )

    assert status == 2
    assert "not a ledger this program wrote" in errors


def test_a_negative_cap_is_a_usage_error() -> None:
    status, _, errors = run("random", "heuristic", "--max-spend-usd", "-1")

    assert status == 2
    assert "expected an amount of dollars" in errors


def test_a_round_robin_records_each_pair_and_replays_it(
    tmp_path: Path, dotenv: Path
) -> None:
    status, output, errors = run(
        "roundrobin",
        "fake",
        "heuristic",
        "random",
        "--length",
        "1",
        "--matches",
        "2",
        "--seed",
        "1",
        "--workers",
        "2",
        *options(tmp_path, dotenv),
    )

    assert status == 0
    names = [path.name for path in record_files(tmp_path)]
    assert names == [
        "fake-vs-heuristic-001.jsonl.gz",
        "fake-vs-random-001.jsonl.gz",
        "heuristic-vs-random-001.jsonl.gz",
    ]
    sessions = 0
    for path in record_files(tmp_path):
        recorded = read_record(path)
        assert recorded.header["kind"] == "roundrobin"
        for session, lines in recorded.sessions():
            sessions += 1
            check_session(recorded.settings, lines)
            assert session["pair"] == recorded.header["bots"]
    assert sessions == 6
    assert "Round-robin of fake, heuristic and random" in output
    assert errors.splitlines()[-1].startswith("Spent ")
    assert "2 workers" in errors


def test_a_money_round_robin_records_single_games_in_duplicate_pairs(
    tmp_path: Path, dotenv: Path
) -> None:
    status, output, errors = run(
        "roundrobin",
        "fake",
        "heuristic",
        "--money",
        "--duplicate",
        "--games",
        "4",
        "--seed",
        "1",
        "--workers",
        "2",
        *options(tmp_path, dotenv),
    )

    assert status == 0
    assert "Round-robin of fake and heuristic: 4 games for each of 1 pair" in output
    (path,) = record_files(tmp_path)
    recorded = read_record(path)
    assert recorded.settings.length is None
    sessions = list(recorded.sessions())
    assert [session["index"] for session, _ in sessions] == [0, 1, 2, 3]
    for _, lines in sessions:
        replay = check_session(recorded.settings, lines)
        assert len(replay.won) == 1
    assert "4 games in " in errors


def test_a_round_robin_stops_at_the_cap_and_keeps_the_prefix(
    tmp_path: Path, dotenv: Path
) -> None:
    status, output, errors = run(
        "roundrobin",
        "fake",
        "heuristic",
        "--length",
        "3",
        "--matches",
        "4",
        "--seed",
        "1",
        "--max-spend-usd",
        "0.02",
        *options(tmp_path, dotenv),
    )

    assert status == 3
    assert "Stopped after 0 of 4 matches." in output
    assert "stopped by the spend cap" in errors
    ((_, lines),) = read_record(record_files(tmp_path)[0]).sessions()
    assert lines[-1]["complete"] is False
    assert errors.splitlines()[-1].startswith("Spent ")


def test_a_round_robin_that_cannot_start_a_unit_reports_why(
    tmp_path: Path, dotenv: Path
) -> None:
    common = [
        "roundrobin",
        "fake",
        "heuristic",
        "--length",
        "1",
        "--matches",
        "4",
        "--seed",
        "1",
        "--workers",
        "1",
    ]
    run(*common, *options(tmp_path, dotenv))
    first = next(
        line["spent_usd"] for line in all_lines(tmp_path) if line["type"] == "end"
    )
    assert isinstance(first, float)

    status, output, errors = run(
        *common,
        "--env-file",
        str(dotenv),
        "--spend-ledger",
        str(tmp_path / "other.json"),
        "--max-spend-usd",
        str(first * 1.5),
    )

    assert status == 3
    assert "Stopped after 1 of 4 matches." in output
    assert "no new game starts" in errors


def test_a_policy_round_robin_is_recorded_from_worker_processes(
    tmp_path: Path,
) -> None:
    status, _, _ = run(
        "roundrobin",
        "random",
        "heuristic",
        "--length",
        "1",
        "--matches",
        "2",
        "--seed",
        "1",
        "--workers",
        "2",
        "--record",
        str(tmp_path / "rec"),
        registry=REGISTRY,
    )

    assert status == 0
    (path,) = record_files(tmp_path)
    recorded = read_record(path)
    assert len(list(recorded.sessions())) == 2
    for _, lines in recorded.sessions():
        check_session(recorded.settings, lines)


def test_the_same_policy_run_records_the_same_bytes_whatever_the_workers(
    tmp_path: Path,
) -> None:
    for workers in ("1", "2"):
        run(
            "roundrobin",
            "random",
            "heuristic",
            "--length",
            "1",
            "--matches",
            "2",
            "--seed",
            "1",
            "--workers",
            workers,
            "--record",
            str(tmp_path / workers),
            registry=REGISTRY,
        )

    one, two = (
        (tmp_path / workers / "random-vs-heuristic-001.jsonl.gz").read_bytes()
        for workers in ("1", "2")
    )
    assert one == two


def test_thread_results_come_in_order_whoever_finishes_first() -> None:
    release = threading.Event()

    def work(task: int) -> int:
        if task == 0:
            release.wait(timeout=5)
        else:
            release.set()
        return task * 10

    assert list(ordered_thread_results(work, [0, 1, 2, 3], 3)) == [0, 10, 20, 30]


def test_thread_tasks_start_only_while_more_says_so_and_never_run_ahead() -> None:
    started: list[int] = []
    answers = iter([True, True, False])

    def work(task: int) -> int:
        started.append(task)
        return task

    results = ordered_thread_results(
        work, [0, 1, 2, 3, 4], 2, more=lambda: next(answers)
    )

    assert list(results) == [0, 1]
    assert sorted(started) == [0, 1]


def test_a_thread_error_is_raised_when_its_result_is_reached() -> None:
    def work(task: int) -> int:
        if task == 1:
            raise ValueError(task)
        return task

    results = ordered_thread_results(work, [0, 1, 2], 2)

    assert next(results) == 0
    with pytest.raises(ValueError, match="1"):
        next(results)


def test_a_non_numeric_cap_is_a_usage_error() -> None:
    status, _, errors = run("random", "heuristic", "--max-spend-usd", "plenty")

    assert status == 2
    assert "expected an amount of dollars" in errors


def test_the_round_robin_refuses_an_env_file_it_cannot_read(tmp_path: Path) -> None:
    status, output, errors = run(
        "roundrobin",
        "random",
        "heuristic",
        "--length",
        "1",
        "--env-file",
        str(tmp_path / "absent.env"),
        registry=REGISTRY,
    )

    assert status == 2
    assert output == ""
    assert errors.startswith(
        "backgammon-arena roundrobin: error: cannot read the environment file"
    )


def test_thread_workers_default_to_four_within_the_tasks_and_refuse_below_one() -> None:
    assert choose_thread_workers(None, 100) == LLM_WORKERS == 4
    assert choose_thread_workers(None, 2) == 2
    assert choose_thread_workers(9, 100) == 9
    with pytest.raises(InvalidConfigurationError, match="at least one worker"):
        choose_thread_workers(0, 10)


def test_a_fixture_stopped_without_a_ledger_still_reports_its_record() -> None:
    class Stopping(Agent):
        async def decide(self, request: DecisionRequest) -> Decision:  # noqa: ARG002
            raise SpendLimitReachedError("stopped from outside")

    stopping = AgentBot(
        name="stopping", summary="Stops.", build=lambda _source: Stopping()
    )
    registry = REGISTRY.with_bot(stopping)
    (fixture, *_) = schedule(
        RoundRobin(
            names=("stopping", "random"),
            matches=2,
            seed=1,
            settings=MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1),
        )
    )

    with pytest.raises(FixtureStoppedError, match="stopped from outside") as error:
        run_fixture(fixture, registry, record=True)

    assert error.value.pair == ("stopping", "random")
    assert error.value.calls == 0
    ((end, *_),) = [lines[-1:] for lines in error.value.sessions]
    assert end["complete"] is False


def test_the_worker_function_records_a_fixture_with_the_built_in_bots() -> None:
    plan = RoundRobin(
        names=("random", "heuristic"),
        matches=2,
        seed=1,
        settings=MatchSettings(length=1, crawford=True, jacoby=False, max_cube=1),
    )
    (fixture, *_) = schedule(plan)

    result = run_in_worker(fixture, record=True)

    assert result.records == run_fixture(fixture, REGISTRY).records
    assert [lines[-1]["complete"] for lines in result.sessions] == [True]
    assert (result.cost_usd, result.calls) == (0.0, 0)


def test_the_ratings_rate_the_log_of_a_run_with_an_llm_bot_without_playing_pubeval(
    tmp_path: Path, dotenv: Path
) -> None:
    log = tmp_path / "log.json"
    status, _, _ = run(
        "roundrobin",
        "fake",
        "heuristic",
        "--length",
        "1",
        "--matches",
        "4",
        "--seed",
        "1",
        "--json",
        str(log),
        *options(tmp_path, dotenv),
    )
    assert status == 0

    status, output, errors = run(
        "ratings", str(log), "--pubeval-games", "0", registry=REGISTRY
    )

    assert status == 0, errors
    assert "fake" in output
    assert "heuristic" in output
