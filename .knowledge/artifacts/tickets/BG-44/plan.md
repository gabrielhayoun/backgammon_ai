# Implementation Plan: Match history and replay API

**File:** `.knowledge/artifacts/tickets/BG-44/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-44/spec.md`
**Task ID:** BG-44
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-44-history-replay-api` from `main` at "feat(server): merge durable
  matches with a startup sweeper and restart tests (BG-36) (#51)"; `uv sync` and
  `npm ci --prefix frontend` done.
- Docker running, for the PostgreSQL tests only: the `postgres:17.11` image through the
  test fixtures (Ryuk off, no mount, no `--privileged`); every container removed.
- No commit, push, merge or rebase; no new package.

**Open questions (from spec Q###)**
- None blocking. Q001 (a table per participant), Q003 (the summary's shape) and Q004
  (paged frames) are worth review.

**Risks (from spec R###)**
- **R001-TIE-ORDER**: contract tests break ties with plain lower-case ids.
- **R002-REPLAY-COST**: recorded; no mitigation code now.
- **R003-BACKFILL-JSON**: the damaged-row test in P004.
- **R004-PARALLEL-SHARED-FILES**: additive edits, listed in section 4.

## 1. Implementation Strategy

- Test-first (Y415), inside out: protocol, application values and port with the
  in-memory store, the table and its revision, the use cases, the routes, the gate, then
  the contract and the docs.
- Every step keeps the rest of `uv run pytest backend/server backend/protocol` green.

## 2. Requirements Traceability

- **F001**: P002, P004. **F002**, **F004**: P002. **F003**: P005. **F005**: P005.
- **F006**: P001. **F007**: P006. **F008**: P004. **F009**: P009.
- **S004** (the gate): P007. **N001** to **N005**, **E001** to **E012**: the tests of
  each step.

## 2b. Testing Strategy (High-Level)

- Unit tests U001 to U008 need no database; integration tests I001 to I005 need Docker.
- Checkpoints: the stores (K001), the application and routes (K002), the end (K003).

## 3. Implementation Steps (P###)

### Work Package: The protocol

- [x] **P001-PROTOCOL**: the four models, the vocabulary, `replay_frame`, the schema roots.
  - **What to do**: U005 first (`test_history.py`, mapper tests, schema and package
    tests); then `history.py`, `vocabulary.py`, `mappers.py`, `schema.py`, `__init__.py`.
  - **Implements**: F006, M002 to M005. **Files**: W001 to W006.
  - **Code quality**: **Follows** Y228; **Avoids** Z113.
  - **Validation**: `uv run pytest backend/protocol`.

### Work Package: The read model

- [x] **P002-VALUES-PORT-MEMORY**: the history values, the port method, the in-memory
  store.
  - **What to do**: U001 and U002, then I001 in the contract suite; `application/history.py`
    (values, `newest_first`), A002 on the port, C004.
  - **Implements**: F001, F002, F004, C001, C003, C004, E002, E006, E012.
    **Files**: W007 to W011.
  - **Code quality**: **Follows** Y233, PY102, PY302; **Avoids** Z303.
  - **Validation**: the in-memory half of I001.

- [x] **P003-TABLE-AND-ROWS**: `match_history`, its rows, the commit's writes.
  - **What to do**: U006 first; `tables.py`, `rows.py`; `_write` inserts and updates.
  - **Implements**: C005, M001. **Files**: W012 to W014.
  - **Validation**: `uv run pytest backend/server/tests/test_postgres_rows.py`.

- [x] **P004-POSTGRES-QUERY-AND-REVISION**: `PostgresMatchRepository.history` and revision
  `0003`.
  - **What to do**: U007, I001 on PostgreSQL, I002; `backgammon-db revision -m "match
    history" --rev-id 0003`, filled in (L001); the BG-35 and BG-36 tests that pin head
    `0002` and the template's next id follow `0003`.
  - **Implements**: F001, F008, L001, L003, E011. **Files**: W015 to W018.
  - **Validation**: `uv run pytest backend/server/tests/test_postgres_*.py
    backend/server/tests/test_repository_contract.py`.

- **K001**: the contract suite green on both stores.

### Work Package: The use cases and routes

- [x] **P005-USE-CASES**: `ListMyMatches`, `GetMatchReplay`.
  - **What to do**: U003 and U004 first (`test_history.py`, `test_get_match_replay.py`);
    then `application/list_my_matches.py`, `get_match_replay.py`, the package exports, the
    module list of the package test.
  - **Implements**: F003, F005, L002, L004, L005, E001, E004, E007, E008, E010.
    **Files**: W019 to W023.
  - **Code quality**: **Follows** Y103, Y206; **Avoids** Z113.
  - **Validation**: `uv run pytest backend/server/tests/test_history.py
    backend/server/tests/test_get_match_replay.py backend/server/tests/test_package.py`.

- [x] **P006-ROUTES**: cursors, views, the history router, `create_api`, the composition
  root, the test harness.
  - **What to do**: U008 first (`test_api_history.py`, the OpenAPI and view tests); then
    `api/cursors.py`, `views.py`, `history.py`, `app.py`, `main.py`.
  - **Implements**: F007, C008, C009, E009. **Files**: W024 to W031.
  - **Validation**: `uv run pytest backend/server/tests/test_api_*.py
    backend/server/tests/test_composition_root.py`.

- **K002**: `uv run pytest backend/server` green; `uv run lint-imports`.

### Work Package: The gate

- [x] **P007-GATE-AND-PROPERTY**: the replay equals the snapshot, on both stores.
  - **What to do**: I003 (both stores, to-points and hot-seat) and I004 (Hypothesis) in
    `test_replay_gate.py`; I005 in `test_create_app_postgres.py`.
  - **Implements**: S004, S005. **Files**: W032, W033.
  - **Validation**: both modules.

### Work Package: Contract and docs

- [x] **P008-CONTRACT**: `make gen-types`; review the diff (the two operations, the new
  schemas).
  - **Files**: W034, W035. **Validation**: `make check-types`.

- [x] **P009-DOCS**: the REST page, `architecture.md`, the package docstrings, the server
  README.
  - **Files**: W036 to W039. **Validation**: `make docs`.

- [x] **P010-VALIDATION**: `make check`, `make docs`, `uv run pre-commit run --files …`;
  no container left.

- **K003**: P010 green.

## 4. File Change Summary (W###)

New files:

- **W001** `backend/protocol/src/backgammon_protocol/history.py`
- **W002** `backend/protocol/tests/test_history.py`
- **W003** `backend/server/src/backgammon_server/application/history.py`
- **W004** `backend/server/src/backgammon_server/application/list_my_matches.py`
- **W005** `backend/server/src/backgammon_server/application/get_match_replay.py`
- **W006** `backend/server/src/backgammon_server/api/cursors.py`
- **W007** `backend/server/src/backgammon_server/api/history.py`
- **W008** `backend/server/src/backgammon_server/infrastructure/postgres/migrations/versions/0003_match_history.py`
- **W009** `backend/server/tests/server_replays.py`, `test_history.py`,
  `test_get_match_replay.py`, `test_api_cursors.py`, `test_api_history.py` and
  `test_replay_gate.py`
- **W010** `.knowledge/artifacts/tickets/BG-44/spec.md` and `plan.md`

Changed files (shared ones, additive edits):

- **W011** protocol: `vocabulary.py`, `mappers.py`, `schema.py`, `__init__.py`, `README.md`,
  `tests/test_package.py`, `tests/test_schema.py`
- **W012** `application/ports.py` (A002), `application/__init__.py`,
  `infrastructure/memory.py`
- **W013** `infrastructure/postgres/tables.py`, `rows.py`, `unit_of_work.py`,
  `repositories.py`
- **W014** `api/app.py`, `api/views.py`, `api/__init__.py`, `main.py`
- **W015** `contracts/openapi.json` and `frontend/src/shared/api/generated/` (five files),
  regenerated by `make gen-types`, never edited by hand
- **W016** server tests that follow the new operations, the head revision and the new
  use cases: `server_harness.py`, `server_sockets.py`, `test_package.py`,
  `test_api_package.py`, `test_api_openapi.py`, `test_api_views.py`, `test_contracts.py`,
  `test_postgres_migrations.py`, `test_postgres_rows.py`, `test_repository_contract.py`,
  `test_create_app_postgres.py`
- **W017** docs: `.knowledge/02-protocol/01-overview.md`, `03-message-reference.md`,
  `04-rest-api.md`; `.knowledge/artifacts/architecture/architecture.md`;
  `backend/server/README.md`

## 6. Testing Checkpoints (K###)

- **K001**: after P004. **K002**: after P006. **K003**: after P010.

## 7. Commit Points (X###)

Squashed into a single BG-44 commit after review:

- [ ] **X001**: squashed into a single BG-44 commit after review.

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- No container labelled `backgammon-ai.tests` is left.

## 9. Rollback Plan

- Revert the branch's changes; on a database already at `0003`,
  `backgammon-db downgrade 0002` first drops `match_history`.

## Implementation Log (Populate During /implement)

- **P001**: `history.py` (four models, `MatchSummary`, `MatchHistory`, `ReplayFrame`,
  `MatchReplay`, the `PageCursor` alias, the three bounds), `MatchStatus` and
  `MatchResult` in the vocabulary, `replay_frame` in the mappers, two new schema roots.
- **P002**: `application/history.py` (values and `newest_first`), `MatchRepository.history`,
  the in-memory store; nine contract tests on both stores.
- **P003**: the table `match_history`, `history_rows`, `history_result`, `entry_of`;
  `_write` inserts the new matches' rows and updates the changed ones'.
- **P004**: `PostgresMatchRepository.history` (index range, then the stage overlaid and
  `newest_first`); revision `0003` written from the template with `backgammon-db
  revision -m "match history" --rev-id 0003`, then filled in (L001); BG-35's test that
  asks the template for the next id now expects `0004`. The schema-comparison test passes.
- **P005**: `ListMyMatches` and `GetMatchReplay`; `Harness` and `SocketRig` gain both.
- **P006**: `api/cursors.py`, the three views, `api/history.py`, `create_api`, `main.py`.
- **P007**: `test_replay_gate.py`: three matches on both stores (a 3-point match against
  the Random bot with a double, a 1-point hot-seat match, a match in progress) and the
  Hypothesis property; `test_create_app_postgres.py` serves the history and the replay
  after a restart.
- **P008**: `make gen-types`: the two operations, seven schemas, the generated functions
  `listMyMatches` and `replayMatch` and their Zod validators.
- **P009**: the REST page, the message reference, the overview's schema counts,
  `architecture.md`, the READMEs.

## Key Decisions and Deviations From Plan

- The values live in `application/history.py` and the use case in `list_my_matches.py`:
  the port names `HistoryEntry`, so the module that holds it cannot import the port.
- A replay frame reuses `FoldedEvent` of `catch_up.py`; the application holds no new frame
  type.
- `MatchEvent` is now in the served REST document (a frame carries one), so the contract
  test that said only the exported document holds it now checks that both definitions are
  the same.
- The gate test pages its replay by 60 frames, so a match takes several pages; every page
  folds the whole log, which made a page of 7 cost seconds in PostgreSQL.
- The tests that sign a second client in from inside a running event loop use
  `store_session` directly: `sign_in` starts its own loop.

## Validation Results

- `make check`: green. Backend 4,986 tests, 100% of statements and branches (engine
  100%); frontend 74 files and 1,659 tests; 21 import contracts kept; the contract
  (7 paths, 78 schemas) and the generated client up to date. No PostgreSQL test skipped.
- `make docs`: build succeeded.
- `uv run pre-commit run --files <the 53 changed files>`: every hook passed (ruff, mypy
  strict, import-linter, ESLint and Prettier, tsc, whitespace and end-of-file).
- The gate (`test_replay_gate.py`, three matches on both stores and the Hypothesis
  property) and the PostgreSQL restart test pass; no container labelled
  `backgammon-ai.tests` is left.
