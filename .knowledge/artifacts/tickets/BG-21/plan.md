# Implementation Plan: Server application layer with in-memory repositories

**File:** `.knowledge/artifacts/tickets/BG-21/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-21/spec.md`
**Task ID:** BG-21
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-21-server-application-core` for the
owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-21 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 26 / 26

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-21-server-application-core`, created from `main` at `d5c89f1` ("test:
  merge the shared Hypothesis profiles for every backend package (#28)").
- `uv sync` and `npm ci --prefix frontend` (`make check` runs the frontend checks too).
- No new package: the engine is the only runtime dependency, and the tests need nothing
  beyond the locked pytest and Hypothesis (spec D002, Q018).
- BG-19 (`backend/protocol`) and BG-20 (`backend/ai`) run in parallel and edit the same
  root files; every shared edit here is small and additive (spec D003).

**Open questions (from spec Q###)**
- All decided in the spec. Q005 (the turn id is the version), Q008 (roles), Q011 (the
  first game starts with `StartNextGame`) and Q018 (no async plugin) deserve the owner's
  confirmation.

**Risks (from spec R###)**
- **R001-IN-MEMORY-VERSUS-POSTGRESQL**: the contract suite states only the port's promises
  (P010).
- **R002-PARALLEL-SHARED-FILES**: additive edits, listed in P003, P004 and P025.
- **R004-EVENT-AND-STATE-SERIALISATION**: round-trips of every event type (P010).
- **R006-NAME-CLASH**: documented in `ids.py` (P005).

## 1. Implementation Strategy

- **Inside out, test first (Y415).** The package skeleton and its import contracts; the
  value objects, errors and access rules; the ports with the in-memory store and its
  contract suite; the production sources and the event bus; the use cases, each against
  in-memory adapters and small fakes; the composition root; the scripted matches and the
  property test; the documents.
- **Constraints.** ADR-002 (layers, ports owned by the application, the composition
  root), ADR-004 (one command, one unit of work; dice as events; snapshots), ADR-005
  (`cmd_id`, `turn_id`, `STALE_TURN`, publish after commit).
- **No commits.** Everything stays uncommitted for the owner's review; the commit points
  below are squashed into a single BG-21 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-21/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-21; BG-22 to BG-24 for the consumers)
- Blueprint: Major Components 3 and 4; Technical Decisions 2, 4 and 9; Data
  Architecture > Data Flow
- ADRs: `ADR-002-layering-and-package-boundaries.md`,
  `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`
- Similar code: `backend/engine/` (package layout, `pyproject.toml`, `tests/test_package.py`,
  `tests/test_match_machine.py` for profile-scaled examples)

## 2. Requirements Traceability

- **F001-PACKAGE**, **F025-DOCS** (package parts): P003, P021, P025
- **F024-IMPORT-CONTRACTS**: P004
- **F002-IDS**, **F003-IDENTITY**: P005
- **M013** (errors): P006
- **F007-TURN-ACTIONS**, M005 to M012: P007
- **F012-SIDES**, access rules: P008
- **F016** to **F020** (ports, unit of work, repositories, in-memory adapters): P009, P010
- **F015** (loading with a lagging snapshot): P011
- **F021-PRODUCTION-SOURCES**, **F022-SEEDED-DICE**: P012, P013
- **F004-CREATE-GUEST**, **F005-RESOLVE-PRINCIPAL**: P015
- **F006-START-MATCH**: P016
- **F008-HANDLE-TURN-COMMAND**, **F009-ENGINE-REFUSALS**, **F013-DICE**: P017
- **F010-IDEMPOTENCY**, **F011-TURN-IDS**, **F014-CONFLICTS**: P018
- **F019-PUBLISHER** (order and atomicity): P019
- **F015-GET-MATCH-SNAPSHOT**: P020
- **F023-COMPOSITION-ROOT**: P022
- **N001** to **N009**: P004 (layering), every step (types, immutability, docstrings),
  P024 (CI time), P026 (coverage and the full check)
- **E001** to **E015**: the U-tests named in each step
- **Deferred** (spec Out of Scope): the `MatchSession` actor and `decision_required`
  (BG-22); FastAPI, cookies and error codes (BG-23, BG-24); reconnect replay (BG-24);
  forfeits (M4); PostgreSQL and other read models (M3, M4)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415). Async scenarios run through `run_async`
  (spec Q018); tests use the in-memory store and hand-written fakes, never mocks (Z303).
- The contract suite (I001) is parametrised over store backends, so it can be reused
  unchanged by M3.
- Integration: two scripted matches through the wired use cases (I002, I003) and one
  Hypothesis property over turn-command sequences (I004), sized from the profile.
- Checkpoints: K001 after the store, K002 after the use cases, K003 after the composition
  root and the integration tests, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install the workspace
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c ft/BG-21-server-application-core`;
    `git log --oneline -2`; `uv sync`; `npm ci --prefix frontend`
  - **Implements**: D002
  - **Files affected**: none
  - **Code quality**: **Follows**: AGENTS.md (public registries only)
  - **Dependencies**: none
  - **Validation**: the top commit is `d5c89f1`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Package skeleton

- [x] **P003-PACKAGE-SKELETON**: the `backgammon_server` package and its place in the
  workspace
  - **Purpose**: an installable, typed, documented package that the tools check
  - **What to do**:
    - write `tests/test_package.py` (version, `py.typed`, the engine as the only runtime
      dependency) and see it fail;
    - add `pyproject.toml` (mirroring the engine's, with
      `[tool.uv.sources] backgammon-engine = { workspace = true }`), `README.md`,
      `__init__.py`, `py.typed`, empty documented `application/` and `infrastructure/`
      packages;
    - shared edits (additive): `PY_PACKAGES` in the `Makefile`; `source_pkgs`,
      `root_packages`, ruff `src` and pytest `pythonpath` in the root `pyproject.toml`;
      `autoapi_dirs` in `docs/conf.py`; `uv sync` updates `uv.lock`
  - **Implements**: F001, C001
  - **Files affected**: **W003** to **W007**, **W020**, **W031**, **W049** to **W051**,
    **W054**
  - **Code quality**: **Follows**: PY201, PY402; **Avoids**: Z113
  - **Dependencies**: P002
  - **Validation**: U018 (packaging part);
    `uv run pytest backend/server -q`; `cd backend/server && uv run deptry src`

- [x] **P004-IMPORT-CONTRACTS**: enforce the layers with import-linter
  - **Purpose**: ADR-002's boundaries fail CI instead of relying on review
  - **Interface/contract notes**: the four contracts of spec Q020, after the existing
    ones
  - **Implements**: F024, S008, N001
  - **Files affected**: **W049**
  - **Code quality**: **Follows**: Y102, Y104; **Avoids**: Z100, Z101
  - **Dependencies**: P003
  - **Validation**: `uv run lint-imports` lists and keeps the new contracts

### Work Package: Application values, errors and ports

- [x] **P005-IDS-AND-IDENTITY**: ids, users, sessions and principals
  - **Purpose**: the vocabulary every use case shares
  - **Interface/contract notes**: F002; M001 to M004 with A001 to A003 and V001
  - **Implements**: F002, F003, C002, C003
  - **Files affected**: **W008**, **W009**, **W032**
  - **Code quality**: **Follows**: PY105, PY107, PY301; **Avoids**: PZ115, Z108
  - **Dependencies**: P003
  - **Validation**: U001 (identity part);
    `uv run pytest backend/server/tests/test_identity.py`

- [x] **P006-ERRORS**: the application error hierarchy
  - **Purpose**: errors the delivery layer can map coarsely or precisely
  - **Interface/contract notes**: M013; `StaleTurnError(current, received)`
  - **Implements**: C007, M013
  - **Files affected**: **W010**, **W033**
  - **Code quality**: **Follows**: PY501, PY507, PY508, PY513
  - **Dependencies**: P005
  - **Validation**: U002; `uv run pytest backend/server/tests/test_errors.py`

- [x] **P007-MATCH-VALUES-AND-ACTIONS**: seats, players, records, events, snapshots, turn
  actions, commands and outcomes
  - **Purpose**: the values the ports and use cases exchange
  - **Interface/contract notes**: M005 to M012, A004, A005, A007, V002; the `turn_id`
    properties (Q005)
  - **Implements**: F007, C004, C005
  - **Files affected**: **W011**, **W012**, **W034**, **W035**
  - **Code quality**: **Follows**: PY301, PY110, Y222; **Avoids**: Z108, PZ115
  - **Dependencies**: P005
  - **Validation**: U001 (match part), U003 (`acting_side`);
    `uv run pytest backend/server/tests/test_matches.py backend/server/tests/test_actions.py`

- [x] **P008-ACCESS-RULES**: seat and role checks
  - **Purpose**: one place for who may do what (L003)
  - **Interface/contract notes**: A008 to A012
  - **Implements**: F012, C006
  - **Files affected**: **W013**, **W036**
  - **Code quality**: **Follows**: Y100, PY302; **Avoids**: Z203
  - **Dependencies**: P006, P007
  - **Validation**: U003; `uv run pytest backend/server/tests/test_access.py`

- [x] **P009-PORTS**: the application's `Protocol`s
  - **Purpose**: what the application needs, owned by the application (Y104)
  - **Interface/contract notes**: A013 to A020; `type UnitOfWorkFactory`
  - **Implements**: S002, C008, N004
  - **Files affected**: **W014**
  - **Code quality**: **Follows**: PY102, PY117, Y101, Y233; **Avoids**: PZ113
  - **Dependencies**: P007
  - **Validation**: mypy on the package; the adapters of P010 and P012 satisfy them

### Work Package: In-memory store and contract suite

- [x] **P010-CONTRACT-SUITE-AND-IN-MEMORY-STORE**: the store's promises, then the store
  - **Purpose**: in-memory adapters with real transactions, proven by a suite PostgreSQL
    will reuse
  - **What to do**: write `server_stores.py` (the `StoreBackend` protocol, the in-memory
    backend, the round-trip values of T004) and `test_repository_contract.py`; see them
    fail; implement `infrastructure/memory.py` (L001)
  - **Implements**: S007, F016 to F018, F020, C015, E012, E015
  - **Files affected**: **W021**, **W029**, **W030**, **W037**
  - **Code quality**: **Follows**: Y233, PY503, Z303 (honest fakes); **Avoids**: PZ203,
    PZ206
  - **Dependencies**: P009
  - **Validation**: I001;
    `uv run pytest backend/server/tests/test_repository_contract.py`

- [x] **P011-LOAD-MATCH**: load a match from its snapshot and the newer events
  - **Purpose**: one loading path for every use case (L002)
  - **Interface/contract notes**: A006, `LoadedMatch`
  - **Implements**: F015 (loading), E011
  - **Files affected**: **W011**, **W034**
  - **Code quality**: **Follows**: Y228
  - **Dependencies**: P010
  - **Validation**: U014 (lagging snapshot); `uv run pytest backend/server/tests/test_matches.py`

### Work Package: Production sources and event bus

- [x] **P012-DICE-CLOCK-IDS**: the production and seeded sources
  - **Purpose**: unpredictable dice, a UTC clock and random ids for production; seeded
    dice for reproducible runs
  - **Implements**: F021, F022, C016, C017
  - **Files affected**: **W022**, **W023**, **W024**, **W038**
  - **Code quality**: **Follows**: PY108; **Avoids**: PZ201
  - **Dependencies**: P009
  - **Validation**: U015; `uv run pytest backend/server/tests/test_sources.py`

- [x] **P013-EVENT-BUS**: the in-process fan-out
  - **Purpose**: the production publisher and the hook BG-24 listens on
  - **Implements**: F019, F021, C018
  - **Files affected**: **W025**, **W039**
  - **Code quality**: **Follows**: Y221, PY102
  - **Dependencies**: P009
  - **Validation**: U016; `uv run pytest backend/server/tests/test_event_bus.py`

### Work Package: Use cases

- [x] **P014-TEST-FAKES-AND-HARNESS**: the fakes and the wired harness of the use-case
  tests
  - **Purpose**: readable tests without mocks
  - **What to do**: `server_fakes.py` (T003) and `server_builders.py` (T001, T002,
    `run_async`, a harness wiring the use cases with the in-memory database and the
    fakes, a match driver)
  - **Implements**: C020
  - **Files affected**: **W027**, **W028**
  - **Code quality**: **Follows**: Y412, Y403; **Avoids**: Z303, Z308
  - **Dependencies**: P010, P012, P013
  - **Validation**: used by P015 onwards

- [x] **P015-CREATE-GUEST-AND-RESOLVE-PRINCIPAL**: guests and their sessions
  - **Purpose**: a principal behind every request (BG-23)
  - **Interface/contract notes**: A021, A022; `DEFAULT_SESSION_LIFETIME` of 30 days
  - **Implements**: F004, F005, C009, C010, E010
  - **Files affected**: **W015**, **W016**, **W040**, **W041**
  - **Code quality**: **Follows**: Y100, Y103
  - **Dependencies**: P014
  - **Validation**: U004, U005;
    `uv run pytest backend/server/tests/test_create_guest.py backend/server/tests/test_resolve_principal.py`

- [x] **P016-START-MATCH**: create a match against a bot or in hot-seat
  - **Purpose**: the first command of every match (L004)
  - **Interface/contract notes**: A023, M014
  - **Implements**: F006, C011, E009
  - **Files affected**: **W017**, **W042**
  - **Code quality**: **Follows**: Y100, Y103, Y235
  - **Dependencies**: P015
  - **Validation**: U006; `uv run pytest backend/server/tests/test_start_match.py`

- [x] **P017-HANDLE-TURN-COMMAND**: the turn command as one unit of work
  - **Purpose**: every turn action through the engine, with dice from the source (L005
    to L007)
  - **Interface/contract notes**: A024
  - **Implements**: F008, F009, F012, F013, C012, E004, E005, E007, E008, E014
  - **Files affected**: **W018**, **W043**
  - **Code quality**: **Follows**: Y222, Y235, PY111; **Avoids**: PZ113
  - **Dependencies**: P016
  - **Validation**: U007, U010, U011;
    `uv run pytest backend/server/tests/test_handle_turn_command.py`

- [x] **P018-IDEMPOTENCY-STALENESS-CONFLICTS**: duplicates, stale turns and the conflict
  rerun
  - **Purpose**: retries and late clicks are harmless (ADR-005)
  - **Implements**: F010, F011, F014, E001 to E003, E012
  - **Files affected**: **W018**, **W027**, **W044**
  - **Code quality**: **Follows**: Y222; **Avoids**: PY509
  - **Dependencies**: P017
  - **Validation**: U008, U009, U013;
    `uv run pytest backend/server/tests/test_turn_safety.py`

- [x] **P019-ORDER-AND-ATOMICITY**: dice, commit, then publication
  - **Purpose**: prove S004 with a journal and a recording publisher
  - **Implements**: S004, F019, E013
  - **Files affected**: **W027**, **W044**
  - **Code quality**: **Follows**: Y406
  - **Dependencies**: P018
  - **Validation**: U012; `uv run pytest backend/server/tests/test_turn_safety.py`

- [x] **P020-GET-MATCH-SNAPSHOT**: read a match
  - **Purpose**: the snapshot BG-23 serves and BG-24 sends on reconnect
  - **Interface/contract notes**: A025
  - **Implements**: F015, C013, E006, E011
  - **Files affected**: **W019**, **W045**
  - **Code quality**: **Follows**: Y100, Y228
  - **Dependencies**: P017
  - **Validation**: U014; `uv run pytest backend/server/tests/test_get_match_snapshot.py`

- [x] **P021-APPLICATION-API**: the application package's public names
  - **Purpose**: one import surface for the delivery layer and BG-22
  - **Implements**: C014
  - **Files affected**: **W007**, **W031**
  - **Code quality**: **Follows**: PY200, PY201
  - **Dependencies**: P020
  - **Validation**: U018; `uv run pytest backend/server/tests/test_package.py`

### Work Package: Composition root and integration

- [x] **P022-COMPOSITION-ROOT**: `main.py`, wired by hand
  - **Purpose**: the only module that knows every layer
  - **Interface/contract notes**: A027, `Application`, `RANDOM_BOT_ID`, `built_in_bots`
  - **Implements**: F023, S008, C019
  - **Files affected**: **W026**, **W046**
  - **Code quality**: **Follows**: Y103, Y232 (by hand); **Avoids**: Z100
  - **Dependencies**: P021
  - **Validation**: U017; `uv run pytest backend/server/tests/test_composition_root.py`;
    `uv run lint-imports`

- [x] **P023-SCRIPTED-MATCHES**: complete matches through the use cases
  - **Purpose**: the ticket's integration test
  - **Implements**: S001, S003, S004, S006
  - **Files affected**: **W028**, **W047**
  - **Code quality**: **Follows**: Y406, Y407
  - **Dependencies**: P022
  - **Validation**: I002, I003;
    `uv run pytest backend/server/tests/test_scripted_matches.py`

- [x] **P024-TURN-COMMAND-PROPERTY**: random command sequences keep the store consistent
  - **Purpose**: idempotency, staleness and atomicity under arbitrary interleavings
  - **Implements**: S005, N008
  - **Files affected**: **W048**
  - **Code quality**: **Follows**: Y414; **Avoids**: Z305
  - **Dependencies**: P023
  - **Validation**: I004; timed with the `dev` and `ci` profiles

### Work Package: Documentation and validation

- [x] **P025-ARCHITECTURE-AND-README**: the documents
  - **Purpose**: the DoD's architecture section, and the package's place in the repository
  - **What to do**: a server section in `architecture.md` (use cases, ports, the unit of
    work, turn ids, idempotency, principals, adapters, the composition root, with a
    Mermaid diagram); the package README; one line in `AGENTS.md`'s structure
  - **Implements**: F025, S009, N009
  - **Files affected**: **W004**, **W052**, **W053**
  - **Code quality**: **Follows**: `.claude/rules/knowledge-docs.md`
  - **Dependencies**: P024
  - **Validation**: `make docs`

- [x] **P026-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **Purpose**: S009
  - **Implements**: S008, S009, N001, N007
  - **Files affected**: none
  - **Dependencies**: P025
  - **Validation**: K004

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-21/spec.md` (create; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-21/plan.md` (create; P002)
- [x] **W003**: `backend/server/pyproject.toml` (create; C001; P003)
- [x] **W004**: `backend/server/README.md` (create; C001; P003, P025)
- [x] **W005**: `backend/server/src/backgammon_server/__init__.py` (create; P003)
- [x] **W006**: `backend/server/src/backgammon_server/py.typed` (create; P003)
- [x] **W007**: `backend/server/src/backgammon_server/application/__init__.py` (create;
  C014; P003, P021)
- [x] **W008**: `.../application/ids.py` (create; C002; P005)
- [x] **W009**: `.../application/identity.py` (create; C003; P005)
- [x] **W010**: `.../application/errors.py` (create; C007; P006)
- [x] **W011**: `.../application/matches.py` (create; C004; P007, P011)
- [x] **W012**: `.../application/actions.py` (create; C005; P007)
- [x] **W013**: `.../application/access.py` (create; C006; P008)
- [x] **W014**: `.../application/ports.py` (create; C008; P009)
- [x] **W015**: `.../application/create_guest.py` (create; C009; P015)
- [x] **W016**: `.../application/resolve_principal.py` (create; C010; P015)
- [x] **W017**: `.../application/start_match.py` (create; C011; P016)
- [x] **W018**: `.../application/handle_turn_command.py` (create; C012; P017, P018)
- [x] **W019**: `.../application/get_match_snapshot.py` (create; C013; P020)
- [x] **W020**: `.../infrastructure/__init__.py` (create; P003)
- [x] **W021**: `.../infrastructure/memory.py` (create; C015; P010)
- [x] **W022**: `.../infrastructure/dice.py` (create; C016; P012)
- [x] **W023**: `.../infrastructure/clock.py` (create; C017; P012)
- [x] **W024**: `.../infrastructure/ids.py` (create; C017; P012)
- [x] **W025**: `.../infrastructure/events.py` (create; C018; P013)
- [x] **W026**: `backend/server/src/backgammon_server/main.py` (create; C019; P022)
- [x] **W027**: `backend/server/tests/server_fakes.py` (create; T003; P014, P018, P019)
- [x] **W028**: `backend/server/tests/server_builders.py` (create; T001, T002; P014, P023)
- [x] **W029**: `backend/server/tests/server_stores.py` (create; T004; P010)
- [x] **W030**: `backend/server/tests/conftest.py` (not created: the `store` fixture lives
  in the contract suite, its only user; P010)
- [x] **W031**: `backend/server/tests/test_package.py` (create; U018; P003, P021)
- [x] **W032**: `backend/server/tests/test_identity.py` (create; U001; P005)
- [x] **W033**: `backend/server/tests/test_errors.py` (create; U002; P006)
- [x] **W034**: `backend/server/tests/test_matches.py` (create; U001, U014; P007, P011)
- [x] **W035**: `backend/server/tests/test_actions.py` (create; U003; P007)
- [x] **W036**: `backend/server/tests/test_access.py` (create; U003; P008)
- [x] **W037**: `backend/server/tests/test_repository_contract.py` (create; I001; P010)
- [x] **W038**: `backend/server/tests/test_sources.py` (create; U015; P012)
- [x] **W039**: `backend/server/tests/test_event_bus.py` (create; U016; P013)
- [x] **W040**: `backend/server/tests/test_create_guest.py` (create; U004; P015)
- [x] **W041**: `backend/server/tests/test_resolve_principal.py` (create; U005; P015)
- [x] **W042**: `backend/server/tests/test_start_match.py` (create; U006; P016)
- [x] **W043**: `backend/server/tests/test_handle_turn_command.py` (create; U007, U010,
  U011; P017)
- [x] **W044**: `backend/server/tests/test_turn_safety.py` (create; U008, U009, U012,
  U013; P018, P019)
- [x] **W045**: `backend/server/tests/test_get_match_snapshot.py` (create; U014; P020)
- [x] **W046**: `backend/server/tests/test_composition_root.py` (create; U017; P022)
- [x] **W047**: `backend/server/tests/test_scripted_matches.py` (create; I002, I003; P023)
- [x] **W048**: `backend/server/tests/test_turn_command_properties.py` (create; I004; P024)
- [x] **W049**: `pyproject.toml` (modify, shared: coverage `source_pkgs`, import-linter
  `root_packages` and four contracts, ruff `src`, pytest `pythonpath`; P003, P004)
- [x] **W050**: `Makefile` (modify, shared: `PY_PACKAGES`; P003)
- [x] **W051**: `docs/conf.py` (modify, shared: `autoapi_dirs`; P003)
- [x] **W052**: `AGENTS.md` (modify, shared: the project structure; P025)
- [x] **W053**: `.knowledge/artifacts/architecture/architecture.md` (modify, shared: the
  server section; P025)
- [x] **W054**: `uv.lock` (modify: the new workspace member; P003)
- [x] **W055**: `.../application/loading.py` (create; C004, A006; P011)
- [x] **W056**: `backend/server/tests/test_loading.py` (create; U014; P011)
- [x] **W057**: `backend/server/tests/server_harness.py` (create; C020; P014 to P020)

## 5. Integration Points (G###) (Optional)

- **G001-MATCH-SESSION**: BG-22's actor calls `HandleTurnCommand.execute` for every
  command, human or bot, and reads the acting side from `TurnOutcome.state`.
  **Contract**: A024, A007. **Implemented in**: P017, P018.
- **G002-REST-API**: BG-23 calls `CreateGuest`, `ResolvePrincipal`, `StartMatch` and
  `GetMatchSnapshot`, and maps the errors to statuses. **Contract**: A021 to A023, A025,
  M013. **Implemented in**: P015, P016, P020.
- **G003-WEBSOCKET**: BG-24 maps messages to `TurnCommand`s, errors to codes, and
  listens on `LocalEventBus`. **Contract**: A017, A024, C018. **Implemented in**: P013,
  P017, P018.
- **G004-POSTGRESQL**: M3's adapters join the contract suite as a new backend.
  **Contract**: A013 to A016. **Implemented in**: P010.

## 6. Testing Checkpoints (K###)

- [x] **K001-STORE-GREEN**: the value objects, ports and in-memory store
  - **After step**: P013
  - **Run**: `uv run pytest backend/server -q`; `uv run mypy backend/server/src
    backend/server/tests`; `uv run lint-imports`
  - **Validates**: U001 to U003, U015, U016, I001
- [x] **K002-USE-CASES-GREEN**: every use case
  - **After step**: P021
  - **Run**: as K001, plus `uv run ruff check backend/server` and
    `uv run ruff format --check backend/server`
  - **Validates**: U004 to U014, U018
- [x] **K003-INTEGRATION-GREEN**: the composition root, the scripted matches and the
  property
  - **After step**: P024
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest
    backend/server -q`
  - **Validates**: U017, I002 to I004
- [x] **K004-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **After step**: P026
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <W001 to W057>`
  - **Validates**: I005; S008, S009

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-21-server-application-core`, and the owner commits one commit per ticket after
review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-21 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-21 spec and plan (BG-21)`
- [ ] **X002-PACKAGE-AND-STORE**: the package, its contracts, the values, the ports, the
  in-memory store and the sources (squashed into a single BG-21 commit after review)
  - **After step**: P013
  - **Includes files**: W003 to W014, W020 to W025, W029, W031 to W039, W049 to W051,
    W054 to W056
  - **Message template**: `feat(server): add the application ports and in-memory adapters (BG-21)`
- [ ] **X003-USE-CASES**: the five use cases (squashed into a single BG-21 commit after
  review)
  - **After step**: P021
  - **Includes files**: W015 to W019, W027, W028, W040 to W045, W057
  - **Message template**: `feat(server): add the guest, match and turn use cases (BG-21)`
- [ ] **X004-COMPOSITION-ROOT-AND-DOCS**: the composition root, the integration tests and
  the documents (squashed into a single BG-21 commit after review)
  - **After step**: P025
  - **Includes files**: W026, W046 to W048, W052, W053
  - **Message template**: `feat(server): wire the composition root and document the server (BG-21)`

Suggested message for the single commit:
`feat(server): add the server application layer with in-memory repositories (BG-21)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F025 (K001 to K003)
- Non-functional validation: N001 to N009 (K004, review)
- Edge cases: E001 to E015 (the U-tests listed in each step)
- Manual testing: none (no delivery layer yet)
- Acceptance criteria: S001 to S009

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-21 changes on the branch;
  after the squash commit, revert that single commit and run `uv sync` to drop the
  workspace member from the environment

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **A second conflict (F014, Q007).** The spec first said a second conflict propagates.
  It cannot happen: a conflict means the match's version moved, so the rerun answers with
  the duplicate or `StaleTurnError` before writing anything. The spec now says so, and
  U013 tests the two reachable answers.
- **The property's match (Q025).** It plays a 5-point match between Alice and the Random
  bot's user, with a stranger, rather than a 1-point hot-seat match: two seats exercise
  the engine's side check, and a stranger the seat check.

## Lessons Learned

- `S311` flags `random.Random(seed)`, and a seeded source is legitimate test
  infrastructure: one justified `noqa` keeps it, and the golden test pins the sequence of
  `random()` that Python promises to keep.
- mypy's `possibly-undefined` check cannot follow a variable through a `match` statement
  whose cases all assign it; returning from each case avoids the temporary.
- Protocol members with a docstring and no other body need no coverage exclusion.
- import-linter's forbidden contracts follow indirect imports by default, through other
  internal packages too; `allow_indirect_imports = true` scopes the no-randomness
  contract to the application's own imports, before BG-22 imports the AI package.
- `PT012` wants one statement inside `pytest.raises`; small helpers that write and commit
  in one call keep the contract suite honest about "at the write or at the commit".

## Key Decisions and Deviations From Plan

- **`application/loading.py`** (W055, W056): `load_match` and `LoadedMatch` moved out of
  `matches.py`, because the repository port needs the match values and the loader needs
  the port (Z101).
- **`server_harness.py`** (W057): the wired use cases of the tests live apart from
  `server_builders.py`, which the harness imports.
- **No `conftest.py`** (W030): the `store` fixture lives in the contract suite.
- **V003**: `RecordedEvent` refuses a `seq` below 1, like `MatchRecord`'s version (V002).
- **The no-randomness contract** allows indirect imports (spec Q020).
- **Docs**: the architecture page gains a whole "The server's application layer"
  section, inserted before "Runtime and deployment view" without changing any existing
  line.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on `ft/BG-21-server-application-core`.

| Command | Result |
|---|---|
| `make check` | Pass: ruff, formatting, 6 import contracts kept, deptry (engine and server), mypy strict (engine 59 files, server 45 files, the shared conftest), 1,837 backend tests with 100% coverage (the engine 100% branch), 1,131 frontend tests, 170 context files |
| `make test-properties` | Pass: 1,837 tests at 2,000 examples per property, 145 s (the server's share about 1 s) |
| `make docs` | Pass with warnings as errors; the server's API reference and the architecture page's server section build |
| `uv run lint-imports` | 6 kept, 0 broken; probes showed the layers, protected and no-randomness contracts break on an application import of `random` and of `infrastructure` |
| `uv run pre-commit run --files <W001 to W057>` | Every hook passes |
| `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q` | 344 passed in about 1 s |

- **The server package**: 344 tests (unit, contract suite, integration, property and
  doctests), 781 statements at 100% line and branch coverage.
- **The contract suite**: 46 tests against the in-memory backend.
- **The scripted match (seed 2026)**: four games won 3-2 by the guest, 361 events, with a
  tied opening roll, a dance, and the double and take of the first game; seed 7 plays two
  games, 3-0, in 236 events. Each match runs in about 60 ms.
- **The property (I004) at the `ci` profile**: 100 examples in about 0.5 s; every example
  applies commands, 73% answer a duplicate, 60% refuse a stranger, 35% meet an engine
  refusal, 19% a stale turn, and 12% finish the match. Some examples overrun Hypothesis's
  data budget and are discarded, which is expected with `st.data()`.
