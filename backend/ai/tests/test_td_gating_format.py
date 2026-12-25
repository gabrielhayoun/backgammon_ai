"""Manifest format 2: a model that carries the summary of the gate it passed (BG-55).

Format 1 is BG-53's manifest; format 2 adds one field, ``gating``. A model without a
summary is still written as format 1, a model with one as format 2, and the loader
reads both (spec BG-55, Q008).
"""

import dataclasses
import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Final

import numpy as np
import pytest
from ai_test_td import (
    SEEDED_GATING,
    SEEDED_PROVENANCE,
    Manifest,
    read_manifest,
    seeded_network,
    tamper,
    write_seeded_model,
)

from backgammon_ai.td import (
    ARRAY_NAMES,
    FORMAT_VERSION,
    GATED_FORMAT_VERSION,
    MANIFEST_FILE,
    OPPONENTS,
    WEIGHTS_FILE,
    Dtype,
    GatingSummary,
    InvalidNetworkError,
    Model,
    ModelFormatError,
    load_model,
    save_model,
    stored_network,
    weights_digest,
)

SEEDED: Final = seeded_network()


def gated_folder(tmp_path: Path, gating: GatingSummary = SEEDED_GATING) -> Path:
    """Return a folder that holds the seeded model with a gating summary."""
    return write_seeded_model(tmp_path / "gated", gating=gating)


def changed(**fields: object) -> Callable[[Manifest], Manifest]:
    """Return a change that sets ``fields`` in the manifest."""
    return lambda manifest: manifest | fields


def without(field: str) -> Callable[[Manifest], Manifest]:
    """Return a change that removes ``field`` from the manifest."""
    return lambda manifest: {
        key: value for key, value in manifest.items() if key != field
    }


def in_gating(**fields: object) -> Callable[[Manifest], Manifest]:
    """Return a change that sets ``fields`` in the manifest's gating summary."""

    def change(manifest: Manifest) -> Manifest:
        current = manifest["gating"]
        assert isinstance(current, dict)
        return manifest | {"gating": current | fields}

    return change


# ------------------------------------------------------------ writing and reading


def test_a_gated_model_is_written_as_format_2_with_its_summary_last(
    tmp_path: Path,
) -> None:
    manifest = read_manifest(gated_folder(tmp_path))

    assert manifest["format_version"] == GATED_FORMAT_VERSION == 2
    assert list(manifest) == [
        "format",
        "format_version",
        "encoding",
        "dtype",
        "shapes",
        "weights_sha256",
        "provenance",
        "gating",
    ]
    assert manifest["gating"] == {
        "opponent": "champion",
        "opponent_sha256": "ab" * 32,
        "games": 10_000,
        "seed": 7,
        "points_per_game": 0.25,
        "points_low": 0.125,
        "points_high": 0.375,
        "win_rate": 0.5625,
        "gammons": 1_200,
        "backgammons": 40,
        "commit": "0123456789abcdef0123456789abcdef01234567",
    }


def test_a_model_without_a_summary_is_still_written_as_format_1(
    tmp_path: Path,
) -> None:
    folder = write_seeded_model(tmp_path / "plain")
    manifest = read_manifest(folder)

    assert manifest["format_version"] == FORMAT_VERSION == 1
    assert "gating" not in manifest
    assert load_model(folder).gating is None


def test_the_summary_comes_back_as_it_went_in_and_the_weights_are_the_same(
    tmp_path: Path,
) -> None:
    plain = write_seeded_model(tmp_path / "plain")
    gated = gated_folder(tmp_path)

    model = load_model(gated)

    assert model.gating == SEEDED_GATING
    assert model.provenance == load_model(plain).provenance
    assert (gated / WEIGHTS_FILE).read_bytes() == (plain / WEIGHTS_FILE).read_bytes()


def test_a_pubeval_summary_has_no_opponent_hash(tmp_path: Path) -> None:
    gating = dataclasses.replace(
        SEEDED_GATING, opponent="pubeval", opponent_sha256=None
    )
    folder = gated_folder(tmp_path, gating)

    loaded = load_model(folder).gating

    assert loaded == gating
    assert read_manifest(folder)["gating"] == dataclasses.asdict(gating)


def test_a_gated_model_gives_the_same_bytes_every_time(tmp_path: Path) -> None:
    gated_folder(tmp_path)
    save_model(load_model(tmp_path / "gated"), tmp_path / "again")

    for name in (WEIGHTS_FILE, MANIFEST_FILE):
        assert (tmp_path / "gated" / name).read_bytes() == (
            tmp_path / "again" / name
        ).read_bytes()


def test_the_opponents_are_pubeval_and_the_champion() -> None:
    assert OPPONENTS == ("pubeval", "champion")


# ----------------------------------------------------------------- the refusals


def test_a_gating_field_is_an_extra_field_in_format_1(tmp_path: Path) -> None:
    folder = write_seeded_model(tmp_path / "plain")
    tamper(folder, manifest=changed(gating=dataclasses.asdict(SEEDED_GATING)))

    with pytest.raises(ModelFormatError, match="unexpected gating"):
        load_model(folder)


def test_format_2_needs_its_summary(tmp_path: Path) -> None:
    folder = gated_folder(tmp_path)
    tamper(folder, manifest=without("gating"))

    with pytest.raises(ModelFormatError, match="missing gating"):
        load_model(folder)


@pytest.mark.parametrize(
    "change",
    [
        changed(gating=[]),
        changed(gating=None),
        in_gating(extra=1),
        in_gating(commit=None),
        in_gating(games="10000"),
        in_gating(games=True),
        in_gating(points_per_game="0.25"),
        in_gating(points_per_game=None),
        in_gating(points_per_game=True),
        in_gating(opponent=3),
        in_gating(opponent_sha256=5),
    ],
    ids=repr,
)
def test_a_gating_summary_of_the_wrong_shape_is_refused(
    tmp_path: Path, change: Callable[[Manifest], object]
) -> None:
    folder = gated_folder(tmp_path)
    tamper(folder, manifest=change)

    with pytest.raises(ModelFormatError, match="gating: an object of"):
        load_model(folder)


def test_a_summary_that_breaks_its_rules_is_a_format_error_when_read(
    tmp_path: Path,
) -> None:
    folder = gated_folder(tmp_path)
    tamper(folder, manifest=in_gating(win_rate=7))

    with pytest.raises(ModelFormatError, match="gating: win_rate: between 0 and 1"):
        load_model(folder)


def test_whole_numbers_are_read_as_the_floats_they_stand_for(tmp_path: Path) -> None:
    folder = gated_folder(tmp_path)
    tamper(folder, manifest=in_gating(points_per_game=0, points_low=-1, points_high=1))

    gating = load_model(folder).gating

    assert gating is not None
    assert (gating.points_per_game, gating.points_low, gating.points_high) == (
        0.0,
        -1.0,
        1.0,
    )
    assert type(gating.points_low) is float


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"opponent": "gnubg"}, "opponent: 'pubeval' or 'champion'"),
        ({"opponent": "pubeval"}, "opponent_sha256: none against PubEval"),
        ({"opponent_sha256": None}, "opponent_sha256: the champion's SHA-256"),
        ({"opponent_sha256": "AB" * 32}, "opponent_sha256: the champion's SHA-256"),
        ({"games": 0}, "games: an even number, 2 or more"),
        ({"games": 9_999}, "games: an even number, 2 or more"),
        ({"seed": -1}, "seed: a whole number, 0 or more"),
        ({"gammons": -1}, "gammons: a whole number, 0 or more"),
        ({"backgammons": -1}, "backgammons: a whole number, 0 or more"),
        ({"gammons": 9_000, "backgammons": 1_001}, "cannot exceed the games"),
        ({"points_per_game": float("nan")}, "points_per_game: a finite number"),
        ({"points_low": float("inf")}, "points_low: a finite number"),
        ({"points_per_game": 3.5}, "points_per_game: between -3 and 3"),
        ({"points_low": 0.3}, "points_low: 0.3 is above the mean"),
        ({"points_high": 0.2}, "points_high: 0.2 is below the mean"),
        ({"win_rate": 1.5}, "win_rate: between 0 and 1"),
        ({"commit": ""}, "commit: a text of at least one character"),
    ],
)
def test_a_gating_summary_refuses_values_that_make_no_gate(
    fields: dict[str, object], message: str
) -> None:
    arguments = dataclasses.asdict(SEEDED_GATING) | fields

    with pytest.raises(InvalidNetworkError, match=message):
        GatingSummary(**arguments)  # type: ignore[arg-type]  # on purpose


def test_a_model_refuses_what_is_not_a_summary() -> None:
    with pytest.raises(InvalidNetworkError, match="gating: a GatingSummary"):
        Model(
            SEEDED,
            SEEDED_PROVENANCE,
            gating={"opponent": "pubeval"},  # type: ignore[arg-type]  # on purpose
        )


# ------------------------------------------- the digest and the stored network


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_the_digest_is_the_hash_save_would_write(tmp_path: Path, dtype: Dtype) -> None:
    model = Model(SEEDED, SEEDED_PROVENANCE, dtype=dtype)

    assert weights_digest(model) == save_model(model, tmp_path)
    assert (
        weights_digest(model)
        == hashlib.sha256((tmp_path / WEIGHTS_FILE).read_bytes()).hexdigest()
    )


def test_the_digest_names_the_weights_and_their_dtype_only() -> None:
    digest = weights_digest(Model(SEEDED, SEEDED_PROVENANCE))
    other = dataclasses.replace(SEEDED_PROVENANCE, run_id="another", games=5)

    assert weights_digest(Model(SEEDED, other, gating=SEEDED_GATING)) == digest
    assert weights_digest(Model(SEEDED, SEEDED_PROVENANCE, "float64")) != digest


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_the_stored_network_is_what_loading_the_saved_model_gives(
    tmp_path: Path, dtype: Dtype
) -> None:
    model = Model(SEEDED, SEEDED_PROVENANCE, dtype=dtype)
    save_model(model, tmp_path)

    loaded = load_model(tmp_path).network
    stored = stored_network(model)

    for name in ARRAY_NAMES:
        assert (getattr(stored, name) == getattr(loaded, name)).all()
        assert getattr(stored, name).dtype == np.float64


def test_a_float32_models_stored_network_is_rounded_and_a_float64_ones_is_not() -> None:
    rounded = stored_network(Model(SEEDED, SEEDED_PROVENANCE, "float32"))
    exact = stored_network(Model(SEEDED, SEEDED_PROVENANCE, "float64"))

    assert (rounded.hidden_weights != SEEDED.hidden_weights).any()
    assert (exact.hidden_weights == SEEDED.hidden_weights).all()
