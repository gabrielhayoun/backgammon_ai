"""The ``backgammon-arena llm-report`` command, run through the arena's ``main``."""

import gzip
import io
import json
from collections.abc import Sequence
from pathlib import Path

import pytest
from ai_test_tournament import (
    Line,
    call,
    heuristic_policy,
    play_lines,
    random_policy,
    write_record,
)

from backgammon_ai.arena import llm_report_cli
from backgammon_ai.arena.cli import main
from backgammon_ai.arena.match_log import read_match_log
from backgammon_ai.arena.registry import LLM_REPORT, PolicyBot, Registry
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.policies import RandomPolicy
from backgammon_ai.search import Evaluator, Position

MODEL, BENCH = "model", "bench"


class CountingEvaluator:
    """The heuristic evaluator, counting the positions it values."""

    def __init__(self) -> None:
        """Start with none valued."""
        self.valued = 0
        self.inner = HeuristicEvaluator()

    def evaluate(self, positions: Sequence[Position]) -> Sequence[float]:
        """Value the positions, and count them."""
        self.valued += len(positions)
        return self.inner.evaluate(positions)


@pytest.fixture
def records(tmp_path: Path) -> Path:
    """A folder of four recorded games: a model with calls against a bench bot."""
    sessions: list[list[Line]] = []
    for index in range(4):
        names = (MODEL, BENCH) if index % 2 == 0 else (BENCH, MODEL)
        policies = (
            (heuristic_policy(), random_policy(1))
            if index % 2 == 0
            else (random_policy(1), heuristic_policy())
        )
        sessions.append(
            play_lines(
                *policies,
                seed=1,
                index=index,
                names=names,
                calls_for={MODEL: call(cost=0.02)},
            )
        )
    folder = tmp_path / "records" / "stage"
    write_record(folder, f"{MODEL}-vs-{BENCH}", sessions, bots=(MODEL, BENCH))
    return tmp_path / "records"


def report(*argv: str) -> tuple[int, str, str, CountingEvaluator | None]:
    """Run ``llm-report`` with the heuristic evaluator as the judge.

    :return: The status, the report, the errors and the evaluator the judge was given,
        which is ``None`` when the command never asked for one.
    """
    out, err = io.StringIO(), io.StringIO()
    made: list[CountingEvaluator] = []

    def judge() -> Evaluator:
        evaluating = CountingEvaluator()
        made.append(evaluating)
        return evaluating

    status = llm_report_cli.main(
        argv, stdout=out, stderr=err, evaluator=judge, judge_name="heuristic"
    )
    return status, out.getvalue(), err.getvalue(), made[0] if made else None


def judged(output: str) -> int:
    """Return how many plays of the model the report's move quality table judged."""
    section = output.split("### Move quality")[1]
    row = next(line for line in section.split("\n") if line.startswith("| `model` |"))
    return int(row.split("|")[2])


def test_the_report_is_markdown_with_a_table_for_each_question(records: Path) -> None:
    status, output, errors, evaluator = report(str(records), "--plies", "0")

    assert status == 0
    assert output.startswith("4 games recorded, 4 played to the end;")
    for heading in (
        "### Points per game, all opponents pooled",
        "### Head to head",
        "### Cost and latency",
        "### Move quality",
    ):
        assert heading in output
    assert "heuristic at 0 plies" in output
    assert "| `model` v `bench` |" in output
    assert errors == "judged 4 of 4 games\n"
    assert evaluator is not None
    assert evaluator.valued > 0


def test_the_figures_the_ratings_log_and_the_judgements_are_written_on_request(
    records: Path, tmp_path: Path
) -> None:
    results = tmp_path / "out" / "results.json"
    results.parent.mkdir()
    status, _, _, _ = report(
        str(records),
        "--plies",
        "0",
        "--results",
        str(results),
        "--ratings-log",
        str(tmp_path / "out" / "log.json"),
        "--judgments",
        str(tmp_path / "out" / "judgements.jsonl.gz"),
    )

    assert status == 0
    document = json.loads(results.read_text())
    assert document["games"] == 4
    assert document["judge"].startswith("heuristic at 0 plies")
    assert document["quality"]
    log = read_match_log((tmp_path / "out" / "log.json").read_text())
    assert (log.length, len(log.matches)) == (1, 4)
    with gzip.open(tmp_path / "out" / "judgements.jsonl.gz", "rt") as stream:
        lines = [json.loads(text) for text in stream]
    assert lines[0]["judge"] == "heuristic"
    assert len(lines) > 1


def test_a_second_run_reads_the_judgements_instead_of_searching_again(
    records: Path, tmp_path: Path
) -> None:
    cache = tmp_path / "judgements.jsonl.gz"
    first = report(str(records), "--plies", "0", "--judgments", str(cache))
    second = report(str(records), "--plies", "0", "--judgments", str(cache))

    assert first[3] is not None
    assert first[3].valued > 0
    assert second[3] is not None
    assert second[3].valued == 0
    assert second[1] == first[1]


def test_a_deeper_judge_keeps_its_cache_apart_and_names_its_filter(
    records: Path, tmp_path: Path
) -> None:
    cache = tmp_path / "judgements.jsonl.gz"
    report(str(records), "--plies", "0", "--judgments", str(cache), "--sample", "4")
    status, output, _, evaluator = report(
        str(records),
        "--plies",
        "2",
        "--top-k",
        "1",
        "--judgments",
        str(cache),
        "--sample",
        "40",
    )

    assert status == 0
    assert "heuristic at 2 plies" in output
    assert "one decision in 40" in output
    assert evaluator is not None
    assert evaluator.valued > 0
    with gzip.open(cache, "rt") as stream:
        header = json.loads(next(stream))
    assert (header["judge"], header["plies"]) == ("heuristic-top1", 2)


def test_a_sample_judges_fewer_decisions_than_all(records: Path) -> None:
    everything = report(str(records), "--plies", "0")[1]
    sampled = report(str(records), "--plies", "0", "--sample", "3")[1]

    assert 0 < judged(sampled) < judged(everything)


def test_without_a_judge_there_is_no_move_quality_and_no_champion_is_loaded(
    records: Path,
) -> None:
    status, output, errors, evaluator = report(str(records), "--no-judge")

    assert status == 0
    assert "### Move quality" not in output
    assert errors == ""
    assert evaluator is None


def test_the_arena_command_runs_the_report_command(records: Path) -> None:
    out, err = io.StringIO(), io.StringIO()

    status = main(
        [LLM_REPORT, str(records), "--no-judge"],
        stdin=io.StringIO(),
        stdout=out,
        stderr=err,
    )

    assert status == 0
    assert "### Cost and latency" in out.getvalue()
    assert err.getvalue() == ""


def test_the_champion_judges_by_default(records: Path) -> None:
    out, err = io.StringIO(), io.StringIO()

    status = llm_report_cli.main(
        [str(records), "--sample", "9"], stdout=out, stderr=err
    )

    assert status == 0
    assert "td-champion at 1 ply:" in out.getvalue()
    assert "judged 4 of 4 games" in err.getvalue()


def test_progress_is_told_every_so_many_games(
    records: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(llm_report_cli, "PROGRESS_EVERY", 2)

    _, _, errors, _ = report(str(records), "--plies", "0")

    assert errors == "judged 2 of 4 games\njudged 4 of 4 games\n"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--plies", "x"], "expected a whole number"),
        (["--sample", "0"], "a positive whole number"),
        (["--top-k", "0"], "a positive whole number"),
        ([], "the following arguments are required"),
    ],
)
def test_a_usage_error_exits_with_status_2(
    records: Path, argv: list[str], message: str
) -> None:
    arguments = argv if argv == [] else [str(records), *argv]

    status, output, errors, _ = report(*arguments)

    assert (status, output) == (2, "")
    assert message in errors


def test_no_record_is_a_usage_error(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()

    status, output, errors, _ = report(str(tmp_path / "empty"), "--no-judge")

    assert (status, output) == (2, "")
    assert "llm-report: error: no record file found" in errors


def test_a_file_that_is_not_a_record_is_a_usage_error(tmp_path: Path) -> None:
    bad = tmp_path / "bad.jsonl.gz"
    bad.write_bytes(b"not gzip")

    status, _, errors, _ = report(str(bad), "--no-judge")

    assert status == 2
    assert "cannot read the record" in errors


def test_a_missing_path_is_a_usage_error(tmp_path: Path) -> None:
    status, _, errors, _ = report(str(tmp_path / "missing.jsonl.gz"), "--no-judge")

    assert status == 2
    assert "cannot read the record" in errors


def test_a_figure_file_that_cannot_be_written_is_a_usage_error(
    records: Path, tmp_path: Path
) -> None:
    status, _, errors, _ = report(
        str(records), "--no-judge", "--results", str(tmp_path / "missing" / "r.json")
    )

    assert status == 2
    assert "error:" in errors


def test_the_help_names_the_options() -> None:
    out, err = io.StringIO(), io.StringIO()

    status = llm_report_cli.main(["--help"], stdout=out, stderr=err)

    assert status == 0
    assert "--judgments" in out.getvalue()
    assert "--ratings-log" in out.getvalue()


def test_a_bot_may_not_take_the_name_of_the_report_command() -> None:
    bot = PolicyBot(name=LLM_REPORT, summary="A bot in disguise.", build=RandomPolicy)

    with pytest.raises(InvalidConfigurationError, match="tournament report command"):
        Registry([bot])
