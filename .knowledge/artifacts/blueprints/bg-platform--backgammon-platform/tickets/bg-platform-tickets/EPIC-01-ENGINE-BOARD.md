# EPIC-01-ENGINE-BOARD: M1 Engine and Board

**Epic Details:**
Build the complete rules engine (value objects, move generation, the legal-move graph,
codecs and the event-sourced match decider) and, in parallel, the board: geometry, the SVG
drawing with its input overlay, and the six theme presets, all rendered from shared golden
fixtures. Only the platform lane runs in M1; the AI lanes start in M2, once the engine
exists.

- **Scope:** engine lane BG-7 to BG-12; board lane BG-13 to BG-17; nightly and browser CI
  BG-18.
- **Done when:** the engine is at 100% branch coverage; properties run (2,000 examples in
  CI, 100,000 nightly); goldens and benchmark are in place; every fixture renders in all 6
  presets; axe is clean.

| Key | Title | Type | Effort | Branch |
|---|---|---|---|---|
| BG-7 | Engine value objects and invariants | Task | Medium | `ft/BG-7-engine-value-objects` |
| BG-8 | Reference move generator and golden positions | Task | High | `ft/BG-8-movegen-oracle-goldens` |
| BG-9 | Fast move generator with differential tests and benchmark | Task | High | `ft/BG-9-fast-movegen` |
| BG-10 | PlayGraph legal-move graph | Task | High | `ft/BG-10-play-graph` |
| BG-11 | GNUBG Position ID and Match ID codecs | Task | Medium | `ft/BG-11-gnubg-codecs` |
| BG-12 | MatchDecider with cube, match rules and stateful tests | Task | High | `ft/BG-12-match-decider` |
| BG-13 | React rules in the TypeScript standards pack | Task | Low | `doc/BG-13-react-standards` |
| BG-14 | BoardGeometry and shared board fixtures | Task | Medium | `ft/BG-14-board-geometry` |
| BG-15 | SVG board with an HTML input overlay | Task | High | `ft/BG-15-svg-board-overlay` |
| BG-16 | Theme tokens, ThemeV1 schema and six presets | Task | Medium | `ft/BG-16-theme-presets` |
| BG-17 | Dev playground with visual baselines and accessibility scans | Task | Medium | `test/BG-17-playground-visual-baselines` |
| BG-18 | e2e workflow with nightly properties and benchmark | Task | Low | `conf/BG-18-e2e-nightly-workflow` |

- [ ] **BG-7: Engine value objects and invariants**

**Issue Type:** Task

**Summary:** Engine value objects and invariants

**Effort Estimate:** Medium (for reference only)

**Labels:** m1, platform, backend, engine

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-7-engine-value-objects`

**Description:**
Build the immutable vocabulary of the rules engine: sides, dice, checker moves, plays, the
board, the cube, match settings, and game and match state, with their invariants enforced in
code. Move generation, the graph, the decider and the codecs are all written against these
types. The ticket also sets up the Hypothesis profiles the whole engine uses.

**Acceptance Criteria:**
- [ ] `Side`, `Dice`, `CheckerMove`, `Play`, `Board`, `Cube`, `MatchSettings`, `GameState`
  and `MatchState` exist as frozen, slotted dataclasses, with `NewType` for ids
- [ ] `Board` stores GNUBG-style 2×26 counts aligned to each side's pip numbers (25 = bar,
  0 = off); flipping perspective is a swap, and flipping twice gives the same board
- [ ] Building a value that breaks an invariant raises a domain exception from the engine's
  exception hierarchy: negative counts, checkers not conserved for the variant, a point held
  by both sides, dice present while no play is awaited
- [ ] A `Variant(start_layout, checkers_per_side)` registry holds standard backgammon; no
  other variant is registered in v1
- [ ] Pip counts are computed for both sides
- [ ] Hypothesis profiles exist for CI (2,000 examples) and nightly (100,000 examples), plus a
  quick local default, selectable without code changes
- [ ] Properties pass: checker conservation, pip arithmetic, mirror symmetry
- [ ] `uv run pytest backend/engine` reports 100% branch coverage, and the engine still has
  zero runtime dependencies

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/`: `board.py`, `dice.py`, `cube.py`, `play.py`,
  `variants.py` and the exception module
- `backend/engine/tests/` and the shared Hypothesis configuration

**Dependencies:**
- Blocks: BG-8, BG-11, BG-12, BG-18 (uses the nightly profile)
- Is Blocked By: BG-4
- Related To: BG-9 (make/unmake works on these types)

**Testing Requirements:**
- Unit Tests: construction and every invariant violation, parametrised; perspective flip;
  pip counts
- Integration Tests: none
- E2E Tests: none
- Manual Testing: none; properties cover conservation, pip arithmetic and mirror symmetry

**Related Sections from Blueprint:**
- Major Components > Component 1: Game Engine
- Architecture Overview > Architectural Principles 1 and 6
- PRD: FR-101, FR-112

**Implementation Notes:**
- Validation lives with the data (PY127); behaviour lives in services and strategies, not in
  dataclasses (PZ115); updates use `dataclasses.replace` (PY312).
- The engine imports nothing outside the standard library (ADR-002); import-linter enforces
  it.
- Standards: PY301, PY319, PY105, PY107, PY127, PY501, PY507, Y231, Y414, Z108, PZ214.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-7/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-7-engine-value-objects`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the relevant `.knowledge` chapter and docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-8: Reference move generator and golden positions**

**Issue Type:** Task

**Summary:** Reference move generator and golden positions

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, backend, engine, testing

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-8-movegen-oracle-goldens`

**Description:**
Write the slow, obviously correct reference move generator, and the hand-verified golden
positions it is checked against. The oracle is the yardstick for the fast generator (BG-9)
and the PlayGraph (BG-10); the goldens also become the shared fixtures the frontend renders
in M1.

**Acceptance Criteria:**
- [ ] `movegen/` contains a reference generator that returns the legal plays for a board and
  dice, applying: bar entry first; the maximum number of dice; the higher die when only one
  die can be used; four moves for doubles; bear-off by the exact die, or by a higher die
  from the highest occupied point; a hit suspends bearing off
- [ ] Plays that reach the same final position are deduplicated by the GNUBG position key
- [ ] About 60 hand-verified golden positions, each with its expected set of legal plays,
  pass; together they cover every rule above, including rolls with no move and forced moves
- [ ] The goldens are exported as JSON fixtures in `contracts/fixtures/`, in one format that
  pytest and Vitest both read
- [ ] Properties pass: every play uses the maximal number of dice; the higher-die rule; bar
  first
- [ ] Engine branch coverage stays at 100%

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/movegen/`
- `backend/engine/tests/`, `contracts/fixtures/`

**Dependencies:**
- Blocks: BG-9, BG-14
- Is Blocked By: BG-7
- Related To: BG-11 (fixtures carry Position IDs once the codecs exist)

**Testing Requirements:**
- Unit Tests: each rule in isolation, with parametrised cases
- Integration Tests: the golden suite
- E2E Tests: none
- Manual Testing: each golden is verified by hand; an optional cross-check with GNU
  Backgammon needs the owner's OK to install it

**Related Sections from Blueprint:**
- Major Components > Component 1: Game Engine
- Technical Decisions > Decision 3
- Risks and Mitigations > Risk 1
- PRD: FR-101, FR-102, SM-03

**Implementation Notes:**
- Clarity over speed (PY600): the oracle exists to be obviously right.
- The fixture format is fixed in the spec and kept stable; a fixture changes only together
  with the behaviour it pins down (`.claude/rules/contracts.md`).
- Standards: Y404, Y407, Y414, PY600, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-8/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-8-movegen-oracle-goldens`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the rules page lists every rule with a golden)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-9: Fast move generator with differential tests and benchmark**

**Issue Type:** Task

**Summary:** Fast move generator with differential tests and benchmark

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, backend, engine, performance

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-9-fast-movegen`

**Description:**
Implement the production move generator: a depth-first search with make/unmake that serves
`legal_plays()` for the AI and the server. Differential properties prove it equals the
oracle, and a recorded benchmark lets speed be tracked from now on.

**Acceptance Criteria:**
- [ ] `legal_plays()` returns the same set of plays as the oracle for every generated
  position and roll (differential property at the CI profile)
- [ ] The golden suite passes against the fast generator
- [ ] A movegen benchmark over a fixed, seeded set of positions and rolls runs with one
  command, and its baseline result is recorded in the repository
- [ ] Properties pass: maximal dice and the higher-die rule, bar first, and mirror symmetry
  (a position and its mirror have mirrored plays)
- [ ] Engine branch coverage stays at 100%

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/movegen/`
- The benchmark script and its recorded baseline (locations fixed in the spec)

**Dependencies:**
- Blocks: BG-10, BG-12, BG-18 (the nightly run executes the benchmark), BG-20
- Is Blocked By: BG-8
- Related To: BG-7

**Testing Requirements:**
- Unit Tests: make/unmake round trips restore the board; doubles; bear-off edge cases
- Integration Tests: the differential and golden suites
- E2E Tests: none
- Manual Testing: run the benchmark twice and confirm the numbers are stable

**Related Sections from Blueprint:**
- Major Components > Component 1: Game Engine (Scalability Considerations)
- Technical Decisions > Decision 3
- Risks and Mitigations > Risk 2
- PRD: FR-102, SM-03, OQ-04

**Implementation Notes:**
- Profile before optimising (PY601); apply local lookups and early returns in the hot loop
  only where measured (PY607, PY608).
- Scratch state inside the search may be mutable, but nothing mutable escapes (PZ206).
- A Rust/PyO3 generator behind the same interface stays a contingency (Risk 2), not part of
  this ticket. The benchmark baseline feeds the numeric targets still open in PRD OQ-04.
- Standards: PY600, PY601, PY607, PY608, Y414, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-9/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-9-fast-movegen`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; how to run and read the benchmark)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-10: PlayGraph legal-move graph**

**Issue Type:** Task

**Summary:** PlayGraph legal-move graph

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, backend, engine

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-10-play-graph`

**Description:**
Build `play_graph()`, the pruned legal-move graph the server sends after each roll
(ADR-003): nodes are partial positions with the dice left, edges are single checker moves,
and leaves are the legal plays, each with an id. It lets the UI offer click, drag, undo and
every move order without any rules code in TypeScript.

**Acceptance Criteria:**
- [ ] `play_graph()` returns an immutable DAG in which orders that reach the same partial
  position with the same dice left share a node; each edge records the from point, the to
  point, the die used and whether it hits
- [ ] Leaves are the legal final plays, deduplicated by the GNUBG position key, each with an
  id unique within the graph; a roll with no legal move gives a graph whose root is its only
  leaf (an empty play)
- [ ] The graph is pruned backwards: every node and edge can reach a leaf
- [ ] Properties pass: the leaves equal `legal_plays()`; there are no dead edges; every legal
  ordering of a play's checker moves is a path to that play's leaf
- [ ] Each leaf id maps back to a canonical `Play`, which is what the decider records
- [ ] Graphs for the golden positions are exported to `contracts/fixtures/` for the
  frontend's `MoveGraph` tests (M2)
- [ ] Engine branch coverage stays at 100%

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/movegen/` (graph module named in the spec)
- `contracts/fixtures/`

**Dependencies:**
- Blocks: BG-19 (graph DTO), BG-27 (the UI walks the graph)
- Is Blocked By: BG-9
- Related To: BG-12

**Testing Requirements:**
- Unit Tests: the ADR-003 example (6-1 from the opening position: both orders of 13/7 8/7
  meet in one leaf; 13/6 exists only through the 7 point); a double (four levels); a roll
  with no move
- Integration Tests: graphs built for every golden position
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Technical Decisions > Decision 3: Server-Authoritative Legal-Move Graph
- Major Components > Component 1: Game Engine
- PRD: FR-108

**Implementation Notes:**
- Proposed: leaf ids are deterministic (the same position and dice always give the same
  ids), which keeps fixtures stable; confirm in the spec.
- Nodes, edges and plays are frozen value objects (PY301); the frontend later brands the ids
  (TY107).
- Standards: PY301, Y414, Z108.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-10/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-10-play-graph`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the docs page on the move graph)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-11: GNUBG Position ID and Match ID codecs**

**Issue Type:** Task

**Summary:** GNUBG Position ID and Match ID codecs

**Effort Estimate:** Medium (for reference only)

**Labels:** m1, platform, backend, engine

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-11-gnubg-codecs`

**Description:**
Encode and decode GNU Backgammon's Position ID and Match ID, so positions and match states
can be imported, exported, used as compact fixtures and, from M3, stored in a database
column.

**Acceptance Criteria:**
- [ ] Encoding then decoding gives back the same board or match state, and decoding then
  encoding gives back the same string (round-trip properties)
- [ ] Test vectors from the GNU Backgammon documentation decode to the expected positions,
  the starting position included
- [ ] Invalid strings raise a domain exception with a clear, actionable message
- [ ] The golden fixtures carry their Position ID
- [ ] Engine branch coverage stays at 100%

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/codecs.py`

**Dependencies:**
- Blocks: none in M1 and M2 (M3 persistence stores the IDs)
- Is Blocked By: BG-7
- Related To: BG-8 (fixtures), BG-12 (the Match ID covers cube, score and turn)

**Testing Requirements:**
- Unit Tests: documented test vectors; invalid inputs
- Integration Tests: fixture export includes the IDs
- E2E Tests: none
- Manual Testing: none; round trips are properties

**Related Sections from Blueprint:**
- Major Components > Component 1: Game Engine
- PRD: FR-111

**Implementation Notes:**
- Codecs are pure functions (PY302). The Position ID encodes the same GNUBG position key
  that deduplicates leaves, so the key is shared rather than duplicated (Z203).
- Standards: PY302, PY513, Y414, Z203.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-11/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-11-gnubg-codecs`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings with examples, PY405)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-12: MatchDecider with cube, match rules and stateful tests**

**Issue Type:** Task

**Summary:** MatchDecider with cube, match rules and stateful tests

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, backend, engine

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-12-match-decider`

**Description:**
Implement the match as an event-sourced aggregate (ADR-004): a phase enum, a transition
table held as data, and a `MatchDecider` whose pure `decide` turns commands into events and
whose `evolve` folds events into state. It covers the cube, Crawford and post-Crawford
games, Jacoby, resignations and scoring, and is exercised by a stateful Hypothesis test.

**Acceptance Criteria:**
- [ ] Phases `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`, `RESIGN_OFFERED`, `GAME_OVER`
  and `MATCH_OVER`, with a transition table listing the commands each phase accepts and the
  phase that follows
- [ ] `decide(state, command)` returns events or raises a domain error; `evolve(state,
  event)` never validates and never fails
- [ ] Events: `MatchCreated`, `GameStarted`, `OpeningRolled`, `DiceRolled`, `PlayMade`,
  `TurnPassed`, `CubeOffered`, `CubeTaken`, `CubeDropped`, `ResignOffered`,
  `ResignAccepted`, `ResignRejected`, `GameWon`, `MatchWon`, `MatchForfeited`
- [ ] Dice arrive in the command from an injected source; the decider holds no random
  generator and no clock
- [ ] `PlayMade` is accepted only for a legal play of the current roll
- [ ] Cube: offer before rolling, take or drop, ownership, a maximum cube value (default
  decided in the spec, PRD OQ-13); no cube in the Crawford game; the cube returns in
  post-Crawford games; the Jacoby rule applies in money games when enabled
- [ ] Resignations (single, gammon, backgammon) only on one's own turn, accepted or rejected
- [ ] Scoring: cube value times 1, 2 or 3; a dropped double pays the value before the double;
  the match ends at N points
- [ ] A stateful Hypothesis test drives random valid commands, and a property checks that
  folding the events equals the live state
- [ ] The transition table generates the Mermaid state diagram used in the docs
- [ ] Engine branch coverage stays at 100%

**Technical Details:**

**Packages and Paths:**
- `backend/engine/src/backgammon_engine/match/`

**Dependencies:**
- Blocks: BG-19, BG-20, BG-21
- Is Blocked By: BG-7, BG-9
- Related To: BG-10, BG-11

**Testing Requirements:**
- Unit Tests: every phase and command pair of the table, parametrised; Crawford scenarios;
  Jacoby; dropped doubles; each resignation level; gammon and backgammon detection
- Integration Tests: scripted complete matches replayed through the decider
- E2E Tests: none
- Manual Testing: review the generated state diagram

**Related Sections from Blueprint:**
- Technical Decisions > Decision 4: Event-Sourced Match Decider
- Major Components > Component 1: Game Engine
- PRD: FR-103 to FR-107, FR-109

**Implementation Notes:**
- Beavers are deferred; they can come later as new commands, events and table rows.
- Events and states are plain frozen data; the behaviour lives in the decider (PZ115).
- Standards: Y222, Y225, Y228, Y235, Y103, Y414, PY301, PY302, PZ115, PZ201.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-12/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-12-match-decider`
- [ ] Tests written and passing; engine branch coverage stays at 100%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the generated state diagram in the docs)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-13: React rules in the TypeScript standards pack**

**Issue Type:** Task

**Summary:** React rules in the TypeScript standards pack

**Effort Estimate:** Low (for reference only)

**Labels:** m1, platform, frontend, standards, docs

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `doc/BG-13-react-standards`

**Description:**
The TypeScript standards pack has no React rules yet. Add React guidelines and anti-patterns
so that specs, plans and reviews of the board and game UI can cite React rules by ID, as
they already do for Python and TypeScript.

**Acceptance Criteria:**
- [ ] React guidelines and anti-patterns are added under
  `.claude/context/coding-standards/typescript/`, in the pack's XML structure and in a new ID
  range chosen in the spec
- [ ] They cover at least: function components and the rules of hooks; no side effects
  during render and effects only for synchronisation; rules and services kept out of
  components (`WsClient`, `GameSession`, `BoardGeometry` and `MoveGraph` are classes in
  `domain` or `shared`); code the React Compiler can optimise; accessible interactive
  elements (React Aria Components, roles and names); where state lives (component state,
  Zustand vanilla stores, TanStack Query for server state)
- [ ] The catalogs and indexes are regenerated with the context tools, and
  `make validate-context` passes
- [ ] `.claude/rules/frontend.md` refers to the new IDs

**Technical Details:**

**Packages and Paths:**
- `.claude/context/coding-standards/typescript/`, `.claude/rules/frontend.md`

**Dependencies:**
- Blocks: BG-15, BG-16 (the first React components cite these IDs)
- Is Blocked By: BG-1
- Related To: BG-26, BG-27, BG-28

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: `make validate-context`
- E2E Tests: none
- Manual Testing: the regenerated catalog lists the new IDs with one-line descriptions

**Related Sections from Blueprint:**
- Architecture Overview > Architectural Principles 6 and 8
- PRD: FR-508

**Implementation Notes:**
- Use the update-context and coding-standards skills, and keep to the size and hierarchy
  rules in `.claude/context/README.md`.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-13/`
- [ ] Rules written and reviewed in a pull request from `doc/BG-13-react-standards`
- [ ] `make validate-context` passes and `ci-ok` is green
- [ ] Documentation updated (`.claude/rules/frontend.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-14: BoardGeometry and shared board fixtures**

**Issue Type:** Task

**Summary:** BoardGeometry and shared board fixtures

**Effort Estimate:** Medium (for reference only)

**Labels:** m1, platform, frontend

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-14-board-geometry`

**Description:**
Write `BoardGeometry`, the pure TypeScript class that places points, bar, trays, checkers,
dice and cube, measured in checker diameters, with the viewer always at the bottom and the
home side mirrored in the geometry. Load the golden positions from `contracts/fixtures/` as
typed values so the board can be rendered from them.

**Acceptance Criteria:**
- [ ] `BoardGeometry` in `src/domain` computes the layout for any board size, in checker
  diameters
- [ ] The viewer's side is always at the bottom; the home side is mirrored in the geometry,
  never by transforming the drawing
- [ ] Points stay at least 24 px wide at a 390 px viewport
- [ ] Display pip counts are computed in `src/domain` from the position, with no rules logic
- [ ] The golden fixtures are parsed with a schema at the boundary into read-only, branded
  domain types
- [ ] fast-check properties pass: points never overlap, mirrored layouts are symmetric,
  checker stacks stay inside their point
- [ ] `src/domain` coverage is at least 95%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/domain/` (board geometry and fixture types)
- `contracts/fixtures/` (read only)

**Frontend Components (if any):**
- None: this ticket is pure domain code (`BoardGeometry`, the fixture parser)

**Dependencies:**
- Blocks: BG-15
- Is Blocked By: BG-5, BG-8 (exported goldens; geometry work can start against a
  hand-written fixture)
- Related To: BG-13

**Testing Requirements:**
- Unit Tests: geometry at several sizes and both viewer sides
- Integration Tests: every golden fixture parses
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA
- Technical Decisions > Decision 7
- PRD: FR-401

**Implementation Notes:**
- `src/domain` uses neither React nor I/O (ADR-002); services and domain logic are classes.
- Until contract generation lands (BG-25), the fixture schema is written by hand in
  `src/domain`; BG-25 decides whether fixtures join the generated contract.
- Standards: TY100, TY107, TY300, TY302, TY405, TY605, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-14/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-14-board-geometry`
- [ ] Tests written and passing; `src/domain` coverage at least 95%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (TSDoc on public classes; the frontend docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-15: SVG board with an HTML input overlay**

**Issue Type:** Task

**Summary:** SVG board with an HTML input overlay

**Effort Estimate:** High (for reference only)

**Labels:** m1, platform, frontend, accessibility

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-15-svg-board-overlay`

**Description:**
Render the board as SVG (points, bar, bear-off trays, checkers, dice and cube) from any
position, with an HTML overlay of 27 buttons on top for input, focus, roles and testability
(ADR-007). This ticket draws and exposes the board; move input comes in M2 (BG-27).

**Acceptance Criteria:**
- [ ] A board component renders any golden fixture from `BoardGeometry`, and checkers keep
  stable ids
- [ ] An HTML overlay of 27 buttons sits over the drawing; each button has an accessible name
  and role, and keyboard focus follows the board layout
- [ ] Every colour comes from theme tokens (CSS variables); none is hard-coded
- [ ] The board renders at 390 px wide with points at least 24 px wide
- [ ] Component tests query by role and name; the coverage gates of the folders touched are
  met
- [ ] ADR-007 (SVG board with an HTML overlay) is written and accepted

**Technical Details:**

**Packages and Paths:**
- `frontend/src/shared/` (board UI, proposed) on top of `frontend/src/domain/`
- `.knowledge/artifacts/architecture/` (ADR-007)

**Frontend Components (if any):**
- Component Name: `Board`, with checker, dice and cube parts (names fixed in the spec)
- Props: a read-only position view, the viewer's side, optional highlights (used from BG-27)
- State: none; rendering is stateless
- Styling: SVG with CSS-variable theme tokens; Tailwind v4 for the overlay

**Dependencies:**
- Blocks: BG-17, BG-27
- Is Blocked By: BG-13, BG-14
- Related To: BG-16

**Testing Requirements:**
- Unit Tests: Testing Library renders fixtures; overlay buttons found by role and name;
  focus order
- Integration Tests: renders every golden fixture without error
- E2E Tests: visual baselines and axe in BG-17
- Manual Testing: check the playground at phone and desktop sizes

**Related Sections from Blueprint:**
- Technical Decisions > Decision 7: SVG Board with an HTML Overlay
- Major Components > Component 10: Frontend SPA
- PRD: FR-401, FR-412

**Implementation Notes:**
- Use React Aria Components for the overlay where they fit; function components only; no
  default exports.
- Standards: TY201, TY204, TY300, Y102, Z300, plus the React IDs from BG-13.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-15/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-15-svg-board-overlay`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (ADR-007; the frontend docs page)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-16: Theme tokens, ThemeV1 schema and six presets**

**Issue Type:** Task

**Summary:** Theme tokens, ThemeV1 schema and six presets

**Effort Estimate:** Medium (for reference only)

**Labels:** m1, platform, frontend, accessibility

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `ft/BG-16-theme-presets`

**Description:**
Define the theme system (ADR-008): CSS-variable tokens for the UI, board, points, checkers,
dice, cube and background; a versioned `ThemeV1` schema that accepts only hex colours; and
the six presets. The theme editor and preference persistence come in M3.

**Acceptance Criteria:**
- [ ] `ThemeV1` is a versioned Zod schema that accepts hex colours only, and backgrounds of
  kind solid, gradient, pattern or preset image; an invalid theme is rejected with the
  failing field named
- [ ] Tokens map onto CSS variables used by the board (BG-15) and by Tailwind v4
- [ ] Six presets validate against the schema: Classic Tournament, Walnut & Brass, Midnight,
  Nordic Minimal, Colour-blind Safe and High Contrast
- [ ] Switching preset re-themes the board without a reload
- [ ] ADR-008 (theme system) is written and accepted

**Technical Details:**

**Packages and Paths:**
- `frontend/src/domain/` (tokens, schema, presets)
- `frontend/src/app/` or `frontend/src/shared/` (applying the active theme)
- `.knowledge/artifacts/architecture/` (ADR-008)

**Frontend Components (if any):**
- Component Name: theme provider (name fixed in the spec)
- Props: the active `ThemeV1`
- State: the active preset, in memory until preferences persist in M3
- Styling: CSS variables read by SVG and Tailwind v4

**Dependencies:**
- Blocks: BG-17
- Is Blocked By: BG-5, BG-13
- Related To: BG-15

**Testing Requirements:**
- Unit Tests: the schema accepts every preset and rejects non-hex colours (parametrised)
- Integration Tests: the board renders with each preset; generated valid themes round-trip
  through JSON (fast-check)
- E2E Tests: BG-17
- Manual Testing: compare the presets side by side in the playground

**Related Sections from Blueprint:**
- Technical Decisions > Decision 8: Theme System
- Major Components > Component 10: Frontend SPA
- PRD: FR-402, FR-403

**Implementation Notes:**
- Contrast warnings and the colour-blind simulation belong to the M3 editor; here the presets
  only have to pass axe.
- Standards: TY105, TY106, TY300, TY301, TY405.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-16/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-16-theme-presets`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (ADR-008; the frontend docs page lists the tokens)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-17: Dev playground with visual baselines and accessibility scans**

**Issue Type:** Task

**Summary:** Dev playground with visual baselines and accessibility scans

**Effort Estimate:** Medium (for reference only)

**Labels:** m1, platform, frontend, testing, accessibility

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `test/BG-17-playground-visual-baselines`

**Description:**
Add a dev-only `/dev/playground` route that renders every golden fixture in every preset,
and set up Playwright to snapshot it on Chromium, Firefox, WebKit and a mobile profile and
to scan it with axe. This is where `make e2e` arrives.

**Acceptance Criteria:**
- [ ] `/dev/playground` shows every fixture in every preset and is excluded from production
  builds
- [ ] Playwright runs on Chromium, Firefox, WebKit and a mobile device profile
- [ ] Visual baselines for every fixture in all six presets are committed
- [ ] axe reports no violations for any preset
- [ ] `make e2e` runs the browser suite locally
- [ ] `AGENTS.md` says Playwright arrives in M1

**Technical Details:**

**Packages and Paths:**
- `frontend/src/app/` (dev-only route), `frontend/e2e/`, the Playwright configuration
- `Makefile` (`make e2e`), `AGENTS.md`

**Frontend Components (if any):**
- Component Name: playground route (dev only)
- Props: none
- State: the selected fixture and preset, kept in the URL (proposed)
- Styling: theme tokens

**Dependencies:**
- Blocks: BG-18
- Is Blocked By: BG-15, BG-16
- Related To: BG-30 (reuses the Playwright set-up)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: visual snapshots and axe scans for every fixture and preset
- Manual Testing: open the playground in a browser and click through the presets

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA; Component 11: Tooling, CI, Containers and
  Docs
- Risks and Mitigations > Risk 10
- PRD: FR-412, SM-04, UAT-03

**Implementation Notes:**
- Generate baselines in the same Linux image CI uses, to avoid font and rendering
  differences between operating systems.
- `AGENTS.md` currently says Playwright arrives in M2; the M1 visual baselines need it now,
  so this ticket updates that line.
- Standards: Y411, Z301, TY603.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-17/`
- [ ] Specs written first (Y415) and reviewed in a pull request from
  `test/BG-17-playground-visual-baselines`
- [ ] Browser suite passing locally on all four profiles
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (how to run and update baselines; `AGENTS.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-18: e2e workflow with nightly properties and benchmark**

**Issue Type:** Task

**Summary:** e2e workflow with nightly properties and benchmark

**Effort Estimate:** Low (for reference only)

**Labels:** m1, platform, ci, testing

**Parent Epic:** EPIC-01-ENGINE-BOARD (M1 Engine and Board)

**Milestone / Lane:** M1 Engine and board / Platform lane

**Branch:** `conf/BG-18-e2e-nightly-workflow`

**Description:**
Add `.github/workflows/e2e.yml`: the browser suite on pull requests, and a nightly run that
adds the engine's properties at 100,000 examples and the movegen benchmark. The workflow is
approved with the build plan.

**Acceptance Criteria:**
- [ ] On pull requests, the workflow runs the Playwright suite (`make e2e`)
- [ ] A nightly schedule runs the Playwright suite, the engine properties with the nightly
  profile (100,000 examples) and the movegen benchmark, and keeps the benchmark result as a
  run artefact
- [ ] On failure, the Playwright report and traces are uploaded
- [ ] The workflow can also be started by hand, and one complete nightly run is green

**Technical Details:**

**Packages and Paths:**
- `.github/workflows/e2e.yml`

**Dependencies:**
- Blocks: BG-30
- Is Blocked By: BG-7 (Hypothesis profiles), BG-9 (benchmark), BG-17 (browser suite)
- Related To: BG-6 (`ci.yml`)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: the workflow itself runs the suites
- Manual Testing: start the workflow by hand once and check both the pull-request and the
  nightly jobs

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs
- PRD: FR-503, SM-02

**Implementation Notes:**
- Heavy runs stay out of the pull-request path (Z305).
- The workflow change is approved with the build plan; any later change follows the
  approval rule in `AGENTS.md`.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-18/`
- [ ] Workflow reviewed in a pull request from `conf/BG-18-e2e-nightly-workflow`
- [ ] Pull-request run and one nightly run green
- [ ] Documentation updated (README badges, contributing notes on the nightly run)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---
