"""Pure backgammon rules engine.

The package models the game as immutable value objects and pure functions, so the
server, the AI players and the training pipeline can share one source of truth for
the rules. It has no runtime dependencies and performs no I/O.
"""

from importlib.metadata import version

__all__ = ["__version__"]

__version__: str = version("backgammon-engine")
