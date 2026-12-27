"""The ``backgammon-train`` command line, run through ``main`` with scripted streams."""

import io
import json
import os
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from backgammon_ai.td import MANIFEST_FILE, load_model
from backgammon_training import cli
from backgammon_training.campaign import CURVE_FILE
from backgammon_training.cli import INTERRUPTED, main

QUICK = [
    "--hidden-units",
    "4",
    "--evaluate-every",
    "0",
    "--checkpoint-every",
    "2",
    "--log-every",
    "2",
]
"""Options of a run that is over in a second."""


def run_cli(*argv: str) -> tuple[int, str, str]:
    """Run the command with ``argv``; return its status, its output and its errors."""
    stdout, stderr = io.StringIO(), io.StringIO()
    status = main(list(argv), stdout=stdout, stderr=stderr)
    return status, stdout.getvalue(), stderr.getvalue()


def test_a_new_run_trains_logs_and_saves(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"

    status, output, errors = run_cli(str(folder), "--games", "4", "--seed", "3", *QUICK)

    assert (status, errors) == (0, "")
    lines = output.splitlines()
    assert lines[0] == "starting run 'campaign'"
    assert lines[1] == (
        "seed 3, 4 hidden units, lambda 0.7, rate 0.1 to 0.01 over 4 games, rounds of 1"
    )
    assert [line.split()[0] for line in lines[2:]] == ["games", "games", "done:"]
    assert "games/s training" in lines[-1]
    model = load_model(folder)
    assert (model.provenance.games, model.provenance.seed) == (4, 3)
    assert model.dtype == "float64"


def test_a_run_is_resumed_from_its_checkpoint(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"
    run_cli(str(folder), "--games", "2", "--seed", "3", *QUICK)

    status, output, _ = run_cli(str(folder), "--games", "4", *QUICK)

    assert status == 0
    assert output.startswith("resuming run 'campaign' from 2 games\nseed 3, 4 hidden")
    assert load_model(folder).provenance.games == 4


def test_a_resumed_run_may_be_tuned(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"
    run_cli(str(folder), "--games", "2", "--seed", "3", "--rate-end", "0.02", *QUICK)

    _, output, _ = run_cli(
        str(folder), "--games", "4", "--rate-end", "0.005", "--planned-games", "9"
    )

    assert "rate 0.1 to 0.005 over 9 games" in output


def test_the_curve_is_logged_and_written(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"

    _, output, _ = run_cli(
        str(folder),
        "--games",
        "2",
        "--hidden-units",
        "4",
        "--evaluate-every",
        "2",
        "--evaluation-games",
        "4",
    )

    assert output.count("curve: after") == 2
    assert (folder / CURVE_FILE).is_file()


def test_worker_processes_are_asked_for_with_a_round_to_share(tmp_path: Path) -> None:
    status, _, _ = run_cli(
        str(tmp_path / "campaign"),
        "--games",
        "4",
        "--workers",
        "2",
        "--round-size",
        "2",
        *QUICK,
    )

    assert status == 0


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--games", "5", "--round-size", "2"], "games is 5, not a multiple"),
        (["--games", "4", "--workers", "2"], "2 workers play the 1 games"),
        (["--games", "0"], "games: a whole number, 1 or more"),
        (["--games", "4", "--trace-decay", "3"], "trace_decay: a number from 0 to 1"),
        (["--games", "4", "--evaluation-games", "3"], "evaluation_games"),
    ],
)
def test_a_run_that_cannot_go_is_a_usage_error(
    tmp_path: Path, argv: list[str], message: str
) -> None:
    status, output, errors = run_cli(str(tmp_path / "campaign"), *argv, *QUICK[:2])

    assert status == 2
    assert errors.startswith("backgammon-train: error: ")
    assert message in errors
    assert "done:" not in output
    assert not (tmp_path / "campaign").exists()  # nothing is left behind


def test_a_resumed_run_keeps_its_seed(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"
    run_cli(str(folder), "--games", "2", "--seed", "3", *QUICK)

    status, _, errors = run_cli(str(folder), "--games", "4", "--seed", "4")

    assert status == 2
    assert "keeps its seed" in errors


def test_a_corrupt_checkpoint_is_reported(tmp_path: Path) -> None:
    folder = tmp_path / "campaign"
    run_cli(str(folder), "--games", "2", *QUICK)
    (folder / MANIFEST_FILE).write_text("not json", encoding="utf-8")

    status, _, errors = run_cli(str(folder), "--games", "4")

    assert status == 2
    assert errors.startswith("backgammon-train: error: ")


def test_the_arguments_are_checked_by_argparse(tmp_path: Path) -> None:
    status, _, errors = run_cli(str(tmp_path))

    assert status == 2
    assert "--games" in errors


def test_help_exits_cleanly() -> None:
    status, output, _ = run_cli("--help")

    assert status == 0
    assert "backgammon-train" in output


def test_a_run_asked_to_stop_exits_130_with_a_checkpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @contextmanager
    def stop_at_once() -> Iterator[object]:
        yield lambda: True

    monkeypatch.setattr(cli, "_graceful_stop", stop_at_once)
    folder = tmp_path / "campaign"

    status, output, _ = run_cli(str(folder), "--games", "6", *QUICK)

    assert status == INTERRUPTED == 130
    assert output.splitlines()[-1].startswith("stopped: 1 games in the run")
    assert load_model(folder).provenance.games == 1


def test_the_first_ctrl_c_asks_for_a_stop_and_the_second_interrupts() -> None:
    before = signal.getsignal(signal.SIGINT)

    with cli._graceful_stop() as asked:
        assert not asked()
        os.kill(os.getpid(), signal.SIGINT)
        assert asked()
        assert signal.getsignal(signal.SIGINT) is before  # the next one is not graceful
    assert signal.getsignal(signal.SIGINT) is before


def test_the_handler_is_restored_when_no_ctrl_c_comes() -> None:
    before = signal.getsignal(signal.SIGINT)

    with cli._graceful_stop() as asked:
        assert signal.getsignal(signal.SIGINT) is not before
        assert not asked()

    assert signal.getsignal(signal.SIGINT) is before


# ------------------------------------------------ the network's shape (BG-87, Q007)

FAST = ["--evaluate-every", "0", "--checkpoint-every", "2", "--log-every", "2"]


def test_the_expert_encoding_and_two_layers_are_flags(tmp_path: Path) -> None:
    folder = tmp_path / "deep"

    status, output, errors = run_cli(
        str(folder),
        "--games",
        "2",
        "--seed",
        "3",
        "--encoding",
        "expert-v1",
        "--hidden-layers",
        "6,3",
        *FAST,
    )

    assert (status, errors) == (0, "")
    assert output.splitlines()[1] == (
        "seed 3, 6-3 hidden units on the expert-v1 inputs, lambda 0.7, rate 0.1 to "
        "0.01 over 2 games, rounds of 1"
    )
    model = load_model(folder)
    assert (model.encoding, model.network.layers, model.network.inputs) == (
        "expert-v1",
        (6, 3),
        229,
    )
    assert json.loads((folder / MANIFEST_FILE).read_text())["format_version"] == 3


def test_a_new_run_with_no_shape_flag_is_the_default_network(tmp_path: Path) -> None:
    folder = tmp_path / "default"

    status, output, _ = run_cli(str(folder), "--games", "2", "--seed", "3", *FAST)

    assert status == 0
    assert output.splitlines()[1].startswith("seed 3, 80 hidden units, lambda")
    model = load_model(folder)
    assert (model.encoding, model.network.layers) == ("tesauro-196-v1", (80,))


def test_hidden_layers_of_one_number_is_hidden_units(tmp_path: Path) -> None:
    layers = tmp_path / "layers"
    units = tmp_path / "units"

    run_cli(str(layers), "--games", "2", "--seed", "3", "--hidden-layers", "5", *FAST)
    run_cli(str(units), "--games", "2", "--seed", "3", "--hidden-units", "5", *FAST)

    assert (layers / "weights.npz").read_bytes() == (units / "weights.npz").read_bytes()
    assert load_model(layers).network.layers == (5,)


def test_an_old_run_folder_resumes_with_hidden_units(tmp_path: Path) -> None:
    folder = tmp_path / "old"
    run_cli(str(folder), "--games", "2", "--seed", "3", *QUICK)

    status, output, _ = run_cli(str(folder), "--games", "4", *QUICK)

    assert status == 0
    assert output.startswith("resuming run 'old' from 2 games\nseed 3, 4 hidden units")


def test_a_resumed_run_refuses_another_shape(tmp_path: Path) -> None:
    folder = tmp_path / "shape"
    run_cli(str(folder), "--games", "2", "--seed", "3", "--hidden-layers", "4,2", *FAST)

    for flags in (["--hidden-layers", "4"], ["--hidden-units", "4"]):
        status, _, errors = run_cli(str(folder), "--games", "4", *flags, *FAST)
        assert status == 2
        assert "keeps its network's shape" in errors
    status, _, errors = run_cli(
        str(folder), "--games", "4", "--encoding", "expert-v1", *FAST
    )
    assert (status, "encoding" in errors) == (2, True)
    status, _, _ = run_cli(str(folder), "--games", "4", "--hidden-layers", "4,2", *FAST)
    assert status == 0


@pytest.mark.parametrize(
    "flags",
    [
        ["--hidden-layers", "4,2,1"],
        ["--hidden-layers", "0"],
        ["--hidden-layers", "a"],
        ["--hidden-layers", ""],
        ["--hidden-layers", "4", "--hidden-units", "4"],
    ],
)
def test_bad_layers_are_a_usage_error_and_leave_nothing(
    tmp_path: Path, flags: list[str]
) -> None:
    folder = tmp_path / "bad"

    status, _, errors = run_cli(str(folder), "--games", "2", *flags, *FAST)

    assert status == 2
    assert errors.startswith("backgammon-train: error:")
    assert not folder.exists()


def test_an_unknown_encoding_is_refused_by_the_parser(tmp_path: Path) -> None:
    status, _, errors = run_cli(
        str(tmp_path / "x"), "--games", "2", "--encoding", "nope"
    )

    assert status == 2
    assert "invalid choice" in errors
