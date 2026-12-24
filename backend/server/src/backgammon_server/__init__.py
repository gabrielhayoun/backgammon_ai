"""The backgammon server: use cases and ports, and the adapters that implement them.

The package follows the layers of ADR-002:

- :mod:`backgammon_server.application` holds the use cases, the match sessions and the
  ports they need, as ``Protocol`` classes. It knows the engine and the AI package's
  agent contract, and nothing else: no framework, no adapter.
- :mod:`backgammon_server.infrastructure` holds the adapters that implement those ports:
  in-memory storage, dice, the clock, ids and the in-process buses of events and of
  pending decisions.
- :mod:`backgammon_server.main` is the composition root, the only module that knows
  every layer; it wires the adapters into the use cases by hand.

import-linter keeps these directions in ``make lint``.
"""

from importlib.metadata import version

__all__ = ["__version__"]

__version__: str = version("backgammon-server")
