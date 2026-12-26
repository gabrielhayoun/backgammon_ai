"""The server benchmark's reading of the server process: its memory and CPU (BG-75)."""

import pytest

from bench_errors import BenchmarkError
from bench_process import (
    Footprint,
    footprint_of,
    parse_cpu_time,
    parse_process_table,
)

TABLE = """
  PID  PPID    RSS
    1     0   1000
  100     1  50000
  200   100  20000
  201   100  30000
  300   200   5000
  400     1  99999
garbage line
  500     1   x
"""


def test_the_process_table_is_read_by_process_id_and_skips_other_lines() -> None:
    table = parse_process_table(TABLE)

    assert table[100] == (1, 50000)
    assert table[300] == (200, 5000)
    assert 500 not in table
    assert len(table) == 6


def test_a_footprint_adds_up_the_server_and_every_process_below_it() -> None:
    footprint = footprint_of(100, parse_process_table(TABLE))

    assert footprint == Footprint(server_kib=50000, workers_kib=55000, workers=3)
    assert footprint.total_kib == 105000


def test_a_footprint_leaves_out_unrelated_processes() -> None:
    footprint = footprint_of(400, parse_process_table(TABLE))

    assert footprint == Footprint(server_kib=99999, workers_kib=0, workers=0)


def test_a_footprint_is_read_in_mebibytes() -> None:
    footprint = Footprint(server_kib=2048, workers_kib=1024, workers=1)

    assert footprint.server_mib == 2.0
    assert footprint.workers_mib == 1.0
    assert footprint.total_mib == 3.0


def test_a_server_that_is_not_in_the_table_has_died() -> None:
    with pytest.raises(BenchmarkError, match="not running"):
        footprint_of(999, parse_process_table(TABLE))


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("0:01.50", 1.5),
        ("  1:02.50\n", 62.5),
        ("00:00:12", 12.0),
        ("1:00:00.25", 3600.25),
        ("2-00:00:01", 172801.0),
    ],
)
def test_a_cpu_time_is_read_in_seconds(text: str, seconds: float) -> None:
    assert parse_cpu_time(text) == pytest.approx(seconds)


@pytest.mark.parametrize("text", ["", "12", "a:b", "x-1:00", "1:2:3:4"])
def test_a_text_that_is_no_cpu_time_is_refused(text: str) -> None:
    with pytest.raises(BenchmarkError, match="not a CPU time"):
        parse_cpu_time(text)
