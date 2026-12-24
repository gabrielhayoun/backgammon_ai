# Implementation Plan: Reference move generator and golden positions

**File:** `.knowledge/artifacts/tickets/BG-8/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-8/spec.md`
**Task ID:** BG-8
**Created:** 2026-12-23
**Status:** Completed and committed (the commit points were squashed into a single BG-8 commit after review)

---

## Progress Summary

**Status:** Done. All 13 steps and the 5 checkpoints passed; the 6 commit points (X001 to X006) were squashed into a single BG-8 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 13 / 13

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-8-movegen-oracle-goldens` is checked out, stacked on `ft/BG-7-engine-value-objects` (PR #11), whose value objects, Hypothesis profiles and strategies this ticket builds on.
- The baseline is green: `make test-backend` passes (335 tests, 100% engine branch coverage).
- Nothing is installed: Hypothesis and pytest come from `uv.lock`; GNU Backgammon is not installed (its cross-check needs the owner's approval).
- Another agent works in a separate worktree under `.claude/worktrees/`; this plan touches neither that worktree nor `frontend/`.
- No commit, push or branch change: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q014 are decided in the spec.

**Risks (from spec R###)**
- **R001-WRONG-GOLDEN**: goldens derived by hand before the oracle runs on them; disagreements re-derived by hand (P011).
- **R002-SLOW-PROPERTIES**: transposition merge (P006), stacked positions (P008), timings at K003 and K005.
- **R003-KEY-SIDE-ORDER**: one constant in `keys.py`, pinned by U003 (P002).
- **R004-FORMAT-DRIFT**: the format test mirrors BG-14's parser rules (P010).
- **R005-CANONICAL-PLAY-LOCK-IN**: L002 pinned by U017 (P006).

## 1. Implementation Strategy

- **Sequencing.** The error class and the position key first, since the oracle uses both. Then the test builders, the single-move rules (`legal_moves`), applying moves, whole plays (`reference_plays`) and the public API. Then the property strategies and the properties. Then the fixture format, its loader and the goldens. The docs last, once the rules and the goldens are fixed.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Goldens by hand.** P011 writes each golden's plays from hand reasoning before running the oracle on it (spec Q011).
- **Constraints.** The engine stays pure (ADR-002); leaves are deduplicated by the GNU Backgammon key (ADR-003); fixtures live in `contracts/fixtures/` and change only with the behaviour they pin (ADR-006, `.claude/rules/contracts.md`).
- **Parallel work.** None: the steps share `reference.py`, the strategies and the package `__init__.py`.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-8/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-8; BG-9 to BG-12 and BG-14 for context)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-006-contract-codegen.md`
- BG-7: `.knowledge/artifacts/tickets/BG-7/spec.md` (value objects, Q002 board frame, Q008 checker move fields)
- BG-14 (branch `ft/BG-14-board-geometry`): its spec's M011 and Q007 to Q010, and `frontend/src/domain/board/board-fixtures.ts` (the parser the goldens must satisfy)
- Existing code: `backend/engine/src/backgammon_engine/`, `backend/engine/tests/strategies.py`, `backend/engine/tests/conftest.py`

## 2. Requirements Traceability

- **F001-LEGAL-MOVES**: P004.
- **F002-APPLY-MOVE**, **F003-APPLY-PLAY**: P005.
- **F004-REFERENCE-PLAYS**, **F005-MAXIMUM-DICE**, **F006-HIGHER-DIE**, **F007-DEDUPLICATION**: P006; properties in P009; goldens in P011.
- **F008-POSITION-KEY**: P002.
- **F009-ILLEGAL-MOVE-ERROR**: P001.
- **F010-PUBLIC-API**: P007.
- **F011-GOLDEN-FILE**: P010 (format), P011 (content).
- **F012-GOLDEN-LOADER**, **F013-GOLDEN-SUITE**: P010.
- **F014-CONTRACTS-README**: P010.
- **F015-RULES-PAGE**: P012.
- **N001-PURITY**: K001 to K005 (`lint-imports`, `deptry`), U020.
- **N002-CLARITY-OVER-SPEED**: P004 to P006 (one function per rule; review of `reference.py`).
- **N003-SPEED-FOR-PROPERTIES**: timings at K003 and K005.
- **N004-IMMUTABILITY-AND-TYPES**: `make typecheck-backend` at every step.
- **N005-DOCSTRINGS**: every source step; doctests run with the tests.
- **N006-ACTIONABLE-ERRORS**: U010 asserts the message with `match=`.
- **N007-COVERAGE**: the engine gate at every checkpoint.
- **N008-FIXTURE-STABILITY**: P010 (format documented and tested).
- **E001 to E015**: E007, E014 in P004 and P005; E001 to E006, E008 to E013, E015 in P006 and in the goldens of P011.
- **Deferred:** the fast generator and benchmark (BG-9), the graph (BG-10), Position IDs in the fixtures (BG-11), legality within a match (BG-12), public notation (BG-19), the frontend switching to the goldens (BG-14 follow-up), the GNU Backgammon cross-check (owner's approval).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests isolate one rule each, parametrised (Y404), on positions built from the mover's point of view with `builders.position()`.
- **Properties.** Eleven Hypothesis properties (Y414) over `positions()`: soundness, completeness, maximal dice, the higher die, bar first, conservation, pip arithmetic, distinct positions, mirror symmetry, dice order, and the key round trip. `event()` labels show how often each rule fires.
- **Goldens.** The integration suite (Y406): 61 positions verified by hand, compared by final positions (Q009).
- **Checkpoints.** K001 after the error and the key, K002 after the oracle and its API, K003 after the properties (also at the `ci` profile), K004 after the goldens, K005 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: The error and the position key

- [x] **P001-ILLEGAL-MOVE-ERROR**: Add the error raised for a move that breaks the rules where it is played.
  - **Purpose**: Give `apply_move` a precise, catchable error (Q007).
  - **What to do**:
    1. Extend `test_errors.py`: `IllegalMoveError` is an `EngineError` and a `ValueError`, not an `InvalidValueError`, and can be caught as an engine error.
    2. Run it and see it fail (import error).
    3. Add `IllegalMoveError(EngineError, ValueError)` to `errors.py`, its docstring and `__all__`.
  - **Interface/contract notes**: a sibling of `InvalidValueError`; BG-12 may subclass it for plays.
  - **Implements**: F009, C001
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/errors.py` (modify)
    - **W002**: `backend/engine/tests/test_errors.py` (modify)
  - **Code quality**:
    - **Follows**: PY501, PY507, Y415
    - **Avoids**: PY509
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/engine/tests/test_errors.py`.

- [x] **P002-POSITION-KEY**: Add GNU Backgammon's position key.
  - **Purpose**: The key that deduplicates plays and that BG-11 encodes (F008, Q006).
  - **What to do**:
    1. Write `test_keys.py`: the start position's key and its base64 form `4HPwATDgc/ABMA` (U002); the side-order vector with only bit 49 set (U003); key sizes, all-off zero bytes (U004); a property that a test-side decoder gives back the board, and that flipping board and side gives the same key (U032).
    2. Run it and see it fail.
    3. Write `keys.py` with `PositionKey`, `position_key()` (L003), docstrings and a doctest.
  - **Interface/contract notes**: `position_key(board, side) -> PositionKey`; side not on roll first; `ceil((2 × checkers + 50) / 8)` bytes.
  - **Implements**: F008, C002, M003
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/keys.py` (create)
    - **W004**: `backend/engine/tests/test_keys.py` (create)
  - **Code quality**:
    - **Follows**: PY105, PY302, PY108, PY405, Y414
    - **Avoids**: Z108
  - **Dependencies**: none
  - **Validation**: U002 to U004, U032; `uv run pytest backend/engine/tests/test_keys.py`; `make typecheck-backend`.

### Work Package: The reference generator

- [x] **P003-TEST-BUILDERS**: Add the helpers that build positions and write plays as text in the tests.
  - **Purpose**: Keep the rule tests short and readable (Y412).
  - **What to do**:
    1. Write `builders.py`: `position(mine, theirs=None, *, side=Side.WHITE)` builds a standard board from the mover's point of view (opponent checkers are placed on the mover's point numbers; every checker not placed is borne off); `notation(play)` writes `13/7* 8/7`, `bar/22`, `6/off`, and `2/off(6)` when a bear-off uses a higher die.
    2. Use them from the first test of P004 (they are test code and carry no coverage gate of their own).
  - **Implements**: C007, T002
  - **Files affected**:
    - **W007**: `backend/engine/tests/builders.py` (create)
  - **Code quality**:
    - **Follows**: Y412, PY400
    - **Avoids**: Z308
  - **Dependencies**: none
  - **Validation**: exercised by P004 to P006; `make typecheck-backend`.

- [x] **P004-LEGAL-MOVES**: Write the single-move rule.
  - **Purpose**: What one checker may do with one die (F001, L004), used by the public API and the search alike.
  - **What to do**:
    1. Write `test_reference_moves.py` for `legal_moves`: the opening's moves for each die (U005); closed points and hits (U006); bar first, a closed entry point, an entering hit (U007); bear-off by the exact die, by a higher die from the highest point only, refused with a checker outside or on the bar, moves inside the home board still listed (U008).
    2. Run it and see it fail.
    3. Create the `movegen` package and `reference.py`: the module docstring, `_Position` (M001), `legal_moves()`, `_moves()` and `_may_bear_off()`.
  - **Interface/contract notes**: moves ordered from the highest starting point down; `hit=True` exactly when one opposing checker stands on the landing point.
  - **Implements**: F001, C003, C004, M001, E007
  - **Files affected**:
    - **W005**: `backend/engine/src/backgammon_engine/movegen/__init__.py` (create)
    - **W006**: `backend/engine/src/backgammon_engine/movegen/reference.py` (create)
    - **W008**: `backend/engine/tests/test_reference_moves.py` (create)
  - **Code quality**:
    - **Follows**: PY600, PY302, PY301, PY108, Y404
    - **Avoids**: PZ115, Z108
  - **Dependencies**: P003
  - **Validation**: U005 to U008; `uv run pytest backend/engine/tests/test_reference_moves.py`.

- [x] **P005-APPLY-MOVE-AND-PLAY**: Apply legal moves and plays to a board.
  - **Purpose**: How a move changes the board (L005), checked against the single-move rule (F002, F003, Q007).
  - **What to do**:
    1. Extend `test_reference_moves.py`: an ordinary move, a hit, a bear-off and an entry (U009); the illegal moves of U010, parametrised, with `match=` on the message; a play, the empty play and an illegal second move (U011).
    2. Run them and see them fail.
    3. Add `_after()`, `_board()`, `_describe()`, `apply_move()` and `apply_play()` to `reference.py`.
  - **Interface/contract notes**: `apply_move` accepts exactly `legal_moves(board, side, move.die)`; the message names the side, the move and the legal moves for that die.
  - **Implements**: F002, F003, C003, E014
  - **Files affected**:
    - **W006**: `backend/engine/src/backgammon_engine/movegen/reference.py` (modify)
    - **W008**: `backend/engine/tests/test_reference_moves.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY513, PY312
    - **Avoids**: PZ200
  - **Dependencies**: P001, P004
  - **Validation**: U009 to U011; `uv run pytest backend/engine/tests/test_reference_moves.py`.

- [x] **P006-REFERENCE-PLAYS**: Write the oracle for whole plays.
  - **Purpose**: Every legal play of a roll, one per final position (F004 to F007, L001, L002).
  - **What to do**:
    1. Write `test_reference_plays.py`: maximum dice (U012), the higher die (U013), doubles and partial doubles (U014), no move (U015), the last checker (U016), canonical plays and their order (U017), same points with different hits (U018), Black and a three-checker variant (U019).
    2. Run it and see it fail.
    3. Add `_Branch` (M002), `reference_plays()`, `_die_orders()`, `_branches()` (with the transposition merge, Q003), `_dice_rules()`, `_dice_used()`, `_canonical_plays()` and `_rank()`.
  - **Interface/contract notes**: never empty; sorted by L002, greatest first; a branch that bears off the last checker counts as using every die (Q005).
  - **Implements**: F004, F005, F006, F007, C003, M002, M004, E001 to E006, E008 to E013, E015
  - **Files affected**:
    - **W006**: `backend/engine/src/backgammon_engine/movegen/reference.py` (modify)
    - **W009**: `backend/engine/tests/test_reference_plays.py` (create)
  - **Code quality**:
    - **Follows**: PY600, PY302, PY319, Y404, Y407
    - **Avoids**: PZ206, PZ200, Z202
  - **Dependencies**: P002, P005
  - **Validation**: U012 to U019; `uv run pytest backend/engine/tests/test_reference_plays.py`.

- [x] **P007-PUBLIC-API**: Export the new names.
  - **Purpose**: One import path for the oracle, the key and the error (F010, C005).
  - **What to do**:
    1. Extend `test_package.py`: `keys` and `movegen` join the module list; the new names are exported (U020).
    2. Run it and see it fail.
    3. Re-export from `movegen/__init__.py` and `backgammon_engine/__init__.py` (sorted `__all__`); run the doctests (U021).
  - **Implements**: F010, C004, C005
  - **Files affected**:
    - **W010**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W005**: `backend/engine/src/backgammon_engine/movegen/__init__.py` (modify)
    - **W011**: `backend/engine/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202
    - **Avoids**: Z101
  - **Dependencies**: P006
  - **Validation**: U020, U021; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

### Work Package: Properties

- [x] **P008-PROPERTY-STRATEGIES**: Generate positions that reach every rule.
  - **Purpose**: Bear-off, bar and blocking positions often enough to matter (L006, Q012).
  - **What to do**:
    1. Add `positions()`, `dice_rolls` and `non_double_rolls` to `strategies.py`, with docstrings.
    2. Use them from the first property of P009, and check their spread with `--hypothesis-show-statistics` and `event()` labels.
  - **Implements**: C007, T003
  - **Files affected**:
    - **W012**: `backend/engine/tests/strategies.py` (modify)
  - **Code quality**:
    - **Follows**: Y412, Y414
    - **Avoids**: Z305
  - **Dependencies**: P007
  - **Validation**: exercised by P009; `make typecheck-backend`.

- [x] **P009-MOVEGEN-PROPERTIES**: Check the rules over generated positions.
  - **Purpose**: The properties the ticket asks for, and those that make the oracle trustworthy (S005).
  - **What to do**:
    1. Write `test_movegen_properties.py`: U022 to U031, with a brute-force `most_dice` helper over `legal_moves` for U023 and U024.
    2. Run them (they must pass against the oracle of P006; any failure is a bug in the oracle or in the property, investigated before going on).
    3. Run them at the `ci` profile and record the timings.
  - **Implements**: S005, U022 to U031
  - **Files affected**:
    - **W013**: `backend/engine/tests/test_movegen_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y402, Y400
    - **Avoids**: Z305, Z307
  - **Dependencies**: P008
  - **Validation**: U022 to U031; `uv run pytest backend/engine/tests/test_movegen_properties.py --hypothesis-show-statistics`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_movegen_properties.py --durations=12`.

### Work Package: Golden positions

- [x] **P010-FIXTURE-FORMAT-AND-LOADER**: Fix the fixture format, document it, and read it in the tests.
  - **Purpose**: One format for pytest and Vitest (F011 to F014, Q008, Q013).
  - **What to do**:
    1. Write `test_goldens.py`: the header is board fixture format version 1; ids are unique and kebab-case; descriptions are not empty; every rule tag is declared and every declared tag is used; every golden passes against every generator (I001, I002).
    2. Write `contracts/README.md` (the folder, format version 1 with the golden fields, versioning, how to add a golden).
    3. Write `goldens.py` (`Golden`, `GoldenFile`, `load_golden_file()`, `final_position()`), and start `golden-positions.json` with the header, the rule vocabulary and the opening goldens.
    4. Run the suite.
  - **Interface/contract notes**: M005, M006, V001 to V004; moves `[from, to]` in the roller's numbering.
  - **Implements**: F011, F012, F013, F014, C006, C007, T004
  - **Files affected**:
    - **W014**: `contracts/README.md` (create)
    - **W015**: `contracts/fixtures/golden-positions.json` (create)
    - **W016**: `backend/engine/tests/goldens.py` (create)
    - **W017**: `backend/engine/tests/test_goldens.py` (create)
  - **Code quality**:
    - **Follows**: Y406, Y407, Y412, PY109 (JSON narrowed from `object`, never `Any`)
    - **Avoids**: Z308, Z301
  - **Dependencies**: P007
  - **Validation**: I002; `uv run pytest backend/engine/tests/test_goldens.py`.

- [x] **P011-GOLDENS**: Write the 61 goldens, verified by hand.
  - **Purpose**: The independent check of the oracle (S003, Q010, Q011).
  - **What to do**:
    1. For each category (openings; moves, hits and blocks; bar entry; maximum dice; the higher die; doubles; bear-off), work out each position's legal plays by hand and record the reasoning in its description.
    2. Add them to `golden-positions.json`.
    3. Run the golden suite; re-derive by hand any golden the oracle disagrees with, and fix whichever side is wrong; log the outcome.
  - **Implements**: F011, S003, T001, E001 to E015
  - **Files affected**:
    - **W015**: `contracts/fixtures/golden-positions.json` (modify)
  - **Code quality**:
    - **Follows**: Y407, Z304
    - **Avoids**: Z301
  - **Dependencies**: P010
  - **Validation**: I001, I002; `uv run pytest backend/engine/tests/test_goldens.py -q`.

### Work Package: Documentation and final validation

- [x] **P012-RULES-PAGE**: Document the rules, each with its goldens.
  - **Purpose**: The DoD's rules page (F015, S007, Q014).
  - **What to do**:
    1. Write `.knowledge/01-game-domain/02-move-rules.md`: the rules, each with its goldens; the oracle; the canonical play; the key; the goldens and their format; the properties.
    2. Add it to the chapter index and update the master index's chapter description.
    3. Point to it from `01-engine-vocabulary.md`, and mention `contracts/fixtures/` in the M1 and M2 rows of the repository tour.
  - **Implements**: F015, C008
  - **Files affected**:
    - **W018**: `.knowledge/01-game-domain/02-move-rules.md` (create)
    - **W019**: `.knowledge/01-game-domain/index.md` (modify)
    - **W020**: `.knowledge/index.md` (modify)
    - **W021**: `.knowledge/01-game-domain/01-engine-vocabulary.md` (modify)
    - **W022**: `.knowledge/00-getting-started/02-repository-tour.md` (modify)
  - **Code quality**:
    - **Follows**: PY400 (the docstrings it mirrors), the knowledge-docs rules (one H1, no skipped level, links only inside the folder)
  - **Dependencies**: P011
  - **Validation**: I004; `make docs`.

- [x] **P013-FINAL-VALIDATION**: Run every gate and record the results.
  - **Purpose**: Hand off a green tree (I003, I005).
  - **What to do**:
    1. `make check`; `make docs`; `HYPOTHESIS_PROFILE=ci make test-backend` with timings.
    2. `uv run pre-commit run --files` on every created or changed file.
    3. Update this plan's log and the spec's status.
  - **Implements**: S006, S007, N003, N007
  - **Files affected**:
    - **W023**: `.knowledge/artifacts/tickets/BG-8/spec.md` (create, status updated here)
    - **W024**: `.knowledge/artifacts/tickets/BG-8/plan.md` (create, log updated here)
  - **Code quality**:
    - **Follows**: Y416
  - **Dependencies**: P012
  - **Validation**: I003, I005; K005.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/src/backgammon_engine/errors.py`
  - **Action**: Modify
  - **Purpose**: `IllegalMoveError`
  - **Related specs**: F009, C001, Q007
  - **Modified in steps**: P001
- [x] **W002**: `backend/engine/tests/test_errors.py`
  - **Action**: Modify
  - **Purpose**: Pins the new error's place in the hierarchy (U001)
  - **Related specs**: F009
  - **Modified in steps**: P001
- [x] **W003**: `backend/engine/src/backgammon_engine/keys.py`
  - **Action**: Create
  - **Purpose**: `PositionKey` and `position_key()`
  - **Related specs**: F008, C002, L003, Q006
  - **Modified in steps**: P002
- [x] **W004**: `backend/engine/tests/test_keys.py`
  - **Action**: Create
  - **Purpose**: The key's vectors, sizes and round trip (U002 to U004, U032)
  - **Related specs**: F008
  - **Modified in steps**: P002
- [x] **W005**: `backend/engine/src/backgammon_engine/movegen/__init__.py`
  - **Action**: Create
  - **Purpose**: The movegen package and its re-exports
  - **Related specs**: C004, F010
  - **Modified in steps**: P004, P007
- [x] **W006**: `backend/engine/src/backgammon_engine/movegen/reference.py`
  - **Action**: Create
  - **Purpose**: The oracle: `legal_moves`, `apply_move`, `apply_play`, `reference_plays`
  - **Related specs**: C003, F001 to F007, L001, L002, L004, L005, M001, M002
  - **Modified in steps**: P004, P005, P006
- [x] **W007**: `backend/engine/tests/builders.py`
  - **Action**: Create
  - **Purpose**: `position()` and `notation()` test helpers
  - **Related specs**: C007, T002
  - **Modified in steps**: P003
- [x] **W008**: `backend/engine/tests/test_reference_moves.py`
  - **Action**: Create
  - **Purpose**: Single-move rules and applying moves (U005 to U011)
  - **Related specs**: F001 to F003
  - **Modified in steps**: P004, P005
- [x] **W009**: `backend/engine/tests/test_reference_plays.py`
  - **Action**: Create
  - **Purpose**: Whole plays, rule by rule (U012 to U019)
  - **Related specs**: F004 to F007
  - **Modified in steps**: P006
- [x] **W010**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports of the new public names
  - **Related specs**: F010, C005
  - **Modified in steps**: P007
- [x] **W011**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: The new modules and names in the public-API test (U020)
  - **Related specs**: F010
  - **Modified in steps**: P007
- [x] **W012**: `backend/engine/tests/strategies.py`
  - **Action**: Modify
  - **Purpose**: `positions()`, `dice_rolls`, `non_double_rolls`
  - **Related specs**: C007, L006, T003, Q012
  - **Modified in steps**: P008
- [x] **W013**: `backend/engine/tests/test_movegen_properties.py`
  - **Action**: Create
  - **Purpose**: The movegen properties (U022 to U031)
  - **Related specs**: S005
  - **Modified in steps**: P009
- [x] **W014**: `contracts/README.md`
  - **Action**: Create
  - **Purpose**: The shared folder and the fixture format
  - **Related specs**: F014, M005, M006, Q008
  - **Modified in steps**: P010
- [x] **W015**: `contracts/fixtures/golden-positions.json`
  - **Action**: Create
  - **Purpose**: The 61 hand-verified goldens
  - **Related specs**: F011, T001, Q010, Q011
  - **Modified in steps**: P010, P011
- [x] **W016**: `backend/engine/tests/goldens.py`
  - **Action**: Create
  - **Purpose**: The typed fixture loader
  - **Related specs**: F012, C007, T004, Q013
  - **Modified in steps**: P010
- [x] **W017**: `backend/engine/tests/test_goldens.py`
  - **Action**: Create
  - **Purpose**: The golden suite and the format checks (I001, I002)
  - **Related specs**: F013, S003, S004
  - **Modified in steps**: P010
- [x] **W018**: `.knowledge/01-game-domain/02-move-rules.md`
  - **Action**: Create
  - **Purpose**: The rules page, every rule with its goldens
  - **Related specs**: F015, C008, Q014
  - **Modified in steps**: P012
- [x] **W019**: `.knowledge/01-game-domain/index.md`
  - **Action**: Modify
  - **Purpose**: Lists the new page
  - **Related specs**: F015
  - **Modified in steps**: P012
- [x] **W020**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter description mentions the move rules
  - **Related specs**: F015
  - **Modified in steps**: P012
- [x] **W021**: `.knowledge/01-game-domain/01-engine-vocabulary.md`
  - **Action**: Modify
  - **Purpose**: Points to the rules page where it mentions move generation
  - **Related specs**: C008
  - **Modified in steps**: P012
- [x] **W022**: `.knowledge/00-getting-started/02-repository-tour.md`
  - **Action**: Modify
  - **Purpose**: `contracts/fixtures/` arrives in M1
  - **Related specs**: C008
  - **Modified in steps**: P012
- [x] **W023**: `.knowledge/artifacts/tickets/BG-8/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P013
- [x] **W024**: `.knowledge/artifacts/tickets/BG-8/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step

## 5. Integration Points (G###)

- **G001-FAST-GENERATOR**: BG-9 is checked against the oracle and the goldens.
  - **Connects**: `movegen/reference.py`, BG-9's `legal_plays()`, `test_goldens.py`, `strategies.positions()`
  - **Contract**: A005, L002 (canonical plays), the generator list of the golden suite
  - **Implemented in**: P006, P008, P010
- **G002-PLAY-GRAPH**: BG-10's leaves use the key and the canonical play; its edges are `legal_moves`.
  - **Connects**: `keys.py`, `movegen/reference.py`, BG-10's graph module
  - **Contract**: A001, A002, L002
  - **Implemented in**: P002, P004, P006
- **G003-CODECS**: BG-11's Position ID encodes `position_key`.
  - **Connects**: `keys.py`, BG-11's `codecs.py`
  - **Contract**: A001, L003, Q006
  - **Implemented in**: P002
- **G004-DECIDER**: BG-12 applies recorded plays.
  - **Connects**: `apply_play`, BG-12's `match/`
  - **Contract**: A004, Q007
  - **Implemented in**: P005
- **G005-FRONTEND-FIXTURES**: BG-14's parser reads the golden file.
  - **Connects**: `contracts/fixtures/golden-positions.json`, `frontend/src/domain/board/board-fixtures.ts` (BG-14 branch)
  - **Contract**: M005, M006 (board fixture format version 1)
  - **Implemented in**: P010, P011
- **G006-DOCS-MIRROR**: the rules page in the docs site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder
  - **Implemented in**: P012

## 6. Testing Checkpoints (K###)

- [x] **K001-ERROR-AND-KEY**: The new error and the position key are complete.
  - **After step**: P002
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U004, U032, F008, F009
- [x] **K002-ORACLE**: The reference generator and its API pass.
  - **After step**: P007
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U005 to U021, F001 to F007, F010
- [x] **K003-PROPERTIES**: The properties pass, also at the `ci` profile.
  - **After step**: P009
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_movegen_properties.py --durations=12`
  - **Validates**: U022 to U031, S005, N003
- [x] **K004-GOLDENS**: The 61 goldens pass.
  - **After step**: P011
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: I001, I002, S003, S004
- [x] **K005-EVERYTHING**: The full check, the docs and the hooks pass.
  - **After step**: P013
  - **Run**: `make check`; `make docs`; `HYPOTHESIS_PROFILE=ci make test-backend`; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I003, I004, I005, S006, S007

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-8 commit after review, and stays unchecked here.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-8 commit after review).
  - **After step**: before P001
  - **Includes files**: W023, W024
  - **Message template**: `docs: add the BG-8 spec and plan (BG-8)`
- [x] **X002-ERROR-AND-KEY**: The illegal-move error and the position key (squashed into a single BG-8 commit after review).
  - **After step**: P002
  - **Includes files**: W001 to W004
  - **Message template**: `feat(engine): add the illegal-move error and the GNU Backgammon position key (BG-8)`
- [x] **X003-REFERENCE-GENERATOR**: The reference generator and its public API (squashed into a single BG-8 commit after review).
  - **After step**: P007
  - **Includes files**: W005 to W011
  - **Message template**: `feat(engine): add the reference move generator (BG-8)`
- [x] **X004-PROPERTIES**: The movegen properties and their strategies (squashed into a single BG-8 commit after review).
  - **After step**: P009
  - **Includes files**: W012, W013
  - **Message template**: `test(engine): add the move generation properties (BG-8)`
- [x] **X005-GOLDENS**: The shared fixture format and the golden positions (squashed into a single BG-8 commit after review).
  - **After step**: P011
  - **Includes files**: W014 to W017
  - **Message template**: `test(engine): add the hand-verified golden positions in contracts/fixtures (BG-8)`
- [x] **X006-DOCS**: The rules page and the index updates (squashed into a single BG-8 commit after review).
  - **After step**: P012
  - **Includes files**: W018 to W022
  - **Message template**: `docs: add the move rules page with its goldens (BG-8)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F015, through U001 to U032 and I001 to I005.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`, U020), N002 (review of `reference.py`), N003 (timings at K003 and K005), N004 (`make typecheck-backend`), N005 (doctests, ruff's docstring rules), N006 (`match=` in U010), N007 (the coverage gate), N008 (`contracts/README.md`, I002).
- **Edge cases:** E001 to E015, in the unit tests and the goldens listed per step.
- **Manual testing:** read the rendered "Move Rules" page once; re-derive a sample of goldens from their descriptions.
- **Acceptance criteria:** S001 to S007, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K004 each leave a green tree; once committed, the single BG-8 commit.
- **Revert procedure:** the change is additive. Reverting means deleting `keys.py`, `movegen/`, `contracts/`, the new test modules and the rules page, and restoring `errors.py`, the package `__init__.py`, `test_errors.py`, `test_package.py`, `strategies.py` and the edited knowledge pages from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **L006, Q012, T003 and U025.** The position strategy grew beyond the spec's first version: an explicit bar count instead of a bar "area", runner positions with the opponent's checkers in front of the runner, and a targeted `one_die_positions()` strategy (with `with_rolls()`) for the maximal-dice and higher-die properties. The spec was updated.
- **U032.** Two properties in `test_keys.py` (the decoder round trip, and the flip symmetry) rather than one; the spec was updated.
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- `--hypothesis-show-statistics` with `event()` labels showed that the first `positions()` reached the bar in 3% of the examples and never reached the case where only the lower die can move. An explicit bar count, runner positions and a targeted strategy raised every case to between about 6% and 40%. Without the statistics, the properties would have passed while barely testing the higher-die rule.
- The `ci` profile found a convention mismatch in a test helper, not in the oracle: `most_dice` did not apply the last-checker convention to a side that had already borne off everything. Running the `ci` profile locally before handing off pays.
- Writing the goldens before running the oracle on them, and then mutating a copy of the file to prove that the comparison can fail, keeps the golden suite meaningful: the oracle agreed with all 61 goldens at the first run, which is only reassuring if the suite can disagree.
- Building a `Board` for each finished branch costs little and turns every final position into a run-time conservation check.

## Key Decisions and Deviations From Plan

- **P001, P002 (re-exports).** Each new public name was re-exported from the package root in the step that added it, instead of all at once in P007: `test_package.py` checks that the package exports exactly its modules' names, so this kept every checkpoint green. P007 then added the `movegen` names.
- **P004 to P006.** `movegen/__init__.py` grew with each function, so every test file ran red before the code it tests existed.
- **P008.** See the first gap above (`positions()`, `one_die_positions()`, `with_rolls()`, `stacks()`).
- **P009.** `most_dice` treats a side with every checker already off as having played every die left, the same convention as the oracle's (found by the `ci` profile).
- **P010.** The loader has its own tests: a broken copy of the file must name the faulty field (another version, a bad id, a die out of range, a move that is not a pair).
- **P011.** The goldens were written as hand-derived plays in a scratch script that only checked the bookkeeping (15 checkers a side, no shared point, distinct expected positions) and formatted the JSON; the script never called the oracle and is not part of the repository. The JSON file is the source from now on.
- **P013.** Two docstrings of `reference.py` were sharpened (what makes two partial branches mergeable; the last-checker convention).
- No other deviation: the module layout, the names and the decisions are those of the spec.

## Validation Results

- **K001 (error and key):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 344 tests, 100% engine branch coverage. The key reproduces GNU Backgammon's starting Position ID (`4HPwATDgc/ABMA`).
- **K002 (oracle):** 413 tests in 2.3 s with `dev`; 100% engine branch coverage (466 statements, 122 branches). The canonical plays of the unit tests matched at the first run.
- **K003 (properties):** with `dev`, the 10 movegen properties run in about 1.5 s. With `ci` (2,000 examples each), the 12 new properties take about 34 s (about 3 s each). The first `ci` run failed in the test helper described above; after the fix, four `ci` runs passed (96,000 examples in all).
- **K004 (goldens):** the golden suite passes: 129 tests (61 goldens against the oracle, 61 sanity checks of the goldens, 3 file checks, 4 loader checks). The oracle agreed with all 61 goldens (170 plays) at the first run. A mutation check on a scratch copy caught a dropped play, an added play and a changed play.
- **K005 (everything):** `make check` passes (backend lint, types and tests; frontend lint, types and tests; context validation): 552 tests, 100% engine branch coverage. `make docs` passes, and a fresh build (`sphinx-build -W -E`) shows no warning; the "Move Rules" page and the API pages of `keys` and `movegen` render. `uv run pre-commit run --files` on all 24 created or changed files passes every hook. `HYPOTHESIS_PROFILE=ci make test-backend`, the command CI runs, passes in 96 s with 100% engine branch coverage (466 statements, 122 branches); it was about 31 s before this ticket, and the movegen properties take about 5 to 7 s each under coverage.
- **Test counts:** 552 in total, 217 of them new: 129 in the golden suite, 36 for single moves and applying them, 21 for whole plays, 12 properties (10 for move generation, 2 for the key), 4 key unit tests, 6 doctests, and 9 new cases in the error and package tests.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
