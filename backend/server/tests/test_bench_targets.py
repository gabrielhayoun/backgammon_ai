"""The server's recorded targets, and the check that holds a run to them (BG-75)."""

import json
from pathlib import Path

import pytest
from bench_builders import catch_up_run, matches_run, rung

from bench_errors import BenchmarkError
from bench_targets import (
    DEFAULT_TARGETS,
    Target,
    Targets,
    figures_of,
    format_verdicts,
    judge,
    load_targets,
    parts_of,
    passed,
)

CEILING = Target("command_p95_ms.memory", 50.0, "max", "ms", 17.0, "3 times")
FLOOR = Target("decisions_without_fallback", 0.99, "min", "share", 1.0, "1 in 100")


def targets_of(*targets: Target, tolerance: float = 0.25) -> Targets:
    return Targets("2026-12-26", 25, 2, 3, tolerance, targets)


# ------------------------------------------------------------------- the judgement


def test_a_figure_under_a_ceiling_passes_and_one_over_fails() -> None:
    low, high = (
        judge(targets_of(CEILING), {CEILING.name: 40.0}),
        judge(targets_of(CEILING), {CEILING.name: 70.0}),
    )

    assert low[0].ok
    assert not high[0].ok


def test_a_figure_over_a_floor_passes_and_one_under_fails() -> None:
    strict = targets_of(FLOOR, tolerance=0.0)
    good = judge(strict, {FLOOR.name: 1.0})
    bad = judge(strict, {FLOOR.name: 0.9})

    assert good[0].ok
    assert not bad[0].ok


def test_the_tolerance_widens_a_limit_by_a_fraction_of_it() -> None:
    record = targets_of(CEILING, FLOOR, tolerance=0.2)

    ceiling, floor = judge(record, {CEILING.name: 60.0, FLOOR.name: 0.79})

    assert ceiling.bound == pytest.approx(60.0)
    assert ceiling.ok  # exactly at the bound
    assert floor.bound == pytest.approx(0.792)
    assert not floor.ok


def test_a_tolerance_given_to_the_judge_replaces_the_records() -> None:
    record = targets_of(CEILING, tolerance=0.0)

    assert not judge(record, {CEILING.name: 51.0})[0].ok
    assert judge(record, {CEILING.name: 51.0}, tolerance=0.1)[0].ok


def test_a_target_may_have_a_tolerance_of_its_own() -> None:
    strict = Target("a.memory", 100.0, "max", "ms", 50.0, "x", tolerance=0.0)
    loose = Target("b.memory", 100.0, "max", "ms", 50.0, "x")
    record = targets_of(strict, loose, tolerance=0.2)

    own, shared = judge(record, {"a.memory": 110.0, "b.memory": 110.0})
    forced, also = judge(
        record, {"a.memory": 110.0, "b.memory": 110.0}, tolerance=0.05
    )[0:2]

    assert (own.bound, own.ok) == (100.0, False)
    assert (shared.bound, shared.ok) == (120.0, True)
    assert (forced.bound, also.bound) == (105.0, 105.0)  # the command line wins


def test_a_target_whose_figure_was_not_measured_is_skipped_not_failed() -> None:
    verdicts = judge(targets_of(CEILING, FLOOR), {FLOOR.name: 1.0})

    assert verdicts[0].skipped
    assert verdicts[0].ok
    assert passed(verdicts)


def test_a_run_that_measured_nothing_does_not_pass() -> None:
    assert not passed(judge(targets_of(CEILING, FLOOR), {}))


def test_one_failed_figure_fails_the_run() -> None:
    verdicts = judge(targets_of(CEILING, FLOOR), {CEILING.name: 500.0, FLOOR.name: 1.0})

    assert not passed(verdicts)


def test_the_verdicts_are_printed_as_a_table_with_the_overall_verdict_last() -> None:
    verdicts = judge(targets_of(CEILING, FLOOR), {CEILING.name: 500.0})

    text = format_verdicts(verdicts)

    assert "command_p95_ms.memory" in text
    assert "FAIL (ms)" in text
    assert "skipped (not measured)" in text
    assert text.splitlines()[-1] == "FAIL"
    passing = format_verdicts(judge(targets_of(CEILING), {CEILING.name: 20.0}))
    assert "pass (ms)" in passing
    assert passing.splitlines()[-1] == "PASS"


# ------------------------------------------------------------------- the figures


def test_the_figures_are_read_at_the_targets_load_and_per_store() -> None:
    record = targets_of(CEILING)
    figures = figures_of(
        targets=record,
        runs=[
            matches_run(matches=10, p95_ms=5.0),
            matches_run(matches=25, p95_ms=20.0, commands=2000, wall=2.0),
            matches_run(store="postgresql", matches=25, p95_ms=70.0),
        ],
        catch_ups=[
            catch_up_run(load=0, catch_up_p95_ms=5.0),
            catch_up_run(load=25, catch_up_p95_ms=30.0),
        ],
        rungs=[rung(concurrency=1), rung(concurrency=2, fallbacks=1, n=10)],
    )

    assert figures["command_p95_ms.memory"] == pytest.approx(20.0)
    assert figures["command_p95_ms.postgresql"] == pytest.approx(70.0)
    assert figures["commands_per_second.memory"] == pytest.approx(1000.0)
    assert figures["catch_up_200_p95_ms.memory"] == pytest.approx(30.0)
    assert figures["memory_per_match_mib.memory"] == pytest.approx(10.0 / 25)
    assert figures["server_rss_mib.memory"] == pytest.approx(210.0)
    assert figures["decisions_without_fallback"] == pytest.approx(1 - 1 / 20)
    assert figures["ladder_slowest_share_of_deadline"] == pytest.approx(0.6 / 5.0)


def test_a_rung_with_a_queue_is_left_out_of_the_share_without_the_fallback() -> None:
    record = targets_of(CEILING)

    figures = figures_of(
        targets=record,
        runs=[],
        catch_ups=[],
        rungs=[rung(concurrency=2), rung(concurrency=8, fallbacks=10)],
    )

    assert figures == {
        "decisions_without_fallback": 1.0,
        "ladder_slowest_share_of_deadline": pytest.approx(0.12),
    }


def test_nothing_measured_gives_no_figure() -> None:
    assert (
        figures_of(targets=targets_of(CEILING), runs=[], catch_ups=[], rungs=[]) == {}
    )


# ------------------------------------------------------------------- the record


def write(path: Path, document: object) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def record_document(**changes: object) -> dict[str, object]:
    document: dict[str, object] = {
        "recorded": "2026-12-26",
        "tolerance": 0.25,
        "setup": {"concurrent_matches": 25, "pool_workers": 2, "match_length": 3},
        "targets": {
            "command_p95_ms.memory": {
                "limit": 50,
                "direction": "max",
                "unit": "ms",
                "measured": 17.0,
                "basis": "three times the measured figure",
            }
        },
    }
    return {**document, **changes}


def test_a_record_of_targets_is_read(tmp_path: Path) -> None:
    record = load_targets(write(tmp_path / "targets.json", record_document()))

    assert record.recorded == "2026-12-26"
    assert (record.concurrent_matches, record.pool_workers, record.match_length) == (
        25,
        2,
        3,
    )
    assert record.targets == (
        Target(
            "command_p95_ms.memory",
            50.0,
            "max",
            "ms",
            17.0,
            "three times the measured figure",
        ),
    )


@pytest.mark.parametrize(
    "document",
    [
        {},
        record_document(targets={"x": {"limit": 1}}),
        record_document(
            targets={
                "x": {
                    "limit": 1,
                    "direction": "sideways",
                    "unit": "ms",
                    "measured": 1,
                    "basis": "",
                }
            }
        ),
        record_document(tolerance="a lot"),
    ],
)
def test_a_file_that_is_no_record_is_refused(
    tmp_path: Path, document: dict[str, object]
) -> None:
    with pytest.raises(BenchmarkError, match="not a record of targets"):
        load_targets(write(tmp_path / "targets.json", document))


def test_a_target_tolerance_is_read_from_the_record(tmp_path: Path) -> None:
    document = record_document()
    targets = document["targets"]
    assert isinstance(targets, dict)
    targets["command_p95_ms.memory"]["tolerance"] = 0.5

    record = load_targets(write(tmp_path / "targets.json", document))

    assert record.targets[0].tolerance == 0.5


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(BenchmarkError, match="not a record of targets"):
        load_targets(tmp_path / "absent.json")


def test_the_committed_targets_are_a_valid_record_with_a_margin() -> None:
    record = load_targets(DEFAULT_TARGETS)

    names = {target.name for target in record.targets}
    assert "command_p95_ms.memory" in names
    assert "catch_up_200_p95_ms.memory" in names
    assert "decisions_without_fallback" in names
    assert "memory_per_match_mib.memory" in names
    assert "server_rss_mib.memory" in names
    for target in record.targets:
        assert target.limit > 0
        assert target.basis
        if target.direction == "max":
            assert target.limit >= target.measured
        else:
            assert target.limit <= target.measured


def test_a_check_needs_only_the_measurements_the_targets_name() -> None:
    catch_up = Target("catch_up_200_p95_ms.memory", 100.0, "max", "ms", 30.0, "x")
    decisions = Target("decisions_without_fallback", 0.99, "min", "share", 1.0, "x")

    assert parts_of(targets_of(CEILING)) == {"matches"}
    slowest = Target("ladder_slowest_share_of_deadline", 0.4, "max", "share", 0.2, "x")

    assert parts_of(targets_of(slowest)) == {"ladder"}
    assert parts_of(targets_of(catch_up, decisions)) == {"catch-up", "ladder"}
    assert parts_of(targets_of(CEILING, catch_up, decisions)) == {
        "matches",
        "catch-up",
        "ladder",
    }
