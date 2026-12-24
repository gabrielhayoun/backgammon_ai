# Implementation Plan: PlayGraph legal-move graph

**File:** `.knowledge/artifacts/tickets/BG-10/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-10/spec.md`
**Task ID:** BG-10
**Created:** 2026-12-23
**Status:** Completed and committed (the commit points were squashed into a single BG-10 commit after review)

---

## Progress Summary

**Status:** Done. All 11 steps and the 5 checkpoints passed; the 5 commit points (X001 to X005) were squashed into a single BG-10 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 11 / 11

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-10-play-graph` is checked out, stacked on `ft/BG-9-fast-movegen` (PR #19), itself stacked on BG-8 (PR #18) and BG-7 (PR #11).
- The baseline is green: `make test-backend` passes (715 tests, 100% engine branch coverage). `HYPOTHESIS_PROFILE=ci` ran in 110 s on the day, with the machine busy; the before and after timings are taken back to back at K005.
- Nothing is installed: the engine uses the standard library; Hypothesis and pytest come from `uv.lock`.
- Another agent works in a separate worktree under `.claude/worktrees/`; this plan touches neither that worktree nor `frontend/`.
- No commit, push or branch change: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q014 are decided in the spec. A scratch prototype backs Q002, Q003, Q005, Q007 and Q012: checked against both generators on 6,000 generated examples and 2,342 game positions, and against an oracle-built graph on 3,000 examples and 715 game positions.

**Risks (from spec R###)**
- **R001-SUBTLE-ORDERING**: the oracle-built graph states the id rule as a sort (P005); U002 pins every id of a double by hand (P003).
- **R002-CI-TIME**: two properties sharing the scenario strategy (P005); timings at K003 and K005.
- **R003-FIXTURE-SHAPE-VERSUS-WIRE**: the shape is documented in `contracts/README.md` (P008).
- **R004-DUPLICATED-MOVE-SCAN**: the scan is copied line for line from `fast.py` (P003); the differential checks it (P005).
- **R005-GRAPH-SIZE**, **R006-NIGHTLY-COST**: measured and recorded (P005, P009).

## 1. Implementation Strategy

- **Sequencing.** The errors first, then the values with their structure checks and helpers, tested on hand-built graphs; then the builder, driven by hand-derived graphs; then the public API. Then the oracle-built graph, the two properties and the golden suite. Then the fixture exporter and the file it writes, the benchmark row, and the docs last, once the numbers are measured.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Hand-derived expectations.** The unit tests' graphs are worked out by hand before the builder runs, and the oracle-built graph must agree with them too, so a wrong derivation shows up twice (P003, P005).
- **Constraints.** The engine stays pure (ADR-002); the graph follows ADR-003; the fixtures follow ADR-006 and `.claude/rules/contracts.md`. `fast.py` and `reference.py` are not changed (spec Q007).
- **Parallel work.** None: the steps share `graph.py` and `test_play_graph.py`.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-10/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-10; BG-12 for context) and `EPIC-02-PLAYABLE-SLICE.md` (BG-19, BG-22, BG-24, BG-27, BG-34)
- BG-8 and BG-9: `.knowledge/artifacts/tickets/BG-8/spec.md` (Q002 the signature, Q004 the canonical play, Q005 the last checker, Q008 the fixture format, Q013 the loader), `.knowledge/artifacts/tickets/BG-9/spec.md` (Q002 the private search, Q004 the first leaf wins, Q006 the shared moves, Q009 and Q010 the properties)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-005-real-time-protocol.md`, `ADR-006-contract-codegen.md`
- Existing code: `backend/engine/src/backgammon_engine/movegen/` (`fast.py`, `reference.py`), `backend/engine/tests/` (`strategies.py`, `builders.py`, `goldens.py`, `test_fast_plays.py`), `backend/engine/benchmarks/movegen_benchmark.py`, `contracts/`

## 2. Requirements Traceability

- **F001-PLAY-GRAPH**, **F002-NODES**, **F003-EDGES**, **F004-LEAVES**, **F005-PRUNING**, **F006-NO-MOVE**, **F007-PLAY-IDS**, **F008-NODE-IDS**: P003; checked by P005 and P006.
- **F009-VALUE-OBJECTS**: P002.
- **F010-HELPERS**: P002 (on hand-built graphs), P003 (on built graphs).
- **F011-ERRORS**: P001.
- **F012-PUBLIC-API**: P004.
- **F013-FIXTURE-FILE**, **F014-FIXTURE-DRIFT-TEST**: P007.
- **F015-CONTRACTS-README**: P008.
- **F016-BENCHMARK-ROW**: P009.
- **F017-DOCS-PAGE**: P010.
- **N001-PURITY**: `lint-imports` and `deptry` at every checkpoint; U014.
- **N002-SPEED**: P009 (benchmark), recorded at K004.
- **N003-READABILITY**: P003 (review of `graph.py`).
- **N004-IMMUTABILITY-AND-TYPES**: `make typecheck-backend` at every step.
- **N005-DOCSTRINGS**: every source step; doctests run with the tests.
- **N006-COVERAGE**: the engine gate at every checkpoint.
- **N007-CI-TIME**: timings at K003 and K005.
- **N008-DETERMINISM**: P005 (ids equal the oracle-built graph's sort), P007 (the drift test).
- **N009-WIRE-SIZE**: P005 and P009 (largest graphs measured).
- **E001 to E015**: E001 to E011 in the unit tests of P003; E012 and E013 in the properties of P005; E014 and E015 in P002 and P003.
- **Deferred:** the wire DTO (BG-19), sending the graph (BG-22, BG-24), `MoveGraph` (BG-27), a text notation (BG-19, BG-27), a scratch position shared with `fast.py` (follow-up after BG-9 merges, spec Q007), budgets (OQ-04).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests use small positions built with `builders.position()` or goldens, with graphs derived by hand (Y404, Y407).
- **Properties.** Two (Y414): the differential against the oracle-built graph (with the dice swapped and the board mirrored) and the ticket's path properties stated directly; `event()` labels show the share of doubles and of root-only graphs.
- **Goldens.** The 61 goldens run through the same checks (Y406).
- **Fixtures.** A drift test compares the committed file with a fresh rendering.
- **Checkpoints.** K001 after the values and the builder's API, K002 after the properties and goldens, K003 with the `ci` timing, K004 after the fixtures and the benchmark, K005 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Errors and values

- [x] **P001-ERRORS**: The two new errors.
  - **Purpose**: `InvalidGraphError` and `UnknownPlayError` (F011, C003, spec Q008).
  - **What to do**:
    1. Extend `test_errors.py`: both are engine errors; `InvalidGraphError` is an `InvalidValueError`; `UnknownPlayError` is a `LookupError` and not a `ValueError` (U013).
    2. Run it and see it fail (import error).
    3. Add both classes to `errors.py` and its `__all__`, with docstrings; update the module docstring.
  - **Implements**: F011, C003
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/errors.py` (modify)
    - **W002**: `backend/engine/tests/test_errors.py` (modify)
  - **Code quality**:
    - **Follows**: PY501, PY507
    - **Avoids**: PY509
  - **Dependencies**: none
  - **Validation**: U013; `uv run pytest backend/engine/tests/test_errors.py`; `make typecheck-backend`.

- [x] **P002-GRAPH-VALUES**: The ids, the values, their structure checks and the helpers.
  - **Purpose**: `NodeId`, `PlayId`, `GraphEdge`, `GraphNode` and `PlayGraph`, with V001 to V005, `root`, `play()`, `follow()` and `is_leaf` (F009, F010, M001 to M003).
  - **What to do**:
    1. Write `test_play_graph.py` with a small hand-built graph (two orders of two moves meeting in one leaf, plus a second play): the helpers work on it (U011, first part), and parametrised broken graphs each raise `InvalidGraphError` naming the node (U012).
    2. Run them and see them fail (import error).
    3. Create `movegen/graph.py`: the module docstring, the ids, the three dataclasses, the structure checks as private functions called from `PlayGraph.__post_init__`, and the helpers.
  - **Interface/contract notes**: `GraphEdge(move, target)`; `GraphNode(id, dice_left=(), edges=(), play_id=None)` with `is_leaf`; `PlayGraph(nodes, plays)` with `root`, `play(play_id) -> Play` (`UnknownPlayError` unless `0 <= play_id < len(plays)`) and `follow(moves) -> GraphNode` (`IllegalMoveError` listing the moves of the node reached, or saying the play has ended at a leaf). Checks: V001 to V005 (spec M003).
  - **Implements**: F009, F010, C001, M001 to M003, E014, E015
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/movegen/graph.py` (create)
    - **W004**: `backend/engine/tests/test_play_graph.py` (create)
  - **Code quality**:
    - **Follows**: PY301, PY105, PY127, PY512, PY513, Y404
    - **Avoids**: PZ115, Z108, Z307
  - **Dependencies**: P001
  - **Validation**: U011 (hand-built), U012; `uv run pytest backend/engine/tests/test_play_graph.py`; `make typecheck-backend`.

### Work Package: The builder

- [x] **P003-BUILDER**: `play_graph()` and its search.
  - **Purpose**: The graph of a roll, exactly as the spec defines it (F001 to F008, L001 to L005, M004, M006).
  - **What to do**:
    1. Extend `test_play_graph.py` with the hand-derived graphs: ADR-003's example (U001), the 2-2 double with every id and edge (U002), no move (U003), the dead end (U004), fewer dice to the same position (U005), the same position with other dice (U006), a leaf at two depths (U007), the higher die (U008), a partial double (U009), the bar, hits and Black (U010), and the helpers on built graphs (U011, second part).
    2. Derive each expectation by hand first and check it against `reference_plays`; then run the tests and see them fail (import error).
    3. Add `play_graph()` with its docstring and doctest, `_checker_move()` and `_GraphSearch`: `__init__`, `graph()`, `make()`, `unmake()`, `_visit()`, `_moves()` (the fast generator's scan, copied), `_legal_ends()`, `_kept()` and `_numbered()`.
  - **Interface/contract notes**: A001; `plays` equals `legal_plays()`; nodes as in F008; a leaf has no edge and no dice left; edges greatest first.
  - **Implements**: F001 to F008, C002, M004, M006, E001 to E011
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/movegen/graph.py` (modify)
    - **W004**: `backend/engine/tests/test_play_graph.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY600, PY604, PY606, PY319, Y404, Y407
    - **Avoids**: PZ200, PZ206, PZ209, Z113
  - **Dependencies**: P002
  - **Validation**: U001 to U011; `uv run pytest backend/engine/tests/test_play_graph.py`; `make typecheck-backend`.

- [x] **P004-PUBLIC-API**: Export the graph.
  - **Purpose**: One import path for the graph and its errors (F012, C004).
  - **What to do**:
    1. Extend `test_package.py`: the new names among the exported names, and the three values among the frozen, slotted value objects (U014).
    2. Run it and see it fail.
    3. Re-export from `movegen/__init__.py` (its docstring introduces the graph) and from `backgammon_engine/__init__.py` (sorted `__all__`); run the doctests.
  - **Implements**: F012, C004
  - **Files affected**:
    - **W005**: `backend/engine/src/backgammon_engine/movegen/__init__.py` (modify)
    - **W006**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W007**: `backend/engine/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202, Y413
    - **Avoids**: Z101
  - **Dependencies**: P003
  - **Validation**: U014; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

### Work Package: Properties and goldens

- [x] **P005-ORACLE-GRAPH-AND-PROPERTIES**: The oracle-built graph and the two properties.
  - **Purpose**: The ticket's properties and the differential that checks routes, merging, pruning and ids exhaustively (S004, L006, spec Q012).
  - **What to do**:
    1. Add to `test_play_graph.py` the oracle-built graph (L006) and a comparison helper that names the first differing node or play; check it on the hand-derived positions of P003.
    2. Add U015 (equal to the oracle-built graph, also with the dice swapped and the board mirrored; `plays` equal to `legal_plays()`) and U016 (the path properties stated directly), with `event()` labels.
    3. Run them with `dev`, then at the `ci` profile; record their time and the largest graphs met.
  - **Implements**: S004, F001 to F008, E012, E013, N008, N009
  - **Files affected**:
    - **W004**: `backend/engine/tests/test_play_graph.py` (modify)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y315
    - **Avoids**: Z305, Z307, Z308
  - **Dependencies**: P004
  - **Validation**: U015, U016; `uv run pytest backend/engine/tests/test_play_graph.py --hypothesis-show-statistics`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_play_graph.py --durations=5`.

- [x] **P006-GOLDEN-SUITE**: Every golden's graph.
  - **Purpose**: The ticket's integration tests (I001).
  - **What to do**:
    1. Add a test parametrised over the 61 goldens: equal to the oracle-built graph; the leaves end in the golden's expected positions; every playable ordering of each play follows to its leaf.
    2. Run it.
  - **Implements**: I001, S002, S004
  - **Files affected**:
    - **W004**: `backend/engine/tests/test_play_graph.py` (modify)
  - **Code quality**:
    - **Follows**: Y406, Y404
    - **Avoids**: Z203
  - **Dependencies**: P005
  - **Validation**: I001; `uv run pytest backend/engine/tests/test_play_graph.py -q`.

### Work Package: Fixtures and the benchmark

- [x] **P007-FIXTURE-EXPORTER**: The exporter, the drift test and the file.
  - **Purpose**: Graphs of ten goldens in `contracts/fixtures/` for the frontend, kept in step with the engine (S006, F013, F014, C006, L007, M005, T004, spec Q010, Q011).
  - **What to do**:
    1. Write `test_graph_fixtures.py`: the committed file equals a fresh rendering (with the command to regenerate in the message), and the renderer's output parses back to the same data.
    2. Run it and see it fail (import error, then a missing file).
    3. Write `graph_fixtures.py` (`EXPORTED`, `graph_data()`, `fixture_file()`, `render()`, `main()`), run `uv run python backend/engine/tests/graph_fixtures.py`, read the file, and run the tests again.
  - **Interface/contract notes**: A005; the file is board fixture format version 1 with an optional `graph` field (M005).
  - **Implements**: F013, F014, C006, M005, T004
  - **Files affected**:
    - **W008**: `backend/engine/tests/graph_fixtures.py` (create)
    - **W009**: `backend/engine/tests/test_graph_fixtures.py` (create)
    - **W010**: `contracts/fixtures/play-graphs.json` (create, generated)
  - **Code quality**:
    - **Follows**: Y407, Y412
    - **Avoids**: Z308 (the exporter is test code), Z113 (no options)
  - **Dependencies**: P006
  - **Validation**: I002; `uv run pytest backend/engine/tests/test_graph_fixtures.py`; `make typecheck-backend`.

- [x] **P008-CONTRACTS-README**: Document the file and mark it generated.
  - **Purpose**: F015 and the `linguist-generated` mark (spec Q011).
  - **What to do**:
    1. In `contracts/README.md`: the table row, the `graph` field and its shape, the regeneration command and the rule that the file is never edited by hand.
    2. In `.gitattributes`: mark `contracts/fixtures/play-graphs.json` as generated.
  - **Implements**: F013, F015
  - **Files affected**:
    - **W011**: `contracts/README.md` (modify)
    - **W012**: `.gitattributes` (modify)
  - **Code quality**:
    - **Follows**: the contracts rules (fixtures change only with the behaviour they pin down; new fields optional)
  - **Dependencies**: P007
  - **Validation**: read the rendered README once; `uv run pre-commit run --files contracts/README.md .gitattributes`.

- [x] **P009-BENCHMARK-ROW**: Time the graph builder.
  - **Purpose**: F016, N002 (spec Q013).
  - **What to do**:
    1. Add `graph_plays()` and the `graph` entry to `GENERATORS` in `movegen_benchmark.py`; update its docstring.
    2. Run `make bench` twice; record both tables and the graph's cost relative to `legal_plays`.
  - **Implements**: F016, C007, N002
  - **Files affected**:
    - **W013**: `backend/engine/benchmarks/movegen_benchmark.py` (modify)
  - **Code quality**:
    - **Follows**: Y100, PY400
    - **Avoids**: Z113
  - **Dependencies**: P004
  - **Validation**: I004; `make bench` (twice); `make typecheck-backend`; `make lint-backend`.

### Work Package: Documentation and final validation

- [x] **P010-DOCS**: Explain the graph.
  - **Purpose**: The DoD's documentation (F017, S008, spec Q014).
  - **What to do**:
    1. Write `.knowledge/01-game-domain/04-legal-move-graph.md`: what the graph holds, a Mermaid example with ids and a pruned move, how it is built, the ids, the helpers, how it is checked, the fixtures and the cost.
    2. Add it to the chapter index; update the master index's chapter description; point to it from `02-move-rules.md` and `03-fast-move-generation.md` (which also gets the new benchmark table); update the repository tour's M1 row.
  - **Implements**: F017, C008
  - **Files affected**:
    - **W014**: `.knowledge/01-game-domain/04-legal-move-graph.md` (create)
    - **W015**: `.knowledge/01-game-domain/index.md` (modify)
    - **W016**: `.knowledge/index.md` (modify)
    - **W017**: `.knowledge/01-game-domain/02-move-rules.md` (modify)
    - **W018**: `.knowledge/01-game-domain/03-fast-move-generation.md` (modify)
    - **W019**: `.knowledge/00-getting-started/02-repository-tour.md` (modify)
  - **Code quality**:
    - **Follows**: the knowledge-docs rules (one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks)
  - **Dependencies**: P009
  - **Validation**: I005; `make docs`.

- [x] **P011-FINAL-VALIDATION**: Run every gate and record the results.
  - **Purpose**: Hand off a green tree (I003 to I006).
  - **What to do**:
    1. `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` timed, and the same run without the new test files, back to back.
    2. `uv run pre-commit run --files` on every created or changed file.
    3. Update the spec's status and this plan's log.
  - **Implements**: S001 to S008, N006, N007
  - **Files affected**:
    - **W020**: `.knowledge/artifacts/tickets/BG-10/spec.md` (create; status updated here)
    - **W021**: `.knowledge/artifacts/tickets/BG-10/plan.md` (create; log updated here)
  - **Code quality**:
    - **Follows**: Y416
  - **Dependencies**: P010
  - **Validation**: I003 to I006; K005.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/src/backgammon_engine/errors.py`
  - **Action**: Modify
  - **Purpose**: `InvalidGraphError` and `UnknownPlayError`
  - **Related specs**: F011, C003, Q008
  - **Modified in steps**: P001
- [x] **W002**: `backend/engine/tests/test_errors.py`
  - **Action**: Modify
  - **Purpose**: The new errors' place in the hierarchy (U013)
  - **Related specs**: F011
  - **Modified in steps**: P001
- [x] **W003**: `backend/engine/src/backgammon_engine/movegen/graph.py`
  - **Action**: Create
  - **Purpose**: The graph's ids and values, `play_graph()` and the private search
  - **Related specs**: C001, C002, A001 to A004, M001 to M004, M006, L001 to L005, Q001 to Q009
  - **Modified in steps**: P002, P003
- [x] **W004**: `backend/engine/tests/test_play_graph.py`
  - **Action**: Create
  - **Purpose**: Hand-derived graphs, helpers, structure checks, the oracle-built graph, the properties and the golden suite (U001 to U012, U015, U016, I001)
  - **Related specs**: F001 to F010, L006
  - **Modified in steps**: P002, P003, P005, P006
- [x] **W005**: `backend/engine/src/backgammon_engine/movegen/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports the graph; the docstring introduces it
  - **Related specs**: C004, F012
  - **Modified in steps**: P004
- [x] **W006**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports the graph and the new errors
  - **Related specs**: C004, F012
  - **Modified in steps**: P004
- [x] **W007**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: The new names and values (U014)
  - **Related specs**: F012
  - **Modified in steps**: P004
- [x] **W008**: `backend/engine/tests/graph_fixtures.py`
  - **Action**: Create
  - **Purpose**: The fixture exporter and renderer
  - **Related specs**: C006, A005, L007, M005, T004, Q010, Q011
  - **Modified in steps**: P007
- [x] **W009**: `backend/engine/tests/test_graph_fixtures.py`
  - **Action**: Create
  - **Purpose**: The drift test and the renderer's round trip (I002)
  - **Related specs**: F014
  - **Modified in steps**: P007
- [x] **W010**: `contracts/fixtures/play-graphs.json`
  - **Action**: Create (generated)
  - **Purpose**: The graphs of ten goldens, for the frontend
  - **Related specs**: F013, M005, T004
  - **Modified in steps**: P007
- [x] **W011**: `contracts/README.md`
  - **Action**: Modify
  - **Purpose**: The file, the `graph` field and how to regenerate it
  - **Related specs**: F015
  - **Modified in steps**: P008
- [x] **W012**: `.gitattributes`
  - **Action**: Modify
  - **Purpose**: The graph fixture is marked generated
  - **Related specs**: F013, Q011
  - **Modified in steps**: P008
- [x] **W013**: `backend/engine/benchmarks/movegen_benchmark.py`
  - **Action**: Modify
  - **Purpose**: The `graph` row
  - **Related specs**: F016, C007, Q013
  - **Modified in steps**: P009
- [x] **W014**: `.knowledge/01-game-domain/04-legal-move-graph.md`
  - **Action**: Create
  - **Purpose**: The legal-move graph page
  - **Related specs**: F017, C008, Q014
  - **Modified in steps**: P010
- [x] **W015**: `.knowledge/01-game-domain/index.md`
  - **Action**: Modify
  - **Purpose**: Lists the new page
  - **Related specs**: F017
  - **Modified in steps**: P010
- [x] **W016**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter description mentions the graph
  - **Related specs**: F017
  - **Modified in steps**: P010
- [x] **W017**: `.knowledge/01-game-domain/02-move-rules.md`
  - **Action**: Modify
  - **Purpose**: Points to the new page; the graph exists now
  - **Related specs**: F017
  - **Modified in steps**: P010
- [x] **W018**: `.knowledge/01-game-domain/03-fast-move-generation.md`
  - **Action**: Modify
  - **Purpose**: The benchmark's `graph` row and its new table; a pointer to the new page
  - **Related specs**: F016, F017, Q013
  - **Modified in steps**: P010
- [x] **W019**: `.knowledge/00-getting-started/02-repository-tour.md`
  - **Action**: Modify
  - **Purpose**: The M1 row mentions the graph fixtures
  - **Related specs**: F017
  - **Modified in steps**: P010
- [x] **W022**: `.knowledge/01-game-domain/01-engine-vocabulary.md`
  - **Action**: Modify (added during P010)
  - **Purpose**: Points to the new page for the graph's values
  - **Related specs**: F017
  - **Modified in steps**: P010
- [x] **W020**: `.knowledge/artifacts/tickets/BG-10/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P011
- [x] **W021**: `.knowledge/artifacts/tickets/BG-10/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step

## 5. Integration Points (G###)

- **G001-DECIDER**: BG-12 records the canonical play of a play id.
  - **Connects**: `PlayGraph.play()`, BG-12's `match/`
  - **Contract**: A002, F007
  - **Implemented in**: P002, P003
- **G002-PROTOCOL**: BG-19 maps `PlayGraph` to its DTO, and may adopt the fixture's shape.
  - **Connects**: `movegen/graph.py`, `backgammon_protocol`, `contracts/fixtures/play-graphs.json`
  - **Contract**: M001 to M003, M005
  - **Implemented in**: P002, P007
- **G003-SESSION**: BG-22 sends the graph in `decision_required` and checks submitted play ids.
  - **Connects**: `play_graph()`, `PlayGraph.play()`, `UnknownPlayError`
  - **Contract**: A001, A002
  - **Implemented in**: P003, P004
- **G004-FRONTEND**: BG-27's `MoveGraph` tests read the fixture.
  - **Connects**: `contracts/fixtures/play-graphs.json`, `frontend/src/domain/`
  - **Contract**: M005
  - **Implemented in**: P007, P008
- **G005-BOTS**: BG-20 and BG-34 number `legal_plays()` with the same ids.
  - **Connects**: `legal_plays()`, `PlayGraph.plays`
  - **Contract**: F007
  - **Implemented in**: P003
- **G006-NIGHTLY**: BG-18 runs the properties at 100,000 examples and `make bench`.
  - **Connects**: `test_play_graph.py`, the benchmark
  - **Contract**: U015, U016, F016
  - **Implemented in**: P005, P009
- **G007-DOCS-MIRROR**: the new page in the docs site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder
  - **Implemented in**: P010

## 6. Testing Checkpoints (K###)

- [x] **K001-VALUES-AND-BUILDER**: The values, the builder and the API pass.
  - **After step**: P004
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U014, F001 to F012
- [x] **K002-PROPERTIES-AND-GOLDENS**: The properties and the golden suite pass.
  - **After step**: P006
  - **Run**: `make test-backend`
  - **Validates**: U015, U016, I001, S002 to S005
- [x] **K003-CI-PROFILE**: The new properties at the `ci` profile, timed.
  - **After step**: P006
  - **Run**: `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_play_graph.py --durations=10`
  - **Validates**: N007, R002
- [x] **K004-FIXTURES-AND-BENCHMARK**: The fixture file, its drift test and the benchmark.
  - **After step**: P009
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `make bench` (twice)
  - **Validates**: I002, I004, S006, N002
- [x] **K005-EVERYTHING**: The full check, the docs, the benchmark, the CI timing and the hooks pass.
  - **After step**: P011
  - **Run**: `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` with and without the new test files; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I003 to I006, S007, S008

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-10 commit after review, and stays unchecked here.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-10 commit after review).
  - **After step**: before P001
  - **Includes files**: W020, W021
  - **Message template**: `docs: add the BG-10 spec and plan (BG-10)`
- [x] **X002-PLAY-GRAPH**: The errors, the graph and its public API (squashed into a single BG-10 commit after review).
  - **After step**: P004
  - **Includes files**: W001 to W007
  - **Message template**: `feat(engine): add the legal-move graph (BG-10)`
- [x] **X003-PROPERTIES-AND-GOLDENS**: The oracle-built graph, the property and the golden suite (squashed into a single BG-10 commit after review).
  - **After step**: P006
  - **Includes files**: W004
  - **Message template**: `test(engine): check the legal-move graph against the reference rules (BG-10)`
- [x] **X004-FIXTURES-AND-BENCHMARK**: The graph fixtures, their documentation and the benchmark row (squashed into a single BG-10 commit after review).
  - **After step**: P009
  - **Includes files**: W008 to W013
  - **Message template**: `feat(contracts): export legal-move graph fixtures (BG-10)`
- [x] **X005-DOCS**: The legal-move graph page and the index updates (squashed into a single BG-10 commit after review).
  - **After step**: P010
  - **Includes files**: W014 to W019
  - **Message template**: `docs: document the legal-move graph (BG-10)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F017, through U001 to U016 and I001 to I006.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`, U014), N002 (the benchmark), N003 (review of `graph.py`), N004 (`make typecheck-backend`), N005 (doctests, ruff's docstring rules), N006 (the coverage gate), N007 (`ci` timings), N008 (U015, the drift test), N009 (largest graphs measured).
- **Edge cases:** E001 to E015, in the unit tests, the structure checks and the properties listed per step.
- **Manual testing:** none required by the ticket; read the rendered "Legal-Move Graph" page and the fixture file once.
- **Acceptance criteria:** S001 to S008, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K004 each leave a green tree; once committed, the single BG-10 commit.
- **Revert procedure:** the change is additive. Reverting means deleting `movegen/graph.py`, the three new test files, `contracts/fixtures/play-graphs.json` and the new knowledge page, and restoring `errors.py`, the package `__init__.py` files, `test_errors.py`, `test_package.py`, the benchmark, `contracts/README.md`, `.gitattributes` and the edited knowledge pages from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **U015, U016.** One Hypothesis test checks both scenarios on each example, instead of two tests. Measured at K005 under coverage, as CI runs it: the first version, two properties with the second replaying every order of every play through `apply_play`, added 14.6 s (+14%) to the CI backend job; merged, with the oracle's own legal moves deciding which orders can be played, it adds 9.6 s (+9.5%). The spec's Q012 records the decision.
- **L006.** The oracle applies moves with the tests' `relocate` rather than `apply_move`, which derives the legal moves again for every transition, and it keeps every state's legal moves (the `Oracle` helper) for the order checks.
- **Symmetry.** The dice-order check moved from the property to the deterministic suites: the twelve hand-derived graphs and the 61 goldens are each built with the dice swapped and for the other side on the flipped board. The mirror check also stayed in the property, since it runs the whole builder.
- **U001 to U010.** One parametrised table of twelve hand-derived graphs (`HAND_DERIVED`), each checked as built, with the dice swapped and for Black, plus the ADR-003 example. One case was added after the first green run: only the lower die can move (E008's fallback). The oracle is checked against the same twelve graphs.
- **C002.** `_kept()` returns a reachability map rather than adding to a set under a condition: branch coverage showed that a node with moves never fails to reach a legal end, which turned out to hold in general (spec Q003), so the branch could not be covered.
- **P001.** The package already re-exports the two errors in P001, because `test_package.py` requires the package to export every public name of its modules.
- **P010.** `01-engine-vocabulary.md` also points to the new page (W022).
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- Coverage tracing roughly doubles the cost of properties that run engine code: the two first properties took 7.3 s at the `ci` profile without coverage and 15.1 s with it. CI-time budgets must be measured with `--cov`, as CI runs the tests.
- Writing every node and edge of the hand-derived graphs, ids included, before the builder existed made the id rule concrete; the prototype then confirmed on 6,000 examples that breadth-first numbering gives "by depth, then by the greatest sequence".
- Branch coverage again pointed at something worth understanding: the uncoverable branch led to the finding that pruning only ever drops ends, and never anything for a double.
- A mutation check made the tests' strength visible: seven bugs injected one at a time into `graph.py` (no higher-die rule, no pruning, leaves not merged, depth-first numbering, the last checker not counting as every die, a higher die bearing off from any point, the wrong die kept) were each caught by the deterministic tests, and each but the unmerged leaves (which needs the last checker borne off with dice to spare) by the property alone at the `dev` profile; the only survivor of the property, nodes searched again, is an equivalent mutant that only slows the search down.

## Key Decisions and Deviations From Plan

- **P002.** The structure checks are two private functions, `_check_structure()` and `_check_node()`; every message names the faulty node.
- **P003.** The move scan, make, unmake and the cached checker moves are copied line for line from `fast.py`, which stays untouched (spec Q007).
- **P007.** `render()` writes the JSON in the golden file's style (two-space indents, objects and arrays inline when they fit in 88 columns, arrays of numbers always inline); the drift test compares the exact text, so a hand edit also fails it.
- **P008.** The README's JSON example was checked, with a scratch script, to be exactly the generated graph of `maximum-dice-avoid-the-dead-end`.
- **P009.** The baseline table of `03-fast-move-generation.md` was re-recorded with the three rows; BG-9's own record stays in its spec.
- **Cleanup.** The prototypes, the timing scripts and the mutation runs live in the session's scratch folder, outside the repository; `graph.py` was restored byte for byte after each mutation run (checked with `shasum`).

## Validation Results

- **K001 (values, builder and API):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 771 tests, 100% engine branch coverage. All twelve hand derivations matched the builder the first time it ran.
- **K002 (property and goldens):** `make test-backend`: 846 tests, 100% engine branch coverage; the 61 goldens pass.
- **K003 (`ci` profile):** first version, without coverage: the module took 7.5 s, the two properties 4.0 s and 3.3 s. Final version, under coverage: the property takes 6.1 s and the module 6.4 s.
- **K004 (fixtures and benchmark):** `contracts/fixtures/play-graphs.json` generated: ten graphs, 33 KB, 890 lines; both fixture tests pass. `make bench`, twice in a row, about 9.3 s each:

  | Run | Generator | all us/pos | doubles us/pos | positions/s | plays/s | speed-up |
  |---|---|---|---|---|---|---|
  | 1 | reference | 393.7 | 819.3 | 2,540 | 49,203 | 1.0x |
  | 1 | fast | 32.2 | 88.0 | 31,045 | 601,446 | 12.2x |
  | 1 | graph | 137.3 | 430.0 | 7,283 | 141,099 | 2.9x |
  | 2 | reference | 390.4 | 805.4 | 2,561 | 49,620 | 1.0x |
  | 2 | fast | 32.4 | 88.2 | 30,876 | 598,177 | 12.1x |
  | 2 | graph | 139.0 | 432.5 | 7,195 | 139,397 | 2.8x |

  The runs agree within 2%. The largest graph of the workload, a 1-1 with 550 nodes, 1,491 edges and 371 plays, is built in 3.0 ms and is 169 KB as compact JSON (252 KB in the fixture's style); the average graph has 30.4 nodes and 56.4 edges.
- **K005 (everything):** `make check` passes (backend lint, types and tests; frontend lint, types and tests; context validation): 847 backend tests, 100% engine branch coverage (816 statements, 238 branches). `make docs` passes, and a fresh build (`sphinx-build -W -E`) exits 0 with no warning; the new page and the API page of `movegen.graph` render. A third `make bench` run gave 138.8 us per position for the graph. `HYPOTHESIS_PROFILE=ci`, back to back with the CI command's flags: 101.1 s without the two new test files, 110.7 s with them (+9.6 s, +9.5%); inside a full run, the new tests' own durations add up to 7.3 s of 109.0 s. `uv run pre-commit run --files` on all 22 created or changed files passes every hook that applies to them.
- **Test counts:** 847 in total, 132 of them new: 109 in `test_play_graph.py` (61 goldens, 14 structure checks, 12 hand-derived graphs for the builder and 12 for the oracle, 9 helper and example tests, and the property), 2 in `test_graph_fixtures.py`, 3 doctests in `graph.py`, and 18 more cases in `test_errors.py` and `test_package.py`.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
