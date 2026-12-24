"""The legal-move graph on the wire: every legal way to play a roll (spec BG-19, M007).

After a roll, ``decision_required`` sends the side to move the graph of its roll
(ADR-003). Its shape is that of ``contracts/fixtures/play-graphs.json`` (BG-10), which
the protocol adopts unchanged (Q007):

- ``nodes``, in id order: the root (node 0) first, then the other nodes that are not
  leaves, then the leaves in play order. A node has the dice still to play, its play
  id if it is a leaf, and its edges;
- an edge is one checker move, ``from`` and ``to`` in the mover's own pip numbers (25
  is the bar and 0 is off), with the die it uses, whether it hits, and the node it
  leads to, always a later one;
- ``plays``, the legal plays in play-id order, each with its canonical moves: the list
  that bots and language models choose from by id.

Nodes carry no position. A node's position is the game's board after the moves of
any path from the root to it: a client draws it by applying each edge's move as it
walks (a checker from ``from`` to ``to``; with ``hit``, the opposing checker on that
point goes to its bar). The engine guarantees the graph's structure, which the models
do not check again: every path from the root ends in a leaf, and every order of every
legal play is a path.
"""

from typing import Final

from pydantic import Field

from backgammon_protocol.base import WireModel
from backgammon_protocol.vocabulary import DieFace, NodeId, PlayId

__all__ = [
    "MAX_MOVES",
    "CheckerMoveView",
    "GraphEdgeView",
    "GraphNodeView",
    "PlayGraphView",
    "PlayView",
]

MAX_MOVES: Final = 4
"""The most checker moves a play has, and the most dice a node has left: a double."""

_OFF: Final = 0
"""The slot of the borne-off checkers."""

_BAR: Final = 25
"""The slot of the checkers on the bar."""


class CheckerMoveView(WireModel):
    """One checker moved by one die, in the mover's own pip numbers."""

    from_point: int = Field(alias="from", ge=_OFF + 1, le=_BAR)
    """Where the checker starts: a point (1 to 24) or the bar (25)."""

    to_point: int = Field(alias="to", ge=_OFF, le=_BAR - 1)
    """Where it ends: a point (1 to 24) or off the board (0)."""

    die: DieFace
    """The die the move uses; when bearing off it can be higher than the distance."""

    hit: bool
    """Whether the move sends an opposing blot to the bar."""


class GraphEdgeView(CheckerMoveView):
    """One checker move from a node, and the node the move leads to."""

    target: NodeId
    """The node the move leads to; its id is higher than the id of the node the edge
    leaves."""


class GraphNodeView(WireModel):
    """A partial way to play the roll: the dice still to play, and the moves on."""

    id: NodeId
    """The node's id: its index in the graph's nodes."""

    dice_left: tuple[DieFace, ...] = Field(max_length=MAX_MOVES)
    """The dice still to play, the higher first; a double repeats its number. Empty at
    a leaf: the turn is over, and a die that cannot be played is lost."""

    play_id: PlayId | None
    """The id of the leaf's play; ``null`` for a node that is not a leaf."""

    edges: tuple[GraphEdgeView, ...]
    """The legal moves from here, in decreasing order of starting point and then die;
    none at a leaf."""


class PlayView(WireModel):
    """A legal play: its id and its canonical moves."""

    id: PlayId
    """The play's id: what a client submits in ``submit_play``."""

    moves: tuple[CheckerMoveView, ...] = Field(max_length=MAX_MOVES)
    """The play's moves, in the order the match records them; none for a roll that
    allows no move."""


class PlayGraphView(WireModel):
    """The legal-move graph of a roll: its nodes and the legal play of each leaf."""

    nodes: tuple[GraphNodeView, ...] = Field(min_length=1)
    """The nodes, in id order: the root first, the leaves last."""

    plays: tuple[PlayView, ...] = Field(min_length=1)
    """The legal plays, in play-id order: the canonical plays, greatest first."""
