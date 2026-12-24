# Implementation Plan: MatchDecider with cube, match rules and stateful tests

**File:** `.knowledge/artifacts/tickets/BG-12/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-12/spec.md`
**Task ID:** BG-12
**Created:** 2026-12-23
**Status:** Completed and committed (the commit points were squashed into a single BG-12 commit after review)

---

## Progress Summary

**Status:** Done. All 15 steps and the 4 checkpoints passed; the 5 commit points (X001 to X005) were squashed into a single BG-12 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 15 / 15

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-12-match-decider` is checked out, stacked on `ft/BG-10-play-graph` (PR #20), itself stacked on BG-9 (PR #19), BG-8 (PR #18) and BG-7 (PR #11).
- The baseline is green: `make test-backend` passes (847 tests, 100% engine branch coverage). `HYPOTHESIS_PROFILE=ci make test-backend` took 100.5 s on the day (99.1 s in pytest); the before and after timings are taken back to back at K004.
- Nothing is installed: the engine uses the standard library; Hypothesis (with its stateful module) and pytest come from `uv.lock`.
- Other agents work in separate worktrees under `.claude/worktrees/`; this plan touches neither them nor `frontend/`.
- No commit, push or branch change: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q020 are decided in the spec, including PRD OQ-13 (Q007: a default maximum cube of 64) and resignations after rolling (Q008).

**Risks (from spec R###)**
- **R001-RULE-GAPS**: the shadow model states the rules independently (P013); the scripted matches are worked out by hand (P012).
- **R002-CI-TIME**: the machine's examples and steps are bounded and measured at K003 and K004 (P013).
- **R003-STATE-SHAPE-LOCK-IN**: minimal events, defaults on new fields (P002, P003).
- **R004-OPENING-ROLL-SEMANTICS**: documented in the docs page (P014).
- **R005-DIAGRAM-RENDERING**: plain Mermaid, merged edges (P005); the rendered page read once (P015).
- **R006-BG-7-TEST-CHANGES**: BG-7's dice-phase tests rewritten in P002.

## 1. Implementation Strategy

- **Sequencing.** The errors, then the state's new vocabulary and invariants, then the commands and events, the scoring functions and the transition table with its diagram: everything the decider is written against. Then the decider, rule by rule (creation and the opening roll, turns and plays, the cube and the Crawford rule, resignations), each step adding its handlers and their `evolve` cases. Then the table-driven suites, the public API and the import contract; then the scripted matches and the state machine; the docs last, once the numbers are measured.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** The engine stays pure (ADR-002) and draws no random number and reads no clock (ADR-004, spec F024); the decider follows ADR-004; play ids follow ADR-003 and BG-10 Q004. `movegen/` is not changed.
- **Parallel work.** None: the decider's steps share `decider.py` and `test_match_decider.py`.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-12/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-12) and `EPIC-02-PLAYABLE-SLICE.md` (BG-19 to BG-24 for the commands, events and errors they will use)
- PRD: `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (definitions; FR-103 to FR-107, FR-109; OQ-13; US-04, UF-03)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`
- BG-7 to BG-10: `.knowledge/artifacts/tickets/BG-7/spec.md` (Q004 the state split, Q005 the cube, Q006 the settings, Q009 the errors), `.knowledge/artifacts/tickets/BG-8/spec.md` (Q007 `apply_play`), `.knowledge/artifacts/tickets/BG-10/spec.md` (Q004 play ids, Q008 `UnknownPlayError`)
- Existing code: `backend/engine/src/backgammon_engine/` (`state.py`, `cube.py`, `errors.py`, `movegen/`), `backend/engine/tests/` (`builders.py`, `strategies.py`, `conftest.py`, `test_state.py`, `test_package.py`)

## 2. Requirements Traceability

- **F001-PHASES-AND-NO-MATCH**: P006 (`None` before the match), P005 (the `None` row).
- **F002-TRANSITION-TABLE**: P005 (rows and `accepted_commands`), P006 (the gate), P010 (every row and the matrix), P013 (every command checked against the table).
- **F003-COMMANDS**, **F004-EVENTS**: P003.
- **F005-DECIDE**, **F006-EVOLVE**, **F007-FOLD**: P006 to P009.
- **F008-CREATE-MATCH**, **F009-OPENING-ROLL**: P006.
- **F010-TURN-FLOW**, **F011-PLAY-IDS**, **F014-GAME-END**, **F017-MATCH-END-AND-MONEY**: P007.
- **F012-DOUBLING**, **F016-CRAWFORD**: P008.
- **F013-RESIGNATIONS**: P009.
- **F015-SCORING**: P004 (functions), P007 to P009 (used by the decider).
- **F018-FORFEIT**: P006.
- **F019-MATCH-STATE**, **F020-DEFAULT-MAX-CUBE**: P002.
- **F021-ERRORS**: P001.
- **F022-STATE-DIAGRAM**: P005.
- **F023-PUBLIC-API**: P003 (the `match` package), P011 (the package root).
- **F024-PURITY-CONTRACT**: P011.
- **F025-DOCS-PAGE**: P014.
- **N001-PURITY**: `lint-imports` (with the new contract) and `deptry` at every checkpoint.
- **N002-IMMUTABILITY-AND-TYPES**: `make typecheck-backend` at every step; U018.
- **N003-DETERMINISM**: U017 (P006), the fold property (P013).
- **N004-ACTIONABLE-ERRORS**: message assertions in P006 to P010.
- **N005-DOCSTRINGS**: every source step; doctests run with the tests.
- **N006-COVERAGE**: the engine gate at every checkpoint.
- **N007-CI-TIME**: timings at K003 and K004.
- **N008-COST-PER-COMMAND**: P007 (one `legal_plays` and one `apply_play` per play).
- **E001 to E023**: E001, E002, E017, E019 to E021 in P006; E003 to E005, E015, E022, E023 in P007; E006 to E012 in P008; E013, E014 in P009; E016 in P006 and P013; E018 in P007 to P010.
- **Deferred:** beavers and automatic doubles (ADR-004 item 8); command ids, turn ids and sequence numbers (BG-19, BG-21, BG-24); persistence (ADR-009, M3); the Match ID codec (BG-11); the wire DTOs and error codes (BG-19, BG-24); seat checks (BG-21); the acting seat (BG-22); clocks (M6); forfeit penalties (M4).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests build real states by running commands from `None`, and hand-built states for positions an opening cannot reach quickly (Y404, Y407).
- **Tables.** The scoring tables (P004), the phase × command matrix and one scenario per row of the transition table (P010).
- **Integration.** Scripted complete matches with scripted dice (P012, Y406).
- **Properties.** One `RuleBasedStateMachine` with a shadow model, invariants after every command and the fold property (P013, Y414).
- **Docs.** A drift test between the page and the table (P014).
- **Checkpoints.** K001 after the vocabulary and the table, K002 after the decider and its API, K003 with the `ci` timing of the state machine, K004 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Errors and the state's vocabulary

- [x] **P001-ERRORS**: The command errors.
  - **Purpose**: `IllegalCommandError` and its subclasses (F021, C001, spec Q012).
  - **What to do**:
    1. Extend `test_errors.py`: every new error is an `EngineError` and a `ValueError` but not an `InvalidValueError`; `WrongPhaseError`, `WrongSideError` and `CubeUnavailableError` are `IllegalCommandError`s; the three cube errors are `CubeUnavailableError`s (U001).
    2. Run it and see it fail (import error).
    3. Add the seven classes to `errors.py` and its `__all__`, with docstrings; update the module docstring; re-export them from the package (its test requires every public name).
  - **Implements**: F021, C001
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/errors.py` (modify)
    - **W002**: `backend/engine/tests/test_errors.py` (modify)
    - **W018**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: PY501, PY507
    - **Avoids**: PY509
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/engine/tests/test_errors.py backend/engine/tests/test_package.py`; `make typecheck-backend`.

- [x] **P002-STATE-VOCABULARY**: The default maximum cube, `WinLevel`, `CrawfordStatus` and the new `MatchState` fields and invariants.
  - **Purpose**: The vocabulary the decider records, and the state rules V001 to V007 (F019, F020, C002, M004, M005, spec Q007, Q008, Q015).
  - **What to do**:
    1. Extend `test_cube.py` (`DEFAULT_MAX_CUBE` is 64) and `test_state.py`: the settings' default maximum; `WinLevel` values and multipliers; `CrawfordStatus` values; one accepted and one refused case per rule V001 to V007; rewrite BG-7's dice-phase tests for V001 and V002 (U002, U003).
    2. Run them and see them fail.
    3. Add `DEFAULT_MAX_CUBE` to `cube.py`; add the enums, the default and the fields to `state.py`, with the checks as private functions called from `MatchState.__post_init__` in the order of the spec; update the docstrings and doctests; re-export the new names.
  - **Interface/contract notes**: `MatchState(settings, phase, score=Score(), game=None, game_number=0, crawford=CrawfordStatus.NONE, resignation=None, winner=None)`; V001 raises `DicePhaseError`, V002 to V007 `InvalidStateError`.
  - **Implements**: F019, F020, C002, M004, M005, V001 to V007
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/cube.py` (modify)
    - **W004**: `backend/engine/src/backgammon_engine/state.py` (modify)
    - **W005**: `backend/engine/tests/test_state.py` (modify)
    - **W006**: `backend/engine/tests/test_cube.py` (modify)
    - **W018**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: PY107, PY127, PY301, PY312, Y404
    - **Avoids**: PZ115, PZ213, Z108
  - **Dependencies**: P001
  - **Validation**: U002, U003; `uv run pytest backend/engine/tests/test_state.py backend/engine/tests/test_cube.py backend/engine/tests/test_package.py`; `make typecheck-backend`.

### Work Package: Commands, events, scoring and the table

- [x] **P003-COMMANDS-AND-EVENTS**: The `match` package's messages.
  - **Purpose**: The eleven commands, the fifteen events and their unions (F003, F004, C003, C004, M001, M002, spec Q003, Q004, Q016).
  - **What to do**:
    1. Write `test_match_messages.py`: the unions list exactly the eleven commands and the fifteen events of the ticket; each is a frozen, slotted, keyword-only dataclass with the fields of M001 and M002.
    2. Run it and see it fail (import error).
    3. Create `match/__init__.py` (docstring and re-exports), `match/commands.py` (`SeatId`, the commands, `Command`) and `match/events.py` (the events, `Event`).
  - **Implements**: F003, F004, C003, C004, M001, M002
  - **Files affected**:
    - **W007**: `backend/engine/src/backgammon_engine/match/commands.py` (create)
    - **W008**: `backend/engine/src/backgammon_engine/match/events.py` (create)
    - **W009**: `backend/engine/src/backgammon_engine/match/__init__.py` (create)
    - **W010**: `backend/engine/tests/test_match_messages.py` (create)
  - **Code quality**:
    - **Follows**: Y222, Y235, PY301, PY105, PY201
    - **Avoids**: PZ115, Z108, Z113
  - **Dependencies**: P002
  - **Validation**: `uv run pytest backend/engine/tests/test_match_messages.py`; `make typecheck-backend`.

- [x] **P004-SCORING**: Win levels and game points.
  - **Purpose**: `win_level` and `game_points` (F015, C005, A002, A003, L006, spec Q010).
  - **What to do**:
    1. Write `test_match_scoring.py`: the win-level table on hand-built boards (single, gammon, backgammon on the bar and on each point of the winner's home board, not from the loser's own home board, both winners, a small variant) and the points table (levels × cube values × match, money, money with the Jacoby rule, centred and owned cubes) (U004, U005).
    2. Run it and see it fail.
    3. Create `match/scoring.py` with docstrings and doctests; re-export from `match/__init__.py`.
  - **Implements**: F015, C005, A002, A003, L006, E011, E022, E023
  - **Files affected**:
    - **W011**: `backend/engine/src/backgammon_engine/match/scoring.py` (create)
    - **W012**: `backend/engine/tests/test_match_scoring.py` (create)
    - **W009**: `backend/engine/src/backgammon_engine/match/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, Y404, Y407
    - **Avoids**: Z108
  - **Dependencies**: P002
  - **Validation**: U004, U005; `uv run pytest backend/engine/tests/test_match_scoring.py`; `make typecheck-backend`.

- [x] **P005-TRANSITION-TABLE**: The table, its helpers and its diagram.
  - **Purpose**: `Transition`, `TRANSITIONS`, `accepted_commands`, `command_name` and `state_diagram` (F002, F022, C006, M003, L001, L007, spec Q014).
  - **What to do**:
    1. Write `test_match_transitions.py`: the table's structure (U006) and the exact diagram text (U007).
    2. Run it and see it fail.
    3. Create `match/transitions.py` with the 24 rows of L001; re-export from `match/__init__.py`.
  - **Interface/contract notes**: `Transition(phase, command, events, next_phase, case="")`; `accepted_commands(None)` is `{CreateMatch}`; `state_diagram()` merges rows with the same phases into one edge.
  - **Implements**: F002, F022, C006, M003, L001, L007
  - **Files affected**:
    - **W013**: `backend/engine/src/backgammon_engine/match/transitions.py` (create)
    - **W014**: `backend/engine/tests/test_match_transitions.py` (create)
    - **W009**: `backend/engine/src/backgammon_engine/match/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: Y225, Y235, PY302, PY301
    - **Avoids**: Z203, Z113
  - **Dependencies**: P003
  - **Validation**: U006, U007; `uv run pytest backend/engine/tests/test_match_transitions.py`; `make typecheck-backend`.

### Work Package: The decider

- [x] **P006-DECIDER-CREATION-OPENING-FORFEIT**: The decider's gate, creation, the opening roll, forfeits, `evolve` and `fold`.
  - **Purpose**: The decider's skeleton and the rules that need no move (F001, F005 to F009, F018, C007, C009, L002 to L004, L008, spec Q002, Q005, Q006, Q011, Q013).
  - **What to do**:
    1. Write `match_builders.py` (T001 settings and seats, T002 variants, `run()`, `ScriptedDice`) and `test_match_decider.py` with U010, the forfeit part of U016, and U017.
    2. Run them and see them fail (import error).
    3. Create `match/decider.py`: `MatchDecider` (`decide` with the table's gate and a `match` dispatch, `evolve`, `fold` with its overloads), the narrowing helper, `StartGame` (ties, `GameStarted`, `OpeningRolled`, `TurnPassed`), `Forfeit` and their `evolve` cases; the other commands are added by the next steps.
  - **Interface/contract notes**: A007 to A009; ties record `OpeningRolled(opener=None)` only; `GameStarted` clears the game.
  - **Implements**: F001, F005 to F009, F018, C007, C009, E001, E002, E017, E019 to E021
  - **Files affected**:
    - **W015**: `backend/engine/src/backgammon_engine/match/decider.py` (create)
    - **W016**: `backend/engine/tests/match_builders.py` (create)
    - **W017**: `backend/engine/tests/test_match_decider.py` (create)
    - **W009**: `backend/engine/src/backgammon_engine/match/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: Y222, Y235, Y228, Y103, PY302, PY111, PY513
    - **Avoids**: PZ115, PZ201, PZ103, Z306
  - **Dependencies**: P004, P005
  - **Validation**: U010, U016 (forfeits), U017; `uv run pytest backend/engine/tests/test_match_decider.py`; `make typecheck-backend`.

- [x] **P007-TURNS-PLAYS-AND-GAME-END**: Rolling, playing, passing and winning by bearing off.
  - **Purpose**: `Roll`, `SubmitPlay`, `TurnPassed`, the end of a game by bear-off and the end of a match (F010, F011, F014, F017, L005, L010, spec Q017).
  - **What to do**:
    1. Extend `test_match_decider.py` with U011, U014 and the money part of U016.
    2. Run them and see them fail.
    3. Add the `Roll` and `SubmitPlay` handlers, the side check, the game's end (L010) and the `evolve` cases of `DiceRolled`, `TurnPassed`, `PlayMade`, `GameWon` and `MatchWon`.
  - **Implements**: F010, F011, F014, F017, E003 to E005, E015, E016, E018, E022, E023, N008
  - **Files affected**:
    - **W015**: `backend/engine/src/backgammon_engine/match/decider.py` (modify)
    - **W016**: `backend/engine/tests/match_builders.py` (modify)
    - **W017**: `backend/engine/tests/test_match_decider.py` (modify)
  - **Code quality**:
    - **Follows**: Y222, PY302, PY512, PY513, Y404
    - **Avoids**: PZ115, Z108
  - **Dependencies**: P006
  - **Validation**: U011, U014, U016; `uv run pytest backend/engine/tests/test_match_decider.py`; `make typecheck-backend`.

- [x] **P008-CUBE-AND-CRAWFORD**: Doubling, taking, dropping and the Crawford rule.
  - **Purpose**: `OfferDouble`, `TakeDouble`, `DropDouble` and the Crawford statuses (F012, F016, L004, L005, spec Q009, Q019).
  - **What to do**:
    1. Extend `test_match_decider.py` with U012 and U015.
    2. Run them and see them fail.
    3. Add the three handlers, the cube check (Crawford, owner, maximum) and the `evolve` cases of `CubeOffered`, `CubeTaken` and `CubeDropped`.
  - **Implements**: F012, F016, E006 to E012
  - **Files affected**:
    - **W015**: `backend/engine/src/backgammon_engine/match/decider.py` (modify)
    - **W017**: `backend/engine/tests/test_match_decider.py` (modify)
  - **Code quality**:
    - **Follows**: Y222, PY512, PY513, Y404
    - **Avoids**: PZ115
  - **Dependencies**: P007
  - **Validation**: U012, U015; `uv run pytest backend/engine/tests/test_match_decider.py`; `make typecheck-backend`.

- [x] **P009-RESIGNATIONS**: Offering, accepting and rejecting resignations.
  - **Purpose**: `OfferResignation`, `AcceptResignation` and `RejectResignation`, before and after rolling (F013, spec Q008).
  - **What to do**:
    1. Extend `test_match_decider.py` with U013.
    2. Run them and see them fail.
    3. Add the three handlers and the `evolve` cases of `ResignOffered`, `ResignAccepted` and `ResignRejected`.
  - **Implements**: F013, E013, E014
  - **Files affected**:
    - **W015**: `backend/engine/src/backgammon_engine/match/decider.py` (modify)
    - **W017**: `backend/engine/tests/test_match_decider.py` (modify)
  - **Code quality**:
    - **Follows**: Y222, PY513, Y404
    - **Avoids**: PZ115
  - **Dependencies**: P008
  - **Validation**: U013; `uv run pytest backend/engine/tests/test_match_decider.py`; `make typecheck-backend`.

- [x] **P010-TABLE-DRIVEN-SUITES**: Every row and every phase × command pair.
  - **Purpose**: The ticket's "every phase and command pair of the table, parametrised" (U008, U009, T003).
  - **What to do**:
    1. Add to `match_builders.py` one real state per phase and one scenario per row of the table (T003).
    2. Add to `test_match_decider.py`: the matrix (U008) and the rows (U009), with a test that every row has a scenario.
    3. Run them; fix whatever disagrees with the table.
  - **Implements**: F002, F005, E006, E018 to E020
  - **Files affected**:
    - **W016**: `backend/engine/tests/match_builders.py` (modify)
    - **W017**: `backend/engine/tests/test_match_decider.py` (modify)
  - **Code quality**:
    - **Follows**: Y404, Y412, Y315
    - **Avoids**: Z304, Z306
  - **Dependencies**: P009
  - **Validation**: U008, U009; `uv run pytest backend/engine/tests/test_match_decider.py -q`.

- [x] **P011-PUBLIC-API-AND-PURITY**: Export the match package; forbid chance and clocks.
  - **Purpose**: One import path for the decider (F023, C008) and the import contract (F024).
  - **What to do**:
    1. Extend `test_package.py`: `match` among the modules; the ticket's names exported; commands, events and a row among the frozen, slotted value objects (U018).
    2. Run it and see it fail.
    3. Re-export the match package from `backgammon_engine/__init__.py`; add the contract "the engine draws no random number and reads no clock" to the root `pyproject.toml`; run `uv run lint-imports`.
  - **Implements**: F023, F024, C008, N001
  - **Files affected**:
    - **W018**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W019**: `backend/engine/tests/test_package.py` (modify)
    - **W020**: `pyproject.toml` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY202, Y413
    - **Avoids**: Z101, PZ201
  - **Dependencies**: P010
  - **Validation**: U018; `make lint-backend`; `make typecheck-backend`; `make test-backend`.

### Work Package: Integration and properties

- [x] **P012-SCRIPTED-MATCHES**: Complete matches with scripted dice.
  - **Purpose**: The ticket's integration tests (I001).
  - **What to do**:
    1. Work out by hand three matches (the 3-point Crawford match on `SPRINT`, the 1-point match ended by resignations, the money session with the Jacoby rule on `RUNNERS`), with their dice, plays and expected events.
    2. Write `test_match_scripts.py`: each match's commands through the decider, its event classes and key fields, its final state, and its log folded from `None`.
    3. Run it.
  - **Implements**: I001, S006 to S008
  - **Files affected**:
    - **W021**: `backend/engine/tests/test_match_scripts.py` (create)
    - **W016**: `backend/engine/tests/match_builders.py` (modify)
  - **Code quality**:
    - **Follows**: Y406, Y407, Y315
    - **Avoids**: Z304
  - **Dependencies**: P011
  - **Validation**: I001; `uv run pytest backend/engine/tests/test_match_scripts.py -v`.

- [x] **P013-STATE-MACHINE**: The stateful Hypothesis test.
  - **Purpose**: S009, U019 and the CI budget (spec Q018).
  - **What to do**:
    1. Write `test_match_machine.py`: the strategies (T004), the shadow model, the `RuleBasedStateMachine` with its rule, invariants and teardown, and its settings scaled from the profile; `event()` labels for the rows, the games and matches finished, the levels and the Crawford games.
    2. Run it with `--hypothesis-show-statistics` and check that every row of the table is reached; tune the weights and the steps.
    3. Time it at the `ci` profile with coverage; inject a few bugs in a scratch copy of the decider (a wrong Crawford trigger, Jacoby ignored, the dice re-rolled after a rejection) and check that the machine catches each.
  - **Implements**: U019, S009, N007, R001, R002
  - **Files affected**:
    - **W022**: `backend/engine/tests/test_match_machine.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y315
    - **Avoids**: Z305, Z307, Z308
  - **Dependencies**: P012
  - **Validation**: U019; `uv run pytest backend/engine/tests/test_match_machine.py --hypothesis-show-statistics`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_match_machine.py --cov --durations=5`.

### Work Package: Documentation and final validation

- [x] **P014-DOCS**: The match-flow page, its generated parts and the indexes.
  - **Purpose**: S010, S012, F025 (spec Q020).
  - **What to do**:
    1. Write `test_match_flow_page.py`: the page's diagram and table equal a fresh rendering (I002).
    2. Write `match_flow_page.py` (`render_table()`, `render_page()`, `main()`), then the page itself, and generate its diagram and table with `uv run python backend/engine/tests/match_flow_page.py`.
    3. Update the chapter index, the master index, the vocabulary page (the decider, the phases, the new invariants, the errors) and the repository tour.
  - **Implements**: F025, C010, L009, I002
  - **Files affected**:
    - **W023**: `.knowledge/01-game-domain/05-match-flow.md` (create)
    - **W024**: `backend/engine/tests/match_flow_page.py` (create)
    - **W025**: `backend/engine/tests/test_match_flow_page.py` (create)
    - **W026**: `.knowledge/01-game-domain/index.md` (modify)
    - **W027**: `.knowledge/index.md` (modify)
    - **W028**: `.knowledge/01-game-domain/01-engine-vocabulary.md` (modify)
    - **W029**: `.knowledge/00-getting-started/02-repository-tour.md` (modify)
  - **Code quality**:
    - **Follows**: the knowledge-docs rules (one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks), Y412
    - **Avoids**: Z308 (the updater is test code)
  - **Dependencies**: P013
  - **Validation**: I002, I004; `uv run pytest backend/engine/tests/test_match_flow_page.py`; `make docs`.

- [x] **P015-FINAL-VALIDATION**: Run every gate and record the results.
  - **Purpose**: Hand off a green tree (I003 to I005).
  - **What to do**:
    1. `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` timed, and the same run without the new test files, back to back.
    2. `uv run pre-commit run --files` on every created or changed file.
    3. Update the spec's status and this plan's log.
  - **Implements**: S001 to S012, N006, N007
  - **Files affected**:
    - **W030**: `.knowledge/artifacts/tickets/BG-12/spec.md` (create; status updated here)
    - **W031**: `.knowledge/artifacts/tickets/BG-12/plan.md` (create; log updated here)
  - **Code quality**:
    - **Follows**: Y416
  - **Dependencies**: P014
  - **Validation**: I003 to I005; K004.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/src/backgammon_engine/errors.py`
  - **Action**: Modify
  - **Purpose**: `IllegalCommandError` and its subclasses
  - **Related specs**: F021, C001, Q012
  - **Modified in steps**: P001
- [x] **W002**: `backend/engine/tests/test_errors.py`
  - **Action**: Modify
  - **Purpose**: The new errors' places in the hierarchy (U001)
  - **Related specs**: F021
  - **Modified in steps**: P001
- [x] **W003**: `backend/engine/src/backgammon_engine/cube.py`
  - **Action**: Modify
  - **Purpose**: `DEFAULT_MAX_CUBE`
  - **Related specs**: F020, Q007
  - **Modified in steps**: P002
- [x] **W004**: `backend/engine/src/backgammon_engine/state.py`
  - **Action**: Modify
  - **Purpose**: `WinLevel`, `CrawfordStatus`, the settings' default maximum, the new `MatchState` fields and invariants
  - **Related specs**: F019, F020, C002, M004, M005, V001 to V007, Q008, Q015
  - **Modified in steps**: P002
- [x] **W005**: `backend/engine/tests/test_state.py`
  - **Action**: Modify
  - **Purpose**: The new vocabulary and invariants; BG-7's dice-phase tests rewritten (U002, U003)
  - **Related specs**: F019, F020
  - **Modified in steps**: P002
- [x] **W006**: `backend/engine/tests/test_cube.py`
  - **Action**: Modify
  - **Purpose**: The default maximum cube
  - **Related specs**: F020
  - **Modified in steps**: P002
- [x] **W007**: `backend/engine/src/backgammon_engine/match/commands.py`
  - **Action**: Create
  - **Purpose**: `SeatId`, the commands and `Command`
  - **Related specs**: C003, M001, Q003, Q016
  - **Modified in steps**: P003
- [x] **W008**: `backend/engine/src/backgammon_engine/match/events.py`
  - **Action**: Create
  - **Purpose**: The events and `Event`
  - **Related specs**: C004, M002, Q004
  - **Modified in steps**: P003
- [x] **W009**: `backend/engine/src/backgammon_engine/match/__init__.py`
  - **Action**: Create
  - **Purpose**: The match package's docstring and re-exports
  - **Related specs**: C008, F023
  - **Modified in steps**: P003, P004, P005, P006
- [x] **W010**: `backend/engine/tests/test_match_messages.py`
  - **Action**: Create
  - **Purpose**: The commands, the events and their unions
  - **Related specs**: F003, F004
  - **Modified in steps**: P003
- [x] **W011**: `backend/engine/src/backgammon_engine/match/scoring.py`
  - **Action**: Create
  - **Purpose**: `win_level` and `game_points`
  - **Related specs**: C005, A002, A003, L006, Q010
  - **Modified in steps**: P004
- [x] **W012**: `backend/engine/tests/test_match_scoring.py`
  - **Action**: Create
  - **Purpose**: The win-level and points tables (U004, U005)
  - **Related specs**: F015
  - **Modified in steps**: P004
- [x] **W013**: `backend/engine/src/backgammon_engine/match/transitions.py`
  - **Action**: Create
  - **Purpose**: `Transition`, `TRANSITIONS`, `accepted_commands`, `command_name`, `state_diagram`
  - **Related specs**: C006, M003, A004 to A006, L001, L007, Q014
  - **Modified in steps**: P005
- [x] **W014**: `backend/engine/tests/test_match_transitions.py`
  - **Action**: Create
  - **Purpose**: The table's structure and its diagram (U006, U007)
  - **Related specs**: F002, F022
  - **Modified in steps**: P005
- [x] **W015**: `backend/engine/src/backgammon_engine/match/decider.py`
  - **Action**: Create
  - **Purpose**: `MatchDecider`: `decide`, `evolve`, `fold` and the rules
  - **Related specs**: C007, A007 to A009, L002 to L005, L008, L010, Q002, Q005, Q006, Q008, Q009, Q011 to Q013, Q017, Q019
  - **Modified in steps**: P006, P007, P008, P009
- [x] **W016**: `backend/engine/tests/match_builders.py`
  - **Action**: Create
  - **Purpose**: Test settings, seats, variants, `run()`, `submit()`, `ScriptedDice`, the states per phase and the scenarios per row
  - **Related specs**: C009, T001 to T003
  - **Modified in steps**: P006, P007, P010, P012
- [x] **W017**: `backend/engine/tests/test_match_decider.py`
  - **Action**: Create
  - **Purpose**: The decider's unit tests, the matrix and the rows (U008 to U017)
  - **Related specs**: F001 to F018
  - **Modified in steps**: P006, P007, P008, P009, P010
- [x] **W018**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports the errors, the state's vocabulary and the match package
  - **Related specs**: C008, F023
  - **Modified in steps**: P001, P002, P011
- [x] **W019**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: The new names and value objects (U018)
  - **Related specs**: F023
  - **Modified in steps**: P011
- [x] **W020**: `pyproject.toml`
  - **Action**: Modify
  - **Purpose**: The import contract: no random number, no clock
  - **Related specs**: F024, N001
  - **Modified in steps**: P011
- [x] **W021**: `backend/engine/tests/test_match_scripts.py`
  - **Action**: Create
  - **Purpose**: Scripted complete matches (I001)
  - **Related specs**: S006 to S008
  - **Modified in steps**: P012
- [x] **W022**: `backend/engine/tests/test_match_machine.py`
  - **Action**: Create
  - **Purpose**: The stateful test (U019)
  - **Related specs**: S009, Q018
  - **Modified in steps**: P013
- [x] **W023**: `.knowledge/01-game-domain/05-match-flow.md`
  - **Action**: Create
  - **Purpose**: The match-flow page
  - **Related specs**: F025, C010, Q020
  - **Modified in steps**: P014
- [x] **W024**: `backend/engine/tests/match_flow_page.py`
  - **Action**: Create
  - **Purpose**: Renders the page's generated diagram and table and rewrites them
  - **Related specs**: L009
  - **Modified in steps**: P014
- [x] **W025**: `backend/engine/tests/test_match_flow_page.py`
  - **Action**: Create
  - **Purpose**: The page's drift test (I002)
  - **Related specs**: S010
  - **Modified in steps**: P014
- [x] **W026**: `.knowledge/01-game-domain/index.md`
  - **Action**: Modify
  - **Purpose**: Lists the new page
  - **Related specs**: F025
  - **Modified in steps**: P014
- [x] **W027**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter description mentions the match flow
  - **Related specs**: F025
  - **Modified in steps**: P014
- [x] **W028**: `.knowledge/01-game-domain/01-engine-vocabulary.md`
  - **Action**: Modify
  - **Purpose**: The decider exists; phases, new fields, invariants and errors
  - **Related specs**: F019, F021, F025
  - **Modified in steps**: P014
- [x] **W029**: `.knowledge/00-getting-started/02-repository-tour.md`
  - **Action**: Modify
  - **Purpose**: The M1 row mentions the match decider and its state diagram
  - **Related specs**: F025
  - **Modified in steps**: P014
- [x] **W030**: `.knowledge/artifacts/tickets/BG-12/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P015
- [x] **W031**: `.knowledge/artifacts/tickets/BG-12/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step

## 5. Integration Points (G###)

- **G001-APPLICATION**: BG-21's use cases run `decide`, append the events and fold them onto the snapshot.
  - **Connects**: `MatchDecider`, BG-21's `application/`
  - **Contract**: A007 to A009, M001, M002
  - **Implemented in**: P006 to P009
- **G002-PROTOCOL**: BG-19 maps protocol messages to commands, events to DTOs and errors to codes.
  - **Connects**: `backgammon_engine.match`, `backgammon_protocol`
  - **Contract**: M001, M002, C001, spec Q003
  - **Implemented in**: P001, P003
- **G003-SESSION**: BG-22 works out the acting seat from the phase and the side on turn, and sends `StartGame` again after a tied opening roll.
  - **Connects**: `MatchState`, `accepted_commands`
  - **Contract**: A004, M004, spec Q005
  - **Implemented in**: P002, P005, P006
- **G004-CODECS**: BG-11's Match ID encodes the cube, the score, the Crawford flag, the turn, the dice and the offers.
  - **Connects**: `MatchState`, `codecs.py`
  - **Contract**: M004, M005
  - **Implemented in**: P002
- **G005-BOTS**: BG-20's policies answer doubles and resignations through the same commands.
  - **Connects**: `TakeDouble`, `DropDouble`, `AcceptResignation`, `RejectResignation`
  - **Contract**: M001
  - **Implemented in**: P003
- **G006-NIGHTLY**: BG-18 runs the state machine at 5,000 examples.
  - **Connects**: `test_match_machine.py`, the `nightly` profile
  - **Contract**: U019, spec Q018
  - **Implemented in**: P013
- **G007-DOCS-MIRROR**: the new page in the docs site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks
  - **Implemented in**: P014

## 6. Testing Checkpoints (K###)

- [x] **K001-VOCABULARY-AND-TABLE**: The errors, the state's vocabulary, the messages, the scoring and the table pass.
  - **After step**: P005
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U007, F002 to F004, F015, F019 to F022
- [x] **K002-DECIDER-AND-API**: The decider, its table-driven suites and the public API pass.
  - **After step**: P011
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U008 to U018, F001 to F024
- [x] **K003-STATE-MACHINE**: The scripted matches and the state machine pass; the machine's `ci` cost is measured with coverage.
  - **After step**: P013
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_match_machine.py --cov --durations=5`
  - **Validates**: I001, U019, N007
- [x] **K004-EVERYTHING**: The full check, the docs, the benchmark, the CI timing and the hooks pass.
  - **After step**: P015
  - **Run**: `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` with and without the new test files; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I002 to I005, S001 to S012

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-12 commit after review, and stays unchecked here.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-12 commit after review).
  - **After step**: before P001
  - **Includes files**: W030, W031
  - **Message template**: `docs: add the BG-12 spec and plan (BG-12)`
- [x] **X002-STATE-VOCABULARY**: The command errors and the state's new vocabulary and invariants (squashed into a single BG-12 commit after review).
  - **After step**: P002
  - **Includes files**: W001 to W006, W018
  - **Message template**: `feat(engine): add the match state's vocabulary and invariants (BG-12)`
- [x] **X003-MATCH-DECIDER**: The commands, events, scoring, table and decider, with their API and the import contract (squashed into a single BG-12 commit after review).
  - **After step**: P011
  - **Includes files**: W007 to W020
  - **Message template**: `feat(engine): add the event-sourced match decider (BG-12)`
- [x] **X004-MATCH-TESTS**: The scripted matches and the state machine (squashed into a single BG-12 commit after review).
  - **After step**: P013
  - **Includes files**: W021, W022
  - **Message template**: `test(engine): play whole matches through the decider (BG-12)`
- [x] **X005-DOCS**: The match-flow page, its generated parts and the index updates (squashed into a single BG-12 commit after review).
  - **After step**: P014
  - **Includes files**: W023 to W029
  - **Message template**: `docs: document the match flow (BG-12)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F025, through U001 to U019 and I001 to I005.
- **Non-functional validation:** N001 (`lint-imports` with the new contract, `deptry`, U018), N002 (`make typecheck-backend`), N003 (U017, the fold property), N004 (message assertions), N005 (doctests, ruff's docstring rules), N006 (the coverage gate), N007 (`ci` timings), N008 (review of `decider.py`).
- **Edge cases:** E001 to E023, in the unit tests, the table-driven suites, the scripted matches and the state machine, as listed per step.
- **Manual testing:** none required by the ticket; read the rendered "Match Flow" page and its state diagram once (the ticket's "review the generated state diagram").
- **Acceptance criteria:** S001 to S012, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K003 each leave a green tree; once committed, the single BG-12 commit.
- **Revert procedure:** the change is mostly additive. Reverting means deleting `match/`, the new test files and helpers and the new knowledge page, and restoring `errors.py`, `cube.py`, `state.py`, the package `__init__.py`, `pyproject.toml`, `test_errors.py`, `test_state.py`, `test_cube.py`, `test_package.py` and the edited knowledge pages from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **U019, dice.** The machine draws each roll from the 36 ordered rolls rather than from two independent faces. Hypothesis repeats values it has drawn, which made 56% of the opening rolls ties and doubles far more common than 1 in 6; with the 36 rolls, ties fell to about 10% of the openings and the machine finished twice as many matches by points (308 instead of 161 in 100 examples). Ties and doubles are still drawn, and failures still shrink.
- **U019, statistics.** `--hypothesis-show-statistics` reports nothing for a machine run through `run_state_machine_as_test`, so the `event()` labels were counted with a scratch harness (see the validation results). Row 4 of the table (an opening roll with no legal play) needs a variant whose opener can never move, which the machine's small variants never are; its unit scenario covers it.
- **I001.** The three scripted matches follow the plan (`SPRINT`, the standard board, `RUNNERS`); every expectation worked out by hand matched the decider on the first run.
- **C007.** `decide` and `evolve` assign one result per `match` case and return once, and `evolve` hands the six offer and answer events to `_answered()`: ruff's limits on returns (6) and branches (12) apply to the engine, and every `match` stays exhaustive for mypy because its last case is the wildcard, whose type is the one command or event left.
- **C009.** The test helpers gained `game_on()`, `with_cube()`, `row_of()` and `plausible()`; the spec's component lists them.
- **F025.** ruff also formats the Python code blocks of Markdown pages (`ruff format --check .`), so the page's example follows its style.
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- Hypothesis's habit of repeating drawn values matters in a stateful test: two independent dice made ties and doubles several times more common than 1 in 6; drawing whole rolls from a list restored realistic frequencies and doubled the matches finished per example.
- A table that lists the events and the next phase, not only the accepted commands, becomes an oracle: the table-driven suites and the state machine check every decision against it, and the decider matched all 24 rows the first time they were checked.
- The machine's own first bugs (a new match created on top of a finished one, a snapshot taken from an empty prefix) surfaced as failures of the fold property, which is the property's job.
- An exhaustive `match` with no wildcard leaves a branch that coverage.py reports as partial; ending with `case _:` for the last type keeps both mypy's exhaustiveness and full branch coverage.
- zsh does not split an unquoted variable: `pre-commit run --files $FILES` received one file name and skipped every hook; passing the list through `xargs` fixed it.

## Key Decisions and Deviations From Plan

- **P002.** V005 only refuses a negative game number: also requiring at least 1 whenever a game exists would have broken BG-7's hand-built states without protecting any rule.
- **P006.** `_present()` narrows the optional fields a phase guarantees (the match, the game, the pending level) and raises `InvalidStateError` if one is missing; the corrupt-log tests of `evolve` cover its error, so the engine needs neither `cast` nor `assert` (spec Q013).
- **P006 to P009.** The handlers arrived in four steps, with `NotImplementedError` placeholders (excluded from coverage by the existing configuration) for the commands and events still to come; none is left.
- **P011.** Before adding the import contract, a scratch contract that forbade `functools` reported the move generators, which showed that standard-library modules can be forbidden.
- **P013.** Mutation check: eight bugs injected one at a time into `decider.py` and `scoring.py`, each restored byte for byte afterwards (checked with `shasum`): the Crawford game one game late, no post-Crawford games, the Jacoby rule ignored, a drop paying the doubled cube, a take leaving the cube with its old owner, the match won one point late, no owner check, a bear-off backgammon scored as a gammon. The machine alone caught the first seven at 25 examples (the local size) and the last at 100 examples (the CI size, 3 runs of 3); the deterministic suites caught all eight.
- **Cleanup.** The prototypes, the harnesses and the timing outputs live in the session's scratch folder, outside the repository.

## Validation Results

- **K001 (vocabulary and table):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 989 tests, 100% engine branch coverage.
- **K002 (decider and API):** the same gates pass: 1,255 tests, 100% engine branch coverage (1,295 statements, 350 branches); both import contracts are kept. The 88 cases of the phase × command matrix and the 24 row scenarios passed on their first run.
- **K003 (state machine):** `make test-backend` passes with 1,259 tests. At the `ci` profile (100 examples of 100 steps) the machine takes 8.1 s with coverage and 4.0 s without. Over 100 examples of 100 steps, it created 497 matches and finished 308 by points; it played 229 Crawford and 36 post-Crawford games, won 208 games as singles, 603 as gammons and 53 as backgammons, passed 20 turns, and reached every row of the table but row 4.
- **K004 (everything):** `make check` passes (backend lint, types and tests; the frontend's lint, types and tests; context validation): 1,263 backend tests, 100% engine branch coverage (1,295 statements, 350 branches). `make docs` passes with warnings as errors; the "Match Flow" page renders its Mermaid diagram, with one H1 and no skipped level, and the API pages of the five `match` modules render. `make bench` runs (fast generator 30.3 us per position, graph 129.1 us, as recorded). `uv run pre-commit run --files` on the 31 created or changed files passes every hook that applies. CI timing, `HYPOTHESIS_PROFILE=ci` with coverage as CI runs it, back to back on the same machine: pytest took 101.5 s and 102.4 s without the seven new test files (952 tests), and 110.4 s and 107.5 s with them (1,263 tests, through `make test-backend`): +8.9 s and +5.1 s, about +7 s (+7%) on average, within the 10% budget (N007). The day's baseline, before the change, was 100.5 s for the whole `make test-backend`.
- **Test counts:** 1,263 in total, 416 of them new: 311 in the seven new test files (213 in `test_match_decider.py`, 43 in `test_match_scoring.py`, 29 in `test_match_messages.py`, 18 in `test_match_transitions.py`, 4 in `test_match_flow_page.py`, 3 scripted matches and the state machine), 9 doctests, and 96 more cases in `test_state.py`, `test_errors.py`, `test_package.py` and `test_cube.py`.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
