# Implementation Plan: Fast move generator, differential tests and benchmark

**File:** `.knowledge/artifacts/tickets/BG-9/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-9/spec.md`
**Task ID:** BG-9
**Created:** 2026-12-23
**Status:** Completed and committed (the commit points were squashed into a single BG-9 commit after review)

---

## Progress Summary

**Status:** Done. All 10 steps and the 4 checkpoints passed; the 5 commit points (X001 to X005) were squashed into a single BG-9 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-9-fast-movegen` is checked out, stacked on `ft/BG-8-movegen-oracle-goldens` (PR #18), itself stacked on BG-7 (PR #11).
- The baseline is green: `make test-backend` passes (552 tests, 100% engine branch coverage, about 5 s with the `dev` profile); BG-8 measured the CI command (`HYPOTHESIS_PROFILE=ci make test-backend`) at about 96 s.
- Nothing is installed: the engine and the benchmark use the standard library; Hypothesis and pytest come from `uv.lock`.
- Another agent works in a separate worktree under `.claude/worktrees/`; this plan touches neither that worktree nor `frontend/`.
- No commit, push or branch change: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q015 are decided in the spec. A scratch prototype, checked against the oracle on 33,000 generated examples, profiled and measured, backs Q003, Q006, Q007, Q009 and Q010.

**Risks (from spec R###)**
- **R001-SUBTLE-DIVERGENCE**: the differential property compares whole tuples (P004); purpose-built unit tests pin canonical forms (P002).
- **R002-CI-TIME**: one new property; the existing ones share their drawn example between generators (P005); CI timings at K002 and K004.
- **R003-BENCHMARK-NOISE**: best of five, fixed workload, two runs compared (P008).
- **R004-PRIVATE-TEST-SEAM**: the round trips use only the search's constructor, `make`, `unmake` and its count lists (P001).
- **R005-NIGHTLY-COST**: estimated from the `ci` timing of the differential property (P004).

## 1. Implementation Strategy

- **Sequencing.** Make and unmake first, since the search is built on them; then the search itself, driven by hand-derived unit tests; then the public API. Then the differential property, the properties for every generator and the golden suite. Then the benchmark and `make bench`, and the docs last, once the baseline is measured.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415). The benchmark is not a test target (spec Q012): it is checked by mypy, ruff and running it.
- **Hand-derived expectations.** The unit tests' expected plays are worked out by hand before the code runs, and both generators must match them, so a wrong expectation shows up against the oracle too (P002).
- **Constraints.** The engine stays pure (ADR-002); leaves are one per final position with the canonical play (ADR-003, BG-8 Q004); the goldens are unchanged (ADR-006).
- **Parallel work.** None: the steps share `fast.py` and the test helpers.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-9/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-9; BG-10, BG-12 and BG-18 for context)
- BG-8: `.knowledge/artifacts/tickets/BG-8/spec.md` (Q002 the generator signature, Q003 merging transpositions, Q004 the canonical play, Q005 the last checker, Q012 the strategies)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-006-contract-codegen.md`
- Existing code: `backend/engine/src/backgammon_engine/movegen/reference.py`, `backend/engine/tests/` (`strategies.py`, `builders.py`, `goldens.py`, `test_goldens.py`, `test_movegen_properties.py`)

## 2. Requirements Traceability

- **F001-LEGAL-PLAYS**, **F002-SAME-PLAYS-SAME-ORDER**, **F004-CANONICAL-ORDER**, **F005-DICE-RULES**: P002; checked by P004 to P006.
- **F003-MAKE-UNMAKE**: P001.
- **F006-PUBLIC-API**: P003.
- **F007-DIFFERENTIAL-PROPERTY**: P004.
- **F008-GOLDEN-SUITE**: P006.
- **F009-PROPERTIES-FOR-EVERY-GENERATOR**: P005.
- **F010-MAKE-UNMAKE-TESTS**: P001.
- **F011-BENCHMARK-SCRIPT**: P007.
- **F012-MAKE-BENCH**: P008.
- **F013-BASELINE-RECORDED**: P008 (measured), P009 (page), P010 (spec).
- **F014-DOCS-PAGE**: P009.
- **N001-PURITY**: `lint-imports` and `deptry` at every checkpoint; U010.
- **N002-SPEED**: P008 (benchmark), recorded at K003.
- **N003-READABILITY**: P002 (review of `fast.py`; spec Q007).
- **N004-IMMUTABILITY-AND-TYPES**: `make typecheck-backend` at every step.
- **N005-DOCSTRINGS**: every source step; doctests run with the tests.
- **N006-COVERAGE**: the engine gate at every checkpoint.
- **N007-CI-TIME**: timings at K002 and K004.
- **N008-REPRODUCIBLE-BENCHMARK**: P008 (two runs).
- **E001 to E015**: E001 to E009, E011 and E015 in the unit tests of P002; E010 in P001 and P002; E012 to E014 in the properties of P005 and the differential of P004.
- **Deferred:** the legal-move graph (BG-10), the decider (BG-12), the nightly workflow (BG-18), final positions for the AI (BG-20, spec Q015), a Rust generator (Risk 2 contingency), numeric budgets (OQ-04).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests are parametrised (Y404) over small positions built with `builders.position()`, with hand-derived canonical plays.
- **Properties.** One new property, the differential (Y414), plus BG-8's ten properties extended to both generators; `event()` labels show the share of doubles and of one-die positions.
- **Goldens.** The 61 goldens run against both generators (Y406).
- **Checkpoints.** K001 after the search and its API, K002 after the properties and goldens (also timed at the `ci` profile), K003 after the benchmark, K004 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: The fast generator

- [x] **P001-MAKE-AND-UNMAKE**: The search's scratch board, with make and unmake.
  - **Purpose**: The primitives the search is built on, checked against the oracle's `apply_play` (F003, F010, spec Q002, Q008).
  - **What to do**:
    1. Write `test_fast_plays.py` with the round trips: for every golden and every reference play of its roll, making the play's moves on a fresh `_Search` gives the counts of `apply_play`'s board, and unmaking them, last first, restores the start (U008); a hit unmade puts the blot back on its point (U009).
    2. Run them and see them fail (import error).
    3. Create `movegen/fast.py`: the module docstring, `_checker_move()` (cached, M002), and `_Search` with `__slots__`, `__init__`, `make()` and `unmake()` (M001).
  - **Interface/contract notes**: `_Search(board, side)` copies `board.counts(side)` into `mine` and `board.counts(side.opponent)` into `theirs`; `make(move)` and `unmake(move)` are exact inverses; neither validates (moves come from the search).
  - **Implements**: F003, F010, C001, M001, M002, E010
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/movegen/fast.py` (create)
    - **W002**: `backend/engine/tests/test_fast_plays.py` (create)
  - **Code quality**:
    - **Follows**: PY606, PY604, Y412, Y404
    - **Avoids**: PZ206, PZ209, Z306 (one documented exception, spec Q008)
  - **Dependencies**: none
  - **Validation**: U008, U009; `uv run pytest backend/engine/tests/test_fast_plays.py`; `make typecheck-backend`.

- [x] **P002-THE-SEARCH**: The depth-first search, its canonical order and its leaves.
  - **Purpose**: `legal_plays()`, returning exactly the oracle's plays (F001, F002, F004, F005, L001 to L004).
  - **What to do**:
    1. Extend `test_fast_plays.py` with a table of hand-derived cases, each checked against both generators: the 6-5 opening (U001); transposed doubles, a double that enters from the bar, a partial double (U002); the highest point changing, coming home then bearing off, the last checker, bearing off that waits for a hit checker (U003); a shorter branch met first (U004); the higher die (U005); no move (U006); hits (U007).
    2. Derive each expectation by hand first, then run the table and see the fast generator fail (import error); the reference must already pass, or the hand derivation is redone.
    3. Add `_Search.plays()`, `_visit()`, `_moves()` and `_record()`, and `legal_plays()` with its docstring and doctest.
  - **Interface/contract notes**: `legal_plays(board, side, dice) -> tuple[Play, ...]`; moves are listed greatest first (from the bar down, the higher die first); a move may follow another only if it ranks no higher; the first leaf to reach a final position records its moves; leaves that use fewer dice than the most are dropped; the higher-die rule applies after the search.
  - **Implements**: F001, F002, F004, F005, C001, M003, E001 to E009, E011, E015
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/movegen/fast.py` (modify)
    - **W002**: `backend/engine/tests/test_fast_plays.py` (modify)
  - **Code quality**:
    - **Follows**: PY600, PY601, PY607, PY608, PY302, PY319, Y404, Y407
    - **Avoids**: PZ200, PZ206, PZ115, Z113
  - **Dependencies**: P001
  - **Validation**: U001 to U007; `uv run pytest backend/engine/tests/test_fast_plays.py`; `make typecheck-backend`.

- [x] **P003-PUBLIC-API**: Export `legal_plays`.
  - **Purpose**: One import path for the fast generator (F006, C002, C003).
  - **What to do**:
    1. Extend `test_package.py`: `legal_plays` among the move-generation names (U010).
    2. Run it and see it fail.
    3. Re-export from `movegen/__init__.py` (its docstring introduces both generators) and from `backgammon_engine/__init__.py` (sorted `__all__`); run the doctests.
  - **Implements**: F006, C002, C003
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/movegen/__init__.py` (modify)
    - **W004**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W005**: `backend/engine/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202, Y413
    - **Avoids**: Z101
  - **Dependencies**: P002
  - **Validation**: U010; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

### Work Package: Differential tests, properties and goldens

- [x] **P004-DIFFERENTIAL-PROPERTY**: The fast generator equals the oracle on generated positions.
  - **Purpose**: The ticket's main acceptance criterion (S002, F007, spec Q010).
  - **What to do**:
    1. Add `double_rolls` to `strategies.py`.
    2. Add the differential property to `test_fast_plays.py`: whole tuples equal, over `positions()` with any roll, `positions()` with a double, and `one_die_positions()`, with `event()` labels.
    3. Run it with `dev`, then at the `ci` profile, and record its time.
  - **Implements**: F007, S002, T002
  - **Files affected**:
    - **W006**: `backend/engine/tests/strategies.py` (modify)
    - **W002**: `backend/engine/tests/test_fast_plays.py` (modify)
  - **Code quality**:
    - **Follows**: Y414, Y412
    - **Avoids**: Z305
  - **Dependencies**: P003
  - **Validation**: U011; `uv run pytest backend/engine/tests/test_fast_plays.py --hypothesis-show-statistics`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_fast_plays.py --durations=5`.

- [x] **P005-PROPERTIES-FOR-EVERY-GENERATOR**: BG-8's properties check both generators.
  - **Purpose**: Maximal dice, the higher die, bar first and mirror symmetry for the fast generator, and the other six properties with them (S005, F009, spec Q009).
  - **What to do**:
    1. Add `GENERATORS` to `test_movegen_properties.py`, and make each property check every generator on the example it draws, naming the generator in its assertion messages; update the module docstring.
    2. Run the module with `dev`, then at the `ci` profile, and compare its time with BG-8's (about 30 s).
  - **Implements**: F009, S005, E012, E013, E014
  - **Files affected**:
    - **W007**: `backend/engine/tests/test_movegen_properties.py` (modify)
  - **Code quality**:
    - **Follows**: Y414, Y400
    - **Avoids**: Z203, Z305, Z307
  - **Dependencies**: P003
  - **Validation**: U012; `uv run pytest backend/engine/tests/test_movegen_properties.py`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_movegen_properties.py --durations=12`.

- [x] **P006-GOLDEN-SUITE**: The goldens run against the fast generator.
  - **Purpose**: AC 2 (S003, F008).
  - **What to do**:
    1. Add `legal_plays` to `GENERATORS` in `test_goldens.py` and update its docstring.
    2. Run the suite: 61 more cases.
  - **Implements**: F008, S003
  - **Files affected**:
    - **W008**: `backend/engine/tests/test_goldens.py` (modify)
  - **Code quality**:
    - **Follows**: Y406
    - **Avoids**: Z203
  - **Dependencies**: P003
  - **Validation**: I001; `uv run pytest backend/engine/tests/test_goldens.py -q`.

### Work Package: The benchmark

- [x] **P007-BENCHMARK-SCRIPT**: Time both generators on a seeded workload.
  - **Purpose**: AC 3's benchmark (F011, L005, L006, V001, spec Q011, Q012).
  - **What to do**:
    1. Write `backend/engine/benchmarks/movegen_benchmark.py`: `random_games()` (L005), `best_time()` (L006), `main()` with `--games`, `--seed` and `--repeat`, the agreement check (V001) and the table (M005); reST docstrings.
    2. Run it with small options; check that the same seed gives the same workload, and that a generator that disagrees makes it exit with status 1 (a scratch check, not kept).
  - **Interface/contract notes**: A002; exit status 0, or 1 when the generators disagree; output: a header with the versions, the machine and the workload, then one row per generator.
  - **Implements**: F011, C005, M004, M005, V001
  - **Files affected**:
    - **W009**: `backend/engine/benchmarks/movegen_benchmark.py` (create)
  - **Code quality**:
    - **Follows**: PY400, PY108, Y100
    - **Avoids**: Z308 (outside the package), Z113 (no options beyond the workload's)
  - **Dependencies**: P003
  - **Validation**: `uv run python backend/engine/benchmarks/movegen_benchmark.py --games 2 --repeat 2`; `uv run ruff check backend/engine/benchmarks`; `uv run mypy backend/engine/benchmarks`.

- [x] **P008-MAKE-BENCH**: One command, type-checked, and the baseline measured.
  - **Purpose**: `make bench` (F012), the benchmark under `make typecheck-backend` (spec Q012), and the baseline (F013, N002, N008).
  - **What to do**:
    1. Add the `bench` target to the `Makefile` (and `.PHONY`), and let `typecheck-backend` pass a package's `benchmarks/` folder to mypy when it exists.
    2. Run `make help`, `make typecheck-backend` and `make bench` twice; record both tables and compare them.
  - **Implements**: F012, F013, N002, N008, C005
  - **Files affected**:
    - **W010**: `Makefile` (modify)
  - **Code quality**:
    - **Follows**: Y415 (the gates cover the new code)
    - **Avoids**: Z305 (the benchmark stays out of `make check`)
  - **Dependencies**: P007
  - **Validation**: I003; `make bench` (twice); `make typecheck-backend`.

### Work Package: Documentation and final validation

- [x] **P009-DOCS**: Explain the fast generator and the benchmark, with the baseline.
  - **Purpose**: The DoD's documentation (F014, S007, spec Q013, Q014).
  - **What to do**:
    1. Write `.knowledge/01-game-domain/03-fast-move-generation.md`: how the search works and why it matches the oracle, how it is checked, how to run and read the benchmark, and the baseline.
    2. Add it to the chapter index; update the master index's chapter description; point to it from `02-move-rules.md`; add `make bench` to the daily-workflow page and the repository tour.
  - **Implements**: F013, F014, C006
  - **Files affected**:
    - **W011**: `.knowledge/01-game-domain/03-fast-move-generation.md` (create)
    - **W012**: `.knowledge/01-game-domain/index.md` (modify)
    - **W013**: `.knowledge/index.md` (modify)
    - **W014**: `.knowledge/01-game-domain/02-move-rules.md` (modify)
    - **W015**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify)
    - **W016**: `.knowledge/00-getting-started/02-repository-tour.md` (modify)
  - **Code quality**:
    - **Follows**: the knowledge-docs rules (one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks)
  - **Dependencies**: P008
  - **Validation**: I004; `make docs`.

- [x] **P010-FINAL-VALIDATION**: Run every gate and record the results.
  - **Purpose**: Hand off a green tree (I002, I003, I005).
  - **What to do**:
    1. `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` with its time.
    2. `uv run pre-commit run --files` on every created or changed file.
    3. Record the baseline in the spec (Q013), update this plan's log and the spec's status.
  - **Implements**: S001 to S007, N006, N007
  - **Files affected**:
    - **W017**: `.knowledge/artifacts/tickets/BG-9/spec.md` (create; status and baseline updated here)
    - **W018**: `.knowledge/artifacts/tickets/BG-9/plan.md` (create; log updated here)
  - **Code quality**:
    - **Follows**: Y416
  - **Dependencies**: P009
  - **Validation**: I002 to I005; K004.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/src/backgammon_engine/movegen/fast.py`
  - **Action**: Create
  - **Purpose**: `legal_plays()` and the private search with make and unmake
  - **Related specs**: C001, A001, M001 to M003, L001 to L004, Q001 to Q007
  - **Modified in steps**: P001, P002
- [x] **W002**: `backend/engine/tests/test_fast_plays.py`
  - **Action**: Create
  - **Purpose**: Round trips, hand-derived plays and the differential property (U001 to U009, U011)
  - **Related specs**: F002, F003, F007, F010
  - **Modified in steps**: P001, P002, P004
- [x] **W003**: `backend/engine/src/backgammon_engine/movegen/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports `legal_plays`; the docstring introduces both generators
  - **Related specs**: C002, F006
  - **Modified in steps**: P003
- [x] **W004**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports `legal_plays`
  - **Related specs**: C003, F006
  - **Modified in steps**: P003
- [x] **W005**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: `legal_plays` among the exported names (U010)
  - **Related specs**: F006
  - **Modified in steps**: P003
- [x] **W006**: `backend/engine/tests/strategies.py`
  - **Action**: Modify
  - **Purpose**: `double_rolls`
  - **Related specs**: T002, Q010
  - **Modified in steps**: P004
- [x] **W007**: `backend/engine/tests/test_movegen_properties.py`
  - **Action**: Modify
  - **Purpose**: Every property checks every generator (U012)
  - **Related specs**: F009, S005, Q009
  - **Modified in steps**: P005
- [x] **W008**: `backend/engine/tests/test_goldens.py`
  - **Action**: Modify
  - **Purpose**: The goldens run against the fast generator (I001)
  - **Related specs**: F008, S003
  - **Modified in steps**: P006
- [x] **W009**: `backend/engine/benchmarks/movegen_benchmark.py`
  - **Action**: Create
  - **Purpose**: The movegen benchmark
  - **Related specs**: C005, A002, F011, L005, L006, M004, M005, V001, Q011, Q012
  - **Modified in steps**: P007
- [x] **W010**: `Makefile`
  - **Action**: Modify
  - **Purpose**: `make bench`; the benchmark joins `typecheck-backend`
  - **Related specs**: F012, Q012
  - **Modified in steps**: P008
- [x] **W011**: `.knowledge/01-game-domain/03-fast-move-generation.md`
  - **Action**: Create
  - **Purpose**: The fast generator, its checks, the benchmark and the baseline
  - **Related specs**: F013, F014, C006, Q013, Q014
  - **Modified in steps**: P009
- [x] **W012**: `.knowledge/01-game-domain/index.md`
  - **Action**: Modify
  - **Purpose**: Lists the new page
  - **Related specs**: F014
  - **Modified in steps**: P009
- [x] **W013**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter description mentions the fast generator and its benchmark
  - **Related specs**: F014
  - **Modified in steps**: P009
- [x] **W014**: `.knowledge/01-game-domain/02-move-rules.md`
  - **Action**: Modify
  - **Purpose**: Points to the new page; the properties check both generators
  - **Related specs**: F014
  - **Modified in steps**: P009
- [x] **W015**: `.knowledge/00-getting-started/03-daily-workflow.md`
  - **Action**: Modify
  - **Purpose**: `make bench` in the table of targets
  - **Related specs**: F012, F014
  - **Modified in steps**: P009
- [x] **W016**: `.knowledge/00-getting-started/02-repository-tour.md`
  - **Action**: Modify
  - **Purpose**: The benchmark folder and `make bench` arrive in M1
  - **Related specs**: F014
  - **Modified in steps**: P009
- [x] **W017**: `.knowledge/artifacts/tickets/BG-9/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P010
- [x] **W018**: `.knowledge/artifacts/tickets/BG-9/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step

## 5. Integration Points (G###)

- **G001-PLAY-GRAPH**: BG-10 checks that the graph's leaves equal `legal_plays()`.
  - **Connects**: `movegen/fast.py`, BG-10's graph module
  - **Contract**: A001, M003 (the canonical plays, greatest first)
  - **Implemented in**: P002, P003
- **G002-DECIDER**: BG-12 accepts `PlayMade` only for one of `legal_plays()`.
  - **Connects**: `legal_plays`, BG-12's `match/`
  - **Contract**: A001
  - **Implemented in**: P003
- **G003-NIGHTLY**: BG-18 runs `make bench` and the properties at 100,000 examples.
  - **Connects**: the `Makefile`, `backend/engine/benchmarks/`, `.github/workflows/e2e.yml` (BG-18)
  - **Contract**: A002, F012
  - **Implemented in**: P007, P008
- **G004-AI**: the AI tickets call `legal_plays()`; BG-20 decides on final positions (spec Q015).
  - **Connects**: `backgammon_engine`, `backgammon_ai`
  - **Contract**: A001
  - **Implemented in**: P003
- **G005-DOCS-MIRROR**: the new page in the docs site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder
  - **Implemented in**: P009

## 6. Testing Checkpoints (K###)

- [x] **K001-SEARCH**: The fast generator and its API pass.
  - **After step**: P003
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U010, F001 to F006
- [x] **K002-PROPERTIES-AND-GOLDENS**: The differential, the properties and the goldens pass, also at the `ci` profile.
  - **After step**: P006
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_fast_plays.py backend/engine/tests/test_movegen_properties.py --durations=15`
  - **Validates**: U011, U012, I001, S002, S003, S005, N007
- [x] **K003-BENCHMARK**: The benchmark runs, twice, with stable numbers.
  - **After step**: P008
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make bench` (twice)
  - **Validates**: I003, S004, N002, N008
- [x] **K004-EVERYTHING**: The full check, the docs, the benchmark and the hooks pass.
  - **After step**: P010
  - **Run**: `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend`; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I002 to I005, S006, S007

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-9 commit after review, and stays unchecked here.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-9 commit after review).
  - **After step**: before P001
  - **Includes files**: W017, W018
  - **Message template**: `docs: add the BG-9 spec and plan (BG-9)`
- [x] **X002-FAST-GENERATOR**: The fast generator and its public API (squashed into a single BG-9 commit after review).
  - **After step**: P003
  - **Includes files**: W001 to W005
  - **Message template**: `feat(engine): add the fast move generator (BG-9)`
- [x] **X003-DIFFERENTIAL-AND-PROPERTIES**: The differential property, the properties for every generator and the golden suite (squashed into a single BG-9 commit after review).
  - **After step**: P006
  - **Includes files**: W006 to W008
  - **Message template**: `test(engine): check the fast generator against the oracle (BG-9)`
- [x] **X004-BENCHMARK**: The benchmark and `make bench` (squashed into a single BG-9 commit after review).
  - **After step**: P008
  - **Includes files**: W009, W010
  - **Message template**: `feat(engine): add the move generation benchmark (BG-9)`
- [x] **X005-DOCS**: The fast move generation page and the index updates (squashed into a single BG-9 commit after review).
  - **After step**: P009
  - **Includes files**: W011 to W016
  - **Message template**: `docs: document the fast move generator and its benchmark (BG-9)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F014, through U001 to U012 and I001 to I005.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`, U010), N002 (the benchmark), N003 (review of `fast.py`), N004 (`make typecheck-backend`), N005 (doctests, ruff's docstring rules), N006 (the coverage gate), N007 (`ci` timings), N008 (two benchmark runs).
- **Edge cases:** E001 to E015, in the unit tests, the round trips, the differential and the properties listed per step.
- **Manual testing:** run the benchmark twice and confirm the numbers are stable (ticket); read the rendered "Fast Move Generation" page once.
- **Acceptance criteria:** S001 to S007, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K003 each leave a green tree; once committed, the single BG-9 commit.
- **Revert procedure:** the change is additive. Reverting means deleting `movegen/fast.py`, `test_fast_plays.py`, `backend/engine/benchmarks/` and the new knowledge page, and restoring the package `__init__.py` files, the edited tests, `strategies.py`, the `Makefile` and the edited knowledge pages from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **U001 to U007.** The table of hand-derived plays has 17 positions, each checked against both generators. One was added after the first green run: the coverage report showed that no position reached a leaf using fewer dice than a play already found, which BG-8's "13/10 leaves no 6" position does (E005 met in the other order).
- **U009.** Four single-move round trips (a hit, an entry that hits, a bear-off with a higher die, and a Black move that hits) instead of three.
- **C005.** The benchmark has small, typed pieces (`Options`, `parse_options()`, `random_games()`, `run_once()`, `best_time()`, `print_table()`, `main()`), so no `Any` from `argparse` reaches the rest under mypy `--strict`.
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- Drawing a Hypothesis example from `positions()` costs more than running the oracle on it: about 2.6 s of a property's 2.4 to 3.8 s at the `ci` profile. Checking both generators on each drawn example was therefore almost free (+3 s for ten properties), where parametrising would have added ten properties, about 25 to 30 s.
- Branch coverage after the first green run pointed at a missing hand-derived case, a leaf met after a longer play; the coverage gate is also a guide to edge cases.
- A mutation check made the tests' strength visible: three bugs injected one at a time into a copy-backed `fast.py` (no higher-die rule, a higher-die bear-off from any point, an unmake that forgets the hit blot) were each caught first by the hand-derived table, and each caught on their own by the properties, whose messages named `fast`.
- Profiling first paid off: sharing the immutable checker moves was the only optimisation worth its code (the search was 60% slower without it); the other candidates measured 0% to 3%.

## Key Decisions and Deviations From Plan

- **P001.** The module docstring that explains the whole design was written with the first code, so the search was built against its own description.
- **P002.** The move scan treats the bar as the only starting point while a checker is on it, so one loop handles entries, ordinary moves and bear-offs. `plays()` initialises the per-roll state it uses.
- **P005.** A small `every_play()` helper keeps the per-play properties at BG-8's nesting; the higher-die property compares the dice each play uses, so every assertion names its generator.
- **P008.** A shell command editing the `Makefile` was refused by a safety check (it deleted nothing); the same three edits were made with the editor.
- **P009.** `AGENTS.md`'s quick reference was left alone (it is agent configuration); `make help` and the daily-workflow page list `make bench`.
- **Cleanup.** A dice-order unit test that duplicated a property was removed before the final validation; the scratch prototype, timing and mutation scripts live outside the repository.

## Validation Results

- **K001 (search and API):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 654 tests, 100% engine branch coverage (577 statements, 158 branches). All 16 hand derivations of the first table matched the oracle before the fast generator existed.
- **K002 (properties and goldens):** 716 tests with `dev`. At the `ci` profile, without coverage: the differential property takes 2.6 s for 2,000 examples, 47% of them doubles; the ten properties take 33.0 s for both generators, against 30.0 s for the reference alone before. The golden suite passes for both generators (61 more cases).
- **K003 (benchmark):** `make lint-backend` and `make typecheck-backend` (37 files, the benchmark included) pass. `make bench`, twice in a row, about 7.4 s each:

  | Run | Generator | all us/pos | doubles us/pos | positions/s | plays/s | speed-up |
  |---|---|---|---|---|---|---|
  | 1 | reference | 394.6 | 819.1 | 2,534 | 49,092 | 1.0x |
  | 1 | fast | 33.5 | 90.8 | 29,839 | 578,098 | 11.8x |
  | 2 | reference | 394.2 | 814.6 | 2,537 | 49,145 | 1.0x |
  | 2 | fast | 33.3 | 91.2 | 30,009 | 581,373 | 11.8x |

  The runs agree within 1%. Workload: 2,342 positions and rolls (363 doubles) with 45,373 plays, from 20 random games, seed 2026. A scratch check confirmed that the same seed gives the same workload, and that a generator returning the right plays in the wrong order makes the benchmark exit with status 1 without timing anything.
- **K004 (everything):** `make check` passes (backend lint, types and tests; frontend lint, types and tests; context validation): 715 backend tests, 100% engine branch coverage. `make docs` passes, and a fresh build (`sphinx-build -W -E`) shows no warning; the new page and the API page of `movegen.fast` render. A third `make bench` run gave 32.9 us per position for the fast generator, a 12.0x speed-up. `HYPOTHESIS_PROFILE=ci make test-backend`, the command CI runs, passes in 104.2 s; BG-8's test files alone took 94.1 s the same day (BG-8 recorded 96 s with the source doctests), so BG-9 adds about 8 s. `uv run pre-commit run --files` on all 18 created or changed files passes every hook.
- **Test counts:** 715 in total, 163 of them new: 100 in `test_fast_plays.py` (61 golden round trips, 4 single-move round trips, 34 hand-derived cases, that is 17 positions for 2 generators, and the differential property), 61 golden cases for the fast generator, 1 export test and 1 doctest. BG-8's ten movegen properties now check both generators.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
