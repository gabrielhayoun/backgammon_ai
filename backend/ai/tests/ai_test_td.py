"""The TD network's test helpers: a seeded model, and a pure-Python reference (BG-53).

Nothing here depends on a trained network: a model drawn from a fixed seed stands in
for the champion in every test. The reference re-implements, in plain Python and from
Tesauro's description, what ``backgammon_ai.td`` computes with numpy, so the tests
compare the two instead of trusting either:

- :func:`reference_inputs` encodes a position point by point;
- :func:`reference_outputs` runs the network neuron by neuron, with ``math.exp``;
- :func:`decoded` reads the counts back from 196 inputs.
"""

import hashlib
import io
import json
import math
import zipfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import strategies
from hypothesis import strategies as st

from backgammon_ai.search import Position
from backgammon_ai.td import (
    INITIAL_SCALE,
    MANIFEST_FILE,
    WEIGHTS_FILE,
    Dtype,
    GatingSummary,
    Model,
    Provenance,
    TDNetwork,
    random_network,
    save_model,
)
from backgammon_engine import Board, Side

type Manifest = dict[str, object]
type Arrays = dict[str, npt.NDArray[np.generic]]

SEED: Final = 53
"""The seed of the model that stands in for the champion."""

SEEDED_PROVENANCE: Final = Provenance(
    run_id="seeded-test-model",
    games=0,
    seed=SEED,
    hyperparameters={"initial_scale": INITIAL_SCALE},
)
"""What the seeded model's manifest says of it: drawn, never trained."""

SEEDED_GATING: Final = GatingSummary(
    opponent="champion",
    opponent_sha256="ab" * 32,
    games=10_000,
    seed=7,
    points_per_game=0.25,
    points_low=0.125,
    points_high=0.375,
    win_rate=0.5625,
    gammons=1_200,
    backgammons=40,
    commit="0123456789abcdef0123456789abcdef01234567",
)
"""What a gated model's manifest says of its gate: a made-up pass over a champion."""

TOLERANCE: Final = 1e-12
"""The largest difference allowed between two computations of one value: the search's
tolerance (spec BG-48, Q004), which float64 arithmetic meets with room to spare."""


def seeded_network(hidden_units: int = 80) -> TDNetwork:
    """Return the network drawn from :data:`SEED`, with ``hidden_units`` units."""
    return random_network(SEED, hidden_units=hidden_units)


def write_seeded_model(
    folder: Path, *, dtype: Dtype = "float32", gating: GatingSummary | None = None
) -> Path:
    """Write the seeded model into ``folder``, in ``dtype``, and return the folder.

    :param gating: The gating summary to write with it, which makes its manifest
        format 2.
    """
    model = Model(seeded_network(), SEEDED_PROVENANCE, dtype=dtype, gating=gating)
    save_model(model, folder)
    return folder


def position_of(board: Board, side: Side) -> Position:
    """Return ``board`` seen by ``side``, on roll."""
    return Position(on_roll=board.counts(side), opponent=board.counts(side.opponent))


def drawn_positions() -> st.SearchStrategy[Position]:
    """Draw a position of any variant, seen by either side."""
    return st.builds(position_of, strategies.boards(), strategies.sides)


def reference_inputs(position: Position) -> list[float]:
    """Return Tesauro's 196 inputs for ``position``, computed point by point.

    For the side on roll, then its opponent: four units for each of its points 1 to
    24, in its own numbering (on for at least one, two and three checkers; then half
    the checkers above three); then half its checkers on the bar; then its checkers
    borne off over 15.
    """
    inputs: list[float] = []
    for counts in (position.on_roll, position.opponent):
        for point in range(1, 25):
            checkers = counts[point]
            inputs.append(1.0 if checkers >= 1 else 0.0)
            inputs.append(1.0 if checkers >= 2 else 0.0)
            inputs.append(1.0 if checkers >= 3 else 0.0)
            inputs.append((checkers - 3) / 2 if checkers > 3 else 0.0)
        inputs.append(counts[25] / 2)
        inputs.append(counts[0] / 15)
    return inputs


def decoded(inputs: Sequence[float]) -> Position:
    """Return the position whose 196 inputs these are: the encoding read backwards."""
    sides = []
    for start in (0, 98):
        half = inputs[start : start + 98]
        counts = [round(half[97] * 15)]
        for point in range(1, 25):
            units = half[4 * (point - 1) : 4 * point]
            counts.append(round(units[0] + units[1] + units[2] + 2 * units[3]))
        counts.append(round(half[96] * 2))
        sides.append(tuple(counts))
    return Position(on_roll=sides[0], opponent=sides[1])


def logistic(value: float) -> float:
    """Return ``1 / (1 + exp(-value))``, the textbook way."""
    return 1.0 / (1.0 + math.exp(-value))


def reference_outputs(network: TDNetwork, inputs: Sequence[float]) -> list[float]:
    """Return the network's five raw outputs for ``inputs``, neuron by neuron."""
    hidden_weights = network.hidden_weights.tolist()
    hidden_biases = network.hidden_biases.tolist()
    output_weights = network.output_weights.tolist()
    output_biases = network.output_biases.tolist()
    hidden = [
        logistic(
            hidden_biases[unit]
            + sum(
                value * hidden_weights[index][unit]
                for index, value in enumerate(inputs)
            )
        )
        for unit in range(len(hidden_biases))
    ]
    return [
        logistic(
            output_biases[output]
            + sum(
                value * output_weights[unit][output]
                for unit, value in enumerate(hidden)
            )
        )
        for output in range(len(output_biases))
    ]


# --------------------------------------------------------- tampering with files


def read_manifest(folder: Path) -> Manifest:
    """Return the manifest in ``folder``, parsed."""
    manifest: Manifest = json.loads(
        (folder / MANIFEST_FILE).read_text(encoding="utf-8")
    )
    return manifest


def write_manifest(folder: Path, manifest: object) -> None:
    """Write ``manifest`` as the folder's manifest, as JSON."""
    (folder / MANIFEST_FILE).write_text(json.dumps(manifest), encoding="utf-8")


def read_arrays(folder: Path) -> Arrays:
    """Return the arrays of the folder's weights file, by name."""
    with np.load(folder / WEIGHTS_FILE, allow_pickle=False) as archive:
        return {name: archive[name] for name in archive.files}


def archive_of(arrays: Mapping[str, npt.NDArray[np.generic]]) -> bytes:
    """Return a ``.npz`` archive of ``arrays``, written with numpy's own writer."""
    buffer = io.BytesIO()
    np.savez(buffer, **arrays)  # type: ignore[arg-type]  # the stubs want ArrayLike
    return buffer.getvalue()


def tamper(
    folder: Path,
    *,
    manifest: Callable[[Manifest], object] | None = None,
    weights: bytes | None = None,
    rehash: bool = True,
) -> None:
    """Change a saved model's files, and by default make its hash agree again.

    :param folder: The model's folder.
    :param manifest: Returns the manifest to write, given the one in the folder.
    :param weights: The bytes to write as the weights file.
    :param rehash: Whether to write the new weights' SHA-256 into the manifest, so
        that only the change under test is wrong.
    """
    if weights is not None:
        (folder / WEIGHTS_FILE).write_bytes(weights)
    current = read_manifest(folder)
    if rehash:
        digest = hashlib.sha256((folder / WEIGHTS_FILE).read_bytes()).hexdigest()
        current["weights_sha256"] = digest
    write_manifest(folder, current if manifest is None else manifest(current))


def zip_of(members: Mapping[str, bytes]) -> bytes:
    """Return a ZIP archive of ``members``, each name with its bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


# ------------------------------------------------- the expert encoding's references


def reference_expert(position: Position) -> list[float]:
    """Return the 33 expert inputs but the shots, point by point, in plain Python.

    The side on roll's 15, its opponent's 15 and the 3 shared, as ``backgammon_ai.td.
    expert`` documents them, with the exposure and the escapes left at ``nan`` for the
    caller to fill in: they are counted by the engine, not by this reference.
    """
    sides = (position.on_roll, position.opponent)
    pips = []
    rearmost = []
    blocks: list[list[float]] = []
    for counts in sides:
        points = counts[1:25]
        made = [count >= 2 for count in points]
        run = longest = 0
        for point_made in made:
            run = run + 1 if point_made else 0
            longest = max(longest, run)
        total = sum(point * counts[point] for point in range(1, 25)) + 25 * counts[25]
        occupied = [slot for slot in range(1, 26) if counts[slot] > 0]
        deepest = max(occupied) if occupied else 0
        pips.append(total)
        rearmost.append(deepest)
        blocks.append(
            [
                total / 200,
                min(sum(count == 1 for count in points), 4) / 4,
                math.nan,
                math.nan,
                min(longest, 6) / 6,
                sum(made[0:6]) / 6,
                sum(made[18:24]) / 6,
                float(made[19] or made[20]),
                (sum(points[18:24]) + counts[25]) / 15,
                sum(points[0:6]) / 15,
                sum(max(count - 2, 0) for count in points) / 13,
                max(points) / 15,
                sum(made) / 7,
                deepest / 25,
                (
                    sum(((point + 5) // 6) * counts[point] for point in range(1, 25))
                    + 4 * counts[25]
                )
                / 60,
            ]
        )
    own, theirs = pips
    shared = [
        float(rearmost[0] + rearmost[1] > 25),
        max(-1.0, min(1.0, (theirs - own) / 100)),
        own / (own + theirs) if own + theirs else 0.5,
    ]
    return [*blocks[0], *blocks[1], *shared]
