# Implementation Plan: GNU Backgammon Position ID and Match ID codecs

**File:** `.knowledge/artifacts/tickets/BG-11/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-11/spec.md`
**Task ID:** BG-11
**Created:** 2026-12-23
**Status:** Completed and committed (the commit points were squashed into a single BG-11 commit after review)

---

## Progress Summary

**Status:** Done. All 13 steps and the 4 checkpoints passed; the 5 commit points (X001 to X005) were squashed into a single BG-11 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 13 / 13

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-11-gnubg-codecs` is checked out, stacked on `ft/BG-12-match-decider` (PR #21), itself stacked on BG-10 (PR #20), BG-9 (PR #19), BG-8 (PR #18) and BG-7 (PR #11).
- The baseline is green: `make test-backend` passes (1,263 tests, 100% engine branch coverage: 1,295 statements, 350 branches). `HYPOTHESIS_PROFILE=ci make test-backend` took 117.1 s and 121.5 s in pytest (118.0 s and 122.5 s for the whole target) in two runs back to back on the day, before any change.
- Nothing is installed: the engine uses the standard library (`base64`, `string`); Hypothesis and pytest come from `uv.lock`. GNU Backgammon is not installed, and no web research is done: the documented vectors and the encoding are worked out by hand in the spec.
- Other agents work in separate worktrees under `.claude/worktrees/`; this plan touches neither them nor `frontend/`.
- No commit, push or branch change: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q015 are decided in the spec, including the side order of BG-8's key (Q002: confirmed), the player mapping (Q003), the Crawford inference (Q008) and the Jacoby bit (Q010).

**Risks (from spec R###)**
- **R001-SIDE-ORDER-EVIDENCE**: the asymmetric vector is pinned in P002; the manual check with GNU Backgammon is listed for the owner.
- **R002-JACOBY-BIT**: one constant in P005; both money vectors pinned in P006.
- **R003-STRICT-DECODING-REFUSES-GNUBG-IDS**: every refusal has its own message (P003, P006).
- **R004-CRAWFORD-HISTORY**: the lossy cases are pinned in P006 and documented in P012.
- **R005-CI-TIME**: measured at K003 and K004.
- **R006-FIXTURE-CHURN**: the drift tests of P009 and P010.

## 1. Implementation Strategy

- **Sequencing.** The two errors, then the Position ID (encoder with the documented and asymmetric vectors, decoder with its refusals, properties), then the Match ID (layout and encoder, decoder with its refusals and out-of-band values, properties), then the public API, the fixtures, the state machine's invariant, and the docs once the numbers are measured.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415). The vectors in the tests are derived by hand, with the derivation in a comment, before the code runs on them.
- **Constraints.** The engine stays pure (ADR-002) and draws no random number and reads no clock (ADR-004); `keys.py` changes only if the check of spec Q002 fails; the golden file is hand-edited and only gains a field; the graph fixtures are regenerated, never edited.
- **Parallel work.** None: the steps share `codecs.py` and its tests.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-11/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-11)
- PRD: `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (FR-111)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`, `ADR-006-contract-codegen.md`
- BG-7, BG-8, BG-10, BG-12: `.knowledge/artifacts/tickets/BG-7/spec.md` (Q005 the centred cube above 1, Q006 the settings, Q009 the errors), `.knowledge/artifacts/tickets/BG-8/spec.md` (Q006 the key, Q008 the fixture format, Q013 the loader), `.knowledge/artifacts/tickets/BG-10/spec.md` (the graph fixtures), `.knowledge/artifacts/tickets/BG-12/spec.md` (Q006, Q008, Q009, Q015 the state)
- Existing code: `backend/engine/src/backgammon_engine/` (`keys.py`, `state.py`, `cube.py`, `errors.py`), `backend/engine/tests/` (`strategies.py`, `builders.py`, `match_builders.py`, `goldens.py`, `graph_fixtures.py`, `test_match_machine.py`), `contracts/`

## 2. Requirements Traceability

- **F001-ERRORS**: P001.
- **F002-ENCODE-POSITION-ID**, **F010-KEY-SIDE-ORDER**: P002.
- **F003-DECODE-POSITION-ID**: P003, P004.
- **F004-ENCODE-MATCH-ID**: P005.
- **F005-DECODE-MATCH-ID**, **F006-OUT-OF-BAND-VALUES**, **F007-CRAWFORD-STATUS**, **F008-PHASES**: P005 (encoding side), P006 (decoding side), P007 (properties).
- **F009-PUBLIC-API**: P001 (errors), P008.
- **F011-GOLDEN-POSITION-IDS**: P009.
- **F012-GRAPH-FIXTURE-POSITION-IDS**: P010.
- **F013-CONTRACTS-README**, **F014-DOCS**: P012.
- **N001-PURITY**: `lint-imports` and `deptry` at every checkpoint.
- **N002-TYPES-AND-IMMUTABILITY**: `make typecheck-backend` at every step.
- **N003-ACTIONABLE-ERRORS**: message assertions in P003 and P006.
- **N004-DOCSTRINGS**: every source step; doctests run with the tests (P008).
- **N005-COVERAGE**: the engine gate at every checkpoint.
- **N006-CI-TIME**: timings at K003 and K004.
- **N007-CHEAP-CODECS**: a scratch timing at K002 (not asserted).
- **E001 to E017**: E001 to E005 in P002 and P003; E006 to E016 in P005 and P006; E017 in P006; all of them again in the properties of P004 and P007.
- **Deferred:** the combined GNUBG ID and XGID, match files, storing IDs (M3), wire DTOs (BG-19), a GNU Backgammon cross-check (owner's approval), recording how a game ended or a forfeit in the state (spec, out of scope).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415); vectors are worked out by hand first (T001).
- **Vectors and refusals.** Parametrised tables of hand-derived IDs and of malformed IDs with their messages (Y404, Y407).
- **Properties.** Two per codec: value → ID → value over representable values, and ID → value → ID over random and mutated strings (Y414); plus one invariant in BG-12's state machine, which reuses its reachable states.
- **Integration.** The golden and graph fixtures carry IDs checked against the engine (Y406).
- **Checkpoints.** K001 after the Position ID, K002 after the Match ID and the API, K003 after the fixtures and the machine (with the `ci` cost of the new tests), K004 after the docs (everything, and the CI timing back to back).

## 3. Implementation Steps (P###)

### Work Package: Errors and the Position ID

- [x] **P001-ERRORS**: The codecs' errors.
  - **Purpose**: `InvalidPositionIdError` and `InvalidMatchIdError` (F001, C001, spec Q012).
  - **What to do**:
    1. Extend `test_errors.py`: both are `InvalidValueError`s, so `ValueError`s and `EngineError`s (U001).
    2. Run it and see it fail (import error).
    3. Add both classes to `errors.py` and its `__all__`, with docstrings; mention them in the module docstring; re-export them from the package (its test requires every public name).
  - **Implements**: F001, C001
  - **Files affected**:
    - **W001**: `backend/engine/src/backgammon_engine/errors.py` (modify)
    - **W002**: `backend/engine/tests/test_errors.py` (modify)
    - **W003**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: PY501, PY507
    - **Avoids**: PY509
  - **Dependencies**: none
  - **Validation**: U001; `uv run pytest backend/engine/tests/test_errors.py backend/engine/tests/test_package.py`; `make typecheck-backend`.

- [x] **P002-POSITION-ID-ENCODER**: The Position ID encoder and the side order of the key.
  - **Purpose**: `encode_position_id` on `position_key`, the documented start, the asymmetric check of spec Q002 and the hand vectors (F002, F010, C002, S007).
  - **What to do**:
    1. Write `test_position_id.py` with the encoding half of U002 to U005 and U007: the start with either side on roll (`4HPwATDgc/ABMA`); White's 3-1 opening (8/5 6/5) with Black on roll (`sGfwATDgc/ABMA`) and with White on roll (`4HPwATCwZ/ABMA`); every checker off; a lone White checker on the bar, each side on roll; a one-checker variant; the ID as the padded key; a 16-checker variant refused. Each vector's bits, bytes and base64 groups in a comment.
    2. Run it and see it fail (import error).
    3. Create `codecs.py` with the module docstring, `PositionId` and `encode_position_id` (L001), and the shared base64 helper.
    4. If the asymmetric vector fails, the key's order is wrong: swap the two halves in `keys.py`, update its docstring and BG-8's key tests, and record it in the log (spec Q002). Otherwise leave `keys.py` alone.
  - **Interface/contract notes**: `encode_position_id(board: Board, side: Side) -> PositionId`, `side` on roll; 14 characters; `InvalidPositionIdError` above 15 checkers a side.
  - **Implements**: F002, F010, C002, M001, V018 (Position ID), E001 to E004
  - **Files affected**:
    - **W004**: `backend/engine/src/backgammon_engine/codecs.py` (create)
    - **W005**: `backend/engine/tests/test_position_id.py` (create)
  - **Code quality**:
    - **Follows**: PY302, PY105, PY108, Y314, Y404
    - **Avoids**: Z203, Z108
  - **Dependencies**: P001
  - **Validation**: U002 to U005 (encoding), U007; `uv run pytest backend/engine/tests/test_position_id.py backend/engine/tests/test_keys.py`; `make typecheck-backend`.

- [x] **P003-POSITION-ID-DECODER**: The strict Position ID decoder.
  - **Purpose**: `decode_position_id` and its refusals (F003, C002, V001 to V006, spec Q004, Q005).
  - **What to do**:
    1. Extend `test_position_id.py`: every vector of P002 decodes back to its board (for its variant); the refusals of U006, each with its message (a 13- and a 15-character string, the empty string, `==` padding, `-`, a space, `é`, a last `B`, `//////////////`, a bit after the slots, a point held by both sides, a standard ID read as a one-checker variant).
    2. Run them and see them fail.
    3. Add `decode_position_id` (L002) with one private helper per check, so each refusal has its own message.
  - **Interface/contract notes**: `decode_position_id(position_id: str, side: Side, variant: Variant = STANDARD) -> Board`; raises `InvalidPositionIdError` (a board error chained with `from`).
  - **Implements**: F003, C002, V001 to V006, E002, E003, E005
  - **Files affected**:
    - **W004**: `backend/engine/src/backgammon_engine/codecs.py` (modify)
    - **W005**: `backend/engine/tests/test_position_id.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY502, PY513, Y404
    - **Avoids**: PZ103, Z304
  - **Dependencies**: P002
  - **Validation**: U002 to U006; `uv run pytest backend/engine/tests/test_position_id.py`; `make typecheck-backend`; `uv run ruff check backend/engine`.

- [x] **P004-POSITION-ID-PROPERTIES**: Both round trips of the Position ID.
  - **Purpose**: value → ID → value and ID → value → ID as properties (S003, spec Q005).
  - **What to do**:
    1. Create `test_codec_properties.py` with `position_id_texts()` (random strings over the alphabet; valid IDs of random boards with one character replaced or one bit flipped) and U016 (any board of any variant, either side, decodes back) and U017 (any such string raises `InvalidPositionIdError` or encodes back to itself).
    2. Run them: they pass if P003 is right; break the decoder by hand once (accept a non-zero padding bit) to see U017 fail, then restore it.
    3. Count with `event()` how often U017's strings are accepted, so the property is known to exercise both outcomes.
  - **Implements**: F002, F003, S003
  - **Files affected**:
    - **W007**: `backend/engine/tests/test_codec_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y411
    - **Avoids**: Z305, Z300
  - **Dependencies**: P003
  - **Validation**: U016, U017; `uv run pytest backend/engine/tests/test_codec_properties.py --hypothesis-show-statistics`.

### Work Package: The Match ID

- [x] **P005-MATCH-ID-ENCODER**: The Match ID's layout and encoder.
  - **Purpose**: `encode_match_id` with the fields of M003 and the mapping of M004 (F004, F007, F008, C003, spec Q003, Q007 to Q011).
  - **What to do**:
    1. Write `test_match_id.py` with the encoding half of U008 to U010 and U013: the documented `QYkqASAAIAAA`; the hand vectors of U009 (each state built by commands through the decider where it can be, by hand otherwise); the field changes of U010; the range limits of U013. Each vector's fields, bytes and base64 groups in a comment.
    2. Run it and see it fail (import error).
    3. Add `MatchId`, the private `_Field` layout and `encode_match_id` (L003, L004) to `codecs.py`.
  - **Interface/contract notes**: `encode_match_id(state: MatchState) -> MatchId`; White is player 0; bit 66 set for a money session without the Jacoby rule; `InvalidMatchIdError` above 32767 points or a cube of 32768.
  - **Implements**: F004, F007, F008, C003, M002 to M004, V018, E006 to E011, E014, E015
  - **Files affected**:
    - **W004**: `backend/engine/src/backgammon_engine/codecs.py` (modify)
    - **W006**: `backend/engine/tests/test_match_id.py` (create)
  - **Code quality**:
    - **Follows**: PY302, PY105, PY108, PY301, Y314
    - **Avoids**: PZ115, Z108
  - **Dependencies**: P002
  - **Validation**: U008 to U010, U013 (encoding); `uv run pytest backend/engine/tests/test_match_id.py`; `make typecheck-backend`.

- [x] **P006-MATCH-ID-DECODER**: The strict Match ID decoder and its out-of-band values.
  - **Purpose**: `decode_match_id` (F005 to F008, C003, V007 to V017, spec Q005 to Q009).
  - **What to do**:
    1. Extend `test_match_id.py`: every vector of P005 decodes back with its Position ID, settings and game number; the refusals of U011 with their messages; the settings of U012 (defaults, kept, disagreeing, a Crawford flag without the rule, a cube in the Crawford game, above the maximum, a Position ID with no game); the ranges of U013; the losses of U014.
    2. Run them and see them fail.
    3. Add `decode_match_id` (L005, L006), split into private helpers (reading the fields, checking them against the game state, the settings, the phase, the state) to stay within ruff's limits on branches and returns.
  - **Interface/contract notes**: `decode_match_id(match_id: str, position_id: str | None = None, *, settings: MatchSettings | None = None, game_number: int | None = None) -> MatchState`; raises `InvalidMatchIdError` (an `InvalidStateError` chained with `from`) and lets the Position ID's `InvalidPositionIdError` through.
  - **Implements**: F005 to F008, C003, M004, M005, V007 to V017, E007 to E017
  - **Files affected**:
    - **W004**: `backend/engine/src/backgammon_engine/codecs.py` (modify)
    - **W006**: `backend/engine/tests/test_match_id.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, PY502, PY513, PY111, Y404
    - **Avoids**: Z107, PZ103, Z304
  - **Dependencies**: P005
  - **Validation**: U008 to U014; `uv run pytest backend/engine/tests/test_match_id.py`; `make typecheck-backend`; `uv run ruff check backend/engine`.

- [x] **P007-MATCH-ID-PROPERTIES**: Both round trips of the Match ID.
  - **Purpose**: state → IDs → state over representable states, ID → state → ID over random field values (S003, M005, spec Q005).
  - **What to do**:
    1. Extend `test_codec_properties.py` with `representable_states()` and `match_id_fields()` (L007), U018 and U019, with `event()` labels for the phases reached and the share of accepted IDs.
    2. Run them; break the decoder by hand once (forget to check the turn bit) to see U019 fail, then restore it.
  - **Implements**: F004 to F008, S003, M005
  - **Files affected**:
    - **W007**: `backend/engine/tests/test_codec_properties.py` (modify)
    - **W024**: `backend/engine/tests/match_builders.py` (modify: the shared helpers `position_id_of()` and `through_the_ids()`)
  - **Code quality**:
    - **Follows**: Y414, Y412
    - **Avoids**: Z305, Z300
  - **Dependencies**: P006
  - **Validation**: U018, U019; `uv run pytest backend/engine/tests/test_codec_properties.py --hypothesis-show-statistics`.

- [x] **P008-PUBLIC-API**: The package exports and the doctests.
  - **Purpose**: `backgammon_engine` re-exports the codecs (F009, C004).
  - **What to do**:
    1. Extend `test_package.py`: `codecs` joins the modules whose public names the package exports; the new names are exported (U015).
    2. Run it and see it fail.
    3. Re-export the names from `backgammon_engine/__init__.py` in its sorted `__all__`; check every docstring example of `codecs.py` runs (`--doctest-modules`).
  - **Implements**: F009, C004
  - **Files affected**:
    - **W003**: `backend/engine/src/backgammon_engine/__init__.py` (modify)
    - **W008**: `backend/engine/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY201, PY405, Y413
    - **Avoids**: Z101
  - **Dependencies**: P006
  - **Validation**: U015; `uv run pytest backend/engine/tests/test_package.py backend/engine/src/backgammon_engine/codecs.py`; `uv run lint-imports`.

### Work Package: Fixtures and the state machine

- [x] **P009-GOLDEN-POSITION-IDS**: The goldens carry their Position IDs.
  - **Purpose**: the `position_id` field and its drift test (F011, C005, spec Q013).
  - **What to do**:
    1. Extend `test_goldens.py`: every golden's `position_id` equals `encode_position_id(board, roller)` and decodes back to its board, with a message naming the value to write (I001); the loader's faulty-field table gains a `position_id` case.
    2. Run it and see it fail (no field).
    3. Read the field in `goldens.py` (`Golden.position_id: str | None`).
    4. Add `"position_id"` after `"dice"` in each of the 61 fixtures, with a scratch script kept outside the repository, and check the diff adds exactly one line per fixture.
  - **Implements**: F011, C005, M006
  - **Files affected**:
    - **W009**: `contracts/fixtures/golden-positions.json` (modify)
    - **W010**: `backend/engine/tests/goldens.py` (modify)
    - **W011**: `backend/engine/tests/test_goldens.py` (modify)
  - **Code quality**:
    - **Follows**: Y406, Y407, Y315
    - **Avoids**: Z308, Z301
  - **Dependencies**: P003
  - **Validation**: I001; `uv run pytest backend/engine/tests/test_goldens.py`; `git diff --stat contracts/fixtures/golden-positions.json` (61 insertions).

- [x] **P010-GRAPH-FIXTURE-POSITION-IDS**: The graph fixtures carry them too.
  - **Purpose**: the exporter writes `position_id`; the file is regenerated (F012, C006, spec Q013).
  - **What to do**:
    1. Extend `test_graph_fixtures.py`: each graph fixture's `position_id` is its golden's (I002).
    2. Run it and see it fail.
    3. Write the field in `graph_fixtures.graph_fixture()` (after `dice`) and mention it in `NOTE`; regenerate with `uv run python backend/engine/tests/graph_fixtures.py`; check the diff adds one line per fixture and changes the note only.
  - **Implements**: F012, C006, M006
  - **Files affected**:
    - **W012**: `backend/engine/tests/graph_fixtures.py` (modify)
    - **W013**: `contracts/fixtures/play-graphs.json` (regenerate)
    - **W014**: `backend/engine/tests/test_graph_fixtures.py` (modify)
  - **Code quality**:
    - **Follows**: Y406
    - **Avoids**: Z308
  - **Dependencies**: P009
  - **Validation**: I002; `uv run pytest backend/engine/tests/test_graph_fixtures.py backend/engine/tests/test_goldens.py`.

- [x] **P011-MACHINE-INVARIANT**: The state machine checks its states through the IDs.
  - **Purpose**: every reachable state round-trips as M005 says (U020, spec Q014).
  - **What to do**:
    1. Add an invariant to `test_match_machine.py`: encode the state's IDs and decode them with its settings and game number; during a game the result is the state; between games and at the end it is the state but for its Crawford status, phase and winner, with `event()` labels counting the exact ones.
    2. Run the machine; break the encoder by hand once (drop the turn bit) to see it fail, then restore it.
    3. Time the machine at the `ci` profile with coverage, before (the baseline) and after.
  - **Implements**: M005, S003
  - **Files affected**:
    - **W015**: `backend/engine/tests/test_match_machine.py` (modify)
  - **Code quality**:
    - **Follows**: Y414, Y315
    - **Avoids**: Z305
  - **Dependencies**: P006
  - **Validation**: U020; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_match_machine.py --cov --durations=5`.

### Work Package: Documentation and validation

- [x] **P012-DOCS**: The IDs page, the indexes and the contracts README.
  - **Purpose**: F013, F014, C008, spec Q015.
  - **What to do**:
    1. Write `.knowledge/01-game-domain/06-position-and-match-ids.md`: purpose and API; the Position ID with the worked decoding of `sGfwATDgc/ABMA` and the side order; the Match ID's fields with the worked decoding of `QYkqASAAIAAA`; the mapping to the match state; what the Match ID cannot hold; what decoding needs; the errors; the fixtures; how it is checked (with the measured numbers).
    2. Update the chapter index and the master index; the vocabulary page (the codecs in the modules, the two errors in the invariants table and the hierarchy diagram); the move-rules page (the side order is confirmed; a link to the new page).
    3. Update `contracts/README.md`: the `position_id` row, the example, the graph section and the steps to add a golden.
  - **Implements**: F013, F014, C008, S009
  - **Files affected**:
    - **W016**: `contracts/README.md` (modify)
    - **W017**: `.knowledge/01-game-domain/06-position-and-match-ids.md` (create)
    - **W018**: `.knowledge/01-game-domain/index.md` (modify)
    - **W019**: `.knowledge/index.md` (modify)
    - **W020**: `.knowledge/01-game-domain/01-engine-vocabulary.md` (modify)
    - **W021**: `.knowledge/01-game-domain/02-move-rules.md` (modify)
  - **Code quality**:
    - **Follows**: PY400, Y313
    - **Avoids**: Z403
  - **Dependencies**: P011
  - **Validation**: I004; `make docs`.

- [x] **P013-FINAL-VALIDATION**: Everything, the CI timing and the records.
  - **Purpose**: S001 to S010; the plan's log and the spec's status.
  - **What to do**:
    1. Run `make check`, `make docs`, `make bench` and `uv run pre-commit run --files` on every created or changed file (through `xargs`, since zsh does not split an unquoted list).
    2. Time `HYPOTHESIS_PROFILE=ci make test-backend` twice back to back and compare with the two baseline runs.
    3. Fill in the log below; set the spec's status to Implemented.
  - **Implements**: S001 to S010
  - **Files affected**:
    - **W022**: `.knowledge/artifacts/tickets/BG-11/spec.md` (modify)
    - **W023**: `.knowledge/artifacts/tickets/BG-11/plan.md` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P012
  - **Validation**: I003 to I005.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/engine/src/backgammon_engine/errors.py`
  - **Action**: Modify
  - **Purpose**: The two codec errors
  - **Related specs**: F001, C001
  - **Modified in steps**: P001
- [x] **W002**: `backend/engine/tests/test_errors.py`
  - **Action**: Modify
  - **Purpose**: Their place in the hierarchy (U001)
  - **Related specs**: F001
  - **Modified in steps**: P001
- [x] **W003**: `backend/engine/src/backgammon_engine/__init__.py`
  - **Action**: Modify
  - **Purpose**: Re-exports the errors and the codecs
  - **Related specs**: F009, C004
  - **Modified in steps**: P001, P008
- [x] **W004**: `backend/engine/src/backgammon_engine/codecs.py`
  - **Action**: Create
  - **Purpose**: Both codecs
  - **Related specs**: C002, C003, A001 to A004, L001 to L006, M001 to M004
  - **Modified in steps**: P002, P003, P005, P006
- [x] **W005**: `backend/engine/tests/test_position_id.py`
  - **Action**: Create
  - **Purpose**: Position ID vectors and refusals
  - **Related specs**: U002 to U007
  - **Modified in steps**: P002, P003
- [x] **W006**: `backend/engine/tests/test_match_id.py`
  - **Action**: Create
  - **Purpose**: Match ID vectors, fields, refusals, settings, ranges and losses
  - **Related specs**: U008 to U014
  - **Modified in steps**: P005, P006
- [x] **W007**: `backend/engine/tests/test_codec_properties.py`
  - **Action**: Create
  - **Purpose**: The four round-trip properties and their strategies
  - **Related specs**: U016 to U019, L007, T002
  - **Modified in steps**: P004, P007
- [x] **W008**: `backend/engine/tests/test_package.py`
  - **Action**: Modify
  - **Purpose**: The codecs' public names (U015)
  - **Related specs**: F009
  - **Modified in steps**: P008
- [x] **W009**: `contracts/fixtures/golden-positions.json`
  - **Action**: Modify
  - **Purpose**: A `position_id` per golden
  - **Related specs**: F011, M006, T003
  - **Modified in steps**: P009
- [x] **W010**: `backend/engine/tests/goldens.py`
  - **Action**: Modify
  - **Purpose**: Reads `position_id`
  - **Related specs**: F011, C005
  - **Modified in steps**: P009
- [x] **W011**: `backend/engine/tests/test_goldens.py`
  - **Action**: Modify
  - **Purpose**: The goldens' ID drift test (I001)
  - **Related specs**: F011
  - **Modified in steps**: P009
- [x] **W012**: `backend/engine/tests/graph_fixtures.py`
  - **Action**: Modify
  - **Purpose**: Writes `position_id` in the graph fixtures
  - **Related specs**: F012, C006
  - **Modified in steps**: P010
- [x] **W013**: `contracts/fixtures/play-graphs.json`
  - **Action**: Regenerate
  - **Purpose**: The graph fixtures, with their IDs
  - **Related specs**: F012, M006
  - **Modified in steps**: P010
- [x] **W014**: `backend/engine/tests/test_graph_fixtures.py`
  - **Action**: Modify
  - **Purpose**: Each graph fixture's ID is its golden's (I002)
  - **Related specs**: F012
  - **Modified in steps**: P010
- [x] **W015**: `backend/engine/tests/test_match_machine.py`
  - **Action**: Modify
  - **Purpose**: The IDs invariant (U020)
  - **Related specs**: M005
  - **Modified in steps**: P011
- [x] **W016**: `contracts/README.md`
  - **Action**: Modify
  - **Purpose**: Documents `position_id`
  - **Related specs**: F013
  - **Modified in steps**: P012
- [x] **W017**: `.knowledge/01-game-domain/06-position-and-match-ids.md`
  - **Action**: Create
  - **Purpose**: The IDs page, with worked examples
  - **Related specs**: F014
  - **Modified in steps**: P012
- [x] **W018**: `.knowledge/01-game-domain/index.md`
  - **Action**: Modify
  - **Purpose**: Lists the new page
  - **Related specs**: F014
  - **Modified in steps**: P012
- [x] **W019**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter description mentions the IDs
  - **Related specs**: F014
  - **Modified in steps**: P012
- [x] **W020**: `.knowledge/01-game-domain/01-engine-vocabulary.md`
  - **Action**: Modify
  - **Purpose**: The codecs, and the two errors in the hierarchy
  - **Related specs**: F001, F014
  - **Modified in steps**: P012
- [x] **W021**: `.knowledge/01-game-domain/02-move-rules.md`
  - **Action**: Modify
  - **Purpose**: The key's side order is confirmed; a link to the new page
  - **Related specs**: F010, F014
  - **Modified in steps**: P012
- [x] **W022**: `.knowledge/artifacts/tickets/BG-11/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P013
- [x] **W023**: `.knowledge/artifacts/tickets/BG-11/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step
- [x] **W024**: `backend/engine/tests/match_builders.py`
  - **Action**: Modify
  - **Purpose**: The shared helpers `position_id_of()` and `through_the_ids()`, used by the Match ID tests, the properties and the state machine
  - **Related specs**: C007
  - **Modified in steps**: P007

## 5. Integration Points (G###)

- **G001-PERSISTENCE**: from M3, a column stores the IDs of a position or a match state; the log stays the source of truth.
  - **Connects**: `codecs.py`, M3's infrastructure
  - **Contract**: A001 to A004, M005
  - **Implemented in**: P002 to P006
- **G002-PROTOCOL**: BG-19 may carry IDs in DTOs and map the two errors to validation errors.
  - **Connects**: `codecs.py`, `backgammon_protocol`
  - **Contract**: M001, M002, C001
  - **Implemented in**: P001, P008
- **G003-FRONTEND-FIXTURES**: the frontend's fixture readers ignore `position_id`, or key fixtures by it.
  - **Connects**: `contracts/fixtures/`, BG-14's parser
  - **Contract**: M006
  - **Implemented in**: P009, P010
- **G004-DOCS-MIRROR**: the new page in the docs site.
  - **Connects**: `.knowledge/01-game-domain/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks
  - **Implemented in**: P012

## 6. Testing Checkpoints (K###)

- [x] **K001-POSITION-ID**: The errors and the Position ID pass.
  - **After step**: P004
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U007, U016, U017, F001 to F003, F010
- [x] **K002-MATCH-ID-AND-API**: The Match ID and the public API pass.
  - **After step**: P008
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U008 to U015, U018, U019, F004 to F009
- [x] **K003-FIXTURES-AND-MACHINE**: The fixtures and the machine pass; the new tests' `ci` cost is measured with coverage.
  - **After step**: P011
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine/tests/test_codec_properties.py backend/engine/tests/test_match_machine.py --cov --durations=10`
  - **Validates**: I001, I002, U020, N006
- [x] **K004-EVERYTHING**: The full check, the docs, the benchmark, the CI timing and the hooks pass.
  - **After step**: P013
  - **Run**: `make check`; `make docs`; `make bench`; `HYPOTHESIS_PROFILE=ci make test-backend` twice; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I003 to I005, S001 to S010

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-11 commit after review, and stays unchecked here.

- [x] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-11 commit after review).
  - **After step**: before P001
  - **Includes files**: W022, W023
  - **Message template**: `docs: add the BG-11 spec and plan (BG-11)`
- [x] **X002-POSITION-ID**: The errors and the Position ID codec (squashed into a single BG-11 commit after review).
  - **After step**: P004
  - **Includes files**: W001 to W005, W007
  - **Message template**: `feat(engine): add the GNU Backgammon Position ID codec (BG-11)`
- [x] **X003-MATCH-ID**: The Match ID codec and the public API (squashed into a single BG-11 commit after review).
  - **After step**: P008
  - **Includes files**: W003, W004, W006 to W008, W024
  - **Message template**: `feat(engine): add the GNU Backgammon Match ID codec (BG-11)`
- [x] **X004-FIXTURE-IDS**: The fixtures' Position IDs and the machine's invariant (squashed into a single BG-11 commit after review).
  - **After step**: P011
  - **Includes files**: W009 to W015
  - **Message template**: `test(engine): carry Position IDs in the fixtures (BG-11)`
- [x] **X005-DOCS**: The IDs page, the indexes and the contracts README (squashed into a single BG-11 commit after review).
  - **After step**: P012
  - **Includes files**: W016 to W021
  - **Message template**: `docs: document the Position and Match IDs (BG-11)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F014, through U001 to U020 and I001 to I005.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`, U015), N002 (`make typecheck-backend`), N003 (message assertions), N004 (doctests, ruff's docstring rules), N005 (the coverage gate), N006 (`ci` timings), N007 (a scratch timing).
- **Edge cases:** E001 to E017, in the vector, refusal and loss tables and the properties, as listed per step.
- **Manual testing:** none required by the ticket; with the owner's approval to install GNU Backgammon, `set board sGfwATDgc/ABMA` and a money game with `set jacoby off` settle spec R001 and R002 in a minute.
- **Acceptance criteria:** S001 to S010, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K003 each leave a green tree; once committed, the single BG-11 commit.
- **Revert procedure:** the change is additive. Reverting means deleting `codecs.py`, the three new test files and the new knowledge page, and restoring `errors.py`, the package `__init__.py`, the changed tests and helpers, both fixture files, `contracts/README.md` and the edited knowledge pages from git.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **U017, U019 (strings).** One random mutation per example proved weak: a single random bit flip reaches a given field's bit about once in 72 draws, and a decoder that no longer checked the turn bit survived three local runs. Each drawn ID now has every one of its single-bit neighbours checked (84 for a Position ID, padding bits included; 72 for a Match ID) in two dedicated tests, beside the random-string and random-field tests; the spec's U017, U019, L007 and Q014 were updated.
- **Q014 (budget).** At the full profile the six codec properties took about 16 s in CI with coverage, mostly in Hypothesis's generation of boards and states. The round trips now run a quarter of the profile (at least 100: 100, 500, 25,000) and the every-flip tests a twentieth (at least 10: 10, 100, 5,000): about 4 s. The random-fields Match ID test decodes with a fixed Position ID instead of drawing a board. The spec's Q014 records the decision and the numbers.
- **L007 (scores).** Uniform scores almost never landed on `length - 1`, so one run drew no post-Crawford state at all and a planted "no post-Crawford inference" bug slipped past the properties. Scores are now drawn near the end of the match two times in three, and every sample lists its usual values first (lengths, the override of the Crawford flag), because Hypothesis favours the first entries: post-Crawford states make up 6 to 17% of the examples.
- **C007 (helpers).** `position_id_of()` and `through_the_ids()` live in `match_builders.py`, shared by `test_match_id.py`, `test_codec_properties.py` and the state machine.
- **C003.** The decoder reads the cube owner with the other fields, before the game state (the spec's V010 to V012 order); `_phase()` takes the decoded `Score`; `_ENDED_BY` is a `MappingProxyType`, like the engine's other constant tables.
- **F010.** `keys.py` did not change: the asymmetric vector passed on the first run.
- No other gap: every F###, S###, E### and U### item is implemented and tested.

## Lessons Learned

- A strictness property ("every accepted string encodes back to itself") needs the strings next to valid ones: random strings are refused for unrelated reasons, and one random flip per example rarely reaches a given field. Checking every one-bit neighbour of a valid ID is cheap and catches canonical-form bugs at once.
- Hypothesis favours the first entries of a sample, as `strategies.py` already warned: a list of lengths that starts with a one-point match, or a sample of scores that starts with 0, quietly removes the interesting cases.
- A test file copied outside the tests folder does not get that folder's `conftest.py`, so the profile was not loaded and the first "before" timing of the machine ran 25 examples instead of 100; `-p conftest` loads it as a plugin.
- Test data can test the wrong rule: `//////////////` sets padding bits, so it exercised the padding check rather than the checker count; `/////////////w` sets the 80 bits of the key and nothing else.

## Key Decisions and Deviations From Plan

- **P002.** The hand-derived vectors, the asymmetric one included, passed on the first run: BG-8's side order (the side not on roll first) is GNU Backgammon's, and `keys.py` is unchanged (spec Q002).
- **P005, P006.** The manual's `QYkqASAAIAAA` and every hand-derived Match ID matched on the first run. `decode_match_id` takes the `MatchSettings` the ID lacks rather than three loose arguments (spec Q006, Z107), which also keeps it within ruff's five arguments.
- **P007.** The every-flip tests and the score bias (see the gaps above).
- **P009.** The 61 `position_id` fields were added after `dice` by a scratch script outside the repository, which checked the JSON still parsed and the IDs matched the engine: 61 insertions, one per fixture; the eight opening goldens carry the documented `4HPwATDgc/ABMA`.
- **P010.** The regenerated `play-graphs.json` gains one `position_id` line per fixture (10) and its note; nothing else changes.
- **Mutation checks.** Eleven bugs planted one at a time in `codecs.py`, each restored byte for byte (checked with `shasum`), against the three codec test files at the local size: no post-Crawford inference; offers not swapping the turn bit; the Jacoby polarity inverted; game states 3 and 4 not refused by their own check; a double with dice accepted; two winners accepted; unused bits ignored; the key's halves swapped on decoding; bits after the slots ignored; no match over inferred; the two scores swapped. Every one is caught by at least one suite. The properties miss three, for good reasons: in two the ID is still refused by another rule (the unit tests pin the message), and a finished match with two winners round-trips, so refusing it is a choice that the unit tests pin. The state machine's invariant caught an encoder that ignored offers in the turn bit in 3 runs of 3.
- **Cleanup.** The scratch scripts (vector check, mutation harness, golden update) and the timing logs live in the session's scratch folder, outside the repository.

## Validation Results

- **K001 (the Position ID):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 1,309 tests, 100% engine branch coverage. `codecs.py` reaches 100% branch coverage from its own unit tests.
- **K002 (the Match ID and the API):** the same gates pass: 1,430 tests, 100% engine branch coverage (1,600 statements, 444 branches); both import contracts kept; `deptry` clean. A scratch timing of one call each: `encode_position_id` 6.5 us, `decode_position_id` 7.6 us, `encode_match_id` 1.9 us, `decode_match_id` 13.3 us (with its Position ID and the `MatchState`) (N007).
- **K003 (the fixtures and the machine):** `make test-backend` passes with 1,493 tests. At the `ci` profile with coverage, the six codec properties take about 4.1 s in all (1.05, 0.79, 0.71, 0.66, 0.61 and 0.28 s), the three codec test files 4.4 s; before scaling, the properties took about 16 s. The state machine took 7.0 s and 6.3 s without the IDs invariant and 6.4 s and 7.5 s with it, back to back: the invariant's cost is within the test's run-to-run noise. Over its runs the invariant reached every phase, both exact and lossy states between games.
- **K004 (everything):** `make check` passes (backend lint, types and tests; the frontend's lint, types and tests; context validation): 1,493 backend tests, 100% engine branch coverage (1,600 statements, 444 branches). `make docs` passes with warnings as errors: the "Position and Match IDs" page renders with one H1, no skipped level and six tables, and the `codecs` API page documents its six public names. `make bench` runs (fast generator 31.4 us per position, graph 133.8 us, as recorded). `uv run pre-commit run --files` on the 24 created or changed files passes every hook that applies (exit code 0). CI timing, `HYPOTHESIS_PROFILE=ci make test-backend` with coverage as CI runs it, on the same machine: pytest took 117.1 s and 121.5 s before the change (1,263 tests), and 114.1 s and 116.1 s after it (1,493 tests), back to back. The difference is within the job's run-to-run noise; measured on their own, the new tests cost about 4.5 s with coverage (about 4% of the job), and the machine's invariant about 0.3 s (N006).
- **Test counts:** 1,493 in total, 230 of them new: 153 in the new files (36 in `test_position_id.py`, 107 in `test_match_id.py`, 6 properties in `test_codec_properties.py`, 4 doctests in `codecs.py`) and 77 in the changed ones (62 in `test_goldens.py`: a Position ID check per golden and a loader case; 8 in `test_package.py`; 6 in `test_errors.py`; 1 in `test_graph_fixtures.py`); the state machine's new invariant runs inside its existing test.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
