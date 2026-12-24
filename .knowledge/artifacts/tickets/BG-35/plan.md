# Implementation Plan: PostgreSQL repositories with SQLAlchemy and Alembic

**File:** `.knowledge/artifacts/tickets/BG-35/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-35/spec.md`
**Task ID:** BG-35
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit points wait for review
**Last Updated:** 2026-12-24
**Completed Steps:** 17 / 17

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-35-postgres-repositories` from `main` at "docs: merge the M3 tickets,
  accounts and persistence (EPIC-03) (#43)"; `uv sync` and `npm ci --prefix frontend`
  done.
- Docker running locally, for the PostgreSQL tests and `make db-up`; it only ever runs
  `postgres:17.11`, with no host path, no Docker socket and no `--privileged`.
- No commit, push, merge or rebase: the work stays uncommitted on the branch.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q022 are decided. Q005 (guests and bots, with the application's
  third kind left in place), Q008 (staged writes) and Q017 (the `CI` rule) are worth the
  owner's confirmation.

**Risks (from spec R###)**
- **R001-STAGING-DRIFT**: the contract suite on PostgreSQL drives every read path (P012).
- **R002-DOCKER-IN-CI**: the `CI` rule fails instead of skipping (P010).
- **R003-TEST-TIME**: measured in P017.
- **R004-LEFTOVER-CONTAINERS**: labels, auto-removal and a session fixture (P010); P017
  lists the containers started.
- **R005-FORMAT-FREEZE**: the pinned formats (P005).
- **R006-WARNINGS-AS-ERRORS**: every engine, session and connection closed; no deprecated
  module (P010, P012).
- **R007-PARALLEL-SHARED-FILES**: the shared edits are listed in section 4 and stay
  additive.

## 1. Implementation Strategy

- Inside out and test-first (Y415): packages and settings; the pure code (readers, codec,
  rows, error mapping) with unit tests that need no database; the tables and the
  migrations, first offline; the test support; the unit of work and the repositories,
  driven by the contract suite on PostgreSQL; the PostgreSQL-only tests; then tooling and
  documentation.
- The application layer, `main.py` and the contract suite's test module do not change.
- Every step keeps `uv run pytest backend/server` green, apart from the tests the step
  has just written.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-35/spec.md`
- ADRs: `ADR-002-layering-and-package-boundaries.md`,
  `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`,
  `ADR-009-persistence-and-contract-tests.md` (new)
- Blueprint: Decision 9, Data Architecture; ticket file `EPIC-03-ACCOUNTS-PERSISTENCE.md`
  (BG-35, with BG-36, BG-37 and BG-44 for what follows)
- Similar code: `backend/server/src/backgammon_server/infrastructure/memory.py`,
  `backend/server/tests/server_stores.py`,
  `backend/server/tests/test_repository_contract.py`

## 2. Requirements Traceability

- **F001-DEPENDENCIES**: P001.
- **F002-SETTINGS**: P002.
- **F003-DATABASE-URL**: P003.
- **F004-POSTGRES-DATABASE**: P003 (the URL), P012 (the engine and units of work).
- **F005-TABLES**: P007, checked against the migration in P011.
- **F006-UNIT-OF-WORK**, **F007-USERS-AND-SESSIONS**, **F008-MATCHES**: P012.
- **F009-CONFLICTS-AT-COMMIT**, **F010-OTHER-FAILURES**: P008 (the mapping), P012 and
  P013 (on PostgreSQL).
- **F011-STORAGE-CODEC**: P004 to P006.
- **F012-SNAPSHOTS**, **F013-GNUBG-IDS**: P005, P007, P013.
- **F014-MIGRATIONS**, **F015-DB-COMMAND**: P009, P011.
- **F016-MAKE-TARGETS**: P015.
- **F017-TEST-BACKEND**, **F018-NO-DOCKER**: P010, P012.
- **F019-IMPORT-CONTRACT**: P014.
- **F020-DOCS**: P016 (ADR-009 is written with the spec).
- **N001** to **N009**: P012 to P017; **E001** to **E015**: the tests named in each step.

## 2b. Testing Strategy (High-Level)

- Unit tests (U001 to U014) need no database, so a run without Docker still covers the
  codec, the rows, the error mapping, the URL, the offline migrations and the skip rule.
- Integration tests (I001 to I009) need Docker: the contract suite, the migrations, the
  schema, the races, the snapshots.
- Checkpoints after the pure code (K001), the migrations (K002), the adapters (K003) and
  at the end (K004).

## 3. Implementation Steps (P###)

### Work Package: Packages, settings and the URL

- [x] **P001-DEPENDENCIES**: Add the database stack and the test container library.
  - **Purpose**: F001, Q002.
  - **What to do**:
    1. `uv add --package backgammon-server "sqlalchemy[asyncio]>=2.1.10" "alembic>=1.20.1"
       "psycopg[binary]>=3.3.10,<3.3.11"`; `uv add --dev "testcontainers>=4.15.0,<4.16"`.
    2. Add `urllib3<2.8.1` to the root `constraint-dependencies`; `uv lock`; `uv sync`.
    3. Check every new locked package's upload time in `uv.lock`.
    4. Update `test_package.py`: the runtime dependencies now include the database stack
       (U013).
  - **Implements**: F001, C001.
  - **Files affected**: **W001**, **W002**, **W003**, **W004**.
  - **Code quality**: **Follows** Y415 (the package test states the dependencies).
  - **Dependencies**: none.
  - **Validation**: U013; `uv run pytest backend/server/tests/test_package.py`.

- [x] **P002-SETTINGS**: Read `BG_DATABASE_URL` as a secret.
  - **Purpose**: F002, Q014.
  - **Interface/contract notes**: `Settings.database_url: SecretStr | None = None`.
  - **Implements**: F002, C002.
  - **Files affected**: **W005**, **W006**.
  - **Code quality**: **Follows** Y103, PY409; **Avoids** Z200 (no URL in messages).
  - **Dependencies**: P001.
  - **Validation**: U001; `uv run pytest backend/server/tests/test_settings.py`.

- [x] **P003-DATABASE-URL**: `postgres_url` and `InvalidDatabaseUrlError`.
  - **Purpose**: F003.
  - **Interface/contract notes**: A001: accepts `postgresql`, `postgres` and
    `postgresql+psycopg`; returns `URL` with the driver `postgresql+psycopg`.
  - **Implements**: F003, C003 (first part).
  - **Files affected**: **W007**, **W008**.
  - **Code quality**: **Follows** PY507, PY508; **Avoids** Z200.
  - **Dependencies**: P001.
  - **Validation**: U002; `uv run pytest backend/server/tests/test_postgres_database.py`.

### Work Package: The codec

- [x] **P004-READERS**: Checked reads of stored values.
  - **Purpose**: N002: narrow rows and JSON from `object` without `Any`.
  - **Implements**: C005, E012, E013.
  - **Files affected**: **W009**, **W010**.
  - **Code quality**: **Follows** PY109, PY111, PY501; **Avoids** PZ213.
  - **Dependencies**: P001.
  - **Validation**: U003; `uv run pytest backend/server/tests/test_postgres_readers.py`.

- [x] **P005-CODEC**: Events and states to versioned JSON and back; the GNUBG IDs.
  - **Purpose**: F011, F013, Q011, Q012.
  - **Interface/contract notes**: A003 to A007; M006, M007, M008; every type at schema
    version 1; `SNAPSHOT_SCHEMA_VERSION = 1`.
  - **Implements**: F011, F013, C006, V005, E006, E007, E013, E014.
  - **Files affected**: **W011**, **W012**.
  - **Code quality**: **Follows** Y235, PY302, PY502; **Avoids** Z113, Z108.
  - **Dependencies**: P004.
  - **Validation**: U004 to U007, U009;
    `uv run pytest backend/server/tests/test_storage_codec.py`.

- [x] **P006-CODEC-PROPERTY**: Round trips over random match walks.
  - **Purpose**: U008, Q021.
  - **Implements**: F011.
  - **Files affected**: **W013**.
  - **Code quality**: **Follows** Y414.
  - **Dependencies**: P005.
  - **Validation**: U008;
    `uv run pytest backend/server/tests/test_storage_codec_properties.py`, and at the
    `ci` profile.

### Work Package: Tables, rows, errors and migrations

- [x] **P007-TABLES-AND-ROWS**: Core tables and the value-to-row mapping.
  - **Purpose**: F005, F012, F013.
  - **Interface/contract notes**: M001 to M005 with the naming convention; `rows`
    functions of C007; `snapshot_of` gives `None` for an unreadable snapshot.
  - **Implements**: C004, C007, Q004, Q005, Q006, Q022.
  - **Files affected**: **W014**, **W015**, **W016**.
  - **Code quality**: **Follows** Y233, Y114; **Avoids** Z200.
  - **Dependencies**: P005.
  - **Validation**: U010; `uv run pytest backend/server/tests/test_postgres_rows.py`.

- [x] **P008-ERRORS**: Map SQLAlchemy's errors to the ports' errors or `StorageError`.
  - **Purpose**: F009, F010, Q010.
  - **Implements**: C008, L005, E008.
  - **Files affected**: **W017**, **W018**.
  - **Code quality**: **Follows** PY501, PY502, PY503; **Avoids** Z200.
  - **Dependencies**: P003.
  - **Validation**: U011 (the mapping; the unreachable database once P012 builds the
    engine); `uv run pytest backend/server/tests/test_postgres_errors.py`.

- [x] **P009-MIGRATIONS-OFFLINE**: The Alembic environment, the baseline and
  `backgammon-db`, tested without a database.
  - **Purpose**: F014, F015, Q015.
  - **What to do**:
    1. Tests first: `--sql` upgrade and downgrade, the refusal without
       `BG_DATABASE_URL`, an invalid URL, no command.
    2. `migrate.py` (A013, A014), `migrations/env.py`, `script.py.mako`,
       `versions/0001_baseline.py`; the `backgammon-db` script; pytest's
       `--ignore-glob=*/migrations/env.py`.
  - **Implements**: F014, F015, C012, C014 (pytest).
  - **Files affected**: **W019** to **W025**.
  - **Code quality**: **Follows** Y103, PY400; **Avoids** Z113.
  - **Dependencies**: P002, P003, P007.
  - **Validation**: U012, U013 (the script and the shipped migrations);
    `uv run pytest backend/server/tests/test_postgres_migrations.py`.

### Work Package: Test support

- [x] **P010-TEST-SUPPORT**: The session's container, the template, the skip-or-fail rule.
  - **Purpose**: F017, F018, Q016, Q017.
  - **Interface/contract notes**: `server_postgres`: `POSTGRES_IMAGE`, `in_ci`,
    `unavailable`, `PostgresServer.database(*, migrated=True)`, `drop`, `stop`;
    `POSTGRES`; `conftest.py`: the session fixture, `database_url`,
    `empty_database_url`.
  - **Implements**: C013, L006, E010.
  - **Files affected**: **W026**, **W027**, **W028**.
  - **Code quality**: **Follows** Y412, PY503, PY505; **Avoids** Z305, PZ201.
  - **Dependencies**: P009.
  - **Validation**: U014; `uv run pytest backend/server/tests/test_postgres_availability.py`.

- [x] **P011-MIGRATIONS-ONLINE**: The migrations against PostgreSQL.
  - **Purpose**: S003, S008.
  - **Implements**: F014, F015, C004 (checked against the database).
  - **Files affected**: **W020** (more tests).
  - **Code quality**: **Follows** Y406.
  - **Dependencies**: P010.
  - **Validation**: I002, I003, I009;
    `uv run pytest backend/server/tests/test_postgres_migrations.py`.

### Work Package: The adapters

- [x] **P012-UNIT-OF-WORK**: The stage, the repositories, the unit of work and
  `PostgresDatabase`, driven by the contract suite.
  - **Purpose**: S002, S004, S006.
  - **What to do**:
    1. Add `PostgresBackend` to `server_stores.BACKENDS`: the suite goes red on
       PostgreSQL.
    2. `stage.py`, `repositories.py`, `unit_of_work.py`, then `PostgresDatabase` in
       `database.py`, until the whole suite is green on both stores.
    3. Export the package's public names.
  - **Interface/contract notes**: A002, A009 to A012; L001 to L004.
  - **Implements**: F004, F006 to F010, F012, C003, C009 to C011, E001, E002, E004, E011,
    E015.
  - **Files affected**: **W029** to **W033**, **W008**.
  - **Code quality**: **Follows** Y233, Y114, Y104, PY102, PY503, PY505; **Avoids**
    Z303, Z200, PZ113.
  - **Dependencies**: P007, P008, P010.
  - **Validation**: I001; U011 (the unreachable database);
    `uv run pytest backend/server/tests/test_repository_contract.py
    backend/server/tests/test_postgres_errors.py`.

- [x] **P013-POSTGRES-TESTS**: Races, schema constraints, stored rows, snapshot rebuilds,
  hidden parameters.
  - **Purpose**: S003, S004, S005; Q009, Q012, Q019.
  - **Implements**: F009, F012, F013, E001, E003, E005, E012.
  - **Files affected**: **W034**, **W035**, **W036**.
  - **Code quality**: **Follows** Y406, Y404; **Avoids** Z304.
  - **Dependencies**: P012.
  - **Validation**: I004 to I008;
    `uv run pytest backend/server/tests/test_postgres_concurrency.py
    backend/server/tests/test_postgres_schema.py
    backend/server/tests/test_postgres_snapshots.py`.

### Work Package: Tooling and documentation

- [x] **P014-IMPORT-CONTRACT**: Keep the database stack in the adapters.
  - **Purpose**: S009, F019, Q020.
  - **Implements**: C014 (import-linter).
  - **Files affected**: **W003**.
  - **Code quality**: **Follows** Y102, Y104; **Avoids** Z100.
  - **Dependencies**: P012.
  - **Validation**: `uv run lint-imports`; deptry for `backend/server`.

- [x] **P015-MAKEFILE**: `db-up`, `db-down`, `db-migrate`, and Ryuk off.
  - **Purpose**: F016, Q018.
  - **Implements**: C014 (make).
  - **Files affected**: **W037**.
  - **Code quality**: **Avoids** Z305.
  - **Dependencies**: P009.
  - **Validation**: `make help`; `make db-migrate` without `BG_DATABASE_URL` refuses;
    `make db-up`, `make db-migrate` with the printed URL, a look at the tables with
    `psql`, `make db-down`.

- [x] **P016-DOCS**: Architecture, `AGENTS.md`, the daily-workflow page, the README.
  - **Purpose**: S010, F020.
  - **Implements**: F020.
  - **Files affected**: **W038** to **W042**.
  - **Code quality**: **Follows** PY400, PY401.
  - **Dependencies**: P012 to P015.
  - **Validation**: `make docs`.

- [x] **P017-FULL-VALIDATION**: Everything green, measured and cleaned up.
  - **Purpose**: S010, N005, N006.
  - **What to do**: `make check`; `make test-properties`; `make docs`;
    `uv run lint-imports`; `uv run pre-commit run --files <changed files>`; the time
    PostgreSQL adds; the coverage with and without Docker; `docker ps -a` filtered to the
    containers started.
  - **Implements**: I010.
  - **Files affected**: this plan.
  - **Code quality**: **Follows** Y416.
  - **Dependencies**: P001 to P016.
  - **Validation**: I010.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/server/pyproject.toml` (modify: dependencies, `backgammon-db`;
  P001, P009)
- [x] **W002**: `uv.lock` (modify: P001)
- [x] **W003**: `pyproject.toml` (modify, shared: dev dependency, `urllib3` constraint,
  pytest ignore, import contract; P001, P009, P014)
- [x] **W004**: `backend/server/tests/test_package.py` (modify: P001, P009)
- [x] **W005**: `backend/server/src/backgammon_server/infrastructure/settings.py`
  (modify, shared: P002)
- [x] **W006**: `backend/server/tests/test_settings.py` (modify: P002)
- [x] **W007**: `backend/server/src/backgammon_server/infrastructure/postgres/database.py`
  (create: P003, P012)
- [x] **W008**: `backend/server/tests/test_postgres_database.py` (create: P003, P012)
- [x] **W009**: `.../infrastructure/postgres/readers.py` (create: P004)
- [x] **W010**: `backend/server/tests/test_postgres_readers.py` (create: P004)
- [x] **W011**: `.../infrastructure/postgres/codec.py` (create: P005)
- [x] **W012**: `backend/server/tests/test_storage_codec.py` (create: P005)
- [x] **W013**: `backend/server/tests/test_storage_codec_properties.py` (create: P006)
- [x] **W014**: `.../infrastructure/postgres/tables.py` (create: P007)
- [x] **W015**: `.../infrastructure/postgres/rows.py` (create: P007)
- [x] **W016**: `backend/server/tests/test_postgres_rows.py` (create: P007)
- [x] **W017**: `.../infrastructure/postgres/errors.py` (create: P008)
- [x] **W018**: `backend/server/tests/test_postgres_errors.py` (create: P008, P012)
- [x] **W019**: `.../infrastructure/postgres/migrate.py` (create: P009)
- [x] **W020**: `backend/server/tests/test_postgres_migrations.py` (create: P009, P011)
- [x] **W021**: `.../infrastructure/postgres/migrations/env.py` (create: P009)
- [x] **W022**: `.../infrastructure/postgres/migrations/script.py.mako` (create: P009)
- [x] **W023**: `.../infrastructure/postgres/migrations/versions/0001_baseline.py`
  (create: P009)
- [x] **W024**: `.../infrastructure/postgres/__init__.py` (create: P009, P012)
- [ ] **W025**: `.../infrastructure/postgres/migrations/README` (dropped: see "Key
  Decisions and Deviations From Plan")
- [x] **W026**: `backend/server/tests/server_postgres.py` (create: P010)
- [x] **W027**: `backend/server/tests/conftest.py` (create: P010)
- [x] **W028**: `backend/server/tests/test_postgres_availability.py` (create: P010)
- [x] **W029**: `backend/server/tests/server_stores.py` (modify: P012)
- [x] **W030**: `.../infrastructure/postgres/stage.py` (create: P012)
- [x] **W031**: `.../infrastructure/postgres/repositories.py` (create: P012)
- [x] **W032**: `.../infrastructure/postgres/unit_of_work.py` (create: P012)
- [x] **W033**: `backend/server/src/backgammon_server/infrastructure/__init__.py`
  (modify: docstring; P012)
- [x] **W034**: `backend/server/tests/test_postgres_concurrency.py` (create: P013)
- [x] **W035**: `backend/server/tests/test_postgres_schema.py` (create: P013)
- [x] **W036**: `backend/server/tests/test_postgres_snapshots.py` (create: P013)
- [x] **W037**: `Makefile` (modify, shared: P015)
- [x] **W038**: `.knowledge/artifacts/architecture/architecture.md` (modify, shared: P016)
- [x] **W039**: `.knowledge/artifacts/architecture/ADR-009-persistence-and-contract-tests.md`
  (create, with the spec)
- [x] **W040**: `AGENTS.md` (modify, shared: P016)
- [x] **W041**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify, shared:
  P016)
- [x] **W042**: `backend/server/README.md` (modify: P016)

## 5. Integration Points (G###)

- **G001-PORTS**: the adapters satisfy BG-21's `UnitOfWork`, `MatchRepository`,
  `UserRepository` and `SessionRepository` (A009 to A012); implemented in P012.
- **G002-COMPOSITION-ROOT**: BG-36 builds `PostgresDatabase` and hands its
  `unit_of_work` to the use cases; nothing changes in `main.py` here.
- **G003-IMAGE**: BG-37 runs `backgammon-db upgrade head` from the image (P009).

## 6. Testing Checkpoints (K###)

- [x] **K001-PURE-CODE**: After P008.
  - **Run**: `uv run pytest backend/server -q`; `uv run mypy backend/server/src
    backend/server/tests`; `uv run ruff check backend/server`.
  - **Validates**: U001 to U011, U013.
- [x] **K002-MIGRATIONS**: After P011.
  - **Run**: `uv run pytest backend/server/tests/test_postgres_migrations.py
    backend/server/tests/test_postgres_availability.py -q`.
  - **Validates**: U012, U014, I002, I003, I009.
- [x] **K003-ADAPTERS**: After P013.
  - **Run**: `uv run pytest backend/server -q`; `uv run lint-imports`.
  - **Validates**: I001, I004 to I008.
- [x] **K004-EVERYTHING**: After P017.
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <changed files>`.
  - **Validates**: I010, S001 to S010.

## 7. Commit Points (X###)

All of them are squashed into a single BG-35 commit after review; nothing is committed
on this branch before then.

- [ ] **X001-PACKAGES-AND-CODEC**: squashed into a single BG-35 commit after review.
  - **After step**: P008
  - **Includes files**: W001 to W018
  - **Message template**: `feat(server): add the storage codec and the database stack (BG-35)`
- [ ] **X002-MIGRATIONS**: squashed into a single BG-35 commit after review.
  - **After step**: P011
  - **Includes files**: W019 to W028
  - **Message template**: `feat(server): add the Alembic baseline and backgammon-db (BG-35)`
- [ ] **X003-ADAPTERS**: squashed into a single BG-35 commit after review.
  - **After step**: P014
  - **Includes files**: W029 to W036, W003
  - **Message template**: `feat(server): add the PostgreSQL repositories (BG-35)`
- [ ] **X004-TOOLING-AND-DOCS**: squashed into a single BG-35 commit after review.
  - **After step**: P017
  - **Includes files**: W037 to W042
  - **Message template**: `docs(server): document persistence and the database targets (BG-35)`

## 8. Final Validation & Acceptance

- Functional validation: F001 to F020.
- Non-functional validation: N001 to N009 (the time and the coverage with and without
  Docker recorded below).
- Edge cases: E001 to E015.
- Manual testing: `make db-up`; `export BG_DATABASE_URL=…` as printed; `make
  db-migrate`; `docker exec -it backgammon-ai-db psql -U backgammon -c '\dt'`; `make
  db-down`.
- Acceptance criteria: S001 to S010.

## 9. Rollback Plan

- Safe stop points: X001 to X004 (one squashed commit in the end).
- Revert procedure: the change is additive; reverting the commit removes the package, the
  tests, the targets and the dependencies; no deployed database holds the schema yet.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- None: every F, N, E, U and I item of the spec has its code and its test. The scope
  change of 2026-12-24 (guests and bots only) arrived while the spec was being written and
  is recorded in it (Overview, Q005); it changed the schema's treatment of kinds and
  roles, not the plan's steps.

## Lessons Learned

- **PostgreSQL decides by first writer, the ports by first commit.** A unique index makes
  a second writer of a key wait for the first writer's transaction, deferrable
  constraints included (their check at the commit waits too). The contract suite lets a
  later writer commit first within one task, so writing through would hang it; staging
  the writes until the commit (Q008) gives the ports' semantics exactly.
- **Alembic applies the metadata's naming convention inside migrations** (through
  `target_metadata`), so a revision names its constraints with `op.f(...)` to keep them
  from being named twice.
- **Alembic's `Config` binds `sys.stdout` when Alembic is imported**, which escapes
  pytest's capture; `alembic_config` passes the current one.
- **`--doctest-modules` imports every module**, and Alembic's `env.py` runs the
  migrations when imported: pytest ignores it (`--ignore-glob`), and only Alembic runs it.
- **SQLAlchemy types `RowMapping` keys as text or columns**, so rows become plain
  `dict[str, object]` in the one query helper, and the row mapping stays free of
  SQLAlchemy types.
- **The official image's entrypoint runs a temporary server on its Unix socket first**:
  `make db-up` asks `pg_isready` over TCP, which only the final server answers.

## Key Decisions and Deviations From Plan

- **Guests and bots (scope change, Q005).** No CHECK constraint lists kinds or roles; the
  readers check them. The application layer is unchanged in this ticket and still defines
  a third kind from BG-21, which the unchanged contract suite stores (`BOB`); the schema
  adds nothing for it, and its removal from the application is left to a later ticket.
- **No `migrations/README` (W025 dropped).** The `migrate` module's docstring and the
  daily-workflow page explain how to write a revision.
- **`ci.yml` is unchanged.** CI runs the Makefile's targets, and the Makefile exports
  `TESTCONTAINERS_RYUK_DISABLED=true`; the test support also turns Ryuk off in code, so a
  run outside `make` cannot start it either. GitHub sets `CI=true`, which turns a missing
  Docker into failures (Q017).
- **Two existing tests changed, as the spec foresaw:** `test_package.py` now lists the
  database stack among the runtime dependencies, and `test_settings.py`'s example of an
  unknown variable is no longer `BG_DATABASE_URL`, which is now a setting.
- **`urllib3<2.8.1`** joins the workspace constraints: 2.8.1 (2026-12-15) was already
  locked through the docs group, but testcontainers' Docker client depends on it too.

## Validation Results

- Baseline before any change (`make test-backend`, `main` plus the new dependencies): 3,892
  passed in 54 s, the package test failing on the new dependencies as expected; backend
  coverage 100% (4,936 statements).
- K001: 863 server tests, ruff and mypy `--strict` clean. K002: the migration and
  availability tests pass; Alembic finds no difference between the migrated schema and
  the tables. K003: the contract suite passes unchanged on both stores (92 tests, 46 per
  store) at its first PostgreSQL run; 963 server tests; 17 import contracts kept, and a
  probe import of `sqlalchemy` in `api/` broke the new one, as it should (then reverted).
- Manual run: `make db-migrate` without `BG_DATABASE_URL` refuses (exit 255, "FAILED:
  BG_DATABASE_URL is not set…"); `make db-up`, `make db-migrate` twice (the second run
  changes nothing), `\dt` in `psql`; a guest, a match against the Random bot and its first
  game stored through the real use cases, then inspected with `psql` (the row's GNUBG IDs,
  three events, one command row spanning `seq` 2 to 3); `make db-down` removed it.
- K004, on a machine shared with other agents (load average 8 to 16):
  - `make check`: green in 190 s; backend 4,203 passed in 106 s, coverage 100% (5,581
    statements, 1,046 branches), engine 100%; frontend 1,316 tests; the contract is up to
    date.
  - `make test-backend` with Docker: 4,203 passed in 92 s, coverage 100%.
  - `make test-backend` without Docker (`DOCKER_HOST` at a missing socket, `CI` unset):
    4,129 passed, 74 skipped, each skip saying why; coverage 97.40%, above the 90% gate
    (the uncovered lines are the repositories', the unit of work's and the stage's
    database paths).
  - With `CI=true` and no Docker, the PostgreSQL tests fail ("PostgreSQL is not
    available for this test (…); CI is set, so the test fails instead of skipping").
  - The time PostgreSQL adds: the 156 tests that touch it take 9.2 s with Docker and
    0.5 s without (82 passed, 74 skipped), so about 9 s per test session, one container
    start (1.3 to 1.8 s once the image is pulled; the first pull adds about 10 s) included.
  - The codec's property: 1.1 s at the default profile (25 examples), 3.7 s at `ci`
    (100); about 3 minutes expected at night (5,000).
  - `make test-properties`: 4,203 passed in 245 s.
  - `make docs`: built with warnings as errors; the API reference has the new modules and
    leaves `migrations/` out.
  - `uv run lint-imports`: 17 contracts kept. `deptry` on the server: no issue.
  - `uv run pre-commit run --files` on the 44 created or changed files: every hook passed.
  - The server's wheel, built into a scratch folder, ships `migrations/` (`env.py`,
    `script.py.mako`, `versions/0001_baseline.py`).
- Fixed during K004: without Docker, Docker's client left its socket to the garbage
  collector, whose `ResourceWarning` failed a later test's teardown; the test support now
  collects it with that warning ignored (`_first_start`).
- Containers started: the scratch probes (label `backgammon-ai.purpose=probe`), one per
  test session (label `backgammon-ai.tests=postgres`) and `backgammon-ai-db` (`make
  db-up`); `docker ps -a` shows none of them left.
