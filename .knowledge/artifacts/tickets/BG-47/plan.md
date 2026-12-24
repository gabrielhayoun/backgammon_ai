# Implementation Plan: Evaluator contract and expectiminimax n-ply search

**File:** `.knowledge/artifacts/tickets/BG-47/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-47/spec.md`
**Task ID:** BG-47
**Created:** 2026-12-24
**Status:** Completed, uncommitted (the commit points are squashed into a single BG-47 commit after review)

---

## Progress Summary

**Status:** Done. All 14 steps and the 3 checkpoints passed; the gate passed (+0.082 points per game for 1 ply against 0 plies, interval +0.011 to +0.153, over 1,000 duplicate-dice games), with a thin margin: a confirming run measured +0.068 (−0.001 to +0.137), and both runs together +0.075 (+0.026 to +0.124). The 4 commit points (X001 to X004) stay unchecked, to be squashed into a single BG-47 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 14 / 14

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-47-expectiminimax-search` is checked out from `main` at `0b8f208` ("feat(ai): merge HeuristicPolicy, the first real bot and every agent's fallback (BG-32) (#45)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run.
- Nothing is installed beyond `uv.lock`: the search uses the standard library and the engine.
- BG-34 (`backgammon_ai/llm/`, the arena's registry), BG-26 (the frontend) and BG-35 (the server) run in parallel worktrees. Shared files get small, additive edits only (spec Q015).
- No commit, push, merge or rebase: the work stays uncommitted on the branch for review.
- The prototypes, the calibration studies, the exploratory arena runs and the timing script live in the session's scratch folder, outside the repository.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q016 are decided in the spec, Q001 to Q003 by the measurements of P005.

**Risks (from spec R###)**
- **R001-THE-SCALE-IS-WRONG**, **R002-ONE-SIDED-SCORES**, **R003-PUBEVAL-IS-NOT-A-VALUE**: measured in P005, before the evaluators are written.
- **R004-SPEED-AND-THE-DEADLINE**: measured in P010.
- **R005-CALIBRATION-OVERFIT**: the fit's data and seeds are recorded (P005, P006); the gate runs on a seed no study used (P011).
- **R006-SHARED-FILE-CONFLICTS**: edits listed in P008 and P013, and in the hand-off.
- **R007-TIMING-TESTS-UNDER-LOAD**: one generous timing test (P009).

## 1. Implementation Strategy

- **Sequencing.** The contract and the search first, on test evaluators whose values a test can work out by hand: the roll table, positions and their children, finished games, the search at 0 and n plies with its filter, the policy. Then the measurement that settles the scale (P005), and the evaluators it calls for. Then the wiring (the arena's entries, the exports, the import contracts), the cross-checks (brute force, pool, arena), the timings, the gate, the manual session, the docs and the final validation.
- **Test first.** Each step writes its tests first and sees them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** ADR-002 (the AI package depends on the engine only), ADR-003 (plays are chosen among `legal_plays()` by id), ADR-012 (policies and evaluators are pure, stateless and picklable; the deadline and the fallback). The engine and the existing bots keep their behaviour; BG-32's module only gains a public entry point.
- **Parallel work.** The gate run (P011) plays in the background while the docs are written.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-47/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-03-ACCOUNTS-PERSISTENCE.md` (BG-47; BG-48, which builds on it)
- Blueprint: Component 5 (Built-in AI); Decision 12; Risks 2 and 3
- PRD: FR-302, SM-09, US-24
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-012-policy-agent-split-and-process-pool.md`
- Existing code:
  - `backend/ai/src/backgammon_ai/` (`policy.py`, `decisions.py`, `policies/heuristic.py`, `policies/pubeval.py`, `policies/cube_baseline.py`, `arena/`);
  - `backend/ai/tests/ai_test_matches.py`, `ai_test_policies.py`;
  - `backend/engine/src/backgammon_engine/movegen/fast.py` (`legal_plays`), `movegen/reference.py` (`apply_play`), `match/scoring.py` (`win_level`);
  - `backend/engine/tests/strategies.py` (drawn positions).

## 2. Requirements Traceability

- **F001-POSITION**, **F002-EVALUATOR**: P002.
- **F003-ROLLS**: P001.
- **F004-CHILD-AND-RESULT**: P002.
- **F005-SEARCH**: P003.
- **F006-SEARCH-POLICY**: P004.
- **F007-HEURISTIC-EVALUATOR**, **F009-HEURISTIC-ON-COUNTS**: P006 (after P005's measurements).
- **F008-PUBEVAL-EVALUATOR**: P007.
- **F010-ARENA-ENTRIES**, **F011-EXPORTS**, **F012-IMPORT-CONTRACTS**: P008.
- **F013-DOCS**: P013.
- **N001-PURE-AND-DETERMINISTIC**: U017 (P009), the fixed roll order (P001).
- **N002-SPEED**: P010 (the measurements), I003 (P009).
- **N003-ALWAYS-LEGAL**: U017 (P009).
- **N004-NO-NEW-DEPENDENCIES**: deptry and `uv.lock` at K002 and K003.
- **N005-TYPES-AND-VALUES**: `make typecheck-backend` at every step.
- **N006-COVERAGE**: the coverage report at every checkpoint.
- **N007-DOCSTRINGS**: every source step; doctests run with the tests.
- **N008-PICKLABLE-AND-STATELESS**: U012 (P004, P006), U017 and I002 (P009).
- **N009-TESTS-STAY-QUICK**: the durations at K002 and K003.
- **E001 to E013**:
  - P002: E002;
  - P003: E003 to E009, E011, E012;
  - P004: E001, E006, E012;
  - P009: E010 (drawn positions);
  - P010: E013.
- **Deferred:** batching across nodes, a transposition table and a time budget (BG-48); a 2-ply arena bot (BG-48); the cube from the search's values (M4); a search bot in the product (M5) (spec, Out of Scope).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). The search is tested on in-memory test evaluators (`ai_test_evaluators.py`: a constant one and a pip-count one) and on real requests; no mocks (Z303).
- **Known values.** The roll table, finished results, a hand-worked 1-ply position, the two-sided score on hand-built positions (Y404).
- **Properties.** Children and finished results against the engine; legal, deterministic and picklable choices; the filter; 0-ply greed; a brute-force expectiminimax on small positions (Y414). Slow properties run on a fraction of the profile's examples.
- **Integration.** A short arena run through `main`, a real pool worker, a timing bound; the recorded gate run and a terminal session (Y406).
- **Checkpoints.** K001 after the search and the policy; K002 after the evaluators, the wiring and the cross-checks; K003 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: The contract and the search

- [x] **P001-ROLLS**: The 21 distinct rolls and their weights.
  - **Purpose**: the chance nodes' table (F003, C002, M002, spec Q006).
  - **What to do**:
    1. Write the roll tests of `test_search.py` (U001): 21 rolls, each pair once, the ways, weights summing to exactly one, the fixed order.
    2. Run them and see them fail.
    3. Write `search/rolls.py`: `Roll`, `ROLLS`, `ORDERED_ROLLS`, with doctests.
  - **Interface/contract notes**: `Roll(dice: Dice, ways: int)`, a named tuple with `weight`; `ROLLS` from 1-1 to 6-6.
  - **Implements**: F003, C002, M002
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/search/rolls.py` (create)
    - **W015**: `backend/ai/tests/test_search.py` (create)
  - **Code quality**:
    - **Follows**: PY114, PY108, PY319, Y404
    - **Avoids**: Z400
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/ai/tests/test_search.py -q`.

- [x] **P002-POSITIONS**: The contract's types, children and finished games.
  - **Purpose**: what the search and the evaluators exchange (F001, F002, F004, C001, M001, spec Q004).
  - **What to do**:
    1. Add U002 (children: a move, a hit, a bear-off, the empty play) and U003 (finished levels, games in progress) to `test_search.py`; create `ai_test_evaluators.py` (T001).
    2. Run them and see them fail.
    3. Write `search/evaluator.py` (`Position`, `Evaluator`) and, in `search/expectiminimax.py`, `child` and `points_won` (L001, L002).
  - **Interface/contract notes**: `Position(on_roll: Counts, opponent: Counts)`; `Evaluator.evaluate(positions: Sequence[Position]) -> Sequence[float]`, values for the side on roll, as a cubeless equity; `child(position, play) -> Position`; `points_won(position) -> int`.
  - **Implements**: F001, F002, F004, C001, M001, E002
  - **Files affected**:
    - **W002**: `backend/ai/src/backgammon_ai/search/evaluator.py` (create)
    - **W004**: `backend/ai/src/backgammon_ai/search/expectiminimax.py` (create)
    - **W014**: `backend/ai/tests/ai_test_evaluators.py` (create)
    - **W015**: `backend/ai/tests/test_search.py` (modify)
  - **Code quality**:
    - **Follows**: PY102, PY114, PY302, Y104
    - **Avoids**: PZ200, Z108
  - **Dependencies**: P001
  - **Validation**: U002, U003; `uv run pytest backend/ai/tests/test_search.py -q`; `make typecheck-backend`.

- [x] **P003-EXPECTIMINIMAX**: Plays and positions valued to any depth, with the filter.
  - **Purpose**: the reference search (F005, C003, spec Q005, Q007, Q008).
  - **What to do**:
    1. Add to `test_search.py`: U004 (0 plies), U005 (the hand-worked bear-off at 1 and 2 plies, a position's value), U006 (the filter), U008 (finished plays, the evaluator never sees a finished game, no call when every play finishes), the variant test and the settings tests (U010).
    2. Run them and see them fail.
    3. Write `Expectiminimax` (L003, L004): `play_values`, `position_value`, the 0-ply batch per node, the filter, the exact results; `check_settings`, `DEFAULT_TOP_K`.
  - **Interface/contract notes**: `Expectiminimax(evaluator, *, top_k=8, variant=STANDARD)`; `play_values(position, plays, *, plies) -> tuple[float | None, ...]`; `position_value(position, *, plies) -> float`; `InvalidConfigurationError` for a bad depth or filter.
  - **Implements**: F005, C003, E003 to E009, E011, E012
  - **Files affected**:
    - **W004**: `backend/ai/src/backgammon_ai/search/expectiminimax.py` (modify)
    - **W015**: `backend/ai/tests/test_search.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY317, Y104, Y404
    - **Avoids**: Z113, Z100, PZ201
  - **Dependencies**: P002
  - **Validation**: U004 to U006, U008, U010; `uv run pytest backend/ai/tests/test_search.py -q`; `make typecheck-backend`.

- [x] **P004-SEARCH-POLICY**: The search as a bot.
  - **Purpose**: `SearchPolicy` (F006, C004, spec Q009, Q010).
  - **What to do**:
    1. Write `test_search_policy.py`: the protocol, the defaults, refused settings (U010), the classic openings, ties (U007), the filter's effect, the cube baseline and the resignation rule (U011), pickling and no state (U012).
    2. Run them and see them fail.
    3. Write `search/policy.py` (L005) and `search/__init__.py`.
  - **Interface/contract notes**: `SearchPolicy(evaluator, plies=1, top_k=8)`, `__slots__ = ("evaluator", "plies", "top_k")`; subclasses `Policy` with `@override`.
  - **Implements**: F006, C004, E001, E006, E012
  - **Files affected**:
    - **W001**: `backend/ai/src/backgammon_ai/search/__init__.py` (create)
    - **W005**: `backend/ai/src/backgammon_ai/search/policy.py` (create)
    - **W017**: `backend/ai/tests/test_search_policy.py` (create)
  - **Code quality**:
    - **Follows**: Y220, PY102, PY606
    - **Avoids**: Z113, PZ201
  - **Dependencies**: P003
  - **Validation**: U007, U010 to U012; `uv run pytest backend/ai -q`; `make typecheck-backend`.

### Work Package: The evaluators

- [x] **P005-MEASURE-THE-SCALE**: Settle the open question by measurement.
  - **Purpose**: the contract's scale, and what each existing evaluation needs to reach it (spec Q001 to Q003, Q014).
  - **What to do** (in the scratch folder, outside the repository):
    1. Calibration studies: self-play games of each 0-ply bot; for every position after a play, the score of the side that has just played and the result; logistic fits, log losses and deciles, for the one-sided score, the plain difference, the two-sided score (overall, contact, race) and PubEval (overall, contact, race).
    2. Duplicate-dice arena runs, 400 games each on seeds 301 and 302: each candidate at 1 ply against its own 0-ply play, and against the heuristic bot.
    3. Refit the kept construction on its own 0-ply bot's self-play games; record everything in the spec and below.
  - **Implements**: Q001, Q002, Q003, Q014
  - **Files affected**: none (results recorded in the spec and below)
  - **Code quality**:
    - **Follows**: PY601 (measure first), Y406
    - **Avoids**: tuning on the gate's seed
  - **Dependencies**: P004
  - **Validation**: the recorded studies.

- [x] **P006-HEURISTIC-EVALUATOR**: The two-sided, calibrated heuristic.
  - **Purpose**: the evaluator the search bots play on (F007, F009, C005, M003, spec Q002, Q013).
  - **What to do**:
    1. Write `test_evaluators.py`'s heuristic tests (U013): the heuristic on counts equals the heuristic on the board; the score on hand-built positions and drawn boards; the equity's calibration, order and range; the start; batches; pickling. Add U009 (the blot the bar rule hides) to `test_search_policy.py`.
    2. Run them and see them fail.
    3. Add `features_from_counts` to `policies/heuristic.py`; write `evaluators/heuristic.py` (L006) with `SCALE` and `ROLL_VALUE`, and `evaluators/__init__.py`.
  - **Interface/contract notes**: `features_from_counts(mine, theirs) -> Features`; `position_score(position) -> float`; `HeuristicEvaluator()`, `__slots__ = ()`.
  - **Implements**: F007, F009, C005, M003
  - **Files affected**:
    - **W006**: `backend/ai/src/backgammon_ai/evaluators/__init__.py` (create)
    - **W007**: `backend/ai/src/backgammon_ai/evaluators/heuristic.py` (create)
    - **W009**: `backend/ai/src/backgammon_ai/policies/heuristic.py` (modify, additive)
    - **W017**: `backend/ai/tests/test_search_policy.py` (modify)
    - **W018**: `backend/ai/tests/test_evaluators.py` (create)
  - **Code quality**:
    - **Follows**: Y114, Y314, PY302, PY606
    - **Avoids**: Z113, Z200 (no private import across modules)
  - **Dependencies**: P005
  - **Validation**: U009, U013; `uv run pytest backend/ai -q`; `make typecheck-backend`.

- [x] **P007-PUBEVAL-EVALUATOR**: PubEval behind the contract.
  - **Purpose**: the second implementation of the contract, for its tests and BG-48's benchmarks (F008, C006, spec Q003).
  - **What to do**:
    1. Add U014 to `test_evaluators.py`: the array against `pubeval_position`, the equity against the score, the 0-ply search against `PubEvalPolicy` where no play breaks contact, a variant position, pickling.
    2. Run them and see them fail.
    3. Write `evaluators/pubeval.py` (L007): `pubeval_array`, `PubEvalEvaluator`, `CENTRE`, `SCALE`.
  - **Implements**: F008, C006
  - **Files affected**:
    - **W008**: `backend/ai/src/backgammon_ai/evaluators/pubeval.py` (create)
    - **W006**: `backend/ai/src/backgammon_ai/evaluators/__init__.py` (modify)
    - **W018**: `backend/ai/tests/test_evaluators.py` (modify)
  - **Code quality**:
    - **Follows**: Y114, PY302
    - **Avoids**: Z113
  - **Dependencies**: P006
  - **Validation**: U014; `uv run pytest backend/ai/tests/test_evaluators.py -q`.

### Work Package: Wiring and cross-checks

- [x] **P008-REGISTRY-EXPORTS-CONTRACTS**: The arena's search bots, the packages' names, the import contracts.
  - **Purpose**: make the bots playable by name and keep the search on its contract (F010 to F012, C007, spec Q011, Q012).
  - **What to do**:
    1. Add U015 to `test_search_policy.py`: the bots registered after `pubeval` on the heuristic evaluator at 0 and 1 ply; `--help` lists them; the packages' exports; the package root leaves them to their packages.
    2. Run them and see them fail.
    3. Register `heuristic-0ply` and `heuristic-1ply` in `arena/registry.py` (and its doctest and docstring); write the packages' `__all__`; add the import contract and extend the light-contracts list in the root `pyproject.toml`; one sentence in the root's docstring and in `policies/__init__.py`'s.
    4. Check that the new contract fails on a forbidden import (a probe line added and removed).
  - **Implements**: F010, F011, F012, C007
  - **Files affected**:
    - **W010**: `backend/ai/src/backgammon_ai/arena/registry.py` (modify, shared)
    - **W011**: `backend/ai/src/backgammon_ai/__init__.py` (modify, shared: docstring)
    - **W012**: `backend/ai/src/backgammon_ai/policies/__init__.py` (modify: docstring)
    - **W013**: `pyproject.toml` (modify, shared)
    - **W017**: `backend/ai/tests/test_search_policy.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202, Y231, Y104
    - **Avoids**: Z109, Z101
  - **Dependencies**: P006
  - **Validation**: U015; `uv run pytest backend/ai -q`; `uv run lint-imports`.

- [x] **P009-CROSS-CHECKS**: Brute force, properties, arena, pool and timing bound.
  - **Purpose**: the search agrees with its definition and the engine, and plays through every path it will be used by (S004, N001, N003, N008, spec I001 to I003).
  - **What to do**:
    1. Write `test_search_properties.py`: U016 (children and finished results against the engine), U017 (legal, deterministic, picklable), U018 (the brute force on small positions), U019 (0-ply greed and the filter).
    2. Add I001 (a 2-game duplicate run through `main`), I002 (a spawned worker decides as in-process) and I003 (a typical 1-ply decision within 2.5 s, the best of three) to `test_search_policy.py`.
    3. Run them: they should pass at once, since they test what P002 to P008 built; any failure is a bug to fix.
  - **Implements**: S004, N001, N003, N008, E010
  - **Files affected**:
    - **W016**: `backend/ai/tests/test_search_properties.py` (create)
    - **W017**: `backend/ai/tests/test_search_policy.py` (modify)
  - **Code quality**:
    - **Follows**: Y414, Y406, Y403
    - **Avoids**: Z305, Z302
  - **Dependencies**: P008
  - **Validation**: U016 to U019, I001 to I003; `uv run pytest backend/ai -q --durations=10`.

### Work Package: Measure, document, validate

- [x] **P010-TIMINGS**: Decision times at 1 ply, and a look at 2 plies.
  - **Purpose**: N002 and the default depth (spec Q009).
  - **What to do**: with the scratch timing script, time `heuristic-1ply` on every request with a choice from 60 games of the 0-ply bot (median, 90th and 99th percentiles, slowest), on crafted worst cases (best of three), and 2-ply on five positions from those games; record them with the load average.
  - **Implements**: N002, S007, E013
  - **Files affected**: none (results recorded below and in the spec)
  - **Code quality**:
    - **Follows**: PY601
    - **Avoids**: PY600
  - **Dependencies**: P009
  - **Validation**: the recorded timings.

- [x] **P011-GATE**: 1-ply against 0-ply, duplicate dice.
  - **Purpose**: the ticket's gate (S006, I004).
  - **What to do**: `uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate` on the final search and evaluator, seed 47 being one no study used; record the output, the time and the load.
  - **Implements**: S006
  - **Files affected**: none (results recorded below, in the spec and on the docs page)
  - **Code quality**:
    - **Follows**: Y406
    - **Avoids**: tuning on the gate's seed (spec Q014)
  - **Dependencies**: P009
  - **Validation**: I004: the lower end of the points-per-game interval above zero.

- [x] **P012-MANUAL-SESSION**: Play the 1-ply bot in the terminal.
  - **Purpose**: the ticket's manual test (I006).
  - **What to do**: `uv run backgammon-arena human heuristic-1ply --seed 30`, the answers piped from a scratch file, played to the end.
  - **Implements**: S006
  - **Files affected**: none
  - **Dependencies**: P008
  - **Validation**: I006.

- [x] **P013-DOCS**: The search page and the pointers to it.
  - **Purpose**: F013, S009 (spec Q016).
  - **What to do**:
    1. Write `.knowledge/03-ai/07-search.md`: playing it, the contract, the heuristic evaluator and its calibration, PubEval's adapter, the search, the speed, the gate, the tests, the next tickets.
    2. Add it to the chapter's `index.md`; update `03-bot-ladder.md` (the search done, the gate passed), the master index's chapter line and `backend/ai/README.md`.
  - **Implements**: F013, S009
  - **Files affected**:
    - **W019**: `.knowledge/03-ai/07-search.md` (create)
    - **W020**: `.knowledge/03-ai/index.md` (modify, shared)
    - **W021**: `.knowledge/03-ai/03-bot-ladder.md` (modify, shared)
    - **W022**: `.knowledge/index.md` (modify, shared)
    - **W023**: `backend/ai/README.md` (modify, shared)
  - **Code quality**:
    - **Follows**: Y313, the knowledge-docs rules (one H1, no skipped levels, links within the folder, Mermaid in fenced blocks)
    - **Avoids**: duplicating the API reference
  - **Dependencies**: P010, P011
  - **Validation**: `make docs`.

- [x] **P014-FINAL-VALIDATION**: Every gate, on the final code.
  - **Purpose**: S008 and the hand-off.
  - **What to do**:
    1. `make check`; `make test-properties`; `make docs`; `uv run lint-imports`.
    2. `uv run pre-commit run --files <every created or changed file>`.
    3. Update the spec's status and this plan's progress.
  - **Implements**: S008
  - **Files affected**:
    - **W024**: `.knowledge/artifacts/tickets/BG-47/spec.md` (modify)
    - **W025**: `.knowledge/artifacts/tickets/BG-47/plan.md` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P013
  - **Validation**: I005; K003.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/src/backgammon_ai/search/__init__.py`
  - **Action**: Create
  - **Purpose**: the search package's names
  - **Related specs**: F011
  - **Modified in steps**: P004, P008
- [x] **W002**: `backend/ai/src/backgammon_ai/search/evaluator.py`
  - **Action**: Create
  - **Purpose**: `Position` and `Evaluator`
  - **Related specs**: F001, F002, C001, M001
  - **Modified in steps**: P002
- [x] **W003**: `backend/ai/src/backgammon_ai/search/rolls.py`
  - **Action**: Create
  - **Purpose**: the roll table
  - **Related specs**: F003, C002, M002
  - **Modified in steps**: P001
- [x] **W004**: `backend/ai/src/backgammon_ai/search/expectiminimax.py`
  - **Action**: Create
  - **Purpose**: children, finished results, `Expectiminimax`
  - **Related specs**: F004, F005, C003
  - **Modified in steps**: P002, P003
- [x] **W005**: `backend/ai/src/backgammon_ai/search/policy.py`
  - **Action**: Create
  - **Purpose**: `SearchPolicy`
  - **Related specs**: F006, C004
  - **Modified in steps**: P004
- [x] **W006**: `backend/ai/src/backgammon_ai/evaluators/__init__.py`
  - **Action**: Create
  - **Purpose**: the evaluators' names
  - **Related specs**: F011
  - **Modified in steps**: P006, P007
- [x] **W007**: `backend/ai/src/backgammon_ai/evaluators/heuristic.py`
  - **Action**: Create
  - **Purpose**: the two-sided score and `HeuristicEvaluator`
  - **Related specs**: F007, C005, M003
  - **Modified in steps**: P006
- [x] **W008**: `backend/ai/src/backgammon_ai/evaluators/pubeval.py`
  - **Action**: Create
  - **Purpose**: `pubeval_array` and `PubEvalEvaluator`
  - **Related specs**: F008, C006
  - **Modified in steps**: P007
- [x] **W009**: `backend/ai/src/backgammon_ai/policies/heuristic.py`
  - **Action**: Modify (additive)
  - **Purpose**: `features_from_counts`
  - **Related specs**: F009
  - **Modified in steps**: P006
- [x] **W010**: `backend/ai/src/backgammon_ai/arena/registry.py`
  - **Action**: Modify (shared, additive)
  - **Purpose**: register `heuristic-0ply` and `heuristic-1ply`
  - **Related specs**: F010
  - **Modified in steps**: P008
- [x] **W011** and **W012**: `backend/ai/src/backgammon_ai/__init__.py`, `backend/ai/src/backgammon_ai/policies/__init__.py`
  - **Action**: Modify (docstrings only)
  - **Purpose**: where the search's names live
  - **Related specs**: F011
  - **Modified in steps**: P008
- [x] **W013**: `pyproject.toml`
  - **Action**: Modify (shared, additive)
  - **Purpose**: the search's import contract; the light-contracts list
  - **Related specs**: F012
  - **Modified in steps**: P008
- [x] **W014**: `backend/ai/tests/ai_test_evaluators.py`
  - **Action**: Create
  - **Purpose**: the test evaluators (T001)
  - **Related specs**: T001
  - **Modified in steps**: P002
- [x] **W015** to **W018**: `backend/ai/tests/test_search.py`, `test_search_properties.py`, `test_search_policy.py`, `test_evaluators.py`
  - **Action**: Create
  - **Purpose**: U001 to U019, I001 to I003
  - **Related specs**: F001 to F012
  - **Modified in steps**: P001 to P009
- [x] **W019**: `.knowledge/03-ai/07-search.md`
  - **Action**: Create
  - **Purpose**: the search page
  - **Related specs**: F013
  - **Modified in steps**: P013
- [x] **W020** to **W023**: `.knowledge/03-ai/index.md`, `.knowledge/03-ai/03-bot-ladder.md`, `.knowledge/index.md`, `backend/ai/README.md`
  - **Action**: Modify (shared)
  - **Purpose**: the index entry, the ladder, the chapter line, the README
  - **Related specs**: F013
  - **Modified in steps**: P013
- [x] **W024**: `.knowledge/artifacts/tickets/BG-47/spec.md`
  - **Action**: Create
  - **Purpose**: the spec
  - **Related specs**: all
  - **Modified in steps**: before P001; P005; status in P014
- [x] **W025**: `.knowledge/artifacts/tickets/BG-47/plan.md`
  - **Action**: Create
  - **Purpose**: this plan
  - **Related specs**: all
  - **Modified in steps**: every step

## 5. Integration Points (G###)

- **G001-BG-48-FAST-SEARCH**: the fast search is checked against `Expectiminimax`: the same values and plays on generated positions.
  - **Connects**: `backgammon_ai.search` with BG-48's search.
  - **Contract**: A006, A007 (`play_values`, `position_value`).
  - **Implemented in**: P003.
- **G002-M4-NETWORK**: the TD network implements `Evaluator`, returning the cubeless equity of the side on roll.
  - **Connects**: `backgammon_ai.search.evaluator` with the M4 network.
  - **Contract**: A001, A002.
  - **Implemented in**: P002.
- **G003-ARENA**: the arena plays the search bots by name.
  - **Connects**: `backgammon_ai.arena.registry` with `backgammon_ai.search` and `backgammon_ai.evaluators`.
  - **Contract**: A008, A010.
  - **Implemented in**: P008.

## 6. Testing Checkpoints (K###)

- [x] **K001-SEARCH-AND-POLICY**: The roll table, positions, the search and the policy pass.
  - **After step**: P004
  - **Run**: `make lint-backend`; `make typecheck-backend`; `uv run pytest backend/ai -q`
  - **Validates**: U001 to U008, U010 to U012, F001 to F006
- [x] **K002-EVALUATORS-AND-WIRING**: The evaluators, the arena's entries, the contracts and the cross-checks pass.
  - **After step**: P009
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `uv run lint-imports`
  - **Validates**: U009, U013 to U019, I001 to I003, F007 to F012
- [x] **K003-EVERYTHING**: Every gate, the docs, the hooks, the measured runs.
  - **After step**: P014
  - **Run**:
    - `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    - `uv run pre-commit run --files <every created or changed file>`.
  - **Validates**: I003 to I006, S001 to S009

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-47 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-PLAN**: The spec and the plan (squashed into a single BG-47 commit after review).
  - **After step**: before P001
  - **Includes files**: W024, W025
  - **Message template**: `docs: add the BG-47 spec and plan (BG-47)`
- [ ] **X002-SEARCH**: The contract, the rolls, expectiminimax and the policy (squashed into a single BG-47 commit after review).
  - **After step**: P004
  - **Includes files**: W001 to W005, W014, W015, W017
  - **Message template**: `feat(ai): add the evaluator contract and the expectiminimax search (BG-47)`
- [ ] **X003-EVALUATORS-AND-WIRING**: The evaluators, the arena's bots, the contracts and the cross-checks (squashed into a single BG-47 commit after review).
  - **After step**: P009
  - **Includes files**: W006 to W013, W016 to W018
  - **Message template**: `feat(ai): add the heuristic and PubEval evaluators and the search bots (BG-47)`
- [ ] **X004-DOCS**: The search page and the pointers to it (squashed into a single BG-47 commit after review).
  - **After step**: P013
  - **Includes files**: W019 to W023
  - **Message template**: `docs: document the n-ply search and its gate (BG-47)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F013, through U001 to U019 and I001 to I006.
- **Non-functional validation:**
  - N001 (U017, the roll order), N002 (P010, I003), N003 (U017);
  - N004 (deptry, `uv.lock`), N005 (`make typecheck-backend`), N006 (the coverage reports);
  - N007 (doctests, ruff's docstring rules), N008 (U012, U017, I002), N009 (the durations).
- **Edge cases:** E001 to E013, as listed per step.
- **Manual testing:** P012's terminal session.
- **Acceptance criteria:** S001 to S009, mapped to the ticket's acceptance criteria and Definition of Done; the pull request and `ci-ok` follow the user's commit.

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 and K002 each leave a green tree; once committed, the single BG-47 commit.
- **Revert procedure:** the change is additive.
  - Delete `backend/ai/src/backgammon_ai/search/`, `backend/ai/src/backgammon_ai/evaluators/`, the new tests, `ai_test_evaluators.py`, `.knowledge/03-ai/07-search.md` and this ticket's folder.
  - Restore from git: `backend/ai/src/backgammon_ai/__init__.py`, `policies/__init__.py`, `policies/heuristic.py`, `arena/registry.py`, `backend/ai/README.md`, `pyproject.toml`, `.knowledge/index.md` and the `03-ai` index and ladder pages.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **F005, Q012: the search is an object.** The spec first named two functions, `play_values` and `position_value`, each taking the evaluator, the position, the depth, the filter and the variant. Six parameters break ruff's PLR0913, which the project never waives, so P003 made them the methods of `Expectiminimax(evaluator, *, top_k, variant)`, each call naming its depth. The arithmetic, and so every value, is unchanged; the spec follows.
- **F011, Q012: the root does not re-export the search.** The spec first had the package root re-export the contract and the bots. `test_package.py` requires the root to export exactly the public names of the modules it lists, which would have meant the 12 names of `backgammon_ai.search` and the 4 of `backgammon_ai.evaluators`; P008 left both new packages to their own names, as the arena is, and added a sentence to the root's docstring. The spec follows.
- **Q015: the shared tests stay untouched.** `test_arena_registry.py` and `test_arena_cli.py` still pass with the new entries (their expectations name the first three bots and allow any padding), so the search bots' registration and `--help` are tested in `test_search_policy.py` instead.
- **I001: one short run.** The arena's reproducibility is BG-31's to test; the smoke run plays its two games once, which halves its time.
- No other gap: every F###, S###, E###, U### and I### item is implemented and tested.

## Lessons Learned

- **Measure the construction before the code.** The obvious adapter (negate BG-32's score for the other side) plays exactly as the heuristic bot at 0 plies and loses 0.3 points per game at 1 ply. A one-sided evaluation is not a value of the position, and only a 1-ply run against 0-ply shows it: calibration alone (log loss 0.527) did not.
- **A ranking function is not a value function.** PubEval chooses plays well but its scores barely predict the result across positions, and in races they predict it backwards; searching on them lost 1.4 points per game.
- **Calibrate on the evaluator's own games.** The fit on the one-sided heuristic's games gave a scale of 25.4 pips; on the two-sided 0-ply bot's own games, 22.9.
- **The machine's load doubles the arena's time.** The 1-ply bot played about a game a second at a load average near 4, 1.5 s a game during the gate (7 to 15) and 2.3 s near 14; size runs for the worst case and run them in the background.
- **A thin gate.** The exploratory runs measured +0.16 points per game at 1 ply against 0 plies; the gate, on a fresh seed, +0.082, clearing zero by 0.011; a confirming run, +0.068, missing it by 0.001. The true advantage is near +0.075, and at that size a 1,000-game run is a coin flip: size the next measurement at 2,400 games or more, once BG-48 makes them cheap, and expect a gammon-aware evaluator (M4) to widen the gap.

## Key Decisions and Deviations From Plan

- **P005 before P006, as planned, and it changed the evaluator.** The plan anticipated a calibrated transform of BG-32's score; the measurements replaced the one-sided score with the two-sided one, and kept a single logistic curve over the gammon-aware and the contact-or-race variants (spec Q002).
- **P006: `heuristic-0ply` is a new bot.** The two-sided evaluator's greedy play is not BG-32's: the arena registers it, and the gate compares 1 ply with it, the same evaluator at 0 plies.
- **P007: a PubEval adapter without a bot.** It satisfies the contract, plays PubEval's choices at 0 plies where no play breaks contact, and serves BG-48's benchmarks; the measurements rule out a `pubeval-1ply` (spec Q003).
- **P008: the import contract was probed.** A forbidden import added to `search/rolls.py` broke the new contract, and removing it restored the file and the 18 kept contracts.
- **P011: a confirming run.** Because the gate's margin was thin, the same command ran again on a fresh seed, 48; it is recorded below as a measurement, not as the gate.
- **Cleanup.** The prototypes, the calibration studies, the exploratory runs, the timing script, the terminal session's answers and every run's output live in the session's scratch folder, outside the repository; no file was deleted in the worktree.

## Validation Results

### The measurements before the evaluators (P005)

All in the scratch folder, on seeds other than the gate's; the machine was shared with other agents' jobs, at load averages of 4 to 15.

- **Calibration**, logistic fit of the result on the score of the side that has just played:

  | Score | Self-play games | Positions | Log loss (0.693 for a coin) |
  |---|---|---|---|
  | BG-32's one-sided score | heuristic, 2,000 (seed 101) | 102,127 | 0.527 (contact 0.569, race 0.230) |
  | plain difference of both sides' scores | the same | 102,127 | 0.519 |
  | two-sided score | the same | 102,127 | 0.498 (contact 0.548, race 0.152) |
  | two-sided score, the final fit | its own 0-ply bot, 4,000 (seed 101) | 194,331 | 0.490: scale 22.9, centre 4.3 |
  | PubEval's score | PubEval, 2,000 (seed 102) | 126,246 | 0.691 (contact 0.680; races: negative slope) |
  | PubEval, difference of both sides | the same | 126,246 | 0.689 |

- **Arena**, duplicate dice, the first bot's points per game:

  | First bot | Second bot | Games, seed | Points per game | 95% interval |
  |---|---|---|---|---|
  | one-sided, negated, 1 ply | heuristic | 100, 301 | −0.390 | −0.623 to −0.157 |
  | one-sided, negated, 1 ply | heuristic | 400, 302 | −0.305 | −0.415 to −0.195 |
  | two-sided, logistic (25.4, 4.0), 1 ply | the same at 0 plies | 400, 301 | +0.158 | +0.044 to +0.271 |
  | two-sided, gammon-aware fit, 1 ply | the same at 0 plies | 400, 301 | +0.083 | −0.032 to +0.197 |
  | two-sided, contact and race fits, 1 ply | the same at 0 plies | 400, 301 | +0.125 | +0.016 to +0.234 |
  | two-sided, logistic, 1 ply | heuristic | 400, 301 | +0.185 | +0.066 to +0.304 |
  | two-sided, logistic, 0 plies | heuristic | 1,000, 301 | +0.040 | −0.007 to +0.087 |
  | PubEval adapter, 1 ply | the same at 0 plies | 400, 301 | −1.423 | −1.546 to −1.299 |

  The 400-game runs at 1 ply took about 300 s with the one-sided score, and 900 s with the two-sided one, which evaluates both sides, at load averages of 8 to 15.

### Final code (P009 to P012)

- **K001, K002:** ruff, the format check, mypy `--strict`, 18 import contracts; the AI suite passes, with every module of `backgammon_ai.search` and `backgammon_ai.evaluators`, `policies/heuristic.py` and `arena/registry.py` at 100% line and branch coverage (448 statements, 94 branches).
- **P009:** the brute force agrees within 1e-12 on every drawn small position; the 2-game arena run takes about 3 s, the pool test about 1 s, and the typical 1-ply decision of I003 about 0.15 s a run at a load average near 10.
- **P010 (speed)**, the scratch timing script on 2,433 decisions with a choice from 60 games of the 0-ply bot (seed 2026), at a load average of 7 to 14, while the confirming run played:

  | Search | Median | 90th percentile | 99th percentile | Slowest |
  |---|---|---|---|---|
  | 0 plies | 0.28 ms | | | 8.3 ms |
  | 1 ply | 64.4 ms | 187.6 ms | 310.1 ms | 674.2 ms |

  A profile of 150 of those decisions (cProfile, which weighs pure Python more heavily) put 79% of the time in BG-32's `_features`, called twice per position, 13% in `legal_plays` and 2% in `child`: the evaluation, not the move generator, is what BG-48 should batch and reuse.

  Crafted positions at 1 ply, the best of three runs: BG-32's worst case with 1-1 (1,654 plays) 0.166 s and 2-2 (1,749 plays) 0.188 s; twelve blots a side face to face with 1-1 (673 plays) 0.095 s, 2-2 (732 plays) 0.081 s and 6-5 (137 plays) 0.196 s; the start with 6-5 0.105 s and 4-4 0.096 s. At 2 plies, five of the game positions took 0.04, 0.60, 1.15, 12.31 and 25.37 s.
- **P011 (the gate):** `uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate`, from 18:47:57 to 19:13:04 at a load average of 7 to 15:

  ```text
  heuristic-1ply against heuristic-0ply: 1,000 games from seed 47.
  Single money games without the cube; the players take turns at White.
  Each pair of games has the same dice, with the sides swapped.

                  Wins  Win rate  95% interval    Gammons  Backgammons  Points
  heuristic-1ply   541     54.1%  51.0% to 57.2%       60           17     635
  heuristic-0ply   459     45.9%  42.8% to 49.0%       82            6     553

  Points per game for heuristic-1ply: +0.082, 95% interval +0.011 to +0.153.
  Win-rate interval: Wilson score.
  Points interval: normal approximation over 500 pairs.
  ```

  Standard error: `1,000 games in 1506.9 s: 0.7 games per second.` Passed: the lower end, +0.011, is above zero.
- **P011 (a confirming run, a measurement):** the same command on seed 48, from 19:13:38 to 19:39:35 at a load average of 5 to 25 (`make check` and `make test-properties` ran beside it):

  ```text
  heuristic-1ply against heuristic-0ply: 1,000 games from seed 48.
  Single money games without the cube; the players take turns at White.
  Each pair of games has the same dice, with the sides swapped.

                  Wins  Win rate  95% interval    Gammons  Backgammons  Points
  heuristic-1ply   530     53.0%  49.9% to 56.1%       64           11     616
  heuristic-0ply   470     47.0%  43.9% to 50.1%       68            5     548

  Points per game for heuristic-1ply: +0.068, 95% interval -0.001 to +0.137.
  Win-rate interval: Wilson score.
  Points interval: normal approximation over 500 pairs.
  ```

  Standard error: `1,000 games in 1556.7 s: 0.6 games per second.` The same advantage, just short of clearing zero on its own. Pooled from the two reports, 1,000 pairs: +0.075, with an interval from +0.026 to +0.124 and a per-pair deviation of 0.80. At that advantage, one 1,000-game run clears zero with a probability of about 0.54; 2,000 games, 0.84; 2,400 games, 0.90.
- **P012 (manual test):** `uv run backgammon-arena human heuristic-1ply --seed 30`, its answers piped from a scratch file (always the first play listed), played a whole game: 12 choices by the person, and the 1-ply bot won a gammon; the report followed, and the command exited 0.
- **K003 (everything, on the final code):**
  - `make check` passes (exit 0): ruff, the format check, 18 import contracts, deptry for the four packages, mypy on each package; 4,271 backend tests in 4 min 2 s at 100% coverage (5,971 statements, 1,164 branches), the engine at 100% (1,600 statements, 444 branches); the frontend's 1,316 tests in 48 files; the 170 context XML files; the contract and the generated client up to date.
  - `make test-properties` passes: 4,271 tests at the `ci` profile in 5 min 45 s, at load averages of 10 to 25; the new properties take 72 s of it, 17 s for the brute force's 400 small positions.
  - `make docs` passes with warnings as errors: the search page, and the API pages of `backgammon_ai.search` and `backgammon_ai.evaluators`.
  - `uv run lint-imports`: 18 contracts kept.
  - `uv run pre-commit run --files` on the 25 created or changed files: every hook that applies passed, and none changed a file.
- **Test counts:** 97 new tests: 83 in four new files (35 in `test_search.py`, 26 in `test_search_policy.py`, 15 in `test_evaluators.py`, 6 of them Hypothesis properties, and 7 properties in `test_search_properties.py`) and 14 new doctests (13 in the new packages, 1 for `features_from_counts`); the AI package's suite counts 1,499 tests, the backend's 4,271.
