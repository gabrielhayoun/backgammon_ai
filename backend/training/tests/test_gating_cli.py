"""The ``backgammon-gate`` and ``backgammon-promote`` commands, on scripted streams."""

import io
import re
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from gating_test_support import write_champion, write_model, write_report_for

from backgammon_ai.td import CHAMPION_FOLDER, MANIFEST_FILE, load_champion
from backgammon_training import gating_cli
from backgammon_training.gating_cli import FAILED, gate_main, promote_main
from backgammon_training.gating_report import read_report, report_path


def run(main: Callable[..., int], *argv: str) -> tuple[int, str, str]:
    """Run a command with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue(), stderr.getvalue()


@pytest.fixture
def candidate(tmp_path: Path) -> Path:
    """Return a float64 candidate, as a training run leaves it."""
    return write_model(tmp_path / "candidate", seed=1, dtype="float64")


# ------------------------------------------------------------- backgammon-gate


def test_a_gate_that_is_not_passed_exits_1_says_so_and_still_writes_its_report(
    candidate: Path, tmp_path: Path
) -> None:
    nobody = str(tmp_path / "nobody")

    status, output, errors = run(
        gate_main, str(candidate), "--games", "6", "--seed", "3", "--champion", nobody
    )

    assert status == FAILED == 1
    lines = output.splitlines()
    assert lines[0].startswith("gating 'candidate' (")
    assert lines[0].endswith("against PubEval: 6 games from seed 3, at 0 plies")
    assert "'candidate' against PubEval: 6 games from seed 3" in output
    assert "The gate is not passed" in output
    assert errors.startswith("backgammon-gate: the gate failed: the lower end of the")
    assert "is not above zero" in errors
    report = read_report(report_path(candidate / "gating", 1))
    assert (report.games, report.seed, report.passed) == (6, 3, False)


def test_a_gate_that_is_passed_exits_0(tmp_path: Path) -> None:
    strong = tmp_path / "strong"
    shutil.copytree(CHAMPION_FOLDER, strong)
    champion = tmp_path / "champion"
    write_champion(champion, hidden_units=80)

    status, output, errors = run(
        gate_main,
        str(strong),
        "--games",
        "20",
        "--seed",
        "3",
        "--champion",
        str(champion),
    )

    assert (status, errors) == (0, "")
    assert "against the champion 'champion': 20 games from seed 3" in output
    assert "The gate is passed" in output
    assert read_report(report_path(strong / "gating", 1)).passed


def test_a_network_does_not_beat_itself(tmp_path: Path) -> None:
    network = write_model(
        tmp_path / "candidate", seed=2, dtype="float32", hidden_units=80
    )
    champion = tmp_path / "champion"
    write_champion(champion, seed=2, hidden_units=80)

    status, _, errors = run(
        gate_main,
        str(network),
        "--games",
        "6",
        "--opponent",
        "champion",
        "--champion",
        str(champion),
    )

    assert status == FAILED
    assert (
        "the lower end of the points-per-game interval, +0.000, is not above" in errors
    )


def test_a_game_that_never_ends_stops_the_gate_with_status_2(
    tmp_path: Path,
) -> None:
    # an untrained network of 4 hidden units that plays itself for ever, from seed 0
    network = write_model(tmp_path / "candidate", seed=2, dtype="float32")
    champion = tmp_path / "champion"
    write_champion(champion, seed=2)

    status, output, errors = run(
        gate_main, str(network), "--games", "6", "--champion", str(champion)
    )

    assert status == 2
    assert errors == (
        "backgammon-gate: error: the game did not end within 10000 steps\n"
    )
    assert not (network / "gating").exists()
    assert output.count("\n") == 1


def test_without_champion_flag_the_gate_looks_in_the_committed_folder(
    candidate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "models" / "champion"
    write_champion(folder, run_id="reigning")
    monkeypatch.setattr(gating_cli, "CHAMPION_FOLDER", folder)

    _, output, _ = run(gate_main, str(candidate), "--games", "4")

    assert "against the champion 'reigning'" in output


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["{missing}"], "backgammon-gate: error: .*cannot read manifest.json"),
        (["{candidate}", "--games", "5"], "error: games: an even number, 4 or more"),
        (["{candidate}", "--games", "2"], "error: games: an even number, 4 or more"),
        (
            ["{candidate}", "--opponent", "champion", "--champion", "{missing}"],
            "error: opponent: champion, but .* holds no champion",
        ),
        (
            ["{candidate}", "--champion", "{candidate}"],
            "error: .*no gating summary",
        ),
    ],
)
def test_a_gate_that_cannot_be_played_exits_2_and_says_why(
    candidate: Path, tmp_path: Path, arguments: list[str], message: str
) -> None:
    filled = [
        argument.format(candidate=candidate, missing=tmp_path / "missing")
        for argument in arguments
    ]

    status, output, errors = run(gate_main, *filled)

    assert status == 2
    assert output == ""
    assert errors.count("\n") == 1
    assert re.search(message, errors)
    assert not (candidate / "gating").exists()


@pytest.mark.parametrize(
    "arguments",
    [[], ["--seed", "1"], ["x", "--opponent", "gnubg"], ["x", "--games", "many"]],
    ids=repr,
)
def test_a_command_line_that_argparse_refuses_exits_2(arguments: list[str]) -> None:
    status, output, errors = run(gate_main, *arguments)

    assert (status, output) == (2, "")
    assert errors.startswith("usage: backgammon-gate")


def test_the_help_of_the_gate_says_what_it_does() -> None:
    status, output, errors = run(gate_main, "--help")

    assert (status, errors) == (0, "")
    assert "--opponent {auto,pubeval,champion}" in output
    assert "10,000" in output


# --------------------------------------------------------- backgammon-promote


def test_a_candidate_with_a_passing_report_is_promoted(
    candidate: Path, tmp_path: Path
) -> None:
    write_report_for(candidate)
    champion = tmp_path / "models" / "champion"

    status, output, errors = run(
        promote_main, str(candidate), "--champion", str(champion)
    )

    assert (status, errors) == (0, "")
    assert output.startswith(f"promoted 'candidate' to the champion in {champion}: ")
    assert (
        "+0.300 points a game, 95% interval +0.200 to +0.400, over 10,000 games"
        in output
    )
    assert load_champion(champion).provenance.run_id == "candidate"


def test_a_report_can_be_named(candidate: Path, tmp_path: Path) -> None:
    write_report_for(candidate, number=1)
    write_report_for(candidate, number=2, low=-0.1, mean=0.0, high=0.1)
    champion = tmp_path / "champion"
    older = report_path(candidate / "gating", 1)

    status, _, errors = run(
        promote_main,
        str(candidate),
        "--champion",
        str(champion),
        "--report",
        str(older),
    )

    assert status == FAILED
    assert errors.startswith("backgammon-promote: refused: ")
    assert "stale report" in errors
    assert not champion.exists()


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"low": -0.1, "mean": 0.0, "high": 0.1}, "failed gate"),
        ({"games": 100}, "short gate"),
        ({"candidate_sha": "a" * 64}, "foreign report"),
        ({"kind": "champion", "opponent_sha": "b" * 64}, "stale report"),
    ],
)
def test_a_refused_promotion_exits_1_with_its_own_message_and_writes_nothing(
    candidate: Path, tmp_path: Path, fields: dict[str, object], message: str
) -> None:
    write_report_for(candidate, **fields)  # type: ignore[arg-type]
    champion = tmp_path / "champion"

    status, output, errors = run(
        promote_main, str(candidate), "--champion", str(champion)
    )

    assert (status, output) == (FAILED, "")
    assert errors.startswith("backgammon-promote: refused: ")
    assert message in errors
    assert errors.count("\n") == 1
    assert not champion.exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ["{candidate}"],
        ["{missing}"],
        ["{candidate}", "--report", "{missing}"],
    ],
)
def test_a_promotion_that_cannot_be_made_exits_2(
    candidate: Path, tmp_path: Path, arguments: list[str]
) -> None:
    filled = [
        argument.format(candidate=candidate, missing=tmp_path / "missing")
        for argument in arguments
    ]

    status, output, errors = run(
        promote_main, *filled, "--champion", str(tmp_path / "champion")
    )

    assert (status, output) == (2, "")
    assert errors.startswith("backgammon-promote: error: ")
    assert not (tmp_path / "champion").exists()


def test_a_command_line_that_argparse_refuses_exits_2_for_the_promotion() -> None:
    status, _, errors = run(promote_main)

    assert status == 2
    assert errors.startswith("usage: backgammon-promote")


def test_the_help_of_the_promotion_names_its_report() -> None:
    status, output, _ = run(promote_main, "--help")

    assert status == 0
    assert "--report REPORT" in output


# ------------------------------------------------------------- the two together


def test_a_candidate_that_lost_its_gate_cannot_be_promoted(
    candidate: Path, tmp_path: Path
) -> None:
    nobody = str(tmp_path / "nobody")
    champion = str(tmp_path / "champion")
    gated, _, _ = run(gate_main, str(candidate), "--games", "6", "--champion", nobody)

    promoted, _, errors = run(promote_main, str(candidate), "--champion", champion)

    assert (gated, promoted) == (FAILED, FAILED)
    assert "failed gate" in errors
    assert not (tmp_path / "champion" / MANIFEST_FILE).exists()
