"""A training run: its folder, its rounds, its checkpoints, its curve and its resume."""

import csv
import json
import signal
from pathlib import Path

import numpy as np
import pytest

from backgammon_ai.arena import Summary
from backgammon_ai.td import (
    MANIFEST_FILE,
    WEIGHTS_FILE,
    Model,
    ModelChecksumError,
    Provenance,
    TDNetwork,
    load_model,
    random_network,
    save_model,
)
from backgammon_training import campaign
from backgammon_training.campaign import (
    CURVE_FILE,
    CURVE_HEADER,
    GameJob,
    RunOptions,
    RunReport,
    TrainingRun,
    has_checkpoint,
    ignore_interrupt,
    play_job,
)
from backgammon_training.errors import RunFolderError, TrainingSettingsError
from backgammon_training.evaluation import evaluate_against_pubeval
from backgammon_training.selfplay import Trajectory, game_dice, play_game
from backgammon_training.settings import TrainingSettings
from backgammon_training.weights import Weights

HIDDEN = 4
"""A tiny network keeps the runs of these tests short."""


def tiny(seed: int = 1, **changes: float) -> TrainingSettings:
    """Return settings for a tiny network."""
    values: dict[str, float] = {"hidden_units": HIDDEN, "planned_games": 100}
    values.update(changes)
    return TrainingSettings(seed=seed, **values)  # type: ignore[arg-type]


def options(games: int, **changes: int) -> RunOptions:
    """Return options that save and measure only when asked."""
    values = {"checkpoint_every": games, "evaluate_every": 0, "log_every": 1_000}
    values.update(changes)
    return RunOptions(games=games, **values)


def checksum(folder: Path) -> str:
    """Return the weights' SHA-256, as the checkpoint's manifest records it."""
    manifest = json.loads((folder / MANIFEST_FILE).read_text(encoding="utf-8"))
    digest: str = manifest["weights_sha256"]
    return digest


def quiet(_line: str) -> None:
    """Drop a line of the log."""


def trained(folder: Path, settings: TrainingSettings, games: int) -> TrainingRun:
    """Return a new run in ``folder`` that has played ``games`` games."""
    run = TrainingRun.create(folder, settings)
    run.train(options(games), log=quiet)
    return run


# --------------------------------------------------------------------------- creating


def test_a_new_run_writes_its_first_checkpoint(tmp_path: Path) -> None:
    folder = tmp_path / "first"

    run = TrainingRun.create(folder, tiny(seed=7))

    model = load_model(folder)
    assert model.dtype == "float64"
    assert model.provenance.run_id == "first"
    assert (model.provenance.games, model.provenance.seed) == (0, 7)
    assert model.provenance.hyperparameters == tiny(seed=7).hyperparameters()
    expected = random_network(7, hidden_units=HIDDEN, scale=0.1)
    np.testing.assert_array_equal(model.network.hidden_weights, expected.hidden_weights)
    assert run.games_done == 0
    assert sorted(path.name for path in folder.iterdir()) == [
        MANIFEST_FILE,
        WEIGHTS_FILE,
    ]


def test_a_run_has_the_name_it_is_given(tmp_path: Path) -> None:
    TrainingRun.create(tmp_path / "folder", tiny(), run_id="the-first-campaign")

    assert load_model(tmp_path / "folder").provenance.run_id == "the-first-campaign"


def test_a_folder_with_a_run_is_not_started_again(tmp_path: Path) -> None:
    TrainingRun.create(tmp_path, tiny())

    with pytest.raises(RunFolderError, match="already holds a run"):
        TrainingRun.create(tmp_path, tiny())


def test_has_checkpoint_looks_for_the_manifest(tmp_path: Path) -> None:
    assert not has_checkpoint(tmp_path)

    TrainingRun.create(tmp_path, tiny())

    assert has_checkpoint(tmp_path)


# --------------------------------------------------------------------------- training


def test_a_short_run_learns_and_saves_its_checkpoint(tmp_path: Path) -> None:
    folder = tmp_path / "run"
    lines: list[str] = []
    run = TrainingRun.create(folder, tiny())
    before = run.weights.copy()

    report = run.train(options(6, checkpoint_every=3, log_every=3), log=lines.append)

    assert (report.games, report.unfinished, report.stopped) == (6, 0, False)
    assert report.moves > 0
    assert run.games_done == 6
    model = load_model(folder)
    assert model.provenance.games == 6
    np.testing.assert_array_equal(
        model.network.output_weights, run.weights.output_weights
    )
    assert not np.array_equal(before.output_weights, run.weights.output_weights)
    assert not (folder / CURVE_FILE).exists()
    assert [line.split()[0] for line in lines] == ["games", "games", "done:"]
    assert sorted(path.name for path in folder.iterdir()) == [
        MANIFEST_FILE,
        WEIGHTS_FILE,
    ]


def test_the_same_seed_gives_the_same_weights_to_the_bit(tmp_path: Path) -> None:
    trained(tmp_path / "one", tiny(seed=3), 8)
    trained(tmp_path / "two", tiny(seed=3), 8)
    trained(tmp_path / "other", tiny(seed=4), 8)

    assert checksum(tmp_path / "one") == checksum(tmp_path / "two")
    assert checksum(tmp_path / "one") != checksum(tmp_path / "other")


@pytest.mark.parametrize("round_size", [1, 2])
def test_a_resumed_run_equals_an_uninterrupted_one(
    tmp_path: Path, round_size: int
) -> None:
    settings = tiny(seed=5, round_size=round_size)
    trained(tmp_path / "straight", settings, 8)
    first = trained(tmp_path / "broken", settings, 4)
    assert load_model(tmp_path / "broken").provenance.games == 4
    assert first.games_done == 4

    resumed = TrainingRun.resume(tmp_path / "broken")
    assert resumed.games_done == 4
    resumed.train(options(8), log=quiet)

    assert checksum(tmp_path / "broken") == checksum(tmp_path / "straight")
    np.testing.assert_array_equal(
        load_model(tmp_path / "broken").network.hidden_weights,
        load_model(tmp_path / "straight").network.hidden_weights,
    )


def test_a_run_asked_to_stop_ends_after_its_round_and_resumes(tmp_path: Path) -> None:
    settings = tiny(seed=6, round_size=2)
    trained(tmp_path / "straight", settings, 8)
    run = TrainingRun.create(tmp_path / "asked", settings)

    report = run.train(options(8, checkpoint_every=8), log=quiet, stop=lambda: True)

    assert report.stopped
    assert (report.games, run.games_done) == (2, 2)
    assert load_model(tmp_path / "asked").provenance.games == 2
    TrainingRun.resume(tmp_path / "asked").train(options(8), log=quiet)
    assert checksum(tmp_path / "asked") == checksum(tmp_path / "straight")


def test_a_run_that_has_played_enough_plays_nothing(tmp_path: Path) -> None:
    run = trained(tmp_path / "run", tiny(), 4)
    lines: list[str] = []

    report = run.train(options(4), log=lines.append)

    assert (report.games, report.moves, run.games_done) == (0, 0, 4)
    assert len(lines) == 1
    assert lines[0].startswith("done: 4 games in the run; this call played 0")


def test_a_run_changes_the_weights_in_the_direction_of_its_results(
    tmp_path: Path,
) -> None:
    """A tiny run: the weights change, and the values of won games rise.

    The positions just before a game is won (the winner on roll, one move from the
    end) and just before it is lost (the loser on roll) start with the same value, to
    within the noise of the first weights. After 100 games of self-play, the network
    values the first higher than the second, over fresh games.
    """
    settings = TrainingSettings(seed=1, planned_games=100)
    run = TrainingRun.create(tmp_path / "run", settings)
    initial = run.weights.copy()
    network = initial.network()
    games = [play_game(network, game_dice(777, game)) for game in range(30)]
    won = np.stack([game.inputs[-1] for game in games])
    lost = np.stack([game.inputs[-2] for game in games])

    def gap(weights: Weights) -> float:
        win_chance = weights.forward(np.concatenate([won, lost]))[1][:, 0]
        return float(win_chance[: len(won)].mean() - win_chance[len(won) :].mean())

    run.train(options(100), log=quiet)

    assert not np.array_equal(run.weights.hidden_weights, initial.hidden_weights)
    assert gap(run.weights) > gap(initial) + 0.02


# --------------------------------------------------------------------------- workers


def test_worker_processes_play_the_run_the_same(tmp_path: Path) -> None:
    settings = tiny(seed=8, round_size=4)
    trained(tmp_path / "here", settings, 8)
    run = TrainingRun.create(tmp_path / "there", settings)

    report = run.train(options(8, workers=2), log=quiet)

    assert report.games == 8
    assert checksum(tmp_path / "there") == checksum(tmp_path / "here")


def test_a_worker_plays_one_game_of_a_round() -> None:
    network = random_network(1, hidden_units=HIDDEN)

    game = play_job(GameJob(network, 1, 3, 10_000))

    assert isinstance(game, Trajectory)
    expected = play_game(network, game_dice(1, 3))
    np.testing.assert_array_equal(game.inputs, expected.inputs)


def test_a_worker_gives_up_a_game_that_does_not_end() -> None:
    network = random_network(1, hidden_units=HIDDEN)

    assert play_job(GameJob(network, 1, 3, 4)) is None


def test_a_worker_ignores_ctrl_c() -> None:
    before = signal.getsignal(signal.SIGINT)
    try:
        ignore_interrupt()

        assert signal.getsignal(signal.SIGINT) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGINT, before)


def test_a_game_that_does_not_end_is_given_up_without_learning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(campaign, "MOST_PLIES", 4)
    lines: list[str] = []
    run = TrainingRun.create(tmp_path, tiny())
    before = run.weights.copy()

    report = run.train(options(3, log_every=3), log=lines.append)

    assert (report.games, report.unfinished, report.moves) == (3, 3, 0)
    assert report.moves_per_game == 0.0
    assert run.games_done == 3
    np.testing.assert_array_equal(run.weights.output_weights, before.output_weights)
    assert "0.0 moves/game, 3 given up" in lines[0]
    assert lines[-1].endswith("0.0 moves/game, 3 given up")


# --------------------------------------------------------------------------- the curve


def test_the_curve_is_appended_at_every_evaluation(tmp_path: Path) -> None:
    folder = tmp_path / "run"
    lines: list[str] = []
    run = TrainingRun.create(folder, tiny())

    run.train(options(4, evaluate_every=2, evaluation_games=4), log=lines.append)
    resumed = TrainingRun.resume(folder)
    resumed.train(options(6, evaluate_every=2, evaluation_games=4), log=lines.append)

    with (folder / CURVE_FILE).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows[0] == list(CURVE_HEADER)
    assert [row[0] for row in rows[1:]] == ["0", "2", "4", "6"]  # none twice
    assert all(len(row) == len(CURVE_HEADER) for row in rows)
    assert all(row[5] == "4" for row in rows[1:])
    points, low, high = (float(value) for value in rows[1][1:4])
    assert low <= points <= high
    assert sum(line.startswith("curve: after") for line in lines) == 4
    assert "points/game [" in lines[0]
    assert "against PubEval, win rate" in lines[0]


def test_the_curve_starts_only_with_a_new_run(tmp_path: Path) -> None:
    run = trained(tmp_path / "run", tiny(), 2)

    run.train(options(4, evaluate_every=4, evaluation_games=4), log=quiet)

    with (tmp_path / "run" / CURVE_FILE).open(encoding="utf-8") as stream:
        assert [row.split(",")[0] for row in stream] == ["games", "4"]


# ------------------------------------------------------------------------ checkpoints


def test_a_checkpoint_replaces_the_files_as_a_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = trained(tmp_path, tiny(), 2)
    kept = (tmp_path / WEIGHTS_FILE).read_bytes()
    run.games_done = 99

    def refuse(_model: Model, _folder: Path) -> str:
        msg = "the disk is full"
        raise OSError(msg)

    monkeypatch.setattr(campaign, "save_model", refuse)
    with pytest.raises(OSError, match="the disk is full"):
        run.save()

    assert (tmp_path / WEIGHTS_FILE).read_bytes() == kept
    assert load_model(tmp_path).provenance.games == 2
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        MANIFEST_FILE,
        WEIGHTS_FILE,
    ]


# --------------------------------------------------------------------------- resuming


def test_a_resumed_run_may_tune_the_rates_but_not_its_seed(tmp_path: Path) -> None:
    trained(tmp_path, tiny(seed=1), 2)

    tuned = TrainingRun.resume(
        tmp_path, changes={"rate_end": 0.02, "planned_games": 500, "seed": 1}
    )

    assert (tuned.settings.rate_end, tuned.settings.planned_games) == (0.02, 500)
    assert tuned.settings.seed == 1
    with pytest.raises(RunFolderError, match="keeps its seed"):
        TrainingRun.resume(tmp_path, changes={"seed": 2})
    with pytest.raises(RunFolderError, match="hidden_units"):
        TrainingRun.resume(tmp_path, changes={"hidden_units": 80})


def test_a_resumed_run_is_checked_like_any_settings(tmp_path: Path) -> None:
    trained(tmp_path, tiny(), 2)

    with pytest.raises(TrainingSettingsError, match="trace_decay"):
        TrainingRun.resume(tmp_path, changes={"trace_decay": 2.0})


def test_a_folder_without_a_checkpoint_has_nothing_to_resume(tmp_path: Path) -> None:
    with pytest.raises(RunFolderError, match="no checkpoint"):
        TrainingRun.resume(tmp_path)


def test_a_float32_model_is_no_checkpoint(tmp_path: Path) -> None:
    provenance = Provenance("run", 0, 1, tiny().hyperparameters())
    network = random_network(1, hidden_units=HIDDEN)
    save_model(Model(network, provenance, dtype="float32"), tmp_path)

    with pytest.raises(RunFolderError, match="float32 model, not a float64"):
        TrainingRun.resume(tmp_path)


def test_a_model_that_was_not_trained_here_is_no_checkpoint(tmp_path: Path) -> None:
    network = random_network(1, hidden_units=HIDDEN)
    save_model(Model(network, Provenance("run", 0, 1), dtype="float64"), tmp_path)

    with pytest.raises(TrainingSettingsError, match="was not learned by"):
        TrainingRun.resume(tmp_path)


def test_a_corrupted_checkpoint_is_refused_by_the_model_loader(tmp_path: Path) -> None:
    trained(tmp_path, tiny(), 2)
    weights = tmp_path / WEIGHTS_FILE
    weights.write_bytes(weights.read_bytes() + b"\0")

    with pytest.raises(ModelChecksumError):
        TrainingRun.resume(tmp_path)


# --------------------------------------------------------------------------- options


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"games": 0}, "games: a whole number, 1 or more"),
        ({"checkpoint_every": 0}, "checkpoint_every"),
        ({"evaluate_every": -1}, "evaluate_every: a whole number, 0 or more"),
        ({"log_every": 0}, "log_every"),
        ({"workers": 0}, "workers"),
        ({"workers": 1.5}, "workers"),
        ({"evaluation_games": 3}, "evaluation_games: an even number"),
        ({"evaluation_games": 2}, "evaluation_games: an even number"),
    ],
)
def test_options_out_of_range_are_refused(
    changes: dict[str, float], message: str
) -> None:
    with pytest.raises(TrainingSettingsError, match=message):
        RunOptions(**{"games": 10, **changes})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"games": 5}, "games is 5, not a multiple of the round size 2"),
        ({"checkpoint_every": 3}, "checkpoint_every is 3"),
        ({"evaluate_every": 3}, "evaluate_every is 3"),
        ({"workers": 3}, "3 workers play the 2 games of a round"),
    ],
)
def test_options_that_split_a_round_are_refused(
    tmp_path: Path, changes: dict[str, int], message: str
) -> None:
    run = TrainingRun.create(tmp_path, tiny(round_size=2))

    with pytest.raises(TrainingSettingsError, match=message):
        run.train(options(**{"games": 4, **changes}), log=quiet)


def test_a_run_cannot_change_its_round_in_the_middle_of_one(tmp_path: Path) -> None:
    trained(tmp_path, tiny(round_size=1), 3)
    run = TrainingRun.resume(tmp_path, changes={"round_size": 2})

    with pytest.raises(TrainingSettingsError, match="games already played is 3"):
        run.train(options(8), log=quiet)


# --------------------------------------------------------------------------- the log


def test_the_speed_leaves_the_evaluations_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a scripted clock: a game takes a second, an evaluation a hundred."""
    now = [0.0]
    real_play, real_evaluate = campaign.play_job, evaluate_against_pubeval

    def slow_play(job: GameJob) -> Trajectory | None:
        now[0] += 1.0
        return real_play(job)

    def slow_evaluate(
        network: TDNetwork, *, games: int, seed: int, encoding: str
    ) -> Summary:
        now[0] += 100.0
        return real_evaluate(network, games=games, seed=seed, encoding=encoding)

    monkeypatch.setattr(campaign, "play_job", slow_play)
    monkeypatch.setattr(campaign, "evaluate_against_pubeval", slow_evaluate)
    lines: list[str] = []
    run = TrainingRun.create(tmp_path, tiny(planned_games=4))

    report = run.train(
        options(4, log_every=2, evaluate_every=2, evaluation_games=4),
        log=lines.append,
        clock=lambda: now[0],
    )

    # Evaluations after 0, 2 and 4 games; four games of a second each.
    assert (report.seconds, report.evaluation_seconds) == (304.0, 300.0)
    assert report.games_per_second == 1.0
    progress = [line for line in lines if line.startswith("games ")]
    assert len(progress) == 2
    assert progress[0].startswith("games 2/4  ")
    assert progress[0].endswith(
        "rate 0.0550  1.0 games/s  0:03:22 elapsed, 0:03:22 to go"
    )
    assert lines[-1].startswith(
        "done: 4 games in the run; this call played 4 in 0:05:04, 0:05:00 of it "
        "evaluating: 1.0 games/s training, "
    )


def test_a_report_counts_training_time_alone() -> None:
    report = RunReport(
        games=100,
        moves=6_000,
        unfinished=0,
        seconds=12.0,
        evaluation_seconds=2.0,
        stopped=False,
    )

    assert report.games_per_second == 10.0
    assert report.moves_per_game == 60.0


def test_a_report_of_no_time_or_no_game_has_no_rates() -> None:
    report = RunReport(
        games=0,
        moves=0,
        unfinished=0,
        seconds=0.0,
        evaluation_seconds=0.0,
        stopped=True,
    )

    assert report.games_per_second == 0.0
    assert report.moves_per_game == 0.0


# ------------------------------------------------ the network's shape (BG-87, Q007)

SHAPES = [
    pytest.param({"hidden_units": 5}, 3, id="tesauro-5"),
    pytest.param({"hidden_units": 6, "encoding": "expert-v1"}, 3, id="expert-6"),
    pytest.param(
        {"hidden_units": 6, "second_units": 3, "encoding": "expert-v1"}, 3, id="deep"
    ),
    pytest.param({"hidden_units": 5, "second_units": 3}, 3, id="tesauro-deep"),
]


@pytest.mark.parametrize(("shape", "version"), SHAPES)
def test_a_run_of_any_shape_trains_and_checkpoints_it(
    tmp_path: Path, shape: dict[str, object], version: int
) -> None:
    settings = TrainingSettings(seed=2, planned_games=100, **shape)  # type: ignore[arg-type]
    run = trained(tmp_path, settings, 2)

    model = load_model(tmp_path)
    manifest = json.loads((tmp_path / MANIFEST_FILE).read_text(encoding="utf-8"))

    assert model.encoding == settings.encoding
    assert model.network.layers == settings.hidden_layers
    assert model.network.inputs == settings.inputs
    assert model.dtype == "float64"
    assert model.provenance.games == run.games_done == 2
    plain = settings.encoding == "tesauro-196-v1" and settings.second_units is None
    assert manifest["format_version"] == (1 if plain else version)


@pytest.mark.parametrize("shape", [pytest.param(s.values[0], id=s.id) for s in SHAPES])
def test_a_resumed_run_of_any_shape_equals_an_uninterrupted_one(
    tmp_path: Path, shape: dict[str, object]
) -> None:
    settings = TrainingSettings(seed=5, planned_games=100, **shape)  # type: ignore[arg-type]
    trained(tmp_path / "straight", settings, 4)
    trained(tmp_path / "broken", settings, 2)

    resumed = TrainingRun.resume(tmp_path / "broken")
    assert resumed.settings == settings
    resumed.train(options(4), log=quiet)

    assert checksum(tmp_path / "broken") == checksum(tmp_path / "straight")


def test_a_resumed_run_keeps_its_encoding_and_its_layers(tmp_path: Path) -> None:
    settings = TrainingSettings(
        seed=1, hidden_units=4, second_units=2, encoding="expert-v1", planned_games=50
    )
    trained(tmp_path, settings, 2)

    with pytest.raises(RunFolderError, match="encoding"):
        TrainingRun.resume(tmp_path, changes={"encoding": "tesauro-196-v1"})
    with pytest.raises(RunFolderError, match="second_units"):
        TrainingRun.resume(tmp_path, changes={"second_units": 3})
    same = TrainingRun.resume(
        tmp_path, changes={"encoding": "expert-v1", "second_units": 2}
    )
    assert same.settings.hidden_layers == (4, 2)


def test_a_run_started_by_the_old_code_resumes_as_before(tmp_path: Path) -> None:
    """A version 1 checkpoint of Tesauro's encoding has neither a layers list nor a
    second layer, and resumes as the one-layer network it is."""
    trained(tmp_path, tiny(seed=9), 2)
    manifest = json.loads((tmp_path / MANIFEST_FILE).read_text(encoding="utf-8"))

    assert manifest["format_version"] == 1
    assert "layers" not in manifest
    assert "second_units" not in manifest["provenance"]["hyperparameters"]
    resumed = TrainingRun.resume(tmp_path)
    assert (resumed.settings.hidden_layers, resumed.settings.encoding) == (
        (HIDDEN,),
        "tesauro-196-v1",
    )


def test_the_curve_of_an_expert_run_measures_the_expert_network(tmp_path: Path) -> None:
    settings = TrainingSettings(
        seed=3, hidden_units=4, encoding="expert-v1", planned_games=10
    )
    run = TrainingRun.create(tmp_path, settings)

    run.train(options(2, evaluate_every=2, evaluation_games=4), log=quiet)

    with (tmp_path / CURVE_FILE).open(encoding="utf-8") as stream:
        rows = list(csv.reader(stream))
    assert [row[0] for row in rows[1:]] == ["0", "2"]
