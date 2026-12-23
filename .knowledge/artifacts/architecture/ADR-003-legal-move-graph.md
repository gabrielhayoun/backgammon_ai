# ADR-003: Server-authoritative legal-move graph

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (no rules in TypeScript), [ADR-004](ADR-004-event-sourced-match-decider.md) (where a play is recorded), [ADR-005](ADR-005-real-time-protocol.md) (how the graph and the answer travel), [ADR-006](ADR-006-contract-codegen.md) (how the graph's shape reaches TypeScript)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

The legal moves of backgammon are easy to state and easy to get wrong:

- a checker on the bar must enter before any other checker moves;
- a play must use as many dice as possible, and when only one die of a non-double can be used, the higher one must be played if it can be;
- doubles give four moves;
- bearing off needs every checker at home: a checker comes off with the exact number, or with a higher number from the highest occupied point, and a checker hit during bear-off suspends it until that checker is home again;
- one checker may use both dice, but only through an open intermediate point.

Every seat must be held to the same rules, and some seats cannot be trusted: external bots and LLMs can submit anything. The server must decide what is legal.

The interface, though, needs legality instantly and in detail. A player moves one checker at a time, by click, drag or keyboard. The board should offer only legal destinations, play forced moves by itself, allow undo, and wait for a confirm. Any legal order of the same moves must work: a player who makes the 7 point with 6-1 may move 8/7 first or 13/7 first.

Three obvious designs fall short:

- **Rules in TypeScript as well.** The subtlest code in the project would exist twice, in two languages, and the copies would drift.
- **A round trip per checker move.** Every drag would wait for the network, and so would every undo.
- **The list of legal final plays, with prefix matching in the client.** Move generators deduplicate plays by their final position, keeping one order per play. If the list holds `13/7 8/7`, a player who moves 8/7 first matches no prefix and is wrongly refused. Keeping every order instead repeats each play many times, grows quickly with doubles, and gives one play several ids.

## Decision

After each roll the server builds a **PlayGraph** and sends it to the acting seat. The client walks it and submits the id of the leaf it reached.

1. **Nodes** are a partial position plus the dice still to play. Two orders that reach the same partial position with the same dice left meet in the same node, so the graph is a DAG, not a tree.
2. **Edges** are single checker moves (from point, to point, die used, whether it hits), each legal in the node it leaves.
3. **Leaves** are the legal final plays: the ends of the paths that use as many dice as possible and respect the higher-die rule. Leaves are deduplicated by the GNU Backgammon position key, so each distinct final position is one play with one id. A roll that allows no move gives a graph whose root is its only leaf, the empty play, and the match then passes the turn without asking (`TurnPassed`, ADR-004).
4. **The graph is pruned backwards.** Once the search is done, every edge and node from which no leaf can be reached is removed. Every path from the root therefore ends in a legal play, and every order and route of a legal play is a path.
5. **The client submits the leaf id**, in `submit_play` with the current `turn_id` (ADR-005). The server checks that the id is a leaf of that turn's graph and records the canonical play. It never accepts checker moves from a client.
6. **Every seat uses the same ids.** Bots and MCP clients, which have no board to click on, receive the same leaves as a numbered list and answer with the same id; inside the engine, `legal_plays()` serves the AI and `play_graph()` serves interfaces.
7. **No rules code in TypeScript.** The frontend's `MoveGraph` class and its input reducer only follow edges. The legal destinations of a checker are the outgoing edges of the current node, undo returns to the previous node, a single remaining path is a forced move, and reaching a leaf enables confirm. Typed notation resolves to a path in the same graph.

The example below is an excerpt of the graph for 6-1 from the opening position. Both orders of 13/7 8/7 reach the same leaf. The play 13/6 exists only through the 7 point: the opponent holds the 12 point, so there is no 13/12 edge.

```mermaid
flowchart LR
    root(["Start: 6 and 1 to play"])
    a["After 13/7: the 1 is left"]
    b["After 8/7: the 6 is left"]
    p1(["Leaf: 13/7 8/7"])
    p2(["Leaf: 13/6"])
    root -->|13/7| a
    root -->|8/7| b
    a -->|8/7| p1
    b -->|13/7| p1
    a -->|7/6| p2
```

## Rationale

- **One implementation of the rules.** Legality is computed only by the Python engine, whose fast generator is checked against a slow reference oracle, Hypothesis properties and golden positions. The graph is checked by the same suite: its leaves equal `legal_plays()`, and it has no dead edges.
- **Instant and honest feedback.** The client knows every legal next step without a round trip, and it cannot offer an illegal one, because illegal moves are not in the graph.
- **Every move order works.** Merging orders into shared nodes is exactly what prefix matching on a deduplicated list cannot do, and the graph stays small: two levels for a non-double, four for a double, with transpositions merged.
- **Simple validation.** Checking a submission is a lookup among the leaves of the current turn, and the same check serves browsers, bots and LLMs.
- **Alternatives considered:** the three designs in the context, each rejected for the reason given there.

## Consequences

### Positive

- The rules have one home and one test suite; the frontend has none to keep in sync.
- Click, drag, keyboard and typed notation all come down to walking the same graph, which fast-check properties can exercise.
- A client cannot describe an illegal play: it can only name a leaf of the current turn, and anything else is refused.

### Negative

- `decision_required` is larger than a list of plays, especially for doubles, though it still fits easily in one WebSocket frame.
- The server builds a graph on every roll, so move generation must be fast; a benchmark is recorded from M1.
- The engine keeps two outputs, the graph for interfaces and the flat list for the AI, and a property test keeps them equal.
- The log records the canonical form of each play, not the order in which the player moved the checkers, so spectators and replays may see the moves in a different order.

### Neutral

- Hot-seat play still goes through the server; there is no offline, client-only mode.
- The graph's wire shape is defined in `backgammon_protocol` and generated for TypeScript like every other message (ADR-006).

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **Y225-STATE-PATTERN**: the client's input reducer (idle, selected, dragging, choosing) changes behaviour with its state while it walks the graph.
- **Y414-PROPERTY-TESTING**: properties check that the leaves equal the legal plays, that there are no dead edges, and that the fast generator equals the oracle.
- **PY301-FROZEN-DATACLASSES**: nodes, edges and plays are immutable value objects.
- **TY106-DISCRIMINATED-UNIONS**: decision kinds and input states are discriminated unions.
- **TY107-BRANDED-TYPES**: play ids and node ids are branded, so they cannot be mixed up with other numbers.
- **TY405-VALIDATE-BOUNDARIES**: the client parses the graph with the generated Zod schema before walking it.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **Z108-PRIMITIVE-OBSESSION**: checker moves and plays are value objects, not tuples of integers or notation strings.
- **TZ103-UNSAFE-TYPE-ASSERTION**: graph data is parsed, never cast into shape with `as`.

## References

- `backend/engine/src/backgammon_engine/movegen/` (from M1) and `.claude/rules/frontend.md`
- [GNU Backgammon](https://www.gnu.org/software/gnubg/), whose position key and Position ID the engine uses
