"""The model files: a network's weights and the manifest that says how to read them.

A model is a folder of two files, in format :data:`FORMAT`, version
:data:`FORMAT_VERSION` or :data:`GATED_FORMAT_VERSION` (spec BG-53, Q005; spec BG-55,
Q008; ADR-013):

- ``weights.npz`` (:data:`WEIGHTS_FILE`): an uncompressed ZIP archive of the four
  arrays (:data:`ARRAY_NAMES`), each a ``.npy`` member, in the model's dtype. The
  members carry a fixed date, mode and system, so the same weights always give the
  same bytes and the same SHA-256, whenever and wherever they are written;
- ``manifest.json`` (:data:`MANIFEST_FILE`): exactly these fields: ``format``,
  ``format_version``, ``encoding``, ``dtype`` (``float32`` or ``float64``),
  ``shapes`` (the four arrays'), ``weights_sha256``, and ``provenance`` (the run's
  id, the games it played, its seed and its hyperparameters), and, in version 2,
  ``gating``: the summary of the gate the model passed (:class:`GatingSummary`).

A model without a gating summary is written as version 1, as every learner's
checkpoint is; a model with one is written as version 2, as the champion is. The loader
reads both.

A champion is stored in float32, about 65 KB; a learner's checkpoints may be stored
in float64, so that a run resumed from one continues exactly. The network always
computes in float64.

:func:`load_model` refuses what it does not understand, each kind of mismatch with
its own error (:mod:`~backgammon_ai.td.errors`):

- a format version that is neither 1 nor 2:
  :class:`~backgammon_ai.td.errors.ModelVersionError`;
- shapes that make no 196-H-5 network, or differ from the manifest's:
  :class:`~backgammon_ai.td.errors.ModelShapeError`;
- weights whose hash is not the manifest's:
  :class:`~backgammon_ai.td.errors.ModelChecksumError`;
- anything else that breaks the format:
  :class:`~backgammon_ai.td.errors.ModelFormatError`.

It never unpickles. A model with another encoding, or a manifest with a new field,
comes with a new format version.

:func:`weights_digest` and :func:`stored_network` say what a model's weights file would
hold, without writing it: the gate plays the network as it will be stored, and names
the file by its hash.
"""

import hashlib
import io
import json
import math
import re
import zipfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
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
    "GATED_FORMAT_VERSION",
    "MANIFEST_FILE",
    "OPPONENTS",
    "WEIGHTS_FILE",
    "Dtype",
    "GatingSummary",
    "Hyperparameter",
    "Model",
    "Opponent",
    "Provenance",
    "load_model",
    "save_model",
    "stored_network",
    "weights_digest",
]

type Dtype = Literal["float32", "float64"]
"""The precision a model's weights are stored in."""

type Opponent = Literal["pubeval", "champion"]
"""What a candidate was gated against: PubEval, or the champion that reigned."""

type Hyperparameter = bool | int | float | str
"""A learner's setting, as a manifest records it."""

FORMAT: Final = "backgammon-td-network"
"""What a TD network's manifest says it is."""

FORMAT_VERSION: Final = 1
"""The first version of the format: a model with no gating summary, as a learner's
checkpoint is. This code writes it for such a model, and reads it."""

GATED_FORMAT_VERSION: Final = 2
"""The second version, which adds the gating summary (spec BG-55, Q008): the champion's.
This code writes it for a model that carries a summary, and reads it."""

OPPONENTS: Final[tuple[Opponent, ...]] = ("pubeval", "champion")
"""What a candidate may be gated against."""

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
"""The fields of a version 1 manifest, in the order it is written."""

_GATED_FIELDS: Final = (*_FIELDS, "gating")
"""The fields of a version 2 manifest: version 1's and the gating summary."""

_GATING_FIELDS: Final = (
    "opponent",
    "opponent_sha256",
    "games",
    "seed",
    "points_per_game",
    "points_low",
    "points_high",
    "win_rate",
    "gammons",
    "backgammons",
    "commit",
)
"""The gating summary's fields, in the order they are written."""

_MOST_POINTS: Final = 3
"""The most points a game is worth without the cube: a backgammon."""

_SLACK: Final = 1e-9
"""How far a mean may lie outside its own interval: the rounding of two sums."""

_FEWEST_GAMES: Final = 2
"""A gate plays at least one pair of games."""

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


@dataclass(frozen=True, slots=True)
class GatingSummary:
    """The gate a champion passed: what it played, how it did, and the code that ran.

    The summary of the gating report (spec BG-55, Q006), which a manifest of format 2
    carries. It does not say the gate was passed: the loader reads models, and the gate
    decides.

    :param opponent: What the candidate was gated against: ``pubeval``, or the
        ``champion`` that reigned.
    :param opponent_sha256: The SHA-256 of that champion's weights file, so that the
        summary names the model it beat; ``None`` against PubEval.
    :param games: The games played, in duplicate-dice pairs: even, 2 or more.
    :param seed: The series' seed.
    :param points_per_game: The candidate's points per game.
    :param points_low: The lower end of its 95% interval over the pairs.
    :param points_high: The upper end.
    :param win_rate: The share of the games the candidate won.
    :param gammons: The games it won with a gammon.
    :param backgammons: The games it won with a backgammon.
    :param commit: The code's commit, as the gate recorded it.
    :raises InvalidNetworkError: If a field cannot be one of a gate's.

    >>> GatingSummary(
    ...     "pubeval",
    ...     None,
    ...     games=10_000,
    ...     seed=0,
    ...     points_per_game=0.25,
    ...     points_low=0.2,
    ...     points_high=0.3,
    ...     win_rate=0.56,
    ...     gammons=900,
    ...     backgammons=30,
    ...     commit="abc123",
    ... ).opponent
    'pubeval'
    """

    opponent: Opponent
    opponent_sha256: str | None
    games: int
    seed: int
    points_per_game: float
    points_low: float
    points_high: float
    win_rate: float
    gammons: int
    backgammons: int
    commit: str

    def __post_init__(self) -> None:
        """Check every field; numbers are kept as floats."""
        self._check_opponent()
        games: object = self.games
        if type(games) is not int or games < _FEWEST_GAMES or games % 2:
            msg = f"games: an even number, 2 or more, not {games!r}"
            raise InvalidNetworkError(msg)
        for name, number in (
            ("seed", self.seed),
            ("gammons", self.gammons),
            ("backgammons", self.backgammons),
        ):
            if type(number) is not int or number < 0:
                msg = f"{name}: a whole number, 0 or more, not {number!r}"
                raise InvalidNetworkError(msg)
        if self.gammons + self.backgammons > self.games:
            msg = (
                f"gammons and backgammons: {self.gammons} + {self.backgammons} "
                f"cannot exceed the games, {self.games}"
            )
            raise InvalidNetworkError(msg)
        for name in ("points_per_game", "points_low", "points_high", "win_rate"):
            number = getattr(self, name)
            if (
                isinstance(number, bool)
                or not isinstance(number, int | float)
                or not math.isfinite(number)
            ):
                msg = f"{name}: a finite number, not {number!r}"
                raise InvalidNetworkError(msg)
            object.__setattr__(self, name, float(number))
        self._check_ranges()
        commit: object = self.commit
        if not isinstance(commit, str) or not commit:
            msg = f"commit: a text of at least one character, not {commit!r}"
            raise InvalidNetworkError(msg)

    def _check_opponent(self) -> None:
        """Check the opponent, and that its hash is there exactly for a champion."""
        opponent: object = self.opponent
        sha: object = self.opponent_sha256
        if opponent not in OPPONENTS:
            msg = f"opponent: 'pubeval' or 'champion', not {opponent!r}"
            raise InvalidNetworkError(msg)
        if opponent == "pubeval" and sha is not None:
            msg = f"opponent_sha256: none against PubEval, not {sha!r}"
            raise InvalidNetworkError(msg)
        if opponent == "champion" and not (
            isinstance(sha, str) and _SHA256.fullmatch(sha)
        ):
            msg = (
                "opponent_sha256: the champion's SHA-256, 64 hexadecimal digits in "
                f"lower case, not {sha!r}"
            )
            raise InvalidNetworkError(msg)

    def _check_ranges(self) -> None:
        """Check the points and the win rate against what a game can give."""
        mean = self.points_per_game
        if abs(mean) > _MOST_POINTS:
            msg = f"points_per_game: between -3 and 3, not {mean!r}"
            raise InvalidNetworkError(msg)
        if self.points_low > mean + _SLACK:
            msg = f"points_low: {self.points_low!r} is above the mean {mean!r}"
            raise InvalidNetworkError(msg)
        if self.points_high < mean - _SLACK:
            msg = f"points_high: {self.points_high!r} is below the mean {mean!r}"
            raise InvalidNetworkError(msg)
        if not 0 <= self.win_rate <= 1:
            msg = f"win_rate: between 0 and 1, not {self.win_rate!r}"
            raise InvalidNetworkError(msg)


@dataclass(frozen=True, slots=True, eq=False)
class Model:
    """A network, where it comes from, and the precision it is stored in.

    :param network: The network.
    :param provenance: The training run that wrote its weights.
    :param dtype: The precision of its weights file: ``float32`` (a champion, about
        65 KB) or ``float64`` (exact, for a learner's checkpoints).
    :param gating: The gate the model passed, if it is a champion: its manifest is
        then of format 2.
    :raises InvalidNetworkError: If the dtype is neither, or the gating is not a
        summary.
    """

    network: TDNetwork
    provenance: Provenance
    dtype: Dtype = "float32"
    gating: GatingSummary | None = None

    def __post_init__(self) -> None:
        """Check the dtype and the gating."""
        if self.dtype not in DTYPES:
            msg = f"dtype: 'float32' or 'float64', not {self.dtype!r}"
            raise InvalidNetworkError(msg)
        gating: object = self.gating
        if gating is not None and not isinstance(gating, GatingSummary):
            msg = f"gating: a GatingSummary or None, not {gating!r}"
            raise InvalidNetworkError(msg)


def save_model(model: Model, folder: Path) -> str:
    """Write ``model`` into ``folder``: its weights file, then its manifest.

    The folder is created if it does not exist, and the files are replaced if they
    do. A float32 file rounds each weight to the nearest float32. The manifest is of
    format 1, or of format 2 if the model carries a gating summary.

    :param model: The model to write.
    :param folder: The model's folder.
    :return: The SHA-256 of the weights file, as the manifest records it.
    """
    arrays = _stored_arrays(model)
    weights = _archive(arrays)
    digest = hashlib.sha256(weights).hexdigest()
    manifest: dict[str, object] = {
        "format": FORMAT,
        "format_version": (
            FORMAT_VERSION if model.gating is None else GATED_FORMAT_VERSION
        ),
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
    if model.gating is not None:
        manifest["gating"] = asdict(model.gating)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / WEIGHTS_FILE).write_bytes(weights)
    text = json.dumps(manifest, indent=2, allow_nan=False) + "\n"
    (folder / MANIFEST_FILE).write_text(text, encoding="utf-8")
    return digest


def weights_digest(model: Model) -> str:
    """Return the SHA-256 of the weights file :func:`save_model` would write.

    Nothing is written. The digest names the weights as stored, in the model's dtype,
    and nothing else: not the provenance, not the gating summary.

    :param model: The model.
    :return: The digest, in lower-case hexadecimal.
    """
    return hashlib.sha256(_archive(_stored_arrays(model))).hexdigest()


def stored_network(model: Model) -> TDNetwork:
    """Return the network as its weights file holds it, in float64.

    For a float32 model, each weight is rounded to the nearest float32, as saving then
    loading would do; for a float64 model the network is the model's own. The gate
    plays this network, so that its verdict is the shipped file's.

    :param model: The model.
    :return: The network :func:`load_model` would give for the saved model.
    """
    arrays = _stored_arrays(model)
    return TDNetwork(*(arrays[name].astype(np.float64) for name in ARRAY_NAMES))


def load_model(folder: Path) -> Model:
    """Read the model in ``folder``, refusing anything that does not fit the format.

    It checks, in order: the manifest is a JSON object of a TD network, of format
    version 1 or 2, with exactly the fields of its version, the encoding and a dtype
    this code knows, shapes that make a 196-H-5 network, a provenance it can read and,
    in version 2, a gating summary; then the weights' SHA-256; then the archive's four
    arrays, their dtype and their shapes.

    :param folder: The model's folder.
    :return: The model, its network in float64.
    :raises ModelFormatError: If a file is missing or anything breaks the format.
    :raises ModelVersionError: If the format version is neither 1 nor 2.
    :raises ModelShapeError: If the shapes make no 196-H-5 network, or an array's
        differs from the manifest's.
    :raises ModelChecksumError: If the weights' SHA-256 is not the manifest's.
    """
    manifest = _read_manifest(folder)
    dtype = _dtype(manifest["dtype"])
    shapes = _shapes(manifest["shapes"])
    provenance = _provenance(manifest["provenance"])
    gating = _gating(manifest["gating"]) if "gating" in manifest else None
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
    return Model(network, provenance, dtype, gating)


def _stored_arrays(model: Model) -> dict[str, npt.NDArray[np.generic]]:
    """Return the network's four arrays in the model's dtype, by name."""
    network = model.network
    return {
        "hidden_weights": network.hidden_weights.astype(model.dtype),
        "hidden_biases": network.hidden_biases.astype(model.dtype),
        "output_weights": network.output_weights.astype(model.dtype),
        "output_biases": network.output_biases.astype(model.dtype),
    }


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
    if type(version) is not int or version not in {
        FORMAT_VERSION,
        GATED_FORMAT_VERSION,
    }:
        msg = (
            f"{MANIFEST_FILE}: format version {version!r}: this code reads versions "
            f"{FORMAT_VERSION} and {GATED_FORMAT_VERSION} only"
        )
        raise ModelVersionError(msg)
    expected = _FIELDS if version == FORMAT_VERSION else _GATED_FIELDS
    missing = [name for name in expected if name not in fields]
    if missing:
        msg = f"{MANIFEST_FILE}: missing {', '.join(missing)}"
        raise ModelFormatError(msg)
    extra = sorted(set(fields) - set(expected))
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


def _gating(value: object) -> GatingSummary:
    """Return the manifest's gating summary, if it has its fields, of their types."""
    fields = value if isinstance(value, dict) else {}
    if sorted(fields) == sorted(_GATING_FIELDS):
        (
            opponent,
            sha,
            games,
            seed,
            mean,
            low,
            high,
            rate,
            gammons,
            backgammons,
            commit,
        ) = (fields[name] for name in _GATING_FIELDS)
        if (
            isinstance(opponent, str)
            and (sha is None or isinstance(sha, str))
            and all(type(count) is int for count in (games, seed, gammons, backgammons))
            and all(
                isinstance(number, int | float) and not isinstance(number, bool)
                for number in (mean, low, high, rate)
            )
            and isinstance(commit, str)
        ):
            try:
                return GatingSummary(
                    cast("Opponent", opponent),
                    sha,
                    games,
                    seed,
                    mean,
                    low,
                    high,
                    rate,
                    gammons,
                    backgammons,
                    commit,
                )
            except InvalidNetworkError as error:
                msg = f"{MANIFEST_FILE}: gating: {error}"
                raise ModelFormatError(msg) from error
    msg = (
        f"{MANIFEST_FILE}: gating: an object of {', '.join(_GATING_FIELDS)}: texts, "
        "whole numbers and numbers, the hash a text or null"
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
