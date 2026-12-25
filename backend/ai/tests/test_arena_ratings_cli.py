"""The ``backgammon-arena ratings`` command, run through ``main``."""

import io
import json
import re
from pathlib import Path

import pytest
from ai_test_arena import InterruptingPolicy
from ai_test_ratings import QUICK, small_log

from backgammon_ai.arena.cli import main
from backgammon_ai.arena.registry import REGISTRY, PolicyBot, Registry
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.ratings import read_report

GOLDEN = Path(__file__).parent / "golden" / "ratings_small_seed1.json"
"""The report of a small seeded rating run, as it must be written."""

DATE = ("--date", "2026-12-25")
"""A fixed date, so that a run's file does not depend on the clock."""


def run_cli(
    *argv: str, registry: Registry = REGISTRY, workers: str | None = "1"
) -> tuple[int, str, str]:
    """Run ``backgammon-arena ratings`` with ``argv``: status, output, errors.

    ``workers`` plays unless ``argv`` says otherwise: the last ``--workers`` counts;
    ``None`` leaves the choice to the command.
    """
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(
        ["ratings", *(() if workers is None else ("--workers", workers)), *argv],
        registry=registry,
        stdin=io.StringIO(),
        stdout=stdout,
        stderr=stderr,
    )
    return status, stdout.getvalue(), stderr.getvalue()


def write_log(directory: Path, text: str | None = None, name: str = "log.json") -> str:
    """Write a small round-robin's log into ``directory``, and return its path."""
    path = directory / name
    path.write_text(small_log() if text is None else text, encoding="utf-8")
    return str(path)


def test_the_command_rates_the_matches_and_prints_the_table(tmp_path: Path) -> None:
    log = write_log(tmp_path)

    status, output, errors = run_cli(log, "--pubeval-games", "4", *DATE)

    assert status == 0
    lines = output.split("\n")
    games = sum(match["games"] for match in json.loads(small_log())["matches"])
    assert lines[0] == (
        f"Ratings of random, heuristic and pubeval from 12 matches ({games} games) "
        "to 3 points, with the cube up to 64, with the Crawford rule and duplicate "
        "dice, from seed 1, rated in the order they were played."
    )
    assert (
        "FIBS formula; bots start at 1500; run 1 of the report, dated 2026-12-25."
        in lines
    )
    header = next(line for line in lines if line.startswith("#"))
    assert header.split()[:4] == ["#", "Bot", "Rating", "Change"]
    rows = lines[lines.index(header) + 1 : lines.index(header) + 4]
    assert [row.split()[0] for row in rows] == ["1", "2", "3"]
    assert sorted(row.split()[1] for row in rows) == sorted(QUICK)
    pubeval_row = next(row for row in rows if row.split()[1] == "pubeval")
    assert "0, by definition" in pubeval_row
    assert any(line.startswith("Points per game against pubeval") for line in lines)
    assert re.fullmatch(
        r"Rated 12 matches in \d+\.\d\d s\.\n"
        r"Measured 2 bots against pubeval, 4 games each, in \d+\.\d s\.\n",
        errors,
    )


def test_without_an_output_file_nothing_is_written(tmp_path: Path) -> None:
    log = write_log(tmp_path)

    status, _, _ = run_cli(log, "--pubeval-games", "0", *DATE)

    assert status == 0
    assert sorted(path.name for path in tmp_path.iterdir()) == ["log.json"]


def test_the_ratings_file_is_the_golden_report_byte_for_byte(tmp_path: Path) -> None:
    log = write_log(tmp_path, small_log(seed=1, matches=6, length=3))
    out = tmp_path / "ratings.json"

    status, _, _ = run_cli(
        log, "--out", str(out), "--pubeval-games", "4", "--pubeval-seed", "5", *DATE
    )

    assert status == 0
    assert out.read_text(encoding="utf-8") == GOLDEN.read_text(encoding="utf-8")


def test_the_same_seed_gives_the_same_file_with_one_worker_and_with_several(
    tmp_path: Path,
) -> None:
    log = write_log(tmp_path)
    files: list[bytes] = []
    for workers in ("1", "2", "1"):
        out = tmp_path / f"ratings-{len(files)}.json"
        status, _, _ = run_cli(
            log, "--out", str(out), "--pubeval-games", "4", "--workers", workers, *DATE
        )
        assert status == 0
        files.append(out.read_bytes())

    assert files[0] == files[1] == files[2]


def test_a_second_log_continues_from_the_file_and_appends_to_the_history(
    tmp_path: Path,
) -> None:
    out = tmp_path / "ratings.json"
    first = write_log(tmp_path, small_log(seed=1), "one.json")
    second = write_log(tmp_path, small_log(seed=2), "two.json")
    run_cli(first, "--out", str(out), "--pubeval-games", "0", *DATE)
    before = read_report(out.read_text(encoding="utf-8"))

    status, output, _ = run_cli(
        second, "--out", str(out), "--pubeval-games", "0", "--date", "2027-01-02"
    )

    assert status == 0
    after = read_report(out.read_text(encoding="utf-8"))
    assert len(after.runs) == 2
    assert "run 2 of the report, dated 2027-01-02" in output
    for old in before.bots:
        new = after.bot(old.name)
        assert new is not None
        assert new.matches == 2 * old.matches
        assert [entry.date for entry in new.history] == ["2026-12-25", "2027-01-02"]
        assert new.history[1].before == old.rating


def test_a_log_is_rated_once(tmp_path: Path) -> None:
    out = tmp_path / "ratings.json"
    log = write_log(tmp_path)
    run_cli(log, "--out", str(out), "--pubeval-games", "0", *DATE)
    first = out.read_bytes()

    status, output, errors = run_cli(
        log, "--out", str(out), "--pubeval-games", "0", *DATE
    )

    assert status == 2
    assert output == ""
    assert "already rated" in errors
    assert out.read_bytes() == first


def test_a_bot_that_sat_out_a_run_keeps_its_rating_and_shows_no_change(
    tmp_path: Path,
) -> None:
    out = tmp_path / "ratings.json"
    run_cli(write_log(tmp_path), "--out", str(out), "--pubeval-games", "0", *DATE)
    pair = write_log(
        tmp_path, small_log(names=("random", "pubeval"), seed=3), "pair.json"
    )

    status, output, _ = run_cli(pair, "--out", str(out), "--pubeval-games", "0", *DATE)

    assert status == 0
    row = next(line for line in output.split("\n") if " heuristic " in line)
    assert row.split()[3] == "n/a"
    report = read_report(out.read_text(encoding="utf-8"))
    heuristic = report.bot("heuristic")
    assert heuristic is not None
    assert len(heuristic.history) == 1


def test_without_pubeval_games_the_table_says_so(tmp_path: Path) -> None:
    out = tmp_path / "ratings.json"

    status, output, errors = run_cli(
        write_log(tmp_path), "--out", str(out), "--pubeval-games", "0", *DATE
    )

    assert status == 0
    assert "n/a" in output
    assert "Points per game against pubeval" not in output
    assert "Measured" not in errors
    assert all(bot.pubeval is None for bot in read_report(out.read_text()).bots)


def test_the_date_is_today_unless_told(tmp_path: Path) -> None:
    out = tmp_path / "ratings.json"

    run_cli(write_log(tmp_path), "--out", str(out), "--pubeval-games", "0")

    assert re.fullmatch(r"\d{4}-\d\d-\d\d", read_report(out.read_text()).runs[0].date)


def test_a_log_without_the_cube_or_the_crawford_rule_says_so(tmp_path: Path) -> None:
    text = small_log(max_cube=1, length=1, duplicate=False, matches=3)
    text = text.replace('"crawford": true', '"crawford": false')

    status, output, _ = run_cli(
        write_log(tmp_path, text), "--pubeval-games", "0", *DATE
    )

    assert status == 0
    assert output.split("\n")[0].endswith(
        "to 1 point, without the cube, with no Crawford rule and independent dice, "
        "from seed 1, rated in the order they were played."
    )


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--date", "soon"], "expected a date written YYYY-MM-DD"),
        (["--date", "20261225"], "expected a date written YYYY-MM-DD"),
        (["--pubeval-games", "many"], "expected a whole number of games"),
        (["--workers", "0"], "positive whole number"),
    ],
)
def test_a_usage_error_exits_with_two(
    argv: list[str], message: str, tmp_path: Path
) -> None:
    status, output, errors = run_cli(write_log(tmp_path), *argv)

    assert status == 2
    assert output == ""
    assert message in errors


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("{", "not JSON"),
        (json.dumps({**json.loads(small_log()), "length": None}), "money games"),
    ],
)
def test_a_log_that_cannot_be_rated_is_refused(
    text: str, message: str, tmp_path: Path
) -> None:
    status, output, errors = run_cli(write_log(tmp_path, text), *DATE)

    assert status == 2
    assert output == ""
    assert message in errors


def test_a_missing_log_is_reported_not_raised(tmp_path: Path) -> None:
    status, _, errors = run_cli(str(tmp_path / "nowhere.json"))

    assert status == 2
    assert "nowhere.json" in errors


def test_a_log_that_is_not_text_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "bytes.json"
    path.write_bytes(b"\xff\xfe\x00")

    status, _, errors = run_cli(str(path))

    assert status == 2
    assert "error" in errors


def test_an_odd_number_of_pubeval_games_is_refused(tmp_path: Path) -> None:
    status, _, errors = run_cli(write_log(tmp_path), "--pubeval-games", "5", *DATE)

    assert status == 2
    assert "in pairs" in errors


def test_a_bot_the_arena_does_not_know_cannot_be_measured(tmp_path: Path) -> None:
    custom = Registry(
        (
            *REGISTRY.bots,
            PolicyBot(name="dull", summary="Random too.", build=RandomPolicy),
        )
    )
    text = small_log(names=("random", "dull"), registry=custom)
    log = write_log(tmp_path, text)

    status, _, errors = run_cli(log, "--pubeval-games", "4", *DATE)

    assert status == 2
    assert "dull" in errors
    assert run_cli(log, "--pubeval-games", "0", *DATE)[0] == 0


def test_a_ratings_file_that_cannot_be_read_stops_the_run(tmp_path: Path) -> None:
    out = tmp_path / "ratings.json"
    out.write_text("{}", encoding="utf-8")

    status, output, errors = run_cli(
        write_log(tmp_path), "--out", str(out), "--pubeval-games", "0", *DATE
    )

    assert status == 2
    assert output == ""
    assert "lacks" in errors
    assert out.read_text(encoding="utf-8") == "{}"


def test_a_ratings_file_that_cannot_be_written_is_reported(tmp_path: Path) -> None:
    status, _, errors = run_cli(
        write_log(tmp_path),
        "--out",
        str(tmp_path / "no" / "such" / "folder" / "ratings.json"),
        "--pubeval-games",
        "0",
        *DATE,
    )

    assert status == 2
    assert "cannot write" in errors


def test_ctrl_c_stops_the_run_and_writes_nothing(tmp_path: Path) -> None:
    out = tmp_path / "ratings.json"
    interrupting = Registry(
        (
            PolicyBot(
                name="random",
                summary="Random until interrupted.",
                build=lambda source: InterruptingPolicy(RandomPolicy(source), 3),
            ),
            PolicyBot(name="heuristic", summary="Random.", build=RandomPolicy),
            PolicyBot(name="pubeval", summary="Random.", build=RandomPolicy),
        )
    )

    status, output, errors = run_cli(
        write_log(tmp_path),
        "--out",
        str(out),
        "--pubeval-games",
        "4",
        *DATE,
        registry=interrupting,
    )

    assert status == 130
    assert output == ""
    assert "interrupted" in errors
    assert not out.exists()


def test_the_help_lists_the_options_and_exits_with_zero() -> None:
    status, output, _ = run_cli("--help")

    assert status == 0
    for option in ("--out", "--date", "--pubeval-games", "--pubeval-seed", "--workers"):
        assert option in output


def test_a_registry_of_your_own_plays_with_one_worker_by_default(
    tmp_path: Path,
) -> None:
    own = Registry(
        (
            PolicyBot(name="random", summary="Random.", build=RandomPolicy),
            PolicyBot(name="heuristic", summary="Random too.", build=RandomPolicy),
            PolicyBot(name="pubeval", summary="Random as well.", build=RandomPolicy),
        )
    )

    status, output, _ = run_cli(
        write_log(tmp_path), "--pubeval-games", "4", *DATE, registry=own, workers=None
    )

    assert status == 0
    assert "Points per game against pubeval" in output


def test_a_log_cut_short_rates_the_bots_that_played(tmp_path: Path) -> None:
    data = json.loads(small_log())
    data["matches"] = [
        match
        for match in data["matches"]
        if "pubeval" not in (match["first"], match["second"])
    ]
    for order, match in enumerate(data["matches"]):
        match["order"] = order
    out = tmp_path / "ratings.json"

    status, output, _ = run_cli(
        write_log(tmp_path, json.dumps(data)),
        "--out",
        str(out),
        "--pubeval-games",
        "4",
        *DATE,
    )

    assert status == 0
    assert "Ratings of random and heuristic from 4 matches" in output
    report = read_report(out.read_text(encoding="utf-8"))
    assert [bot.name for bot in report.bots] == ["heuristic", "random"]
    assert report.runs[0].bots == ("random", "heuristic")
