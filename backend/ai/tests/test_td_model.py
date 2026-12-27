"""The model files: ``weights.npz`` and ``manifest.json``, written and read (BG-53).

A model folder holds the network's four arrays and a manifest that says how to read
them; the loader refuses anything it does not understand, each kind of mismatch with
its own error (spec Q005). Most refusals below change one thing in a saved model and
write the new weights' hash, so that only the change under test is wrong.
"""

import hashlib
import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Final

import numpy as np
import pytest
from ai_test_td import (
    SEED,
    SEEDED_GATING,
    SEEDED_PROVENANCE,
    Manifest,
    archive_of,
    read_arrays,
    read_manifest,
    seeded_network,
    tamper,
    write_manifest,
    write_seeded_model,
    zip_of,
)

from backgammon_ai.td import (
    ARRAY_NAMES,
    CHAMPION_FOLDER,
    DEEP_ARRAY_NAMES,
    ENCODING_ID,
    FORMAT,
    FORMAT_VERSION,
    MANIFEST_FILE,
    WEIGHTS_FILE,
    Dtype,
    GatingSummary,
    InvalidNetworkError,
    Model,
    ModelChecksumError,
    ModelFileError,
    ModelFormatError,
    ModelShapeError,
    ModelVersionError,
    Provenance,
    TDNetwork,
    get_encoding,
    load_model,
    random_network,
    save_model,
    stored_network,
    weights_digest,
)

SEEDED: Final = seeded_network()
LARGE_FILE_LIMIT: Final = 500 * 1024
"""Bytes: the pre-commit hook refuses files larger than this."""


def arrays_of(network: TDNetwork) -> dict[str, np.ndarray]:
    """Return a network's arrays by name."""
    return {name: getattr(network, name) for name in ARRAY_NAMES}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """Return a folder that holds the seeded model, in float32."""
    return write_seeded_model(tmp_path / "model")


# ------------------------------------------------------------ the round trip


def test_a_float32_model_comes_back_with_its_weights_rounded_once(
    folder: Path,
) -> None:
    model = load_model(folder)

    assert model.dtype == "float32"
    assert model.provenance == SEEDED_PROVENANCE
    for name, array in arrays_of(model.network).items():
        expected = getattr(SEEDED, name).astype(np.float32).astype(np.float64)
        assert array.dtype == np.float64
        assert np.array_equal(array, expected)
        assert np.abs(array - getattr(SEEDED, name)).max() < 1e-8


def test_a_float64_model_comes_back_exactly(tmp_path: Path) -> None:
    write_seeded_model(tmp_path, dtype="float64")

    model = load_model(tmp_path)

    assert model.dtype == "float64"
    for name, array in arrays_of(model.network).items():
        assert np.array_equal(array, getattr(SEEDED, name))


def test_the_weights_file_holds_the_four_arrays_in_the_models_dtype(
    folder: Path,
) -> None:
    stored = read_arrays(folder)

    assert list(stored) == list(ARRAY_NAMES)
    assert {array.dtype for array in stored.values()} == {np.dtype(np.float32)}
    assert {name: array.shape for name, array in stored.items()} == {
        "hidden_weights": (196, 80),
        "hidden_biases": (80,),
        "output_weights": (80, 5),
        "output_biases": (5,),
    }


def test_the_manifest_says_how_to_read_the_weights_and_where_they_come_from(
    folder: Path,
) -> None:
    digest = hashlib.sha256((folder / WEIGHTS_FILE).read_bytes()).hexdigest()

    assert read_manifest(folder) == {
        "format": "backgammon-td-network",
        "format_version": 1,
        "encoding": "tesauro-196-v1",
        "dtype": "float32",
        "shapes": {
            "hidden_weights": [196, 80],
            "hidden_biases": [80],
            "output_weights": [80, 5],
            "output_biases": [5],
        },
        "weights_sha256": digest,
        "provenance": {
            "run_id": "seeded-test-model",
            "games": 0,
            "seed": SEED,
            "hyperparameters": {"initial_scale": 0.1},
        },
    }
    assert (FORMAT, FORMAT_VERSION, ENCODING_ID) == (
        "backgammon-td-network",
        1,
        "tesauro-196-v1",
    )


def test_save_returns_the_hash_it_writes_into_the_manifest(tmp_path: Path) -> None:
    digest = save_model(Model(SEEDED, SEEDED_PROVENANCE), tmp_path)

    assert digest == read_manifest(tmp_path)["weights_sha256"]
    assert digest == hashlib.sha256((tmp_path / WEIGHTS_FILE).read_bytes()).hexdigest()


def test_the_same_model_always_gives_the_same_bytes(tmp_path: Path) -> None:
    write_seeded_model(tmp_path / "first")
    save_model(load_model(tmp_path / "first"), tmp_path / "again")

    for name in (WEIGHTS_FILE, MANIFEST_FILE):
        assert (tmp_path / "first" / name).read_bytes() == (
            tmp_path / "again" / name
        ).read_bytes()


def test_the_champions_size_is_about_65_kb_well_under_the_large_file_limit(
    folder: Path,
) -> None:
    size = (folder / WEIGHTS_FILE).stat().st_size

    assert 64_000 < size < 67_000
    assert size + (folder / MANIFEST_FILE).stat().st_size < LARGE_FILE_LIMIT


def test_a_model_of_another_hidden_size_round_trips(tmp_path: Path) -> None:
    network = random_network(9, hidden_units=40)
    save_model(Model(network, SEEDED_PROVENANCE, dtype="float64"), tmp_path)

    model = load_model(tmp_path)

    assert model.network.hidden_units == 40
    assert read_manifest(tmp_path)["shapes"] == {
        "hidden_weights": [196, 40],
        "hidden_biases": [40],
        "output_weights": [40, 5],
        "output_biases": [5],
    }


def test_saving_overwrites_a_model_and_creates_missing_folders(
    folder: Path, tmp_path: Path
) -> None:
    other = Model(random_network(1), SEEDED_PROVENANCE, dtype="float64")

    save_model(other, folder)
    save_model(other, tmp_path / "a" / "b")

    assert load_model(folder).dtype == "float64"
    assert load_model(tmp_path / "a" / "b").dtype == "float64"


# -------------------------------------------------------- the provenance


def test_the_hyperparameters_are_copied_and_kept_in_name_order() -> None:
    given: dict[str, bool | int | float | str] = {"lambda": 0.7, "alpha": 0.1}

    provenance = Provenance("run", 10, 1, given)
    given["lambda"] = 0.0

    assert list(provenance.hyperparameters) == ["alpha", "lambda"]
    assert provenance.hyperparameters["lambda"] == 0.7
    assert Provenance("run", 0, 0).hyperparameters == {}


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"run_id": ""}, "run_id: a text of at least one character"),
        ({"run_id": 3}, "run_id: a text of at least one character"),
        ({"games": -1}, "games: a whole number, 0 or more"),
        ({"games": True}, "games: a whole number, 0 or more"),
        ({"seed": -2}, "seed: a whole number, 0 or more"),
        ({"seed": 1.0}, "seed: a whole number, 0 or more"),
        ({"hyperparameters": {"": 1}}, "hyperparameters: names of at least one"),
        ({"hyperparameters": {3: 1}}, "hyperparameters: names of at least one"),
        ({"hyperparameters": {"a": None}}, "hyperparameters: a: a flag, a number"),
        ({"hyperparameters": {"a": [1]}}, "hyperparameters: a: a flag, a number"),
        ({"hyperparameters": {"a": float("nan")}}, "hyperparameters: a: a flag"),
        ({"hyperparameters": [("a", 1)]}, "hyperparameters: a mapping"),
    ],
)
def test_the_provenance_refuses_fields_it_cannot_write(
    fields: dict[str, object], message: str
) -> None:
    arguments: dict[str, object] = {"run_id": "run", "games": 0, "seed": 0} | fields

    with pytest.raises(InvalidNetworkError, match=message):
        Provenance(**arguments)  # type: ignore[arg-type]  # wrong on purpose


def test_a_model_refuses_a_dtype_it_cannot_store() -> None:
    with pytest.raises(InvalidNetworkError, match="dtype: 'float32' or 'float64'"):
        Model(SEEDED, SEEDED_PROVENANCE, dtype="float16")  # type: ignore[arg-type]


# ------------------------------------------------------------ the refusals


def changed(**fields: object) -> Callable[[Manifest], Manifest]:
    """Return a change that sets ``fields`` in the manifest."""
    return lambda manifest: manifest | fields


def without(field: str) -> Callable[[Manifest], Manifest]:
    """Return a change that removes ``field`` from the manifest."""
    return lambda manifest: {
        key: value for key, value in manifest.items() if key != field
    }


def in_shapes(**shapes: object) -> Callable[[Manifest], Manifest]:
    """Return a change that sets the shapes of the named arrays in the manifest."""

    def change(manifest: Manifest) -> Manifest:
        current = manifest["shapes"]
        assert isinstance(current, dict)
        return manifest | {"shapes": current | shapes}

    return change


def in_provenance(**fields: object) -> Callable[[Manifest], Manifest]:
    """Return a change that sets ``fields`` in the manifest's provenance."""

    def change(manifest: Manifest) -> Manifest:
        current = manifest["provenance"]
        assert isinstance(current, dict)
        return manifest | {"provenance": current | fields}

    return change


@pytest.mark.parametrize("version", [4, 0, "1", "2", 2.0, True, None], ids=repr)
def test_an_unknown_format_version_is_refused(folder: Path, version: object) -> None:
    tamper(folder, manifest=changed(format_version=version))

    with pytest.raises(ModelVersionError, match="reads versions 1, 2 and 3 only"):
        load_model(folder)


def test_a_newer_version_is_refused_before_its_unknown_fields_are_read(
    folder: Path,
) -> None:
    tamper(folder, manifest=lambda _: {"format": FORMAT, "format_version": 4})

    with pytest.raises(ModelVersionError):
        load_model(folder)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (changed(format="something-else"), "not a TD network's manifest"),
        (without("format"), "not a TD network's manifest"),
        (without("format_version"), "no format_version"),
        (without("dtype"), "missing dtype"),
        (without("provenance"), "missing provenance"),
        (changed(extra=1), "unexpected extra"),
        (changed(encoding="tesauro-198"), "encoding 'tesauro-198'"),
        (changed(dtype="float16"), "dtype 'float16'"),
        (changed(shapes=[196, 80]), "shapes: an object"),
        (in_shapes(hidden_weights="196x80"), "shapes: an object"),
        (in_shapes(hidden_weights=[196, "80"]), "shapes: an object"),
        (in_shapes(hidden_weights=[196, True]), "shapes: an object"),
        (changed(shapes={}), "shapes: an object"),
        (changed(weights_sha256="abc"), "weights_sha256: 64 hexadecimal digits"),
        (changed(weights_sha256="G" * 64), "weights_sha256: 64 hexadecimal digits"),
        (changed(weights_sha256="A" * 64), "weights_sha256: 64 hexadecimal digits"),
        (changed(weights_sha256=None), "weights_sha256: 64 hexadecimal digits"),
        (changed(provenance=[]), "provenance: an object"),
        (in_provenance(extra=1), "provenance: an object"),
        (in_provenance(games="3"), "provenance: an object"),
        (in_provenance(hyperparameters=[]), "provenance: an object"),
        (in_provenance(games=-1), "provenance: games: a whole number"),
        (
            in_provenance(hyperparameters={"a": float("nan")}),
            "provenance: hyperparameters",
        ),
    ],
)
def test_a_manifest_that_breaks_the_format_is_refused(
    folder: Path, change: Callable[[Manifest], object], message: str
) -> None:
    tamper(folder, manifest=change)

    with pytest.raises(ModelFormatError, match=message):
        load_model(folder)


@pytest.mark.parametrize(
    "shapes",
    [
        {"hidden_weights": [195, 80]},
        {"hidden_weights": [196]},
        {"hidden_weights": [196, 80, 1]},
        {"hidden_biases": [79]},
        {"output_weights": [80, 4]},
        {"output_weights": [79, 5]},
        {"output_biases": [4]},
        {
            "hidden_weights": [196, 0],
            "hidden_biases": [0],
            "output_weights": [0, 5],
        },
    ],
)
def test_shapes_that_make_no_196_h_5_network_are_refused(
    folder: Path, shapes: dict[str, list[int]]
) -> None:
    tamper(folder, manifest=in_shapes(**shapes))

    with pytest.raises(ModelShapeError, match="shapes"):
        load_model(folder)


def test_weights_changed_after_saving_are_refused(folder: Path) -> None:
    data = bytearray((folder / WEIGHTS_FILE).read_bytes())
    data[-200] ^= 1
    (folder / WEIGHTS_FILE).write_bytes(bytes(data))

    with pytest.raises(ModelChecksumError, match="does not match"):
        load_model(folder)


def test_a_manifest_that_names_other_weights_is_refused(folder: Path) -> None:
    tamper(folder, manifest=changed(weights_sha256="0" * 64), rehash=False)

    with pytest.raises(ModelChecksumError, match="0000000000"):
        load_model(folder)


@pytest.mark.parametrize("missing", [MANIFEST_FILE, WEIGHTS_FILE])
def test_a_missing_file_is_refused(folder: Path, missing: str) -> None:
    (folder / missing).unlink()

    with pytest.raises(ModelFormatError, match=f"cannot read {missing}"):
        load_model(folder)


@pytest.mark.parametrize(
    ("text", "message"),
    [("{not json", "not JSON"), ("[1, 2]", "not a JSON object")],
)
def test_a_manifest_that_is_not_a_json_object_is_refused(
    folder: Path, text: str, message: str
) -> None:
    (folder / MANIFEST_FILE).write_text(text, encoding="utf-8")

    with pytest.raises(ModelFormatError, match=message):
        load_model(folder)


def stored_arrays(folder: Path) -> dict[str, np.ndarray]:
    """Return the arrays the folder's weights file holds."""
    return dict(read_arrays(folder))


@pytest.mark.parametrize(
    ("weights", "message"),
    [
        (lambda _: b"not an archive", "not a ZIP archive"),
        (
            lambda arrays: archive_of(
                {k: v for k, v in arrays.items() if k != "output_biases"}
            ),
            "holds hidden_biases.npy, hidden_weights.npy, output_weights.npy",
        ),
        (
            lambda arrays: archive_of(arrays | {"extra": np.zeros(1)}),
            "holds extra.npy",
        ),
        (
            lambda arrays: archive_of(
                arrays | {"output_biases": arrays["output_biases"].astype(np.float64)}
            ),
            "output_biases is stored as float64",
        ),
        (
            lambda _: zip_of({f"{name}.npy": b"not an array" for name in ARRAY_NAMES}),
            "not an array in .npy format",
        ),
        (
            lambda arrays: archive_of(arrays | {"output_biases": np.array(["a"] * 5)}),
            "output_biases is stored as <U1",
        ),
    ],
    ids=["not-zip", "missing-array", "extra-array", "dtype", "not-npy", "text"],
)
def test_a_weights_file_that_is_not_the_four_arrays_is_refused(
    folder: Path,
    weights: Callable[[dict[str, np.ndarray]], bytes],
    message: str,
) -> None:
    tamper(folder, weights=weights(stored_arrays(folder)))

    with pytest.raises(ModelFormatError, match=message):
        load_model(folder)


def test_an_array_of_another_shape_than_its_manifests_is_refused(
    folder: Path,
) -> None:
    arrays = stored_arrays(folder)
    arrays["hidden_biases"] = arrays["hidden_biases"][:-1]

    tamper(folder, weights=archive_of(arrays))

    with pytest.raises(ModelShapeError, match=r"hidden_biases has shape \(79,\)"):
        load_model(folder)


def test_weights_that_are_not_finite_are_refused(folder: Path) -> None:
    arrays = stored_arrays(folder)
    arrays["output_biases"] = arrays["output_biases"].copy()
    arrays["output_biases"][2] = np.inf

    tamper(folder, weights=archive_of(arrays))

    with pytest.raises(ModelFormatError, match="output_biases: finite"):
        load_model(folder)


def test_a_pickled_object_in_the_archive_is_never_unpickled(folder: Path) -> None:
    member = io.BytesIO()
    np.lib.format.write_array(member, np.array([print], dtype=object))
    arrays = {f"{name}.npy": member.getvalue() for name in ARRAY_NAMES}

    tamper(folder, weights=zip_of(arrays))

    with pytest.raises(ModelFormatError, match=r"not an array in \.npy format"):
        load_model(folder)


def test_every_refusal_is_a_model_file_error() -> None:
    for error in (ModelFormatError, ModelVersionError, ModelShapeError):
        assert issubclass(error, ModelFileError)
    assert issubclass(ModelChecksumError, ModelFileError)


def test_the_manifest_is_readable_json_with_two_space_indents(folder: Path) -> None:
    text = (folder / MANIFEST_FILE).read_text(encoding="utf-8")

    assert text.startswith('{\n  "format": "backgammon-td-network",\n')
    assert text.endswith("}\n")
    assert json.loads(text) == read_manifest(folder)


def test_a_manifest_written_by_hand_is_read_as_well(folder: Path) -> None:
    write_manifest(folder, read_manifest(folder))

    assert load_model(folder).provenance == SEEDED_PROVENANCE


# ----------------------------------------- format 3: another encoding, two layers


def layered(
    folder: Path,
    *,
    encoding: str = "expert-v1",
    layers: tuple[int, ...] = (6,),
    gating: GatingSummary | None = None,
    dtype: Dtype = "float32",
) -> Model:
    """Save a model of the given encoding and hidden layers into ``folder``."""
    inputs = get_encoding(encoding).inputs
    network = random_network(SEED, hidden_layers=layers, inputs=inputs)
    model = Model(network, SEEDED_PROVENANCE, dtype, gating, encoding)
    save_model(model, folder)
    return model


@pytest.mark.parametrize(
    ("encoding", "layers", "version"),
    [
        ("expert-v1", (6,), 3),
        ("expert-v1", (6, 4), 3),
        ("tesauro-196-v1", (6, 4), 3),
        ("tesauro-196-v1", (6,), 1),
    ],
)
@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_a_model_of_any_encoding_and_layers_round_trips(
    tmp_path: Path, encoding: str, layers: tuple[int, ...], version: int, dtype: Dtype
) -> None:
    saved = layered(tmp_path, encoding=encoding, layers=layers, dtype=dtype)

    loaded = load_model(tmp_path)
    manifest = read_manifest(tmp_path)

    assert manifest["format_version"] == version == saved.format_version
    assert loaded.encoding == encoding
    assert loaded.network.layers == layers
    assert loaded.dtype == dtype
    assert loaded.gating is None
    assert "gating" not in manifest
    if version == 3:
        inputs = get_encoding(encoding).inputs
        assert manifest["layers"] == [inputs, *layers, 5]
    else:
        assert "layers" not in manifest
    stored = stored_network(saved)
    for name in ("hidden_weights", "hidden_biases", "output_weights", "output_biases"):
        np.testing.assert_array_equal(
            getattr(loaded.network, name), getattr(stored, name)
        )
    assert weights_digest(saved) == manifest["weights_sha256"]


def test_a_deep_model_keeps_six_arrays_in_its_weights_file(tmp_path: Path) -> None:
    layered(tmp_path, layers=(6, 4))

    assert list(read_arrays(tmp_path)) == list(DEEP_ARRAY_NAMES)
    assert read_manifest(tmp_path)["shapes"] == {
        "hidden_weights": [229, 6],
        "hidden_biases": [6],
        "second_weights": [6, 4],
        "second_biases": [4],
        "output_weights": [4, 5],
        "output_biases": [5],
    }


def test_a_gated_model_of_format_3_carries_its_gating_summary(tmp_path: Path) -> None:
    layered(tmp_path, gating=SEEDED_GATING)

    loaded = load_model(tmp_path)

    assert read_manifest(tmp_path)["format_version"] == 3
    assert loaded.gating == SEEDED_GATING


def test_the_manifest_of_format_3_has_exactly_its_fields(tmp_path: Path) -> None:
    layered(tmp_path)
    assert list(read_manifest(tmp_path)) == [
        "format",
        "format_version",
        "encoding",
        "dtype",
        "shapes",
        "weights_sha256",
        "provenance",
        "layers",
    ]
    layered(tmp_path, gating=SEEDED_GATING)
    assert list(read_manifest(tmp_path))[-2:] == ["layers", "gating"]


def test_format_1_and_2_models_still_read_exactly_as_before(tmp_path: Path) -> None:
    for gating, version in ((None, 1), (SEEDED_GATING, 2)):
        write_seeded_model(tmp_path, gating=gating)
        manifest = read_manifest(tmp_path)
        loaded = load_model(tmp_path)

        assert manifest["format_version"] == version
        assert manifest["encoding"] == ENCODING_ID
        assert "layers" not in manifest
        assert loaded.encoding == ENCODING_ID
        assert loaded.network.layers == (80,)


def test_the_committed_champion_is_unchanged() -> None:
    folder = CHAMPION_FOLDER
    manifest = read_manifest(folder)
    champion = load_model(folder)

    assert manifest["format_version"] == 2
    assert manifest["encoding"] == ENCODING_ID
    assert (
        hashlib.sha256((folder / WEIGHTS_FILE).read_bytes()).hexdigest()
        == (manifest["weights_sha256"])
    )
    assert weights_digest(champion) == manifest["weights_sha256"]
    assert champion.network.layers == (80,)
    assert champion.network.inputs == 196


@pytest.mark.parametrize(
    ("change", "error", "message"),
    [
        (without("layers"), ModelFormatError, "missing layers"),
        (changed(layers=[229, 6]), ModelFormatError, "layers: a list of the inputs"),
        (changed(layers=[229, 6, 4]), ModelFormatError, "layers: a list of the inputs"),
        (changed(layers=[229, 0, 5]), ModelFormatError, "layers: a list of the inputs"),
        (changed(layers="229-6-5"), ModelFormatError, "layers: a list of the inputs"),
        (changed(layers=[196, 6, 5]), ModelShapeError, "read 196 inputs"),
        (changed(encoding="expert-v9"), ModelFormatError, "encoding 'expert-v9'"),
        (changed(extra=1), ModelFormatError, "unexpected extra"),
    ],
)
def test_a_model_of_format_3_that_breaks_its_format_is_refused(
    tmp_path: Path,
    change: Callable[[Manifest], object],
    error: type[Exception],
    message: str,
) -> None:
    layered(tmp_path)
    tamper(tmp_path, manifest=change)

    with pytest.raises(error, match=message):
        load_model(tmp_path)


def test_format_3_refuses_shapes_that_are_not_its_layers(tmp_path: Path) -> None:
    layered(tmp_path, layers=(6, 4))
    tamper(tmp_path, manifest=changed(layers=[229, 6, 5, 5]))

    with pytest.raises(ModelShapeError, match="do not make the network"):
        load_model(tmp_path)


def test_format_3_refuses_shapes_for_the_wrong_number_of_layers(tmp_path: Path) -> None:
    layered(tmp_path, layers=(6, 4))
    tamper(tmp_path, manifest=changed(layers=[229, 6, 5]))

    with pytest.raises(ModelFormatError, match="shapes: an object that gives each of"):
        load_model(tmp_path)


@pytest.mark.parametrize("version", [1, 2])
def test_format_1_and_2_refuse_another_encoding(tmp_path: Path, version: int) -> None:
    write_seeded_model(tmp_path, gating=SEEDED_GATING if version == 2 else None)
    tamper(tmp_path, manifest=changed(encoding="expert-v1"))

    with pytest.raises(ModelFormatError, match="encoding 'expert-v1'"):
        load_model(tmp_path)


def test_a_model_refuses_an_encoding_that_does_not_fit_its_network() -> None:
    with pytest.raises(InvalidNetworkError, match="makes 229 inputs"):
        Model(
            random_network(1, hidden_units=3), SEEDED_PROVENANCE, encoding="expert-v1"
        )
    with pytest.raises(InvalidNetworkError, match="no encoding is named"):
        Model(random_network(1, hidden_units=3), SEEDED_PROVENANCE, encoding="nope")
