# Legal-Move Graph

After each roll, the server sends the side to move a legal-move graph, and the interface walks it: the legal destinations of a checker are the outgoing edges of the current node, undo goes back one node, a node with a single way on is a forced move, and reaching a leaf enables confirm. The client then submits the leaf's play id. This is how the board offers click, drag, undo and every order of the moves with no rules code of its own (ADR-003, `.knowledge/artifacts/architecture/ADR-003-legal-move-graph.md`). `play_graph(board, side, dice)` in `backgammon_engine.movegen` builds the graph. This page explains what it holds, how it is built and numbered, how it is checked, and the fixtures the frontend tests against.

## What the graph holds

| Name | What it is |
|---|---|
| `PlayGraph` | The graph of one roll: `nodes`, in id order, and `plays`, the legal plays in play-id order |
| `GraphNode` | A partial position and the dice still to play: its `id`, its `dice_left`, its outgoing `edges` and, for a leaf, its `play_id` |
| `GraphEdge` | One checker move (`move`, a `CheckerMove`: from point, to point, die, hit) and the node it leads to (`target`) |
| `NodeId`, `PlayId` | The two kinds of id, each a `NewType` of `int`, so that the frontend can brand them apart |

- **Nodes.** A node stands for a partial position and the dice still to play. Two orders of moves that reach the same position with the same dice left meet in the same node, so the graph is a directed acyclic graph rather than a tree. The same position with different dice left is two nodes: bearing off from the 2-point with the 6 or with the 5 leaves different dice. The position is not stored: it is the start position after the moves of any path to the node.
- **Edges.** An edge is a checker move that is legal in the node it leaves, with one of the node's dice. A node's edges come in decreasing order of starting point, then die: the order of the canonical play (see the [move rules](02-move-rules.md)).
- **Leaves.** A leaf is a legal play: the end of the ways to play the roll that use as many dice as possible, and the higher die when only one die can be played. Ends that reach the same final position are one leaf, so there is one leaf per legal play. A leaf has no edge and no dice left, since a die that cannot be played is lost.
- **Plays.** `plays` is exactly what `legal_plays()` returns: the canonical plays, greatest first. `graph.play(play_id)` returns a leaf's play, which is what the match records.

A roll that allows no move gives a graph with a single node, the root, which is the leaf of play 0, the empty play.

## An example

The golden position `maximum-dice-avoid-the-dead-end`: White has a checker on the 13 and one on the 9, Black holds White's 2 and 4 points, and White rolls 6-5. 13/7 is a legal 6, but after it no 5 can be played (7/2 and 9/4 are closed), so it is not an edge. 13/8 and 9/3, in either order, is the only play:

```mermaid
flowchart LR
    n0(["Node 0: the 6 and the 5 to play"])
    n1["Node 1: the 6 left"]
    n2["Node 2: the 5 left"]
    n3(["Node 3: the leaf of play 0, 13/8 9/3"])
    gone["13/7 leaves no 5 to play: not in the graph"]
    n0 -->|13/8| n1
    n0 -->|9/3| n2
    n1 -->|9/3| n3
    n2 -->|13/8| n3
    n0 -.->|13/7, pruned| gone
```

The two orders meet in node 3. A player who drags the checker from the 13 to the 8 first, or from the 9 to the 3 first, reaches the same leaf and submits the same play id.

## How it is built

`play_graph` works on a scratch copy of the position, two lists of counts changed in place and restored, as the [fast generator](03-fast-move-generation.md) does, and it uses the same scan of legal moves. It then works in four steps:

1. **Every order.** A depth-first search tries every legal move of the dice left, in every order. A node is keyed by its position and its dice left, and a node met again is not searched again, so the search does one step of work per edge. A node without moves is an end of the search: every die is played, or the dice left cannot be.
2. **The dice rules, at the ends.** Once the search is done, the most dice any end uses is known. The legal ends are those that use that many (bearing off the last checker counts as using every die) and, when that is one die of a non-double, those that used the higher die, if any did. Legality belongs to the way the roll was played, not to the position it reaches: 6/off with the 6, which leaves a 1 that cannot be played, is not a path even when 6/5 and then 5/off with the 6 reaches the same position with both dice.
3. **Pruning.** A node is kept if one of its edges leads to a kept node or to a legal end; the other edges are dropped. In practice only ends are ever dropped: a first move after which the other die cannot be played, and the lower die's moves when only the higher one may be played. A double never loses anything: with a double, moving one checker never takes a later move away from another (closed points stay closed, and bearing off only becomes possible for more checkers), so every way to play it that goes on while it can uses the same number of dice. On 44,224 generated positions, no node with moves was ever dropped.
4. **Numbering.** Moves are tried greatest first, so the first path to reach a node is the greatest sequence of moves that reaches it, and the first legal end to reach a position carries its canonical play: the leaves come out in the order of `legal_plays()`. The other nodes are numbered breadth first from the root along the kept edges.

## Ids

- **Play ids** number the plays from 0, greatest first, so play id `k` is the `k`-th play of `legal_plays()`. Bots and language models, which never see the graph, get the plays as a numbered list, and the numbers are the same ids.
- **Node ids** are indexes into `nodes`. The root is node 0. The nodes that are not leaves come first, by the number of moves made to reach them, then by the greatest sequence of moves that reaches them, greatest first; the leaves follow, in play order. Every edge therefore leads to a node with a higher id, and the list of nodes is in topological order.
- **Determinism.** The ids depend only on the position and the roll: the same arguments always give an equal graph, the order of the two dice changes nothing, and the other side gets the same graph on the flipped board, in its own numbering.

`PlayGraph` checks this structure whenever one is built, and raises `InvalidGraphError` naming the faulty node: node `i` has id `i`; a node is a leaf exactly when it has no edge; the leaves come last, in play order, one per play; every edge leads to a later node; every node but the root is reached by an edge; a node's edges are in strictly decreasing order. Any `PlayGraph` therefore has no dead end: every path from the root ends in a leaf.

## Using it

```python
from backgammon_engine import CheckerMove, Dice, Point, Side, play_graph, starting_board

graph = play_graph(starting_board(), Side.WHITE, Dice(6, 1))
graph.root.edges  # the six legal first moves, 24/18 first
eight_seven = CheckerMove(from_point=Point(8), to_point=Point(7), die=1)
thirteen_seven = CheckerMove(from_point=Point(13), to_point=Point(7), die=6)
leaf = graph.follow([eight_seven, thirteen_seven])  # the leaf of 13/7 8/7
graph.play(leaf.play_id)  # the canonical play: 13/7 8/7
```

| Helper | What it does |
|---|---|
| `graph.root` | Node 0: the roll before any move |
| `node.edges`, `node.is_leaf` | The legal moves from a node; whether it is a leaf |
| `graph.follow(moves)` | The node a sequence of moves reaches from the root, in whatever order the moves were entered. A move that is not an edge raises `IllegalMoveError`, listing the node's moves |
| `graph.play(play_id)` | The canonical play of a leaf. An id that names no leaf, such as one sent by a misbehaving client, raises `UnknownPlayError` |

## How it is checked

- **Against a graph built from the reference rules.** The tests build the same graph the slow, obvious way: every state reachable with the reference generator's `legal_moves` and `apply_move`, ADR-003's dice rules on the states without moves, the states that can reach a legal end, and ids by the rule above stated as a sort; its leaves must be the final positions of `reference_plays`. A Hypothesis property compares whole graphs, node by node, at the size of the active profile (100 examples locally, 2,000 in CI and 100,000 at night), and also checks that swapping the dice and mirroring the board change nothing.
- **The ticket's properties, stated directly.** The leaves' plays equal `legal_plays()`; every node is on a path from the root and every path ends in a leaf; every order of a play's moves that can be played reaches that play's leaf, and every other order is refused; the graph is a single node exactly when the only play is the empty play.
- **The golden positions.** All 61 goldens: the same comparison, the hand-verified final positions, and every order of every play.
- **Unit tests.** Twelve small graphs worked out by hand, every node and edge of them (a double played by two checkers, a dead-end move, fewer dice to the same position, one position with two sets of dice left, a leaf at two depths, the higher die, the lower die when the higher cannot move, a partial double, the bar and a hit, and three rolls with no move), and ADR-003's own example: 6-1 from the opening position.

## Fixtures for the frontend

`contracts/fixtures/play-graphs.json` holds the graphs of ten golden positions for the frontend's move-input tests: ADR-003's example, a double, hits, Black's numbering, a pruned move, a single die, a lost die, a forced play in several orders, a leaf at two depths, and a roll with no move. It uses the board fixture format, so the frontend's board parser reads the positions and ignores the graphs; `contracts/README.md` describes the `graph` field. The file is generated, never edited by hand, and a test fails when it differs from what the engine builds. After a change that changes a graph, check the change, then regenerate the file from the repository root:

```bash
uv run python backend/engine/tests/graph_fixtures.py
```

The wire format of the graph belongs to the protocol package, which adopts the fixture's shape unchanged as its `PlayGraphView` (BG-19): a test checks that every graph of the file is a protocol graph and equals what the protocol's mapper writes. The "Wire protocol" chapter (`.knowledge/02-protocol/`) describes it.

## Cost

`make bench` times the graph builder as a third row, `graph`, after checking that its plays equal the reference generator's on every position of the workload (the [fast move generation](03-fast-move-generation.md) page explains the benchmark). On the machine and workload of that page's baseline, a graph takes 137 µs per position and roll on average, about four times the fast generator, and 430 µs for a double. The largest graph of the workload, a 1-1 with 371 plays, has 550 nodes and 1,491 edges, takes 3 ms to build, and is about 170 KB as compact JSON; an average graph has 30 nodes and 56 edges.
