"""The TD network: what the bots need to use a TD-Gammon network, not to train one.

A 196-80-5 network, learned by self-play (BG-54), values a position for its side on
roll (spec BG-53; ADR-013); networks of other sizes, with a second hidden layer, and
reading the expert encoding's 229 inputs do the same (BG-87; ADR-019):

- :mod:`~backgammon_ai.td.encoding` turns a position into Tesauro's 196 inputs,
  always from the side on roll, and a batch of positions into one matrix;
- :mod:`~backgammon_ai.td.expert` and :mod:`~backgammon_ai.td.encodings` hold the
  expert encoding, ``expert-v1`` (the 196 raw inputs and 33 hand-crafted ones), and
  the registry of encodings by name;
- :mod:`~backgammon_ai.td.network` holds :class:`TDNetwork`, the four parameter
  arrays and the forward pass, vectorised over a batch, in float64;
- :mod:`~backgammon_ai.td.outputs` names the five outputs (the chances of a win, of
  a gammon or better, of a backgammon, and the two for a loss), clamps them into a
  consistent set and reads the cubeless equity from them;
- :mod:`~backgammon_ai.td.model` writes and reads a model's files, ``weights.npz``
  and a versioned ``manifest.json`` (format 2 carries the summary of the gate a
  champion passed, format 3 the encoding and the layers), and refuses what it does not
  understand;
- :mod:`~backgammon_ai.td.champion` says where the committed champion lives and loads
  it;
- :mod:`~backgammon_ai.td.evaluator` holds :class:`TDEvaluator`, which implements
  the search's :class:`~backgammon_ai.search.Evaluator`, so the search plays on the
  network unchanged;
- :mod:`~backgammon_ai.td.bots` builds the TD bots of the ladder (BG-56):
  :func:`td_policy` is the search over the champion, whose model
  :func:`champion_evaluator` loads once per process.

This is the only part of the AI package that imports numpy, so neither the package
root nor :mod:`backgammon_ai.evaluators` imports it: the bots that do not use the
network never pay for numpy (PY614). Every public name of the modules is importable
from here.

>>> from backgammon_ai.search import Position, SearchPolicy
>>> from backgammon_engine import STANDARD
>>> network = random_network(seed=53)
>>> start = Position(STANDARD.start_layout, STANDARD.start_layout)
>>> encode(start).shape, network.forward(encode(start)).shape
((196,), (5,))
>>> bot = SearchPolicy(TDEvaluator(network), plies=1)
"""

from backgammon_ai.td.bots import (
    DEADLINE_BUDGET,
    ChampionPolicy,
    ModelPolicy,
    champion_evaluator,
    td_policy,
    warm_champion,
    warm_models,
)
from backgammon_ai.td.champion import (
    CHAMPION_FOLDER,
    REPORT_FILE,
    has_champion,
    load_champion,
)
from backgammon_ai.td.encoding import (
    BAR_INPUT,
    BAR_SCALE,
    ENCODING_ID,
    EXCESS_SCALE,
    INPUTS,
    MAX_COUNT,
    OFF_INPUT,
    OFF_SCALE,
    SIDE_INPUTS,
    UNITS_PER_POINT,
    FloatArray,
    encode,
    encode_batch,
    position_counts,
    raw_inputs,
)
from backgammon_ai.td.encodings import ENCODING_IDS, ENCODINGS, Encoding, get_encoding
from backgammon_ai.td.errors import (
    InvalidNetworkError,
    ModelChecksumError,
    ModelFileError,
    ModelFormatError,
    ModelShapeError,
    ModelVersionError,
    NetworkError,
)
from backgammon_ai.td.evaluator import TDEvaluator
from backgammon_ai.td.expert import (
    EXPERT_ID,
    EXPERT_INPUTS,
    EXPERT_SIDE_INPUTS,
    SHARED_FEATURES,
    SIDE_FEATURES,
    Feature,
    encode_expert_batch,
    expert_features,
    shots_and_escapes,
)
from backgammon_ai.td.model import (
    ARRAY_NAMES,
    DEEP_ARRAY_NAMES,
    DTYPES,
    FORMAT,
    FORMAT_VERSION,
    GATED_FORMAT_VERSION,
    LAYERED_FORMAT_VERSION,
    MANIFEST_FILE,
    OPPONENTS,
    WEIGHTS_FILE,
    Dtype,
    GatingSummary,
    Hyperparameter,
    Model,
    Opponent,
    Provenance,
    load_model,
    save_model,
    stored_network,
    weights_digest,
)
from backgammon_ai.td.network import (
    HIDDEN_UNITS,
    INITIAL_SCALE,
    TDNetwork,
    random_network,
)
from backgammon_ai.td.outputs import (
    OUTPUT_NAMES,
    OUTPUTS,
    Probabilities,
    clamp_outputs,
    equities,
)

__all__ = [
    "ARRAY_NAMES",
    "BAR_INPUT",
    "BAR_SCALE",
    "CHAMPION_FOLDER",
    "DEADLINE_BUDGET",
    "DEEP_ARRAY_NAMES",
    "DTYPES",
    "ENCODINGS",
    "ENCODING_ID",
    "ENCODING_IDS",
    "EXCESS_SCALE",
    "EXPERT_ID",
    "EXPERT_INPUTS",
    "EXPERT_SIDE_INPUTS",
    "FORMAT",
    "FORMAT_VERSION",
    "GATED_FORMAT_VERSION",
    "HIDDEN_UNITS",
    "INITIAL_SCALE",
    "INPUTS",
    "LAYERED_FORMAT_VERSION",
    "MANIFEST_FILE",
    "MAX_COUNT",
    "OFF_INPUT",
    "OFF_SCALE",
    "OPPONENTS",
    "OUTPUTS",
    "OUTPUT_NAMES",
    "REPORT_FILE",
    "SHARED_FEATURES",
    "SIDE_FEATURES",
    "SIDE_INPUTS",
    "UNITS_PER_POINT",
    "WEIGHTS_FILE",
    "ChampionPolicy",
    "Dtype",
    "Encoding",
    "Feature",
    "FloatArray",
    "GatingSummary",
    "Hyperparameter",
    "InvalidNetworkError",
    "Model",
    "ModelChecksumError",
    "ModelFileError",
    "ModelFormatError",
    "ModelPolicy",
    "ModelShapeError",
    "ModelVersionError",
    "NetworkError",
    "Opponent",
    "Probabilities",
    "Provenance",
    "TDEvaluator",
    "TDNetwork",
    "champion_evaluator",
    "clamp_outputs",
    "encode",
    "encode_batch",
    "encode_expert_batch",
    "equities",
    "expert_features",
    "get_encoding",
    "has_champion",
    "load_champion",
    "load_model",
    "position_counts",
    "random_network",
    "raw_inputs",
    "save_model",
    "shots_and_escapes",
    "stored_network",
    "td_policy",
    "warm_champion",
    "warm_models",
    "weights_digest",
]
