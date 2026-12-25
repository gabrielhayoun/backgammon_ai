"""The gating report: its JSON, its strict reader, and the files it is kept in."""

import dataclasses
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from gating_test_support import SHA_A, SHA_B, make_report

from backgammon_ai.td import GatingSummary
from backgammon_training.errors import GatingReportError, TrainingError
from backgammon_training.gating_report import (
    GATING_FOLDER,
    PLIES,
    REPORT_FORMAT,
    REPORT_VERSION,
    Contender,
    GatingReport,
    next_number,
    parse_report,
    read_report,
    report_json,
    report_numbers,
    report_path,
    write_report,
)

type Document = dict[str, object]

CHAMPION = make_report(kind="champion", opponent_sha=SHA_B)


def document_of(report: GatingReport) -> Document:
    """Return the JSON object a report is written as."""
    document: Document = json.loads(report_json(report))
    return document


def with_field(name: str, value: object) -> Callable[[Document], Document]:
    """Return a change that sets a field of the report's object."""
    return lambda document: document | {name: value}


def with_candidate(**fields: object) -> Callable[[Document], Document]:
    """Return a change that sets fields of the report's candidate."""

    def change(document: Document) -> Document:
        side = document["candidate"]
        assert isinstance(side, dict)
        return document | {"candidate": side | fields}

    return change


def with_opponent(**fields: object) -> Callable[[Document], Document]:
    """Return a change that sets fields of the report's opponent."""

    def change(document: Document) -> Document:
        side = document["opponent"]
        assert isinstance(side, dict)
        return document | {"opponent": side | fields}

    return change


def without(name: str) -> Callable[[Document], Document]:
    """Return a change that removes a field from the report's object."""
    return lambda document: {k: v for k, v in document.items() if k != name}


# ----------------------------------------------------------------- the report


def test_a_report_is_written_as_json_with_its_fields_in_order() -> None:
    text = report_json(CHAMPION)
    document = json.loads(text)

    assert text.startswith(
        f'{{\n  "format": "{REPORT_FORMAT}",\n  "format_version": 1,'
    )
    assert text.endswith("}\n")
    assert list(document)[:6] == [
        "format",
        "format_version",
        "number",
        "opponent_kind",
        "plies",
        "games",
    ]
    assert document["plies"] == PLIES == 0
    assert document["units"] == 5_000
    assert document["passed"] is True
    assert document["candidate"] == {
        "name": "candidate",
        "weights_sha256": SHA_A,
        "wins": 5_600,
        "gammons": 1_000,
        "backgammons": 30,
        "points": 3_000,
    }
    assert REPORT_VERSION == 1


@pytest.mark.parametrize(
    "report",
    [
        make_report(),
        CHAMPION,
        make_report(low=-0.1, mean=0.0, high=0.1),
        make_report(mean=0.1 + 0.2, low=0.1, high=0.7),
    ],
    ids=["pubeval", "champion", "failed", "awkward floats"],
)
def test_a_report_comes_back_from_its_json_exactly(report: GatingReport) -> None:
    assert parse_report(report_json(report)) == report


def test_the_verdict_is_the_lower_end_of_the_interval_above_zero() -> None:
    above = make_report(low=1e-12, mean=0.1, high=0.2)
    at = make_report(low=0.0, mean=0.1, high=0.2)
    below = make_report(low=-1e-12, mean=0.1, high=0.2)

    assert (above.passed, at.passed, below.passed) == (True, False, False)
    assert document_of(at)["passed"] is False


def test_a_report_has_one_unit_for_each_pair_of_games() -> None:
    assert make_report(games=10_000).units == 5_000
    assert make_report(games=6).units == 3


def test_a_report_gives_the_summary_a_champions_manifest_carries() -> None:
    assert CHAMPION.summary() == GatingSummary(
        opponent="champion",
        opponent_sha256=SHA_B,
        games=10_000,
        seed=0,
        points_per_game=0.3,
        points_low=0.2,
        points_high=0.4,
        win_rate=0.56,
        gammons=1_000,
        backgammons=30,
        commit="c0ffee",
    )
    assert make_report().summary().opponent_sha256 is None


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"games": 5}, "games: an even number"),
        ({"games": 0}, "games: an even number"),
        ({"points_per_game": 3.5, "points_high": 4.0}, "points_per_game: between"),
        ({"points_low": 0.5}, "points: the interval 0.5 to 0.4 does not hold"),
        ({"points_high": 0.1}, "points: the interval 0.2 to 0.1 does not hold"),
        ({"win_low": 0.6}, "win: the interval 0.6 to 0.57 does not hold"),
        ({"win_rate": 1.2, "win_high": 1.3}, "win_rate: between 0 and 1"),
        ({"win_low": -0.1}, "win_low: between 0 and 1"),
        ({"win_high": 1.5, "win_rate": 0.56}, "win_high: between 0 and 1"),
        ({"opponent_kind": "champion"}, "opponent: a weights_sha256 for a champion"),
        ({"finished": "yesterday"}, "finished: an ISO 8601 date and time"),
    ],
)
def test_a_report_refuses_fields_that_contradict_a_gate(
    fields: dict[str, object], message: str
) -> None:
    with pytest.raises(GatingReportError, match=message):
        dataclasses.replace(make_report(), **fields)  # type: ignore[arg-type]


def test_a_report_refuses_sides_that_do_not_add_up() -> None:
    report = make_report()
    short = dataclasses.replace(report.candidate, wins=5_700)
    unnamed = dataclasses.replace(report.candidate, sha256=None)
    hashed = dataclasses.replace(report.opponent, sha256=SHA_B)

    with pytest.raises(
        GatingReportError, match="5700 and 4400 do not make the 10000 games"
    ):
        dataclasses.replace(report, candidate=short)
    with pytest.raises(
        GatingReportError, match="candidate: a network's weights_sha256"
    ):
        dataclasses.replace(report, candidate=unnamed)
    with pytest.raises(GatingReportError, match="null for PubEval"):
        dataclasses.replace(report, opponent=hashed)


def test_a_contender_cannot_win_more_gammons_than_games() -> None:
    with pytest.raises(GatingReportError, match="cannot exceed the wins, 10"):
        Contender(name="x", sha256=None, wins=10, gammons=7, backgammons=4, points=20)


# --------------------------------------------------------------- the reader


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (with_field("format", "other"), "not a gating report"),
        (without("format"), "not a gating report"),
        (with_field("format_version", 2), "this code reads version 1 only"),
        (with_field("format_version", True), "this code reads version 1 only"),
        (without("seed"), "missing seed"),
        (with_field("extra", 1), "unexpected extra"),
        (with_field("number", 0), "number: a whole number, 1 or more"),
        (with_field("number", "1"), "number: a whole number"),
        (with_field("games", True), "games: a whole number, 2 or more"),
        (with_field("games", 9_999), "games: an even number"),
        (with_field("seed", -1), "seed: a whole number, 0 or more"),
        (with_field("opponent_kind", "gnubg"), "opponent_kind: 'pubeval' or"),
        (with_field("points_per_game", "0.3"), "points_per_game: a finite number"),
        (with_field("points_low", None), "points_low: a finite number"),
        (with_field("win_rate", True), "win_rate: a finite number"),
        (with_field("seconds", float("nan")), "seconds: a finite number"),
        (with_field("commit", ""), "commit: a text of at least one character"),
        (with_field("finished", 5), "finished: a text of at least one"),
        (with_field("plies", 1), "this code gates at 0 plies only"),
        (with_field("plies", "0"), "this code gates at 0 plies only"),
        (with_field("units", 4_999), "units: 4999, but 10000 games make 5000"),
        (with_field("units", 5_000.0), "units: 5000.0, but"),
        (with_field("passed", False), "passed: False, but the interval's lower end"),
        (with_field("passed", 1), "passed: 1, but the interval's lower end"),
        (with_field("candidate", []), "candidate: not a JSON object"),
        (with_field("opponent", None), "opponent: not a JSON object"),
        (with_candidate(extra=1), "candidate: unexpected extra"),
        (with_candidate(wins=None), "candidate: wins: a whole number"),
        (with_candidate(name=""), "candidate: name: a text of at least one"),
        (with_candidate(weights_sha256="abc"), "candidate: weights_sha256: 64 hex"),
        (with_candidate(weights_sha256="A" * 64), "candidate: weights_sha256: 64 hex"),
        (with_candidate(weights_sha256=None), "candidate: a network's weights_sha256"),
        (with_opponent(weights_sha256=SHA_B), "opponent: a weights_sha256 for a champ"),
        (with_opponent(points=-1), "opponent: points: a whole number, 0 or more"),
    ],
)
def test_a_report_that_breaks_the_format_is_refused(
    change: Callable[[Document], object], message: str
) -> None:
    text = json.dumps(change(document_of(make_report())))

    with pytest.raises(GatingReportError, match=message):
        parse_report(text)


@pytest.mark.parametrize("text", ["", "{", "[]", "3", "null", '"text"'])
def test_text_that_is_not_a_json_object_is_refused(text: str) -> None:
    with pytest.raises(GatingReportError, match=r"not JSON|not a JSON object"):
        parse_report(text)


def test_whole_numbers_are_read_as_the_floats_they_stand_for() -> None:
    document = document_of(make_report(low=0.0, mean=0.0, high=1.0))
    document |= {"points_low": 0, "points_per_game": 0, "points_high": 1}

    report = parse_report(json.dumps(document))

    assert (report.points_low, report.points_per_game, report.points_high) == (0, 0, 1)
    assert type(report.points_per_game) is float


def test_a_report_that_was_edited_to_say_it_passed_is_refused() -> None:
    failed = document_of(make_report(low=-0.1, mean=0.0, high=0.1))
    failed["passed"] = True

    with pytest.raises(GatingReportError, match="passed: True, but the interval"):
        parse_report(json.dumps(failed))


def test_every_report_error_is_a_training_error() -> None:
    assert issubclass(GatingReportError, TrainingError)


# ---------------------------------------------------------------- the files


def test_reports_are_numbered_files_of_a_gating_folder(tmp_path: Path) -> None:
    assert report_path(tmp_path, 7) == tmp_path / "gate-0007.json"
    assert report_path(tmp_path, 12345).name == "gate-12345.json"
    assert GATING_FOLDER == "gating"


def test_the_next_number_is_one_more_than_the_last(tmp_path: Path) -> None:
    folder = tmp_path / GATING_FOLDER
    assert (report_numbers(folder), next_number(folder)) == ([], 1)

    folder.mkdir()
    for name in ("gate-0001.json", "gate-0003.json", "notes.txt", "gate-1.json"):
        (folder / name).write_text("{}")

    assert report_numbers(folder) == [1, 3]
    assert next_number(folder) == 4


def test_a_report_is_written_into_its_folder_and_read_back(tmp_path: Path) -> None:
    folder = tmp_path / "gating"

    path = write_report(CHAMPION, folder)

    assert path == folder / "gate-0001.json"
    assert path.read_text(encoding="utf-8") == report_json(CHAMPION)
    assert read_report(path) == CHAMPION


def test_a_report_that_cannot_be_read_names_its_file(tmp_path: Path) -> None:
    missing = tmp_path / "gate-0001.json"
    broken = tmp_path / "gate-0002.json"
    broken.write_text("{}", encoding="utf-8")
    binary = tmp_path / "gate-0003.json"
    binary.write_bytes(b"\xff\xfe\x00")

    with pytest.raises(GatingReportError, match=r"gate-0001\.json: cannot read"):
        read_report(missing)
    with pytest.raises(
        GatingReportError, match=r"gate-0002\.json: not a gating report"
    ):
        read_report(broken)
    with pytest.raises(GatingReportError, match=r"gate-0003\.json: cannot read"):
        read_report(binary)
