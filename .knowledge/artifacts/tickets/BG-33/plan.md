# Implementation Plan: PubEvalPolicy

**File:** `.knowledge/artifacts/tickets/BG-33/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-33/spec.md`
**Task ID:** BG-33
**Created:** 2026-12-24
**Status:** Completed, uncommitted (the commit points are squashed into a single BG-33 commit after review)

---

## Progress Summary

**Status:** Done. All 11 steps and the 3 checkpoints passed; the 4 commit points (X001 to X004) stay unchecked, to be squashed into a single BG-33 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 11 / 11

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-33-pubeval-policy` is checked out from `main` at `a006ef0` ("feat(ai): merge the backgammon-arena CLI (BG-31) (#37)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run.
- The reference (`pubeval.c`, `WT.race`, `WT.cntc`) has been fetched from the CMU distribution directory and checked against the bkgm.com archive, read in full, compiled with the test-vector driver, and used to make `pubeval_vectors.json`, all in the session's scratchpad, outside the repository (spec Q001, Q015).
- BG-32 (heuristic), BG-24 (`backend/server/`) and BG-25 (frontend, `contracts/`, `ci.yml`) run in parallel worktrees; this plan touches neither `backend/server/`, the frontend, `contracts/` nor CI. Shared files get small, additive edits only (spec Q014).
- No commit, push, merge or rebase: the work stays uncommitted on the branch for review.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q016 are decided in the spec. Q011 (the cube baseline) is provisional by design: BG-32 owns the rule's content.

**Risks (from spec R###)**
- **R001-SINGLE-VERSUS-DOUBLE-PRECISION**: the reference requests' choices are tested exactly (P007).
- **R002-TRANSCRIPTION**: the weights are the published text; checked against both copies of the source (P001) and pinned by the vectors (P003 to P005).
- **R003-BASELINE-CUBE-DIVERGES-FROM-BG-32**: one shared module (P006); reconciliation in the hand-off.
- **R004-SHARED-FILE-CONFLICTS**: edits listed in P008 and P010, and in the final report.
- **R005-ARENA-TIME**: measured in P009; 50 games in the regular suite (P008).

## 1. Implementation Strategy

- **Sequencing.** The data first (the weights), then the reference vectors and their loader, then the evaluator from the inside out: the position array and the inputs, the race test and the score, the scores of a request's plays. Then the shared cube baseline, the policy, and its wiring (exports, registry, arena tests). Last, the measured arena runs, the docs and the final validation.
- **Test first.** Each step writes its tests first, runs them and sees them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** ADR-002 (the AI package depends on the engine; nothing new), ADR-003 (plays are chosen among `legal_plays()` by id), ADR-012 (stateless, picklable policies; resignation answers by the shared rule). The engine and the existing AI modules keep their behaviour.
- **Parallel work.** None inside the ticket.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-33/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-33; BG-32 for the cube baseline)
- Blueprint: Component 5 (Built-in AI); Open Questions (the cube behaviour of Heuristic and PubEval)
- PRD: FR-302, FR-313, DEP-12, SM-11, UAT-23
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-012-policy-agent-split-and-process-pool.md`
- Existing code:
  - `backend/ai/src/backgammon_ai/policies/random_policy.py` (the model for a stateless, picklable policy), `policy.py`, `decisions.py`, `resignation.py`;
  - `backend/ai/src/backgammon_ai/arena/registry.py`, `cli.py`, `games.py`, `report.py`;
  - `backend/ai/tests/ai_test_matches.py` (`hand_built`, `game_on`, `board`, the states), `test_random_policy.py`, `test_pool.py`;
  - `backend/engine/tests/strategies.py` (`with_rolls`, `boards`, `dice_rolls`).

## 2. Requirements Traceability

- **F001-WEIGHTS-AS-DATA**: P001.
- **F002-POSITION**, **F003-INPUTS**: P003.
- **F004-RACE**, **F005-SCORE**: P004.
- **F006-PLAY-SCORES**: P005.
- **F007-POLICY**: P007.
- **F008-CUBE-BASELINE**: P006, P007.
- **F009-RESIGNATIONS**: P007 (U009).
- **F010-EXPORTS**, **F011-ARENA-BOT**: P008.
- **F012-DOCS**: P010.
- **N001-FIDELITY**: P002 to P005, P007 (U003, U004, U006, U007).
- **N002-PURE-AND-STATELESS**: P007 (U014, I001).
- **N003-SPEED**: P009.
- **N004-NO-NEW-DEPENDENCIES**: deptry and `uv.lock` at K002 and K003.
- **N005-TYPES-AND-DOCS**: `make typecheck-backend` and the doctests at every step.
- **N006-COVERAGE**: the coverage report at every checkpoint.
- **N007-PROVENANCE**: P001 (the weights module's docstring), P002 (the vectors' `about` field), the spec's Q001 and Q015.
- **E001 to E010**:
  - P003: E006, E007, E008;
  - P004: E002;
  - P005: E003, E004, E005;
  - P007: E001, E009, E010.
- **Deferred:** the arena run against Heuristic (after BG-32), the M4 cube strategy, numpy and batched evaluation, an engine function for resulting boards (spec, Out of Scope).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415): real requests, real plays, real boards, no mocks (Z303).
- **The reference's numbers.** The encodings, the scores and the choices are compared with the compiled reference's, one parametrised case per vector (Y404): 136 positions and 116 requests that, together, check every weight.
- **Properties.** Agreement with the engine's `apply_play`, the mirror symmetry of the position array, and the policy's legality, tie-break, determinism and picklability, on drawn positions and rolls (Y414).
- **Integration.** A real spawned worker, arena smoke runs through `main`, and a 50-game run against Random in the regular suite (Y406); the 1,000-game gate and its duplicate twin are run and recorded (P009).
- **Checkpoints.** K001 after the evaluator; K002 after the policy and its wiring; K003 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Data and evaluator

- [x] **P001-WEIGHTS**: The published weights, as data.
  - **Purpose**: `RACE_WEIGHTS` and `CONTACT_WEIGHTS`, verbatim, with their source and licence (F001, C001, spec Q002 to Q004).
  - **What to do**:
    1. Write the weights tests in `test_pubeval.py` (U001): 122 weights in each set; the first, last and a few spot values; the race set's opponent-blot and opponent-bar weights are all zero.
    2. Run them and see them fail.
    3. Write `policies/pubeval_weights.py`: the docstring (source, layout, licence, credit), `INPUTS`, and the two text blocks laid out from the source files, parsed at import.
    4. Outside the repository, check that the module's numbers, as text and as floats, equal both copies of `WT.race` and `WT.cntc`.
  - **Interface/contract notes**: `INPUTS: Final = 122`; `RACE_WEIGHTS` and `CONTACT_WEIGHTS: Final[tuple[float, ...]]`.
  - **Implements**: F001, C001, M002
  - **Files affected**:
    - **W001**: `backend/ai/src/backgammon_ai/policies/pubeval_weights.py` (create)
    - **W007**: `backend/ai/tests/test_pubeval.py` (create)
  - **Code quality**:
    - **Follows**: Y314, PY108, PY400
    - **Avoids**: PZ201
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/ai/tests/test_pubeval.py -q`; `make typecheck-backend`.

- [x] **P002-REFERENCE-VECTORS**: The compiled reference's vectors, and their loader.
  - **Purpose**: the test data every fidelity test reads (T001, spec Q015).
  - **What to do**:
    1. Copy the generated `pubeval_vectors.json` from the scratchpad into `backend/ai/tests/`.
    2. In `test_pubeval.py`, load it once into typed records (`TypedDict`s): positions and choices, with helpers that decode a Position ID into a board and build a play request.
  - **Implements**: T001
  - **Files affected**:
    - **W008**: `backend/ai/tests/pubeval_vectors.json` (create)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
  - **Code quality**:
    - **Follows**: Y404, Y412
    - **Avoids**: Z300
  - **Dependencies**: P001
  - **Validation**: the loader runs at collection; `uv run pytest backend/ai/tests/test_pubeval.py -q`.

- [x] **P003-POSITION-AND-INPUTS**: The reference's position array and its 122 inputs.
  - **Purpose**: `pubeval_position` and `pubeval_inputs` (F002, F003, C002, L001, spec Q005).
  - **What to do**:
    1. Write U002 (hand-written mappings of the start for each side, of a board with both bars and both trays, and the fixture's Position IDs), U003 (every reference position's inputs, within 1e-7) and U013 (the mirror and the checker counts, on drawn boards).
    2. Run them and see them fail.
    3. Write `policies/pubeval.py`: the module docstring, `PubEvalPosition`, the slot constants, `pubeval_position` and `pubeval_inputs`, with doctests.
  - **Interface/contract notes**: `pubeval_position(board: Board, side: Side) -> PubEvalPosition`; `pubeval_inputs(position: Sequence[int]) -> tuple[float, ...]`.
  - **Implements**: F002, F003, C002, M001, E006, E007, E008
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/policies/pubeval.py` (create)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y404, Y414, PY405
    - **Avoids**: Z113
  - **Dependencies**: P002
  - **Validation**: U002, U003, U013; `uv run pytest backend/ai/tests/test_pubeval.py -q`; `make typecheck-backend`.

- [x] **P004-RACE-AND-SCORE**: Race or contact, and the reference's score.
  - **Purpose**: `is_race` and `pubeval_score` (F004, F005, L002, spec Q006, Q009).
  - **What to do**:
    1. Write U004 (every reference position's two scores; all 15 off) and U005 (hand-built races and contacts, the bars, the fixture's flags).
    2. Run them and see them fail.
    3. Write `is_race` and `pubeval_score`, with doctests.
  - **Interface/contract notes**: `is_race(position: Sequence[int]) -> bool`; `pubeval_score(position: Sequence[int], *, race: bool) -> float`; 99,999,999 when all 15 are off.
  - **Implements**: F004, F005, E002
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/policies/pubeval.py` (modify)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY610, Y404
    - **Avoids**: Z113
  - **Dependencies**: P003
  - **Validation**: U004, U005; `uv run pytest backend/ai/tests/test_pubeval.py -q`; `make typecheck-backend`.

- [x] **P005-PLAY-SCORES**: The score of every legal play of a request.
  - **Purpose**: `play_scores` (F006, L003, spec Q007).
  - **What to do**:
    1. Write U006 (every reference request's play scores) and U012 (agreement with the engine's `apply_play`, exactly, on drawn positions and rolls).
    2. Run them and see them fail.
    3. Write `play_scores`, applying each play's moves to a copy of the position array.
  - **Interface/contract notes**: `play_scores(board: Board, side: Side, plays: Sequence[Play]) -> tuple[float, ...]`, in the order of `plays`, with the race flag of `board`.
  - **Implements**: F006, E003, E004, E005
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/policies/pubeval.py` (modify)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY607, PY609, Y414
    - **Avoids**: Z113
  - **Dependencies**: P004
  - **Validation**: U006, U012; `uv run pytest backend/ai/tests/test_pubeval.py -q`; `make typecheck-backend`.

### Work Package: Policy and wiring

- [x] **P006-CUBE-BASELINE**: The baseline cube rule both M2 policy bots share.
  - **Purpose**: one place for the rule until M4 (F008, C004, spec Q011).
  - **What to do**:
    1. Write `test_cube_baseline.py` (U010): never doubles, in a money session, a match and with a cube it owns; always takes.
    2. Run it and see it fail.
    3. Write `policies/cube_baseline.py`, whose docstring says that BG-32's spec owns the rule.
  - **Interface/contract notes**: `baseline_cube_action(request: DecisionRequest) -> CubeAction`; `baseline_double_response(request: DecisionRequest) -> DoubleResponse`.
  - **Implements**: F008, C004
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/policies/cube_baseline.py` (create)
    - **W009**: `backend/ai/tests/test_cube_baseline.py` (create)
  - **Code quality**:
    - **Follows**: Y100, PY302
    - **Avoids**: Z107
  - **Dependencies**: none
  - **Validation**: U010; `uv run pytest backend/ai/tests/test_cube_baseline.py -q`; `make typecheck-backend`.

- [x] **P007-POLICY**: `PubEvalPolicy`.
  - **Purpose**: the bot (F007, F009, C003, L004, spec Q010).
  - **What to do**:
    1. Write U007 (the reference's choices, by id and notation), U008 (the contract: subclass, cube, slots, a single play), U009 (resignation answers), U014 (legal, first maximum, deterministic, picklable, on drawn positions and rolls) and I001 (a one-worker spawned pool decides as in-process).
    2. Run them and see them fail.
    3. Write `PubEvalPolicy` in `policies/pubeval.py`, with a doctest.
  - **Interface/contract notes**: `PubEvalPolicy()`, `__slots__ = ()`; `choose_play` returns the first index of the highest score; the cube methods call `cube_baseline`.
  - **Implements**: F007, F009, C003, E001, E009, E010
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/policies/pubeval.py` (modify)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
  - **Code quality**:
    - **Follows**: Y220, PY302, PY606, PY610
    - **Avoids**: PZ201, PZ113
  - **Dependencies**: P005, P006
  - **Validation**: U007 to U009, U014, I001; `uv run pytest backend/ai/tests/test_pubeval.py -q`; `make typecheck-backend`.

- [x] **P008-EXPORTS-AND-REGISTRY**: The exports and the arena's `pubeval`.
  - **Purpose**: make the bot importable and playable (F010, F011, C005, spec Q012 to Q014).
  - **What to do**:
    1. Write U011 (exports, registration) and I002, I003 (arena smoke runs through `main`; 50 games against Random with the interval's lower end above 50%) in `test_pubeval.py`. Update the assertions of `test_arena_registry.py` and `test_arena_cli.py` that assumed `random` was the only bot or a fixed column width.
    2. Run them and see them fail.
    3. Export `PubEvalPolicy` from `policies/__init__.py` and the root `__init__.py` (and update their docstrings); register `pubeval` in `arena/registry.py` (and update its doctest and docstring).
  - **Implements**: F010, F011, C005
  - **Files affected**:
    - **W004**: `backend/ai/src/backgammon_ai/policies/__init__.py` (modify)
    - **W005**: `backend/ai/src/backgammon_ai/__init__.py` (modify)
    - **W006**: `backend/ai/src/backgammon_ai/arena/registry.py` (modify)
    - **W007**: `backend/ai/tests/test_pubeval.py` (modify)
    - **W010**: `backend/ai/tests/test_arena_registry.py` (modify)
    - **W011**: `backend/ai/tests/test_arena_cli.py` (modify)
  - **Code quality**:
    - **Follows**: Y231, PY201, Y406
    - **Avoids**: Z305
  - **Dependencies**: P007
  - **Validation**: U011, I002, I003; `uv run pytest backend/ai -q`; `make typecheck-backend`; `uv run lint-imports`.

### Work Package: Measure, document, validate

- [x] **P009-ARENA-RUNS**: The gate, measured and recorded.
  - **Purpose**: S003, S004, N003.
  - **What to do**:
    1. Run `uv run backgammon-arena pubeval random --games 1000 --seed 1` and the same with `--duplicate`; record the reports and timings below.
    2. Time the policy's decisions on random games' requests (outside the repository) and record the numbers.
  - **Implements**: S003, S004, N003
  - **Files affected**: this plan (results), the spec (measured numbers)
  - **Code quality**:
    - **Follows**: PY601
    - **Avoids**: PY600
  - **Dependencies**: P008
  - **Validation**: the win-rate interval's lower end is above 50% in both runs.

- [x] **P010-DOCS**: The PubEval page and the pointers to it.
  - **Purpose**: F012, S007, spec Q016.
  - **What to do**:
    1. Write `.knowledge/03-ai/05-pubeval.md` (one H1, no skipped levels, links only within the folder, Mermaid in fenced blocks).
    2. Add it to `.knowledge/03-ai/index.md`; update `03-bot-ladder.md` (PubEval done, the gate's result, a link to the page) and the AI chapter's line in `.knowledge/index.md`.
    3. Add a "Credits" section to the root `README.md`; update `backend/ai/README.md`.
  - **Implements**: F012
  - **Files affected**:
    - **W012**: `.knowledge/03-ai/05-pubeval.md` (create)
    - **W013**: `.knowledge/03-ai/index.md` (modify)
    - **W014**: `.knowledge/03-ai/03-bot-ladder.md` (modify)
    - **W015**: `.knowledge/index.md` (modify)
    - **W016**: `README.md` (modify)
    - **W017**: `backend/ai/README.md` (modify)
  - **Code quality**:
    - **Follows**: PY400 (docstrings stay the API's reference), the knowledge-docs rules
    - **Avoids**: Z113
  - **Dependencies**: P009
  - **Validation**: `make docs` (warnings are errors).

- [x] **P011-FINAL-VALIDATION**: Every gate, and the hand-off.
  - **Purpose**: S006.
  - **What to do**:
    1. Run `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <every file created or changed>`.
    2. Record the results, the test counts and the coverage; mark the spec and the plan done.
  - **Implements**: S006
  - **Files affected**:
    - **W018**: `.knowledge/artifacts/tickets/BG-33/spec.md` (modify: status)
    - **W019**: `.knowledge/artifacts/tickets/BG-33/plan.md` (modify: progress)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z305
  - **Dependencies**: P010
  - **Validation**: I004.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/src/backgammon_ai/policies/pubeval_weights.py`
  - **Action**: Create
  - **Purpose**: the published weights, verbatim, with source and licence
  - **Related specs**: C001, M002, A001, Q001 to Q004
  - **Modified in steps**: P001
- [x] **W002**: `backend/ai/src/backgammon_ai/policies/pubeval.py`
  - **Action**: Create
  - **Purpose**: the evaluator (position, inputs, race, score, play scores) and `PubEvalPolicy`
  - **Related specs**: C002, C003, M001, A002 to A009, L001 to L004
  - **Modified in steps**: P003, P004, P005, P007
- [x] **W003**: `backend/ai/src/backgammon_ai/policies/cube_baseline.py`
  - **Action**: Create
  - **Purpose**: the baseline cube rule shared by the M2 policy bots
  - **Related specs**: C004, A010, Q011
  - **Modified in steps**: P006
- [x] **W004**: `backend/ai/src/backgammon_ai/policies/__init__.py`
  - **Action**: Modify (shared)
  - **Purpose**: export `PubEvalPolicy`
  - **Related specs**: F010, C005
  - **Modified in steps**: P008
- [x] **W005**: `backend/ai/src/backgammon_ai/__init__.py`
  - **Action**: Modify (shared)
  - **Purpose**: export `PubEvalPolicy`
  - **Related specs**: F010, C005
  - **Modified in steps**: P008
- [x] **W006**: `backend/ai/src/backgammon_ai/arena/registry.py`
  - **Action**: Modify (shared)
  - **Purpose**: register `pubeval`
  - **Related specs**: F011, Q013
  - **Modified in steps**: P008
- [x] **W007**: `backend/ai/tests/test_pubeval.py`
  - **Action**: Create
  - **Purpose**: the weights, the reference vectors, the properties, the policy, the worker, the arena
  - **Related specs**: U001 to U009, U011 to U014, I001 to I003
  - **Modified in steps**: P001 to P005, P007, P008
- [x] **W008**: `backend/ai/tests/pubeval_vectors.json`
  - **Action**: Create
  - **Purpose**: the compiled reference's vectors
  - **Related specs**: T001, Q015
  - **Modified in steps**: P002
- [x] **W009**: `backend/ai/tests/test_cube_baseline.py`
  - **Action**: Create
  - **Purpose**: the baseline cube rule
  - **Related specs**: U010
  - **Modified in steps**: P006
- [x] **W010**: `backend/ai/tests/test_arena_registry.py`
  - **Action**: Modify (shared)
  - **Purpose**: assertions that no longer assume `random` is the only bot
  - **Related specs**: Q013
  - **Modified in steps**: P008
- [x] **W011**: `backend/ai/tests/test_arena_cli.py`
  - **Action**: Modify (shared)
  - **Purpose**: the help test, independent of the column width
  - **Related specs**: Q013
  - **Modified in steps**: P008
- [x] **W012**: `.knowledge/03-ai/05-pubeval.md`
  - **Action**: Create
  - **Purpose**: the PubEval page
  - **Related specs**: F012, Q016
  - **Modified in steps**: P010
- [x] **W013**: `.knowledge/03-ai/index.md`
  - **Action**: Modify (shared)
  - **Purpose**: list the page
  - **Related specs**: F012
  - **Modified in steps**: P010
- [x] **W014**: `.knowledge/03-ai/03-bot-ladder.md`
  - **Action**: Modify (shared)
  - **Purpose**: PubEval done, its gate's result
  - **Related specs**: F012
  - **Modified in steps**: P010
- [x] **W015**: `.knowledge/index.md`
  - **Action**: Modify (shared)
  - **Purpose**: the AI chapter's line mentions PubEval
  - **Related specs**: F012
  - **Modified in steps**: P010
- [x] **W016**: `README.md`
  - **Action**: Modify (shared)
  - **Purpose**: a "Credits" section
  - **Related specs**: F012, Q002
  - **Modified in steps**: P010
- [x] **W017**: `backend/ai/README.md`
  - **Action**: Modify (shared)
  - **Purpose**: PubEval in the package's summary
  - **Related specs**: F012
  - **Modified in steps**: P010
- [x] **W018**: `.knowledge/artifacts/tickets/BG-33/spec.md`
  - **Action**: Create, then modify (status, measured numbers)
  - **Purpose**: the spec
  - **Related specs**: all
  - **Modified in steps**: P009, P011
- [x] **W019**: `.knowledge/artifacts/tickets/BG-33/plan.md`
  - **Action**: Create, then modify (progress, results)
  - **Purpose**: this plan
  - **Related specs**: all
  - **Modified in steps**: every step

## 5. Integration Points (G###)

- **G001-ARENA**: `pubeval` in `REGISTRY`; `uv run backgammon-arena pubeval <bot>`.
  - **Connects**: `backgammon_ai.arena.registry` and `backgammon_ai.policies.pubeval`
  - **Contract**: F011
  - **Implemented in**: P008
- **G002-PROCESS-POOL**: `PubEvalPolicy` pickles for spawned workers, so a `PolicyAgent` can run it.
  - **Connects**: `backgammon_ai.pool` and `backgammon_ai.policies.pubeval`
  - **Contract**: ADR-012, N002
  - **Implemented in**: P007
- **G003-BG-32**: the heuristic bot calls `cube_baseline` too, or replaces its rule there; it registers `heuristic` next to `pubeval`.
  - **Connects**: `backgammon_ai.policies.cube_baseline` and BG-32's policy
  - **Contract**: A010, Q011
  - **Implemented in**: P006 (this side)
- **G004-M4-GATING**: the gating plays the TD network against `PubEvalPolicy` with `play_series` and duplicate dice.
  - **Connects**: the training package (M4) and `backgammon_ai.policies.pubeval`
  - **Contract**: F007
  - **Implemented in**: P007 (this side)

## 6. Testing Checkpoints (K###)

- [x] **K001-EVALUATOR-MATCHES-THE-REFERENCE**: the weights and the evaluator against every reference vector, and the engine.
  - **After step**: P005
  - **Run**: `uv run pytest backend/ai -q`; `make typecheck-backend`; `uv run ruff check backend/ai`; `uv run ruff format --check backend/ai`
  - **Validates**: U001 to U006, U012, U013
- [x] **K002-POLICY-AND-WIRING**: the policy, the baseline, the exports, the registry and the arena.
  - **After step**: P008
  - **Run**: `make check`; `uv run lint-imports`
  - **Validates**: U007 to U011, U014, I001 to I003
- [x] **K003-EVERYTHING**: every gate.
  - **After step**: P011
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`; `uv run pre-commit run --files <changed files>`
  - **Validates**: I004, S001 to S007

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-33 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-PLAN**: The spec and the plan (squashed into a single BG-33 commit after review).
  - **After step**: before P001
  - **Includes files**: W018, W019
  - **Message template**: `docs: add the BG-33 spec and plan (BG-33)`
- [ ] **X002-EVALUATOR**: The weights, the reference vectors and the evaluator (squashed into a single BG-33 commit after review).
  - **After step**: P005
  - **Includes files**: W001, W002, W007, W008
  - **Message template**: `feat(ai): add Tesauro's PubEval evaluator and its reference vectors (BG-33)`
- [ ] **X003-POLICY**: The cube baseline, the policy, its exports and its arena entry (squashed into a single BG-33 commit after review).
  - **After step**: P008
  - **Includes files**: W002 to W007, W009 to W011
  - **Message template**: `feat(ai): add PubEvalPolicy and register it in the arena (BG-33)`
- [ ] **X004-DOCS**: The PubEval page, the ladder, the indexes and the credits (squashed into a single BG-33 commit after review).
  - **After step**: P011
  - **Includes files**: W012 to W019
  - **Message template**: `docs: document PubEval and credit Gerald Tesauro (BG-33)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F012, through U001 to U014 and I001 to I004.
- **Non-functional validation:**
  - N001 (U003, U004, U006, U007), N002 (U014, I001), N003 (P009);
  - N004 (deptry, `uv.lock` unchanged), N005 (`make typecheck-backend`, doctests), N006 (the coverage reports), N007 (the spec's Q001 and Q015, the module's docstring, the vectors' `about`).
- **Edge cases:** E001 to E010, as listed per step.
- **Manual testing:** play PubEval from the terminal (`uv run backgammon-arena human pubeval`); a scripted session stands in for it in the hand-off.
- **Acceptance criteria:** S001 to S007, mapped to the ticket's acceptance criteria and Definition of Done; the run against Heuristic waits for BG-32; the pull request and `ci-ok` follow the user's commit.

## 9. Rollback Plan

- **Safe stop points:** X002 (the evaluator alone, unused), X003 (the bot, without docs).
- **Revert procedure:** the work is uncommitted; removing the new files and reverting the shared edits listed in W004 to W006, W010, W011 and W013 to W017 restores `main`. Nothing outside the AI package and the docs depends on it.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- None: every F, N and E item is implemented and tested as specified. The arena run against Heuristic waits for BG-32 (spec, Out of Scope).

## Lessons Learned

- **The original files are still online.** Tesauro's distribution directory at CMU, which the 1993 posting names, still serves `pubeval.c`, `WT.race` and `WT.cntc`, dated 10 February 1993. The copy in the bkgm.com archive matched it number for number, so the provenance is checkable by anyone.
- **Games alone do not check every weight.** Positions met in random games left 20 inputs of the race set at zero (the scored inputs had rank 100 of 122): random play rarely stacks three or more checkers on the far points. Sixty random boards with stacks anywhere, and one hand-built position with outfield stacks, brought both weight sets to rank 122.
- **Validation costs more than evaluation.** Building each resulting board with the engine's `apply_play` made a decision ten times slower than applying the engine's moves to the reference's array; a property keeps the two in agreement.
- **PubEval's games against Random are short**: 56 rolls on average, against 97 between two random bots, so the 1,000-game gate runs in about 11 s.

## Key Decisions and Deviations From Plan

- No deviation from the plan's steps. The decisions taken while working are recorded in the spec: the weights kept as the published text (Q003); `play_scores` applying the plays itself (Q007); no numpy, after measuring it (Q008); tolerances set from the measured differences (Q009); the cube baseline in a shared module whose rule BG-32 owns (Q011); the registry's and the command line's tests no longer assuming a single bot (Q013).
- The reference vectors grew while they were made: a first set of 75 positions left inputs unchecked (see Lessons Learned), so random boards and an outfield position were added (spec T001).
- `ai_test_matches.board` serves the hand-built positions of the tests, instead of a helper of their own.

## Validation Results

- **Reference checks (outside the repository).** The weights module's numbers equal both copies of `WT.race` and `WT.cntc`, as text and as floats. Against the compiled reference, inputs differ by at most 2.8e-8 and scores by at most 3.1e-6; the best play of every reference request leads the next by at least 0.015; the scored inputs have rank 122 for each weight set (271 race positions, 2,657 contact positions).
- **K001** (after P005): `uv run pytest backend/ai -q`, mypy, ruff and the format check pass; the AI package at 100% line and branch coverage.
- **K002** (after P008): `make check` passes: ruff, the format check, 16 import contracts kept, deptry for every package, mypy for every package and `tsc`; 3,865 backend tests at 100% line and branch coverage (4,882 statements, 924 branches), the engine at 100%; 1,184 frontend tests with their coverage gates; the context packs valid. The machine ran other agents' suites at the same time (load averages of 50 to 120).
- **New tests:** `test_pubeval.py`, 34 test functions in 835 cases (one per reference position or request where parametrised; three Hypothesis properties); `test_cube_baseline.py`, 7 cases; 8 doctests in the new and changed modules.
- **P009, the arena gate:** `uv run backgammon-arena pubeval random --games 1000 --seed 1`: PubEval 994 wins (99.4%, interval 98.7% to 99.7%), 320 gammons and 597 backgammons, +2.502 points per game (+2.459 to +2.545); 10.8 s, 92.9 games per second, at a load average of about 6. With `--duplicate`: 994 wins (98.7% to 99.7%), +2.460 points per game (+2.416 to +2.504) over 500 pairs; 10.6 s.
- **P009, speed:** on 3,479 requests from 40 random games (24.1 plays on average, 518 at most), a decision takes 74 µs on average, 44 µs at the median, 583 µs at the 99th percentile and 1.54 ms at most; the legal plays of the same requests take 41 µs each to generate. PubEval's games against Random last 56 rolls on average, against 97 between two random bots (200 games each, seed 1).
- **Manual test:** `uv run backgammon-arena human pubeval --seed 3`, scripted with a person who always types 1, plays a whole game to its end (PubEval wins a gammon) and reports it.
- **K003** (after P011): `make check` (as in K002); `make test-properties`, 3,865 tests at 2,000 examples per property in 4 min 15 s; `make docs`, with warnings as errors, builds the PubEval page and the new modules' API reference; `uv run lint-imports`, 16 contracts kept; `uv run pre-commit run --files` on the 19 files created or changed, every hook passed or had no file to check. `uv.lock` and every `pyproject.toml` are unchanged.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
