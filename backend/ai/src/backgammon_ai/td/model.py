"""The model files: a network's weights and the manifest that says how to read them.

A model is a folder of two files, in format :data:`FORMAT`, version
:data:`FORMAT_VERSION` (spec BG-53, Q005; ADR-013):

- ``weights.npz`` (:data:`WEIGHTS_FILE`): an uncompressed ZIP archive of the four
  arrays (:data:`ARRAY_NAMES`), each a ``.npy`` member, in the model's dtype. The
  members carry a fixed date, mode and system, so the same weights always give the
  same bytes and the same SHA-256, whenever and wherever they are written;
- ``manifest.json`` (:data:`MANIFEST_FILE`): exactly these fields: ``format``,
  ``format_version``, ``encoding``, ``dtype`` (``float32`` or ``float64``),
  ``shapes`` (the four arrays'), ``weights_sha256``, and ``provenance`` (the run's
  id, the games it played, its seed and its hyperparameters).

A champion is stored in float32, about 65 KB; a learner's checkpoints may be stored
in float64, so that a run resumed from one continues exactly. The network always
computes in float64.

:func:`load_model` refuses what it does not understand, each kind of mismatch with
its own error (:mod:`~backgammon_ai.td.errors`):

- an unknown format version: :class:`~backgammon_ai.td.errors.ModelVersionError`;
- shapes that make no 196-H-5 network, or differ from the manifest's:
  :class:`~backgammon_ai.td.errors.ModelShapeError`;
- weights whose hash is not the manifest's:
  :class:`~backgammon_ai.td.errors.ModelChecksumError`;
- anything else that breaks the format:
  :class:`~backgammon_ai.td.errors.ModelFormatError`.

It never unpickles. A model with another encoding, or a manifest with a new field,
comes with a new format version.
"""

import hashlib
import io
import json
import math
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Final, Literal, cast

import numpy as np
import numpy.typing as npt

from backgammon_ai.td.encoding import ENCODING_ID, INPUTS, FloatArray
from backgammon_ai.td.errors import (
    InvalidNetworkError,
    ModelChecksumError,
    ModelFormatError,
    ModelShapeError,
    ModelVersionError,
)
from backgammon_ai.td.network import TDNetwork
from backgammon_ai.td.outputs import OUTPUTS

__all__ = [
    "ARRAY_NAMES",
    "DTYPES",
    "FORMAT",
    "FORMAT_VERSION",
    "MANIFEST_FILE",
    "WEIGHTS_FILE",
    "Dtype",
    "Hyperparameter",
    "Model",
    "Provenance",
    "load_model",
    "save_model",
]

type Dtype = Literal["float32", "float64"]
"""The precision a model's weights are stored in."""

type Hyperparameter = bool | int | float | str
"""A learner's setting, as a manifest records it."""

FORMAT: Final = "backgammon-td-network"
"""What a TD network's manifest says it is."""

FORMAT_VERSION: Final = 1
"""The version of the format this code writes and reads."""

WEIGHTS_FILE: Final = "weights.npz"
"""The name of a model's weights file."""

MANIFEST_FILE: Final = "manifest.json"
"""The name of a model's manifest."""

ARRAY_NAMES: Final = (
    "hidden_weights",
    "hidden_biases",
    "output_weights",
    "output_biases",
)
"""The arrays of the weights file, in their order: the fields of
:class:`~backgammon_ai.td.network.TDNetwork`."""

DTYPES: Final[tuple[Dtype, ...]] = ("float32", "float64")
"""The precisions a model may be stored in."""

_FIELDS: Final = (
    "format",
    "format_version",
    "encoding",
    "dtype",
    "shapes",
    "weights_sha256",
    "provenance",
)
"""The manifest's fields, in the order it is written."""

_PROVENANCE_FIELDS: Final = ("run_id", "games", "seed", "hyperparameters")
"""The provenance's fields, in the order they are written."""

_MEMBER_DATE: Final = (1980, 1, 1, 0, 0, 0)
"""The date written on every member of the archive: the earliest a ZIP file holds."""

_MEMBER_MODE: Final = 0o644 << 16
"""The Unix mode written on every member: a file its owner may write, all may read."""

_UNIX: Final = 3
"""The system written on every member: Unix, wherever the archive is made."""

_SHA256: Final = re.compile(r"[0-9a-f]{64}")
"""A SHA-256 written as :meth:`hashlib.hash.hexdigest` writes it."""


@dataclass(frozen=True, slots=True)
class Provenance:
    """Where a model's weights come from: the training run that wrote them.

    The learner (BG-54) fills it; a model drawn at random records its seed and no
    games.

    :param run_id: The training run's name: at least one character.
    :param games: The self-play games the weights have learned from: 0 or more.
    :param seed: The run's seed: 0 or more.
    :param hyperparameters: The learner's settings, by name: flags, numbers (finite)
        or texts. They are copied, in name order.
    :raises InvalidNetworkError: If a field cannot be written in a manifest.

    >>> Provenance("run-1", games=2000, seed=7, hyperparameters={"lambda": 0.7})
    Provenance(run_id='run-1', games=2000, seed=7, hyperparameters={'lambda': 0.7})
    """

    run_id: str
    games: int
    seed: int
    hyperparameters: Mapping[str, Hyperparameter] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Check every field, and keep a copy of the hyperparameters in name order."""
        run_id: object = self.run_id
        if not isinstance(run_id, str) or not run_id:
            msg = f"run_id: a text of at least one character, not {run_id!r}"
            raise InvalidNetworkError(msg)
        for name, number in (("games", self.games), ("seed", self.seed)):
            if type(number) is not int or number < 0:
                msg = f"{name}: a whole number, 0 or more, not {number!r}"
                raise InvalidNetworkError(msg)
        hyperparameters: object = self.hyperparameters
        if not isinstance(hyperparameters, Mapping):
            msg = f"hyperparameters: a mapping of names, not {hyperparameters!r}"
            raise InvalidNetworkError(msg)
        for name, value in hyperparameters.items():
            if not isinstance(name, str) or not name:
                msg = f"hyperparameters: names of at least one character, not {name!r}"
                raise InvalidNetworkError(msg)
            if not isinstance(value, bool | int | float | str) or (
                isinstance(value, float) and not math.isfinite(value)
            ):
                msg = (
                    f"hyperparameters: {name}: a flag, a number or a text, finite, "
                    f"not {value!r}"
                )
                raise InvalidNetworkError(msg)
        object.__setattr__(
            self, "hyperparameters", dict(sorted(hyperparameters.items()))
        )


@dataclass(frozen=True, slots=True, eq=False)
class Model:
    """A network, where it comes from, and the precision it is stored in.

    :param network: The network.
    :param provenance: The training run that wrote its weights.
    :param dtype: The precision of its weights file: ``float32`` (a champion, about
        65 KB) or ``float64`` (exact, for a learner's checkpoints).
    :raises InvalidNetworkError: If the dtype is neither.
    """

    network: TDNetwork
    provenance: Provenance
    dtype: Dtype = "float32"

    def __post_init__(self) -> None:
        """Check the dtype."""
        if self.dtype not in DTYPES:
            msg = f"dtype: 'float32' or 'float64', not {self.dtype!r}"
            raise InvalidNetworkError(msg)


def save_model(model: Model, folder: Path) -> str:
    """Write ``model`` into ``folder``: its weights file, then its manifest.

    The folder is created if it does not exist, and the files are replaced if they
    do. A float32 file rounds each weight to the nearest float32.

    :param model: The model to write.
    :param folder: The model's folder.
    :return: The SHA-256 of the weights file, as the manifest records it.
    """
    network = model.network
    arrays = {
        "hidden_weights": network.hidden_weights.astype(model.dtype),
        "hidden_biases": network.hidden_biases.astype(model.dtype),
        "output_weights": network.output_weights.astype(model.dtype),
        "output_biases": network.output_biases.astype(model.dtype),
    }
    weights = _archive(arrays)
    digest = hashlib.sha256(weights).hexdigest()
    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "encoding": ENCODING_ID,
        "dtype": model.dtype,
        "shapes": {name: list(array.shape) for name, array in arrays.items()},
        "weights_sha256": digest,
        "provenance": {
            "run_id": model.provenance.run_id,
            "games": model.provenance.games,
            "seed": model.provenance.seed,
            "hyperparameters": dict(model.provenance.hyperparameters),
        },
    }
    folder.mkdir(parents=True, exist_ok=True)
    (folder / WEIGHTS_FILE).write_bytes(weights)
    text = json.dumps(manifest, indent=2, allow_nan=False) + "\n"
    (folder / MANIFEST_FILE).write_text(text, encoding="utf-8")
    return digest


def load_model(folder: Path) -> Model:
    """Read the model in ``folder``, refusing anything that does not fit the format.

    It checks, in order: the manifest is a JSON object of a TD network, of format
    version 1, with exactly its fields, the encoding and a dtype this code knows,
    shapes that make a 196-H-5 network, and a provenance it can read; then the
    weights' SHA-256; then the archive's four arrays, their dtype and their shapes.

    :param folder: The model's folder.
    :return: The model, its network in float64.
    :raises ModelFormatError: If a file is missing or anything breaks the format.
    :raises ModelVersionError: If the format version is not 1.
    :raises ModelShapeError: If the shapes make no 196-H-5 network, or an array's
        differs from the manifest's.
    :raises ModelChecksumError: If the weights' SHA-256 is not the manifest's.
    """
    manifest = _read_manifest(folder)
    dtype = _dtype(manifest["dtype"])
    shapes = _shapes(manifest["shapes"])
    provenance = _provenance(manifest["provenance"])
    expected = manifest["weights_sha256"]
    if not isinstance(expected, str) or not _SHA256.fullmatch(expected):
        msg = (
            f"{MANIFEST_FILE}: weights_sha256: 64 hexadecimal digits in lower case, "
            f"not {expected!r}"
        )
        raise ModelFormatError(msg)
    weights = _read(folder, WEIGHTS_FILE)
    actual = hashlib.sha256(weights).hexdigest()
    if actual != expected:
        msg = (
            f"{WEIGHTS_FILE}: its SHA-256 {actual} does not match the manifest's "
            f"{expected}"
        )
        raise ModelChecksumError(msg)
    arrays = _arrays(weights, dtype, shapes)
    try:
        network = TDNetwork(*(arrays[name] for name in ARRAY_NAMES))
    except InvalidNetworkError as error:
        msg = f"{WEIGHTS_FILE}: {error}"
        raise ModelFormatError(msg) from error
    return Model(network, provenance, dtype)


def _archive(arrays: Mapping[str, npt.NDArray[np.generic]]) -> bytes:
    """Return the weights file's bytes: the arrays as members of a ZIP archive."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, array in arrays.items():
            member = io.BytesIO()
            np.lib.format.write_array(member, array, allow_pickle=False)
            info = zipfile.ZipInfo(f"{name}.npy", date_time=_MEMBER_DATE)
            info.create_system = _UNIX
            info.external_attr = _MEMBER_MODE
            archive.writestr(info, member.getvalue())
    return buffer.getvalue()


def _read(folder: Path, name: str) -> bytes:
    """Return the bytes of the folder's file ``name``."""
    try:
        return (folder / name).read_bytes()
    except OSError as error:
        msg = f"{folder}: cannot read {name}: {error.strerror}"
        raise ModelFormatError(msg) from error


def _read_manifest(folder: Path) -> dict[str, object]:
    """Return the folder's manifest, checked for its format, version and fields."""
    try:
        manifest: object = json.loads(_read(folder, MANIFEST_FILE))
    except ValueError as error:
        msg = f"{MANIFEST_FILE}: not JSON: {error}"
        raise ModelFormatError(msg) from error
    if not isinstance(manifest, dict):
        msg = f"{MANIFEST_FILE}: not a JSON object"
        raise ModelFormatError(msg)
    fields = cast("dict[str, object]", manifest)
    if fields.get("format") != FORMAT:
        msg = (
            f"{MANIFEST_FILE}: not a TD network's manifest: its format is "
            f"{fields.get('format')!r}, not {FORMAT!r}"
        )
        raise ModelFormatError(msg)
    if "format_version" not in fields:
        msg = f"{MANIFEST_FILE}: no format_version"
        raise ModelFormatError(msg)
    version = fields["format_version"]
    if type(version) is not int or version != FORMAT_VERSION:
        msg = (
            f"{MANIFEST_FILE}: format version {version!r}: this code reads version "
            f"{FORMAT_VERSION} only"
        )
        raise ModelVersionError(msg)
    missing = [name for name in _FIELDS if name not in fields]
    if missing:
        msg = f"{MANIFEST_FILE}: missing {', '.join(missing)}"
        raise ModelFormatError(msg)
    extra = sorted(set(fields) - set(_FIELDS))
    if extra:
        msg = f"{MANIFEST_FILE}: unexpected {', '.join(extra)}"
        raise ModelFormatError(msg)
    if fields["encoding"] != ENCODING_ID:
        msg = (
            f"{MANIFEST_FILE}: encoding {fields['encoding']!r}: this code reads "
            f"{ENCODING_ID!r} only"
        )
        raise ModelFormatError(msg)
    return fields


def _dtype(value: object) -> Dtype:
    """Return the manifest's dtype, if it is one a model may be stored in."""
    for dtype in DTYPES:
        if value == dtype:
            return dtype
    msg = f"{MANIFEST_FILE}: dtype {value!r}: 'float32' or 'float64' only"
    raise ModelFormatError(msg)


def _shapes(value: object) -> dict[str, tuple[int, ...]]:
    """Return the manifest's shapes, if they make a 196-H-5 network."""
    if (
        not isinstance(value, dict)
        or sorted(value) != sorted(ARRAY_NAMES)
        or not all(
            isinstance(shape, list) and all(type(size) is int for size in shape)
            for shape in value.values()
        )
    ):
        msg = (
            f"{MANIFEST_FILE}: shapes: an object that gives each of "
            f"{', '.join(ARRAY_NAMES)} a list of whole numbers, not {value!r}"
        )
        raise ModelFormatError(msg)
    shapes = {name: tuple(cast("list[int]", value[name])) for name in ARRAY_NAMES}
    hidden_weights = shapes["hidden_weights"]
    hidden = hidden_weights[-1] if hidden_weights else 0
    expected = {
        "hidden_weights": (INPUTS, hidden),
        "hidden_biases": (hidden,),
        "output_weights": (hidden, OUTPUTS),
        "output_biases": (OUTPUTS,),
    }
    if hidden < 1 or shapes != expected:
        msg = (
            f"{MANIFEST_FILE}: the shapes {shapes} make no {INPUTS}-H-{OUTPUTS} "
            "network with H at least 1"
        )
        raise ModelShapeError(msg)
    return shapes


def _provenance(value: object) -> Provenance:
    """Return the manifest's provenance, if it has its fields, of their types."""
    fields = value if isinstance(value, dict) else {}
    if sorted(fields) == sorted(_PROVENANCE_FIELDS):
        run_id, games, seed, hyperparameters = (
            fields[name] for name in _PROVENANCE_FIELDS
        )
        if (
            isinstance(run_id, str)
            and isinstance(games, int)
            and isinstance(seed, int)
            and isinstance(hyperparameters, dict)
        ):
            try:
                return Provenance(run_id, games, seed, hyperparameters)
            except InvalidNetworkError as error:
                msg = f"{MANIFEST_FILE}: provenance: {error}"
                raise ModelFormatError(msg) from error
    msg = (
        f"{MANIFEST_FILE}: provenance: an object of {', '.join(_PROVENANCE_FIELDS)}: "
        "a text, two whole numbers and an object"
    )
    raise ModelFormatError(msg)


def _arrays(
    weights: bytes, dtype: Dtype, shapes: Mapping[str, tuple[int, ...]]
) -> dict[str, FloatArray]:
    """Return the archive's arrays in float64, if they have the dtype and shapes."""
    members = [f"{name}.npy" for name in ARRAY_NAMES]
    arrays: dict[str, npt.NDArray[np.generic]] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(weights)) as archive:
            found = sorted(archive.namelist())
            if found != sorted(members):
                msg = (
                    f"{WEIGHTS_FILE} holds {', '.join(found)}, not the four arrays "
                    f"{', '.join(members)}"
                )
                raise ModelFormatError(msg)
            for name, member in zip(ARRAY_NAMES, members, strict=True):
                with archive.open(member) as stream:
                    arrays[name] = _read_array(stream, member)
    except zipfile.BadZipFile as error:
        msg = f"{WEIGHTS_FILE} is not a ZIP archive: {error}"
        raise ModelFormatError(msg) from error
    for name, array in arrays.items():
        if array.dtype != np.dtype(dtype):
            msg = f"{WEIGHTS_FILE}: {name} is stored as {array.dtype}, not {dtype}"
            raise ModelFormatError(msg)
        if array.shape != shapes[name]:
            msg = (
                f"{WEIGHTS_FILE}: {name} has shape {array.shape}, but the manifest "
                f"says {shapes[name]}"
            )
            raise ModelShapeError(msg)
    return {name: array.astype(np.float64) for name, array in arrays.items()}


def _read_array(stream: IO[bytes], member: str) -> npt.NDArray[np.generic]:
    """Return the array a member holds, never unpickling an object."""
    try:
        array: npt.NDArray[np.generic] = np.lib.format.read_array(
            stream, allow_pickle=False
        )
    except ValueError as error:
        msg = f"{WEIGHTS_FILE}: {member} is not an array in .npy format: {error}"
        raise ModelFormatError(msg) from error
    return array
