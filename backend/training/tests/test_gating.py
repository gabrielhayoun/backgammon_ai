"""The gate: the decision rule, and a gate of a few games from end to end.

The games are few, so that the suite stays fast: the verdict of a seeded network
against PubEval is not the point, the report's shape and the rule are. The two verdicts
that a few games can show for sure are tested on purpose: a network against itself ends
every pair level, which fails the gate; the committed champion against an untrained
network wins every pair, which passes it.
"""

import dataclasses
import re
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from gating_test_support import (
    make_report,
    shipped_digest,
    write_champion,
    write_model,
)

from backgammon_ai.arena import Interval, Summary, Tally
from backgammon_ai.td import (
    CHAMPION_FOLDER,
    ModelFormatError,
    load_model,
    weights_digest,
)
from backgammon_training.errors import TrainingSettingsError
from backgammon_training.gating import (
    CHOICES,
    GATE_GAMES,
    UNKNOWN_COMMIT,
    current_commit,
    format_gate,
    passes,
    run_gate,
)
from backgammon_training.gating_report import GatingReport, read_report, report_path

NONE = Tally(wins=0, gammons=0, backgammons=0, points=0)
WHEN = datetime(2026, 12, 25, 12, 30, 15, 999_999, tzinfo=UTC)


def series(interval: Interval | None) -> Summary:
    """Return a series of four games with the given interval for its points."""
    return Summary(
        games=4,
        units=2,
        first=NONE,
        second=NONE,
        win_rate=0.5,
        win_interval=Interval(low=0.1, high=0.9),
        points_per_game=0.5,
        points_interval=interval,
    )


def ticks(*seconds: float) -> Callable[[], float]:
    """Return a clock that reads ``seconds`` one after the other."""
    readings = iter(seconds)
    return lambda: next(readings)


def gate(candidate: Path, **options: object) -> GatingReport:
    """Run a four-game gate with a scripted clock, date and commit."""
    arguments: dict[str, object] = {
        "champion_folder": candidate.parent / "nobody",
        "games": 4,
        "seed": 3,
        "clock": ticks(10.0, 12.5),
        "now": lambda: WHEN,
        "commit": lambda: "c0ffee",
    }
    return run_gate(candidate, **(arguments | options))  # type: ignore[arg-type]


# -------------------------------------------------------------- the decision rule


@pytest.mark.parametrize(
    ("interval", "verdict"),
    [
        (Interval(low=1e-9, high=1.0), True),
        (Interval(low=0.25, high=0.75), True),
        (Interval(low=0.0, high=1.0), False),
        (Interval(low=-1e-9, high=1.0), False),
        (Interval(low=-0.5, high=0.5), False),
        (None, False),
    ],
)
def test_the_gate_passes_only_when_the_lower_end_is_above_zero(
    interval: Interval | None, verdict: bool
) -> None:
    assert passes(series(interval)) is verdict


def test_the_standard_gate_is_10000_games_and_the_opponents_are_three() -> None:
    assert GATE_GAMES == 10_000
    assert CHOICES == ("auto", "pubeval", "champion")


# --------------------------------------------------------------- a gate of a few games


def test_a_gate_against_pubeval_writes_a_report_of_its_games(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate")

    report = gate(candidate)

    assert report.opponent_kind == "pubeval"
    assert (report.games, report.units, report.seed, report.number) == (4, 2, 3, 1)
    assert report.candidate.name == "candidate"
    assert report.opponent.name == "pubeval"
    assert report.opponent.sha256 is None
    assert report.candidate.wins + report.opponent.wins == 4
    assert report.points_low <= report.points_per_game <= report.points_high
    assert report.win_low <= report.win_rate <= report.win_high
    assert report.win_rate == report.candidate.wins / 4
    assert (report.commit, report.seconds) == ("c0ffee", 2.5)
    assert report.finished == "2026-12-25T12:30:15+00:00"
    assert read_report(report_path(candidate / "gating", 1)) == report


def test_the_untrained_candidate_loses_to_pubeval_and_fails_the_gate(
    tmp_path: Path,
) -> None:
    report = gate(write_model(tmp_path / "candidate"), games=10)

    assert report.points_per_game < 0
    assert report.passed is False


def test_the_candidate_is_gated_as_it_will_ship_in_float32(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate", dtype="float64")

    report = gate(candidate)

    plain = load_model(candidate)
    assert plain.dtype == "float64"
    assert report.candidate.sha256 == shipped_digest(candidate)
    assert report.candidate.sha256 != weights_digest(plain)


def test_a_float32_candidate_is_named_by_its_own_files_hash(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate", dtype="float32")

    report = gate(candidate)

    assert report.candidate.sha256 == weights_digest(load_model(candidate))


def test_each_gate_adds_a_numbered_report(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate")

    first = gate(candidate)
    second = gate(candidate, clock=ticks(0.0, 1.0))

    assert (first.number, second.number) == (1, 2)
    assert sorted(path.name for path in (candidate / "gating").iterdir()) == [
        "gate-0001.json",
        "gate-0002.json",
    ]


def test_the_same_seed_gives_the_same_games_and_another_seed_other_ones(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate")

    first = gate(candidate, games=12, clock=ticks(0.0, 1.0))
    again = gate(candidate, games=12, clock=ticks(0.0, 1.0))
    other = gate(candidate, games=12, seed=4, clock=ticks(0.0, 1.0))

    assert dataclasses.replace(again, number=1) == first
    assert (other.candidate, other.opponent) != (first.candidate, first.opponent)


def test_a_network_against_itself_ends_every_pair_level_and_fails(
    tmp_path: Path,
) -> None:
    candidate = write_model(
        tmp_path / "candidate", seed=2, dtype="float32", hidden_units=80
    )
    champion = tmp_path / "champion"
    write_champion(champion, seed=2, hidden_units=80)

    report = gate(candidate, champion_folder=champion, games=6)

    assert report.opponent_kind == "champion"
    assert (report.points_per_game, report.points_low, report.points_high) == (0, 0, 0)
    assert report.passed is False
    assert report.candidate.sha256 == report.opponent.sha256


def test_the_committed_champion_beats_an_untrained_network_and_passes(
    tmp_path: Path,
) -> None:
    candidate = tmp_path / "candidate"
    shutil.copytree(CHAMPION_FOLDER, candidate)
    champion = tmp_path / "champion"
    write_champion(champion, seed=2, hidden_units=80)

    report = gate(candidate, champion_folder=champion, games=20)

    assert report.opponent.name == "champion"
    assert report.points_per_game > 0
    assert report.points_low > 0
    assert report.passed is True


# ------------------------------------------------------------ choosing the opponent


def test_with_no_champion_the_opponent_is_pubeval_and_a_champion_cannot_be_asked(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate")
    nowhere = tmp_path / "nobody"

    assert gate(candidate, champion_folder=nowhere).opponent_kind == "pubeval"
    with pytest.raises(TrainingSettingsError, match="holds no champion"):
        gate(candidate, champion_folder=nowhere, opponent="champion")


def test_with_a_champion_the_opponent_is_the_champion_unless_pubeval_is_asked(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate")
    champion = tmp_path / "champion"
    digest = write_champion(champion, run_id="first-champion")

    named = gate(candidate, champion_folder=champion)
    asked = gate(candidate, champion_folder=champion, opponent="champion")
    pubeval = gate(candidate, champion_folder=champion, opponent="pubeval")

    assert named.opponent_kind == asked.opponent_kind == "champion"
    assert (named.opponent.name, named.opponent.sha256) == ("first-champion", digest)
    assert pubeval.opponent_kind == "pubeval"
    assert pubeval.opponent.sha256 is None


def test_a_champion_that_passed_no_gate_is_refused_as_an_opponent(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate")
    champion = write_model(tmp_path / "champion", dtype="float32")

    with pytest.raises(ModelFormatError, match="no gating summary"):
        gate(candidate, champion_folder=champion)


def test_a_gate_refuses_what_cannot_be_played_before_it_plays(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate")

    for games in (3, 5, 0, -2, 2):
        with pytest.raises(TrainingSettingsError, match="games: an even number, 4"):
            gate(candidate, games=games)
    with pytest.raises(TrainingSettingsError, match="opponent: one of auto"):
        gate(candidate, opponent="gnubg")
    assert not (candidate / "gating").exists()


def test_a_folder_that_holds_no_model_cannot_be_gated(tmp_path: Path) -> None:
    with pytest.raises(ModelFormatError, match=r"cannot read manifest\.json"):
        gate(tmp_path)


def test_the_start_of_the_games_is_logged(tmp_path: Path) -> None:
    candidate = write_model(tmp_path / "candidate")
    lines: list[str] = []

    gate(candidate, log=lines.append)

    assert len(lines) == 1
    assert re.fullmatch(
        r"gating 'candidate' \([0-9a-f]{12}\) against PubEval: 4 games from seed 3, "
        r"at 0 plies",
        lines[0],
    )


# ----------------------------------------------------------------- the text report


def test_the_text_report_has_the_table_the_interval_and_the_verdict(
    tmp_path: Path,
) -> None:
    candidate = write_model(tmp_path / "candidate")
    champion = tmp_path / "champion"
    write_champion(champion, seed=2)
    report = gate(candidate, champion_folder=champion, games=6)

    text = format_gate(report)

    lines = text.splitlines()
    assert lines[0] == (
        "'candidate' against the champion 'champion': 6 games from seed 3, both at "
        "0 plies."
    )
    assert "same dice, with the sides swapped" in lines[1]
    assert lines[3].split() == [
        "Wins",
        "Win",
        "rate",
        "95%",
        "interval",
        "Gammons",
        "Backgammons",
        "Points",
    ]
    assert lines[4].startswith("candidate")
    assert lines[5].startswith("champion")
    assert f"over {report.units} pairs." in text
    assert (
        "Gate 1, code c0ffee, 2.5 seconds, finished 2026-12-25T12:30:15+00:00." in text
    )
    assert ("The gate is passed" in text) is report.passed


def test_the_text_report_says_so_when_the_gate_is_not_passed() -> None:
    text = format_gate(make_report(low=-0.1, mean=0.0, high=0.1))

    assert "against PubEval" in text
    assert (
        "The gate is not passed: the lower end of the interval, -0.100, is not above"
        in text
    )
    assert "The gate is passed" not in format_gate(
        make_report(low=0.0, mean=0.1, high=0.2)
    )
    assert "The gate is passed" in format_gate(make_report())


# ------------------------------------------------------------------ the commit


def test_the_commit_is_the_checkouts_head_with_dirty_when_it_has_changes() -> None:
    assert re.fullmatch(r"[0-9a-f]{40}(-dirty)?", current_commit())


def test_without_a_repository_the_commit_is_unknown(tmp_path: Path) -> None:
    assert current_commit(tmp_path) == UNKNOWN_COMMIT == "unknown"


def test_without_git_the_commit_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)

    assert current_commit() == UNKNOWN_COMMIT


def test_a_git_that_cannot_run_leaves_the_commit_unknown(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: str(tmp_path / "git"))

    assert current_commit() == UNKNOWN_COMMIT
