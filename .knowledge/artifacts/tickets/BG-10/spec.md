# Spec: PlayGraph legal-move graph

**File:** `.knowledge/artifacts/tickets/BG-10/spec.md`
**Task ID:** BG-10
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Add `play_graph(board, side, dice)` to `backgammon_engine.movegen`: the pruned legal-move graph of ADR-003, as an immutable `PlayGraph` value. Its nodes are partial positions with the dice still to play, its edges are single checker moves (from, to, die, hit), and its leaves are the legal plays, each with a play id. The play ids number exactly the plays `legal_plays()` returns, in its order; node ids follow a documented rule, so the same input always gives the same ids. Small helpers give the root, the play of a play id and the node a sequence of moves reaches. Graphs of ten golden positions are exported to `contracts/fixtures/play-graphs.json` for the frontend's `MoveGraph` tests (M2), and a test keeps the file in step with the engine.
- **Problem.** The interface must offer click, drag, undo and every move order without any rules code in TypeScript, and every seat (browsers, bots, LLMs) must name a play the same way (ADR-003). A flat list of plays cannot do it: move generators keep one order per play, so a player who moves 8/7 before 13/7 matches no prefix of `13/7 8/7`. The graph holds every order and every route of every legal play, and nothing else.
- **Goals.**
  - Exactly the legal plays of `legal_plays()`, reachable in every legal order, with no dead edge, proven by properties and by a differential test against a graph built the slow way from the reference generator's rules.
  - Deterministic, documented ids that the server, the fixtures and the tests can rely on.
  - Fast enough for one graph per roll on the server, with its cost recorded by the benchmark.
  - Fixtures the frontend can test against in M2, without fixing the wire format, which belongs to the protocol package (BG-19).
  - A small, measured increase in CI time.

## Success Criteria

- **S001-PLAY-GRAPH**: `play_graph()` returns an immutable directed acyclic graph in which move orders that reach the same partial position with the same dice left share a node, and each edge records the from point, the to point, the die used and whether it hits (AC 1).
- **S002-LEAVES**: the leaves are the legal final plays, one per final position (the deduplication of the GNU Backgammon position key), each with a play id unique within the graph; a roll with no legal move gives a graph whose root is its only leaf, the empty play (AC 2).
- **S003-PRUNED**: every node and every edge lies on a path from the root to a leaf (AC 3).
- **S004-PROPERTIES**: Hypothesis properties pass: the leaves equal `legal_plays()`; there are no dead edges; every legal ordering of a play's checker moves is a path to that play's leaf; and the whole graph equals the one built from the reference generator's rules (AC 4). One Hypothesis test checks them all on each example it draws (Q012).
- **S005-CANONICAL-PLAY**: each play id maps back to the canonical `Play`, the one `legal_plays()` returns and the decider will record (AC 5).
- **S006-FIXTURES**: the graphs of ten golden positions are exported to `contracts/fixtures/play-graphs.json`, documented in `contracts/README.md`, and a test fails when the file and the engine disagree (AC 6).
- **S007-COVERAGE-AND-PURITY**: `make test-backend` keeps the engine at 100% branch coverage; the engine still has no runtime dependency and does no I/O (AC 7).
- **S008-DOCUMENTED**: reST docstrings with runnable examples; a game-domain page explains the graph with a small Mermaid example; the indexes list it; `make docs` passes (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-PLAY-GRAPH**: `play_graph(board, side, dice) -> PlayGraph` takes the arguments of `legal_plays` (BG-8 Q002) and is pure: the same arguments always give an equal graph.
- **F002-NODES**: a node stands for a partial position and the dice still to play. Two move sequences that reach the same position with the same dice left reach the same node; the same position with different dice left is two nodes. A node stores its id, its dice left (the higher first, a double's number repeated), its outgoing edges and, for a leaf, its play id.
- **F003-EDGES**: an edge is a `CheckerMove` (from point, to point, die, hit), legal in the node it leaves with one of that node's dice, and the id of the node the move leads to. A node's edges come greatest first by (from point, die), the order of the canonical play (BG-8 L002).
- **F004-LEAVES**: the leaves are the ends of the legal ways to play the roll: as many dice as possible (bearing off the last checker counts as every die, BG-8 Q005), and the higher die when only one die can be played. Ends with the same final position are one leaf, so there is one leaf per legal play. A leaf has no edge and no dice left: the turn is over, and a die that cannot be played is lost.
- **F005-PRUNING**: a move is an edge only if some legal way to play the roll goes through it. A way that breaks a dice rule is not a path, even when it ends in the position of a legal play.
- **F006-NO-MOVE**: a roll with no legal move, or a side with every checker already off, gives a graph with one node: the root, a leaf whose play is the empty play.
- **F007-PLAY-IDS**: `plays` equals `legal_plays(board, side, dice)`: the canonical plays, greatest first. A leaf's play id is the index of its play in `plays`.
- **F008-NODE-IDS**: node ids are the indexes of `nodes`. The root is node 0. The nodes that are not leaves come first, by the number of moves made to reach them, then by the greatest move sequence that reaches them, greatest first; the leaves follow, in play order. Every edge therefore leads to a node with a higher id. The order of the two dice, and which side moves (on the mirrored board), change nothing.
- **F009-VALUE-OBJECTS**: `PlayGraph`, `GraphNode` and `GraphEdge` are frozen, slotted dataclasses; `NodeId` and `PlayId` are `NewType`s of `int`. Building a `PlayGraph` checks its structure (V001 to V005) and raises `InvalidGraphError`.
- **F010-HELPERS**: `PlayGraph.root`; `PlayGraph.play(play_id)` returns the canonical play, or raises `UnknownPlayError` for an id that names no leaf; `PlayGraph.follow(moves)` returns the node that a sequence of moves reaches from the root, or raises `IllegalMoveError` naming the moves of the node where it stopped; `GraphNode.is_leaf`.
- **F011-ERRORS**: `errors.py` gains `InvalidGraphError(InvalidValueError)` and `UnknownPlayError(EngineError, LookupError)`.
- **F012-PUBLIC-API**: `backgammon_engine.movegen` and `backgammon_engine` re-export `play_graph`, `PlayGraph`, `GraphNode`, `GraphEdge`, `NodeId` and `PlayId`; the package re-exports the two new errors (PY201).
- **F013-FIXTURE-FILE**: `contracts/fixtures/play-graphs.json` holds ten golden positions in board fixture format version 1, each with an optional `graph` field (M005). The file is generated by `backend/engine/tests/graph_fixtures.py`, never edited by hand, and marked `linguist-generated` in `.gitattributes`.
- **F014-FIXTURE-DRIFT-TEST**: a test fails when the committed file differs from what the exporter writes from the current engine, and names the command that regenerates it.
- **F015-CONTRACTS-README**: `contracts/README.md` lists the file, describes the `graph` field, and says how to regenerate it.
- **F016-BENCHMARK-ROW**: `make bench` also times the graph builder: a `graph` row, timed only after its plays have been checked against the reference generator's for every scenario.
- **F017-DOCS-PAGE**: `.knowledge/01-game-domain/04-legal-move-graph.md` explains the graph with a Mermaid example; the chapter index, the master index, the move-rules and fast-generation pages and the repository tour point to it.

**Non-Functional Requirements**

- **N001-PURITY**: the engine imports only the standard library and does no I/O (ADR-002); the exporter, which writes a file, is test code (Z308). `lint-imports` and `deptry` stay green.
- **N002-SPEED**: one graph per roll on the server. Measured with `make bench` (Q013): 137 µs per position and roll on average, about four times `legal_plays` (32 µs), and 430 µs for doubles; the largest graph of the workload takes 3 ms. No timing is asserted in tests.
- **N003-READABILITY**: one module, `movegen/graph.py`, that reads top to bottom: the ids and values, the builder, then the private search.
- **N004-IMMUTABILITY-AND-TYPES**: mypy `--strict` with no `Any` (PY109, PY118); the search's mutable state lives in one private object for one call (PZ206); everything returned is frozen (PY301, PY319); ids are `NewType`s (PY105).
- **N005-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples (PY405, Y413).
- **N006-COVERAGE**: the engine stays at 100% branch coverage (Y416).
- **N007-CI-TIME**: the new tests add less than 10% to the CI backend job (`HYPOTHESIS_PROFILE=ci make test-backend`), measured before and after on the same machine (Q012). Measured back to back: 101.1 s without the new test files, 110.7 s with them (+9.5%); inside a full run, the new tests' own durations add up to 7.3 s.
- **N008-DETERMINISM**: ids depend only on the input, never on hash order or memory addresses; the fixture drift test checks that they are stable across processes and commits.
- **N009-WIRE-SIZE**: the graph must fit one WebSocket frame (ADR-003). The largest graph of the benchmark's workload, a 1-1 with 550 nodes, 1,491 edges and 371 plays, is about 170 KB as compact JSON in the fixture's shape (250 KB in the file's indented style); an average graph has 30 nodes and 56 edges.

**Dependencies**

- **D001-BG-9-FAST-GENERATOR**: `legal_plays`, which the leaves must equal, the `double_rolls` strategy and the benchmark (PR #19, which this branch is stacked on).
- **D002-BG-8-REFERENCE**: `legal_moves`, `apply_move`, `apply_play` and `reference_plays`, the canonical order (L002, Q004), the goldens and their loader, `builders.py` and `strategies.py` (PR #18).
- **D003-BG-7-VALUE-OBJECTS**: `Board`, `Side`, `Dice`, `CheckerMove`, `Play`, the error hierarchy and the Hypothesis profiles (PR #11).
- **D004-NO-NEW-TOOLS**: the standard library only (`collections.abc`, `dataclasses`, `functools`, `typing` in the engine; `json`, `itertools` and `pathlib` in the tests). Nothing is installed.
- **D005-DOWNSTREAM**: BG-19 defines the graph's wire DTO and maps this value to it (it may adopt the fixture's shape, Q010); BG-22 sends the graph in `decision_required`; BG-27 tests `MoveGraph` on the fixtures; BG-12 records the canonical play of a submitted play id; BG-20 and BG-34 number the plays with the same ids.

**Edge Cases**

- **E001-NO-MOVE**: a dance, a blocked position, or a side with every checker off gives the root-only graph.
- **E002-FORCED-PLAY-IN-SEVERAL-ORDERS**: one legal play that can be played in several orders: several paths, one leaf.
- **E003-TRANSPOSITIONS**: both orders of two moves meet in one node; a double's orders share nodes level by level.
- **E004-SAME-POSITION-OTHER-DICE**: the same partial position with different dice left is two nodes, as after 2/off with the 6 or with the 5.
- **E005-LEAF-AT-TWO-DEPTHS**: the last checker borne off with one die or with two: one leaf, reached after one move and after two.
- **E006-DEAD-END-MOVE**: a legal single move after which no legal play continues, such as 13/7 when no 5 can follow, is not an edge.
- **E007-FEWER-DICE-SAME-POSITION**: a way that uses fewer dice but ends in a legal play's position is not a path: 6/off with the 6 when 6/5 5/off uses both dice.
- **E008-HIGHER-DIE**: when only one die can be played, only the higher die's moves are edges, if the higher die can move at all.
- **E009-PARTIAL-DOUBLE**: a double played one, two or three times: the leaf comes after that many moves, with no dice left.
- **E010-BAR**: while a checker is on the bar, only entering moves leave the node; an entry can hit.
- **E011-HITS**: two routes to the same points that hit different blots end in different leaves.
- **E012-SIDE-AND-DICE-ORDER**: Black's graph equals White's on the flipped board, and `Dice(a, b)` and `Dice(b, a)` give the same graph.
- **E013-OTHER-VARIANTS**: the test-only variants with 1 to 15 checkers a side follow the same rules.
- **E014-UNKNOWN-IDS-AND-MOVES**: a play id that names no leaf (negative, or too large), a move that is not an edge, and a move after a leaf are refused with clear messages.
- **E015-MALFORMED-GRAPH**: a `PlayGraph` built by hand that breaks V001 to V005 is refused.

**Out of Scope**

- The wire DTO, `protocol_version` and the generated Zod schemas (BG-19, BG-25); sending the graph (BG-22, BG-24); the frontend's `MoveGraph` and input reducer (BG-27).
- A text notation for plays: BG-8 left it to the protocol (BG-19), and the frontend's notation comes with BG-27 (Q009).
- A serialisation helper in the engine (Q010).
- Sharing the fast generator's private scratch position with the graph's search (Q007): a refactor for after BG-9 merges.
- Any change to the reference or fast generators, the goldens, the strategies or the CI workflows.
- Numeric performance budgets for the graph (PRD OQ-04).

## Technical Approach

- **Strategy.** Test-first (Y415). Before this spec, a scratch prototype of the search was checked against `legal_plays` and `reference_plays` on 6,000 generated examples (with the dice swapped and the board mirrored, and with the id rule of F008 checked) and on the 2,342 positions of the benchmark's workload, then against a graph built the slow way from the reference generator's rules on 3,000 more examples and 715 game positions. The steps: the errors, the values and their checks, the builder, the helpers and the public API, the property and the golden suite, the fixture file, the benchmark row, then the docs.
- **The search.** `play_graph` copies the position into two lists of counts, as the fast generator does, and searches depth first, trying every legal move of the dice left, in every order, making and unmaking each one. A node is keyed by its position and its dice left; a node met again is not searched again, so the search does one step of work per edge of the full graph (L001). Its ends are recorded with the dice they use and the moves that first reached them.
- **The dice rules, then pruning.** Once the search is done, the most dice any end uses is known: the legal ends are those that use that many, and the higher die's ends when only one die can be played (L002). A node is kept if one of its edges leads to a kept node or a legal end (L003). Legality belongs to the end, not to its position, so a way that breaks a rule is pruned even when it reaches a legal play's position (E007).
- **Leaves and ids.** Moves are tried greatest first, so the first path to reach a node is the greatest sequence that reaches it, as in the fast generator (BG-9 Q004): the first legal end to reach a position carries its canonical play, and the leaves are met in the order of `legal_plays()`. The other nodes are numbered breadth first from the root along the kept edges, which gives the order of F008, then the leaves (L004).
- **Checked against an oracle-built graph.** The tests build the same graph the obvious way, from `legal_moves`, `apply_move` and `reference_plays`, and with the id rule of F008 stated as a sort, and compare whole graphs (L006). The prototype's checks found no difference.
- **Technology.** Standard library only. No new dependency or tool.
- **Integration points.**
  - `movegen/graph.py` (new), `movegen/__init__.py`, the package `__init__.py` and `errors.py`.
  - `backend/engine/tests/`: `test_play_graph.py`, `test_graph_fixtures.py` and `graph_fixtures.py` (new); `test_errors.py` and `test_package.py` extended.
  - `contracts/fixtures/play-graphs.json` (new, generated), `contracts/README.md`, `.gitattributes`.
  - `backend/engine/benchmarks/movegen_benchmark.py` (a `graph` row).
  - `.knowledge/01-game-domain/` and `.knowledge/00-getting-started/02-repository-tour.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (a pure engine: no dependency and no I/O; the exporter stays in the tests)
- `ADR-003 - Server-authoritative legal-move graph` (the design this ticket implements: nodes, edges, leaves, pruning, leaf ids, every seat using the same ids)
- `ADR-005 - Real-time protocol` (`decision_required` carries the graph; `submit_play` carries the play id)
- `ADR-006 - Contract code generation` (shared fixtures in `contracts/fixtures/`; `backgammon_protocol` owns the wire shape)
- No new ADR: the decisions below are local to the graph and its fixtures, and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: the values, the builder and its search in one module; the exporter with the tests.
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS (goldens), Y407-TEST-DATA, Y412-TEST-HELPERS, Y413-DOCTEST, Y414-PROPERTY-TESTING, Y415-TDD, Y416-TEST-COVERAGE, Y315-ASSERTION-MESSAGES.
- **Anti-patterns avoided:**
  - Z108-PRIMITIVE-OBSESSION: edges hold a `CheckerMove`, leaves a `PlayId`, nodes are values, not tuples of integers.
  - Z113-SPECULATIVE-GENERALITY and Z202-PREMATURE-ABSTRACTION: no serialisation helper, no text notation, no stored boards in nodes, no graph protocol.
  - Z203-MISSING-ABSTRACTION: the leaf's play is the `Play` value already used by the generators; one exporter writes and checks the fixture.
  - Z305-SLOW-TESTS: one property draws each example once and checks everything on it, and the oracle records its legal moves so that move orders are checked without rebuilding boards (Q012).
  - Z306-TESTING-PRIVATE-METHODS: the tests use only the public API.
  - Z308-TEST-CODE-IN-PRODUCTION: the oracle-built graph, the exporter and the renderer live in the tests folder.
- **Python:**
  - PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS, PY105-NEWTYPE, PY127-DEFINE-CONTRACTS-IN-CODE (the graph checks its structure), PY302-PURE-FUNCTIONS (`play_graph`), PY201-PUBLIC-API, PY400 to PY405.
  - PY507-CUSTOM-EXCEPTIONS, PY512-VALIDATION-EXCEPTIONS, PY513-ERROR-MESSAGES: the two new errors and their messages.
  - PY600-PREMATURE-OPTIMIZATION, PY601-PROFILE-FIRST, PY604-CACHING, PY606-SLOTS: the search keeps the fast generator's measured choices and nothing more.
- **Python anti-patterns avoided:** PZ115-DATACLASS-WITH-BEHAVIOR (the values hold data, checks and lookups; the search is a plain class), PZ200-MUTATING-ARGUMENTS, PZ206-MUTABLE-RETURN-INTERNAL, PZ209-CACHING-MUTABLE.

## Detailed Component Design

- **C001-GRAPH-VALUES**: in `movegen/graph.py`.
  - `NodeId = NewType("NodeId", int)`, `PlayId = NewType("PlayId", int)`.
  - `GraphEdge`, `GraphNode` and `PlayGraph` (M001 to M003).
  - Public interface: **A002-PLAY-LOOKUP**, `PlayGraph.play(play_id: PlayId) -> Play`, raising `UnknownPlayError`; **A003-FOLLOW**, `PlayGraph.follow(moves: Iterable[CheckerMove]) -> GraphNode`, raising `IllegalMoveError`; **A004-ROOT-AND-LEAF**, the `PlayGraph.root` and `GraphNode.is_leaf` properties.
  - Errors: `InvalidGraphError` when the structure is wrong (V001 to V005), with the node and what was expected.
  - **Follows:** PY301, PY105, PY127, PY513. **Avoids:** PZ115 (lookups only; no rules), Z108.

- **C002-GRAPH-BUILDER**: `play_graph()` and the private search, in the same module.
  - Public interface: **A001-PLAY-GRAPH**, `play_graph(board: Board, side: Side, dice: Dice) -> PlayGraph`.
  - Internal data: M004 (`_GraphSearch`), M006 (the shared checker moves).
  - Algorithms: L001 to L005.
  - Errors: none of its own; every input is a validated value object.
  - **Follows:** PY302, PY600, PY606, Y107. **Avoids:** PZ206, PZ200, Z113.

- **C003-ERRORS**: `InvalidGraphError(InvalidValueError)`: "a play graph's nodes, edges and plays do not fit together"; `UnknownPlayError(EngineError, LookupError)`: "a play id names no leaf of the graph". Both join `errors.__all__` and the package exports. **Follows:** PY501, PY507.

- **C004-PUBLIC-API**: `movegen/__init__.py` re-exports the graph's names and introduces the graph in its docstring; `backgammon_engine/__init__.py` re-exports them and the errors in its sorted `__all__`. Module graph, still acyclic (Z101): `movegen.graph` imports `board`, `dice`, `errors`, `play`, `points` and `side`, not the other generators.

- **C005-TEST-SUITES**:
  - `backend/engine/tests/test_play_graph.py` (new): the hand-derived graphs (U001 to U010), the helpers (U011), the structure checks (U012), the oracle-built graph (L006), the property (U015, U016) and the golden suite (I001).
  - `backend/engine/tests/test_errors.py` and `test_package.py`: the new errors and names (U013, U014).

- **C006-FIXTURE-EXPORTER**: `backend/engine/tests/graph_fixtures.py` (new), test code that the tests import as `graph_fixtures`.
  - **A005-FIXTURE-EXPORT**: `uv run python backend/engine/tests/graph_fixtures.py` writes `contracts/fixtures/play-graphs.json`.
  - `EXPORTED`, the golden ids and what each graph shows (T004); `fixture_file()`, the file as plain data (M005); `graph_data(graph)`; `render(value)`, the JSON text (L007); `main()`.
  - `backend/engine/tests/test_graph_fixtures.py` (new): the drift test (F014) and the renderer's round trip.

- **C007-BENCHMARK**: `movegen_benchmark.py` gains `graph_plays()`, which returns the leaves' plays of `play_graph()`, as a third entry of `GENERATORS` (F016); its docstring says so.

- **C008-DOCS**: the new game-domain page (F017), the indexes and pointers, and `contracts/README.md` (F015).

**Algorithms**

- **L001-SEARCH-EVERY-ORDER**: copy the mover's and the opponent's counts into two lists. The dice to play are the higher die then the lower one, or four times a double's number. Visit the start with those dice:
  1. The node's key is the tuple of both sides' counts and the dice left. A key already met returns at once: it was first reached by a greater sequence of moves, and its moves are already recorded.
  2. List the legal moves of the different numbers left, greatest first (L005).
  3. No move (or no dice left): the node is an end. Record the dice it uses (as many as moves were made, or every die when the side has borne off every checker, BG-8 Q005) and the moves made so far.
  4. Otherwise, for each move: make it, visit the dice left (a double spends one copy of its number; a non-double keeps its other die), unmake it, and note the edge to the key reached. Record the node with its edges after its children, so the record lists children before parents.
- **L002-LEGAL-ENDS**: `most` is the most dice an end uses. The legal ends use `most`; if the roll is not a double and `most` is one, only the ends whose move used the higher die, if there are any.
- **L003-PRUNE**: every legal end is kept; walking the nodes children first, a node is kept when one of its edges leads to a kept key. Edges to keys that are not kept are dropped.
- **L004-LEAVES-AND-IDS**:
  1. The leaves: the legal ends in the order the search first reached them; the first end to reach a final position gives the leaf and its canonical play, later ones join that leaf. Play ids number the leaves in that order.
  2. The other nodes: breadth first from the root, following kept edges in their order; a node gets the next id the first time it is reached. The leaves take the ids after them, in play order.
  3. Build the frozen nodes, edges and plays; the `PlayGraph` checks its structure.
- **L005-MOVE-SCAN**: the fast generator's scan (BG-9 L003), kept identical: while a checker is on the bar, only entering moves, the higher die first; otherwise one scan of the points from 24 down, the first occupied point being the highest, each point the higher die first: a move unless the landing point holds two or more opposing checkers (one is hit), or a bear-off once the highest point is in the home board, with the exact die or from the highest point.
- **L006-ORACLE-GRAPH** (tests): from the start, explore every state (a `Board` and the dice left) with the moves of `legal_moves` for each number left, each applied with the tests' own `relocate`; a state without moves is an end. Apply ADR-003's dice rules to the ends, keep the states that reach a legal end, and check that the legal ends' boards are exactly the final boards of `reference_plays`. Number the kept states by sorting them by moves made, then by their greatest incoming sequence, greatest first; sort each state's edges greatest first; give the leaves the ids after them in the order of `reference_plays`, and check that each leaf's greatest sequence is its reference play. Then compare with `play_graph()` node by node. The oracle also keeps every state's legal moves, which say whether an order of moves can be played.
- **L007-FIXTURE-RENDERING** (tests): JSON in the style of the golden file: two-space indents, an array of numbers or booleans always on one line, and an object or array on one line when it fits in 88 columns (`{ "from": 13, "to": 7, "die": 6, "hit": false, "target": 3 }`); a newline at the end.

## Data Model

- **M001-GRAPH-EDGE**: `GraphEdge(move: CheckerMove, target: NodeId)`, frozen, slotted, keyword-only: one checker move, legal in the node it leaves, and the node it leads to.
- **M002-GRAPH-NODE**: `GraphNode(id: NodeId, dice_left: tuple[DieFace, ...] = (), edges: tuple[GraphEdge, ...] = (), play_id: PlayId | None = None)`, frozen, slotted, keyword-only; `is_leaf` is `play_id is not None`. A node that is not a leaf has edges and dice left; a leaf has neither.
- **M003-PLAY-GRAPH**: `PlayGraph(nodes: tuple[GraphNode, ...], plays: tuple[Play, ...])`, frozen, slotted, keyword-only. Built by `play_graph()`; checked when built:
  - **V001-NODES-NUMBERED**: there is at least one node, and node `i` has id `i`.
  - **V002-LEAVES-LAST**: a node is a leaf (it has a play id) exactly when it has no edge; a leaf has no dice left; the leaves come after every other node, the `k`-th with play id `k`, and there is one leaf per play.
  - **V003-EDGES-FORWARD**: every edge leads to an existing node with a higher id, so the graph is acyclic and listed in topological order.
  - **V004-EVERY-NODE-REACHED**: every node other than the root is the target of an edge.
  - **V005-EDGE-ORDER**: a node's edges are in strictly decreasing order of (from point, die): no move appears twice.
  - Together: every path from the root ends in a leaf, and every node and edge is on such a path (S003 holds for any valid value).
- **M004-SEARCH** (private): `_GraphSearch`, a plain class with `__slots__`, alive for one call: `mine` and `theirs` (`list[int]`, the scratch counts), `_path` (the moves made), `_checkers`, `_dice_count`, `_inner` (`dict` from a key to the edges found from it, as `(move, key)` pairs, children recorded first), `_ends` (`dict` from an end's key to the dice it uses and the moves that first reached it, in the order reached).
- **M005-GRAPH-FIXTURE-FILE**: board fixture format version 1 (BG-8 M005) with one more optional fixture field, `graph`:
  - `nodes`: every node, in id order: `id`, `dice_left` (array, higher first; `[]` at a leaf), `play_id` (integer at a leaf, `null` elsewhere), `edges` (array of `{ "from", "to", "die", "hit", "target" }`, in the node's order).
  - `plays`: every play, in id order: `id` and `moves` (array of `{ "from", "to", "die", "hit" }`, in canonical order; `[]` for the empty play).
  - Points use the roller's numbering, as in `checkers`: 25 is the bar and 0 is off. Fixtures keep `id`, `description`, `checkers` and `dice`; they have no `rules`, `plays` or `cube`.
- **M006-SHARED-CHECKER-MOVES** (private): `_checker_move(source, die, hit)`, cached with `functools.cache` as in the fast generator (BG-9 Q006): edges and plays share one frozen move per starting point, die and hit flag.
- **Immutability.** Only the search's lists and dictionaries change, during one call; everything returned or cached is frozen. **Follows:** PY301, PY319. **Avoids:** PZ206, PZ209.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ADR-EXAMPLE**: 6-1 from the opening position: the root's six edges in canonical order (24/18, 24/23, 13/7, 8/2, 8/7, 6/5), no 13/12 edge; 13/7 then 8/7 and 8/7 then 13/7 reach the same leaf, whose play is `13/7 8/7`; 13/6 only as 13/7 then 7/6; 7 inner nodes and 10 leaves (S001, F003, E003).
- **U002-DOUBLE-FOUR-LEVELS**: White's checkers on the 13 and the 12 (the others on the ace point) with 2-2: the whole graph, worked out by hand: 10 inner nodes on four levels (1, 2, 3 and 4 nodes), 5 leaves, 20 edges, every id and every edge (F002, F008, E003).
- **U003-NO-MOVE**: a dance, a blocked checker and every checker off each give one node, a leaf with play id 0, no dice left, and the empty play (F006, E001).
- **U004-DEAD-END-MOVE**: White's checkers on the 13 and the 9, Black holding White's 2 and 4 points, 6-5 (the position of the golden `maximum-dice-avoid-the-dead-end`): edges 13/8 and 9/3 from the root, each followed by the other, into one leaf; no 13/7 edge (F005, E006).
- **U005-FEWER-DICE-SAME-POSITION**: checkers on the 6 and the 3, Black holding White's 2-point, 6-1: the only path is 6/5 then 5/off with the 6; no 6/off edge, though it would end in the same position (F005, E007).
- **U006-SAME-POSITION-OTHER-DICE**: a checker on the 2 and two on the 1, 6-5: 2/off with the 6 and with the 5 lead to two nodes with the same position and different dice left; both continue into one leaf, `2/off(6) 1/off(5)` (F002, E004).
- **U007-LEAF-AT-TWO-DEPTHS**: a last checker on the 5, 6-1: the root's edges 5/off with the 6 (to the leaf) and 5/4 (to a node from which 4/off reaches the same leaf) (F004, E005).
- **U008-HIGHER-DIE**: a runner on the 24 with Black holding White's 13-point, 6-5: one edge, 24/18; no 24/19. With Black also holding White's 18-point, the 6 cannot be played at all, and 24/19 is the only edge (F004, E008).
- **U009-PARTIAL-DOUBLE**: checkers on the 13 and the 10, Black holding White's 4-point, 3-3: five nodes, the leaf after three moves with no dice left (F004, E009).
- **U010-BAR-HITS-AND-BLACK**: White on the bar with a Black blot on White's 22-point, 3-2: the root's edges are the two entries, one of them a hit, and the two plays end in different leaves. Every hand-derived graph of U002 to U010 is also built with the dice swapped and for Black on the flipped board, and must be the same graph (E010, E011, E012).
- **U011-HELPERS**: `root`; `is_leaf`; `play()` for every id, and `UnknownPlayError` for -1 and for the number of plays; `follow()` for every order of the ADR example's plays, and `IllegalMoveError` for a move that is not an edge (the message lists the node's moves) and for a move after a leaf (F010, E014).
- **U012-STRUCTURE-CHECKS**: parametrised hand-built graphs, each breaking one rule of V001 to V005, raise `InvalidGraphError` with a message naming the node (F009, E015).
- **U013-ERRORS**: `InvalidGraphError` is an `InvalidValueError`; `UnknownPlayError` is an `EngineError` and a `LookupError`, not a `ValueError` (F011).
- **U014-PUBLIC-API**: the new names are exported from `backgammon_engine` and `backgammon_engine.movegen`; the new values are frozen and slotted; the doctests run (F012, N005).

**Property Test Scenarios** (Hypothesis, at the active profile, drawing from the differential's scenarios: `positions()` with any roll, with a double, and `one_die_positions()`; one test checks both scenarios on each example, Q012)

- **U015-PROP-ORACLE-GRAPH**: `play_graph()` equals the oracle-built graph (L006), node by node and play by play, and the other side's graph on the flipped board is the same graph (S001, S002, S004, F001 to F008, E012, E013).
- **U016-PROP-PATHS**: stated directly on `play_graph()`: the leaves' plays equal `legal_plays()`, one leaf each; every node is reached from the root and every node that is not a leaf has an edge, so no edge is dead; for every play, every ordering of its moves that can be played (by the oracle's legal moves) is followed by `follow()` to that play's leaf, and an ordering that cannot be played is refused; the graph is root-only exactly when the only play is the empty play (S003, S004, F005, F006, F010).

**Integration Test Scenarios**

- **I001-GOLDENS**: for each of the 61 goldens, `play_graph()` equals the oracle-built graph, its leaves end in exactly the golden's expected positions, every playable ordering of each play is followed to its leaf, and neither the order of the dice nor the side (on the flipped board) changes the graph (S002, S004, E012).
- **I002-FIXTURE-FILE**: `contracts/fixtures/play-graphs.json` is exactly what `graph_fixtures.py` renders from the current engine; the renderer's output parses back to the same data (S006, F013, F014).
- **I003-BACKEND-GATES**: `make test-backend` passes with 100% engine branch coverage; `HYPOTHESIS_PROFILE=ci make test-backend` is timed with and without the new test files (S007, N007).
- **I004-BENCHMARK**: `make bench` runs and prints a `graph` row after the agreement check (F016, N002).
- **I005-DOCS-BUILD**: `make docs` renders the new page and the API page of `movegen.graph` with warnings as errors (S008).
- **I006-FULL-CHECK**: `make check` and `uv run pre-commit run --files <changed files>` pass.

**Test Data Requirements**

- **T001-GOLDENS**: `contracts/fixtures/golden-positions.json` and its loader, unchanged (BG-8).
- **T002-STRATEGIES**: `positions()`, `one_die_positions()`, `with_rolls()`, `dice_rolls` and `double_rolls`, unchanged.
- **T003-BUILDERS**: `position()`, `move()` and `notation()` from `builders.py`, unchanged.
- **T004-FIXTURE-SELECTION**: ten goldens, each with a sentence on what its graph shows: `opening-6-1` (ADR-003's example), `opening-6-6` (a double, four levels), `hit-or-not` (hits on edges), `black-bar-enter-with-a-hit` (Black's numbering, entering first), `maximum-dice-avoid-the-dead-end` (pruning), `higher-die-either-but-not-both` (one die only), `partial-double-three-moves` (a lost die), `bear-off-doubles` (one play in several orders), `last-checker-one-or-two-dice` (a leaf at two depths) and `bar-dance` (the root-only graph).

## Risk Assessment

- **R001-SUBTLE-ORDERING**: the leaves' order and the canonical plays rely on the first path to a node being the greatest, and node ids on breadth-first order matching F008. Impact high (the ids every seat uses), probability low. Mitigation: the oracle-built graph states F008 as a sort and builds plays from `reference_plays`; the differential compares whole graphs at 2,000 examples in CI and 100,000 nightly; U002 pins every id of a double by hand.
- **R002-CI-TIME**: each property costs about 2.6 s at the `ci` profile to draw its examples, and the oracle-built graph is slow on large doubles. Impact medium, probability medium. Mitigation: one property, which draws each example once; the oracle's legal moves decide which move orders can be played; timings recorded with and without the new tests (Q012).
- **R003-FIXTURE-SHAPE-VERSUS-WIRE**: BG-19 may choose a different wire shape for the graph. Impact medium (BG-27's tests read the fixture), probability medium. Mitigation: a shape that mirrors the value and suits JSON, documented in `contracts/README.md`; BG-19 either adopts it or changes the exporter and the format version in the same pull request (Q010, Q011).
- **R004-DUPLICATED-MOVE-SCAN**: the graph's move scan repeats the fast generator's. Impact medium (two copies to keep in step), probability low. Mitigation: kept line for line identical; the differential checks it against the reference generator's `legal_moves`; extracting a shared scratch position is a recorded follow-up (Q007).
- **R005-GRAPH-SIZE**: doubles give the largest graphs, about 1,500 edges at most on the benchmark's workload. Impact low: about 170 KB of compact JSON, still one WebSocket frame. Mitigation: BG-19 may choose a more compact wire shape (the plays' moves, for example, repeat what the edges already say), and BG-24 checks the server's message-size limit against this figure; the benchmark records the time.
- **R006-NIGHTLY-COST**: at 100,000 examples the oracle-built graph runs 100,000 times (38 ms at worst in the prototype). Impact low. Mitigation: the property takes about 3 s per 1,000 examples under coverage (6.1 s for the `ci` profile's 2,000), so about five minutes at 100,000 examples, less without coverage, within BG-18's budget.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-12, BG-19, BG-22, BG-27 and the AI tickets can rely on them.

### Q001-MODULE-AND-NAMES
**Question:** Where does the graph live, and what are its types called?

**Decision:** `movegen/graph.py`, with `play_graph(board, side, dice) -> PlayGraph`, the values `PlayGraph`, `GraphNode` and `GraphEdge`, and the ids `NodeId` and `PlayId`, all re-exported from `backgammon_engine.movegen` and `backgammon_engine`.

**Rationale:** the blueprint and ADR-003 name `play_graph()` and the `PlayGraph`; the graph is a third view of move generation, next to the reference and fast generators. `GraphNode` and `GraphEdge` rather than `Node` and `Edge`, which would be vague at the top of the package. Two id types, because ADR-003 brands play ids and node ids separately (TY107) and they number different things.

**Impact:** BG-19's mappers import these names; the frontend's branded `PlayId` and `NodeId` mirror them.

### Q002-NODES-AND-LEAVES
**Question:** What identifies a node, and what is a leaf?

**Decision:** a node is a partial position and the dice still to play, so the same position with different dice left is two nodes. A leaf is a legal final position: the legal ends of the search that reach one position are one leaf, which has no edge and no dice left.

**Rationale:** ADR-003 defines nodes by the position and the dice left, and leaves by the final position. With the dice rules, two legal ends can only share a position with different dice left when the side has borne off every checker, which can take fewer moves than there are dice; merging them gives one leaf per play without merging anything else. A leaf ends the turn: a die that cannot be played is lost, and saying "no dice left" at every leaf keeps the leaves uniform (the frontend can still show which dice were used from the edges it walked).

**Impact:** `GraphNode.dice_left` is empty exactly at the leaves; E004 and E005 are tested by U006 and U007.

### Q003-LEGALITY-BELONGS-TO-THE-WAY
**Question:** A way that breaks a dice rule can end in the position of a legal play (6/off with the 6 when 6/5 5/off uses both dice). Is it a path?

**Decision:** no. Legality is decided for each end of the search, from the dice it uses, before ends are merged into leaves; a way that breaks a rule leads to a pruned end, whatever its position.

**Rationale:** ADR-003's leaves are "the ends of the paths that use as many dice as possible and respect the higher-die rule", and the rules of backgammon forbid such a way even when it lands where a legal one does. An end's dice used (and, for a single die, which die) follow from its dice left, so the check needs no path. Keeping such an edge would offer the frontend a move the rules forbid.

**Impact:** the frontend reaches that position only through the legal route (6/5, then 5/off): a drag from the 6 to off resolves to that path (BG-27). U005 pins it. In practice pruning only ever drops ends, never a node with moves: for a non-double, a first move that can be followed by the other die always reaches a two-dice end; for a double, moving one checker never takes a later move away from another (closed points stay closed, and bearing off only becomes possible for more checkers), so every way to play it that goes on while it can uses the same number of dice, and nothing is pruned. Checked on 44,224 generated examples: dropped ends appear only for non-doubles, in about a quarter of them. The builder still prunes backwards from every node, as ADR-003 states it, written as a reachability map so that no branch depends on a case that cannot occur.

### Q004-PLAY-IDS
**Question:** How are plays numbered?

**Decision:** `PlayGraph.plays` is exactly `legal_plays(board, side, dice)`, and a leaf's play id is the index of its play: 0 to n - 1, greatest play first.

**Rationale:** ADR-003 asks every seat to use the same ids, and bots and LLMs, which never see the graph, get the plays as a numbered list: numbering them in `legal_plays()` order makes that list's numbers the graph's ids, with no mapping. The canonical order is independent of how a generator searches (BG-8 Q004), so the ids are deterministic.

**Impact:** BG-20 and BG-34 number `legal_plays()` and submit the index; BG-22 checks a submitted id with `PlayGraph.play()`, which returns the canonical play that BG-12 records (AC 5).

### Q005-NODE-IDS
**Question:** How are nodes numbered, so that ids are deterministic?

**Decision:** node ids are the indexes of `nodes`. The root is 0. The nodes that are not leaves come first, by the number of moves made, then by the greatest move sequence that reaches them, greatest first; then the leaves, in play order, so a leaf's node id is the number of other nodes plus its play id. The builder gets this order breadth first, following edges in their order.

**Rationale:** a rule stated on the graph itself, not on the search, is what the server, the fixtures and the tests can rely on; the oracle-built graph checks it as a sort (L006). Leaves last makes every edge point to a higher id, so the node list is a topological order that the frontend can walk backwards (for forced moves, for example). Breadth-first numbering gives the rule because the nodes of one level are first reached in decreasing order of their greatest sequences, as the prototype confirmed on 6,000 examples.

**Impact:** V001 to V003 check the numbering's structure; the fixture drift test checks that ids are stable across processes.

### Q006-EDGES
**Question:** What does an edge hold, and in what order are a node's edges?

**Decision:** `GraphEdge(move, target)`: the `CheckerMove` (from point, to point, die, hit) and the target's node id. A node's edges are in decreasing order of (from point, die), the canonical order.

**Rationale:** `CheckerMove` already holds exactly the fields ADR-003 lists for an edge (Z108, Z203). With the canonical order, the first of several edges with the same from and to points (a bear-off with either die) is the one the canonical play uses, so the frontend has a natural default when two edges move the same checker to the same place.

**Impact:** V005 checks the order; the fixture writes edges in it.

### Q007-SEARCH-DESIGN
**Question:** How is the graph built, and does it share the fast generator's search?

**Decision:** a private `_GraphSearch` in `graph.py`: the fast generator's scratch counts with make and unmake, a depth-first search over every order with a dictionary of nodes keyed by position and dice left, the dice rules applied to the ends afterwards, backward pruning, then numbering (L001 to L004). It keeps its own copy of the fast generator's move scan and shared checker moves, line for line, rather than importing that module's private search.

**Rationale:** the graph needs every order, so the fast generator's canonical-order pruning does not apply; memoising nodes makes the work one step per edge of the full graph. BG-9 (Q002) kept its search private and single-purpose, and its module is still in review (PR #19): changing it here would make the stacked pull requests conflict. The duplicated scan is about thirty lines, and the differential against `legal_moves` checks it. Measured with `make bench` on the benchmark's workload: 137 µs per position and roll, values and structure checks included, against 32 µs for `legal_plays`; about 56 edges per position on average.

**Impact:** a follow-up, once BG-9 is merged, can move the scratch position (counts, make, unmake and the move scan) into a private module shared by both searches.

### Q008-STRUCTURE-CHECKS-AND-ERRORS
**Question:** Does `PlayGraph` check itself, and which errors do the graph and its helpers raise?

**Decision:** building a `PlayGraph` checks V001 to V005 and raises `InvalidGraphError`, a new `InvalidValueError`. `play()` raises `UnknownPlayError`, a new `EngineError` that is also a `LookupError`, for an id that names no leaf. `follow()` raises `IllegalMoveError` for a move that is not an edge of the node reached, listing that node's moves.

**Rationale:** every value of the engine checks its invariants when built (PY127); with these five, any `PlayGraph`, however built, has no dead edge and is in topological order, which the protocol and the frontend rely on. The check is linear in the size of the graph. Play ids come from clients, so a bad id must be a clear domain error, never a negative index into a tuple (PY512, PY513); a lookup error matches `UnknownVariantError`. A move that is not an edge breaks the rules where it is played, which is `IllegalMoveError`'s meaning.

**Impact:** BG-22 maps `UnknownPlayError` to the protocol's error code for a bad play id.

### Q009-HELPERS
**Question:** Which helpers does the graph offer?

**Decision:** `root`, `play(play_id)`, `follow(moves)` and `GraphNode.is_leaf`; a node's outgoing edges are its `edges`. No text notation: a leaf's play is the canonical `Play`.

**Rationale:** the server needs a play id's canonical play; the frontend walks edges, and `follow()` gives Python callers the same walk (the leaf a sequence of moves reaches, in any order). BG-8 left a public text notation to the protocol (BG-19), and the frontend's notation, which typed moves resolve against, comes with BG-27; the fixture writes moves as numbers.

**Impact:** callers that want text write it from the `CheckerMove` fields.

### Q010-NO-SERIALISATION-HELPER
**Question:** Should the engine turn a graph into plain, JSON-ready data?

**Decision:** no. The fixture exporter, in the tests, turns a graph into plain data for the file; the engine only provides the value.

**Rationale:** `backgammon_protocol` is the single source of the wire contract (ADR-006, `.claude/rules/contracts.md`), and BG-19 already plans mappers from engine values to its DTOs: a second conversion in the engine would be speculative (Z113) and could drift from the real one. The fixture's shape mirrors the value with one-to-one, JSON-friendly fields (M005), so BG-19 can adopt it as the DTO shape.

**Impact:** BG-19 either adopts the fixture's shape, or changes the exporter, the fixture and its documented format in the same pull request.

### Q011-FIXTURE-FILE
**Question:** Which graphs are exported, in what format, and how is the file kept honest?

**Decision:** ten goldens (T004) in `contracts/fixtures/play-graphs.json`, in board fixture format version 1 with an optional `graph` field (M005). Each fixture keeps its golden's id, board and dice, and its description says what the graph shows. The file is generated by `uv run python backend/engine/tests/graph_fixtures.py`, never edited by hand, marked `linguist-generated`, and a test compares it with a fresh rendering.

**Rationale:** the board fixture format lets the frontend's existing board parser (BG-14) read the positions and ignore the graph, so `MoveGraph` tests can render the board they walk. Ten graphs cover what the input code must handle (transpositions, a double, hits, Black, the bar, pruning, one die, a lost die, a forced play in several orders, a leaf at two depths, no move) in 33 KB. A generated file stays correct only if a test regenerates it, and comparing the text also catches hand edits.

**Impact:** a change to the engine that changes a graph fails the drift test until the file is regenerated, which shows the change in review; `contracts/README.md` documents the format and the command.

### Q012-PROPERTIES-AND-CI-TIME
**Question:** Which properties, and how much CI time may they cost?

**Decision:** one Hypothesis test, drawing from the differential's scenarios (`positions()` with any roll, with a double, and `one_die_positions()`), checks both scenarios on each example: U015 compares the whole graph with the oracle-built graph and with the other side's graph on the mirrored board; U016 states the ticket's properties directly on `play_graph()`. The oracle keeps every state's legal moves, and those decide which orders of a play's moves can be played. The golden suite runs the same checks, and the dice-order check, on all 61 goldens, and the twelve hand-derived graphs are checked with the dice swapped and for Black.

**Rationale:** drawing 2,000 examples costs about 2.6 s per property at the `ci` profile (BG-9 Q009), and coverage roughly doubles the cost of engine code. Measured: a first version with two properties, the second checking move orders by replaying them with `apply_play`, added 14.6 s (+14%) to the CI backend job; merging them and walking the oracle's legal moves brought the addition to 9.6 s (+9.5%) back to back, of which 7.3 s is the new tests' own time. The oracle-built graph proves routes, merging, pruning and ids exhaustively for each example, and the direct checks keep the acceptance criteria readable. Swapping the dice only reorders the two numbers before the search starts, so that check moved to the deterministic suites; mirroring the board exercises the whole builder, so it stayed in the property. A mutation check confirmed that the single property catches each injected bug (no higher-die rule, no pruning, the last checker not counting as every die, a higher die bearing off from any point, the wrong die kept).

**Impact:** BG-18's nightly run executes the property at 100,000 examples.

### Q013-BENCHMARK-ROW
**Question:** Is the graph builder's cost recorded?

**Decision:** yes: `make bench` times `play_graph()` as a third row, `graph`, after checking that its leaves' plays equal the reference generator's on every scenario. The fast-generation page records the new table. Measured on 2026-12-23, Apple M4 Max, macOS 27.2.1, CPython 3.13.15, `make bench` (20 games, seed 2026, best of 5), on 2,342 positions and rolls (363 doubles) with 45,373 plays; a second run agreed within 2%:

| Generator | all us/pos | doubles us/pos | positions/s | plays/s | speed-up |
|---|---|---|---|---|---|
| reference | 393.7 | 819.3 | 2,540 | 49,203 | 1.0x |
| fast | 32.2 | 88.0 | 31,045 | 601,446 | 12.2x |
| graph | 137.3 | 430.0 | 7,283 | 141,099 | 2.9x |

**Rationale:** ADR-003: "the server builds a graph on every roll, so move generation must be fast; a benchmark is recorded from M1". The benchmark already checks agreement and prints one row per generator; the graph's plays fit its interface with a three-line wrapper.

**Impact:** `make bench` takes about nine seconds instead of seven; BG-18 keeps its nightly output.

### Q014-DOCS-PAGE
**Question:** Where is the graph documented?

**Decision:** a new page, `.knowledge/01-game-domain/04-legal-move-graph.md`: what the graph holds, a small Mermaid example with ids and a pruned move, how it is built, its ids, its helpers, how it is checked, the fixtures and its cost. The move-rules and fast-generation pages, the chapter and master indexes and the repository tour point to it.

**Rationale:** one topic per page (AGENTS.md); ADR-003 records the decision, and the page explains the implementation for engine contributors and for the frontend's authors.

**Impact:** the docs site mirrors the page with no configuration change.
