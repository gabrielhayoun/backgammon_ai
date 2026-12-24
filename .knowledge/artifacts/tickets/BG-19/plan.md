# Implementation Plan: Wire protocol package

**File:** `.knowledge/artifacts/tickets/BG-19/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-19/spec.md`
**Task ID:** BG-19
**Created:** 2026-12-24
**Status:** Completed (uncommitted: the commit points are squashed into a single BG-19 commit after review)

---

## Progress Summary

**Status:** Done. All 16 steps and the 5 checkpoints passed; the 5 commit points (X001 to X005) are left for the single BG-19 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 16 / 16

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-19-wire-protocol`, created from `main` at `d5c89f1` ("test: merge the shared Hypothesis profiles for every backend package (#28)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run; `make check` runs the frontend checks too.
- Pydantic is added with `uv add --package backgammon-protocol "pydantic>=2.14"`: pydantic 2.14.4, pydantic-core 2.50.5, typing-inspection 0.4.5 and annotated-types 0.8.0 are newly locked, every one uploaded at least 14 days before 2026-12-24 (spec D002). No dev tool is added.
- Pydantic's behaviour on the points the design relies on was checked with scratch scripts outside the repository: strict JSON mode, UUID spellings, aliases, PEP 695 aliases, the multi-schema export, the mypy plugin, and import-linter with modules that do not exist yet.
- BG-17 (`frontend/`) and BG-20 (`backend/ai`) are built at the same time in other worktrees; this plan touches neither folder, and keeps every shared-file edit small and additive (spec Q020).
- No commit, push, merge or rebase: the work stays uncommitted for review, and the user commits one commit per ticket.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q021 are decided in the spec.

**Risks (from spec R###)**
- **R001-STRICT-READERS-AND-EVOLUTION**: the policy is written in P015 and tested through U011.
- **R002-FASTAPI-PYTHON-MODE**: `CreateMatchRequest` is checked in Python mode from a decoded dictionary in P007.
- **R003-GRAPH-SIZE**: the measurements are recorded in the spec (N008); P008 maps the largest graphs of the properties.
- **R004-STATE-IN-EVERY-EVENT**: sizes recorded in the spec (N008).
- **R005-PARALLEL-MERGE**: every shared-file edit is listed in the log.
- **R006-NAME-CLASHES**: the mappers import the engine as a module (P008).
- **R007-PROBING-THE-DECIDER**: a test fails on an unknown command class (P010).

## 1. Implementation Strategy

- **Sequencing.** The package and its wiring; the base model, the errors and the vocabulary; the snapshot and graph DTOs, the events, the messages with parsing, the REST bodies; the mappers (state and graph, events, decisions and errors) and the public API; the schema export, the properties, the fixtures; the docs and the final validation.
- **Test first.** Each step writes its tests first, runs them and watches them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415). Expected DTOs in the mapper tests are written by hand from the engine's values, never produced by the code under test.
- **Constraints.** The protocol depends on the engine and Pydantic only, and the engine never imports it (ADR-002); the graph keeps BG-10's shape (ADR-003, spec Q007); `contracts/fixtures/play-graphs.json` and `golden-positions.json` do not change; the new fixture file is generated, never edited by hand.
- **Parallel work.** None inside the ticket: the steps build on each other.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-19/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-19; BG-21 to BG-28 for the consumers)
- Blueprint: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Component 2, Decisions 5 and 6)
- PRD: `.knowledge/artifacts/requirements/backgammon-platform-prd.md` (FR-108, FR-202, FR-604)
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`, `ADR-006-contract-codegen.md`
- Rules: `.claude/rules/backend.md`, `.claude/rules/contracts.md`, `.claude/rules/knowledge-docs.md`
- Existing code: `backend/engine/src/backgammon_engine/` (`match/`, `movegen/graph.py`, `codecs.py`, `state.py`), `backend/engine/tests/` (`match_builders.py`, `strategies.py`, `graph_fixtures.py`), `contracts/`

## 2. Requirements Traceability

- **F001-PACKAGE**: P001, P011.
- **F002-WIRE-MODEL**, **F018-ERRORS**: P002.
- **F003-VOCABULARY**, **F004-COMMAND-ID**: P003.
- **F007-SNAPSHOT-DTOS**, **F009-GRAPH-DTOS**: P004.
- **F008-EVENT-DTOS**: P005.
- **F005-CLIENT-MESSAGES**, **F006-SERVER-MESSAGES**, **F010-DECISIONS**, **F012-PARSING**, **F016-PROTOCOL-VERSION**: P006.
- **F011-REST-BODIES**: P007.
- **F013-MAPPERS**: P008, P009, P010.
- **F014-DECISION-MAPPER**, **F015-ERROR-CODES**: P010.
- **F017-SCHEMA-EXPORT**: P012.
- **F019-FIXTURES**: P014.
- **F020-GRAPH-FIXTURES-AGREE**: P008 (the test), P015 (the README and the graph page).
- **F021-IMPORT-CONTRACTS**, **F022-WORKSPACE-WIRING**: P001, P014 (`.gitattributes`), P015 (docs config, indexes, `AGENTS.md`).
- **F023-DOCS**: P015.
- **N001-BOUNDARIES**: `lint-imports` and `deptry` at every checkpoint.
- **N002-TYPES**: `make typecheck-backend` at every step.
- **N003-ONE-CONTRACT**: the strictness tests of P003 and P006; the docs of P015.
- **N004-DETERMINISM**: P012 (schema), P014 (fixtures).
- **N005-DOCSTRINGS**: every source step; doctests in P011.
- **N006-COVERAGE**: the coverage report at K003 to K005.
- **N007-CI-TIME**: timings before (preconditions) and at K004 and K005.
- **N008-FRAME-SIZE**: measured for the spec; the largest graphs run through the properties of P013.
- **E001 to E019**: E001 to E006 and E017 to E019 in P003 and P006; E007 and E008 in P008 and P013; E009 to E016 in P008 to P010.
- **Deferred:** routes (BG-23), the socket (BG-24), the OpenAPI document (BG-25), turn ids and acting seats (BG-21, BG-22), the import contract on `application/` (BG-21), inverse mappers (M3), the Match ID on the wire (FR-111, later).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415).
- **Hand-written frames and expectations.** Message tests parse frames written by hand (T001); mapper tests compare with DTOs written by hand from engine states reached through the decider (T002), so the code is never its own oracle (Z300).
- **Parametrised tables.** Every message type, every event class, every phase and every engine error, as tables (Y404).
- **Properties.** Round trips of generated messages; the graph mapping on random positions; decisions on random match walks (Y414), scaled to the active profile.
- **Integration.** The fixtures, BG-10's graphs, the schema across processes (Y406).
- **Checkpoints.** K001 after the vocabulary, K002 after the wire models, K003 after the mappers and the API, K004 after the schema, properties and fixtures (with the CI cost), K005 at the end.

## 3. Implementation Steps (P###)

### Work Package: Package and wiring

- [x] **P001-PACKAGE-AND-WIRING**: The workspace member, its dependencies and the shared configuration.
  - **Purpose**: `backend/protocol` exists, installs, type-checks and is covered by the workspace's tools (F001, F021, F022, C001, C014, spec Q001, Q019, Q020).
  - **What to do**:
    1. Write `backend/protocol/tests/test_package.py`: the distribution's version is `__version__`; `py.typed` ships; the declared dependencies are exactly `backgammon-engine` and `pydantic` (U001, first half).
    2. Run it and see it fail (no `__version__`).
    3. Complete the package: `README.md`, `src/backgammon_protocol/__init__.py` (docstring, `__version__`), `py.typed`; `pyproject.toml` already declares the engine and `pydantic>=2.14`.
    4. Wire the shared files, each edit additive: the root `pyproject.toml` (ruff `src`, pytest `pythonpath`, coverage `source_pkgs`, import-linter `root_packages` and the two contracts of Q019, mypy `plugins` and `mypy_path`, a `[tool.pydantic-mypy]` block) and the `Makefile` (`PY_PACKAGES`).
  - **Interface/contract notes**: `backgammon_protocol.__version__: str`; contracts "The engine never imports the protocol" and "The protocol stays a thin contract over the engine".
  - **Implements**: F001, F021, F022, C001, C014
  - **Files affected**:
    - **W001**: `backend/protocol/pyproject.toml` (create)
    - **W002**: `backend/protocol/README.md` (create)
    - **W003**: `backend/protocol/src/backgammon_protocol/__init__.py` (create)
    - **W004**: `backend/protocol/src/backgammon_protocol/py.typed` (create)
    - **W005**: `backend/protocol/tests/test_package.py` (create)
    - **W006**: `pyproject.toml` (modify)
    - **W007**: `Makefile` (modify)
    - **W008**: `uv.lock` (modify, by `uv add`)
  - **Code quality**:
    - **Follows**: PY118, PY200, Y102
    - **Avoids**: Z101
  - **Dependencies**: none
  - **Validation**: U001 (first half); `uv run pytest backend/protocol`; `make lint-backend`; `make typecheck-backend`; `uv run lint-imports`.

### Work Package: Base model, errors and vocabulary

- [x] **P002-WIRE-MODEL-AND-ERRORS**: The base of every model, and the package's errors.
  - **Purpose**: `WireModel` and `ProtocolError`, `InvalidMessageError`, `NoDecisionError` (F002, F018, C002, C011, spec Q002).
  - **What to do**:
    1. Write `test_base.py`: a small model derived from `WireModel` in the test is frozen, hashable, refuses an extra field and a coerced value, serialises by alias and takes its field descriptions from attribute docstrings; write `test_errors.py`: the hierarchy, and `InvalidMessageError.cmd_id`.
    2. Run them and see them fail (import errors).
    3. Write `base.py` and `errors.py`.
  - **Interface/contract notes**: `WireModel(BaseModel)` with `ConfigDict(strict=True, frozen=True, extra="forbid", serialize_by_alias=True, use_attribute_docstrings=True)`; `InvalidMessageError(message: str, *, cmd_id: UUID | None = None)`.
  - **Implements**: F002, F018, C002, C011, V001, V002
  - **Files affected**:
    - **W009**: `backend/protocol/src/backgammon_protocol/base.py` (create)
    - **W010**: `backend/protocol/src/backgammon_protocol/errors.py` (create)
    - **W011**: `backend/protocol/tests/test_base.py` (create)
    - **W012**: `backend/protocol/tests/test_errors.py` (create)
  - **Code quality**:
    - **Follows**: PY300, PY501, PY507, PY508
    - **Avoids**: PZ214, PY509
  - **Dependencies**: P001
  - **Validation**: `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P003-VOCABULARY-AND-COMMAND-IDS**: The named closed sets, ids and counts.
  - **Purpose**: the aliases of M001 and M002, with the command-id checks (F003, F004, C003, spec Q004, Q011).
  - **What to do**:
    1. Write `test_vocabulary.py`: each literal set equals the engine's values (U003); a UUIDv7 parses and serialises canonically, and each spelling of E006 is refused with its message, in JSON mode and (for `uuid.UUID` values of another version) in Python mode (U004); `TurnId`, `PlayId`, `NodeId` refuse negatives; `Identifier` refuses the empty string, 65 characters and a space; `SlotCounts` refuses 25 and 27 values and a negative count (V009, V010).
    2. Run it and see it fail.
    3. Write `vocabulary.py`.
  - **Interface/contract notes**: PEP 695 aliases, so each is a named schema definition; `COMMAND_ID_PATTERN: Final`; `CommandId` schema `{"type": "string", "format": "uuid", "pattern": COMMAND_ID_PATTERN}`.
  - **Implements**: F003, F004, C003, M001, M002, V004, V009, V010, E006
  - **Files affected**:
    - **W013**: `backend/protocol/src/backgammon_protocol/vocabulary.py` (create)
    - **W014**: `backend/protocol/tests/test_vocabulary.py` (create)
  - **Code quality**:
    - **Follows**: PY107, PY108, Y314, Y404
    - **Avoids**: Z108, Z200
  - **Dependencies**: P002
  - **Validation**: U003, U004; `uv run pytest backend/protocol`; `make typecheck-backend`; `uv run ruff check backend/protocol`.

### Work Package: Wire models

- [x] **P004-SNAPSHOT-AND-GRAPH-DTOS**: The match view, the snapshot and the graph.
  - **Purpose**: the DTOs of M005 and M007 (F007, F009, C004, C005, spec Q007, Q010, Q012).
  - **What to do**:
    1. Write `test_snapshot.py` and `test_graph.py`: hand-written JSON of a match view with and without a game, of a snapshot, of a graph (one inner node, one leaf, one play) parses and serialises back to the same JSON; `from` and `to` are the only spellings accepted; the bounds of V005 refuse their limits plus one.
    2. Run them and see them fail.
    3. Write `snapshot.py` and `graph.py`.
  - **Interface/contract notes**: `GameView.dice: tuple[DieFace, DieFace] | None`; `GraphEdgeView(CheckerMoveView)` adds `target`; `CheckerMoveView.from_point` and `to_point` with aliases `from` and `to`.
  - **Implements**: F007, F009, C004, C005, M005, M007, V005
  - **Files affected**:
    - **W015**: `backend/protocol/src/backgammon_protocol/snapshot.py` (create)
    - **W016**: `backend/protocol/src/backgammon_protocol/graph.py` (create)
    - **W017**: `backend/protocol/tests/test_snapshot.py` (create)
    - **W018**: `backend/protocol/tests/test_graph.py` (create)
  - **Code quality**:
    - **Follows**: PY319, PY400, Y404
    - **Avoids**: Z200, PZ206
  - **Dependencies**: P003
  - **Validation**: `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P005-EVENT-DTOS**: The 15 events.
  - **Purpose**: M006 and `MatchEvent` (F008, C006).
  - **What to do**:
    1. Write `test_events.py`: a hand-written frame per event type parses as `MatchEvent` and serialises back (parametrised); an opening tie has `opener: null` (E016); an unknown event type is refused.
    2. Run it and see it fail.
    3. Write `events.py`.
  - **Interface/contract notes**: `type` is the engine event's name in snake case; `play_made.moves` holds up to four moves.
  - **Implements**: F008, C006, M006, E016
  - **Files affected**:
    - **W019**: `backend/protocol/src/backgammon_protocol/events.py` (create)
    - **W020**: `backend/protocol/tests/test_events.py` (create)
  - **Code quality**:
    - **Follows**: PY107, Y404
    - **Avoids**: Z203
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P006-MESSAGES-AND-PARSING**: Both unions, the version and the parse functions.
  - **Purpose**: M003, M004, `PROTOCOL_VERSION`, `parse_client_message`, `parse_server_message` (F005, F006, F010, F012, F016, C007, spec Q003, Q005, Q008, Q016 to Q018).
  - **What to do**:
    1. Write `test_messages.py`: every client and every server message type parses from a hand-written frame and serialises back (U005, U006, parametrised); the discriminator errors (U007); strictness (U008); the parse error's `cmd_id` (U009); the decision rules (U010); `hello` (U011).
    2. Run it and see it fail.
    3. Write `messages.py`: the `GameCommand` base, eight client messages, six server messages, the unions, the private adapters and the parse functions (L002).
  - **Interface/contract notes**: A001, A002; `PROTOCOL_VERSION: Final = 1`; `DecisionRequiredMessage` checks V006 and V007 in a model validator.
  - **Implements**: F005, F006, F010, F012, F016, C007, M003, M004, M008, V003, V006 to V008, E001 to E005, E017 to E019
  - **Files affected**:
    - **W021**: `backend/protocol/src/backgammon_protocol/messages.py` (create)
    - **W022**: `backend/protocol/tests/test_messages.py` (create)
  - **Code quality**:
    - **Follows**: Y222, PY502, PY512, PY513, Y404
    - **Avoids**: PZ103, Z304
  - **Dependencies**: P005
  - **Validation**: U005 to U011; `uv run pytest backend/protocol`; `make typecheck-backend`; `uv run ruff check backend/protocol`.

- [x] **P007-REST-BODIES**: The REST bodies of the playable slice.
  - **Purpose**: M010 (F011, C008, spec Q013).
  - **What to do**:
    1. Write `test_rest.py`: both match formats parse; the refusals of U012; `CreateMatchRequest` also validates in Python mode from a JSON-decoded dictionary, as FastAPI does (R002); the other bodies round-trip.
    2. Run it and see it fail.
    3. Write `rest.py`.
  - **Interface/contract notes**: `MatchFormat = MatchToPoints | MoneySession` on `type`; `MAX_MATCH_LENGTH: Final = 64`.
  - **Implements**: F011, C008, M010
  - **Files affected**:
    - **W023**: `backend/protocol/src/backgammon_protocol/rest.py` (create)
    - **W024**: `backend/protocol/tests/test_rest.py` (create)
  - **Code quality**:
    - **Follows**: PY107, Y314
    - **Avoids**: Z205
  - **Dependencies**: P004
  - **Validation**: U012; `uv run pytest backend/protocol`; `make typecheck-backend`.

### Work Package: Mappers and the public API

- [x] **P008-STATE-AND-GRAPH-MAPPERS**: Engine states and graphs to DTOs.
  - **Purpose**: `settings_view`, `game_view`, `match_view`, `match_snapshot`, `checker_move_view`, `play_graph_view` (F013, F020, C009, spec Q007, Q010, Q011).
  - **What to do**:
    1. Write `test_state_mappers.py` (U013, the state half of U018) and `test_graph_mappers.py` (U015, I004): states reached through `match_builders`, expected views written by hand; the enum tables cover every engine member.
    2. Run them and see them fail.
    3. Write `mappers.py` with these functions, importing the engine as a module (R006).
  - **Interface/contract notes**: A003, A004, A005, A008.
  - **Implements**: F013, F020, C009, E007 to E010, E015
  - **Files affected**:
    - **W025**: `backend/protocol/src/backgammon_protocol/mappers.py` (create)
    - **W026**: `backend/protocol/tests/test_state_mappers.py` (create)
    - **W027**: `backend/protocol/tests/test_graph_mappers.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y313, Y404
    - **Avoids**: Z200, Z300, PZ106
  - **Dependencies**: P006
  - **Validation**: U013, U015, I004; `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P009-EVENT-MAPPERS**: Engine events to DTOs and event messages.
  - **Purpose**: `match_event` and `event_message` (F008, F013, C009, spec Q006).
  - **What to do**:
    1. Write `test_event_mappers.py`: one event of every engine class, from the transition table's scenarios, with its expected DTO written by hand (U014); `event_message` wraps the event, its `seq` and the view of the state after it (U018); a test fails if the engine gains an event class the mapper does not know.
    2. Run it and see it fail.
    3. Add both functions to `mappers.py` (L004).
  - **Interface/contract notes**: A006, A007.
  - **Implements**: F008, F013, C009, L004, E016
  - **Files affected**:
    - **W025**: `backend/protocol/src/backgammon_protocol/mappers.py` (modify)
    - **W028**: `backend/protocol/tests/test_event_mappers.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Y404
    - **Avoids**: Z203, Z304
  - **Dependencies**: P008
  - **Validation**: U014, U018; `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P010-DECISION-AND-ERROR-MAPPERS**: Decisions from engine states, and error codes from engine errors.
  - **Purpose**: `decision_message` and `error_code` (F014, F015, C009, spec Q008, Q009).
  - **What to do**:
    1. Write `test_decision_mappers.py`: every phase for the acting side, with M008's actions (U016); the Crawford game, a cube owned by the opponent and a cube at the maximum; the play's graph equals `play_graph_view` of the roll; a resignation offered after rolling, then rejected; `NoDecisionError` for the other side and a finished match; the probe knows every command class of the transition table (R007). Write `test_error_mappers.py` (U017).
    2. Run them and see them fail.
    3. Add both functions to `mappers.py` (L001).
  - **Interface/contract notes**: A009, A010.
  - **Implements**: F014, F015, C009, L001, M008, M009, E011 to E014
  - **Files affected**:
    - **W025**: `backend/protocol/src/backgammon_protocol/mappers.py` (modify)
    - **W029**: `backend/protocol/tests/test_decision_mappers.py` (create)
    - **W030**: `backend/protocol/tests/test_error_mappers.py` (create)
  - **Code quality**:
    - **Follows**: PY302, Z203, Y404
    - **Avoids**: Z304, Z108
  - **Dependencies**: P009
  - **Validation**: U016, U017; `uv run pytest backend/protocol`; `make typecheck-backend`.

- [x] **P011-PUBLIC-API**: The package's exports and doctests.
  - **Purpose**: `backgammon_protocol` re-exports every module's public names; every model is closed (F001, C001).
  - **What to do**:
    1. Extend `test_package.py`: the package exports exactly its modules' `__all__` (U001); every model of the package is frozen, hashable and refuses an extra field (U002, parametrised over every `WireModel` subclass found in the modules).
    2. Run it and see it fail.
    3. Re-export the names from `__init__.py` in a sorted `__all__`; check every docstring example runs (`--doctest-modules`).
  - **Implements**: F001, F002, C001, U001, U002
  - **Files affected**:
    - **W003**: `backend/protocol/src/backgammon_protocol/__init__.py` (modify)
    - **W005**: `backend/protocol/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: PY200, PY201, PY405, Y413
    - **Avoids**: Z101
  - **Dependencies**: P010
  - **Validation**: U001, U002; `uv run pytest backend/protocol`; `uv run lint-imports`; `(cd backend/protocol && uv run deptry src)`.

### Work Package: Schema, properties and fixtures

- [x] **P012-SCHEMA-EXPORT**: The deterministic JSON Schema export.
  - **Purpose**: `json_schemas` and `export_json_schema` (F017, C010, spec Q014).
  - **What to do**:
    1. Write `test_schema.py`: U019; I005 (the same text twice, and in two subprocesses with different `PYTHONHASHSEED`).
    2. Run it and see it fail.
    3. Write `schema.py` (L003) and export it from the package.
  - **Interface/contract notes**: A011, A012; `DEFAULT_REF_TEMPLATE: Final = "#/$defs/{model}"`.
  - **Implements**: F017, C010, L003, N004
  - **Files affected**:
    - **W031**: `backend/protocol/src/backgammon_protocol/schema.py` (create)
    - **W032**: `backend/protocol/tests/test_schema.py` (create)
    - **W003**: `backend/protocol/src/backgammon_protocol/__init__.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, Y406
    - **Avoids**: Z301
  - **Dependencies**: P011
  - **Validation**: U019, I005; `uv run pytest backend/protocol/tests/test_schema.py`.

- [x] **P013-PROPERTIES**: Round trips, the graph mapping and decisions, as properties.
  - **Purpose**: U020 to U023 (S004, S008).
  - **What to do**:
    1. Write `protocol_strategies.py` (L006) and `test_properties.py` with the four properties, with `event()` labels for the message types, decision kinds and phases reached.
    2. Run them; break the code by hand once per property (drop a field in a mapper, skip a probe, swap two actions) to see each fail, then restore it.
    3. Time them at the `ci` profile and scale the heavy ones to the profile if they cost more than a few seconds.
  - **Implements**: S004, S008, F013, F014, L006
  - **Files affected**:
    - **W033**: `backend/protocol/tests/protocol_strategies.py` (create)
    - **W034**: `backend/protocol/tests/test_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y411
    - **Avoids**: Z305, Z300
  - **Dependencies**: P012
  - **Validation**: U020 to U023; `uv run pytest backend/protocol/tests/test_properties.py --hypothesis-show-statistics`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/protocol/tests/test_properties.py --durations=10`.

- [x] **P014-PROTOCOL-FIXTURES**: The golden protocol fixtures.
  - **Purpose**: `contracts/fixtures/protocol-messages.json` and its tests (F019, C012, spec Q015).
  - **What to do**:
    1. Write `test_protocol_fixtures.py`: I001, I002, I003.
    2. Run it and see it fail (no generator, no file).
    3. Write `protocol_fixtures.py` (L005), generate the file with `PYTHONPATH=backend/engine/tests uv run python backend/protocol/tests/protocol_fixtures.py`, read it through by hand (states, events, graph, decisions), and mark it `linguist-generated` in `.gitattributes`.
  - **Implements**: F019, C012, L005, M011, T004
  - **Files affected**:
    - **W035**: `backend/protocol/tests/protocol_fixtures.py` (create)
    - **W036**: `backend/protocol/tests/test_protocol_fixtures.py` (create)
    - **W037**: `contracts/fixtures/protocol-messages.json` (generate)
    - **W038**: `.gitattributes` (modify)
  - **Code quality**:
    - **Follows**: Y406, Y407
    - **Avoids**: Z308, Z301
  - **Dependencies**: P013
  - **Validation**: I001 to I003; `uv run pytest backend/protocol/tests/test_protocol_fixtures.py`.

### Work Package: Documentation and validation

- [x] **P015-DOCS**: The protocol chapter, the indexes, the docs site and the contracts README.
  - **Purpose**: F020 (docs), F022 (docs wiring), F023, C015, spec Q021.
  - **What to do**:
    1. Write `.knowledge/02-protocol/index.md`, `01-overview.md`, `02-handshake-and-reconnect.md` and `03-message-reference.md` (one H1 each, no skipped level, Markdown links only inside the folder, Mermaid in fenced blocks).
    2. Add the chapter to `.knowledge/index.md`; mirror it in `docs/conf.py` and list it in `docs/index.md`; add the package's `src` to `autoapi_dirs`.
    3. Update `contracts/README.md` (the table row, a protocol fixtures section, the graph section's note that the protocol adopted the shape), the legal-move graph page's sentence, `AGENTS.md`'s structure, and the package `README.md`.
  - **Implements**: F020, F022, F023, C015, S009
  - **Files affected**:
    - **W039**: `.knowledge/02-protocol/index.md` (create)
    - **W040**: `.knowledge/02-protocol/01-overview.md` (create)
    - **W041**: `.knowledge/02-protocol/02-handshake-and-reconnect.md` (create)
    - **W042**: `.knowledge/02-protocol/03-message-reference.md` (create)
    - **W043**: `.knowledge/index.md` (modify)
    - **W044**: `docs/conf.py` (modify)
    - **W045**: `docs/index.md` (modify)
    - **W046**: `contracts/README.md` (modify)
    - **W047**: `.knowledge/01-game-domain/04-legal-move-graph.md` (modify)
    - **W048**: `AGENTS.md` (modify)
    - **W002**: `backend/protocol/README.md` (modify)
  - **Code quality**:
    - **Follows**: PY400, Y313
    - **Avoids**: Z403
  - **Dependencies**: P014
  - **Validation**: `make docs`.

- [x] **P016-FINAL-VALIDATION**: Everything, the CI timing and the records.
  - **Purpose**: S001 to S010; the plan's log and the spec's status.
  - **What to do**:
    1. Run `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files` on every created or changed file.
    2. Time `make test-backend` and `make test-properties` and compare with the baseline.
    3. Fill in the log below; set the spec's status to Implemented.
  - **Implements**: S001 to S010
  - **Files affected**:
    - **W049**: `.knowledge/artifacts/tickets/BG-19/spec.md` (modify)
    - **W050**: `.knowledge/artifacts/tickets/BG-19/plan.md` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P015
  - **Validation**: I006, I007.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/protocol/pyproject.toml`
  - **Action**: Create
  - **Purpose**: The workspace member: the engine and Pydantic
  - **Related specs**: F001, Q001
  - **Modified in steps**: P001
- [x] **W002**: `backend/protocol/README.md`
  - **Action**: Create
  - **Purpose**: What the package is and how to use it
  - **Related specs**: F001, F023
  - **Modified in steps**: P001, P015
- [x] **W003**: `backend/protocol/src/backgammon_protocol/__init__.py`
  - **Action**: Create
  - **Purpose**: The public API and `__version__`
  - **Related specs**: F001, C001
  - **Modified in steps**: P001, P011, P012
- [x] **W004**: `backend/protocol/src/backgammon_protocol/py.typed`
  - **Action**: Create
  - **Purpose**: The typing marker
  - **Related specs**: F001
  - **Modified in steps**: P001
- [x] **W005**: `backend/protocol/tests/test_package.py`
  - **Action**: Create
  - **Purpose**: Packaging, exports, closed models (U001, U002)
  - **Related specs**: F001, F002
  - **Modified in steps**: P001, P011
- [x] **W006**: `pyproject.toml`
  - **Action**: Modify
  - **Purpose**: ruff `src`, pytest `pythonpath`, coverage, import-linter, mypy and its Pydantic plugin
  - **Related specs**: F021, F022, Q019, Q020
  - **Modified in steps**: P001
- [x] **W007**: `Makefile`
  - **Action**: Modify
  - **Purpose**: `PY_PACKAGES` gains `backend/protocol`
  - **Related specs**: F022
  - **Modified in steps**: P001
- [x] **W008**: `uv.lock`
  - **Action**: Modify
  - **Purpose**: The new member and Pydantic
  - **Related specs**: D002
  - **Modified in steps**: P001
- [x] **W009**: `backend/protocol/src/backgammon_protocol/base.py`
  - **Action**: Create
  - **Purpose**: `WireModel`
  - **Related specs**: F002, C002
  - **Modified in steps**: P002
- [x] **W010**: `backend/protocol/src/backgammon_protocol/errors.py`
  - **Action**: Create
  - **Purpose**: The package's errors
  - **Related specs**: F018, C011
  - **Modified in steps**: P002
- [x] **W011**: `backend/protocol/tests/test_base.py`
  - **Action**: Create
  - **Purpose**: The base configuration
  - **Related specs**: F002
  - **Modified in steps**: P002
- [x] **W012**: `backend/protocol/tests/test_errors.py`
  - **Action**: Create
  - **Purpose**: The error hierarchy
  - **Related specs**: F018
  - **Modified in steps**: P002
- [x] **W013**: `backend/protocol/src/backgammon_protocol/vocabulary.py`
  - **Action**: Create
  - **Purpose**: Named closed sets, ids and counts
  - **Related specs**: F003, F004, M001, M002
  - **Modified in steps**: P003
- [x] **W014**: `backend/protocol/tests/test_vocabulary.py`
  - **Action**: Create
  - **Purpose**: U003, U004
  - **Related specs**: F003, F004
  - **Modified in steps**: P003
- [x] **W015**: `backend/protocol/src/backgammon_protocol/snapshot.py`
  - **Action**: Create
  - **Purpose**: The match view and the snapshot
  - **Related specs**: F007, M005
  - **Modified in steps**: P004
- [x] **W016**: `backend/protocol/src/backgammon_protocol/graph.py`
  - **Action**: Create
  - **Purpose**: The graph DTOs
  - **Related specs**: F009, M007
  - **Modified in steps**: P004
- [x] **W017**: `backend/protocol/tests/test_snapshot.py`
  - **Action**: Create
  - **Purpose**: Snapshot DTO tests
  - **Related specs**: F007
  - **Modified in steps**: P004
- [x] **W018**: `backend/protocol/tests/test_graph.py`
  - **Action**: Create
  - **Purpose**: Graph DTO tests
  - **Related specs**: F009
  - **Modified in steps**: P004
- [x] **W019**: `backend/protocol/src/backgammon_protocol/events.py`
  - **Action**: Create
  - **Purpose**: The event DTOs
  - **Related specs**: F008, M006
  - **Modified in steps**: P005
- [x] **W020**: `backend/protocol/tests/test_events.py`
  - **Action**: Create
  - **Purpose**: Event DTO tests
  - **Related specs**: F008
  - **Modified in steps**: P005
- [x] **W021**: `backend/protocol/src/backgammon_protocol/messages.py`
  - **Action**: Create
  - **Purpose**: Both unions, the version, parsing
  - **Related specs**: F005, F006, F010, F012, F016
  - **Modified in steps**: P006
- [x] **W022**: `backend/protocol/tests/test_messages.py`
  - **Action**: Create
  - **Purpose**: U005 to U011
  - **Related specs**: F005, F006, F010, F012
  - **Modified in steps**: P006
- [x] **W023**: `backend/protocol/src/backgammon_protocol/rest.py`
  - **Action**: Create
  - **Purpose**: The REST bodies
  - **Related specs**: F011, M010
  - **Modified in steps**: P007
- [x] **W024**: `backend/protocol/tests/test_rest.py`
  - **Action**: Create
  - **Purpose**: U012
  - **Related specs**: F011
  - **Modified in steps**: P007
- [x] **W025**: `backend/protocol/src/backgammon_protocol/mappers.py`
  - **Action**: Create
  - **Purpose**: Engine values to DTOs
  - **Related specs**: F013 to F015, C009, L001, L004
  - **Modified in steps**: P008, P009, P010
- [x] **W026**: `backend/protocol/tests/test_state_mappers.py`
  - **Action**: Create
  - **Purpose**: U013, U018 (snapshot)
  - **Related specs**: F013
  - **Modified in steps**: P008
- [x] **W027**: `backend/protocol/tests/test_graph_mappers.py`
  - **Action**: Create
  - **Purpose**: U015, I004
  - **Related specs**: F013, F020
  - **Modified in steps**: P008
- [x] **W028**: `backend/protocol/tests/test_event_mappers.py`
  - **Action**: Create
  - **Purpose**: U014, U018 (events)
  - **Related specs**: F008, F013
  - **Modified in steps**: P009
- [x] **W029**: `backend/protocol/tests/test_decision_mappers.py`
  - **Action**: Create
  - **Purpose**: U016
  - **Related specs**: F014
  - **Modified in steps**: P010
- [x] **W030**: `backend/protocol/tests/test_error_mappers.py`
  - **Action**: Create
  - **Purpose**: U017
  - **Related specs**: F015
  - **Modified in steps**: P010
- [x] **W031**: `backend/protocol/src/backgammon_protocol/schema.py`
  - **Action**: Create
  - **Purpose**: The JSON Schema export
  - **Related specs**: F017, L003
  - **Modified in steps**: P012
- [x] **W032**: `backend/protocol/tests/test_schema.py`
  - **Action**: Create
  - **Purpose**: U019, I005
  - **Related specs**: F017
  - **Modified in steps**: P012
- [x] **W033**: `backend/protocol/tests/protocol_strategies.py`
  - **Action**: Create
  - **Purpose**: The Hypothesis strategies
  - **Related specs**: L006, T003
  - **Modified in steps**: P013
- [x] **W034**: `backend/protocol/tests/test_properties.py`
  - **Action**: Create
  - **Purpose**: U020 to U023
  - **Related specs**: S004, S008
  - **Modified in steps**: P013
- [x] **W035**: `backend/protocol/tests/protocol_fixtures.py`
  - **Action**: Create
  - **Purpose**: The fixture generator
  - **Related specs**: F019, L005
  - **Modified in steps**: P014
- [x] **W036**: `backend/protocol/tests/test_protocol_fixtures.py`
  - **Action**: Create
  - **Purpose**: I001 to I003
  - **Related specs**: F019
  - **Modified in steps**: P014
- [x] **W037**: `contracts/fixtures/protocol-messages.json`
  - **Action**: Generate
  - **Purpose**: The golden protocol fixtures
  - **Related specs**: F019, M011, T004
  - **Modified in steps**: P014
- [x] **W038**: `.gitattributes`
  - **Action**: Modify
  - **Purpose**: The new file is `linguist-generated`
  - **Related specs**: Q015
  - **Modified in steps**: P014
- [x] **W039**: `.knowledge/02-protocol/index.md`
  - **Action**: Create
  - **Purpose**: The chapter index
  - **Related specs**: F023
  - **Modified in steps**: P015
- [x] **W040**: `.knowledge/02-protocol/01-overview.md`
  - **Action**: Create
  - **Purpose**: The overview page
  - **Related specs**: F023
  - **Modified in steps**: P015
- [x] **W041**: `.knowledge/02-protocol/02-handshake-and-reconnect.md`
  - **Action**: Create
  - **Purpose**: The handshake and reconnect page
  - **Related specs**: F023
  - **Modified in steps**: P015
- [x] **W042**: `.knowledge/02-protocol/03-message-reference.md`
  - **Action**: Create
  - **Purpose**: The message reference
  - **Related specs**: F023
  - **Modified in steps**: P015
- [x] **W043**: `.knowledge/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter entry
  - **Related specs**: F022, F023
  - **Modified in steps**: P015
- [x] **W044**: `docs/conf.py`
  - **Action**: Modify
  - **Purpose**: Mirror the chapter; document the package's API
  - **Related specs**: F022
  - **Modified in steps**: P015
- [x] **W045**: `docs/index.md`
  - **Action**: Modify
  - **Purpose**: The chapter's toctree
  - **Related specs**: F022
  - **Modified in steps**: P015
- [x] **W046**: `contracts/README.md`
  - **Action**: Modify
  - **Purpose**: The protocol fixtures; the graph shape adopted
  - **Related specs**: F019, F020
  - **Modified in steps**: P015
- [x] **W047**: `.knowledge/01-game-domain/04-legal-move-graph.md`
  - **Action**: Modify
  - **Purpose**: The wire format of the graph is now the protocol's
  - **Related specs**: F020
  - **Modified in steps**: P015
- [x] **W048**: `AGENTS.md`
  - **Action**: Modify
  - **Purpose**: The project structure gains `backend/protocol`
  - **Related specs**: F022
  - **Modified in steps**: P015
- [x] **W049**: `.knowledge/artifacts/tickets/BG-19/spec.md`
  - **Action**: Create
  - **Purpose**: The spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P016
- [x] **W050**: `.knowledge/artifacts/tickets/BG-19/plan.md`
  - **Action**: Create
  - **Purpose**: This plan and its log
  - **Related specs**: all
  - **Modified in steps**: before P001, every step
- [x] **W051**: `backend/protocol/tests/protocol_frames.py`
  - **Action**: Create (added during P006)
  - **Purpose**: The frames written by hand, shared by the message, DTO and mapper tests
  - **Related specs**: C013, T001
  - **Modified in steps**: P006, P008, P009

## 5. Integration Points (G###)

- **G001-APPLICATION**: BG-21 and BG-22 choose turn ids and the acting side; `api/` calls the mappers with engine values; BG-21 adds the contract that keeps `application/` from importing the protocol.
  - **Connects**: `mappers.py`, `backgammon_server.api`, `backgammon_server.application`
  - **Contract**: A003 to A010, Q005, Q008, Q019
  - **Implemented in**: P008 to P010
- **G002-REST**: BG-23's routes take and return the REST bodies.
  - **Connects**: `rest.py`, `snapshot.py`, FastAPI routers
  - **Contract**: M010, R002
  - **Implemented in**: P007
- **G003-SOCKET**: BG-24 parses frames, answers with `ack` and `error`, replays events or sends a snapshot.
  - **Connects**: `messages.py`, the WebSocket handler
  - **Contract**: A001, A002, M003, M004, M009, Q003, Q018
  - **Implemented in**: P006
- **G004-CODEGEN**: BG-25 merges `json_schemas(ref_template="#/components/schemas/{model}")` into `contracts/openapi.json`, and validates the protocol fixtures with the generated Zod schemas.
  - **Connects**: `schema.py`, `contracts/fixtures/protocol-messages.json`, `export-contracts`
  - **Contract**: A011, A012, M011
  - **Implemented in**: P012, P014
- **G005-FRONTEND**: BG-26 keeps the latest `state`; BG-27 walks `PlayGraphView` and draws nodes by applying edges; BG-28 animates events.
  - **Connects**: the generated client, `WsClient`, `GameSession`, `MoveGraph`, `AnimationQueue`
  - **Contract**: M005 to M008, Q006, Q007
  - **Implemented in**: P004 to P006
- **G006-DOCS-MIRROR**: the new chapter in the docs site; the package's API reference.
  - **Connects**: `.knowledge/02-protocol/`, `docs/conf.py`
  - **Contract**: one H1, no skipped level, links only inside the folder, Mermaid in fenced blocks
  - **Implemented in**: P015

## 6. Testing Checkpoints (K###)

- [x] **K001-VOCABULARY**: The package, the base, the errors and the vocabulary pass.
  - **After step**: P003
  - **Run**: `make lint-backend`; `make typecheck-backend`; `uv run pytest backend/protocol`
  - **Validates**: U001 (first half), U003, U004, F001 to F004
- [x] **K002-WIRE-MODELS**: Every DTO, message and REST body passes.
  - **After step**: P007
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U005 to U012, F005 to F012, F016
- [x] **K003-MAPPERS-AND-API**: The mappers and the public API pass; the import contracts hold.
  - **After step**: P011
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001, U002, U013 to U018, I004, F013 to F015, N001
- [x] **K004-SCHEMA-PROPERTIES-FIXTURES**: The schema, the properties and the fixtures pass; the new tests' CI cost is measured.
  - **After step**: P014
  - **Run**: `make test-backend`; `make test-properties`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/protocol --durations=15`
  - **Validates**: U019 to U023, I001 to I003, I005, N004, N007
- [x] **K005-EVERYTHING**: The full check, the docs, the hooks and the CI timing.
  - **After step**: P016
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`; `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: I006, I007, S001 to S010

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-19 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-AND-PLAN**: The ticket's spec and plan (squashed into a single BG-19 commit after review).
  - **After step**: before P001
  - **Includes files**: W049, W050
  - **Message template**: `docs: add the BG-19 spec and plan (BG-19)`
- [ ] **X002-WIRE-MODELS**: The package, its wiring and every wire model (squashed into a single BG-19 commit after review).
  - **After step**: P007
  - **Includes files**: W001 to W024
  - **Message template**: `feat(protocol): add the wire protocol models (BG-19)`
- [ ] **X003-MAPPERS**: The mappers and the public API (squashed into a single BG-19 commit after review).
  - **After step**: P011
  - **Includes files**: W003, W005, W025 to W030
  - **Message template**: `feat(protocol): map engine values to wire DTOs (BG-19)`
- [ ] **X004-SCHEMA-AND-FIXTURES**: The schema export, the properties and the golden fixtures (squashed into a single BG-19 commit after review).
  - **After step**: P014
  - **Includes files**: W003, W031 to W038
  - **Message template**: `feat(protocol): export the JSON Schema and the golden fixtures (BG-19)`
- [ ] **X005-DOCS**: The protocol chapter and the docs wiring (squashed into a single BG-19 commit after review).
  - **After step**: P015
  - **Includes files**: W002, W039 to W048
  - **Message template**: `docs: document the wire protocol (BG-19)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F023, through U001 to U023 and I001 to I007.
- **Non-functional validation:** N001 (`lint-imports`, `deptry`), N002 (`make typecheck-backend`), N003 (strictness tests; docs), N004 (I003, I005), N005 (ruff's docstring rules, doctests), N006 (the coverage report), N007 (timings), N008 (spec measurements; property sizes).
- **Edge cases:** E001 to E019, as listed per step.
- **Manual testing:** none required by the ticket; the fixture file is read through by hand (P014).
- **Acceptance criteria:** S001 to S010, mapped to the ticket's acceptance criteria and Definition of Done (the pull request and `ci-ok` follow the user's commit).

## 9. Rollback Plan

- **Safe stop points:** K001 to K004 each leave a green tree; once committed, the single BG-19 commit.
- **Revert procedure:** the change is additive. Reverting means deleting `backend/protocol/`, `.knowledge/02-protocol/` and `contracts/fixtures/protocol-messages.json`, restoring the shared files, `contracts/README.md`, the legal-move graph page and `.gitattributes` from git, and running `uv lock`.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **M002 (`PositionId`).** The game view's Position ID became a named type of the vocabulary (`PositionId`, `^[A-Za-z0-9+/]{13}[AQgw]$`), like the other ids; the spec's F003 and M002 now list it.
- **C009 (tables).** The enum tables and `ACTIONS` are public rather than private: `api/` needs a side's wire name (for `presence` and seats), and the tests check them against every engine member. The spec's C009 says so.
- **C013 (frames).** The hand-written frames of T001 are shared by five test modules, so they live in a helper module of their own, `protocol_frames.py` (W051), with the package prefix.
- **L003 (export).** The canonical text escapes any character outside ASCII (the default of `json.dumps`), instead of keeping it; the text is as deterministic either way, and the spec now says so.
- **U002.** Checked in two parts: every exported model has the base's strict, frozen, closed configuration (parametrised over 49 models), and `test_base.py` shows the behaviour on a model built on the base. The spec's U002 now says so.
- **I005.** The cross-process test runs the export in two fresh interpreters, with hash seeds 0 and 4242.
- No other gap: every F###, S###, E###, U### and I### item is implemented and tested.

## Lessons Learned

- **A schema pattern is a promise the parser must keep.** Pydantic's UUID parser accepts five spellings (upper case, no hyphens, braces, `urn:uuid:`), so a `pattern` in the JSON Schema alone would have let Python accept what the generated Zod schema refuses; a before-validator on the text keeps both sides equal.
- **Strict models refuse Python-mode tuples and UUIDs.** Wire data must go through JSON-mode validation; a dictionary decoded from JSON fails on every tuple field in Python mode. Worth knowing for FastAPI's request bodies (BG-23).
- **`type` is a busy name.** Thirty-two discriminator attributes named `type` made Sphinx's cross-references to the builtin `type` (in annotations such as `type[Command]`) ambiguous; the API reference now leaves the protocol's discriminators out.
- **Names that match the engine's bite in helpers.** The wire's `Side` and the engine's `Side` met in the strategies module and broke it at once (R006); importing the engine as a module in the mappers avoided it there.
- **Hypothesis does not repeat a test case.** `presence`, with four possible values, showed up in 0.18% of the server round trips; that is the four values, not a biased strategy.
- **A walk must not enumerate a double's plays.** Checking every play id of a roll with the decider (hundreds for some doubles) would make each step cost a second; the walk checks one representative command per type and draws the play id of the one it picks.

## Key Decisions and Deviations From Plan

- **Before P001.** The package directory and its `pyproject.toml` were created before the spec, to run `uv add --package backgammon-protocol "pydantic>=2.14"` and check Pydantic's behaviour with scratch scripts; the spec's decisions rest on those checks.
- **P001.** deptry reported the two dependencies as unused until modules imported them: Pydantic from P002, the engine from P008 (the mappers). Every other gate of K001 passed at P003.
- **P006.** `_WithCommandId`, a private, lenient model (`extra="ignore"`), reads the command id of a frame that fails validation; it uses Pydantic's own JSON parser, so a deeply nested frame (100,000 levels) is refused cleanly instead of raising `RecursionError`.
- **P010.** `decision_message` narrows the game and its dice with a structural `match` on the state rather than `assert`s, which ruff forbids in package code (S101) and which would leave an unreachable branch.
- **P013.** The two dear properties run a share of the active profile, with no deadline: graphs a quarter (at least 25), walks a twentieth (at least 10). Six planted bugs, each restored byte for byte (checked with SHA-256), were each caught: a dropped `hit`, a missing double probe and reversed actions by the properties; an event's `seq` off by one, duplicate actions allowed and upper-case command ids allowed by the unit tests.
- **P014.** The fixture file was read through by hand: the boards after each play, the cube after the take, the dice kept through a rejected resignation, the gammon at a cube of 2 scoring 4, the Crawford game's centred cube, the drop recorded before the `game_won` that scores it, the dance passing the turn, the forfeit's winner. Two descriptions were reworded after the review (the drop's score, a score written "5-0").
- **P015.** `docs/conf.py` gained an `autoapi-skip-member` hook (`_skip_discriminators`, connected in `setup()`), which leaves the protocol's `type` attributes out of the API reference; see the lessons above.
- **W051.** `backend/protocol/tests/protocol_frames.py` (create): the frames written by hand, shared by the message, DTO and mapper tests.
- **Shared-file edits** (all additive, for the rebase over BG-20):
  - root `pyproject.toml`: `"backend/protocol/src"` appended to ruff's `src`; `plugins = ["pydantic.mypy"]` and `mypy_path = ["backend/engine/tests"]` added to `[tool.mypy]`, and a new `[tool.pydantic-mypy]` block (`init_forbid_extra`, `init_typed`, `warn_required_dynamic_aliases`); `"backend/protocol/tests"` appended to pytest's `pythonpath`; `"backgammon_protocol"` appended to coverage's `source_pkgs` and import-linter's `root_packages`; two contracts appended after the existing ones;
  - `Makefile`: `backend/protocol` appended to `PY_PACKAGES`;
  - `docs/conf.py`: the chapter appended to `MIRRORED_SECTIONS`; `autoapi_dirs` split over lines to take the protocol's `src` (one line would pass 88 columns); `from sphinx.application import Sphinx` and the hook block appended at the end;
  - `docs/index.md`: a "Wire protocol" toctree after the "Architecture" one;
  - `.knowledge/index.md`: the `02-protocol` entry, before `artifacts`;
  - `AGENTS.md`: the structure's `backend/` tree gains `protocol/` (the engine's line now ends with `├──` and no longer lists the protocol among the packages to come);
  - `.gitattributes`: `contracts/fixtures/protocol-messages.json` is `linguist-generated`;
  - `uv.lock`: the new member and Pydantic's packages (re-lock after the rebase);
  - also changed: `contracts/README.md` and `.knowledge/01-game-domain/04-legal-move-graph.md`.
- **Cleanup.** The scratch scripts (Pydantic probes, graph-size measurement, mutation harness) and the timing logs live in the session's scratch folder, outside the repository.

## Validation Results

The machine was shared with two other agents' builds throughout (load averages from 20 to 160), so the timings below are slower than the code's own cost, and noisier.

- **Baseline (before any change):** `make test-backend` passed, 1,493 tests in 14.6 s of pytest (19.4 s for the target), 100% engine branch coverage (1,600 statements, 444 branches); `make test-properties` passed in 95.8 s of pytest (97.0 s for the target).
- **K001 (the vocabulary):** `make typecheck-backend` passes; `make lint-backend` passes but for deptry, which reports the engine dependency as unused until the mappers import it (P008); 56 protocol tests pass.
- **K002 (the wire models):** ruff, the format check and mypy pass on the protocol; 229 protocol tests pass. In one `make test-backend` run under a load average of 79, an engine property (`test_conservation_every_play_keeps_every_checker`) passed Hypothesis's 200 ms deadline (293 ms) once; it passes alone (4 s) and in every later run. The engine is untouched by this ticket.
- **K003 (the mappers and the API):** `make lint-backend` passes (four import contracts kept, deptry clean for both packages), `make typecheck-backend` passes; 399 protocol tests pass; the protocol is at 100% line and branch coverage from its own tests.
- **K004 (the schema, the properties, the fixtures):** 468 protocol tests pass (461 tests and 7 doctests): `test_messages.py` 77, `test_event_mappers.py` 55, `test_package.py` 54, `test_protocol_fixtures.py` 53, `test_vocabulary.py` 49, `test_snapshot.py` 32, `test_events.py` 23, `test_rest.py` 18, `test_graph_mappers.py` 18, `test_decision_mappers.py` 16, `test_state_mappers.py` 15, `test_graph.py` 13, `test_schema.py` 11, `test_error_mappers.py` 10, `test_base.py` 9, `test_errors.py` 4, `test_properties.py` 4. At the `ci` profile the four properties take 11.9 s in all: the server round trip 4.8 s (2,000 examples), the walks 3.9 s (100 walks), the graphs 2.0 s (500 positions and rolls), the client round trip 0.9 s (2,000). Over their runs, the walks reached every decision kind and every phase, and the server round trip every message type. The schema export holds 71 definitions (49 models, the unions and the named types), 49 KB of canonical text, identical in validation and serialisation modes.
- **K005 (everything):** `make check` passes, exit 0 in 284 s: backend lint (four contracts kept, deptry clean), types, 1,961 backend tests (1,493 before, 468 new) in 29.4 s of pytest, 100% coverage of both packages (2,219 statements, 498 branches; the engine's 1,600 and 444 at 100% branch, the protocol's 619 and 54); the frontend's lint, types and tests with their coverage gates; 170 context files valid. `make docs` succeeds with warnings as errors: the "Wire protocol" chapter's three pages, two Mermaid diagrams and the API reference of the protocol's 11 modules. `uv run lint-imports`: 4 contracts kept. `uv run pre-commit run --files` on the 51 created or changed files: every hook that applies passes. `make test-properties` passes: 1,961 tests in 190.4 s of pytest (191.1 s for the target), under a load average of 40 to 60.
- **CI timing (N007):** the engine's tests did not change, so the added cost is the protocol suite's own, measured alone at a load average of 12: 4.3 s at the local profile with coverage (what `make test-backend` adds) and 12.1 s at the `ci` profile without coverage (what `make test-properties` adds). The whole targets, on the busy machine: `make test-backend` took 23.1 s of pytest (24.6 s for the target) at a load of 11, against 14.6 s (19.4 s) before the change; `make test-properties` 190.4 s under a load of 40 to 60, against 95.8 s. Beyond the protocol suite's own cost, the differences are the machine's load.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
