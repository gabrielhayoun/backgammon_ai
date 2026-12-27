"""The learner's settings: their ranges, the learning-rate schedule and the manifest."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from backgammon_ai.td import Provenance
from backgammon_training.errors import TrainingSettingsError
from backgammon_training.settings import (
    ALGORITHM,
    PLANNED_GAMES,
    RATE_END,
    RATE_START,
    TRACE_DECAY,
    TrainingSettings,
)


def test_the_defaults_are_the_plans() -> None:
    settings = TrainingSettings(seed=3)

    assert (settings.trace_decay, settings.rate_start, settings.rate_end) == (
        0.7,
        0.1,
        0.01,
    )
    assert (TRACE_DECAY, RATE_START, RATE_END) == (0.7, 0.1, 0.01)
    assert settings.hidden_units == 80
    assert settings.initial_scale == 0.1
    assert settings.planned_games == PLANNED_GAMES
    assert settings.round_size == 1


def test_the_rate_falls_in_a_straight_line_and_stays_at_its_end() -> None:
    settings = TrainingSettings(seed=0, planned_games=100)

    assert settings.learning_rate(0) == 0.1
    assert settings.learning_rate(50) == pytest.approx(0.055)
    assert settings.learning_rate(100) == pytest.approx(0.01)
    assert settings.learning_rate(10_000) == 0.01


@given(st.integers(0, 10_000), st.integers(1, 5_000))
def test_the_rate_never_rises_and_stays_between_its_ends(
    game: int, planned: int
) -> None:
    settings = TrainingSettings(seed=0, planned_games=planned)

    assert 0.01 - 1e-15 <= settings.learning_rate(game) <= 0.1
    assert settings.learning_rate(game + 1) <= settings.learning_rate(game) + 1e-15


def test_a_constant_rate_is_allowed() -> None:
    settings = TrainingSettings(seed=0, rate_start=0.05, rate_end=0.05)

    assert settings.learning_rate(10) == 0.05


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"seed": -1}, "seed: a whole number, 0 or more"),
        ({"seed": True}, "seed"),
        ({"seed": 1.5}, "seed"),
        ({"hidden_units": 0}, "hidden_units: a whole number, 1 or more"),
        ({"planned_games": 0}, "planned_games"),
        ({"round_size": 0}, "round_size"),
        ({"initial_scale": 0.0}, "initial_scale: a positive number"),
        ({"initial_scale": float("nan")}, "initial_scale: a finite number"),
        ({"trace_decay": 1.5}, "trace_decay: a number from 0 to 1"),
        ({"trace_decay": -0.1}, "trace_decay"),
        ({"trace_decay": "0.7"}, "trace_decay: a finite number"),
        ({"trace_decay": True}, "trace_decay: a finite number"),
        ({"rate_start": 0.0}, "the learning rate falls"),
        ({"rate_end": 0.0}, "the learning rate falls"),
        ({"rate_start": 0.01, "rate_end": 0.1}, "the learning rate falls"),
        ({"rate_start": float("inf")}, "rate_start: a finite number"),
    ],
)
def test_a_setting_out_of_range_is_refused(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(TrainingSettingsError, match=message):
        TrainingSettings(**{"seed": 1, **changes})  # type: ignore[arg-type]


def test_the_settings_travel_in_a_manifests_provenance() -> None:
    settings = TrainingSettings(
        seed=9, hidden_units=12, trace_decay=0.5, planned_games=300, round_size=4
    )
    hyperparameters = settings.hyperparameters()
    provenance = Provenance("run", games=40, seed=9, hyperparameters=hyperparameters)

    assert hyperparameters["algorithm"] == ALGORITHM
    assert TrainingSettings.from_provenance(provenance) == settings


def test_a_provenance_of_another_algorithm_is_refused() -> None:
    provenance = Provenance(
        "run", games=0, seed=1, hyperparameters={"initial_scale": 0.1}
    )

    with pytest.raises(TrainingSettingsError, match="was not learned by"):
        TrainingSettings.from_provenance(provenance)


def test_a_provenance_with_a_missing_setting_is_refused() -> None:
    hyperparameters = TrainingSettings(seed=1).hyperparameters()
    del hyperparameters["round_size"]
    del hyperparameters["rate_end"]
    provenance = Provenance("run", games=0, seed=1, hyperparameters=hyperparameters)

    with pytest.raises(TrainingSettingsError, match=r"lack .*rate_end.*round_size"):
        TrainingSettings.from_provenance(provenance)


def test_a_provenance_with_a_setting_of_the_wrong_type_is_refused() -> None:
    hyperparameters = TrainingSettings(seed=1).hyperparameters()
    hyperparameters["hidden_units"] = 80.0
    provenance = Provenance("run", games=0, seed=1, hyperparameters=hyperparameters)

    with pytest.raises(TrainingSettingsError, match="hidden_units"):
        TrainingSettings.from_provenance(provenance)


# ------------------------------------- the network's shape: layers and encoding (BG-87)


def test_the_default_network_is_tesauros_196_80_5() -> None:
    settings = TrainingSettings(seed=1)

    assert (settings.hidden_layers, settings.inputs) == ((80,), 196)
    assert settings.second_units is None
    assert settings.encoding == "tesauro-196-v1"


def test_a_second_layer_and_the_expert_encoding_are_settings() -> None:
    settings = TrainingSettings(
        seed=1, hidden_units=128, second_units=64, encoding="expert-v1"
    )

    assert (settings.hidden_layers, settings.inputs) == ((128, 64), 229)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"second_units": 0}, "second_units: a whole number, 1 or more"),
        ({"second_units": True}, "second_units: a whole number, 1 or more"),
        ({"encoding": "expert-v9"}, "no encoding is named 'expert-v9'"),
    ],
)
def test_a_shape_out_of_range_is_refused(
    change: dict[str, object], message: str
) -> None:
    with pytest.raises(TrainingSettingsError, match=message):
        TrainingSettings(seed=1, **change)  # type: ignore[arg-type]


def test_the_manifest_of_one_layer_records_what_it_always_did() -> None:
    recorded = TrainingSettings(seed=1, planned_games=10).hyperparameters()

    assert list(recorded) == [
        "algorithm",
        "hidden_units",
        "initial_scale",
        "trace_decay",
        "rate_start",
        "rate_end",
        "planned_games",
        "round_size",
    ]


def test_two_layers_are_recorded_and_read_back_with_the_manifests_encoding() -> None:
    settings = TrainingSettings(
        seed=4, hidden_units=12, second_units=6, encoding="expert-v1", planned_games=20
    )
    recorded = settings.hyperparameters()
    provenance = Provenance(run_id="r", games=0, seed=4, hyperparameters=recorded)

    assert recorded["second_units"] == 6
    assert "encoding" not in recorded  # the manifest's own field
    assert TrainingSettings.from_provenance(provenance, "expert-v1") == settings


def test_a_manifest_of_an_old_run_reads_as_one_layer_of_tesauros_encoding() -> None:
    old = Provenance(
        run_id="old",
        games=5,
        seed=2,
        hyperparameters={
            "algorithm": ALGORITHM,
            "hidden_units": 80,
            "initial_scale": 0.1,
            "trace_decay": 0.7,
            "rate_start": 0.1,
            "rate_end": 0.01,
            "planned_games": 100,
            "round_size": 1,
        },
    )

    settings = TrainingSettings.from_provenance(old)

    assert (settings.hidden_layers, settings.encoding) == ((80,), "tesauro-196-v1")
