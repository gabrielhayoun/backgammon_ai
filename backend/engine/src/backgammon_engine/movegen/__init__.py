"""Move generation: which checker moves and which plays the rules allow.

Two generators return the legal plays of a roll, and they always agree:

- :func:`legal_plays`, in :mod:`~backgammon_engine.movegen.fast`, is the one to use:
  a depth-first search with make and unmake, more than ten times faster, which serves
  the AI and the server;
- :func:`reference_plays`, in :mod:`~backgammon_engine.movegen.reference`, is written
  to be obviously right rather than fast. It is the yardstick that the fast generator
  and the legal-move graph are checked against, and it is checked against
  hand-verified golden positions.

The reference module also decides what one checker may do with one die
(:func:`legal_moves`) and applies moves to a board (:func:`apply_move`,
:func:`apply_play`).

:func:`play_graph`, in :mod:`~backgammon_engine.movegen.graph`, serves interfaces: a
:class:`PlayGraph` holds every order of every legal play, one checker move per edge,
and its leaves are the plays :func:`legal_plays` returns, numbered in that order.

>>> from backgammon_engine import Dice, Side, starting_board
>>> len(legal_plays(starting_board(), Side.WHITE, Dice(6, 5)))
7
>>> legal_plays(starting_board(), Side.WHITE, Dice(6, 5)) == reference_plays(
...     starting_board(), Side.WHITE, Dice(6, 5)
... )
True
>>> play_graph(starting_board(), Side.WHITE, Dice(6, 5)).plays == legal_plays(
...     starting_board(), Side.WHITE, Dice(6, 5)
... )
True
"""

from backgammon_engine.movegen.fast import legal_plays
from backgammon_engine.movegen.graph import (
    GraphEdge,
    GraphNode,
    NodeId,
    PlayGraph,
    PlayId,
    play_graph,
)
from backgammon_engine.movegen.reference import (
    apply_move,
    apply_play,
    legal_moves,
    reference_plays,
)

__all__ = [
    "GraphEdge",
    "GraphNode",
    "NodeId",
    "PlayGraph",
    "PlayId",
    "apply_move",
    "apply_play",
    "legal_moves",
    "legal_plays",
    "play_graph",
    "reference_plays",
]
