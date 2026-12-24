# Implementation Plan: Arena CLI

**File:** `.knowledge/artifacts/tickets/BG-31/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-31/spec.md`
**Task ID:** BG-31
**Created:** 2026-12-24
**Status:** Completed, uncommitted (the commit points are squashed into a single BG-31 commit after review)

---

## Progress Summary

**Status:** Done. All 15 steps and the 4 checkpoints passed; the 5 commit points (X001 to X005) stay unchecked, to be squashed into a single BG-31 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 15 / 15

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-31-arena-cli` is checked out from `main` at `c595908` ("feat(ai): merge the Policy and Agent contracts, RandomPolicy and the policy pool (BG-20) (#31)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run.
- Nothing is installed beyond `uv.lock`: the arena uses the standard library, the engine and the AI contracts.
- BG-17 (`frontend/`), BG-22 and BG-23 (`backend/server/`) run in parallel worktrees; this plan touches none of their folders, nor `backend/protocol/`. Shared files get small, additive edits only (spec Q016).
- No commit, push, merge or rebase: the work stays uncommitted on the branch for review.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q017 are decided in the spec.

**Risks (from spec R###)**
- **R001-ENGINE-BOUND-SPEED**: measured and recorded in P013; no optimisation here.
- **R002-TEST-TIME**: short runs; one 200-game integration run (P007); scripted dice for the narrator (P010).
- **R003-STATISTICAL-ASSUMPTIONS**: the report names its methods (P007).
- **R004-NOTATION-AMBIGUITY**: refused with a message (P003).
- **R005-AGENT-EVENT-LOOP**: one runner per run, checked by a test (P004, P011).
- **R006-SHARED-FILE-CONFLICTS**: edits listed in P011, P012 and P014, and in the final report.
- **R007-RESULTS-CHANGE-WITH-THE-CODE**: documented on the arena page (P014).

## 1. Implementation Strategy

- **Sequencing.** The leaves first, each with its tests: the arena's errors and `NotationError`, the statistics, the notation. Then the seats and the registry, the game loop and the series, the summary and its text (with the 200-game integration run). Then the terminal: the board text, the console and the seat, the narrator. Last, the command line and the console script, the package API and the import contracts, the measured 1,000-game runs, the docs, and the final validation.
- **Test first.** Each step writes its tests first, runs them and sees them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** ADR-002 (the AI package depends on the engine only), ADR-003 (plays are chosen among `legal_plays()`), ADR-004 (the decider checks every command), ADR-012 (policies are called in-process; agents keep their contract). The engine and the existing AI modules keep their behaviour.
- **Parallel work.** None inside the ticket: each step builds on the previous ones.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-31/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-31; BG-32 to BG-34, which build on it)
- Blueprint: Component 5 (Built-in AI); "Training ↔ AI" (the gating reuses the duplicate-dice runner)
- PRD: FR-311, US-24, SM-07, SM-11
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`, `ADR-012-policy-agent-split-and-process-pool.md`
- Existing code:
  - `backend/ai/src/backgammon_ai/` (`decisions.py`, `policy.py`, `agent.py`, `policies/random_policy.py`, `errors.py`);
  - `backend/ai/tests/ai_test_matches.py` (`play_match`, the loop this ticket turns into the arena's), `ai_test_policies.py`;
  - `backend/engine/tests/builders.py` (`notation`, `position`) and `strategies.py`, on pytest's `pythonpath`.

## 2. Requirements Traceability

- **F001-ARENA-PACKAGE**: P001 (skeleton), P011 (console script), P012 (exports).
- **F002-GAME-UNIT**, **F003-GAME-LOOP**: P005.
- **F004-SEATS**, **F006-REGISTRY**: P004.
- **F005-SERIES**: P006.
- **F007-STATISTICS**: P002.
- **F008-SUMMARY**, **F009-REPORT-TEXT**: P007.
- **F010-NOTATION**: P003.
- **F011-TERMINAL**: P008 (board), P009 (console and seat), P010 (narrator).
- **F012-CLI**: P011.
- **F013-ERRORS**: P001.
- **F014-IMPORT-CONTRACTS**: P012.
- **F015-DOCS**: P014.
- **N001-DETERMINISM**: U010 (P006), I002 (P011), the twin 1,000-game runs (P013).
- **N002-OFFLINE**: the contracts (P012).
- **N003-SPEED**: P013; test timings at K004.
- **N004-TYPES-AND-VALUES**: `make typecheck-backend` at every step; U017 (P012).
- **N005-NO-NEW-DEPENDENCIES**: deptry and `uv.lock` at K003 and K004.
- **N006-TESTABLE-IO**: P009, P011.
- **N007-COVERAGE**: the coverage report at every checkpoint.
- **N008-DOCSTRINGS**: every source step; doctests run with the tests.
- **N009-PLAIN-TEXT**: P007 to P010.
- **E001 to E016**:
  - P003: E015 (notation);
  - P004: E016;
  - P005: E001 to E005;
  - P006: E008;
  - P007: E006, E007, E010;
  - P009: E011, E015;
  - P011: E008, E009, E011 to E014.
- **Deferred:** matches and the cube in the arena, parallel runs, the engine speed-up (spec, Out of Scope).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests use real games, real seats, the engine's hand-built positions and scripted streams; no mocks (Z303).
- **Known inputs.** The statistics are checked against published Wilson values and hand-computed means (Y404).
- **Properties.** Notation round trips (and agreement with the engine tests' formatter), the board's mirror symmetry, and the Wilson interval's bounds, sized by the active Hypothesis profile (Y414).
- **Integration.** Whole runs: 200 Random-against-Random games, smoke runs through `main`, an agent through `main`, scripted terminal sessions, an interrupted run (Y406).
- **Checkpoints.** K001 after the leaves; K002 after the summary and its integration run; K003 after the command line, the API and the contracts; K004 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Leaves

- [x] **P001-ARENA-SKELETON-AND-ERRORS**: The arena subpackage, its errors, and `NotationError`.
  - **Purpose**: the arena's error hierarchy, and the package it lives in (F001, F013, C002, spec Q002, Q013).
  - **What to do**:
    1. Write `test_arena_errors.py`: every arena error is an `ArenaError` and an `AiError`; `UnknownBotError` is a `LookupError`; `InvalidSampleError` is a `ValueError`; `EndlessGameError` and `PlayerQuitError` are not. Add `NotationError` to `test_errors.py`'s invalid values (U001).
    2. Run them and see them fail.
    3. Write `arena/__init__.py` (docstring only, for now) and `arena/errors.py`; add `NotationError` to `errors.py`, and widen `InvalidConfigurationError`'s docstring to the arena's settings.
  - **Implements**: F001, F013, C002
  - **Files affected**:
    - **W001**: `backend/ai/src/backgammon_ai/arena/__init__.py` (create)
    - **W002**: `backend/ai/src/backgammon_ai/arena/errors.py` (create)
    - **W005**: `backend/ai/src/backgammon_ai/errors.py` (modify)
    - **W015**: `backend/ai/tests/test_arena_errors.py` (create)
    - **W026**: `backend/ai/tests/test_errors.py` (modify)
  - **Code quality**:
    - **Follows**: PY501, PY507
    - **Avoids**: PY509
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/ai -q`; `make typecheck-backend`.

- [x] **P002-STATISTICS**: The Wilson interval and the mean's normal-approximation interval.
  - **Purpose**: the intervals the report gives (F007, C003, spec Q007).
  - **What to do**:
    1. Write `test_arena_stats.py`: the known values of U002 and U003, parametrised; the refused samples of U004; the property U020 (bounds, the observed rate inside, the mirror).
    2. Run it and see it fail.
    3. Write `arena/stats.py`: `Interval`, `wilson_interval`, `mean_interval`, with doctests (L004, L005).
  - **Interface/contract notes**: `Interval(low, high)` is frozen and slotted. Both functions take `confidence=0.95` and raise `InvalidSampleError` (V006).
  - **Implements**: F007, C003, M005, V006
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/arena/stats.py` (create)
    - **W016**: `backend/ai/tests/test_arena_stats.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y404, Y414, PY405
    - **Avoids**: Z400
  - **Dependencies**: P001
  - **Validation**: U002 to U004, U020; `uv run pytest backend/ai/tests/test_arena_stats.py -q`; `make typecheck-backend`.

- [x] **P003-NOTATION**: Writing plays, and finding the play a text names.
  - **Purpose**: the notation the terminal shows and reads, and BG-34 can reuse (F010, C001, spec Q010).
  - **What to do**:
    1. Write `test_notation.py`: the formats of U005; the matches and refusals of U006, on positions built with the engine tests' `builders.position`; the properties of U018 (round trip, reversed moves, agreement with `builders.notation`).
    2. Run it and see it fail.
    3. Write `notation.py`: `play_notation`, `find_play` (L007).
    4. Export both from the package root, and add `notation` to `test_package.py`'s modules.
  - **Interface/contract notes**: `find_play(text, plays) -> PlayId` raises `NotationError` with a message for malformed text, no match and several matches.
  - **Implements**: F010, C001, E015
  - **Files affected**:
    - **W004**: `backend/ai/src/backgammon_ai/notation.py` (create)
    - **W006**: `backend/ai/src/backgammon_ai/__init__.py` (modify)
    - **W017**: `backend/ai/tests/test_notation.py` (create)
    - **W025**: `backend/ai/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY513, Y404, Y414, PY201
    - **Avoids**: Z108
  - **Dependencies**: P001
  - **Validation**: U005, U006, U018; `uv run pytest backend/ai -q`; `make typecheck-backend`; `make lint-backend`.

### Work Package: Seats, registry and games

- [x] **P004-SEATS-AND-REGISTRY**: The seats, the bots and their registry.
  - **Purpose**: the extension point for bots, and the one interface the loop drives (F004, F006, C004, C005, spec Q003, Q004).
  - **What to do**:
    1. Write `ai_test_arena.py` (test helpers: an asynchronous agent that wraps a policy and records its event loop, scripted dice, a spy observer, a seat that interrupts) and `test_arena_registry.py`: U007 and U008.
    2. Run it and see it fail.
    3. Write `arena/seats.py` (`Seat`, `PolicySeat`, `AgentSeat`) and `arena/registry.py` (`PolicyBot`, `AgentBot`, `Bot`, `Registry`, `bot_seat`, `HUMAN`, `REGISTRY`).
  - **Interface/contract notes**: `build` takes a seeded `random.Random`. `Registry` refuses duplicate, reserved and malformed names (V003 to V005). `get` raises `UnknownBotError` naming the known bots.
  - **Implements**: F004, F006, C004, C005, M006, E016
  - **Files affected**:
    - **W007**: `backend/ai/src/backgammon_ai/arena/seats.py` (create)
    - **W008**: `backend/ai/src/backgammon_ai/arena/registry.py` (create)
    - **W018**: `backend/ai/tests/test_arena_registry.py` (create)
    - **W024**: `backend/ai/tests/ai_test_arena.py` (create)
  - **Code quality**:
    - **Follows**: Y231, Y114, Y220, Y105, PY102, PY111
    - **Avoids**: PZ113, PZ201, PZ112, Z113
  - **Dependencies**: P001
  - **Validation**: U007, U008; `uv run pytest backend/ai -q`; `make typecheck-backend`.

- [x] **P005-GAME-LOOP**: One money game between two seats.
  - **Purpose**: the loop every arena game runs (F002, F003, C006, spec Q001).
  - **What to do**:
    1. Write `test_arena_games.py`'s game tests: U009 (a game ends with `GameWon`; an opening tie draws again; forced decisions never reach the seat; the bound raises; the observer sees every event and the last state).
    2. Run them and see them fail.
    3. Write `arena/games.py`: `ARENA_SETTINGS`, `MOST_DECISIONS`, `Observer`, `dice_roller`, `play_game` (L001).
  - **Interface/contract notes**: `play_game(white, black, *, roll, observer=None, most_decisions=MOST_DECISIONS) -> GameWon`.
  - **Implements**: F002, F003, C006, M007, E001 to E005
  - **Files affected**:
    - **W009**: `backend/ai/src/backgammon_ai/arena/games.py` (create)
    - **W019**: `backend/ai/tests/test_arena_games.py` (create)
  - **Code quality**:
    - **Follows**: Y221, Y103, PY108, Y314
    - **Avoids**: re-implementing a rule (ADR-004), Z402
  - **Dependencies**: P004
  - **Validation**: U009; `uv run pytest backend/ai/tests/test_arena_games.py -q`; `make typecheck-backend`.

- [x] **P006-SERIES**: Series of games, seats that alternate, and duplicate dice.
  - **Purpose**: reproducible runs, in pairs when asked (F005, C006, spec Q005, Q006).
  - **What to do**:
    1. Add U010 to `test_arena_games.py`: colours alternate; the same seed gives the same records and another seed different ones; the games of a duplicate pair draw the same dice in the same order, with the colours swapped; `Series` refuses zero games and odd duplicate runs.
    2. Run them and see them fail.
    3. Add `Series`, `GameRecord`, `dice_source`, `bot_source` and `play_series` to `arena/games.py` (L002, L003).
  - **Interface/contract notes**: `play_series(first, second, series, *, observer=None) -> Iterator[GameRecord]`; `GameRecord.first_won` and `first_points`.
  - **Implements**: F005, C006, M001, M002, V001, V002, E008
  - **Files affected**:
    - **W009**: `backend/ai/src/backgammon_ai/arena/games.py` (modify)
    - **W019**: `backend/ai/tests/test_arena_games.py` (modify)
  - **Code quality**:
    - **Follows**: PY305, PY301, Y103
    - **Avoids**: Z206, Z208, PZ201
  - **Dependencies**: P005
  - **Validation**: U010; `uv run pytest backend/ai/tests/test_arena_games.py -q`; `make typecheck-backend`.

### Work Package: Results

- [x] **P007-SUMMARY-AND-REPORT**: The summary of a run and its text.
  - **Purpose**: wins, points per game, gammons and backgammons, with their intervals (F008, F009, C007, spec Q007).
  - **What to do**:
    1. Write `test_arena_report.py`: U011 and U012 on hand-built records, and I001 (200 Random-against-Random games: both intervals contain the even result).
    2. Run it and see it fail.
    3. Write `arena/report.py`: `Tally`, `Summary`, `summarize`, `labels`, `format_report` (L006).
  - **Implements**: F008, F009, C007, M003, M004, E006, E007, E010
  - **Files affected**:
    - **W010**: `backend/ai/src/backgammon_ai/arena/report.py` (create)
    - **W020**: `backend/ai/tests/test_arena_report.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y100, Y406, Y404
    - **Avoids**: Z107, Z300
  - **Dependencies**: P002, P006
  - **Validation**: U011, U012, I001; `uv run pytest backend/ai -q --durations=5`; `make typecheck-backend`.

### Work Package: Terminal

- [x] **P008-BOARD-TEXT**: The board as text, from either side.
  - **Purpose**: what a person sees before each choice (F011, C008, L008).
  - **What to do**:
    1. Write `test_arena_terminal.py`'s board tests: U013 (golden texts) and U019 (mirror property).
    2. Run them and see them fail.
    3. Write `board_text` in `arena/terminal.py`.
  - **Implements**: F011, C008, N009
  - **Files affected**:
    - **W011**: `backend/ai/src/backgammon_ai/arena/terminal.py` (create)
    - **W021**: `backend/ai/tests/test_arena_terminal.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y314, Y414
    - **Avoids**: Z400, Z402
  - **Dependencies**: P001
  - **Validation**: U013, U019; `uv run pytest backend/ai/tests/test_arena_terminal.py -q`.

- [x] **P009-CONSOLE-AND-TERMINAL-SEAT**: A person's seat at the terminal.
  - **Purpose**: playing by typing moves, never re-implementing a rule (F011, C008, L009, spec Q009).
  - **What to do**:
    1. Add U014 to `test_arena_terminal.py`: the console's echo and end of input; forced decisions without reading; plays by number and by notation; each bad input's message, then a good answer; `q` and the end of input; the action prompts on BG-20's states.
    2. Run them and see them fail.
    3. Add `Console` and `TerminalSeat` to `arena/terminal.py`.
  - **Implements**: F011, C008, E011, E015
  - **Files affected**:
    - **W011**: `backend/ai/src/backgammon_ai/arena/terminal.py` (modify)
    - **W021**: `backend/ai/tests/test_arena_terminal.py` (modify)
  - **Code quality**:
    - **Follows**: Y103, PY513, Y404
    - **Avoids**: Z303, Z402
  - **Dependencies**: P003, P004, P008
  - **Validation**: U014; `uv run pytest backend/ai/tests/test_arena_terminal.py -q`; `make typecheck-backend`.

- [x] **P010-NARRATOR**: The game told by colour.
  - **Purpose**: the person follows the bot's moves (F011, C008).
  - **What to do**:
    1. Add U015 to `test_arena_terminal.py`: the lines for a game's start, an opening tie, an opening, a roll, a play, a pass and wins at each level, from a scripted-dice game and from single events.
    2. Run them and see them fail.
    3. Add `Narrator` to `arena/terminal.py`.
  - **Implements**: F011, C008
  - **Files affected**:
    - **W011**: `backend/ai/src/backgammon_ai/arena/terminal.py` (modify)
    - **W021**: `backend/ai/tests/test_arena_terminal.py` (modify)
  - **Code quality**:
    - **Follows**: Y221, PY603
    - **Avoids**: Z402
  - **Dependencies**: P005, P009
  - **Validation**: U015; `uv run pytest backend/ai/tests/test_arena_terminal.py -q`.

### Work Package: Command line and package

- [x] **P011-COMMAND-LINE**: `backgammon-arena` and its `main`.
  - **Purpose**: the command the ticket asks for, testable with injected streams (F012, C009, spec Q008, Q015).
  - **What to do**:
    1. Write `test_arena_cli.py`: U016, I002 (smoke runs, twice identical, duplicate), I003 (an agent through `main`), I004 (scripted terminal sessions), I005 (an interrupt).
    2. Run it and see it fail.
    3. Write `arena/cli.py` (L010), and add the console script to `backend/ai/pyproject.toml`; run `uv sync`.
  - **Interface/contract notes**: `main(argv=None, *, registry=REGISTRY, stdin=None, stdout=None, stderr=None) -> int`; exit statuses 0, 2 and 130.
  - **Implements**: F012, C009, E008, E009, E011 to E014
  - **Files affected**:
    - **W012**: `backend/ai/src/backgammon_ai/arena/cli.py` (create)
    - **W013**: `backend/ai/pyproject.toml` (modify, shared)
    - **W022**: `backend/ai/tests/test_arena_cli.py` (create)
    - **W028**: `uv.lock` (modify, by `uv sync`, if it changes)
  - **Code quality**:
    - **Follows**: Y103, PY503, PY514, Y406
    - **Avoids**: Z102, Z305
  - **Dependencies**: P007, P010
  - **Validation**: U016, I002 to I005; `uv run pytest backend/ai -q`; `uv run backgammon-arena --help`; `make typecheck-backend`; `make lint-backend`.

- [x] **P012-PACKAGE-API-AND-CONTRACTS**: The arena's exports and its import contracts.
  - **Purpose**: one place to import the arena from, and checked boundaries (F001, F014, C010, spec Q002, Q014).
  - **What to do**:
    1. Write `test_arena_package.py`: the arena exports exactly its modules' public names; the console script is declared; the value objects are frozen and slotted (U017).
    2. Run it and see it fail.
    3. Fill `arena/__init__.py`; add the two contracts and the notation module to the root `pyproject.toml`; run `uv run lint-imports`.
    4. On a scratch copy outside the repository, inject a violation of each new contract and see it break.
  - **Implements**: F001, F014, C010, N002
  - **Files affected**:
    - **W001**: `backend/ai/src/backgammon_ai/arena/__init__.py` (modify)
    - **W023**: `backend/ai/tests/test_arena_package.py` (create)
    - **W027**: `pyproject.toml` (modify, shared)
  - **Code quality**:
    - **Follows**: PY200, PY201, PY202
    - **Avoids**: Z101, Z100
  - **Dependencies**: P011
  - **Validation**: U017; `uv run lint-imports`; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

### Work Package: Measure, document, validate

- [x] **P013-MEASURED-RUNS**: 1,000 Random-against-Random games, twice, timed and profiled.
  - **Purpose**: the reproducibility and speed the ticket asks for (S003, S007, N001, N003, spec Q012).
  - **What to do**:
    1. Run `uv run backgammon-arena random random --games 1000 --seed 1` twice, saving standard output to the session's scratch folder; compare them.
    2. Profile a run with `cProfile` (output in the scratch folder) and record where the time goes.
    3. Record the report, the timing and the load in the plan's validation results.
  - **Implements**: S003, S007, N001, N003
  - **Files affected**: none (outputs outside the repository)
  - **Code quality**:
    - **Follows**: PY601
    - **Avoids**: PY600
  - **Dependencies**: P011
  - **Validation**: identical outputs; the timing recorded.

- [x] **P014-DOCS**: The arena page and every pointer to it.
  - **Purpose**: the docs of the DoD (F015, spec Q017).
  - **What to do**:
    1. Write `.knowledge/03-ai/04-arena.md`: running it, the game unit, the numbers, duplicate dice, seeds, playing a bot yourself, adding a bot, speed (from P013), how it is tested.
    2. List it in the chapter's `index.md`; point to it from `03-bot-ladder.md` and `01-agent-contracts.md`; mention it in the master index's chapter line, `backend/ai/README.md` and `AGENTS.md`'s quick reference.
    3. Build the docs.
  - **Implements**: F015, S009
  - **Files affected**:
    - **W014**: `backend/ai/README.md` (modify)
    - **W029**: `AGENTS.md` (modify, shared)
    - **W030**: `.knowledge/index.md` (modify, shared)
    - **W031**: `.knowledge/03-ai/04-arena.md` (create)
    - **W032**: `.knowledge/03-ai/index.md` (modify)
    - **W033**: `.knowledge/03-ai/03-bot-ladder.md` (modify)
    - **W034**: `.knowledge/03-ai/01-agent-contracts.md` (modify)
  - **Code quality**:
    - **Follows**: the knowledge-docs rules (one H1, no skipped levels, links within the folder only, Mermaid fences)
    - **Avoids**: Z113 (docs describe what exists)
  - **Dependencies**: P013
  - **Validation**: `make docs`.

- [x] **P015-FINAL-VALIDATION**: Every gate, the hooks and a scripted terminal session.
  - **Purpose**: S008 and the hand-off.
  - **What to do**:
    1. `make check`; `make test-properties`; `make docs`; `uv run lint-imports`.
    2. `uv run pre-commit run --files <every created or changed file>`.
    3. A scripted terminal session through the console script, its transcript kept in the scratch folder.
    4. Update the spec's status and this plan's summary and logs.
  - **Implements**: S008, I006
  - **Files affected**:
    - **W035**: `.knowledge/artifacts/tickets/BG-31/spec.md` (modify: status)
    - **W036**: `.knowledge/artifacts/tickets/BG-31/plan.md` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P012, P014
  - **Validation**: I006; all commands above pass.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/src/backgammon_ai/arena/__init__.py`
  - **Action**: Create
  - **Purpose**: the arena's docstring and exports
  - **Related specs**: F001, C010
  - **Modified in steps**: P001, P012
- [x] **W002**: `backend/ai/src/backgammon_ai/arena/errors.py`
  - **Action**: Create
  - **Purpose**: `ArenaError` and its subclasses
  - **Related specs**: F013, C002
  - **Modified in steps**: P001
- [x] **W003**: `backend/ai/src/backgammon_ai/arena/stats.py`
  - **Action**: Create
  - **Purpose**: `Interval`, `wilson_interval`, `mean_interval`
  - **Related specs**: F007, C003
  - **Modified in steps**: P002
- [x] **W004**: `backend/ai/src/backgammon_ai/notation.py`
  - **Action**: Create
  - **Purpose**: `play_notation`, `find_play`
  - **Related specs**: F010, C001
  - **Modified in steps**: P003
- [x] **W005**: `backend/ai/src/backgammon_ai/errors.py`
  - **Action**: Modify
  - **Purpose**: `NotationError`; `InvalidConfigurationError`'s docstring
  - **Related specs**: F013
  - **Modified in steps**: P001
- [x] **W006**: `backend/ai/src/backgammon_ai/__init__.py`
  - **Action**: Modify
  - **Purpose**: the notation's names; the docstring's note on the arena
  - **Related specs**: F010, Q002
  - **Modified in steps**: P003
- [x] **W007**: `backend/ai/src/backgammon_ai/arena/seats.py`
  - **Action**: Create
  - **Purpose**: `Seat`, `PolicySeat`, `AgentSeat`
  - **Related specs**: F004, C004
  - **Modified in steps**: P004
- [x] **W008**: `backend/ai/src/backgammon_ai/arena/registry.py`
  - **Action**: Create
  - **Purpose**: the bots, the registry, `bot_seat`, `REGISTRY`
  - **Related specs**: F006, C005
  - **Modified in steps**: P004
- [x] **W009**: `backend/ai/src/backgammon_ai/arena/games.py`
  - **Action**: Create
  - **Purpose**: the settings, the loop, the series, the seeds
  - **Related specs**: F002, F003, F005, C006
  - **Modified in steps**: P005, P006
- [x] **W010**: `backend/ai/src/backgammon_ai/arena/report.py`
  - **Action**: Create
  - **Purpose**: the summary and its text
  - **Related specs**: F008, F009, C007
  - **Modified in steps**: P007
- [x] **W011**: `backend/ai/src/backgammon_ai/arena/terminal.py`
  - **Action**: Create
  - **Purpose**: the board text, the console, the terminal seat, the narrator
  - **Related specs**: F011, C008
  - **Modified in steps**: P008, P009, P010
- [x] **W012**: `backend/ai/src/backgammon_ai/arena/cli.py`
  - **Action**: Create
  - **Purpose**: `main`, the composition root
  - **Related specs**: F012, C009
  - **Modified in steps**: P011
- [x] **W013**: `backend/ai/pyproject.toml`
  - **Action**: Modify (shared, additive)
  - **Purpose**: the `backgammon-arena` console script
  - **Related specs**: F001
  - **Modified in steps**: P011
- [x] **W014**: `backend/ai/README.md`
  - **Action**: Modify
  - **Purpose**: the arena is provided
  - **Related specs**: F015
  - **Modified in steps**: P014
- [x] **W015**: `backend/ai/tests/test_arena_errors.py`
  - **Action**: Create
  - **Purpose**: U001
  - **Related specs**: F013
  - **Modified in steps**: P001
- [x] **W016**: `backend/ai/tests/test_arena_stats.py`
  - **Action**: Create
  - **Purpose**: U002 to U004, U020
  - **Related specs**: F007
  - **Modified in steps**: P002
- [x] **W017**: `backend/ai/tests/test_notation.py`
  - **Action**: Create
  - **Purpose**: U005, U006, U018
  - **Related specs**: F010
  - **Modified in steps**: P003
- [x] **W018**: `backend/ai/tests/test_arena_registry.py`
  - **Action**: Create
  - **Purpose**: U007, U008
  - **Related specs**: F004, F006
  - **Modified in steps**: P004
- [x] **W019**: `backend/ai/tests/test_arena_games.py`
  - **Action**: Create
  - **Purpose**: U009, U010
  - **Related specs**: F003, F005
  - **Modified in steps**: P005, P006
- [x] **W020**: `backend/ai/tests/test_arena_report.py`
  - **Action**: Create
  - **Purpose**: U011, U012, I001
  - **Related specs**: F008, F009
  - **Modified in steps**: P007
- [x] **W021**: `backend/ai/tests/test_arena_terminal.py`
  - **Action**: Create
  - **Purpose**: U013 to U015, U019
  - **Related specs**: F011
  - **Modified in steps**: P008, P009, P010
- [x] **W022**: `backend/ai/tests/test_arena_cli.py`
  - **Action**: Create
  - **Purpose**: U016, I002 to I005
  - **Related specs**: F012
  - **Modified in steps**: P011
- [x] **W023**: `backend/ai/tests/test_arena_package.py`
  - **Action**: Create
  - **Purpose**: U017
  - **Related specs**: F001, C010
  - **Modified in steps**: P012
- [x] **W024**: `backend/ai/tests/ai_test_arena.py`
  - **Action**: Create
  - **Purpose**: the arena tests' helpers (T003, T004)
  - **Related specs**: Testing Strategy
  - **Modified in steps**: P004 and later
- [x] **W025**: `backend/ai/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: the notation module joins the exported modules
  - **Related specs**: F010
  - **Modified in steps**: P003
- [x] **W026**: `backend/ai/tests/test_errors.py`
  - **Action**: Modify
  - **Purpose**: `NotationError` is an invalid value
  - **Related specs**: F013
  - **Modified in steps**: P001
- [x] **W027**: `pyproject.toml`
  - **Action**: Modify (shared, additive)
  - **Purpose**: two import contracts; the notation module in a third
  - **Related specs**: F014
  - **Modified in steps**: P012
- [x] **W028**: `uv.lock`
  - **Action**: Modify (by `uv sync`), only if the console script changes it: it did not, and the lock file is unchanged
  - **Purpose**: the AI package's metadata
  - **Related specs**: F001
  - **Modified in steps**: P011
- [x] **W029**: `AGENTS.md`
  - **Action**: Modify (shared, additive)
  - **Purpose**: one quick-reference line
  - **Related specs**: F015
  - **Modified in steps**: P014
- [x] **W030**: `.knowledge/index.md`
  - **Action**: Modify (shared)
  - **Purpose**: the AI chapter's line mentions the arena
  - **Related specs**: F015
  - **Modified in steps**: P014
- [x] **W031**: `.knowledge/03-ai/04-arena.md`
  - **Action**: Create
  - **Purpose**: the arena page
  - **Related specs**: F015
  - **Modified in steps**: P014
- [x] **W032** to **W034**: `.knowledge/03-ai/index.md`, `03-bot-ladder.md`, `01-agent-contracts.md`
  - **Action**: Modify
  - **Purpose**: the index entry and the pointers to the arena
  - **Related specs**: F015
  - **Modified in steps**: P014
- [x] **W035**: `.knowledge/artifacts/tickets/BG-31/spec.md`
  - **Action**: Create
  - **Purpose**: the spec
  - **Related specs**: all
  - **Modified in steps**: before P001; status in P015
- [x] **W036**: `.knowledge/artifacts/tickets/BG-31/plan.md`
  - **Action**: Create
  - **Purpose**: this plan
  - **Related specs**: all
  - **Modified in steps**: every step

## 5. Integration Points (G###)

- **G001-HEURISTIC-AND-PUBEVAL** (BG-32, BG-33): each adds one `PolicyBot` to `REGISTRY`.
  - **Connects**: `backgammon_ai.arena.registry` with `backgammon_ai.policies`.
  - **Contract**: A009, A012.
  - **Implemented in**: P004 (the registry); BG-32 and BG-33 (the entries).
- **G002-CLAUDE** (BG-34): an `AgentBot` named `claude`; its tests run `main(["claude", "heuristic", ...], registry=REGISTRY.with_bot(...))` with a fake client.
  - **Connects**: `backgammon_ai.arena` with `backgammon_ai.llm`.
  - **Contract**: A008, A009, A010, A024.
  - **Implemented in**: P004, P011 (I003 shows the path).
- **G003-GATING** (M4): the training package plays duplicate series with `play_series` and reads `summarize`'s points-per-game interval; it becomes the arena's first allowed importer.
  - **Connects**: `backgammon_training` with `backgammon_ai.arena`.
  - **Contract**: A016, A018.
  - **Implemented in**: P006, P007.
- **G004-BOT-BUILDERS-AND-THE-TERMINAL** (BG-34): `play_notation` writes plays in the Claude prompt.
  - **Connects**: `backgammon_ai.llm` with `backgammon_ai.notation`.
  - **Contract**: A001.
  - **Implemented in**: P003.

## 6. Testing Checkpoints (K###)

- [x] **K001-LEAVES**: The errors, the statistics and the notation pass.
  - **After step**: P003
  - **Run**: `make lint-backend`; `make typecheck-backend`; `uv run pytest backend/ai -q`
  - **Validates**: U001 to U006, U018, U020, F007, F010, F013
- [x] **K002-GAMES-AND-RESULTS**: The seats, the registry, the loop, the series and the summary pass, with the 200-game run.
  - **After step**: P007
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `uv run pytest backend/ai -q --durations=10`
  - **Validates**: U007 to U012, I001, F002 to F009
- [x] **K003-COMMAND-LINE**: The terminal, the command line, the API and the contracts pass.
  - **After step**: P012
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `uv run lint-imports`
  - **Validates**: U013 to U017, U019, I002 to I005, F001, F011, F012, F014
- [x] **K004-EVERYTHING**: Every gate, the docs, the hooks, the measured runs.
  - **After step**: P015
  - **Run**:
    - `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    - `uv run pre-commit run --files <every created or changed file>`;
    - `uv run backgammon-arena random random --games 1000 --seed 1`, twice.
  - **Validates**: I006, S001 to S009

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-31 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-PLAN**: The spec and the plan (squashed into a single BG-31 commit after review).
  - **After step**: before P001
  - **Includes files**: W035, W036
  - **Message template**: `docs: add the BG-31 spec and plan (BG-31)`
- [ ] **X002-LEAVES**: The errors, the statistics and the notation (squashed into a single BG-31 commit after review).
  - **After step**: P003
  - **Includes files**: W001 to W006, W015 to W017, W025, W026
  - **Message template**: `feat(ai): add the arena's statistics and the play notation (BG-31)`
- [ ] **X003-GAMES-AND-RESULTS**: The seats, the registry, the loop, the series and the report (squashed into a single BG-31 commit after review).
  - **After step**: P007
  - **Includes files**: W007 to W010, W018 to W020, W024
  - **Message template**: `feat(ai): play and summarise arena series between registered bots (BG-31)`
- [ ] **X004-TERMINAL-AND-CLI**: The terminal mode, the command line and the contracts (squashed into a single BG-31 commit after review).
  - **After step**: P012
  - **Includes files**: W001, W011 to W013, W021 to W023, W027, W028
  - **Message template**: `feat(ai): add the backgammon-arena command line and its terminal mode (BG-31)`
- [ ] **X005-DOCS**: The arena page and the pointers to it (squashed into a single BG-31 commit after review).
  - **After step**: P014
  - **Includes files**: W014, W029 to W034
  - **Message template**: `docs: document the arena (BG-31)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F015, through U001 to U020 and I001 to I006.
- **Non-functional validation:**
  - N001 (U010, I002, the twin runs), N002 (the contracts), N003 (P013, test timings);
  - N004 (`make typecheck-backend`, U017), N005 (deptry, `uv.lock`), N006 (scripted streams);
  - N007 (the coverage reports), N008 (doctests, ruff's docstring rules), N009 (golden texts).
- **Edge cases:** E001 to E016, as listed per step.
- **Manual testing:** play a game against Random in the terminal (the ticket's manual test); a scripted session stands in for it in the hand-off.
- **Acceptance criteria:** S001 to S009, mapped to the ticket's acceptance criteria and Definition of Done; the pull request and `ci-ok` follow the user's commit.

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K003 each leave a green tree; once committed, the single BG-31 commit.
- **Revert procedure:** the change is additive.
  - Delete `backend/ai/src/backgammon_ai/arena/`, `backend/ai/src/backgammon_ai/notation.py`, the new tests, `.knowledge/03-ai/04-arena.md` and this ticket's folder.
  - Restore from git: `backend/ai/src/backgammon_ai/__init__.py`, `errors.py`, `backend/ai/pyproject.toml`, `backend/ai/README.md`, `backend/ai/tests/test_package.py`, `test_errors.py`, the root `pyproject.toml`, `uv.lock`, `AGENTS.md`, `.knowledge/index.md` and the `03-ai` pages.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **F003, L001, Q004: forced decisions.** The spec first had every request go to a seat, each seat settling forced ones. The loop now takes them itself with `forced_decision`, so policies, agents and people are asked only real choices, as the server's agents skip them; in a game without the cube that skips every roll. The terminal seat still answers a forced request at once, for callers outside the loop. The spec follows.
- **F003, A013, A015, E005: `most_steps`.** The bound counts opening rolls as well as decisions, so it is named `most_steps` (`MOST_STEPS`). The spec follows.
- **A020: `Console(reader, writer)`**, not `(input, output)`, which would shadow a built-in. The spec follows.
- **F011: rolls are written high die first** (`6-1`), the convention of backgammon texts; the engine keeps the dice in the order rolled, and only the terminal's text changes. The spec follows.
- No other gap: every F###, S###, E###, U### and I### item is implemented and tested.

## Lessons Learned

- Profile before optimising: the arena's loop costs a few percent of a run, and the engine the rest. Each turn generates the legal plays three times (the decider's check that a roll does not pass the turn, `pending_decision`, the decider's check of the submitted play) and applies the play twice; that is where an engine ticket can win about 40%.
- Duplicate dice need the same opening roll and swapped colours, not swapped opening dice: the same opening makes the same colour start both games, so each colour gets the same rolls, and swapping the bots' colours hands each bot the other's rolls.
- `str.isdigit()` accepts characters such as "²" that `int()` rejects; `str.isdecimal()` matches what `int()` reads. Review found it, and a test now types "²" at both prompts.
- argparse is testable without patching: parse inside `redirect_stdout` and `redirect_stderr` on the injected streams, catch `SystemExit` for its status, and type the namespace with an `argparse.Namespace` subclass, so mypy sees `str` and `int | None` instead of `Any`.
- A protected import-linter contract with `allowed_importers = []` keeps a package as an outer layer: injected on a scratch copy, a policy that imported the arena broke it, and would also have been a circular import at run time.
- CPU-bound tests slow down with the machine's load: the 200-game run took 2.9 s at a load average of 3 and 21 s at 18. Lopsided assertions (intervals that contain the even result) keep such tests deterministic, whatever the time.
- Writing the report to standard output and the timing to standard error makes runs comparable with `cmp`; flushing standard output before the timing keeps the two in order when a shell merges them.

## Key Decisions and Deviations From Plan

- **P005.** The loop settles forced decisions itself (see the gaps above), which also keeps a person from being asked to "choose" a forced roll.
- **P007, P011: the report's wording.** The first draft had two lines of about 100 columns; the report now fits 80 columns: the header's second and third lines say how games and dice are played, and the methods take one line each (`Win-rate interval: Wilson score.`, `Points interval: normal approximation over 1,000 games.`). "The players take turns at White" replaces "the bots", since a person may be one of them.
- **P011.** `main` delegates the playing to `_play`, which owns the event loop runner; the two seats are built explicitly. A person's run gets a blank line between the story of the game and the report. The timing is written after the report, once standard output is flushed.
- **P011: `uv.lock`.** The console script does not change the lock file: `uv sync` reinstalled the AI package, and `git diff uv.lock` is empty.
- **P012.** Each new or widened contract was checked on a scratch copy of the package, outside the repository, with injected violations (the arena importing the pool, a policy importing the arena, the notation importing `asyncio`): all three broke and named their chains, while the real tree keeps all 12 contracts.
- **P013.** The prototype loop (outside the repository) and the command played 300 games at 34.2 and 36.6 games per second under the same load: the arena adds nothing measurable to the engine's cost.
- **Review fixes before P015:** `isdecimal` instead of `isdigit` in the terminal seat and in `--games`, with tests.
- **Cleanup.** Prototypes, profiles, the scripted session, the run outputs and the scratch copy for the contracts live in the session's scratch folder, outside the repository.

## Validation Results

The machine was shared with other agents' jobs, and its load average swung between about 3 and 20; timings are given with the load where it matters.

- **Baseline before P001:** `uv run pytest backend/ai` passed 225 tests in 11.7 s (load 3). The Random-against-Random prototype (outside the repository) played 200 games in 3.3 s at a load of about 24, with about 190 decisions per game; a `cProfile` run of 100 games put about 62% of the time in `legal_plays` (called three times a turn), about 20% in `apply_play` (twice a play) and about 5% in the random policy (spec R001).
- **K001 (leaves):** ruff, the format check, mypy, `lint-imports` and deptry pass; the AI suite passes 298 tests, every `backgammon_ai` file fully covered.
- **K002 (games and results):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 2,660 backend tests, 100% coverage, the engine at 100%. The 200-game integration run took 2.9 s at a load of 3 (and 21 s later, at a load of 18).
- **K003 (command line):** the same gates pass: 2,732 backend tests, 100% coverage (4,079 statements, 804 branches), the engine at 100%; 12 import contracts kept, each new or widened one broken on a scratch copy with an injected violation.
- **P013 (measured runs):** `uv run backgammon-arena random random --games 1000 --seed 1`, twice, gave identical standard output (`cmp`). A profile of 200 games through the command: `legal_plays` 65% of the time, `apply_play` 22%, the random policy 6%, `to_command` 2%, `forced_decision` under 1%. The prototype and the command, run back to back on 300 games under the same load, played 34.2 and 36.6 games per second.
- **K004 (everything, on the final code):**
  - `make check` passes (exit 0, 2 min 30 s at a load of 11 to 16): ruff, the format check (264 files), 12 import contracts, deptry; mypy on each package; 2,735 backend tests with 100% coverage (4,087 statements, 806 branches) and the engine at 100% (1,600 statements, 444 branches); the frontend's 1,131 tests in 41 files; the 170 context XML files. A first run failed on one engine property, `test_the_graph_holds_every_legal_way_to_play_the_roll_and_nothing_else`, which missed Hypothesis's 200 ms deadline at a load of 20 ("failed on the first call but did not on a subsequent one"); the engine is untouched by this ticket, its 109 graph tests passed alone, and the rerun passed.
  - `make test-properties` passes: 2,735 tests at the `ci` profile in 2 min 30 s.
  - `make docs` passes with warnings as errors, and so does a full rebuild with `-E` into a scratch folder (exit 0, no warning): the arena page, its Mermaid diagram and the API pages of the arena's modules and of `notation` render.
  - `uv run lint-imports`: 12 contracts kept.
  - `uv run pre-commit run --files` on the 35 created or changed files: every hook that applies passed, and none changed a file.
  - `uv run backgammon-arena random random --games 1000 --seed 1`, twice on the final code: byte-identical standard output; 15.9 s and 18.8 s (63.0 and 53.2 games per second) at a load of 5 to 6.
  - A scripted session, `uv run backgammon-arena human random --seed 30` with its answers piped from a file, played a whole game (34 choices, the first typed in notation) and reported it, with nothing on standard error.
  - The AI suite: 430 tests in 16.8 s at a load of 4.5; the slowest is the 200-game run (3.2 s).
- **Test counts:** 205 new AI tests, from 225 to 430, and the backend total from 2,530 to 2,735:
  - 195 tests in nine new files: 39 in `test_arena_terminal.py`, 32 in `test_notation.py`, 27 in `test_arena_stats.py`, 22 in `test_arena_games.py`, 20 in `test_arena_cli.py`, 19 in `test_arena_registry.py`, 15 in `test_arena_package.py`, 13 in `test_arena_report.py`, 8 in `test_arena_errors.py`; five of them are Hypothesis properties;
  - 8 new doctests, and 2 new cases in `test_errors.py`.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
