# Implementation Plan: Durable matches: database wiring, startup sweeper and restart test

**File:** `.knowledge/artifacts/tickets/BG-36/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-36/spec.md`
**Task ID:** BG-36
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit points wait for review
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-36-durable-matches` from `main` at "feat(server): merge PostgreSQL
  repositories with SQLAlchemy and Alembic (BG-35) (#47)"; `uv sync` and
  `npm ci --prefix frontend` done.
- Docker running, for the PostgreSQL tests only: the `postgres:17.11` image through the
  test fixtures (Ryuk off, no mount, no `--privileged`); every container removed.
- No commit, push, merge or rebase; no new package.

**Open questions (from spec Q###)**
- None blocking. Q002 (production refusal deferred to BG-37), Q007 (the flag and its
  index) and Q008 (only matches waiting on a bot are resumed) are worth review.

**Risks (from spec R###)**
- **R001-TIMING**: condition waits only; three runs in P010.
- **R002-ABANDONED-MATCHES**: recorded; no mitigation code now.
- **R003-CANCELLED-PROBE**: production path only.
- **R004-PARALLEL-SHARED-FILES**: additive edits, listed in section 4.

## 1. Implementation Strategy

- Test-first (Y415), inside out: the port on both stores, the column and its revision,
  the sweeper, the probe and the health route, the composition root, then the restart
  tests, the regenerated contract and the docs.
- Every step keeps `uv run pytest backend/server` green apart from the tests it has just
  written.

## 2. Requirements Traceability

- **F001**: P006. **F002**: P006. **F003**: P006. **F004**: P006. **F005**: P006.
- **F006**: P001, P003. **F007**: P002. **F008**: P004. **F009**: P005. **F010**: P005.
- **F011**: P009. **N001** to **N005**: P006 to P010. **E001** to **E014**: the tests
  of each step.

## 2b. Testing Strategy (High-Level)

- Unit tests U001 to U008 need no database; integration tests I001 to I007 need Docker.
- Checkpoints: the stores (K001), the application (K002), the end (K003).

## 3. Implementation Steps (P###)

### Work Package: The query port

- [x] **P001-PORT-AND-MEMORY**: `MatchRepository.unfinished` and its contract tests.
  - **What to do**: contract tests first (I001) in `test_repository_contract.py`; A001 on
    the port; C002 in `memory.py`.
  - **Implements**: F006, C001, C002, E012. **Files**: W001, W002, W003.
  - **Code quality**: **Follows** Y233, PY102; **Avoids** Z303.
  - **Validation**: the in-memory half of I001.

- [x] **P002-FINISHED-COLUMN-AND-REVISION**: `matches.finished`, its index, revision
  `0002`.
  - **What to do**: U006 and U007, then I002; `tables.py`, `rows.match_row`,
    `0002_unfinished_matches.py` (L001); update the BG-35 tests that pin head `0001`, the
    template revision id, the stored row and the SQL insert of a match.
  - **Implements**: F007, C004, M001, M002, E013. **Files**: W004 to W010.
  - **Code quality**: **Follows** Y235 (the log untouched); **Avoids** Z113.
  - **Validation**: `uv run pytest backend/server/tests/test_postgres_*.py`.

- [x] **P003-POSTGRES-UNFINISHED**: `PostgresMatchRepository.unfinished`.
  - **Implements**: F006, C003. **Files**: W011.
  - **Validation**: I001 on PostgreSQL.

### Work Package: The sweeper and the health check

- [x] **P004-SWEEPER**: `MatchSessions.sweep()`.
  - **What to do**: U004 first in `test_match_sessions.py`; then L002.
  - **Implements**: F008, C006, E006 to E011. **Files**: W012, W013.
  - **Code quality**: **Follows** Y206 (builds only), PY505; **Avoids** PZ113.
  - **Validation**: `uv run pytest backend/server/tests/test_match_sessions.py`.

- [x] **P005-PING-AND-HEALTH**: `PostgresDatabase.ping`, the probe, the 503.
  - **What to do**: U005 and a ping test first; C005, C007; `create_api`'s
    `database_probe`; the OpenAPI test's 503.
  - **Implements**: F009, F010, E014. **Files**: W014 to W019.
  - **Validation**: `uv run pytest backend/server/tests/test_api_*.py
    backend/server/tests/test_postgres_database.py`.

- **K001**: `uv run pytest backend/server` green; `uv run lint-imports`.

### Work Package: The composition root

- [x] **P006-COMPOSITION-ROOT**: store selection, seeding, start, shutdown, lifespan.
  - **What to do**: U001 to U003 and U008 first; C008 (A005 to A009), L003, L004; the
    existing composition tests start their application before using the Random bot.
  - **Implements**: F001 to F005, Q001 to Q005, Q010. **Files**: W020 to W022.
  - **Code quality**: **Follows** Y103, PY505; **Avoids** Z200.
  - **Validation**: `uv run pytest backend/server/tests/test_composition_root.py
    backend/server/tests/test_create_app.py`.

- [x] **P007-RESTART-TESTS**: the restart over PostgreSQL.
  - **What to do**: I003 and I004 in `test_restart.py`; I005 to I007 in
    `test_create_app_postgres.py`.
  - **Implements**: S006, S007, Q011. **Files**: W023, W024.
  - **Validation**: both modules, three times.

- **K002**: `uv run pytest backend/server` green with Docker; coverage of the new code.

### Work Package: Contract and docs

- [x] **P008-CONTRACT**: `make gen-types`; review the diff (the 503 only).
  - **Files**: W025, W026. **Validation**: `make check-types`.

- [x] **P009-DOCS**: `architecture.md` (server sections), the daily workflow, `AGENTS.md`,
  the settings' docstring, the server's README.
  - **Files**: W027 to W031. **Validation**: `make docs`.

- [x] **P010-VALIDATION**: `make check`, `make docs`, `uv run pre-commit run --files …`;
  the restart tests three times; no container left.

- **K003**: P010 green.

## 4. File Change Summary (W###)

- **W001** `backend/server/src/backgammon_server/application/ports.py` (A001)
- **W002** `backend/server/src/backgammon_server/infrastructure/memory.py`
- **W003** `backend/server/tests/test_repository_contract.py`
- **W004** `backend/server/src/backgammon_server/infrastructure/postgres/tables.py`
- **W005** `backend/server/src/backgammon_server/infrastructure/postgres/rows.py`
- **W006** `.../postgres/migrations/versions/0002_unfinished_matches.py` (new)
- **W007** `backend/server/tests/test_postgres_rows.py`
- **W008** `backend/server/tests/test_postgres_migrations.py`
- **W009** `backend/server/tests/test_postgres_schema.py` (the SQL insert)
- **W010** `backend/server/tests/test_postgres_snapshots.py` (if it inserts by SQL)
- **W011** `backend/server/src/backgammon_server/infrastructure/postgres/repositories.py`
- **W012** `backend/server/src/backgammon_server/application/match_sessions.py`
- **W013** `backend/server/tests/test_match_sessions.py`
- **W014** `backend/server/src/backgammon_server/infrastructure/postgres/database.py`
- **W015** `backend/server/src/backgammon_server/api/health.py`
- **W016** `backend/server/src/backgammon_server/api/app.py`, `api/__init__.py`
- **W017** `backend/server/tests/test_api_health.py` (new)
- **W018** `backend/server/tests/test_api_openapi.py`
- **W019** `backend/server/tests/test_postgres_database.py`
- **W020** `backend/server/src/backgammon_server/main.py`
- **W021** `backend/server/tests/test_composition_root.py`
- **W022** `backend/server/tests/test_create_app.py`
- **W023** `backend/server/tests/test_restart.py` (new)
- **W024** `backend/server/tests/test_create_app_postgres.py` (new)
- **W025** `contracts/openapi.json` (generated)
- **W026** `frontend/src/shared/api/generated/**` (generated)
- **W027** `.knowledge/artifacts/architecture/architecture.md`
- **W028** `.knowledge/00-getting-started/03-daily-workflow.md`
- **W029** `AGENTS.md`
- **W030** `backend/server/src/backgammon_server/infrastructure/settings.py` (docstring)
- **W031** `backend/server/README.md`
- **W032** `.knowledge/02-protocol/04-rest-api.md` (the health check's 503; added during P009)

## 6. Testing Checkpoints (K###)

- **K001**: after P005. **K002**: after P007. **K003**: after P010.

## 7. Commit Points (X###)

Squashed into a single BG-36 commit after review:

- [ ] **X001**: the port, the flag and revision `0002` (P001 to P003).
- [ ] **X002**: the sweeper and the health check (P004, P005).
- [ ] **X003**: the composition root and the restart tests (P006, P007).
- [ ] **X004**: the contract and the docs (P008, P009).

## 8. Final Validation & Acceptance

- `make check` (with Docker), `make docs`, `uv run pre-commit run --files <changed>`;
  `make test-properties` is left to CI.
- The restart tests pass three times in a row; no container labelled
  `backgammon-ai.tests` is left.

## 9. Rollback Plan

- Revert the branch's changes; on a database already at `0002`,
  `backgammon-db downgrade 0001` first drops the index and the column.

## Implementation Log (Populate During /implement)

- **P001**: five contract tests on both stores (none; all, oldest first, ties by id;
  one user's; a match that ends; staged rows); A001 and the in-memory store.
- **P002**: `match_row` writes `finished`; `tables.py` gains the column and
  `ix_matches_unfinished`; revision `0002` written from the template with
  `backgammon-db revision -m "unfinished matches" --rev-id 0002`, then filled in (L001).
  BG-35's tests that pinned head `0001`, the template's next id, the stored row and the
  SQL insert of a match now follow `0002`. The schema-comparison test passes, partial
  index included.
- **P003**: the PostgreSQL query reads `NOT finished` (the index's own predicate), the
  user's seats, then overlays the stage and sorts by `(created_at, id)` in Python, so
  ties order the same on both stores.
- **P004**: `MatchSessions.sweep()` and `_resume()`; seven tests on the in-memory rig.
- **P005**: `PostgresDatabase.ping()`; `api/health.py` (probe, 3-second timeout, 503);
  `create_api(database_probe=…)`.
- **P006**: `main.py`: `database_for`, `database_probe`, `seed_users`,
  `start_application`, the `database` and `agents` parameters, `Application.database`
  and `.bots`, the disposal, the lifespan.
- **P007**: `test_restart.py` (I003, I004) and `test_create_app_postgres.py` (I005 to
  I007).
- **P008**: `make gen-types`: the 503 of the health check, its descriptions, and the
  client's `CheckHealthError` types; nothing else changed.
- **P009**: the docs of W027 to W032.

## Key Decisions and Deviations From Plan

- P008 ran right after P005: `test_contracts.py` fails as soon as a route's document
  changes, so the contract was regenerated then, and checked again at the end.
- W010 needed no change: the snapshot tests insert no match row by SQL.
- The probe's failing branch runs in I006, inside `TestClient`'s thread, where
  SQLAlchemy's greenlet switches hide it from coverage; a unit test of the probe against
  a closed port covers it directly.
- `create_api` has six parameters, the last five keyword-only: a `noqa: PLR0913` with
  its reason, rather than folding the probe into the use cases' protocol, which would
  have changed every test harness.
- The restart tests pin their seeds: 36 makes the bot open (2-6) and the guest then roll
  6-6, where I003 stops; 37 makes the guest open (5-1) and the bot roll 4-6, where I004
  stops; the second server rolls with seed 99. Each test asserts its stop event.

## Validation Results

- `make check`: green. Backend 4,539 tests, 100% of statements and branches (engine
  100%); frontend 48 files and 1,316 tests; 18 import contracts kept; the contract and
  the generated client up to date. No PostgreSQL test skipped.
- `make docs`: build succeeded.
- The restart tests, three runs, 5 passed each: I003 0.37 to 0.39 s, I004 0.20 to
  0.23 s, I005 0.08 s, I006 0.14 to 0.16 s, I007 0.01 to 0.03 s (2.5 to 2.7 s per run,
  the container's start included).
- `uv run pre-commit run --files <the 38 changed files>`: every hook passed (ruff,
  mypy strict, import-linter, ESLint and Prettier, tsc, whitespace and end-of-file).
- No container labelled `backgammon-ai.tests` left after the runs.
