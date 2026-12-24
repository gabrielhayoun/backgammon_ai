# Implementation Plan: HeuristicPolicy

**File:** `.knowledge/artifacts/tickets/BG-32/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-32/spec.md`
**Task ID:** BG-32
**Created:** 2026-12-24
**Status:** Completed, uncommitted (the commit points are squashed into a single BG-32 commit after review)

---

## Progress Summary

**Status:** Done. All 12 steps and the 3 checkpoints passed; the 4 commit points (X001 to X004) stay unchecked, to be squashed into a single BG-32 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-32-heuristic-policy` is checked out from `main` at `a006ef0` ("feat(ai): merge the backgammon-arena CLI (BG-31) (#37)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run.
- Nothing is installed beyond `uv.lock`: the bot uses the standard library and the engine.
- BG-33 (`backgammon_ai/policies/`, the arena's registry), BG-24 (`backend/server/`, `main.py`) and BG-25 (the frontend, `contracts/`, `ci.yml`) run in parallel worktrees. Shared files get small edits only (spec Q012).
- No commit, push, merge or rebase: the work stays uncommitted on the branch for review.
- The prototype that measured the strength, the speed and the weights lives in the session's scratch folder, outside the repository.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q013 are decided in the spec (Q013 records the coordinator's note on the shared cube module, the registry order and the page name).

**Risks (from spec R###)**
- **R001-FALLBACK-ON-THE-EVENT-LOOP**: measured in P006 and on the final code in P012.
- **R002-SHOT-MODEL-APPROXIMATION**: documented in P003 and P011.
- **R003-WEIGHTS-OVERFIT**: the runs of spec Q005 are recorded below; the gate runs once, on the final code (P010).
- **R004-BASELINE-CUBE-IN-MATCHES**: the match rules are tested in P002.
- **R005-SHARED-FILE-CONFLICTS**: edits listed in P007, P009 and P011, and in the hand-off.
- **R006-TIMING-TESTS-UNDER-LOAD**: one generous timing test (P006).

## 1. Implementation Strategy

- **Sequencing.** The leaves first, each with its tests: the race measures, the cube rule, the shot model, the features. Then the policy (its choice, its cube methods, its properties), the timing test, the package's exports and the arena entry, the arena smoke run with the pool and the finished matches, the server's fallback, the 1,000-game gate run, the docs and the final validation.
- **Test first.** Each step writes its tests first, runs them and sees them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** ADR-002 (the AI package depends on the engine only), ADR-003 (plays are chosen among `legal_plays()` by id), ADR-012 (policies are pure, stateless and picklable; the fallback runs on the event loop; the resignation rule). The engine and the existing AI modules keep their behaviour.
- **Parallel work.** None inside the ticket: each step builds on the previous ones.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-32/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-32; BG-33 and BG-34, which build on it)
- Blueprint: Component 5 (Built-in AI); Open Questions (cube behaviour before `CubeStrategy`)
- PRD: FR-302, FR-303, SM-07, UAT-13
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-012-policy-agent-split-and-process-pool.md`
- Existing code:
  - `backend/ai/src/backgammon_ai/` (`policy.py`, `decisions.py`, `resignation.py`, `policies/random_policy.py`, `arena/registry.py`);
  - `backend/ai/tests/ai_test_matches.py` (`play_match`, hand-built states), `ai_test_policies.py`;
  - `backend/engine/src/backgammon_engine/movegen/fast.py` (make and unmake on counts), `movegen/reference.py` (`apply_play`);
  - `backend/engine/tests/strategies.py` (drawn positions);
  - `backend/server/src/backgammon_server/main.py` (`built_in_agents`).

## 2. Requirements Traceability

- **F001-RACE-MEASURES**: P001.
- **F002-SHOTS**: P003.
- **F003-FEATURES**: P004.
- **F004-CHOOSE-PLAY**, **F007-STATELESS-AND-PICKLABLE**: P005.
- **F005-CUBE-BASELINE**: P002 (the rule), P005 (the policy's methods).
- **F006-RESIGNATIONS**: P005.
- **F008-ARENA-ENTRY**, **F010-EXPORTS**: P007.
- **F009-SERVER-FALLBACK**: P009.
- **F011-DOCS**: P011.
- **N001-PURE-AND-DETERMINISTIC**: U013 (P005), I002 (P008).
- **N002-SPEED**: P006 (the test and the prototype's figures), P012 (the final code's figures).
- **N003-ALWAYS-LEGAL**: U013 (P005).
- **N004-NO-NEW-DEPENDENCIES**: deptry and `uv.lock` at K002 and K003.
- **N005-TYPES-AND-VALUES**: `make typecheck-backend` at every step; U010 (P005).
- **N006-COVERAGE**: the coverage report at every checkpoint.
- **N007-DOCSTRINGS**: every source step; doctests run with the tests.
- **N008-EXPLAINABLE**: the module docstring (P004) and the docs page (P011).
- **E001 to E013**:
  - P002: E010, E011, E012;
  - P003: E006;
  - P004: E004, E007, E008, E009;
  - P005: E001, E002, E003, E005, E013.
- **Deferred:** a Heuristic bot users can pick (M5), lookahead (M3), learned weights and `CubeStrategy` (M4) (spec, Out of Scope).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests use hand-built positions and real requests from `ai_test_matches`; no mocks (Z303).
- **Known values.** The shot table, the Keith adjustments and each feature on hand-built boards (Y404).
- **Properties.** Legal and deterministic choices, agreement with the engine's `apply_play`, the features' sums and signs, and finished matches, on the engine tests' drawn positions, sized by the active Hypothesis profile (Y414).
- **Integration.** An arena run through `main`, a real pool worker, the server's composition root, and the 1,000-game gate run (Y406).
- **Checkpoints.** K001 after the leaves; K002 after the policy and its wiring in the AI package; K003 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Leaves

- [x] **P001-RACE-MEASURES**: Contact, wastage and the Keith count, on counts.
  - **Purpose**: the race measures that the evaluation's race terms and the cube rule share (F001, C001, spec Q006).
  - **What to do**:
    1. Write `test_race.py`: U001 (contact: the start, two sides that have passed, a checker on the bar, symmetry) and U002 (each wastage adjustment alone and together, the Keith count of known boards), parametrised.
    2. Run it and see it fail.
    3. Write `policies/race.py`: `in_contact`, `wastage`, `keith_count` (L004, L005), with doctests.
  - **Interface/contract notes**: `in_contact(mine: Counts, theirs: Counts) -> bool`; `wastage(counts: Counts) -> int`; `keith_count(counts: Counts) -> int`.
  - **Implements**: F001, C001
  - **Files affected**:
    - **W001**: `backend/ai/src/backgammon_ai/policies/race.py` (create)
    - **W007**: `backend/ai/tests/test_race.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y404, PY405
    - **Avoids**: Z108, Z400
  - **Dependencies**: none
  - **Validation**: U001, U002; `uv run pytest backend/ai/tests/test_race.py -q`; `make typecheck-backend`.

- [x] **P002-CUBE-BASELINE**: The shared baseline cube rule.
  - **Purpose**: settle the blueprint's open question with a rule Heuristic and PubEval share (F005, C002, spec Q003).
  - **What to do**:
    1. Write `test_cube_baseline.py` (U008): race positions at, inside and outside the Keith margins for a double and a redouble; contact; take and drop around the take point; the three match rules; money sessions with and without the Jacoby rule.
    2. Run it and see it fail.
    3. Write `policies/cube_baseline.py`: `baseline_cube_action` and `baseline_double_response` (L006, L007), with the margins as named constants.
  - **Interface/contract notes**: both take a `DecisionRequest` of the right kind and return `Action.DOUBLE`/`Action.ROLL` and `Action.TAKE`/`Action.DROP`; the Keith test is computed in whole numbers (`8R - 7O`).
  - **Implements**: F005, C002, E010 to E012
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/policies/cube_baseline.py` (create)
    - **W008**: `backend/ai/tests/test_cube_baseline.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y404, Y220
    - **Avoids**: Z113, Z400
  - **Dependencies**: P001
  - **Validation**: U008; `uv run pytest backend/ai/tests/test_cube_baseline.py -q`; `make typecheck-backend`.

- [x] **P003-SHOT-MODEL**: The number of rolls that hit a blot.
  - **Purpose**: the blots' exposure, the most intricate feature (F002, C003, spec Q002).
  - **What to do**:
    1. Write the shot tests of `test_heuristic.py`: U003 (the standard table, one shooter at each distance from 1 to 24) and U004 (blocks, two shooters, a point that is not a blot, the bar rule, a closed board).
    2. Run them and see them fail.
    3. Write `policies/heuristic.py` with the precomputed ways to hit (M003) and `shots` (L002).
  - **Interface/contract notes**: `shots(board: Board, side: Side, point: Point) -> int`, from 0 to 36.
  - **Implements**: F002, C003, M003, E006
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/policies/heuristic.py` (create)
    - **W009**: `backend/ai/tests/test_heuristic.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y404, PY108
    - **Avoids**: Z400, PZ201
  - **Dependencies**: P001
  - **Validation**: U003, U004; `uv run pytest backend/ai/tests/test_heuristic.py -q`; `make typecheck-backend`.

- [x] **P004-FEATURES**: The terms of the evaluation.
  - **Purpose**: the documented evaluation, term by term (F003, C003, M001, M002, spec Q001).
  - **What to do**:
    1. Add U005 to `test_heuristic.py` (each term on hand-built boards, the modes, the total), and create `test_heuristic_properties.py` with U015 (sums, signs, modes and shot bounds on drawn boards).
    2. Run them and see them fail.
    3. Add `Features`, `features` and the weight tables to `heuristic.py` (L003), and the module docstring's table of weights.
  - **Interface/contract notes**: `Features` is frozen, slotted and keyword-only, with `total`; `features(board: Board, side: Side) -> Features` evaluates for `side`, the side that has just played.
  - **Implements**: F003, C003, M001, M002, E004, E007, E008, E009
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/policies/heuristic.py` (modify)
    - **W009**: `backend/ai/tests/test_heuristic.py` (modify)
    - **W010**: `backend/ai/tests/test_heuristic_properties.py` (create)
  - **Code quality**:
    - **Follows**: PY302, PY301, PY319, PY606, Y314, Y414
    - **Avoids**: PZ115, PZ201
  - **Dependencies**: P001, P003
  - **Validation**: U005, U015; `uv run pytest backend/ai/tests/test_heuristic.py backend/ai/tests/test_heuristic_properties.py -q`; `make typecheck-backend`.

### Work Package: The policy

- [x] **P005-HEURISTIC-POLICY**: The choice, the cube methods, resignations and pickling.
  - **Purpose**: the bot itself (F004, F006, F007, C004, spec Q004, Q007).
  - **What to do**:
    1. Add to `test_heuristic.py`: U006 (opening rolls, a safe hit, safety, bearing off, the bear-in), U007 (ties, one play), U009 (resignations through `policy_decision`), U010 (no instance dictionary, a pickled copy) and the cube methods returning the baseline's answers; add U013 and U014 to `test_heuristic_properties.py`.
    2. Run them and see them fail.
    3. Write `HeuristicPolicy` (L001): the counts after each play, the first highest total, and the cube methods.
  - **Interface/contract notes**: `HeuristicPolicy()`, `__slots__ = ()`; subclasses `Policy` with `@override` on its three methods.
  - **Implements**: F004, F005, F006, F007, C004, E001, E002, E003, E005, E013
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/policies/heuristic.py` (modify)
    - **W009**: `backend/ai/tests/test_heuristic.py` (modify)
    - **W010**: `backend/ai/tests/test_heuristic_properties.py` (modify)
  - **Code quality**:
    - **Follows**: Y220, PY102, PY302, PY606, Y414
    - **Avoids**: Z113, PZ200
  - **Dependencies**: P002, P004
  - **Validation**: U006, U007, U009, U010, U013, U014; `uv run pytest backend/ai -q`; `make typecheck-backend`.

- [x] **P006-SPEED**: Measure decisions and bound the worst case.
  - **Purpose**: the decision fits well inside the deadline, and the fallback cannot stall the event loop (N002, spec Q008).
  - **What to do**:
    1. Add U011 to `test_heuristic.py`: the crafted worst case (1-1, 1,654 plays, 15 blots facing 9 shooters) decides within 2.5 s, the best of three runs.
    2. Time the policy on the final code with the scratch timing script: positions from 100 random games (median, 99th percentile, maximum) and the crafted worst cases; record the figures and the load average below.
    3. Optimise only if a target is missed (PY600, PY601).
  - **Implements**: N002, S005
  - **Files affected**:
    - **W009**: `backend/ai/tests/test_heuristic.py` (modify)
  - **Code quality**:
    - **Follows**: PY601, Y411
    - **Avoids**: Z305, PY600
  - **Dependencies**: P005
  - **Validation**: U011; `uv run pytest backend/ai/tests/test_heuristic.py -q --durations=5`.

### Work Package: Wiring

- [x] **P007-EXPORTS-AND-REGISTRY**: The package's API and the arena's `heuristic` entry.
  - **Purpose**: make the bot importable and playable by name (F008, F010, C005, spec Q006, Q009).
  - **What to do**:
    1. Add U012: in `test_heuristic.py`, the exports of `backgammon_ai.policies` and of the root, and `Features`'s immutability; in `test_arena_registry.py`, the built-in bots by name (random, then heuristic) and a registry test that no longer fixes the full list; in `test_arena_cli.py`, a `--help` test that allows any padding and lists `heuristic`.
    2. Run them and see them fail.
    3. Export the names from `policies/__init__.py` and `backgammon_ai/__init__.py`; register `heuristic` in `arena/registry.py` and update the docstrings that list the bots.
  - **Implements**: F008, F010, C005
  - **Files affected**:
    - **W004**: `backend/ai/src/backgammon_ai/policies/__init__.py` (modify, shared)
    - **W005**: `backend/ai/src/backgammon_ai/__init__.py` (modify, shared)
    - **W006**: `backend/ai/src/backgammon_ai/arena/registry.py` (modify, shared)
    - **W009**: `backend/ai/tests/test_heuristic.py` (modify)
    - **W011**: `backend/ai/tests/test_arena_registry.py` (modify, shared)
    - **W012**: `backend/ai/tests/test_arena_cli.py` (modify, shared)
  - **Code quality**:
    - **Follows**: PY201, PY202, Y231
    - **Avoids**: Z109
  - **Dependencies**: P005
  - **Validation**: U012; `uv run pytest backend/ai -q`; `uv run lint-imports`.

- [x] **P008-ARENA-POOL-AND-MATCHES**: The arena smoke run, a real pool worker, finished matches.
  - **Purpose**: the bot plays through every path it will be used by (S006, F007, spec I001, I002, U016).
  - **What to do**:
    1. Add I001 (`main(["heuristic", "random", "--games", "50", "--seed", "3"])`: exit 0, at least 45 wins, twice the same report) and I002 (requests decided in-process and through `PolicyPool(workers=1)` agree) to `test_heuristic.py`; add U016 (heuristic against Random and against itself, 1-point matches that end) to `test_heuristic_properties.py`.
    2. Run them: they should pass at once, since they test wiring that P005 and P007 built; any failure is a bug to fix.
  - **Implements**: S006, F007, I001, I002
  - **Files affected**:
    - **W009**: `backend/ai/tests/test_heuristic.py` (modify)
    - **W010**: `backend/ai/tests/test_heuristic_properties.py` (modify)
  - **Code quality**:
    - **Follows**: Y406, Y414, Y403
    - **Avoids**: Z305, Z302
  - **Dependencies**: P007
  - **Validation**: I001, I002, U016; `uv run pytest backend/ai -q --durations=10`.

- [x] **P009-SERVER-FALLBACK**: The Random bot falls back to the heuristic bot.
  - **Purpose**: the production composition root wires `HeuristicPolicy` as the fallback (F009, S004, spec Q010).
  - **What to do**:
    1. Change `test_composition_root.py`'s fallback assertion to `HeuristicPolicy` (I003); run it and see it fail.
    2. In `main.py`, import `HeuristicPolicy`, pass `fallback=HeuristicPolicy()`, and update `built_in_agents`'s docstring.
  - **Implements**: F009, S004, I003
  - **Files affected**:
    - **W013**: `backend/server/src/backgammon_server/main.py` (modify, shared)
    - **W014**: `backend/server/tests/test_composition_root.py` (modify, shared)
  - **Code quality**:
    - **Follows**: Y103
    - **Avoids**: Z100
  - **Dependencies**: P007
  - **Validation**: I003; `uv run pytest backend/server/tests/test_composition_root.py -q`; `uv run lint-imports`.

### Work Package: Measure, document, validate

- [x] **P010-GATE-RUN**: The 1,000-game gate and a terminal session.
  - **Purpose**: S002 on the final evaluation, and the ticket's manual test (I004, I005).
  - **What to do**:
    1. `uv run backgammon-arena heuristic random --games 1000 --seed 1`: record the full output, and check at least 90% wins.
    2. A scripted session of `uv run backgammon-arena human heuristic --seed 30`, its answers piped from a scratch file, played to its end.
  - **Implements**: S002, S006
  - **Files affected**: none (results recorded below)
  - **Code quality**:
    - **Follows**: Y406
    - **Avoids**: tuning to the gate's seed (spec Q005)
  - **Dependencies**: P008
  - **Validation**: I004 (the gate), I005.

- [x] **P011-DOCS**: The heuristic page and the pointers to it.
  - **Purpose**: the evaluation explained on the AI docs page (F011, S008, spec Q011).
  - **What to do**:
    1. Write `.knowledge/03-ai/05-heuristic.md`: the evaluation and its table, the shot model, the race, the choice and its tie-break, the cube rule, resignations, speed, and how it is tested.
    2. Add it to the chapter's `index.md`; update `03-bot-ladder.md` (Heuristic done, the cube rule of Heuristic and PubEval, the fallback chain), the master index's chapter line, and `backend/ai/README.md`.
  - **Implements**: F011, S008, N008
  - **Files affected**:
    - **W015**: `.knowledge/03-ai/05-heuristic.md` (create)
    - **W016**: `.knowledge/03-ai/index.md` (modify, shared)
    - **W017**: `.knowledge/03-ai/03-bot-ladder.md` (modify, shared)
    - **W018**: `.knowledge/index.md` (modify, shared)
    - **W019**: `backend/ai/README.md` (modify, shared)
  - **Code quality**:
    - **Follows**: Y313 (docs say why), the knowledge-docs rules (one H1, no skipped levels, links within the folder)
    - **Avoids**: duplicating the API reference
  - **Dependencies**: P010
  - **Validation**: `make docs`.

- [x] **P012-FINAL-VALIDATION**: Every gate, on the final code.
  - **Purpose**: S007 and the hand-off.
  - **What to do**:
    1. `make check`; `make test-properties`; `make docs`; `uv run lint-imports`.
    2. `uv run pre-commit run --files <every created or changed file>`.
    3. The final timings (P006's script) and the gate run once more on the final code; record them.
    4. Update the spec's status and this plan's progress.
  - **Implements**: S005, S007
  - **Files affected**:
    - **W020**: `.knowledge/artifacts/tickets/BG-32/spec.md` (modify)
    - **W021**: `.knowledge/artifacts/tickets/BG-32/plan.md` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P011
  - **Validation**: I004; K003.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/src/backgammon_ai/policies/race.py`
  - **Action**: Create
  - **Purpose**: contact, wastage and the Keith count
  - **Related specs**: F001, C001
  - **Modified in steps**: P001
- [x] **W002**: `backend/ai/src/backgammon_ai/policies/cube_baseline.py`
  - **Action**: Create
  - **Purpose**: the baseline cube rule
  - **Related specs**: F005, C002
  - **Modified in steps**: P002
- [x] **W003**: `backend/ai/src/backgammon_ai/policies/heuristic.py`
  - **Action**: Create
  - **Purpose**: the shot model, the features and `HeuristicPolicy`
  - **Related specs**: F002 to F004, F007, C003, C004, M001 to M003
  - **Modified in steps**: P003, P004, P005
- [x] **W004**: `backend/ai/src/backgammon_ai/policies/__init__.py`
  - **Action**: Modify (shared, additive)
  - **Purpose**: export the new names
  - **Related specs**: F010
  - **Modified in steps**: P007
- [x] **W005**: `backend/ai/src/backgammon_ai/__init__.py`
  - **Action**: Modify (shared, additive)
  - **Purpose**: export the new names; the docstring mentions the bot
  - **Related specs**: F010
  - **Modified in steps**: P007
- [x] **W006**: `backend/ai/src/backgammon_ai/arena/registry.py`
  - **Action**: Modify (shared)
  - **Purpose**: register `heuristic`
  - **Related specs**: F008
  - **Modified in steps**: P007
- [x] **W007**: `backend/ai/tests/test_race.py`
  - **Action**: Create
  - **Purpose**: U001, U002
  - **Related specs**: F001
  - **Modified in steps**: P001
- [x] **W008**: `backend/ai/tests/test_cube_baseline.py`
  - **Action**: Create
  - **Purpose**: U008
  - **Related specs**: F005
  - **Modified in steps**: P002
- [x] **W009**: `backend/ai/tests/test_heuristic.py`
  - **Action**: Create
  - **Purpose**: U003 to U007, U009 to U012, I001, I002
  - **Related specs**: F002 to F010
  - **Modified in steps**: P003 to P008
- [x] **W010**: `backend/ai/tests/test_heuristic_properties.py`
  - **Action**: Create
  - **Purpose**: U013 to U016
  - **Related specs**: F002 to F004, N001, N003
  - **Modified in steps**: P004, P005, P008
- [x] **W011**: `backend/ai/tests/test_arena_registry.py`
  - **Action**: Modify (shared)
  - **Purpose**: the built-in bots by name
  - **Related specs**: F008
  - **Modified in steps**: P007
- [x] **W012**: `backend/ai/tests/test_arena_cli.py`
  - **Action**: Modify (shared)
  - **Purpose**: the `--help` test lists `heuristic` and allows any padding
  - **Related specs**: F008
  - **Modified in steps**: P007
- [x] **W013**: `backend/server/src/backgammon_server/main.py`
  - **Action**: Modify (shared)
  - **Purpose**: the Random bot's fallback
  - **Related specs**: F009
  - **Modified in steps**: P009
- [x] **W014**: `backend/server/tests/test_composition_root.py`
  - **Action**: Modify (shared)
  - **Purpose**: I003
  - **Related specs**: F009
  - **Modified in steps**: P009
- [x] **W015**: `.knowledge/03-ai/05-heuristic.md`
  - **Action**: Create
  - **Purpose**: the heuristic page
  - **Related specs**: F011
  - **Modified in steps**: P011
- [x] **W016** to **W019**: `.knowledge/03-ai/index.md`, `.knowledge/03-ai/03-bot-ladder.md`, `.knowledge/index.md`, `backend/ai/README.md`
  - **Action**: Modify (shared)
  - **Purpose**: the index entry, the ladder, the chapter line, the README
  - **Related specs**: F011
  - **Modified in steps**: P011
- [x] **W020**: `.knowledge/artifacts/tickets/BG-32/spec.md`
  - **Action**: Create
  - **Purpose**: the spec
  - **Related specs**: all
  - **Modified in steps**: before P001; status in P012
- [x] **W021**: `.knowledge/artifacts/tickets/BG-32/plan.md`
  - **Action**: Create
  - **Purpose**: this plan
  - **Related specs**: all
  - **Modified in steps**: every step

## 5. Integration Points (G###)

- **G001-PUBEVAL** (BG-33): `PubEvalPolicy.cube_action` and `respond_double` return `baseline_cube_action(request)` and `baseline_double_response(request)`; BG-33 records its arena results against `heuristic`.
  - **Connects**: `backgammon_ai.policies.pubeval` with `backgammon_ai.policies.cube_baseline`.
  - **Contract**: A004, A005.
  - **Implemented in**: P002.
- **G002-CLAUDE** (BG-34): the Claude agent falls back to `policy_decision(HeuristicPolicy(), request)`; its tests run `backgammon-arena claude heuristic` with a fake client.
  - **Connects**: `backgammon_ai.llm` with `backgammon_ai.policies.heuristic`.
  - **Contract**: A008, A009.
  - **Implemented in**: P005, P007.
- **G003-SERVER**: the Random bot's `PolicyAgent` falls back to `HeuristicPolicy()`.
  - **Connects**: `backgammon_server.main` with `backgammon_ai.policies`.
  - **Contract**: A008, A009.
  - **Implemented in**: P009.

## 6. Testing Checkpoints (K###)

- [x] **K001-LEAVES**: The race measures, the cube rule, the shot model and the features pass.
  - **After step**: P004
  - **Run**: `make lint-backend`; `make typecheck-backend`; `uv run pytest backend/ai -q`
  - **Validates**: U001 to U005, U008, U015, F001 to F003, F005
- [x] **K002-POLICY-AND-WIRING**: The policy, its timing, its exports, the arena entry, the pool, the matches and the server's fallback pass.
  - **After step**: P009
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `uv run lint-imports`
  - **Validates**: U006, U007, U009 to U014, U016, I001 to I003, F004, F006 to F010
- [x] **K003-EVERYTHING**: Every gate, the docs, the hooks, the measured runs.
  - **After step**: P012
  - **Run**:
    - `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    - `uv run pre-commit run --files <every created or changed file>`;
    - `uv run backgammon-arena heuristic random --games 1000 --seed 1`.
  - **Validates**: I004, I005, S001 to S008

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-32 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-PLAN**: The spec and the plan (squashed into a single BG-32 commit after review).
  - **After step**: before P001
  - **Includes files**: W020, W021
  - **Message template**: `docs: add the BG-32 spec and plan (BG-32)`
- [ ] **X002-LEAVES**: The race measures, the cube rule, the shot model and the features (squashed into a single BG-32 commit after review).
  - **After step**: P004
  - **Includes files**: W001 to W003, W007 to W010
  - **Message template**: `feat(ai): add the heuristic evaluation and the baseline cube rule (BG-32)`
- [ ] **X003-POLICY-AND-WIRING**: The policy, the arena entry and the server's fallback (squashed into a single BG-32 commit after review).
  - **After step**: P009
  - **Includes files**: W003 to W006, W009 to W014
  - **Message template**: `feat(ai): add HeuristicPolicy and make it the bots' fallback (BG-32)`
- [ ] **X004-DOCS**: The heuristic page and the pointers to it (squashed into a single BG-32 commit after review).
  - **After step**: P011
  - **Includes files**: W015 to W019
  - **Message template**: `docs: document the heuristic bot (BG-32)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F011, through U001 to U016 and I001 to I005.
- **Non-functional validation:**
  - N001 (U013, I002), N002 (U011, the recorded timings), N003 (U013);
  - N004 (deptry, `uv.lock`), N005 (`make typecheck-backend`, U010), N006 (the coverage reports);
  - N007 (doctests, ruff's docstring rules), N008 (the module docstring and the docs page).
- **Edge cases:** E001 to E013, as listed per step.
- **Manual testing:** play the heuristic bot from the terminal (the ticket's manual test); a scripted session stands in for it in the hand-off.
- **Acceptance criteria:** S001 to S008, mapped to the ticket's acceptance criteria and Definition of Done; the pull request and `ci-ok` follow the user's commit.

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 and K002 each leave a green tree; once committed, the single BG-32 commit.
- **Revert procedure:** the change is additive.
  - Delete `backend/ai/src/backgammon_ai/policies/race.py`, `cube_baseline.py`, `heuristic.py`, the new tests, `.knowledge/03-ai/05-heuristic.md` and this ticket's folder.
  - Restore from git: `backend/ai/src/backgammon_ai/__init__.py`, `policies/__init__.py`, `arena/registry.py`, `backend/ai/README.md`, `backend/ai/tests/test_arena_registry.py`, `test_arena_cli.py`, `backend/server/src/backgammon_server/main.py`, `backend/server/tests/test_composition_root.py`, `.knowledge/index.md` and the `03-ai` pages.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **F005, Q013: the shared cube module.** A coordinator's note during P004 reported that BG-33, merged first, adds `policies/cube_baseline.py` with `baseline_cube_action` and `baseline_double_response`, a placeholder rule, and states that this spec owns the rule. The answering function, first named `baseline_respond_double`, was renamed to match; the docs page is `05-heuristic.md` rather than `05-heuristic-bot.md`; `heuristic` is registered right after `random`, so the merged order reads random, heuristic, pubeval. The spec gained Q013 and follows.
- **L003: the rearmost opposing checker.** It is the first of the shooters, which are listed nearest the edge first (the bar counting as the edge), so no separate function finds it; in contact the opponent always has a checker left, and a helper's branch for "no checker" could never run.
- No other gap: every F###, S###, E###, U### and I### item is implemented and tested.

## Lessons Learned

- **Test the shot count on positions where only one thing changes.** A blot on White's 24-point is also in range of Black's home-board checkers, so a test meant to isolate the entry cost first counted 34 shots instead of 17; moving the blot in front of those checkers isolated it.
- **Notation marks a hit once.** Pointing on a blot with two checkers reads `13/7* 11/7`: the second checker lands on a point already hit.
- **Random is a poor sparring partner.** Every variant of the evaluation beat it by 99% or more, except one that counted pips alone, whose eighth game against Random, a hitting war, did not end within the arena's 10,000 steps; duplicate-dice runs between variants told them apart in 2,000 games.
- **A one-pass evaluation beats a faithful prototype.** The final code, one pass over the points with precomputed bit masks, decides two to four times faster than the prototype that read its weights from an object.
- **Timing on a shared machine varies twofold.** The same worst case took 25 to 51 ms with load averages of 8 to 10; the test's bound (2.5 s, best of three) leaves room for that and more.

## Key Decisions and Deviations From Plan

- **P003 to P005, Q006: one module for the evaluation and the policy.** `heuristic.py` holds the shot model, the features, the weights and `HeuristicPolicy`; `race.py` the race measures; `cube_baseline.py` the cube rule. The import graph stays acyclic: `heuristic` imports `cube_baseline` and `race`, `cube_baseline` imports `race`.
- **P004: the properties.** `test_heuristic_properties.py` was written right after the evaluation's unit tests, which drove the code; its four evaluation properties passed at once.
- **P005: `choose_play` works on tuples.** The counts after each play are rebuilt as tuples so that every function keeps the engine's `Counts` type; the cost is under a microsecond per play.
- **P007: tests that name the built-in bots.** The registry's tests check `random` and `heuristic` by name and the order of the first two, and the `--help` test allows any padding, so PubEval's entry, which is shorter than `heuristic`, breaks neither.
- **P009: the fallback's docstring** gives the measured times rather than a promise.
- **Cleanup.** The prototype, the tuning runs, the timing scripts, the scripted session and the run outputs live in the session's scratch folder, outside the repository; no file was deleted in the worktree.

## Validation Results

### Prototype runs before P001 (spec Q005, Q008)

The machine was shared with other agents' jobs; load averages are given where they matter.

- **Strength against Random**: the prototype won 200 of 200 games (seed 7), 73 of them gammons and 112 backgammons, at 119 games per second.
- **Weights**: the duplicate-dice runs of spec Q005, 2,000 games each, seeds 11 to 16.
- **Speed** (load 5 to 9): 2,762 to 8,436 decisions from random games, median 0.41 to 0.48 ms, 99th percentile 4.8 to 5.9 ms, maximum 12 to 15 ms; the crafted contact worst cases (1,654 to 1,842 plays, 15 blots facing 9 shooters) 90 to 167 ms; the crafted race worst cases (1,654 to 1,828 plays) 14 to 17 ms. Skipping already-covered rolls made it slower, and caching the shooters' reach saved about 10%, within the noise: neither is kept (PY600).

### Final code (P006, P008, P010, P012)

- **K001 (leaves):** ruff, the format check, 16 import contracts, deptry and mypy pass; the AI suite passes with every `backgammon_ai` file fully covered (1,300 statements, 286 branches).
- **K002 (policy and wiring):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 3,145 backend tests, 100% coverage (5,018 statements, 976 branches), the engine at 100% (1,600 statements, 444 branches); `uv run lint-imports` keeps 16 contracts.
- **P006, P012 (speed),** the scratch timing script on 100 random games (seed 2026) and the crafted worst cases, best of three runs each:

  | Load average | Decisions from games: median, 99th percentile, slowest | Crafted contact (1,654 to 1,842 plays) | Crafted race (1,654 to 1,828 plays) |
  |---|---|---|---|
  | 8 to 10 | 0.20 ms, 2.1 ms, 7.9 ms | 41 to 51 ms | 13 to 15 ms |
  | 8 to 9 | 0.15 ms, 1.7 ms, 7.1 ms | 23 to 29 ms | 7 to 8 ms |

  Every target of spec N002 is met: medians under 1 ms, 99th percentiles under 10 ms, worst cases under 250 ms. U011's worst case took about 25 ms a run in the suite.
- **P008:** the 50-game arena run (seed 3) won 50 of 50 games, 22 gammons and 24 backgammons, at 106 games per second; a spawned worker decided 21 requests (15 openings, the worst case, a double, a take or drop, a resignation) exactly as the policy did in-process; at the `ci` profile, the six properties take 25 s in all, the matches 4.4 s for 50 examples.
- **P010 (the gate):** `uv run backgammon-arena heuristic random --games 1000 --seed 1`, run on the final evaluation and again after the last docstring edits, gave byte-identical reports (`cmp`):

  ```text
  heuristic against random: 1,000 games from seed 1.
  Single money games without the cube; the players take turns at White.
  Each game has its own dice.

             Wins  Win rate  95% interval    Gammons  Backgammons  Points
  heuristic   998     99.8%  99.3% to 99.9%      366          522   2,408
  random        2      0.2%  0.1% to 0.7%          0            0       2

  Points per game for heuristic: +2.406, 95% interval +2.363 to +2.449.
  Win-rate interval: Wilson score.
  Points interval: normal approximation over 1,000 games.
  ```

  Standard error: `1,000 games in 24.9 s: 40.1 games per second.` at a load average of 21 to 27, then `1,000 games in 14.7 s: 67.9 games per second.` at about 8.
- **P010 (manual test):** `uv run backgammon-arena human heuristic --seed 31`, its answers piped from a scratch file, played a whole game: 19 choices, the first a notation the roll did not allow, which the terminal refused before taking the next answer; the heuristic bot won a gammon, and the report followed.
- **K003 (everything, on the final code):**
  - `make check` passes (exit 0, about 3 minutes at a load of 9 to 10): ruff, the format check (316 files), 16 import contracts, deptry for the four packages; mypy on each package; 3,145 backend tests with 100% coverage and the engine at 100%; the frontend's 1,184 tests in 45 files; the 170 context XML files.
  - `make test-properties` passes: 3,145 tests at the `ci` profile in 4 min 5 s.
  - `make docs` passes with warnings as errors: the heuristic page with its tables, and the API pages of `race`, `cube_baseline` and `heuristic`, whose module table renders as a table.
  - `uv run lint-imports`: 16 contracts kept.
  - `uv run pre-commit run --files` on the 21 created or changed files: every hook that applies passed, and none changed a file.
- **Test counts:** 129 new AI tests, from 430 to 559, and the backend total to 3,145:
  - 121 tests in four new files: 79 in `test_heuristic.py` (24 of them the shot table's distances), 20 in `test_cube_baseline.py`, 16 in `test_race.py`, 6 Hypothesis properties in `test_heuristic_properties.py`;
  - 6 new doctests (3 in `race.py`, 3 in `heuristic.py`) and 2 more cases in `test_arena_registry.py`.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
