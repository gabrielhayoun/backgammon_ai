"""Pure backgammon rules engine.

The package models the game as immutable value objects and pure functions, so the
server, the AI players and the training pipeline can share one source of truth for
the rules. It has no runtime dependencies and performs no I/O.

Every public name of its modules is importable from the package itself:

>>> from backgammon_engine import Side, pip_count, starting_board
>>> pip_count(starting_board(), Side.WHITE)
167
"""

from importlib.metadata import version

from backgammon_engine.board import Board, flip, pip_count, starting_board
from backgammon_engine.cube import Cube, is_valid_cube_value
from backgammon_engine.dice import DIE_FACES, Dice, DieFace
from backgammon_engine.errors import (
    CheckerCountError,
    DicePhaseError,
    EngineError,
    IllegalMoveError,
    InvalidBoardError,
    InvalidCubeError,
    InvalidDiceError,
    InvalidGraphError,
    InvalidMoveError,
    InvalidPointError,
    InvalidSettingsError,
    InvalidStateError,
    InvalidValueError,
    InvalidVariantError,
    NegativeCountError,
    SharedPointError,
    UnknownPlayError,
    UnknownVariantError,
)
from backgammon_engine.keys import PositionKey, position_key
from backgammon_engine.movegen import (
    GraphEdge,
    GraphNode,
    NodeId,
    PlayGraph,
    PlayId,
    apply_move,
    apply_play,
    legal_moves,
    legal_plays,
    play_graph,
    reference_plays,
)
from backgammon_engine.play import MAX_MOVES_PER_PLAY, CheckerMove, Play
from backgammon_engine.points import (
    BAR,
    OFF,
    POINTS,
    SLOTS,
    Counts,
    Point,
    counts_from,
    opposite,
)
from backgammon_engine.side import Side
from backgammon_engine.state import (
    GameState,
    MatchSettings,
    MatchState,
    Phase,
    Score,
)
from backgammon_engine.variants import (
    STANDARD,
    VARIANTS,
    Variant,
    VariantName,
    get_variant,
)

__all__ = [
    "BAR",
    "DIE_FACES",
    "MAX_MOVES_PER_PLAY",
    "OFF",
    "POINTS",
    "SLOTS",
    "STANDARD",
    "VARIANTS",
    "Board",
    "CheckerCountError",
    "CheckerMove",
    "Counts",
    "Cube",
    "Dice",
    "DicePhaseError",
    "DieFace",
    "EngineError",
    "GameState",
    "GraphEdge",
    "GraphNode",
    "IllegalMoveError",
    "InvalidBoardError",
    "InvalidCubeError",
    "InvalidDiceError",
    "InvalidGraphError",
    "InvalidMoveError",
    "InvalidPointError",
    "InvalidSettingsError",
    "InvalidStateError",
    "InvalidValueError",
    "InvalidVariantError",
    "MatchSettings",
    "MatchState",
    "NegativeCountError",
    "NodeId",
    "Phase",
    "Play",
    "PlayGraph",
    "PlayId",
    "Point",
    "PositionKey",
    "Score",
    "SharedPointError",
    "Side",
    "UnknownPlayError",
    "UnknownVariantError",
    "Variant",
    "VariantName",
    "__version__",
    "apply_move",
    "apply_play",
    "counts_from",
    "flip",
    "get_variant",
    "is_valid_cube_value",
    "legal_moves",
    "legal_plays",
    "opposite",
    "pip_count",
    "play_graph",
    "position_key",
    "reference_plays",
    "starting_board",
]

__version__: str = version("backgammon-engine")
