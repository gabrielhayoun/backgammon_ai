"""The legal-move graph: every legal way to play a roll, one checker move at a time.

After each roll the server sends the side to move a :class:`PlayGraph` (ADR-003). The
interface walks it, one checker move per edge, and submits the id of the leaf it
reaches, so it can offer click, drag, undo and every order of the moves without any
rules of its own:

- a **node** is a partial position and the dice still to play. Two orders of moves
  that reach the same position with the same dice left meet in the same node, so the
  graph is a directed acyclic graph rather than a tree;
- an **edge** is one checker move (from point, to point, die, hit), legal in the node
  it leaves, and the node it leads to;
- a **leaf** is a legal play: the end of the ways to play the roll that use as many
  dice as possible and the higher die when only one can be played, one leaf per final
  position. A leaf has no edge and no dice left, and its play id names its play in
  :attr:`PlayGraph.plays`, which is exactly what
  :func:`~backgammon_engine.movegen.fast.legal_plays` returns.

The graph is pruned: a move is an edge only if some legal way to play the roll goes
through it, so every path from the root ends in a leaf, and every order and route of
every legal play is a path. A roll that allows no move gives a graph whose root is
its only leaf, the empty play.

Ids are deterministic. The root is node 0; the nodes that are not leaves come first,
by the number of moves made, then by the greatest sequence of moves that reaches them
(comparing moves by starting point, then die); the leaves follow, in play order. Every
edge therefore leads to a node with a higher id.

:func:`play_graph` builds the graph with a depth-first search on a scratch copy of the
position, as the fast generator does, but it tries every order of the moves, and
meets each node once. It applies the dice rules to the ends of the search once it
knows the most dice any end uses, prunes what cannot reach a legal end, and numbers
what is left.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from typing import Final, NewType

from backgammon_engine.board import Board
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.errors import (
    IllegalMoveError,
    InvalidGraphError,
    UnknownPlayError,
)
from backgammon_engine.play import MAX_MOVES_PER_PLAY, CheckerMove, Play
from backgammon_engine.points import BAR, OFF, POINTS, Point
from backgammon_engine.side import Side

__all__ = ["GraphEdge", "GraphNode", "NodeId", "PlayGraph", "PlayId", "play_graph"]

NodeId = NewType("NodeId", int)
"""A node's id: its index in :attr:`PlayGraph.nodes`. The root is node 0."""

PlayId = NewType("PlayId", int)
"""A leaf's play id: the index of its play in :attr:`PlayGraph.plays`.

This is the id a client submits to choose its play (ADR-005), and the number bots and
language models see next to each play of the list :attr:`PlayGraph.plays`.
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class GraphEdge:
    """One checker move of a node, and the node the move leads to.

    :param move: The checker move, in the mover's own pip numbers. It is legal in the
        node the edge leaves, with one of that node's dice.
    :param target: The node the move leads to; its id is higher than the id of the
        node the edge leaves.

    >>> from backgammon_engine.points import Point
    >>> step = CheckerMove(from_point=Point(13), to_point=Point(7), die=6)
    >>> GraphEdge(move=step, target=NodeId(3)).target
    3
    """

    move: CheckerMove
    target: NodeId


@dataclass(frozen=True, slots=True, kw_only=True)
class GraphNode:
    """A partial position of the roll, with the dice still to play and the moves left.

    The position itself is not stored: it is the start position after the moves of any
    path from the root to the node. A leaf has no edge and no dice left, and it has
    the play id of its play. Every other node has edges, and dice left to play them.

    :param id: The node's id, its index in :attr:`PlayGraph.nodes`.
    :param dice_left: The dice still to play, the higher first; a double repeats its
        number. Empty at a leaf: the turn is over, and a die that cannot be played is
        lost.
    :param edges: The legal moves from here, as edges, in decreasing order of starting
        point and then die: the order of the canonical play.
    :param play_id: The play id of a leaf; ``None`` for every other node.

    >>> GraphNode(id=NodeId(4), play_id=PlayId(0)).is_leaf
    True
    """

    id: NodeId
    dice_left: tuple[DieFace, ...] = ()
    edges: tuple[GraphEdge, ...] = ()
    play_id: PlayId | None = None

    @property
    def is_leaf(self) -> bool:
        """Whether the node is a leaf: the end of a legal play."""
        return self.play_id is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayGraph:
    """The legal-move graph of a roll: its nodes, and the legal play of each leaf.

    Build it with :func:`~backgammon_engine.movegen.graph.play_graph`. Building one by
    hand checks its structure: node ``i`` has id ``i``; a node is a leaf exactly when
    it has no edge, and a leaf has no dice left; the leaves come after every other
    node, the ``k``-th of them with play id ``k``, one leaf per play; every edge leads
    to an existing node with a higher id, and every node but the root is reached by
    an edge; a node's edges are in strictly decreasing order of starting point and
    die. Every path from the root therefore ends in a leaf.

    :param nodes: The nodes, in id order; the root first.
    :param plays: The legal plays, in play-id order: the canonical plays, greatest
        first.
    :raises InvalidGraphError: If the nodes, edges and plays do not fit together; the
        message names the faulty node.
    """

    nodes: tuple[GraphNode, ...]
    plays: tuple[Play, ...]

    def __post_init__(self) -> None:
        """Refuse nodes, edges and plays that do not form a legal-move graph."""
        _check_structure(self.nodes, len(self.plays))

    @property
    def root(self) -> GraphNode:
        """The node every walk starts from: the roll before any move, node 0."""
        return self.nodes[0]

    def play(self, play_id: PlayId) -> Play:
        """Return the play of the leaf with ``play_id``: the canonical play.

        :param play_id: A play id, such as the one a client submits.
        :return: The play, written with its canonical moves: what the match records.
        :raises UnknownPlayError: If no leaf of this graph has that play id.
        """
        if not 0 <= play_id < len(self.plays):
            msg = (
                f"no leaf of this graph has play id {play_id}: its plays are "
                f"numbered 0 to {len(self.plays) - 1}"
            )
            raise UnknownPlayError(msg)
        return self.plays[play_id]

    def follow(self, moves: Iterable[CheckerMove]) -> GraphNode:
        """Return the node that ``moves`` reach from the root, one edge per move.

        Any legal order of a play's moves reaches that play's leaf, so this finds the
        play id of moves entered in whatever order a player chose.

        :param moves: Checker moves, in the order they are played.
        :return: The node reached: a leaf once the moves make a whole legal play.
        :raises IllegalMoveError: If a move is not an edge of the node reached before
            it; the message lists the moves of that node.
        """
        node = self.root
        for move in moves:
            for edge in node.edges:
                if edge.move == move:
                    node = self.nodes[edge.target]
                    break
            else:
                raise IllegalMoveError(_refusal(node, move))
        return node


def _check_structure(nodes: tuple[GraphNode, ...], plays: int) -> None:
    """Raise :class:`InvalidGraphError` unless ``nodes`` and ``plays`` form a graph."""
    if not nodes:
        msg = "a play graph has at least one node: its root"
        raise InvalidGraphError(msg)
    reached = {NodeId(0)}
    leaves = 0
    for index, node in enumerate(nodes):
        _check_node(node, index, leaves, len(nodes))
        if node.play_id is not None:
            leaves += 1
        reached.update(edge.target for edge in node.edges)
    if leaves != plays:
        msg = (
            f"the number of leaves ({leaves}) is not the number of plays ({plays}): "
            "each play is the play of exactly one leaf"
        )
        raise InvalidGraphError(msg)
    unreached = [index for index in range(len(nodes)) if index not in reached]
    if unreached:
        msg = (
            f"no edge leads to node {unreached[0]}: every node but the root is "
            "reached by an edge"
        )
        raise InvalidGraphError(msg)


def _check_node(node: GraphNode, index: int, leaves: int, count: int) -> None:
    """Check one node, the ``index``-th of ``count``, after ``leaves`` leaves."""
    if node.id != index:
        msg = f"node {node.id} is listed at index {index}: a node's id is its index"
        raise InvalidGraphError(msg)
    if node.play_id is not None:
        if node.edges or node.dice_left:
            msg = f"leaf {index} has edges or dice left: a leaf ends the play"
            raise InvalidGraphError(msg)
        if node.play_id != leaves:
            msg = (
                f"leaf {index} has play id {node.play_id}, but the leaves come in "
                f"play order: expected {leaves}"
            )
            raise InvalidGraphError(msg)
        return
    if leaves:
        msg = f"node {index} comes after a leaf: the leaves come last"
        raise InvalidGraphError(msg)
    if not node.edges or not node.dice_left:
        msg = f"node {index} is not a leaf, so it needs edges and dice left"
        raise InvalidGraphError(msg)
    previous = (BAR + 1, 0)
    for edge in node.edges:
        if not index < edge.target < count:
            msg = (
                f"node {index} has an edge to node {edge.target}: every edge leads "
                "to a later node of the graph"
            )
            raise InvalidGraphError(msg)
        rank = (edge.move.from_point, edge.move.die)
        if rank >= previous:
            msg = (
                f"the edges of node {index} are not in decreasing order of starting "
                "point and die"
            )
            raise InvalidGraphError(msg)
        previous = rank


def _refusal(node: GraphNode, move: CheckerMove) -> str:
    """Explain why ``move`` is not an edge of ``node``."""
    if node.play_id is not None:
        return (
            f"{_written(move)} cannot be played: the play ended at node {node.id}, "
            f"the leaf of play {node.play_id}"
        )
    moves = ", ".join(_written(edge.move) for edge in node.edges)
    return f"{_written(move)} is not one of the moves of node {node.id}: {moves}"


def _written(move: CheckerMove) -> str:
    """Write a move for a message: ``13/7``, ``bar/22*``, ``2/off(6)``."""
    start = "bar" if move.from_point == BAR else str(move.from_point)
    end = "off" if move.to_point == OFF else str(move.to_point)
    hit = "*" if move.hit else ""
    die = f"({move.die})" if move.from_point - move.to_point != move.die else ""
    return f"{start}/{end}{hit}{die}"


# --------------------------------------------------------------- building the graph


def play_graph(board: Board, side: Side, dice: Dice) -> PlayGraph:
    """Return the legal-move graph of a roll: every legal way to play it.

    The graph's plays are exactly what
    :func:`~backgammon_engine.movegen.fast.legal_plays` returns, in the same order,
    so a play id is also the number of a play in that list. Its nodes and edges hold
    every order and every route of every legal play, and nothing else; the module's
    description explains its parts and its ids.

    :param board: The position.
    :param side: The side to move; moves are written in its own pip numbers.
    :param dice: The roll; the order of the two dice does not matter.
    :return: The graph. A roll that allows no move gives a single node, the root,
        which is the leaf of the empty play.

    >>> from backgammon_engine.board import starting_board
    >>> graph = play_graph(starting_board(), Side.WHITE, Dice(6, 1))
    >>> len(graph.nodes), len(graph.plays)
    (17, 10)
    >>> [(edge.move.from_point, edge.move.to_point) for edge in graph.root.edges]
    [(24, 18), (24, 23), (13, 7), (8, 2), (8, 7), (6, 5)]

    Both orders of 13/7 and 8/7 reach the leaf of the same play:

    >>> six = CheckerMove(from_point=Point(13), to_point=Point(7), die=6)
    >>> one = CheckerMove(from_point=Point(8), to_point=Point(7), die=1)
    >>> made = graph.follow([one, six])
    >>> made == graph.follow([six, one]), made.play_id
    (True, 5)
    >>> graph.play(PlayId(5)) == Play((six, one))
    True
    """
    return _GraphSearch(board, side).graph(dice)


_POINT_MADE: Final = 2
"""Two or more checkers on a point close it to the opponent; one is a blot."""

_LAST_HOME_POINT: Final = 6
"""A side's home board is its points 1 to 6."""

_DICE_PER_ROLL: Final = 2
"""A roll that is not a double is played once per die."""

_OPPOSITE_SUM: Final = 25
"""A point's two numbers add up to 25: my point ``p`` is my opponent's ``25 - p``."""

_BAR_ONLY: Final = (BAR,)
"""Where moves start while a checker is on the bar: it enters before any other."""

_POINTS_DOWN: Final = tuple(reversed(POINTS))
"""Where moves start otherwise: the points, from 24 down to 1."""

type _Position = tuple[int, ...]
"""A partial position: the mover's 26 counts, then its opponent's 26."""

type _Key = tuple[_Position, tuple[DieFace, ...]]
"""A node of the search: a partial position and the dice still to play."""


@cache
def _checker_move(source: int, die: DieFace, hit: bool) -> CheckerMove:
    """Return the move of a checker from ``source`` with ``die``.

    Checker moves are immutable, so edges and plays share one instance per starting
    point, die and hit flag, as in the fast generator (spec BG-9, Q006).
    """
    return CheckerMove(
        from_point=Point(source),
        to_point=Point(max(source - die, OFF)),
        die=die,
        hit=hit,
    )


class _GraphSearch:
    """The search for every way to play a roll, on a scratch copy of the position.

    ``mine`` and ``theirs`` hold the counts of the side to move and of its opponent,
    each in its own numbering. Only :meth:`make` and :meth:`unmake` change them, and
    the search unmakes every move it makes. The two methods and the move scan are the
    fast generator's, kept line for line identical (spec BG-10, Q007).
    """

    __slots__ = (
        "_checkers",
        "_dice_count",
        "_ends",
        "_inner",
        "_path",
        "mine",
        "theirs",
    )

    def __init__(self, board: Board, side: Side) -> None:
        """Copy ``board`` as ``side``, the side to move, sees it."""
        self.mine = list(board.counts(side))
        self.theirs = list(board.counts(side.opponent))
        self._checkers = board.variant.checkers_per_side
        # The moves of the current path, in the order played.
        self._path: list[CheckerMove] = []
        # How many dice the roll gives to play: 2, or 4 for a double.
        self._dice_count = _DICE_PER_ROLL
        # The nodes that have moves, each with its edges as (move, key reached). A
        # node is recorded once its children are, so children come before parents.
        self._inner: dict[_Key, list[tuple[CheckerMove, _Key]]] = {}
        # The ends of the search, in the order first reached: the dice each uses, and
        # the moves that first reached it, which are the greatest that reach it.
        self._ends: dict[_Key, tuple[int, tuple[CheckerMove, ...]]] = {}

    def graph(self, dice: Dice) -> PlayGraph:
        """Return the graph of ``dice`` from the copied position."""
        if dice.first >= dice.second:
            higher, lower = dice.first, dice.second
        else:
            higher, lower = dice.second, dice.first
        roll = (higher,) * MAX_MOVES_PER_PLAY if dice.is_double else (higher, lower)
        self._dice_count = len(roll)
        root = self._visit(roll)
        legal = self._legal_ends(dice)
        return self._numbered(root, legal, self._kept(legal))

    def make(self, move: CheckerMove) -> None:
        """Play ``move``: its checker moves, and a blot it hits goes to the bar."""
        mine, theirs = self.mine, self.theirs
        mine[move.from_point] -= 1
        mine[move.to_point] += 1
        if move.hit:
            theirs[_OPPOSITE_SUM - move.to_point] -= 1
            theirs[BAR] += 1
        self._path.append(move)

    def unmake(self, move: CheckerMove) -> None:
        """Take back ``move``, the last move made: the exact inverse of :meth:`make`."""
        mine, theirs = self.mine, self.theirs
        self._path.pop()
        if move.hit:
            theirs[BAR] -= 1
            theirs[_OPPOSITE_SUM - move.to_point] += 1
        mine[move.to_point] -= 1
        mine[move.from_point] += 1

    def _visit(self, dice: tuple[DieFace, ...]) -> _Key:
        """Search every way to play ``dice`` from here, and return this node's key.

        Moves are tried greatest first, so the first path to reach a node is the
        greatest sequence of moves that reaches it; a node met again is not searched
        again.

        :param dice: The dice still to play, the higher first: a double's number up
            to four times, or the two numbers of a non-double, or what is left.
        """
        key = ((*self.mine, *self.theirs), dice)
        if key in self._inner or key in self._ends:
            return key
        # The numbers left to play: a double's one number, or a non-double's two.
        faces = dice[:1] if dice and dice[0] == dice[-1] else dice
        moves = self._moves(faces) if faces else []
        if not moves:
            # An end: every die is played, or the dice left cannot be. Bearing off the
            # last checker ends the game, so that path uses every die.
            borne_off = self.mine[OFF] == self._checkers
            used = self._dice_count if borne_off else len(self._path)
            self._ends[key] = (used, tuple(self._path))
            return key
        edges: list[tuple[CheckerMove, _Key]] = []
        for move in moves:
            # A double spends one copy of its number; a non-double keeps its other die.
            rest = dice[1:] if move.die == dice[0] else dice[:1]
            self.make(move)
            edges.append((move, self._visit(rest)))
            self.unmake(move)
        self._inner[key] = edges
        return key

    def _moves(self, faces: tuple[DieFace, ...]) -> list[CheckerMove]:
        """Return every legal move with one of ``faces``, greatest first.

        The moves come by starting point, from the bar down, and from one point the
        higher die first: the order of a node's edges, and the order in which the
        first path to reach a node is the greatest.

        :param faces: The different numbers left to play, the higher first.
        """
        mine, theirs = self.mine, self.theirs
        moves: list[CheckerMove] = []
        highest = OFF
        for source in _BAR_ONLY if mine[BAR] else _POINTS_DOWN:
            if not mine[source]:
                continue
            if highest == OFF:
                highest = source  # the scan goes down: the first point found is highest
            for die in faces:
                target = source - die
                if target > OFF:
                    blockers = theirs[_OPPOSITE_SUM - target]
                    if blockers < _POINT_MADE:
                        moves.append(_checker_move(source, die, blockers == 1))
                elif highest <= _LAST_HOME_POINT and (
                    target == OFF or source == highest
                ):
                    # Every checker is home: off with the exact die, or with a higher
                    # one from the highest point.
                    moves.append(_checker_move(source, die, False))
        return moves

    def _legal_ends(self, dice: Dice) -> list[_Key]:
        """Return the ends that follow the dice rules, in the order first reached.

        A legal end uses the most dice any end uses; when that is one die of a
        non-double, it must be the higher die, if any end uses it.
        """
        most = max(used for used, _ in self._ends.values())
        legal = [key for key, (used, _) in self._ends.items() if used == most]
        if not dice.is_double and most == 1:
            higher = max(dice.first, dice.second)
            with_higher = [key for key in legal if self._ends[key][1][0].die == higher]
            legal = with_higher or legal
        return legal

    def _kept(self, legal: list[_Key]) -> dict[_Key, bool]:
        """Tell, for every node of the search, whether it can reach a legal end.

        The legal ends are kept, the other ends are not, and a node is kept when one
        of its edges leads to a kept node. In practice only ends are ever dropped
        (spec BG-10, Q003): a node with moves always reaches a legal end. The search
        still prunes backwards from every node, as ADR-003 states it.
        """
        kept = dict.fromkeys(self._ends, False) | dict.fromkeys(legal, True)
        for key, edges in self._inner.items():  # children come before parents
            kept[key] = any(kept[child] for _, child in edges)
        return kept

    def _numbered(
        self, root: _Key, legal: list[_Key], kept: dict[_Key, bool]
    ) -> PlayGraph:
        """Return what is kept as a :class:`PlayGraph`, its nodes and plays numbered."""
        # One leaf per final position, in the order the search first reached them:
        # the order of their canonical plays, greatest first.
        leaf_of: dict[_Position, int] = {}
        plays: list[Play] = []
        for key in legal:
            if key[0] not in leaf_of:
                leaf_of[key[0]] = len(plays)
                plays.append(Play(self._ends[key][1]))
        # The other nodes, breadth first from the root along the kept edges.
        order = [root] if root in self._inner else []
        number = {key: index for index, key in enumerate(order)}
        for key in order:  # the loop also visits the nodes it appends
            for _, child in self._inner[key]:
                if kept[child] and child in self._inner and child not in number:
                    number[child] = len(order)
                    order.append(child)
        first_leaf = len(order)

        def target(child: _Key) -> NodeId:
            if child in number:
                return NodeId(number[child])
            return NodeId(first_leaf + leaf_of[child[0]])

        nodes = [
            GraphNode(
                id=NodeId(index),
                dice_left=key[1],
                edges=tuple(
                    GraphEdge(move=move, target=target(child))
                    for move, child in self._inner[key]
                    if kept[child]
                ),
            )
            for index, key in enumerate(order)
        ]
        nodes.extend(
            GraphNode(id=NodeId(first_leaf + index), play_id=PlayId(index))
            for index in range(len(plays))
        )
        return PlayGraph(nodes=tuple(nodes), plays=tuple(plays))
