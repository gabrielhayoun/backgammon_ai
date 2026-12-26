"""The server benchmark's tables and its JSON report (BG-75)."""

import json

from bench_builders import catch_up_run, matches_run, rung

from bench_report import (
    Machine,
    as_json,
    format_by_action,
    format_catch_up,
    format_ladder,
    format_matches,
    format_memory,
    machine,
    table,
)


def test_a_table_aligns_the_first_column_left_and_the_others_right() -> None:
    text = table(["name", "n"], [["alpha", "1"], ["b", "100"]])

    assert text.splitlines() == ["name    n", "alpha   1", "b     100"]


def test_a_table_without_rows_is_its_header() -> None:
    assert table(["a", "b"], []) == "a b"


def test_the_machine_header_has_the_system_the_processors_the_memory_and_the_load() -> (
    None
):
    where = Machine("CPython 3.13, Linux on a chip", 14, 36.0, (2.5, 3.0, 4.25))

    assert where.header() == (
        "CPython 3.13, Linux on a chip; 14 processors, 36 GiB; load average 2.5 3.0 4.2"
    )


def test_the_machine_is_read_from_the_system() -> None:
    where = machine()

    assert where.processors >= 1
    assert where.memory_gib > 0
    assert len(where.load) == 3
    assert "CPython" in where.description


def test_the_matches_table_gives_the_round_trip_the_throughput_and_the_cpu() -> None:
    text = format_matches([matches_run(p95_ms=20.0, commands=1200, wall=2.0)])

    row = text.splitlines()[1].split()
    assert row[:5] == ["memory", "25", "1,200", "2.0", "600"]
    assert row[7] == "20.00"  # the p95
    assert "90%" in row  # the server's CPU
    assert "25%" in row  # the client's


def test_times_of_a_hundred_milliseconds_or_more_lose_their_decimals() -> None:
    assert "169" in format_matches([matches_run(p95_ms=169.4)])


def test_the_memory_table_gives_the_growth_per_match() -> None:
    text = format_memory([matches_run(matches=25, baseline_mib=100.0, peak_mib=110.0)])

    row = text.splitlines()[1].split()
    assert row[:3] == ["memory", "25", "100.0"]
    assert "0.400" in row  # 10 MiB over 25 matches, at the peak
    assert row[-1] == "210.0"  # the whole server


def test_the_by_action_table_has_a_row_for_each_command_type() -> None:
    text = format_by_action([matches_run()])

    assert [line.split()[2] for line in text.splitlines()[1:]] == [
        "roll",
        "submit_play",
    ]


def test_the_catch_up_table_has_a_row_for_each_kind_of_reconnect() -> None:
    text = format_catch_up([catch_up_run(load=25, catch_up_p95_ms=30.0)])

    kinds = [line.split()[2:4] for line in text.splitlines()[1:4]]
    assert kinds == [["nothing", "missed"], ["200", "events"], ["snapshot", "1"]]
    assert "116.0" in text


def test_the_ladder_table_gives_each_rung_against_its_deadline() -> None:
    text = format_ladder([rung(bot_id="bot-td-2ply", concurrency=2, fallbacks=1)])

    row = text.splitlines()[1].split()
    assert row[:3] == ["bot-td-2ply", "2", "10"]
    assert row[6:] == ["5.0", "12.0%", "1", "0"]  # the deadline, max/deadline, counts


def test_the_json_report_holds_every_measurement() -> None:
    where = Machine("CPython", 2, 8.0, (0.1, 0.2, 0.3))

    document = json.loads(
        as_json(
            where=where,
            runs=[matches_run()],
            catch_ups=[catch_up_run()],
            rungs=[rung()],
        )
    )

    assert document["machine"]["processors"] == 2
    assert document["matches"][0]["round_trip"]["count"] == 3
    assert document["catch_up"][0]["results"][1]["missed"] == 200
    assert document["ladder"][0]["bot_id"] == "bot-td-2ply"
