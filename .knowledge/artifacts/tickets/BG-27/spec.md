# Spec: Move-graph input and game room UI

**File:** `.knowledge/artifacts/tickets/BG-27/spec.md`
**Task ID:** BG-27
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-27-move-input-game-room`, uncommitted; Q002,
Q003, Q004 and Q007 are worth the owner's confirmation)

---

## Overview

- **Summary.** Let people play on the board. `MoveGraph` (in `src/domain/move`) walks
  the server's legal-move graph; a `move-input` reducer turns presses, drags, keys and
  typed notation into graph steps; the board gains input (press and Pointer Events
  drag); the game room becomes player cards, a score with a Crawford badge, the board,
  an action bar and a moves tab, hot-seat included.
- **Problem.** BG-26 left a temporary list of whole plays (`LegalPlayList`). Players need
  to move checkers one at a time, in any legal order, with mouse, pen, touch or keyboard,
  undo freely and confirm, without any rules code in TypeScript (ADR-003).

## Success Criteria

- **S001-WALK-THE-GRAPH**: every input method only follows graph edges and submits the
  reached leaf's play id; fast-check properties prove it on the graph fixtures.
- **S002-PLAY-A-TURN**: a turn can be played by clicks, by drags, by keyboard only and by
  typed notation, then undone or confirmed.
- **S003-ROOM**: the room shows player cards, the score with a Crawford badge, an action
  bar that offers only valid actions, and a moves tab; hot-seat works on one device.
- **S004-GATES**: `src/domain` ≥ 95%, `src/features` ≥ 80%; `make check` green.

## Requirements Analysis

**Functional Requirements**
- **F001-MOVE-GRAPH**: `MoveGraph` gives the current node, the moves walked, the movable
  checkers (sources) and their destinations, applies an edge, undoes to the previous node,
  detects the forced continuation and a reached leaf (its play id).
- **F002-ROUTES**: a destination is any point one checker reaches through one or more
  chained edges (each edge starts where the previous one ended, never after bearing
  off); its routes are grouped by the node they end in.
- **F003-FORCED-MOVES**: forced moves play automatically (Q002), at the start of the turn
  and after each player move; they are announced; the confirm stays with the player.
- **F004-INPUT-REDUCER**: states `idle`, `selected`, `dragging`, `choosing` (TY106), pure
  transitions with exhaustive switches (TY400, Y225, TY715), and an `outcome` describing
  what the last action did.
- **F005-CLICK-TO-MOVE**: press a source to select it (its destinations are
  highlighted), press a destination to move; one route group moves at once, several
  open the choice (Q003); pressing the source again, or Escape, deselects.
- **F006-DRAG**: Pointer Events on the overlay's movable buttons (mouse, pen, touch;
  `touch-action: none` on them only); a drag starts after 5 px, the checker follows the
  pointer, the drop resolves like a press; cancel and off-board drops let go.
- **F007-UNDO-CONFIRM**: undo returns to the node before the last player move (with the
  forced moves that followed it); forced moves at the turn start cannot be undone;
  confirm is enabled at a leaf and sends `submit_play` with its play id; nothing is sent
  before confirm.
- **F008-KEYBOARD-BOARD**: the overlay's roving focus (BG-15) plus Enter/Space to press,
  Escape to cancel; focus stays on the pressed button.
- **F009-SHORTCUTS**: R roll, D double, U undo, C confirm, Q resign (opens the levels),
  N the notation field, Escape cancel; ignored with modifiers, on repeat and inside text
  fields; each button carries `aria-keyshortcuts`; a "Keyboard shortcuts" disclosure
  lists them (Q007).
- **F010-ANNOUNCEMENTS**: a polite live region in the action bar says what each input
  did: selection with its destinations, moves, forced moves, undo, a complete play, a
  refused press, the choice to make.
- **F011-TYPED-NOTATION** (Should): a form resolves `13/7 8/7`, `13/7/6`, `bar/22`,
  `6/off`, `13/7(2)` (hits `*` optional) to a path from the current node; an unknown,
  illegal or ambiguous move is refused with a message (Q008).
- **F012-PLAYER-CARDS**: per side: name, side, "you", presence, pip count of the shown
  position, and whose decision it is.
- **F013-SCORE**: score, match length and a "Crawford game" badge.
- **F014-ACTION-BAR**: the decision's prompt; buttons only for the decision's
  `actions`; for a play: dice left, Undo, Confirm, the notation form; busy while a
  command is unanswered.
- **F015-RESIGN-LEVELS**: "Resign…" is a disclosure revealing the three levels.
- **F016-MOVES-TAB**: a tab list with one tab, "Moves" (chat and commentary come in M4
  and M5), listing the events applied since the page loaded or last resynchronised
  (Q009).
- **F017-HOT-SEAT**: one device acts for both sides; the board turns to the side that
  acts (Q004).
- **F018-GRAPH-AT-THE-BOUNDARY**: `toPlayGraph` refuses a graph whose ids, targets or
  leaves are inconsistent (a `WireMappingError` at `graph`), so the room never walks a
  broken graph (TY405).
- **F019-DOCS**: `frontend/README.md` (move input, keyboard shortcuts, hot-seat).

**Non-Functional Requirements**
- **N001-NO-RULES**: the client follows edges only; drawing a move (`positionAfter`)
  moves one checker and sends a hit checker to the bar, as the protocol describes.
- **N002-TYPES**: discriminated unions, read-only data, branded play ids kept through a
  generic `MoveGraph<P>` (`src/domain` cannot import the brands).
- **N003-ACCESSIBILITY**: every control is a native button, input or link with a name;
  highlights and the selection are also named and not shown by colour alone (dashed
  outline for the selection); the focus ring of BG-15 stays.
- **N004-LAYERS**: `app` → `features` → `shared` → `domain`; services stay classes.
- **N005-NO-NEW-PACKAGES**: native widgets only (Q001).

**Dependencies**
- **D001-BG-26**: `GameSession` (decision, `answering`, `act`), the room shell.
- **D002-BG-15**: `Board`, `BoardGeometry`, targets and keyboard navigation.
- **D003-GRAPH-FIXTURES**: `contracts/fixtures/play-graphs.json` (BG-10) and the
  protocol fixtures (BG-19).

**Edge Cases**
- **E001-ROOT-LEAF**: a graph whose root is its leaf (the empty play): confirm at once.
- **E002-WHOLE-PLAY-FORCED**: one leaf from the root, in several orders: played, confirm
  waits, undo disabled.
- **E003-BEAR-OFF-DIE-CHOICE**: `3/off` with the 6 or the 5 end in different nodes: the
  choice names the die.
- **E004-HIT-OR-NOT**: `13/7` through `9*` or `11`: two route groups, a choice.
- **E005-NOT-A-SOURCE**: pressing a point that cannot move announces it and changes
  nothing.
- **E006-DROP-OUTSIDE**: a drop off the board or on a non-destination lets go; a drop on
  the source keeps it selected.
- **E007-REFUSED-SUBMIT**: a refused confirm keeps the walk; the decision, if resent for
  the same turn, finds it intact.
- **E008-NEW-DECISION**: a decision with another turn id starts a fresh input.
- **E009-SHORTCUT-IN-A-FIELD**: keys typed in the notation field are text, not
  shortcuts.
- **E010-POINTER-CANCEL**: `pointercancel` or a lost capture ends the drag as a let-go.
- **E011-BUSY**: while `answering`, the board is read-only and the buttons wait.
- **E012-OPPONENT-TRAY**: the opponent's tray is never a destination.

**Out of Scope**
- Animation, sound, speed (BG-28); end-to-end specs (BG-30); chat and commentary tabs (M4,
  M5); clocks and deadlines' display; spectator mode.

## Technical Approach

- **Domain first** (`src/domain/move`, pure): `MoveGraph<P>`, the reducer, notation,
  `positionAfter`, target ↔ pip conversions. No React, no I/O.
- **Board input** (`src/shared/board`): an optional `input` prop makes the overlay's
  buttons press and drag; without it the board is read-only and unchanged (the
  playground and its baselines do not move).
- **Room** (`src/features/game`): `GameRoom` lays out the parts; `GameTable` owns the
  move input (`useMoveInput`, state per decision), renders the board, the choice and
  the action bar, and wires the shortcuts.
- **Session** (`src/shared/game-session`): an additive `log` of applied events for the
  moves tab.
- No new packages (Q001).

### Related ADRs

- ADR-003 (the client walks the graph, forced moves, undo and confirm, typed notation),
  ADR-007 (input through the overlay's buttons), ADR-008 (theme tokens), ADR-002
  (layers).

### Code Quality Considerations (Coding Standards IDs)

- **Y225-STATE-PATTERN**, **TY106**, **TY400**, **TY715**: the reducer's states.
- **TY107**, **TY103**: `MoveGraph<P>` keeps the branded `PlayId` without importing it.
- **TY300**, **TY302**, **TY303**: immutable walks; `apply` and `undo` return new walks.
- **TY405**: the graph checked at the wire boundary (F018).
- **TY702**, **TY703**, **TY710**, **TY713**, **TY714**: pure renders; words and
  decisions in pure modules; the board owns the pointer, the reducer owns the walk;
  state per decision derived from the turn id; effects only for the document's keys and
  focus.
- **TY720** to **TY725**: native buttons, names and states, roving focus, live region.
- **Avoids:** TZ420 (rules in components), TZ410 (state synced by effects), TZ422
  (clickable SVG), TZ423 (testing internals).

## Detailed Component Design

- **C001-MOVE-GRAPH** (`src/domain/move/move-graph.ts`): immutable walker.
  - **A001-START**: `MoveGraph.start<P>(graph: MoveGraphInput<P>): MoveGraph<P>`; checks
    the graph (**A002-CHECK-GRAPH** `checkMoveGraph(graph)`: ids equal indexes, edge
    targets later nodes, a node is a leaf exactly when it has no edges; `RangeError`).
  - Getters: `node`, `moves`, `depth`, `playId` (`P | null`), `isLeaf`.
  - **A003-SOURCES**: `sources(): readonly number[]`, distinct `from`, highest first.
  - **A004-DESTINATIONS**: `destinations(from): readonly Destination[]` (L001).
  - **A005-APPLY**: `apply(edge)`, `follow(edges)` (`RangeError` for an edge that does
    not leave the current node); **A006-UNDO**: `undo()` (the same walk at the root).
  - **A007-FORCED**: `forcedMoves(): readonly MoveGraphEdge[]` (L002).
  - **L001-DESTINATIONS**: depth-first over chained edges from `from` (stop after `to =
    0`); group by final `to`, then by end node, keeping the first route per end node;
    order destinations highest `to` first.
  - **L002-FORCED**: while the node is not a leaf and has one edge, or one leaf is
    reachable from it (leaf sets computed once, in reverse id order), take its first
    edge.
- **C002-MOVE-INPUT** (`move-input.ts`): **A008-START** `startMoveInput(graph)` (the
  root plus the forced moves); **A009-REDUCE** `moveInput(state, action)`.
  - **L003-TRANSITIONS**: `press` in `idle`: a source → `selected`, else `not-movable`;
    in `selected`: the source → `idle`, a destination → move (one route group) or
    `choosing`, another source → `selected`, else `idle`; `drag-start` on a source →
    `dragging`; `drag-end`: a destination → like a press, the source → `selected`,
    else `idle`; `choose` → move with that route; `cancel`: `choosing` → `selected`,
    others → `idle`; `undo` → back to the last stop, `idle`; `walk` → follow the
    edges. Every move pushes a stop (the depth before it) and then plays the forced
    moves. Presses in `choosing` cancel the choice first.
- **C003-NOTATION** (`move-notation.ts`): **A010-FORMAT** `formatMove`, `formatMoves`,
  `formatRoute` (`13/9*/7`); **A011-RESOLVE** `resolveNotation(walk, text):
  NotationResult` (parse, then each hop through `destinations`).
  `src/shared/match/notation.ts` re-exports the formatters.
- **C004-POSITION** (`move-position.ts`): **A012-POSITION-AFTER** `positionAfter(position,
  side, moves): BoardPosition` (display only; `RangeError` when a move has no checker).
- **C005-TARGETS** (`move-targets.ts`): **A013-PIP-TARGET** `targetOfPip(pip, mover,
  viewer)`, `pipOfTarget(target, mover, viewer): number | null`.
- **C006-BOARD-INPUT** (`src/shared/board`): **A014-BOARD-INPUT** `BoardProps.input?:
  BoardInput` (M003). The overlay calls `onPress` on click (and Enter/Space), runs drags
  on `movable` buttons (5 px threshold, pointer capture, the click after a drag is
  swallowed), draws the lifted checker at the pointer, outlines `selected` with a
  dashed stroke, and names targets `…, selected` / `…, can move`; the hint adds the
  input keys.
- **C007-GAME-ROOM** (`src/features/game`):
  - `GameRoom` (layout, session hooks), `ScoreBoard`, `PlayerCard`, `GameTable` (board,
    choice, action bar, announcements, shortcuts), `ActionBar` (replaces
    `DecisionPanel`), `MoveChoice`, `NotationForm`, `MovesTab`, `ShortcutList`.
  - Hooks: `useMoveInput(turnId, graph)` (state per turn id, Q005), `useShortcuts(handle)`
    (a `keydown` listener on the document).
  - Pure: `room-view.ts` (viewer, hot-seat, shown position), `shortcuts.ts`
    (`shortcutOf(event)`), `move-input-text.ts` (announcements), `game-room-text.ts`.
  - `LegalPlayList` and `DecisionPanel` are removed.
- **C008-SESSION-LOG** (`game-session.ts`): `log: readonly AppliedEvent[]`, appended per
  applied event, emptied by a snapshot.

## Data Model

- **M001-GRAPH-INPUT**: `MoveGraphInput<P> { nodes: readonly MoveGraphNode<P>[] }`,
  `MoveGraphNode<P> { id; diceLeft: readonly DieValue[]; playId: P | null; edges }`,
  `MoveGraphEdge { from; to; die; hit; target }`: the shape `PlayGraph` already has.
- **M002-ROUTES**: `Route { edges: readonly MoveGraphEdge[]; end: number }`,
  `Destination { to: number; routes: readonly Route[] }` (one route per end node).
- **M003-BOARD-INPUT**: `{ side: Side; movable: readonly BoardTarget[]; selected:
  BoardTarget | null; onPress(target); onDragStart(target); onDragEnd(target | null) }`.
- **M004-INPUT-STATE**: `{ walk: MoveGraph<P>; stops: readonly number[]; outcome:
  InputOutcome | null }` and `{ kind: "idle" } | { kind: "selected"; source } | { kind:
  "dragging"; source } | { kind: "choosing"; source; destination: Destination }`.
- **M005-INPUT-ACTION**: `press | drag-start | drag-end` (with `pip: number | null`),
  `choose` (`index`), `cancel`, `undo`, `walk` (`edges`).
- **M006-OUTCOME**: `forced` (moves), `selected` (source, destinations), `deselected`,
  `moved` (moves, forced), `choose` (from, to), `undone` (moves), `not-movable` (pip),
  `not-a-destination` (pip).
- **M007-NOTATION-RESULT**: `{ ok: true; edges } | { ok: false; error: { kind: "syntax" |
  "illegal" | "ambiguous"; text } }`.

## Testing Strategy

**Unit**
- **U001-MOVE-GRAPH**: on the ten graph fixtures: sources, destinations, routes (6-1,
  hit-or-not, bear-off), apply/undo, forced moves (bear-off-doubles, partial double,
  maximum dice, higher die), leaves (bar-dance root leaf), refused graphs.
- **U002-PROPERTIES** (fast-check, random walks over the fixtures): every walk ends at a
  leaf; undo restores the previous node; no source or destination outside the current
  node's chains; every reducer-driven path submits the leaf it reached, and its
  position equals the leaf's canonical play's.
- **U003-REDUCER**: transition table (`it.each`), stops and forced moves, outcomes.
- **U004-NOTATION**, **U005-POSITION**, **U006-TARGETS**, **U007-SHORTCUTS**,
  **U008-TEXT**: tables.
- **U009-BOARD-INPUT**: presses, names, selection outline, drags (pointer events),
  cancel, swallowed click; no change without `input`.
- **U010-GRAPH-BOUNDARY**: `toPlayGraph` refuses broken graphs; `log` in the session.

**Integration** (Testing Library, by role and name)
- **I001-CLICK-TURN**: select, move, move, confirm → `submit_play` with the leaf id.
- **I002-KEYBOARD-TURN**: arrows, Enter, U, C, R; announcements.
- **I003-TYPED-TURN**, **I004-CHOICE**, **I005-FORCED**, **I006-HOT-SEAT**,
  **I007-ROOM-PARTS** (cards, score badge, moves tab, resign levels, only valid
  actions).

**Test Data**
- **T001-GRAPH-FIXTURES**: `src/fixtures/play-graph-fixtures.ts` (raw), parsed in
  `src/test/play-graphs.ts` with the generated schema and `toPlayGraph`; frames that put
  a fixture's position and graph in front of the room (`src/test/protocol-frames.ts`).

## Risk Assessment

- **R001-CLICK-AFTER-DRAG**: browsers click the captured button after a drag; swallowed
  once, reset at the next `pointerdown`.
- **R002-JSDOM-POINTERS**: jsdom lacks layout and pointer capture; a platform shim in
  `src/test/setup.ts` and a fixed board rectangle in the drag tests; real drags in
  the manual run (and BG-30).
- **R003-FORCED-SURPRISE**: auto-played moves are announced and shown before confirm.
- **R004-HOT-SEAT-FLIP**: turning the board on each decision may surprise; documented,
  reversible in one function (`viewerFor`).

## Open Questions

- **Q001-NO-NEW-PACKAGES**: React Aria Components for the menu and tabs? **Decision:**
  no: a native disclosure for the resign levels and a one-tab native tab list are
  enough today (TY720); RAC can come with the M4 tabs. **Impact:** N005.
- **Q002-FORCED-MOVES**: what is forced, and is it confirmed? **Decision:** a node with a
  single edge, or with a single reachable leaf, continues by itself (first edge); the
  player still confirms (ADR-003: "play forced moves by itself, allow undo, and wait for
  a confirm"); forced moves at the turn start cannot be undone, later ones go with the
  move before them. **Alternatives:** whole-play only (fewer auto moves), or
  auto-submitting a forced play (faster, but nothing to review).
- **Q003-MULTI-HOP-AND-CHOICE**: may one press move a checker with several dice?
  **Decision:** yes: destinations include chained edges; when routes to a destination
  end in different nodes (a hit on the way, a bear-off with another die), `choosing`
  lists them (`13/9*/7`, `3/off with the 6`); routes ending in the same node need no
  choice.
- **Q004-HOT-SEAT-ORIENTATION** (PRD OQ-14): **Decision:** the board turns to the side
  that acts: the decision's side, else the side on turn. Each player sees their home at
  the bottom and their own numbering in names and notation. **Alternative:** White fixed
  at the bottom (calmer for one person playing both sides).
- **Q005-INPUT-STATE-PER-DECISION**: **Decision:** `useMoveInput` stores `{ turnId, state
  }` and ignores a stored state of another turn (derive, don't store; no remount of the
  board, whose focus stays).
- **Q006-POINTER-OWNERSHIP**: **Decision:** the board owns the pointer (position,
  threshold, capture) and reports `onDragStart`/`onDragEnd`; the reducer owns the
  selection; the pointer position never enters the reducer.
- **Q007-SHORTCUT-KEYS**: **Decision:** R, D, U, C, Q, N and Escape (F009); no Enter
  shortcut, which belongs to the focused button.
- **Q008-NOTATION**: **Decision:** the mover's numbering; hops separated by `/`; `*`
  optional; `(n)` repeats; each hop resolves through the destinations, so `13/6`
  works when unambiguous and asks for `13/7/6` otherwise.
- **Q009-MOVES-TAB**: **Decision:** the session's `log` (events since load or the last
  snapshot), described as the "Last move" line does; a full history needs a REST
  endpoint (later).
- **Q010-DICE-LEFT**: **Decision:** "To play: 6 and 1" in the action bar; the dice drawn
  stay as rolled (BG-28 may dim used dice).
