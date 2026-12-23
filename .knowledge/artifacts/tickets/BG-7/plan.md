# Implementation Plan: Engine value objects and invariants

**File:** `.knowledge/artifacts/tickets/BG-7/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-7/spec.md`
**Task ID:** BG-7
**Created:** 2026-12-23
**Status:** Completed (implementation); the commit points await the user's go-ahead

---

## Progress Summary

**Status:** Done. All 20 steps and the 5 checkpoints passed; at the user's request the 8 commit points (X001 to X008) were squashed into a single BG-7 commit
**Last Updated:** 2026-12-23
**Completed Steps:** 20 / 20

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-7-engine-value-objects` is checked out, stacked on `conf/BG-1-foundations` (M0).
- `uv sync` has been run; Hypothesis 6.177, pytest 9.2, coverage 7.18, mypy and ruff come from `uv.lock`. Nothing new is installed.
- The baseline is green: `make lint-backend`, `make typecheck-backend`, `make test-backend` and `make docs`.
- Another agent works on a frontend ticket in its own worktree: this plan does not touch `frontend/`.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q015 are decided in the spec.

**Risks (from spec R###)**
- **R001-TYPE-LOCK-IN**: keyword-only fields with defaults, decisions recorded (P015, P016).
- **R002-VALIDATION-IN-HOT-PATHS**: accepted for BG-7; BG-9 builds boards only at leaves.
- **R003-TEST-HELPER-IMPORTS**: `pythonpath` entry (P002), already proven in a scratch run.
- **R004-CI-RUNTIME**: measured at K003 and K004 with `HYPOTHESIS_PROFILE=ci`.
- **R005-DOCS-BUILD**: `make docs` at K005.
- **R006-COVERAGE-GATE-SCOPE**: the include pattern in P003.

## 1. Implementation Strategy

- **Sequencing.** Tooling first (profiles, doctests, the coverage gate, the CI profile), so every later step runs under the final rules. Then the engine modules from the leaves of the import graph upwards: errors, sides and point numbering; dice, moves and the cube; variants and the board; settings and state; the public API. Documentation last, once the API is fixed.
- **Test first.** Each engine step writes its test module first, watches it fail (import error or assertion), then writes the module until the tests, mypy and ruff pass.
- **Constraints.** The engine imports only the standard library (ADR-002); the board follows the GNUBG-style layout of the blueprint; the phases come from ADR-004; checker moves carry the fields of an ADR-003 edge.
- **Parallel work.** None: the steps share files (`__init__.py`, the strategies) and run in order.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-7/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-7, and BG-8 to BG-12 for context)
- ADRs: `ADR-001-toolchain-and-workspace.md`, `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`
- Blueprint: Component 1, Game Engine; PRD: FR-101, FR-112
- Existing code: `backend/engine/src/backgammon_engine/__init__.py`, `backend/engine/tests/test_package.py`, `docs/conf.py`

## 2. Requirements Traceability

- **F001-SIDE**: P006.
- **F002-POINT-NUMBERING**: P007.
- **F003-DICE**: P008.
- **F004-CHECKER-MOVE**, **F005-PLAY**: P009.
- **F006-CUBE**: P010.
- **F007-VARIANT-REGISTRY**: P011.
- **F008-BOARD**, **F009-STARTING-BOARD**: P012.
- **F010-FLIP**, **F011-PIP-COUNT**: P013; properties in P014.
- **F012-MATCH-SETTINGS**: P015.
- **F013-GAME-STATE**, **F014-MATCH-STATE**: P015 (`Score`), P016.
- **F015-ERROR-HIERARCHY**: P005.
- **F016-PUBLIC-API**: P017.
- **F017-HYPOTHESIS-PROFILES**: P001, P002; strategies in P014.
- **F018-COVERAGE-GATE**: P003, P004.
- **F019-KNOWLEDGE-DOCS**: P018, P019.
- **N001-PURITY**: K001 to K005 (`lint-imports`, `deptry`), P017 (no declared dependency).
- **N002-IMMUTABILITY**: every engine step; pinned by U023 in P017.
- **N003-TYPING**: `make typecheck-backend` at every step.
- **N004-DOCSTRINGS**: every engine step; doctests from P002.
- **N005-ACTIONABLE-ERRORS**: messages asserted with `match=` in the unit tests.
- **N006-FAST-TESTS**: timings recorded at K003 and K004.
- **N007-COVERAGE**: the gate from P003, checked at every checkpoint.
- **N008-BEHAVIOUR-LIGHT-DATACLASSES**: P012, P013 (functions, not methods).
- **E001 to E016**: unit tests in P007 to P016 (each step lists its edge cases).
- **Deferred:** move legality (BG-8, BG-9), the graph (BG-10), codecs (BG-11), the decider and its extra state fields (BG-12), the nightly workflow (BG-18).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every engine step starts with its tests (Y415). The unit tests are parametrised per invariant (Y404) and assert the exact error type and a fragment of its message (N005).
- **Properties.** Hypothesis properties for conservation, pip arithmetic and mirror symmetry (Y414) run over the shared strategies; the `ci` profile is exercised at K003 and K004.
- **Doctests.** Docstring examples run with the tests (Y413).
- **Checkpoints.** K001 after the tooling, K002 after the small value objects, K003 after the board and its properties, K004 after the state and the public API (the full backend gate), K005 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Tooling and test support

- [x] **P001-HYPOTHESIS-PROFILES**: Register the Hypothesis profiles and select one from the environment.
  - **Purpose**: Give the whole engine one place that sets the number of examples (S006).
  - **What to do**:
    1. Write `test_hypothesis_profiles.py`: `dev`, `ci` (2,000) and `nightly` (100,000) exist; the active settings match the profile named by `HYPOTHESIS_PROFILE`, or `dev` when unset.
    2. Run it and see it fail (the profiles do not exist).
    3. Write `conftest.py`: register the three profiles (Q011) and load `os.environ.get("HYPOTHESIS_PROFILE", "dev")`.
  - **Interface/contract notes**: profile names `dev`, `ci`, `nightly`; `ci` and `nightly` have `deadline=None` and `print_blob=True`.
  - **Implements**: F017, C011
  - **Files affected**:
    - **W001**: `backend/engine/tests/conftest.py` (create)
    - **W002**: `backend/engine/tests/test_hypothesis_profiles.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, PY108, PY400
    - **Avoids**: Z305, PZ201
  - **Dependencies**: none
  - **Validation**: U025; `uv run pytest backend/engine/tests/test_hypothesis_profiles.py`, then again with `HYPOTHESIS_PROFILE=ci` and `HYPOTHESIS_PROFILE=nightly`.

- [x] **P002-PYTEST-OPTIONS**: Let tests import the shared strategies, and run docstring examples.
  - **Purpose**: Make `strategies.py` importable under `--import-mode=importlib` (Q012) and run doctests (Q013).
  - **What to do**:
    1. Add `--doctest-modules` to `addopts` and `pythonpath = ["backend/engine/tests"]` to `[tool.pytest.ini_options]`, each with a short comment.
    2. Create `strategies.py` with its module docstring and the `sides` strategy, and use it from the profiles test to prove the import works.
    3. Run the whole backend suite: the existing tests and the package docstring are collected.
  - **Implements**: F017, C011, C012, N004
  - **Files affected**:
    - **W003**: `pyproject.toml` (modify)
    - **W004**: `backend/engine/tests/strategies.py` (create)
    - **W002**: `backend/engine/tests/test_hypothesis_profiles.py` (modify)
  - **Code quality**:
    - **Follows**: Y413, Y412
    - **Avoids**: Z308 (helpers stay in the tests folder)
  - **Dependencies**: P001
  - **Validation**: U026; `uv run pytest backend/engine -q`; `make typecheck-backend`.

- [x] **P003-ENGINE-COVERAGE-GATE**: Fail `make test-backend` when the engine is under 100% branch coverage.
  - **Purpose**: Enforce N007 and S008 locally and in CI, with the smallest Makefile change (Q014).
  - **What to do**:
    1. Add `uv run coverage report --include='*/backgammon_engine/*' --fail-under=100` after the pytest line of `test-backend`, and update its help text.
    2. Run `make test-backend` and confirm both reports print.
  - **Implements**: F018, C012
  - **Files affected**:
    - **W005**: `Makefile` (modify)
  - **Code quality**:
    - **Follows**: Y416
  - **Dependencies**: P002
  - **Validation**: `make test-backend` (the engine is at 100% at this point).

- [x] **P004-CI-PROFILE**: Run the backend tests with the `ci` profile in CI.
  - **Purpose**: 2,000 examples per property on every pull request (S006), as approved in the build plan (D003).
  - **What to do**: add `env: HYPOTHESIS_PROFILE: ci` to the `backend` job of `ci.yml`, with a comment pointing at the conftest.
  - **Implements**: F018, C012
  - **Files affected**:
    - **W006**: `.github/workflows/ci.yml` (modify)
  - **Code quality**:
    - **Follows**: Y102 (the profile is configuration, not code)
    - **Avoids**: Z305 (heavy runs stay in the nightly job, BG-18)
  - **Dependencies**: P001
  - **Validation**: `uv run check-yaml .github/workflows/ci.yml`; `HYPOTHESIS_PROFILE=ci make test-backend`.

### Work Package: Errors, sides and point numbering

- [x] **P005-ERROR-HIERARCHY**: Create the engine's exception hierarchy.
  - **Purpose**: One root for every deliberate engine error, with a class per kind of violation (F015).
  - **What to do**:
    1. Write `test_errors.py`: every error is an `EngineError`; the `Invalid*` errors are `ValueError`s; `UnknownVariantError` is a `LookupError`; the four acceptance-criteria errors sit under their parents.
    2. Write `errors.py` with the hierarchy of C001 and a docstring per class.
  - **Implements**: F015, C001
  - **Files affected**:
    - **W007**: `backend/engine/src/backgammon_engine/errors.py` (create)
    - **W008**: `backend/engine/tests/test_errors.py` (create)
  - **Code quality**:
    - **Follows**: PY501, PY507, PY400, PY401
    - **Avoids**: PY509
  - **Dependencies**: P002
  - **Validation**: U001; `uv run pytest backend/engine/tests/test_errors.py`; `make typecheck-backend`; `uv run ruff check backend`.

- [x] **P006-SIDE**: Create the `Side` enum.
  - **Purpose**: Name the two players and their opponents (F001, Q001).
  - **What to do**: write `test_side.py` (opponents, involution, parsing from values), then `side.py`.
  - **Interface/contract notes**: `Side.WHITE = "white"`, `Side.BLACK = "black"`, property `opponent`.
  - **Implements**: F001, C002, M001
  - **Files affected**:
    - **W009**: `backend/engine/src/backgammon_engine/side.py` (create)
    - **W010**: `backend/engine/tests/test_side.py` (create)
  - **Code quality**:
    - **Follows**: PY107, PY403
    - **Avoids**: Z108
  - **Dependencies**: P002
  - **Validation**: U002; `uv run pytest backend/engine/tests/test_side.py`; `make typecheck-backend`.

- [x] **P007-POINT-NUMBERING**: Create `points.py`: `Point`, the slot constants, `Counts`, `opposite` and `counts_from`.
  - **Purpose**: One definition of the 26-slot numbering for moves, variants and the board (F002, Q010).
  - **What to do**:
    1. Write `test_points.py`: `opposite` on 1, 6, 13 and 24, its involution over all 24 points, rejections of 0, 25, 26 and -1; `counts_from` places checkers, leaves other slots at 0, and rejects keys outside 0 to 25.
    2. Write `points.py` with doctest examples.
  - **Interface/contract notes**: A002, A003, V024, V025.
  - **Implements**: F002, C003, M002, E014, E016
  - **Files affected**:
    - **W011**: `backend/engine/src/backgammon_engine/points.py` (create)
    - **W012**: `backend/engine/tests/test_points.py` (create)
  - **Code quality**:
    - **Follows**: PY105, PY108, PY302, PY405, PY513
    - **Avoids**: Z108
  - **Dependencies**: P005
  - **Validation**: U003; `uv run pytest backend/engine/tests/test_points.py`; `make typecheck-backend`.

### Work Package: Dice, moves, plays and the cube

- [x] **P008-DICE**: Create `Dice`, `DieFace` and `DIE_FACES`.
  - **Purpose**: A roll as a value with faces 1 to 6 (F003, Q007).
  - **What to do**: write `test_dice.py` (every pair of faces, invalid faces for either die, `is_double`), then `dice.py`.
  - **Interface/contract notes**: `Dice(first, second)`, positional; V005.
  - **Implements**: F003, C004, M003
  - **Files affected**:
    - **W013**: `backend/engine/src/backgammon_engine/dice.py` (create)
    - **W014**: `backend/engine/tests/test_dice.py` (create)
  - **Code quality**:
    - **Follows**: PY107, PY301, PY127
    - **Avoids**: PZ214, PZ213
  - **Dependencies**: P005
  - **Validation**: U004; `uv run pytest backend/engine/tests/test_dice.py`; `make typecheck-backend`.

- [x] **P009-CHECKER-MOVE-AND-PLAY**: Create `CheckerMove`, `Play` and `MAX_MOVES_PER_PLAY`.
  - **Purpose**: One checker moved by one die, and the moves of a turn (F004, F005, Q008).
  - **What to do**:
    1. Write `test_play.py`: the valid moves of U005; one parametrised case per rule V006 to V010; the valid and invalid plays of U007.
    2. Write `play.py`, checking in the order of L004.
  - **Interface/contract notes**: `CheckerMove(*, from_point, to_point, die, hit=False)`; `Play(moves=())`; V006 to V012.
  - **Implements**: F004, F005, C005, M004, M005, E002, E003, E004, E005
  - **Files affected**:
    - **W015**: `backend/engine/src/backgammon_engine/play.py` (create)
    - **W016**: `backend/engine/tests/test_play.py` (create)
  - **Code quality**:
    - **Follows**: PY301, PY319, PY127, PY513, Y404
    - **Avoids**: Z108, PZ115
  - **Dependencies**: P007, P008
  - **Validation**: U005, U006, U007; `uv run pytest backend/engine/tests/test_play.py`; `make typecheck-backend`.

- [x] **P010-CUBE**: Create `Cube` and `is_valid_cube_value`.
  - **Purpose**: The doubling cube's value and owner (F006, Q005).
  - **What to do**: write `test_cube.py` (default, owned cubes, a centred cube at 2, invalid values, the predicate), then `cube.py`.
  - **Interface/contract notes**: `Cube(*, value=1, owner=None)`; `is_centred`; V013.
  - **Implements**: F006, C006, M006, E009
  - **Files affected**:
    - **W017**: `backend/engine/src/backgammon_engine/cube.py` (create)
    - **W018**: `backend/engine/tests/test_cube.py` (create)
  - **Code quality**:
    - **Follows**: PY301, PY110, PY302
    - **Avoids**: PZ214
  - **Dependencies**: P005, P006
  - **Validation**: U008; `uv run pytest backend/engine/tests/test_cube.py`; `make typecheck-backend`.

### Work Package: Variants and the board

- [x] **P011-VARIANTS**: Create `Variant`, `VariantName`, `STANDARD`, `VARIANTS` and `get_variant`.
  - **Purpose**: Variants as data, with only standard backgammon registered (F007, S004, Q015).
  - **What to do**:
    1. Write `test_variants.py`: the standard layout and checker count; one case per part of V014 and V015; a valid three-checker variant; the registry holds only `standard`, refuses changes, finds `standard` and rejects unknown names with the list of known ones.
    2. Write `variants.py`; build the standard layout with `counts_from`.
  - **Interface/contract notes**: A007; `start_layout` is excluded from the repr.
  - **Implements**: F007, C007, M007, E006, E015
  - **Files affected**:
    - **W019**: `backend/engine/src/backgammon_engine/variants.py` (create)
    - **W020**: `backend/engine/tests/test_variants.py` (create)
  - **Code quality**:
    - **Follows**: Y231, Y105, PY105, PY108
    - **Avoids**: PZ201, Z202
  - **Dependencies**: P007
  - **Validation**: U009, U010, U011; `uv run pytest backend/engine/tests/test_variants.py`; `make typecheck-backend`.

- [x] **P012-BOARD**: Create `Board`, `Board.counts` and `starting_board`.
  - **Purpose**: The GNUBG-style board with its four invariants (F008, F009, S002, S003, Q002, Q003).
  - **What to do**:
    1. Write the construction tests of `test_board.py`: the start position and `counts(side)`; the parametrised violations of U013; bar and off on both sides (U014); a three-checker variant (U015).
    2. Write `board.py` with the checks in the order of L001.
  - **Interface/contract notes**: `Board(*, white, black, variant=STANDARD)`; A008, A009; V001 to V004.
  - **Implements**: F008, F009, C008, M008, E001, E006, E013
  - **Files affected**:
    - **W021**: `backend/engine/src/backgammon_engine/board.py` (create)
    - **W022**: `backend/engine/tests/test_board.py` (create)
  - **Code quality**:
    - **Follows**: PY301, PY319, PY127, PY513, Y404
    - **Avoids**: PZ115, PZ214, Z108
  - **Dependencies**: P006, P011
  - **Validation**: U012 to U015; `uv run pytest backend/engine/tests/test_board.py`; `make typecheck-backend`.

- [x] **P013-FLIP-AND-PIP-COUNT**: Add `flip` and `pip_count` to `board.py`.
  - **Purpose**: The perspective flip and pip counts for both sides (F010, F011, S005).
  - **What to do**:
    1. Add the example tests of U016 and U017 to `test_board.py`.
    2. Write `flip` with `dataclasses.replace` (L002) and `pip_count` (L003), with doctest examples.
  - **Interface/contract notes**: A010, A011.
  - **Implements**: F010, F011, C008, E007, E008
  - **Files affected**:
    - **W021**: `backend/engine/src/backgammon_engine/board.py` (modify)
    - **W022**: `backend/engine/tests/test_board.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY312, PY405
    - **Avoids**: PZ115
  - **Dependencies**: P012
  - **Validation**: U016, U017; `uv run pytest backend/engine/tests/test_board.py`.

- [x] **P014-BOARD-PROPERTIES**: Write the strategies and the three families of properties.
  - **Purpose**: Check conservation, pip arithmetic and mirror symmetry over generated positions (S007, Y414).
  - **What to do**:
    1. Add `variants()`, `boards()`, `perturbed_counts()`, `relocations()` and `relocate` to `strategies.py`, following L005.
    2. Write `test_board_properties.py` with U027, U028 and U029.
    3. Run with the `dev` and `ci` profiles, and note the `ci` timing.
  - **Implements**: F010, F011, F017, C011, T004
  - **Files affected**:
    - **W004**: `backend/engine/tests/strategies.py` (modify)
    - **W023**: `backend/engine/tests/test_board_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y400
    - **Avoids**: Z300, Z305
  - **Dependencies**: P013
  - **Validation**: U027, U028, U029; `uv run pytest backend/engine/tests/test_board_properties.py`; the same with `HYPOTHESIS_PROFILE=ci`.

### Work Package: Match settings and state

- [x] **P015-SETTINGS-AND-SCORE**: Create `state.py` with `Phase`, `Score` and `MatchSettings`.
  - **Purpose**: The phases of ADR-004, the score, and validated match settings (F012, F014, Q006).
  - **What to do**:
    1. Write the first part of `test_state.py`: the six phases; `Score` defaults, `of(side)` and the negative-score rejection; valid matches (length 1 included) and money games; one case per rule V016 to V019.
    2. Write `Phase`, `Score` and `MatchSettings`.
  - **Interface/contract notes**: M009, M010, M011; V016 to V020.
  - **Implements**: F012, F014, C009, E012
  - **Files affected**:
    - **W024**: `backend/engine/src/backgammon_engine/state.py` (create)
    - **W025**: `backend/engine/tests/test_state.py` (create)
  - **Code quality**:
    - **Follows**: PY301, PY107, PY110, PY127
    - **Avoids**: Z202, PZ214
  - **Dependencies**: P010, P011
  - **Validation**: U018, U019; `uv run pytest backend/engine/tests/test_state.py`; `make typecheck-backend`.

- [x] **P016-GAME-AND-MATCH-STATE**: Add `GameState` and `MatchState`.
  - **Purpose**: A game and a match as values, with the dice-phase invariant (F013, F014, S003, Q004).
  - **What to do**:
    1. Add U020, U021 (every phase, with and without dice, and without a game) and U022 to `test_state.py`.
    2. Write `GameState` and `MatchState`, checking V021, then V022 and V023.
  - **Interface/contract notes**: M012, M013.
  - **Implements**: F013, F014, C009, E010, E011
  - **Files affected**:
    - **W024**: `backend/engine/src/backgammon_engine/state.py` (modify)
    - **W025**: `backend/engine/tests/test_state.py` (modify)
  - **Code quality**:
    - **Follows**: PY301, PY127, PY513, Y404
    - **Avoids**: PZ115, Z202
  - **Dependencies**: P012, P015
  - **Validation**: U020, U021, U022; `uv run pytest backend/engine/tests/test_state.py`; `make typecheck-backend`.

### Work Package: Public API and documentation

- [x] **P017-PUBLIC-API**: Re-export the public names from the package root.
  - **Purpose**: One import point for the engine, and tests that pin immutability and purity (F016, S001, S008).
  - **What to do**:
    1. Extend `test_package.py`: the nine ticket types import from the root; the root `__all__` is sorted and equals the union of the modules' `__all__` plus `__version__`; every value object is frozen and slotted (U023); the distribution has no requirements.
    2. Rewrite `__init__.py` with explicit imports, the sorted `__all__` and a doctest example.
  - **Implements**: F016, C010, N001, N002
  - **Files affected**:
    - **W026**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W027**: `backend/engine/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202, PY405
    - **Avoids**: Z101
  - **Dependencies**: P005 to P016
  - **Validation**: U023, U024, U026; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

- [x] **P018-KNOWLEDGE-CHAPTER**: Write the game-domain chapter.
  - **Purpose**: Explain the vocabulary, the board representation and the invariants (F019, S009).
  - **What to do**:
    1. Create `.knowledge/01-game-domain/index.md` in the AGENTS.md format.
    2. Write `01-engine-vocabulary.md`: the value objects, pip numbers and the 26 slots, flipping, pip counts, the invariants and their errors, variants, match state and phases, and how the properties run. One H1, no skipped level, no link outside the folder.
    3. Add the chapter to `.knowledge/index.md`.
  - **Implements**: F019, C013
  - **Files affected**:
    - **W028**: `.knowledge/01-game-domain/index.md` (create)
    - **W029**: `.knowledge/01-game-domain/01-engine-vocabulary.md` (create)
    - **W030**: `.knowledge/index.md` (modify)
  - **Code quality**:
    - **Follows**: PY400 (the terms match the docstrings), Y107
  - **Dependencies**: P017
  - **Validation**: `uv run pre-commit run --files` on the three files; review against `.claude/rules/knowledge-docs.md`.

- [x] **P019-DOCS-SITE**: Mirror the chapter into the docs site and keep the guides in sync.
  - **Purpose**: Publish the chapter as "Game domain" and keep the rules and guides accurate (F019, S009).
  - **What to do**:
    1. Add `(KNOWLEDGE_DIR / "01-game-domain", "game-domain", "Game domain")` to `MIRRORED_SECTIONS` and mention the chapter in the module docstring of `docs/conf.py`.
    2. Add a "Game domain" toctree to `docs/index.md` between "Getting started" and "Architecture".
    3. List the chapter among the mirrored folders in `.claude/rules/knowledge-docs.md` and `AGENTS.md`; describe the two coverage gates and the Hypothesis profiles in `03-daily-workflow.md`.
  - **Implements**: F019, C013
  - **Files affected**:
    - **W031**: `docs/conf.py` (modify)
    - **W032**: `docs/index.md` (modify)
    - **W033**: `.claude/rules/knowledge-docs.md` (modify)
    - **W034**: `AGENTS.md` (modify)
    - **W035**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify)
  - **Code quality**:
    - **Follows**: Y107 (one source for each page)
  - **Dependencies**: P018
  - **Validation**: I002; `make docs`.

- [x] **P020-FINAL-VALIDATION**: Run every gate and record the results.
  - **Purpose**: Prove S001 to S009 and leave the work ready for review.
  - **What to do**:
    1. `make check`, `make docs`, and `uv run pre-commit run --files` with every created or changed file.
    2. `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine` with the timing; `uv run pytest backend/engine --cov --cov-branch` for the engine's coverage.
    3. Record the results below; update the progress summary and the spec status.
  - **Implements**: S001 to S009, I001 to I003
  - **Files affected**:
    - **W036**: `.knowledge/artifacts/tickets/BG-7/plan.md` (modify)
    - **W037**: `.knowledge/artifacts/tickets/BG-7/spec.md` (modify, status only)
  - **Code quality**:
    - **Follows**: Y415, Y416
  - **Dependencies**: P001 to P019
  - **Validation**: I001, I002, I003.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/tests/conftest.py`
  - **Action**: Create
  - **Purpose**: Hypothesis profiles selected by `HYPOTHESIS_PROFILE`
  - **Related specs**: F017, C011, Q011
  - **Modified in steps**: P001
- [x] **W002**: `backend/engine/tests/test_hypothesis_profiles.py`
  - **Action**: Create
  - **Purpose**: Pins the profiles and the selection (U025)
  - **Related specs**: F017, S006
  - **Modified in steps**: P001, P002
- [x] **W003**: `pyproject.toml`
  - **Action**: Modify
  - **Purpose**: `--doctest-modules` and the `pythonpath` entry for the engine's test helpers
  - **Related specs**: C012, Q012, Q013
  - **Modified in steps**: P002
- [x] **W004**: `backend/engine/tests/strategies.py`
  - **Action**: Create
  - **Purpose**: Reusable Hypothesis strategies and the `relocate` helper
  - **Related specs**: C011, L005, T004
  - **Modified in steps**: P002, P014
- [x] **W005**: `Makefile`
  - **Action**: Modify
  - **Purpose**: The engine's 100% branch-coverage gate in `test-backend`
  - **Related specs**: F018, Q014
  - **Modified in steps**: P003
- [x] **W006**: `.github/workflows/ci.yml`
  - **Action**: Modify
  - **Purpose**: `HYPOTHESIS_PROFILE: ci` for the backend job
  - **Related specs**: F018, D003
  - **Modified in steps**: P004
- [x] **W007**: `backend/engine/src/backgammon_engine/errors.py`
  - **Action**: Create
  - **Purpose**: The exception hierarchy
  - **Related specs**: C001, F015, Q009
  - **Modified in steps**: P005
- [x] **W008**: `backend/engine/tests/test_errors.py`
  - **Action**: Create
  - **Purpose**: U001
  - **Related specs**: F015
  - **Modified in steps**: P005
- [x] **W009**: `backend/engine/src/backgammon_engine/side.py`
  - **Action**: Create
  - **Purpose**: `Side`
  - **Related specs**: C002, M001, Q001
  - **Modified in steps**: P006
- [x] **W010**: `backend/engine/tests/test_side.py`
  - **Action**: Create
  - **Purpose**: U002
  - **Related specs**: F001
  - **Modified in steps**: P006
- [x] **W011**: `backend/engine/src/backgammon_engine/points.py`
  - **Action**: Create
  - **Purpose**: Point numbering, `opposite`, `counts_from`
  - **Related specs**: C003, M002, A002, A003
  - **Modified in steps**: P007
- [x] **W012**: `backend/engine/tests/test_points.py`
  - **Action**: Create
  - **Purpose**: U003
  - **Related specs**: F002, E014, E016
  - **Modified in steps**: P007
- [x] **W013**: `backend/engine/src/backgammon_engine/dice.py`
  - **Action**: Create
  - **Purpose**: `Dice`, `DieFace`, `DIE_FACES`
  - **Related specs**: C004, M003, Q007
  - **Modified in steps**: P008
- [x] **W014**: `backend/engine/tests/test_dice.py`
  - **Action**: Create
  - **Purpose**: U004
  - **Related specs**: F003
  - **Modified in steps**: P008
- [x] **W015**: `backend/engine/src/backgammon_engine/play.py`
  - **Action**: Create
  - **Purpose**: `CheckerMove`, `Play`
  - **Related specs**: C005, M004, M005, L004, Q008
  - **Modified in steps**: P009
- [x] **W016**: `backend/engine/tests/test_play.py`
  - **Action**: Create
  - **Purpose**: U005, U006, U007
  - **Related specs**: F004, F005
  - **Modified in steps**: P009
- [x] **W017**: `backend/engine/src/backgammon_engine/cube.py`
  - **Action**: Create
  - **Purpose**: `Cube`, `is_valid_cube_value`
  - **Related specs**: C006, M006, Q005
  - **Modified in steps**: P010
- [x] **W018**: `backend/engine/tests/test_cube.py`
  - **Action**: Create
  - **Purpose**: U008
  - **Related specs**: F006, E009
  - **Modified in steps**: P010
- [x] **W019**: `backend/engine/src/backgammon_engine/variants.py`
  - **Action**: Create
  - **Purpose**: `Variant`, `STANDARD`, the registry
  - **Related specs**: C007, M007, Q015
  - **Modified in steps**: P011
- [x] **W020**: `backend/engine/tests/test_variants.py`
  - **Action**: Create
  - **Purpose**: U009, U010, U011
  - **Related specs**: F007, S004
  - **Modified in steps**: P011
- [x] **W021**: `backend/engine/src/backgammon_engine/board.py`
  - **Action**: Create
  - **Purpose**: `Board`, `starting_board`, `flip`, `pip_count`
  - **Related specs**: C008, M008, L001, L002, L003, Q002, Q003
  - **Modified in steps**: P012, P013
- [x] **W022**: `backend/engine/tests/test_board.py`
  - **Action**: Create
  - **Purpose**: U012 to U017
  - **Related specs**: F008 to F011
  - **Modified in steps**: P012, P013
- [x] **W023**: `backend/engine/tests/test_board_properties.py`
  - **Action**: Create
  - **Purpose**: U027, U028, U029
  - **Related specs**: S007
  - **Modified in steps**: P014
- [x] **W024**: `backend/engine/src/backgammon_engine/state.py`
  - **Action**: Create
  - **Purpose**: `Phase`, `Score`, `MatchSettings`, `GameState`, `MatchState`
  - **Related specs**: C009, M009 to M013, Q004, Q006
  - **Modified in steps**: P015, P016
- [x] **W025**: `backend/engine/tests/test_state.py`
  - **Action**: Create
  - **Purpose**: U018 to U022
  - **Related specs**: F012 to F014
  - **Modified in steps**: P015, P016
- [x] **W026**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: The public API
  - **Related specs**: C010, F016
  - **Modified in steps**: P017
- [x] **W027**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: U023, U024
  - **Related specs**: S001, S008
  - **Modified in steps**: P017
- [x] **W028**: `.knowledge/01-game-domain/index.md`
  - **Action**: Create
  - **Purpose**: Chapter index
  - **Related specs**: F019, C013
  - **Modified in steps**: P018
- [x] **W029**: `.knowledge/01-game-domain/01-engine-vocabulary.md`
  - **Action**: Create
  - **Purpose**: The engine vocabulary page
  - **Related specs**: F019, C013
  - **Modified in steps**: P018
- [x] **W030**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: List the new chapter
  - **Related specs**: F019
  - **Modified in steps**: P018
- [x] **W031**: `docs/conf.py`
  - **Action**: Modify
  - **Purpose**: Mirror the chapter as "Game domain"
  - **Related specs**: F019
  - **Modified in steps**: P019
- [x] **W032**: `docs/index.md`
  - **Action**: Modify
  - **Purpose**: The "Game domain" toctree
  - **Related specs**: F019
  - **Modified in steps**: P019
- [x] **W033**: `.claude/rules/knowledge-docs.md`
  - **Action**: Modify
  - **Purpose**: List the chapter among the mirrored folders
  - **Related specs**: C013
  - **Modified in steps**: P019
- [x] **W034**: `AGENTS.md`
  - **Action**: Modify
  - **Purpose**: List the chapter among the mirrored pages
  - **Related specs**: C013
  - **Modified in steps**: P019
- [x] **W035**: `.knowledge/00-getting-started/03-daily-workflow.md`
  - **Action**: Modify
  - **Purpose**: The two coverage gates and the Hypothesis profiles
  - **Related specs**: F017, F018
  - **Modified in steps**: P019
- [x] **W036**: `.knowledge/artifacts/tickets/BG-7/plan.md`
  - **Action**: Modify
  - **Purpose**: Progress, deviations and validation results
  - **Related specs**: all
  - **Modified in steps**: every step, P020
- [x] **W037**: `.knowledge/artifacts/tickets/BG-7/spec.md`
  - **Action**: Modify
  - **Purpose**: Status
  - **Related specs**: all
  - **Modified in steps**: P020

## 5. Integration Points (G###)

- **G001-DOWNSTREAM-ENGINE-TICKETS**: the value objects are the vocabulary of BG-8 to BG-12.
  - **Connects**: `board`, `play`, `dice`, `state` and the movegen, graph, codec and decider modules to come
  - **Contract**: A008 to A011, M004, M005, M013
  - **Implemented in**: P012, P013, P009, P016
- **G002-TEST-INFRASTRUCTURE**: the profiles and strategies used by every later engine test, and by BG-18's nightly job.
  - **Connects**: `conftest.py`, `strategies.py`, `ci.yml`, the nightly workflow (BG-18)
  - **Contract**: the `HYPOTHESIS_PROFILE` values `dev`, `ci`, `nightly`
  - **Implemented in**: P001, P002, P004, P014
- **G003-DOCS-MIRROR**: the knowledge chapter and the Sphinx site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`, `docs/index.md`
  - **Contract**: one H1, no skipped heading level, links only inside the folder
  - **Implemented in**: P018, P019

## 6. Testing Checkpoints (K###)

- [x] **K001-TOOLING**: The test tooling works before any engine code.
  - **After step**: P004
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine`; `make typecheck-backend`; `uv run check-yaml .github/workflows/ci.yml`
  - **Validates**: U025, U026, F017, F018
- [x] **K002-SMALL-VALUE-OBJECTS**: Errors, sides, points, dice, moves, plays and the cube are complete.
  - **After step**: P010
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U008, F001 to F006, F015
- [x] **K003-BOARD**: The board, its operations and its properties pass, also at the CI profile.
  - **After step**: P014
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_board_properties.py --durations=5`
  - **Validates**: U009 to U017, U027 to U029, S002, S004, S005, S007
- [x] **K004-BACKEND-COMPLETE**: The whole engine passes the backend gates.
  - **After step**: P017
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `HYPOTHESIS_PROFILE=ci make test-backend`
  - **Validates**: U018 to U026, S001, S003, S006, S008
- [x] **K005-EVERYTHING**: The full check, the docs and the hooks pass.
  - **After step**: P020
  - **Run**: `make check`; `make docs`; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I001, I002, I003, S009

## 7. Commit Points (X###)

Every commit point is left unchecked: committing awaits the user's go-ahead.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into the single BG-7 commit, as the user chose).
  - **After step**: before P001
  - **Includes files**: spec and plan (W036, W037)
  - **Message template**: `docs: add the BG-7 spec and plan (BG-7)`
- [x] **X002-TEST-TOOLING**: Hypothesis profiles, doctests and the engine coverage gate (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P003
  - **Includes files**: W001, W002, W003, W004 (as of P002), W005
  - **Message template**: `build: add Hypothesis profiles, doctests and the engine's 100% coverage gate (BG-7)`
- [x] **X003-CI-PROFILE**: The CI profile (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P004
  - **Includes files**: W006
  - **Message template**: `ci: run the backend tests with the ci Hypothesis profile (BG-7)`
- [x] **X004-ENGINE-PRIMITIVES**: Errors, sides and point numbering (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P007
  - **Includes files**: W007 to W012
  - **Message template**: `feat(engine): add the error hierarchy, sides and point numbering (BG-7)`
- [x] **X005-DICE-MOVES-CUBE**: Dice, checker moves, plays and the cube (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P010
  - **Includes files**: W013 to W018
  - **Message template**: `feat(engine): add dice, checker moves, plays and the cube (BG-7)`
- [x] **X006-VARIANTS-AND-BOARD**: Variants, the board, flip, pip counts and the properties (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P014
  - **Includes files**: W004 (strategies), W019 to W023
  - **Message template**: `feat(engine): add variants and the board with flip and pip counts (BG-7)`
- [x] **X007-STATE-AND-API**: Match settings, game and match state, and the public API (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P017
  - **Includes files**: W024 to W027
  - **Message template**: `feat(engine): add match settings and state, and export the value objects (BG-7)`
- [x] **X008-DOCS**: The game-domain chapter and its mirror (squashed into the single BG-7 commit, as the user chose).
  - **After step**: P019
  - **Includes files**: W028 to W035
  - **Message template**: `docs: add the game-domain chapter and mirror it into the docs site (BG-7)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F019, through U001 to U029 and I001 to I003.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`, U024), N002 (U023), N003 (`make typecheck-backend`), N004 (doctests, ruff's docstring rules), N005 (`match=` assertions), N006 (timings at K003 and K004), N007 (the coverage gate), N008 (review of the dataclasses).
- **Edge cases:** E001 to E016, in the unit tests listed per step.
- **Manual testing:** none; read the rendered "Game domain" page in `docs/_build/html` once.
- **Acceptance criteria:** S001 to S009, mapped to the ticket's acceptance criteria and Definition of Done.

## 9. Rollback Plan

- **Safe stop points:** X002 to X008 once committed; before that, every checkpoint (K001 to K004) leaves a green tree.
- **Revert procedure:** the change is additive. Reverting means deleting the new engine modules and tests, the chapter, and restoring `__init__.py`, `test_package.py`, `pyproject.toml`, `Makefile`, `ci.yml`, `docs/conf.py`, `docs/index.md`, `.knowledge/index.md`, the rules file, `AGENTS.md` and the daily-workflow page from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **S008 wording.** The ticket says `uv run pytest backend/engine` reports the coverage; pytest only measures coverage with `--cov`, so the spec gained Q016 (coverage stays opt-in; `make test-backend` and `--cov` report it).
- **T002.** The hand-built mid-game position is a realistic one (White just hit: a checker on the bar and a blot on its 5-point), so its pip counts are 160 and 166; the spec was updated.
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- Hypothesis favours the first entries of `sampled_from`. With slot 0 (off) first, about a quarter of the drawn checkers ended up borne off and up to 27% of the examples were rejected; ordering the slots points first cut rejections to 6% or less and raised the share of hits and shared points.
- In zsh, an unquoted `$FILES` is not split into words, so `pre-commit run --files $FILES` silently checks nothing; pipe the list through `xargs` instead.
- Under `--import-mode=importlib`, a test helper module needs an explicit `pythonpath` entry; a scratch run before the spec confirmed it, together with sphinx-autoapi's handling of PEP 695 aliases.

## Key Decisions and Deviations From Plan

- **P001.** An empty `HYPOTHESIS_PROFILE` also selects `dev`, not only an unset one, so a workflow that passes an empty input still runs; the profile test mirrors the rule (spec Q011 updated).
- **P002.** `strategies.py` started as a docstring-only module: its strategies need engine types that only existed from P006 on, and `--doctest-modules` imports every module, so a strategy importing a missing type would have broken collection. The strategies arrived with their first users in P014.
- **P014.** Besides the planned properties, a fourth mirror property checks that the opponent's mirrored move on the flipped board gives the flipped result, and the strategies gained `slots`, `spread` and `with_counts` (spec U029 and T004 updated). Adding or removing a checker draws its slot with `st.data()` instead of filtering with `assume`.
- **P017.** `__all__` is kept sorted by ruff (RUF022) rather than by a test.
- No other deviation: the module layout, the field names and the error classes are those of the spec.

## Validation Results

- **K001 (tooling):** the profile tests pass with the variable unset, empty, `ci` and `nightly`, and fail loudly for an unknown name; `make test-backend` runs both coverage reports; a report over a pattern that matches nothing fails ("No data to report").
- **K002 (small value objects):** `make lint-backend` (ruff, format, import contract kept, deptry clean), `make typecheck-backend` and `make test-backend` pass; 186 tests, 100% engine branch coverage.
- **K003 (board):** 256 tests in 1.9 s with `dev`; the 10 properties take about 18 s with `ci` (about 2 s each at 2,000 examples); 100% branch coverage.
- **K004 (backend complete):** 335 tests in 1.9 s with `dev` and 31 s with `HYPOTHESIS_PROFILE=ci make test-backend`; 100% engine branch coverage (312 statements, 78 branches, every module at 100%). A run of only `test_side.py` makes the engine gate fail ("total of 53 is less than fail-under=100"), which shows the gate works.
- **K005 (everything):** `make check` passes (backend lint, types and tests; frontend lint, types and tests; context validation). `make docs` passes, and a fresh build (`sphinx-build -W -E`) shows no warning; the "Game domain" chapter and the API pages of the nine new modules render. `uv run pre-commit run --files` on all 37 created or changed files passes every hook.
- **Test counts:** 335 in total: 306 unit cases from 90 test functions (parametrised), 10 Hypothesis properties and 19 doctests.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
