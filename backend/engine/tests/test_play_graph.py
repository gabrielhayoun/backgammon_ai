"""The legal-move graph: its structure, its helpers, and the graphs it builds.

The graphs below were worked out by hand before the builder existed: for each
position, every legal move of the dice left, from every node, merged when two orders
reach the same position with the same dice left, then pruned to the ways that follow
the dice rules. The ids follow the rule of the spec (BG-10, Q005): the nodes that are
not leaves breadth first, by the number of moves made and then by the greatest
sequence that reaches them, then the leaves in play order.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import permutations

import pytest
from builders import move, notation, position
from goldens import Golden, final_position, load_golden_file
from hypothesis import event, given
from hypothesis import strategies as st
from strategies import (
    dice_rolls,
    double_rolls,
    one_die_positions,
    relocate,
    with_rolls,
)

from backgammon_engine.board import Board, flip, starting_board
from backgammon_engine.dice import Dice, DieFace
from backgammon_engine.errors import (
    IllegalMoveError,
    InvalidGraphError,
    UnknownPlayError,
)
from backgammon_engine.movegen import (
    apply_play,
    legal_moves,
    legal_plays,
    reference_plays,
)
from backgammon_engine.movegen.graph import (
    GraphEdge,
    GraphNode,
    NodeId,
    PlayGraph,
    PlayId,
    play_graph,
)
from backgammon_engine.play import CheckerMove, Play
from backgammon_engine.points import BAR, OFF
from backgammon_engine.side import Side


def edge(
    from_point: int, to_point: int, die: DieFace, *, to: int, hit: bool = False
) -> GraphEdge:
    """Build an edge from plain numbers: the move, then the node it leads to."""
    return GraphEdge(move=move(from_point, to_point, die, hit=hit), target=NodeId(to))


def inner(node_id: int, dice: tuple[DieFace, ...], *edges: GraphEdge) -> GraphNode:
    """Build a node that is not a leaf."""
    return GraphNode(id=NodeId(node_id), dice_left=dice, edges=edges)


def leaf(node_id: int, play_id: int) -> GraphNode:
    """Build a leaf."""
    return GraphNode(id=NodeId(node_id), play_id=PlayId(play_id))


def play(*moves: CheckerMove) -> Play:
    """Build a play from its moves."""
    return Play(moves)


# White: one checker on the 13 and one on the 9, the others on the ace point; Black
# holds White's 2 and 4 points. With 6-5, 13/7 is a legal 6, but no 5 can follow it
# (7/2 and 9/4 are closed), so it is not an edge: 13/8 and 9/3, in either order, is
# the only play.
DEAD_END = position({13: 1, 9: 1, 1: 13}, {2: 2, 4: 2})
DEAD_END_GRAPH = PlayGraph(
    nodes=(
        inner(0, (6, 5), edge(13, 8, 5, to=1), edge(9, 3, 6, to=2)),
        inner(1, (6,), edge(9, 3, 6, to=3)),
        inner(2, (5,), edge(13, 8, 5, to=3)),
        leaf(3, 0),
    ),
    plays=(play(move(13, 8, 5), move(9, 3, 6)),),
)

# White: one checker on the bar, the others on the ace point; a Black blot on
# White's 22-point. With 3-2, White enters on the 22, hitting, or on the 23, and
# either way goes on to the 20: two plays, since only one of them hits.
BAR_HIT = position({BAR: 1, 1: 14}, {22: 1})
BAR_HIT_GRAPH = PlayGraph(
    nodes=(
        inner(0, (3, 2), edge(BAR, 22, 3, to=1, hit=True), edge(BAR, 23, 2, to=2)),
        inner(1, (2,), edge(22, 20, 2, to=3)),
        inner(2, (3,), edge(23, 20, 3, to=4)),
        leaf(3, 0),
        leaf(4, 1),
    ),
    plays=(
        play(move(BAR, 22, 3, hit=True), move(22, 20, 2)),
        play(move(BAR, 23, 2), move(23, 20, 3)),
    ),
)

# White: one checker on the 13 and one on the 12, the others on the ace point, and
# nothing in the way. With 2-2 the four moves are shared out between the two
# checkers: a moves for the one from the 13 and b for the one from the 12 is one
# node, since the two checkers always stand on points of different parity. Level k
# has k + 1 nodes, each with two edges, and the five leaves come in the order of
# their canonical plays: (a, b) = (2, 2), (3, 1), (1, 3), (4, 0), (0, 4).
TWO_CHECKERS = position({13: 1, 12: 1, 1: 13})
TWO_CHECKERS_GRAPH = PlayGraph(
    nodes=(
        inner(0, (2, 2, 2, 2), edge(13, 11, 2, to=1), edge(12, 10, 2, to=2)),
        inner(1, (2, 2, 2), edge(12, 10, 2, to=3), edge(11, 9, 2, to=4)),
        inner(2, (2, 2, 2), edge(13, 11, 2, to=3), edge(10, 8, 2, to=5)),
        inner(3, (2, 2), edge(11, 9, 2, to=6), edge(10, 8, 2, to=7)),
        inner(4, (2, 2), edge(12, 10, 2, to=6), edge(9, 7, 2, to=8)),
        inner(5, (2, 2), edge(13, 11, 2, to=7), edge(8, 6, 2, to=9)),
        inner(6, (2,), edge(10, 8, 2, to=10), edge(9, 7, 2, to=11)),
        inner(7, (2,), edge(11, 9, 2, to=10), edge(8, 6, 2, to=12)),
        inner(8, (2,), edge(12, 10, 2, to=11), edge(7, 5, 2, to=13)),
        inner(9, (2,), edge(13, 11, 2, to=12), edge(6, 4, 2, to=14)),
        leaf(10, 0),
        leaf(11, 1),
        leaf(12, 2),
        leaf(13, 3),
        leaf(14, 4),
    ),
    plays=(
        play(move(13, 11, 2), move(12, 10, 2), move(11, 9, 2), move(10, 8, 2)),
        play(move(13, 11, 2), move(12, 10, 2), move(11, 9, 2), move(9, 7, 2)),
        play(move(13, 11, 2), move(12, 10, 2), move(10, 8, 2), move(8, 6, 2)),
        play(move(13, 11, 2), move(11, 9, 2), move(9, 7, 2), move(7, 5, 2)),
        play(move(12, 10, 2), move(10, 8, 2), move(8, 6, 2), move(6, 4, 2)),
    ),
)

# White: checkers on the 6 and the 3, the others off; Black holds White's 2-point.
# With 6-1, 6/off with the 6 leaves the 1 unplayable (3/2 is closed), while 6/5 and
# then 5/off with the 6 uses both dice and ends in the same position: only the
# second way is a path.
FEWER_DICE = position({6: 1, 3: 1}, {2: 2})
FEWER_DICE_GRAPH = PlayGraph(
    nodes=(
        inner(0, (6, 1), edge(6, 5, 1, to=1)),
        inner(1, (6,), edge(5, 0, 6, to=2)),
        leaf(2, 0),
    ),
    plays=(play(move(6, 5, 1), move(5, 0, 6)),),
)

# White: one checker on the 2 and two on the 1, the others off. With 6-5, 2/off with
# the 6 or with the 5 reaches the same position with a different die left: two
# nodes, which meet again in the only leaf.
OTHER_DICE = position({2: 1, 1: 2})
OTHER_DICE_GRAPH = PlayGraph(
    nodes=(
        inner(0, (6, 5), edge(2, 0, 6, to=1), edge(2, 0, 5, to=2)),
        inner(1, (5,), edge(1, 0, 5, to=3)),
        inner(2, (6,), edge(1, 0, 6, to=3)),
        leaf(3, 0),
    ),
    plays=(play(move(2, 0, 6), move(1, 0, 5)),),
)

# White's last checker, on the 5, bears off with the 6 alone, or with 5/4 and then
# the 6: one leaf, reached after one move and after two.
LAST_CHECKER = position({5: 1})
LAST_CHECKER_GRAPH = PlayGraph(
    nodes=(
        inner(0, (6, 1), edge(5, 0, 6, to=2), edge(5, 4, 1, to=1)),
        inner(1, (6,), edge(4, 0, 6, to=2)),
        leaf(2, 0),
    ),
    plays=(play(move(5, 0, 6)),),
)

# A White runner on the 24, the others on the ace point; Black holds White's
# 13-point, so either die can be played, but not both: only the higher die's move
# is an edge.
HIGHER_DIE = position({24: 1, 1: 14}, {13: 2})
HIGHER_DIE_GRAPH = PlayGraph(
    nodes=(inner(0, (6, 5), edge(24, 18, 6, to=1)), leaf(1, 0)),
    plays=(play(move(24, 18, 6)),),
)

# The same runner, with Black also holding White's 18-point: the 6 cannot be played
# at all, so the 5's move is the only edge.
LOWER_DIE_ONLY = position({24: 1, 1: 14}, {18: 2, 13: 2})
LOWER_DIE_ONLY_GRAPH = PlayGraph(
    nodes=(inner(0, (6, 5), edge(24, 19, 5, to=1)), leaf(1, 0)),
    plays=(play(move(24, 19, 5)),),
)

# White: checkers on the 13 and the 10, the others on the ace point; Black holds
# White's 4-point, so each checker can only reach the 7: three 3s are played and the
# fourth is lost. 13/10 then 10/7 and 10/7 then 13/10 meet in the node with checkers
# on the 10 and the 7.
PARTIAL_DOUBLE = position({13: 1, 10: 1, 1: 13}, {4: 2})
PARTIAL_DOUBLE_GRAPH = PlayGraph(
    nodes=(
        inner(0, (3, 3, 3, 3), edge(13, 10, 3, to=1), edge(10, 7, 3, to=2)),
        inner(1, (3, 3, 3), edge(10, 7, 3, to=3)),
        inner(2, (3, 3, 3), edge(13, 10, 3, to=3)),
        inner(3, (3, 3), edge(10, 7, 3, to=4)),
        leaf(4, 0),
    ),
    plays=(play(move(13, 10, 3), move(10, 7, 3), move(10, 7, 3)),),
)

ROOT_ONLY = PlayGraph(nodes=(leaf(0, 0),), plays=(Play(),))
"""The graph of a roll that allows no move: the root is the leaf of the empty play."""


# ------------------------------------------------------------------ the helpers


def test_the_root_is_node_0_and_the_leaves_are_the_nodes_with_a_play() -> None:
    graph = BAR_HIT_GRAPH

    assert graph.root == graph.nodes[0]
    assert [node.is_leaf for node in graph.nodes] == [False, False, False, True, True]


def test_a_play_id_gives_the_play_of_its_leaf() -> None:
    graph = BAR_HIT_GRAPH

    assert [notation(graph.play(PlayId(index)).moves) for index in (0, 1)] == [
        "bar/22* 22/20",
        "bar/23 23/20",
    ]


@pytest.mark.parametrize("play_id", [-1, 2, 99])
def test_a_play_id_that_names_no_leaf_is_refused(play_id: int) -> None:
    with pytest.raises(UnknownPlayError, match=r"plays are numbered 0 to 1"):
        BAR_HIT_GRAPH.play(PlayId(play_id))


def test_both_orders_of_a_play_reach_its_leaf() -> None:
    graph = DEAD_END_GRAPH
    first, second = move(13, 8, 5), move(9, 3, 6)

    assert graph.follow([first, second]) == graph.follow([second, first])
    assert graph.follow([first, second]).play_id == 0
    assert graph.follow([first]).dice_left == (6,)
    assert graph.follow([]) == graph.root


def test_a_move_that_is_not_an_edge_is_refused_with_the_moves_there_are() -> None:
    with pytest.raises(
        IllegalMoveError, match=r"13/7 is not one of the moves of node 0: 13/8, 9/3"
    ):
        DEAD_END_GRAPH.follow([move(13, 7, 6)])


def test_a_move_after_a_leaf_is_refused() -> None:
    moves = [move(13, 8, 5), move(9, 3, 6), move(3, 1, 2)]

    with pytest.raises(
        IllegalMoveError, match=r"3/1 cannot be played: the play ended at node 3"
    ):
        DEAD_END_GRAPH.follow(moves)


# ------------------------------------------------------------------ the structure


def broken(*nodes: GraphNode, plays: int = 1) -> tuple[tuple[GraphNode, ...], int]:
    """Return nodes and a number of plays that do not form a graph."""
    return nodes, plays


ROOT_EDGE = edge(13, 8, 5, to=1)


@pytest.mark.parametrize(
    ("nodes", "plays", "message"),
    [
        pytest.param((), 0, r"at least one node: its root", id="no node at all"),
        pytest.param(
            *broken(inner(0, (6, 5), ROOT_EDGE), leaf(2, 0)),
            r"node 2 is listed at index 1",
            id="an id that is not the node's index",
        ),
        pytest.param(
            *broken(GraphNode(id=NodeId(0), play_id=PlayId(0), edges=(ROOT_EDGE,))),
            r"leaf 0 has edges or dice left",
            id="a leaf with an edge",
        ),
        pytest.param(
            *broken(GraphNode(id=NodeId(0), play_id=PlayId(0), dice_left=(6,))),
            r"leaf 0 has edges or dice left",
            id="a leaf with dice left",
        ),
        pytest.param(
            *broken(inner(0, (6, 5)), plays=0),
            r"node 0 is not a leaf, so it needs edges and dice left",
            id="a node with neither an edge nor a play",
        ),
        pytest.param(
            *broken(GraphNode(id=NodeId(0), edges=(ROOT_EDGE,)), leaf(1, 0)),
            r"node 0 is not a leaf, so it needs edges and dice left",
            id="a node with an edge but no dice left",
        ),
        pytest.param(
            *broken(
                inner(0, (6, 5), ROOT_EDGE, edge(9, 3, 6, to=2)),
                leaf(1, 1),
                leaf(2, 0),
                plays=2,
            ),
            r"leaf 1 has play id 1, but the leaves come in play order: expected 0",
            id="leaves out of play order",
        ),
        pytest.param(
            *broken(
                inner(0, (6, 5), edge(13, 8, 5, to=2), edge(9, 3, 6, to=1)),
                leaf(1, 0),
                inner(2, (6,), edge(9, 3, 6, to=1)),
            ),
            r"node 2 comes after a leaf: the leaves come last",
            id="a node after a leaf",
        ),
        pytest.param(
            *broken(inner(0, (6, 5), ROOT_EDGE), leaf(1, 0), plays=2),
            r"the number of leaves \(1\) is not the number of plays \(2\)",
            id="fewer leaves than plays",
        ),
        pytest.param(
            *broken(
                inner(0, (6, 5), ROOT_EDGE),
                inner(1, (6,), edge(9, 3, 6, to=1)),
                leaf(2, 0),
            ),
            r"node 1 has an edge to node 1: every edge leads to a later node",
            id="an edge that loops",
        ),
        pytest.param(
            *broken(inner(0, (6, 5), edge(13, 8, 5, to=7)), leaf(1, 0)),
            r"node 0 has an edge to node 7: every edge leads to a later node",
            id="an edge to a node that does not exist",
        ),
        pytest.param(
            *broken(
                inner(0, (6, 5), edge(13, 8, 5, to=2)),
                inner(1, (6,), edge(9, 3, 6, to=2)),
                leaf(2, 0),
            ),
            r"no edge leads to node 1: every node but the root is reached",
            id="a node that no edge reaches",
        ),
        pytest.param(
            *broken(
                inner(0, (6, 5), edge(9, 3, 6, to=1), edge(13, 8, 5, to=1)),
                leaf(1, 0),
            ),
            r"the edges of node 0 are not in decreasing order",
            id="edges in increasing order",
        ),
        pytest.param(
            *broken(inner(0, (6, 5), ROOT_EDGE, ROOT_EDGE), leaf(1, 0)),
            r"the edges of node 0 are not in decreasing order",
            id="the same edge twice",
        ),
    ],
)
def test_a_graph_whose_nodes_edges_and_plays_do_not_fit_is_refused(
    nodes: tuple[GraphNode, ...], plays: int, message: str
) -> None:
    moves = (play(move(13, 8, 5), move(9, 3, 6)), play(move(9, 3, 6), move(3, 1, 2)))

    with pytest.raises(InvalidGraphError, match=message):
        PlayGraph(nodes=nodes, plays=moves[:plays])


# ------------------------------------------------------------------ built graphs


def reached(graph: PlayGraph, *moves: CheckerMove) -> str:
    """Write the play of the leaf that ``moves`` reach from the root."""
    node = graph.follow(moves)
    assert node.play_id is not None, f"{notation(moves)} does not end at a leaf"
    return notation(graph.play(node.play_id).moves)


HAND_DERIVED = [
    pytest.param(DEAD_END, Dice(6, 5), DEAD_END_GRAPH, id="a dead end is no edge"),
    pytest.param(BAR_HIT, Dice(3, 2), BAR_HIT_GRAPH, id="enter first; one route hits"),
    pytest.param(
        TWO_CHECKERS, Dice(2, 2), TWO_CHECKERS_GRAPH, id="a double: four levels"
    ),
    pytest.param(
        FEWER_DICE, Dice(6, 1), FEWER_DICE_GRAPH, id="fewer dice, same position"
    ),
    pytest.param(
        OTHER_DICE, Dice(6, 5), OTHER_DICE_GRAPH, id="same position, other dice"
    ),
    pytest.param(
        LAST_CHECKER, Dice(6, 1), LAST_CHECKER_GRAPH, id="a leaf at two depths"
    ),
    pytest.param(HIGHER_DIE, Dice(6, 5), HIGHER_DIE_GRAPH, id="one die: the higher"),
    pytest.param(
        LOWER_DIE_ONLY, Dice(6, 5), LOWER_DIE_ONLY_GRAPH, id="one die: only the lower"
    ),
    pytest.param(
        PARTIAL_DOUBLE, Dice(3, 3), PARTIAL_DOUBLE_GRAPH, id="a partial double"
    ),
    pytest.param(
        position({BAR: 1, 13: 2}, {19: 2, 21: 2}),
        Dice(6, 4),
        ROOT_ONLY,
        id="no move: a dance",
    ),
    pytest.param(
        position({24: 1, 1: 14}, {18: 2, 23: 2}),
        Dice(6, 1),
        ROOT_ONLY,
        id="no move: a blocked runner",
    ),
    pytest.param(position({}), Dice(6, 5), ROOT_ONLY, id="no move: every checker off"),
]


@pytest.mark.parametrize(("board", "dice", "expected"), HAND_DERIVED)
def test_the_builder_finds_the_hand_derived_graph(
    board: Board, dice: Dice, expected: PlayGraph
) -> None:
    swapped = Dice(dice.second, dice.first)

    assert play_graph(board, Side.WHITE, dice) == expected
    # Neither the order of the dice nor the side, on the mirrored board, matters.
    assert play_graph(board, Side.WHITE, swapped) == expected
    assert play_graph(flip(board), Side.BLACK, dice) == expected
    assert expected.plays == legal_plays(board, Side.WHITE, dice)


def test_adr_003_example_any_order_of_13_7_8_7_and_13_6_through_the_7() -> None:
    graph = play_graph(starting_board(), Side.WHITE, Dice(6, 1))
    made, reversed_made = (
        [move(13, 7, 6), move(8, 7, 1)],
        [move(8, 7, 1), move(13, 7, 6)],
    )

    # Black holds White's 12-point: no 13/12 at the root, so 13/6 goes through the 7.
    assert [notation([edge.move]) for edge in graph.root.edges] == [
        "24/18",
        "24/23",
        "13/7",
        "8/2",
        "8/7",
        "6/5",
    ]
    assert graph.follow(made) == graph.follow(reversed_made)
    assert reached(graph, *made) == "13/7 8/7"
    assert reached(graph, move(13, 7, 6), move(7, 6, 1)) == "13/7 7/6"
    with pytest.raises(IllegalMoveError, match=r"13/12 is not one of the moves"):
        graph.follow([move(13, 12, 1)])
    assert [node.is_leaf for node in graph.nodes] == [False] * 7 + [True] * 10
    assert graph.plays == legal_plays(starting_board(), Side.WHITE, Dice(6, 1))


# ------------------------------------------------------------------ the oracle's graph

type State = tuple[Board, tuple[DieFace, ...]]
"""A partial play, as the oracle's graph sees it: the board reached, the dice left."""


@dataclass(frozen=True, slots=True)
class Oracle:
    """The graph built with the reference rules, and every legal move of every state.

    :param graph: The graph, numbered by the spec's rule.
    :param start: The state before any move.
    :param moves_from: The legal moves of each state that has some, each with the
        state it leads to.
    """

    graph: PlayGraph
    start: State
    moves_from: Mapping[State, Mapping[CheckerMove, State]]

    def playable(self, moves: Sequence[CheckerMove]) -> bool:
        """Tell whether ``moves`` can be played in this order, each one legal there."""
        state = self.start
        for step in moves:
            options = self.moves_from.get(state, {})
            if step not in options:
                return False
            state = options[step]
        return True


def dice_to_play(dice: Dice) -> tuple[DieFace, ...]:
    """Return the dice a roll gives to play, the higher first."""
    higher, lower = max(dice.first, dice.second), min(dice.first, dice.second)
    return (higher,) * 4 if dice.is_double else (higher, lower)


def without(dice: tuple[DieFace, ...], die: DieFace) -> tuple[DieFace, ...]:
    """Return ``dice`` once one copy of ``die`` is played."""
    rest = list(dice)
    rest.remove(die)
    return tuple(rest)


def oracle_graph(board: Board, side: Side, dice: Dice) -> Oracle:
    """Build the graph the slow, obvious way, with the reference generator's rules.

    Every state reachable with the moves of ``legal_moves``, each applied with the
    tests' own ``relocate``; ADR-003's dice rules on the states without moves; the
    states that can reach a legal end; ids by the spec's rule, stated as a sort; and
    the plays of ``reference_plays``, which must be the leaves' final positions and
    their greatest sequences.
    """
    roll = dice_to_play(dice)
    start: State = (board, roll)
    moves_from: dict[State, dict[CheckerMove, State]] = {}
    ends: dict[State, int] = {}
    todo, seen = [start], {start}
    while todo:
        state = todo.pop()
        here, left = state
        options = {
            each: (
                relocate(here, side, each.from_point, each.to_point),
                without(left, die),
            )
            for die in dict.fromkeys(left)
            for each in legal_moves(here, side, die)
        }
        if not options:
            all_off = here.counts(side)[OFF] == here.variant.checkers_per_side
            ends[state] = len(roll) if all_off else len(roll) - len(left)
            continue
        moves_from[state] = options
        for child in options.values():
            if child not in seen:
                seen.add(child)
                todo.append(child)
    # The dice rules: as many dice as possible, then the higher die.
    most = max(ends.values())
    legal = {state for state, used in ends.items() if used == most}
    if not dice.is_double and most == 1:
        legal = {state for state in legal if state[1] == roll[1:]} or legal
    # The states that can reach a legal end, the deepest first.
    kept = set(legal)
    for state in sorted(moves_from, key=lambda state: len(state[1])):
        if any(child in kept for child in moves_from[state].values()):
            kept.add(state)
    # The greatest move sequence that reaches each kept state, the shallowest first.
    greatest: dict[State, tuple[tuple[int, int], ...]] = {start: ()}
    for state in sorted(moves_from, key=lambda state: -len(state[1])):
        for each, child in moves_from[state].items():
            if state in kept and child in kept:
                longer = (*greatest[state], (each.from_point, each.die))
                greatest[child] = max(greatest.get(child, longer), longer)
    # The leaves: the reference plays, which must end where the legal ends are.
    plays = reference_plays(board, side, dice)
    finals = [apply_play(board, side, each) for each in plays]
    assert {state[0] for state in legal} == set(finals)
    for canonical, final in zip(plays, finals, strict=True):
        best = max(greatest[state] for state in legal if state[0] == final)
        assert best == tuple((step.from_point, step.die) for step in canonical.moves)
    # The other nodes: by moves made, then by their greatest sequence, greatest first.
    inside = sorted(
        (state for state in moves_from if state in kept),
        key=lambda state: greatest[state],
        reverse=True,
    )
    inside.sort(key=lambda state: len(roll) - len(state[1]))
    ids = {state: index for index, state in enumerate(inside)}
    ids.update((state, len(inside) + finals.index(state[0])) for state in legal)
    nodes = [
        inner(
            index,
            state[1],
            *sorted(
                (
                    edge_to(each, ids[child])
                    for each, child in moves_from[state].items()
                    if child in kept
                ),
                key=lambda found: (found.move.from_point, found.move.die),
                reverse=True,
            ),
        )
        for index, state in enumerate(inside)
    ]
    nodes += [leaf(len(inside) + index, index) for index in range(len(plays))]
    graph = PlayGraph(nodes=tuple(nodes), plays=plays)
    return Oracle(graph=graph, start=start, moves_from=moves_from)


def edge_to(each: CheckerMove, target: int) -> GraphEdge:
    """Build the edge of a move to the node with id ``target``."""
    return GraphEdge(move=each, target=NodeId(target))


def assert_same_graph(found: PlayGraph, expected: PlayGraph) -> None:
    """Assert that two graphs are equal, naming the first play or node that differs."""
    assert [notation(each.moves) for each in found.plays] == [
        notation(each.moves) for each in expected.plays
    ]
    assert len(found.nodes) == len(expected.nodes), "different numbers of nodes"
    for node, other in zip(found.nodes, expected.nodes, strict=True):
        assert node == other, f"node {other.id} differs"
    assert found == expected


def assert_every_order_reaches_its_leaf(graph: PlayGraph, oracle: Oracle) -> None:
    """Assert that every order of a play's moves that can be played reaches its leaf.

    Whether an order can be played is the oracle's answer, from the reference rules;
    the orders that cannot be played are refused, so the graph has no illegal path.
    """
    for play_id, each in enumerate(graph.plays):
        for order in set(permutations(each.moves)):
            if oracle.playable(order):
                assert graph.follow(order).play_id == play_id, notation(order)
            else:
                with pytest.raises(IllegalMoveError):
                    graph.follow(order)


def reachable(graph: PlayGraph) -> set[int]:
    """Return the ids of the nodes that a path from the root reaches."""
    found, todo = {0}, [graph.root]
    while todo:
        for each in todo.pop().edges:
            if each.target not in found:
                found.add(each.target)
                todo.append(graph.nodes[each.target])
    return found


@pytest.mark.parametrize(("board", "dice", "expected"), HAND_DERIVED)
def test_the_oracle_builds_the_hand_derived_graphs_too(
    board: Board, dice: Dice, expected: PlayGraph
) -> None:
    # The oracle is the yardstick of the property: it must agree with the hand.
    assert_same_graph(oracle_graph(board, Side.WHITE, dice).graph, expected)


# ------------------------------------------------------------------ the property

SCENARIOS = st.one_of(
    with_rolls(dice_rolls), with_rolls(double_rolls), one_die_positions()
)
"""The differential's scenarios (spec BG-9, Q010): nearly half of them doubles."""


@given(SCENARIOS)
def test_the_graph_holds_every_legal_way_to_play_the_roll_and_nothing_else(
    scenario: tuple[Board, Side, Dice],
) -> None:
    # One property draws each example once and checks all of the ticket's properties
    # on it, so they cost little more than one (spec BG-10, Q012).
    board, side, dice = scenario
    graph = play_graph(board, side, dice)
    oracle = oracle_graph(board, side, dice)
    leaves = [node.play_id for node in graph.nodes if node.is_leaf]
    event("a double" if dice.is_double else "not a double")
    event(f"{len(graph.plays)} plays" if len(graph.plays) < 4 else "4 plays or more")

    # The differential: the whole graph, ids included, is the oracle's.
    assert_same_graph(graph, oracle.graph)
    # The leaves are the legal plays, one leaf each, in the order of legal_plays().
    assert graph.plays == legal_plays(board, side, dice)
    assert leaves == list(range(len(graph.plays)))
    # No dead edge: every node is on a path from the root, and every path goes on
    # until it reaches a leaf.
    assert reachable(graph) == set(range(len(graph.nodes)))
    assert all(node.edges for node in graph.nodes if not node.is_leaf)
    # Every legal order of a play's moves is a path to its leaf, and only those.
    assert_every_order_reaches_its_leaf(graph, oracle)
    # The root alone exactly when the only play is the empty play.
    assert (len(graph.nodes) == 1) == (graph.plays == (Play(),))
    # The other side gets the same graph on the mirrored board, ids included.
    assert play_graph(flip(board), side.opponent, dice) == graph


# ------------------------------------------------------------------ the goldens

GOLDENS = load_golden_file().goldens


def golden_id(golden: Golden) -> str:
    """Name a parametrised case after its golden."""
    return golden.id


@pytest.mark.parametrize("golden", GOLDENS, ids=golden_id)
def test_every_golden_graph_holds_the_hand_verified_plays_in_every_order(
    golden: Golden,
) -> None:
    board, side, dice = golden.board, golden.side, golden.dice
    graph = play_graph(board, side, dice)
    oracle = oracle_graph(board, side, dice)
    finals = {apply_play(board, side, each) for each in graph.plays}

    assert_same_graph(graph, oracle.graph)
    assert finals == {final_position(golden, expected) for expected in golden.plays}
    assert_every_order_reaches_its_leaf(graph, oracle)
    # Neither the order of the dice nor the side, on the mirrored board, matters.
    assert play_graph(board, side, Dice(dice.second, dice.first)) == graph
    assert play_graph(flip(board), side.opponent, dice) == graph
