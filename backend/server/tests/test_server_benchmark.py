"""The server benchmark's command line, and a real run of it (BG-75).

The runs start the real server as a process of their own, over loopback, and play
guests against it, so each takes a few seconds: they use the smallest matches there are.
"""

import json
import socket
from pathlib import Path

import pytest

from bench_errors import BenchmarkError
from bench_targets import Targets, load_targets, parts_of
from server_benchmark import (
    main,
    numbers,
    parse_arguments,
    plan_for_check,
    plan_for_run,
    stores_of,
)


def free_port() -> int:
    """Return a loopback port nobody listens on."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def test_numbers_are_read_from_a_comma_separated_list() -> None:
    assert numbers("1,10, 25") == (1, 10, 25)


@pytest.mark.parametrize("text", ["", "a", "1,b", "-1"])
def test_a_list_that_is_no_numbers_is_refused(text: str) -> None:
    with pytest.raises(Exception, match="expected"):
        numbers(text)


def test_the_stores_are_memory_and_postgresql_only_when_a_url_is_given() -> None:
    assert [store.name for store in stores_of(None)] == ["memory"]
    both = stores_of("postgresql://u@h/d")
    assert [store.name for store in both] == ["memory", "postgresql"]
    assert "postgresql://u@h/d" not in repr(both)  # a database URL is a secret


def test_a_run_has_defaults_that_play_the_whole_set_of_measurements() -> None:
    plan = plan_for_run(parse_arguments(["run"]))

    assert plan.matches == (1, 10, 25, 50)
    assert (plan.length, plan.pool_workers, plan.port) == (3, 2, 8175)
    assert plan.parts == {"matches", "catch-up", "ladder"}
    assert plan.loads == (0, 25)


def test_a_run_can_be_asked_for_some_of_its_parts() -> None:
    plan = plan_for_run(parse_arguments(["run", "--parts", "ladder", "--matches", "3"]))

    assert plan.parts == {"ladder"}
    assert plan.matches == (3,)


def test_a_part_that_does_not_exist_is_refused() -> None:
    with pytest.raises(BenchmarkError, match="--parts"):
        plan_for_run(parse_arguments(["run", "--parts", "matches,speed"]))


def test_a_check_plays_the_targets_load_and_makes_only_what_they_name() -> None:
    targets = Targets("2026-12-26", 25, 2, 3, 0.25, ())
    plan = plan_for_check(parse_arguments(["check"]), targets)

    assert plan.matches == (25,)
    assert plan.loads == (25,)
    assert (plan.length, plan.pool_workers) == (3, 2)
    assert plan.concurrencies == (2,)
    assert plan.parts == frozenset()


def test_the_committed_targets_set_the_load_of_a_check() -> None:
    targets = load_targets()

    plan = plan_for_check(parse_arguments(["check"]), targets)

    assert plan.matches == plan.loads == (targets.concurrent_matches,)
    assert plan.parts == parts_of(targets)


def test_a_run_of_one_short_match_exits_zero_and_prints_its_tables(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    report = tmp_path / "report.json"

    status = main(
        [
            *("run", "--parts", "matches,catch-up", "--matches", "1", "--length", "1"),
            *("--probes", "2", "--catch-up-load", "0", "--port", str(free_port())),
            *("--json", str(report)),
        ]
    )

    out = capsys.readouterr().out
    assert status == 0
    assert "Server benchmark:" in out
    assert "Commands, by concurrent matches" in out
    assert "Reconnect: catching up 200 events" in out
    document = json.loads(report.read_text(encoding="utf-8"))
    run = document["matches"][0]
    assert (run["store"], run["matches"], run["refused"]) == ("memory", 1, 0)
    assert run["commands"] > 50
    assert run["counters"]["fallbacks"] == 0
    kinds = {result["name"]: result for result in document["catch_up"][0]["results"]}
    assert kinds["200 events"]["messages"] == 200
    assert kinds["snapshot"]["messages"] == 1
    assert kinds["nothing missed"]["messages"] == 0


def record(tmp_path: Path, limit: float) -> Path:
    path = tmp_path / "targets.json"
    path.write_text(
        json.dumps(
            {
                "recorded": "2026-12-26",
                "tolerance": 0.1,
                "setup": {
                    "concurrent_matches": 1,
                    "pool_workers": 1,
                    "match_length": 1,
                },
                "targets": {
                    "decisions_without_fallback": {
                        "limit": limit,
                        "direction": "min",
                        "unit": "share",
                        "measured": 1.0,
                        "basis": "a test",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.mark.parametrize(
    ("limit", "status", "verdict"), [(0.5, 0, "PASS"), (1.5, 1, "FAIL")]
)
def test_a_check_prints_its_verdict_and_exits_by_it(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    limit: float,
    status: int,
    verdict: str,
) -> None:
    result = main(["check", "--targets", str(record(tmp_path, limit))])

    out = capsys.readouterr().out
    assert result == status
    assert out.splitlines()[-1] == verdict
    assert "decisions_without_fallback" in out


def test_a_missing_record_stops_the_check_with_status_two(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(["check", "--targets", str(tmp_path / "absent.json")]) == 2
    assert "not a record of targets" in capsys.readouterr().err
