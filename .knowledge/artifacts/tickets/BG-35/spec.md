# Spec: PostgreSQL repositories with SQLAlchemy and Alembic

**File:** `.knowledge/artifacts/tickets/BG-35/spec.md`
**Task ID:** BG-35
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-35-postgres-repositories`, uncommitted; Q005,
Q008 and Q017 are worth the owner's confirmation)

---

## Overview

- **Summary.** Give the server a durable store behind the ports BG-21 defined (ADR-009):
  - PostgreSQL 17 adapters, written with SQLAlchemy 2's asyncio API over psycopg 3, for
    `UnitOfWork`, `MatchRepository`, `UserRepository` and `SessionRepository`, in a new
    package `backgammon_server.infrastructure.postgres`;
  - an Alembic environment inside that package, a baseline revision that creates
    `users`, `sessions`, `matches`, `match_events` and `match_commands`, and a
    `backgammon-db` command behind `make db-migrate`;
  - a storage codec that writes the engine's events (with their type and a schema
    version) and `MatchState` snapshots as JSON, and reads them back equal;
  - BG-21's repository contract suite, unchanged, running against PostgreSQL 17 in a
    testcontainer, a fresh database per test, next to the in-memory store.
- **Problem.** Every match, guest and session lives in memory (BG-21 to BG-24): a restart
  loses them all, and FR-109's promise that dice are never drawn again holds only while
  the process lives. M3 needs the same ports backed by a database, without touching the
  use cases (ADR-002), and with proof that the in-memory fakes and the real store behave
  alike (Z303, blueprint Decision 9).
- **Scope change (2026-12-24).** The platform serves guests and bots only. A person is a
  guest behind BG-23's session cookie, and bots are users; outside AIs will connect
  through bot tokens later (BG-49 to BG-51). The schema therefore serves guests and bots:
  no table or column for anything else (Q005).
- **Goals.**
  - The application layer does not change: the adapters implement the ports as they are.
  - The contract suite passes on both stores without a changed or added test.
  - Conflicts behave as the ports promise and the in-memory store does: the first unit
    of work to commit wins, at the append or at the commit, and no SQLAlchemy error
    reaches the application.
  - Durable data has a stable, versioned format: events are immutable facts.

## Success Criteria

- **S001-ADR-009**: ADR-009 (persistence and repository contract tests) is written and
  accepted. It builds on BG-21 Q003, Q004 and Q019, and records the driver, the tables,
  how command ids stay unique, the expected-version concurrency, the unit of work's
  transaction, how events, snapshots and read models are stored, and how the tests get
  a database (AC 1).
- **S002-ADAPTERS**: PostgreSQL adapters implement `UnitOfWork`, `MatchRepository`,
  `UserRepository` and `SessionRepository`: one `AsyncSession` and one transaction per
  unit of work, rolled back unless committed (AC 2).
- **S003-BASELINE**: an Alembic baseline creates `users`, `sessions`, `matches` and
  `match_events`, plus `match_commands`; the log is unique on `(match_id, seq)`, and a
  command id is unique per match even when its command appends several events; the
  migration upgrades and downgrades in a test (AC 3).
- **S004-CONFLICTS**: unique violations become `DuplicateIdError`,
  `VersionConflictError` and `DuplicateCommandError`, at the append or at the commit, as
  the ports promise; no SQLAlchemy error reaches the application (AC 4).
- **S005-CODEC**: each engine event is stored as JSON with its type and a schema version,
  ready for upcasting, and each `MatchState` as JSON; both read back equal; GNU
  Backgammon's Position ID and Match ID are stored next to the snapshot (AC 5).
- **S006-CONTRACT-SUITE**: `server_stores.BACKENDS` gains a PostgreSQL backend, and the
  whole contract suite passes against PostgreSQL 17 in a testcontainer, each test on an
  empty database, without changing a test (AC 6).
- **S007-WITHOUT-DOCKER**: without Docker, local runs skip the PostgreSQL tests and say
  why; in CI a missing Docker fails the run (AC 7).
- **S008-DB-MIGRATE**: `make db-migrate` runs the migrations against `BG_DATABASE_URL`,
  and refuses with a clear message when it is unset (AC 8).
- **S009-BOUNDARIES**: import-linter and deptry agree: only `infrastructure/` (and, from
  BG-36, `main.py`) imports SQLAlchemy, Alembic or the driver; the application layer is
  unchanged (AC 9).
- **S010-GREEN-AND-DOCUMENTED**: reST docstrings; the adapters section of
  `architecture.md`, `AGENTS.md`'s quick reference and the daily-workflow page; `make
  check`, `make test-properties`, `make docs`, `uv run lint-imports` and `pre-commit` on
  every changed file pass; backend coverage at least 90% with PostgreSQL running (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-DEPENDENCIES**: `backgammon-server` depends on `sqlalchemy[asyncio]`, `alembic`
  and `psycopg[binary]`; the root dev group gains `testcontainers`. Every package, the
  transitive ones included, was released at least 14 days before 2026-12-24; younger
  releases are held back by bounds and constraints (Q002).
- **F002-SETTINGS**: `Settings.database_url` reads `BG_DATABASE_URL` as a secret: its value
  never appears in a `repr`, a log line or an error message (Q014).
- **F003-DATABASE-URL**: `postgres_url(text)` accepts `postgresql://`, `postgres://` and
  `postgresql+psycopg://` URLs and returns the psycopg URL; anything else is refused with
  `InvalidDatabaseUrlError`, whose message names the scheme but never the URL (Q014).
- **F004-POSTGRES-DATABASE**: `PostgresDatabase(url)` builds the async engine and its
  session factory; `unit_of_work()` opens a `PostgresUnitOfWork`, so the method is a
  `UnitOfWorkFactory`; `dispose()` closes the pool (Q003).
- **F005-TABLES**: SQLAlchemy Core tables describe the five tables of the baseline, with
  named constraints (M001 to M005).
- **F006-UNIT-OF-WORK**: a unit of work owns one `AsyncSession`. Its repositories stage
  every write and read the staged writes before the database; `commit()` writes all
  staged rows and commits, in one transaction, all or nothing; `rollback()` and leaving
  the block without a commit drop the stage and roll the transaction back (Q008, L001).
- **F007-USERS-AND-SESSIONS**: `add` refuses an id the unit of work can see, staged or
  committed, with `DuplicateIdError`, and the commit refuses one committed meanwhile;
  `get` returns the staged value, else the stored one, else `None`.
- **F008-MATCHES**: `add`, `get`, `update`, `append`, `events` and `command_events` keep
  the promises of `MatchRepository` (L002 to L004):
  - `append` refuses no events (`ValueError`), an unknown match (`MatchNotFoundError`),
    another expected version than the match's (`VersionConflictError`) and a command id
    the match has recorded (`DuplicateCommandError`), counting staged writes;
  - `events(after=…)` and `command_events` return the stored events, then the staged ones.
- **F009-CONFLICTS-AT-COMMIT**: a unique violation during the commit becomes the port's
  error by its constraint: `pk_users`, `pk_sessions` and `pk_matches` give
  `DuplicateIdError`, `pk_match_events` gives `VersionConflictError`, and
  `pk_match_commands` gives `DuplicateCommandError`; nothing of the unit of work is
  written (Q009, Q010).
- **F010-OTHER-FAILURES**: every other SQLAlchemy error becomes a `StorageError`, chained
  to its cause; statement parameters never appear in messages or logs (Q010).
- **F011-STORAGE-CODEC**: `encode_event` and `decode_event` turn each of the engine's 15
  event types into `(event_type, schema_version, payload)` and back; `encode_state` and
  `decode_state` do the same for `MatchState`. Decoding refuses an unknown type, an
  unknown schema version and a malformed value with `CodecError` (Q011).
- **F012-SNAPSHOTS**: a match's row stores its snapshot as JSON with the codec's schema
  version; a snapshot that cannot be read (another version, or a malformed value) is
  rebuilt by folding the match's log (Q012, L004).
- **F013-GNUBG-IDS**: each written row stores the Position ID of the game on the board and
  the Match ID of the state, as the engine encodes them; a state without a game has no
  Position ID, and an ID the format cannot hold is stored as `NULL` (Q012).
- **F014-MIGRATIONS**: an Alembic environment in the package with a baseline revision
  `0001` that creates the five tables and drops them on downgrade; the same commands can
  write their SQL instead of running it (`--sql`) without a database (Q015).
- **F015-DB-COMMAND**: the `backgammon-db` console script runs Alembic's commands on the
  server's migrations, against `BG_DATABASE_URL`. A command that needs a database refuses
  with a clear message when the variable is unset, and an invalid URL is refused without
  being echoed (Q015).
- **F016-MAKE-TARGETS**: `make db-migrate` (`backgammon-db upgrade head`), `make db-up`
  (a disposable PostgreSQL 17 on `127.0.0.1:55432`) and `make db-down`, each with a help
  line; the Makefile exports `TESTCONTAINERS_RYUK_DISABLED=true` (Q016, Q018).
- **F017-TEST-BACKEND**: `server_stores.BACKENDS` gains `PostgresBackend`: one container
  per test session, started on first use, a database per test created from a migrated
  template, the engine created inside the test's event loop (Q016).
- **F018-NO-DOCKER**: when the container cannot start, a local run skips the PostgreSQL
  tests with the reason, and a run where `CI` is set fails them (Q017).
- **F019-IMPORT-CONTRACT**: a new import-linter contract: the server's `api`,
  `application` and `contracts` modules import neither `sqlalchemy`, `alembic` nor
  `psycopg` (Q020).
- **F020-DOCS**: ADR-009; the adapters section and the ADR list of `architecture.md`;
  `AGENTS.md`; the daily-workflow page; the server's README; reST docstrings everywhere.

**Non-Functional Requirements**

- **N001-LAYERING**: ADR-002 holds: the application layer is unchanged; the database stack
  lives in `infrastructure/postgres/` (F019).
- **N002-TYPES**: mypy `--strict` on the new code and its tests; no `Any` in the source
  (PY109): rows and JSON are narrowed by checked readers (C005).
- **N003-HONEST-FAKES**: the same contract suite, unchanged, passes on both stores, so
  neither promises more than the other (Z303).
- **N004-SECURITY**: the database URL is never logged or echoed; statement parameters
  (session ids among them) are hidden from errors and logs; the development database
  listens on `127.0.0.1` only; containers get no host path and no Docker socket, and the
  testcontainers reaper (Ryuk), which mounts the socket, is off.
- **N005-SPEED**: PostgreSQL adds a few seconds to `make test-backend`: one container per
  session, a database per test copied from a template (Y411, Z305). The measured cost is
  recorded in the plan.
- **N006-COVERAGE**: the backend stays at least 90% with PostgreSQL running, aiming at
  100%; the coverage of a run without Docker is measured and recorded.
- **N007-IMMUTABLE-FACTS**: no code path updates or deletes a stored event; a new event
  shape gets a new schema version and an upcaster (ADR-004).
- **N008-DOCSTRINGS**: PY400 to PY405; `make docs` builds with warnings as errors.
- **N009-PORTABLE-SQL**: plain PostgreSQL 17, no extension, so a free managed PostgreSQL
  can host it later (blueprint, Risk 9).

**Dependencies**

- **D001-BG-21-PORTS**: the ports, values and errors of `application/` and the in-memory
  store, and the contract suite with its helpers (`server_stores`, `server_builders`).
- **D002-ENGINE**: the 15 events, `MatchState` and its parts, `MatchDecider.fold`,
  `encode_position_id`, `encode_match_id` and `get_variant`.
- **D003-PACKAGES**: SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10 and testcontainers
  4.15.0 with their dependencies (Q002).
- **D004-DOCKER**: Docker runs the `postgres:17.11` image for the tests and for `make
  db-up`; GitHub's Ubuntu runners have it, so CI needs no new service.
- **D005-SHARED-FILES**: the root `pyproject.toml` (a constraint, a dev dependency, an
  import contract, a pytest ignore), `Makefile`, `uv.lock`, `infrastructure/settings.py`,
  `tests/test_settings.py`, `tests/test_package.py`, `tests/server_stores.py`,
  `AGENTS.md`, `architecture.md`, the daily-workflow page and the server's README and
  `pyproject.toml`. BG-24, BG-32 and BG-26 are in flight: every edit is small and
  additive.
- **D006-DOWNSTREAM**: BG-36 wires `PostgresDatabase` into `main.py`, seeds the bots and
  adds the sweeper; BG-37 runs `postgres:17.11` and `backgammon-db upgrade head` in
  Compose; BG-44 adds its history read model and indexes in later revisions; BG-49 adds
  its token table.

**Edge Cases**

- **E001-RIVAL-UNCOMMITTED**: two units of work append at one version; neither waits for
  the other, and the first to commit wins.
- **E002-SAME-ID-TWICE**: the same id added twice in one unit of work is refused at the
  second `add`.
- **E003-MULTI-EVENT-COMMAND**: a command that appends several events records one command
  row; its id stays unique in the match.
- **E004-NO-COMMAND-ID**: events without a command id (`MatchCreated`) record no command
  row and never conflict.
- **E005-UNREADABLE-SNAPSHOT**: a snapshot of another schema version, or malformed, is
  rebuilt from the log; with no log to fold, `CodecError`.
- **E006-NO-GAME**: a state between games has no Position ID.
- **E007-OUT-OF-RANGE-IDS**: a state that GNU Backgammon's formats cannot hold (a match to
  40,000 points, a variant of 16 checkers) is stored with `NULL` IDs.
- **E008-UNREACHABLE-DATABASE**: `StorageError`, whose message holds neither the URL nor
  its password.
- **E009-INVALID-URL**: refused, naming the scheme and not the URL.
- **E010-NO-DOCKER**: skipped locally with the reason; failed in CI.
- **E011-AFTER-A-FAILED-COMMIT**: the unit of work is empty and can be used again.
- **E012-TIME-ZONES**: timestamps read back in UTC, whatever the server's time zone.
- **E013-BOOLEANS-ARE-NOT-INTEGERS**: the codec refuses `true` where it expects a number,
  and the reverse.
- **E014-UNKNOWN-TYPE-OR-VERSION**: an event type or schema version the codec does not
  know is refused, naming both.
- **E015-EMPTY-APPEND**: `ValueError`, before the database is asked anything.

**Out of Scope**

- Wiring the database into `main.py`, seeding the built-in bots there, the startup
  sweeper, the restart test and the health check of the database (BG-36).
- Compose services, the image's migration command and `.env.example` (BG-37).
- Bot tokens and their table (BG-49); the history read model and its indexes (BG-44).
- Removing BG-21's third user kind and the bot-owner role from the application, its
  builders and its tests (a later ticket; see Q005).
- Upcasters: every type is at version 1, so none exists yet.
- Deleting data, more than one server instance, `LISTEN`/`NOTIFY`.

## Technical Approach

- **Strategy.** Test-first (Y415), inside out:
  1. the packages, the settings and the URL;
  2. the checked readers and the storage codec, which need no database;
  3. the tables, the baseline revision, the Alembic environment and the `backgammon-db`
     command, with the offline SQL tests;
  4. the test support: the container, the template database, the skip-or-fail rule;
  5. the unit of work and the repositories, driven by the contract suite on PostgreSQL;
  6. the PostgreSQL-only tests: migrations, schema, races, snapshots;
  7. the import contract, the Makefile and the docs.
- **SQLAlchemy Core, not the ORM.** The application's values are frozen, slotted
  dataclasses holding engine values; the ORM would need mutable mapped classes and an
  identity map the use cases never use. Core tables, explicit statements and two small
  mapping modules (`rows`, `codec`) are the data mapper (Y233, Y114).
- **Staged writes.** The unit of work keeps its writes until the commit, then sends them
  in one transaction (Fowler's Unit of Work). PostgreSQL's unique indexes make a writer
  wait for an earlier, uncommitted writer of the same key; staging keeps that wait out of
  the unit of work's lifetime, so the first unit of work to commit wins, as the in-memory
  store and the contract suite require (Q008).
- **Technology.** SQLAlchemy 2.1 (asyncio, Core), psycopg 3.3 (sync and async), Alembic
  1.20, testcontainers 4.15, PostgreSQL 17.11.
- **Integration points.**
  - New: `backend/server/src/backgammon_server/infrastructure/postgres/` (the package and
    its `migrations/`), `backend/server/tests/server_postgres.py`,
    `backend/server/tests/conftest.py` and the `test_postgres_*` and `test_storage_*`
    test modules.
  - Changed: the files of D005.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (adapters behind the application's ports;
  only infrastructure and the composition root know the database)
- `ADR-004 - Event-sourced match decider` (the append-only log, snapshots as mementos,
  read models in the events' transaction)
- `ADR-005 - Real-time protocol` (conflicts end as duplicates or `STALE_TURN`; one server
  instance)
- `ADR-009 - Persistence and repository contract tests` (new, accepted with this ticket)

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y233-REPOSITORY-PATTERN and Y114-ADAPTER-PATTERN: the repositories adapt SQL rows to
    the application's values behind the BG-21 ports.
  - Y235-EVENT-SOURCING and Y228-MEMENTO-PATTERN: an append-only log, snapshots that are
    caches rebuilt from it.
  - Y104-DEPENDENCY-INVERSION and Y103-DEPENDENCY-INJECTION: the use cases see ports;
    `PostgresDatabase.unit_of_work` is handed to them as a factory (BG-36).
  - Y406-INTEGRATION-TESTS, Y404-PARAMETRIZE, Y414-PROPERTY-TESTING, Y411-FAST-TESTS,
    Y415-TDD.
- **Anti-patterns avoided:**
  - Z303-OVER-MOCKING: a real PostgreSQL in the tests, and the contract suite keeps the
    fakes honest.
  - Z200-LEAKY-ABSTRACTION: no row, session or SQLAlchemy error leaves `infrastructure/`.
  - Z305-SLOW-TESTS: one container per session, a template database.
  - Z113-SPECULATIVE-GENERALITY: no table, column or index until a ticket reads it; no
    upcaster until an event changes shape.
- **Python:** PY102-USE-PROTOCOLS (the adapters satisfy the ports structurally),
  PY105-NEWTYPE, PY109-AVOID-ANY, PY118-STRICT-MODE, PY301-FROZEN-DATACLASSES,
  PY400 to PY405, PY501-EXCEPTION-HIERARCHY, PY502-RAISE-FROM,
  PY503-CONTEXT-MANAGERS, PY505-FINALLY-CLEANUP, PY507-CUSTOM-EXCEPTIONS,
  PY508-EXCEPTION-ARGS.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC (the ports stay async; the
  codec and the readers are sync and pure), PZ201-GLOBAL-STATE (the test container is
  the only session-wide object, owned by a fixture).

## Detailed Component Design

- **C001-PACKAGES**: `backend/server/pyproject.toml` gains the three runtime dependencies
  and the `backgammon-db` script; the root `pyproject.toml` gains `testcontainers` in the
  dev group and `urllib3<2.8.1` among the constraints (Q002).

- **C002-SETTINGS**: `infrastructure/settings.py` gains `database_url: SecretStr | None`
  (`BG_DATABASE_URL`). Validation is left to C003, so a bad URL is never echoed by the
  settings' error messages.

- **C003-DATABASE**: `infrastructure/postgres/database.py`.
  - **A001-POSTGRES-URL**: `postgres_url(text: str) -> URL` (Q014).
  - **A002-POSTGRES-DATABASE**: `PostgresDatabase(url: str)`;
    `def unit_of_work(self) -> PostgresUnitOfWork`; `async def dispose(self) -> None`.
    The engine is `create_async_engine(postgres_url(url), hide_parameters=True,
    pool_pre_ping=True)`; the factory is `async_sessionmaker(engine,
    expire_on_commit=False, autoflush=False)`.
  - Errors: `InvalidDatabaseUrlError(ValueError)`.

- **C004-TABLES**: `infrastructure/postgres/tables.py`: `metadata` (with a naming
  convention: `pk_<table>`, `fk_<table>_<column>_<referred table>`,
  `ck_<table>_<name>`) and the tables `users`, `sessions`, `matches`, `match_events` and
  `match_commands` (M001 to M005). Alembic's environment uses `metadata` for
  autogeneration, and a test compares it with the migrated schema (I003).

- **C005-READERS**: `infrastructure/postgres/readers.py`: `CodecError(ValueError)` and the
  checked reads that narrow stored values from `object`: `field`, `as_object`,
  `as_sequence`, `as_text`, `as_optional_text`, `as_int`, `as_bool`, `as_moment` and
  `as_member` (an enum member by its value). Each names where the value was read (`"the
  snapshot.game.dice[1]"`) in its message, and the type it found rather than the value.
  `as_int` refuses booleans; `as_moment` refuses naive times and returns UTC.

- **C006-CODEC**: `infrastructure/postgres/codec.py` (Q011, M006, M007).
  - **A003-ENCODE-EVENT**: `encode_event(event: Event) -> EncodedEvent`.
  - **A004-DECODE-EVENT**: `decode_event(event_type: str, schema_version: int, payload:
    object) -> Event`.
  - **A005-ENCODE-STATE**: `encode_state(state: MatchState) -> JsonObject`.
  - **A006-DECODE-STATE**: `decode_state(data: object) -> MatchState`.
  - **A007-GNUBG-IDS**: `gnubg_ids(state: MatchState) -> GnubgIds` (a frozen pair of
    optional strings: `position_id`, `match_id`).
  - `EVENT_SCHEMA_VERSIONS: Mapping[str, int]` (every type at 1) and
    `SNAPSHOT_SCHEMA_VERSION = 1`.
  - Engine errors raised while rebuilding a value become `CodecError`, chained.
  - **Follows:** PY302 (pure), PY105. **Avoids:** Z113 (no upcaster yet).

- **C007-ROWS**: `infrastructure/postgres/rows.py`: the mapping between the application's
  values and the tables' rows: `user_row` and `user_of`, `session_row` and `session_of`,
  `match_row`, `snapshot_of` (the snapshot, or `None` when it cannot be read) and
  `record_of`, `event_row` and `recorded_event_of`, `command_row`.

- **C008-ERRORS**: `infrastructure/postgres/errors.py`.
  - `StorageError(Exception)`: the database failed in a way the ports do not name.
  - **A008-STORAGE-ERRORS**: `storage_errors()`, a context manager that turns
    SQLAlchemy's errors into the ports' errors or `StorageError` (L005).
  - **Follows:** PY501, PY502, PY503.

- **C009-STAGE**: `infrastructure/postgres/stage.py`: `Stage`, the writes of a unit of
  work not committed yet (users, sessions, new and updated match rows, appends), and
  `StagedAppend(match_id, cmd_id, events)`.

- **C010-REPOSITORIES**: `infrastructure/postgres/repositories.py`:
  `PostgresUserRepository`, `PostgresSessionRepository` and `PostgresMatchRepository`,
  each over the unit of work's `AsyncSession` and `Stage`.
  - **A009-USER-REPOSITORY**, **A010-SESSION-REPOSITORY**, **A011-MATCH-REPOSITORY**: the
    port signatures of BG-21's A013 to A015, unchanged.

- **C011-UNIT-OF-WORK**: `infrastructure/postgres/unit_of_work.py`:
  **A012-POSTGRES-UNIT-OF-WORK** `PostgresUnitOfWork(sessions:
  async_sessionmaker[AsyncSession])` with the properties `matches`, `users` and
  `sessions`, `commit`, `rollback`, `__aenter__` and `__aexit__` (L001, L003).

- **C012-MIGRATIONS**: `infrastructure/postgres/migrations/` (Alembic's script
  directory, a plain directory without `__init__.py`): `env.py`, `script.py.mako` and
  `versions/0001_baseline.py`; and `infrastructure/postgres/migrate.py`:
  - **A013-ALEMBIC-CONFIG**: `alembic_config(database_url: URL | None = None) -> Config`:
    the script location `backgammon_server.infrastructure.postgres:migrations`, the URL in
    `config.attributes`;
  - **A014-BACKGAMMON-DB**: `main(argv: Sequence[str] | None = None, *, environ:
    Mapping[str, str] | None = None) -> None`, the console script `backgammon-db`.

- **C013-TEST-SUPPORT**: in `backend/server/tests/`:
  - `server_postgres.py`: `POSTGRES_IMAGE = "postgres:17.11"`, `in_ci(environ)`,
    `unavailable(reason, environ)` (skip or fail), `start_container()`, and
    `PostgresServer(start=start_container, environ=None)`: `database(*, migrated=True)
    -> str`, `drop(url)`, `stop()`; `POSTGRES`, the session's server (L006). The
    injected `start` lets U014 test the rule with a Docker that fails;
  - `server_stores.py`: `PostgresBackend` joins `BACKENDS`;
  - `conftest.py`: a session fixture that stops the container, and the `database_url`
    and `empty_database_url` fixtures.

- **C014-TOOLING**: the `Makefile` targets of F016; the import contract of F019; pytest's
  `--ignore-glob=*/migrations/env.py`, since only Alembic may run that file (Q015).

**Algorithms**

- **L001-STAGED-UNIT-OF-WORK**:
  - Opening a unit of work creates an `AsyncSession` and an empty `Stage`; no connection
    is taken until the first statement.
  - Reads run in the session's transaction (READ COMMITTED), and look at the stage first.
  - Writes are checked against what the unit of work sees (the stage and the database)
    and staged; nothing is written before the commit.
  - `commit()` writes the stage (L003) and commits; on any failure it rolls back, empties
    the stage and raises; on success it empties the stage.
  - `rollback()` empties the stage and rolls the session back; `__aexit__` rolls back and
    closes the session, returning its connection to the pool.
- **L002-APPEND**:
  1. no events: `ValueError`;
  2. the match is neither staged nor stored: `MatchNotFoundError`;
  3. the version is the last staged `seq` of the match, else `max(seq)` in the database,
     else 0; another `expected_version` raises `VersionConflictError`;
  4. a command id staged for the match, or stored in `match_commands`, raises
     `DuplicateCommandError`;
  5. the events are numbered from `expected_version + 1` and staged as one
     `StagedAppend`, which is returned as `RecordedEvent`s.
- **L003-WRITE-THE-STAGE**: in the session's transaction, in this order, one statement per
  table and only for tables with staged rows: insert the users, the sessions and the new
  matches; update each changed match; insert the command rows (one per append that has a
  command id: its first and last `seq`); insert the events. Then commit. The primary keys
  refuse what was committed meanwhile; a command id raced by another unit of work is
  refused by `pk_match_commands` before its events reach `pk_match_events`.
- **L004-LOAD-A-ROW**: the staged row if any; else the stored row; its snapshot is decoded
  when its schema version is the codec's and it reads cleanly; otherwise the match's
  events (stored, then staged) are folded from the start, and the record's version is
  the last `seq`. A row with an unreadable snapshot and no events raises `CodecError`.
- **L005-ERROR-MAPPING**: `IntegrityError` whose cause is psycopg's `UniqueViolation`:
  the constraint's name picks the port's error (F009); any other `IntegrityError`, and
  any other `SQLAlchemyError`, gives `StorageError` with the original error's class and
  message, chained.
- **L006-TEST-DATABASES**: on first use, start `postgres:17.11` (testcontainers, Ryuk
  off, labelled, auto-removed, `fsync=off`), create the database `migrated_template`
  and upgrade it to head with `alembic_config`; then each test creates `test_<n>` from the
  template (about 10 ms) and drops it `WITH (FORCE)` after (about 5 ms). A failure to start
  is remembered, so later tests skip (or fail) at once with the same reason.

## Data Model

- **M001-USERS**: `users(id text PRIMARY KEY, kind text NOT NULL, display_name text NOT
  NULL, roles text[] NOT NULL, owner_id text NULL, created_at timestamptz NOT NULL)`.
  Kinds and roles are the application's enum values, checked when read (Q005).
- **M002-SESSIONS**: `sessions(id text PRIMARY KEY, user_id text NOT NULL, created_at
  timestamptz NOT NULL, expires_at timestamptz NOT NULL)`.
  - **V001-SESSION-WINDOW**: `ck_sessions_window`: `expires_at > created_at`.
- **M003-MATCHES**: `matches(id text PRIMARY KEY, white_user_id text NOT NULL,
  black_user_id text NOT NULL, version integer NOT NULL, snapshot jsonb NOT NULL,
  snapshot_schema_version integer NOT NULL, gnubg_position_id text NULL, gnubg_match_id
  text NULL, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL)`.
  - **V002-MATCH-VERSION**: `ck_matches_version`: `version >= 1`.
- **M004-MATCH-EVENTS**: `match_events(match_id text NOT NULL REFERENCES matches, seq
  integer NOT NULL, event_type text NOT NULL, schema_version integer NOT NULL, payload
  jsonb NOT NULL, cmd_id text NULL, recorded_at timestamptz NOT NULL, PRIMARY KEY
  (match_id, seq))`.
  - **V003-EVENT-SEQ**: `ck_match_events_seq`: `seq >= 1`; `ck_match_events_schema_version`:
    `schema_version >= 1`.
- **M005-MATCH-COMMANDS**: `match_commands(match_id text NOT NULL REFERENCES matches,
  cmd_id text NOT NULL, first_seq integer NOT NULL, last_seq integer NOT NULL, PRIMARY
  KEY (match_id, cmd_id))`: one row per command that recorded events.
  - **V004-COMMAND-SEQS**: `ck_match_commands_seqs`: `first_seq >= 1 AND last_seq >=
    first_seq`.
- **M006-EVENT-PAYLOADS** (schema version 1 of every type; sides, levels and Crawford
  statuses as their enum values; dice as `[first, second]`):

  | `event_type` | `payload` |
  |---|---|
  | `MatchCreated` | `{"settings": SETTINGS, "white": seat, "black": seat}` |
  | `GameStarted` | `{"number": n, "score": {"white": n, "black": n}, "crawford": status}` |
  | `OpeningRolled` | `{"dice": [a, b], "opener": side or null}` |
  | `DiceRolled` | `{"side": side, "dice": [a, b]}` |
  | `PlayMade` | `{"side": side, "play": [{"from": p, "to": p, "die": d, "hit": bool}, …]}` |
  | `TurnPassed`, `CubeOffered`, `CubeTaken`, `CubeDropped`, `ResignAccepted`, `ResignRejected`, `MatchForfeited` | `{"side": side}` |
  | `ResignOffered` | `{"side": side, "level": level}` |
  | `GameWon` | `{"winner": side, "level": level, "points": n}` |
  | `MatchWon` | `{"winner": side}` |

  `SETTINGS` is `{"length": n or null, "crawford": bool, "jacoby": bool, "max_cube": n,
  "variant": name}`.
- **M007-SNAPSHOT** (schema version 1): `{"settings": SETTINGS, "phase": phase, "score":
  {"white": n, "black": n}, "game": GAME or null, "game_number": n, "crawford": status,
  "resignation": level or null, "winner": side or null}`, where `GAME` is `{"board":
  {"white": [26 counts], "black": [26 counts], "variant": name}, "turn": side, "cube":
  {"value": n, "owner": side or null}, "dice": [a, b] or null}`.
- **M008-ENCODED-EVENT**: `EncodedEvent(event_type: str, schema_version: int, payload:
  JsonObject)`, frozen; `GnubgIds(position_id: str | None, match_id: str | None)`,
  frozen.
  - **V005-KNOWN-SHAPES**: decoding accepts exactly the shapes above, with no missing
    and no unexpected type; extra keys are ignored.
- **Immutability.** Rows are written by inserts; only `matches` rows are updated (their
  snapshot, version and times); nothing is deleted. **Follows:** Y235, Y228, PY301.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SETTINGS**: `BG_DATABASE_URL` is read as a secret, absent when unset or empty, and
  hidden from `repr`; `test_unknown_bg_variables_and_other_variables_are_ignored` takes
  another unknown variable as its example (F002).
- **U002-DATABASE-URL**: the three accepted schemes become the psycopg URL with the same
  user, password, host, port, database and query; other schemes, other drivers and
  unparsable text are refused, and the message holds neither the URL nor the password
  (F003, E009).
- **U003-READERS**: each reader accepts its type and refuses the others, booleans for
  integers included, naming the place; `as_moment` refuses naive times and returns UTC
  (C005, E012, E013).
- **U004-CODEC-EVENTS**: every event of `every_event()` encodes and decodes equal through
  `json.dumps` and `json.loads`; its type and version are the table's (F011).
- **U005-CODEC-STATES**: every state of `states_of_every_phase()` round-trips the same way
  (F011, T001).
- **U006-CODEC-FORMAT**: the exact JSON of one value of each event type and of two
  snapshots is pinned, so that a change of format fails until it gets a new version (M006,
  M007, N007).
- **U007-CODEC-REFUSALS**: an unknown type, an unknown version, a missing key, a wrong
  type, an unknown enum value, a die of 7, an unknown variant and a value the engine
  refuses (a board of 14 checkers) each raise `CodecError` naming the place (V005, E013,
  E014).
- **U008-CODEC-PROPERTY**: Hypothesis walks through matches of every kind of settings;
  every event and every state of the walk round-trips (Q021, Y414).
- **U009-GNUBG-IDS**: the starting position's IDs; no Position ID between games; `NULL`
  for a 40,000-point match and for a variant of 16 checkers (F013, E006, E007).
- **U010-ROWS**: users, sessions, records and events map to rows and back; a snapshot of
  another schema version or malformed gives `None`; kinds and roles the application does
  not know are refused (C007).
- **U011-ERROR-MAPPING**: each named unique violation gives its port error; another
  constraint, another integrity error and another SQLAlchemy error give `StorageError`,
  chained; an unreachable database raises `StorageError` without its password (F009,
  F010, E008).
- **U012-DB-COMMAND-OFFLINE**: `backgammon-db upgrade head --sql` writes the baseline's
  DDL and `downgrade 0001:base --sql` its drops, without a database or
  `BG_DATABASE_URL`; `upgrade head` without `BG_DATABASE_URL` fails naming it; an invalid
  URL is refused unechoed; no command is a usage error (F014, F015).
- **U013-PACKAGE**: the runtime dependencies are the engine, AI, protocol, web and
  database packages; `backgammon-db` is installed; the migrations ship in the package
  (C001, C012).
- **U014-NO-DOCKER-RULE**: `unavailable` skips when `CI` is unset, empty or false, and fails
  otherwise, with the reason in both messages (F018, E010).

**Integration Test Scenarios**

- **I001-CONTRACT-SUITE-ON-POSTGRES**: BG-21's suite, unchanged, on the PostgreSQL backend
  (S006, F006 to F009, E001, E002, E004, E011, E015).
- **I002-MIGRATION-UP-AND-DOWN**: on an empty database, `upgrade head` creates exactly the
  five tables and records revision `0001`; `downgrade base` leaves none of them; a second
  `upgrade head` works; `backgammon-db` does the same with `BG_DATABASE_URL` (S003, S008,
  F014, F015).
- **I003-SCHEMA-MATCHES-THE-TABLES**: after `upgrade head`, Alembic's comparison of the
  database with `metadata` finds no difference (C004).
- **I004-RACES**: two units of work after one version commit at the same time, with
  different command ids and with the same one; in every round exactly one commits, the
  other gets a `ConflictError` (the command's own id gives `DuplicateCommandError`), and
  the log holds the winner only; a race of several writers ends the same way (Q019,
  E001).
- **I005-SCHEMA-CONSTRAINTS**: through SQL, a second row for `(match_id, seq)` or for
  `(match_id, cmd_id)` is refused, so a command of several events can be stored once;
  events and commands of an unknown match, and rows that break V001 to V004, are refused
  (S003, E003).
- **I006-STORED-ROWS**: a match written through the repositories shows, in SQL, the JSON of
  M006 and M007, the schema versions, the GNUBG IDs, and one command row per command; users
  of every kind and role the application defines, and timestamps in another zone, read
  back equal (F012, F013, E012).
- **I007-SNAPSHOT-REBUILD**: a snapshot of another schema version, or malformed, is
  rebuilt from the log, staged events included; without events, `CodecError` (F012, E005).
- **I008-PARAMETERS-HIDDEN**: a statement that fails on a value (a text holding a NUL
  character, here a session id) raises `StorageError`, and neither it nor its cause shows
  the value (N004).
- **I009-TEMPLATE-REVISION**: a revision generated from `script.py.mako` into a copy of the
  script directory follows the baseline and compiles (C012).
- **I010-FULL-VALIDATION**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass; the
  containers started are gone afterwards (S009, S010).

**Test Data Requirements**

- **T001-ROUND-TRIP-VALUES**: `server_stores.every_event()` (all 15 types) and
  `states_of_every_phase()` (12 states), already used by the contract suite.
- **T002-MATCH-WALKS**: random walks through matches of 1, 3 and 5 points and money
  sessions, built with the engine's decider and the engine tests' dice strategy.
- **T003-PINNED-JSON**: the expected JSON of each event type and of a snapshot between
  games and in a game with dice and an owned cube.
- **T004-CONTAINER**: `postgres:17.11`, user, password and database `backgammon`,
  `fsync`, `synchronous_commit` and `full_page_writes` off.
- **T005-UNREACHABLE-URL**: a URL on `127.0.0.1` at a port just released by the test,
  with a recognisable password.

## Risk Assessment

- **R001-STAGING-DRIFT**: the stage's overlay could disagree with the database (a read that
  forgets staged rows). Impact high, probability low. Mitigation: the contract suite reads
  through every path on both stores; the stage mirrors the in-memory store's rules.
- **R002-DOCKER-IN-CI**: a runner without Docker would silently skip PostgreSQL. Impact
  high, probability low. Mitigation: `CI` turns skips into failures (Q017).
- **R003-TEST-TIME**: per-test databases could slow the suite. Impact medium, probability
  low. Mitigation: a template database; the cost is measured (N005).
- **R004-LEFTOVER-CONTAINERS**: with Ryuk off, a killed test run leaves its container
  running. Impact low. Mitigation: the container is labelled `backgammon-ai.tests` and
  auto-removed when stopped; the daily-workflow page shows how to stop it.
- **R005-FORMAT-FREEZE**: a careless change to the codec would make old events unreadable.
  Impact high, probability medium. Mitigation: the pinned formats (U006) and the
  per-type schema versions.
- **R006-WARNINGS-AS-ERRORS**: pytest turns warnings into errors; a driver or library
  warning would fail the suite. Impact medium, probability medium. Mitigation: no
  deprecated testcontainers module; every engine, session and connection is closed.
- **R007-PARALLEL-SHARED-FILES**: BG-24, BG-32 and BG-26 edit shared files. Impact medium,
  probability high. Mitigation: additive edits only, listed in the plan; `uv.lock` is
  regenerated by `uv lock` after a rebase.
- **R008-SESSION-IDS-AT-REST**: guest session ids are stored as issued, so a leaked table
  would open guest sessions. Impact low (guests only), probability low. Mitigation:
  statement parameters are hidden from logs; hashing the stored ids is a later decision.

## Open Questions

Every question below is decided for this ticket; the decisions are recorded so that
BG-36, BG-37, BG-44 and BG-49 can rely on them.

### Q001-DRIVER
**Question:** asyncpg or psycopg 3?

**Decision:** psycopg 3 (`psycopg[binary]`), through SQLAlchemy's `postgresql+psycopg`
dialect, for both the async adapters and the synchronous Alembic environment.

**Rationale:** one driver serves the async engine, the migrations and the tests'
administration (creating databases), where asyncpg would need an async Alembic
environment and a second path for synchronous work. psycopg's errors carry PostgreSQL's
diagnostics, the constraint's name included, which the error mapping uses. The binary
extra brings its own libpq, so neither a developer's machine nor the image needs one.
asyncpg is faster, which this workload does not need.

**Impact:** URLs are normalised to `postgresql+psycopg://`; BG-37's image needs no system
library.

### Q002-PACKAGES
**Question:** Which versions, and what holds back the younger releases?

**Decision:** SQLAlchemy 2.1.10 (2026-12-04) with greenlet 3.5.6 (2026-09-14); Alembic
1.20.1 (2026-10-22) with Mako 1.4.3 (2026-09-22) and MarkupSafe 3.0.4 (2026-10-02);
psycopg and psycopg-binary 3.3.10 (2026-12-08), tzdata 2026.6 (2026-10-28, Windows
only); testcontainers 4.15.0 (2026-07-24) with docker 7.2.0 (2026-07-09), wrapt 2.5.2
(2026-10-29), python-dotenv 1.2.4 (2026-10-01) and pywin32 312 (2026-06-04, Windows
only). requests 2.34.2, certifi 2026.11.20, charset-normalizer 3.5.3, idna 3.22 and
typing-extensions 4.16.0 were already locked. psycopg 3.3.11, testcontainers 4.16.0 and
urllib3 2.8.1 (2026-12-15, already locked through the docs) are younger than two weeks:
`psycopg[binary]>=3.3.10,<3.3.11`, `testcontainers>=4.15.0,<4.16` and the workspace
constraint `urllib3<2.8.1` (which brings urllib3 back to 2.8.0, 2026-09-15) hold them
back, for Dependabot to widen.

**Rationale:** the project's rule: every new dependency, transitive ones included, two
weeks old. Dates are PyPI's upload times, as `uv.lock` records them.

**Impact:** the image runs `postgres:17.11` (built 2026-11-05, index digest
`sha256:ff87138949ad9a46f32ff23bd6852b52ce024a13dffe9b4087be98292cdd3b4f`); 17.12's image
dates from 2026-12-19.

### Q003-MODULE-LAYOUT
**Question:** Where do the adapters and the migrations live?

**Decision:** a package `backgammon_server.infrastructure.postgres` of small modules
(`readers`, `codec`, `tables`, `rows`, `errors`, `stage`, `repositories`,
`unit_of_work`, `database`, `migrate`) and Alembic's script directory `migrations/` inside
it, with `env.py`, `script.py.mako` and `versions/0001_baseline.py`. No `alembic.ini`:
the configuration is built in code. The package exports `PostgresDatabase`,
`PostgresUnitOfWork`, the three repositories, `postgres_url`, `StorageError`,
`CodecError` and `InvalidDatabaseUrlError`.

**Rationale:** the ticket's "database package"; one module per concern keeps each
reviewable (Y100); shipping the migrations inside the package puts them in every
installation, BG-37's image included, with the command that runs them.

**Impact:** BG-36 imports `PostgresDatabase` in `main.py`; later revisions go to
`migrations/versions/`.

### Q004-SCHEMA
**Question:** Which tables and columns does the baseline create, with which types?

**Decision:** M001 to M005: `text` ids, `timestamptz` times, `jsonb` snapshots and
payloads, `integer` versions and sequence numbers, `text[]` roles. Constraints are named
by a convention (`pk_`, `fk_`, `ck_`) so that errors can be mapped and Alembic's
comparisons stay stable. CHECK constraints repeat only the invariants of the values
themselves (V001 to V004). No index beyond the primary keys: later tickets add the
indexes their queries need.

**Rationale:** user and match ids are UUIDs in production but readable ids in the tests
and for the built-in bots (`bot-random`), so `text`; JSON keeps the engine's shapes out of
the schema (Q011).

**Impact:** BG-36 may add a column that its unfinished-match query needs, derived from
the snapshot; BG-44 adds its read model.

### Q005-GUESTS-AND-BOTS
**Question:** What does the schema store about users, after the scope change of
2026-12-24?

**Decision:** guests and bots, as `users` rows; sessions for guests; nothing else: no
identity, credential or contact table or column. `kind` and `roles` hold the
application's enum values as text, without a CHECK constraint; the readers refuse a
value the application does not define. `owner_id` stays, because BG-21's `User` has it
and the store must give back what it was given.

**Rationale:** the scope change keeps guests and bots only. The application layer is
unchanged in this ticket, and its `UserKind` still has a third member from BG-21, which
the unchanged contract suite stores (`BOB`); a CHECK limited to guests and bots would
fail that suite, and one listing the third kind would build for it. Leaving the enums to
the application also means that dropping a member later needs no migration.

**Impact:** removing the third kind and the bot-owner role from the application, its
builders and its tests is a ticket of its own; BG-49's token table will reference
`users`.

### Q006-REFERENCES
**Question:** Which foreign keys does the schema declare?

**Decision:** `match_events.match_id` and `match_commands.match_id` reference `matches`.
Nothing references `users`: neither the seats, nor the sessions, nor a bot's owner.

**Rationale:** the store enforces what the ports promise, no more and no less (Z303). The
ports let a session or a seat name a user that is not stored (BG-21 F005 and Q013 answer
it with `SessionNotFoundError` and `UserNotFoundError`), the in-memory store accepts it,
and the contract suite stores sessions and matches for users it never adds. Within a
match, the log and its commands belong to the row, which the append checks anyway.

**Impact:** the application keeps creating users before their sessions and matches, as
it does; a foreign key to `users` comes with a port change through a spec.

### Q007-COMMAND-IDS
**Question:** How is a command id unique per match when its command appends several
events?

**Decision:** a `match_commands` table, keyed by `(match_id, cmd_id)`, with one row per
command that recorded events: its `first_seq` and `last_seq`. Each event keeps its
`cmd_id` too. `command_events` reads the command's range of the log.

**Rationale:** the blueprint's unique `(match_id, cmd_id)` on `match_events` cannot hold
when a command appends `PlayMade` and then `GameWon`. A partial unique index on the first
event of a command would need a flag column and a second index on the largest table; the
commands table is small, and its range reads the log through its primary key.

**Impact:** a duplicate costs one primary-key lookup; BG-44 can read a command's events
the same way.

### Q008-UNIT-OF-WORK
**Question:** What is the transaction boundary of a unit of work, and when are rows
written?

**Decision:** one `AsyncSession` per unit of work, in READ COMMITTED. Writes are staged
in the unit of work and sent at the commit, in one transaction, then committed (L001,
L003). Reads see the stage first, then the database.

**Rationale:** PostgreSQL makes a writer wait for an earlier, uncommitted writer of the
same key, and the earlier writer's fate decides; the ports and the in-memory store say
the first unit of work to commit wins, and the contract suite checks it within one task,
where a wait would never end. Deferrable constraints do not help: their check at the
commit waits for the uncommitted writer too. Staging is Fowler's Unit of Work: the
transaction holds write locks only while it commits, never while a use case decides.

**Impact:** a unit of work holds a connection only while it reads or commits; BG-44's
read model joins the same stage and commit.

### Q009-OPTIMISTIC-CONCURRENCY
**Question:** How is the expected version enforced?

**Decision:** twice. At the append, against the version the unit of work sees (staged or
committed). At the commit, by the primary key `(match_id, seq)`: a log is numbered without
gaps, so any rival commit after the expected version holds the first staged `seq`. The
commands are written before the events, so two units of work that raced with the same
command id end with `DuplicateCommandError`; with different ids, with
`VersionConflictError`.

**Rationale:** no version column to keep in step, no lock taken while deciding; the
database's own uniqueness is the final judge. `HandleTurnCommand` answers both errors by
running the command once more (BG-21 Q007).

**Impact:** a conflict costs one rerun of a unit of work; single-writer match sessions
(BG-22) make them rare.

### Q010-ERROR-MAPPING
**Question:** How do database errors reach the application?

**Decision:** L005. Unique violations become the ports' errors by constraint name; every
other SQLAlchemy error becomes `StorageError`, an infrastructure error chained to its
cause. The engine hides statement parameters (`hide_parameters=True`).

**Rationale:** the application catches only the ports' errors; anything else is a failure
the delivery layer answers with `INTERNAL_ERROR` and logs, and its parameters may hold
session ids.

**Impact:** BG-36's health check can treat `StorageError` as "the database does not
answer".

### Q011-STORAGE-CODEC
**Question:** How are events and states stored?

**Decision:** as JSON (`jsonb`) in explicit shapes (M006, M007), written and read by
hand-written functions rather than derived from the engine's field names. Each event row
holds its type (the engine class's name) and a schema version per type, all at 1. A
decoder accepts only the current version of a type; when a type changes shape, its
version goes up and an upcaster turns the older payloads into the new shape as they are
read; stored events are never rewritten.

**Rationale:** the stored format is a contract that outlives the code: renaming a field
in the engine must not change what old rows mean. Readable JSON also lets a developer
inspect a match with `psql`.

**Impact:** a change to an event's shape needs a new version, an upcaster and a new
pinned test (U006).

### Q012-SNAPSHOTS
**Question:** How are snapshots stored, and what if one cannot be read?

**Decision:** the snapshot is `matches.snapshot` (`jsonb`) with
`snapshot_schema_version`; it is written with every row. One that cannot be read is
rebuilt by folding the match's whole log, and the record's version is then the last
`seq`; the row is not rewritten by the read. GNU Backgammon's Position ID and Match ID
are stored next to it, derived from the state on every write, `NULL` when there is no
game or the format cannot hold the value.

**Rationale:** snapshots are caches (ADR-004): they need no upcaster, only a rebuild. The
IDs help debugging and later imports, and cost nothing to keep.

**Impact:** a new snapshot format only bumps `SNAPSHOT_SCHEMA_VERSION`; old rows heal at
their next write.

### Q013-READ-MODELS
**Question:** Where do read models live?

**Decision:** the `matches` row is the only one now; each later read model (BG-44's
history) gets its table in its ticket's revision and its rows in the stage of the unit of
work that changes it, written in the same commit as the events.

**Rationale:** ADR-004: read models change in the events' transaction; building tables
nothing reads would be speculative (Z113).

**Impact:** BG-44 extends the stage and L003.

### Q014-DATABASE-URL
**Question:** How is the database named, and how is its URL protected?

**Decision:** `BG_DATABASE_URL`, read by `Settings` as a `SecretStr`. `postgres_url`
accepts `postgresql://`, `postgres://` and `postgresql+psycopg://` and gives the psycopg
URL; it refuses any other scheme or driver, naming the scheme only. The engine pings
connections before use, so a database that restarted or dropped idle connections is
reconnected.

**Rationale:** hosts and Compose hand out plain `postgresql://` or `postgres://` URLs; the
password must never reach a log (BG-36 AC 1).

**Impact:** BG-36 builds `PostgresDatabase(settings.database_url.get_secret_value())`.

### Q015-MIGRATIONS
**Question:** How are migrations run and tested?

**Decision:** `backgammon-db`, a console script that runs Alembic's own command line with
the server's configuration: the script directory in the package and the URL from
`BG_DATABASE_URL`. `make db-migrate` runs `backgammon-db upgrade head`. `env.py` runs the
migrations in one transaction over a synchronous psycopg engine, or writes their SQL with
`--sql`, which needs no database. Revisions are numbered (`0001`, `0002`, …) and written
by hand or from the template. pytest's `--doctest-modules` would import `env.py`, which
only Alembic may run, so pytest ignores it.

**Rationale:** one entry point for developers, CI and the image; the offline mode lets the
tests exercise every revision without Docker.

**Impact:** BG-37's migration job runs `backgammon-db upgrade head` from the image.

### Q016-TEST-DATABASES
**Question:** How do the tests get a database?

**Decision:** testcontainers' `PostgresContainer` with `postgres:17.11`: one container per
test session, started by the first test that needs it and stopped by a session fixture;
a template database migrated once; a fresh database per test, created from the template
and dropped after it. Ryuk is off (in the test code, which also sets
`testcontainers_config`, and in the Makefile); the container is labelled
`backgammon-ai.tests=postgres`, removed when stopped, and runs with `fsync`,
`synchronous_commit` and `full_page_writes` off. No host path, socket or tmpfs is
mounted.

**Rationale:** the ticket's per-session container and per-test database (Y411, Z305);
Ryuk would mount the Docker socket.

**Impact:** CI's backend job needs no service; each run pulls the image once.

### Q017-WITHOUT-DOCKER
**Question:** What does a run without Docker do?

**Decision:** when the container cannot start, the PostgreSQL tests are skipped with the
reason, unless the environment variable `CI` is set to anything but `""`, `0`, `false`,
`no` or `off`; then they fail. GitHub Actions sets `CI=true`.

**Rationale:** a developer without Docker can still run `make check`; CI can never stop
testing PostgreSQL unnoticed. `CI` already marks CI runs in this project (the browser
image sets it), so `ci.yml` needs no change.

**Impact:** without Docker, the backend's coverage falls to the value recorded in the
plan, still above the 90% gate.

### Q018-DEVELOPMENT-DATABASE
**Question:** How does a developer get a database?

**Decision:** `make db-up` runs `postgres:17.11` with `docker run --rm` as
`backgammon-ai-db`, published on `127.0.0.1:55432`, with user, password and database
`backgammon`, and no mount; it waits until the server answers and prints the URL to
export. `make db-down` stops it, which removes it and its data.

**Rationale:** a disposable database for `make db-migrate` and manual checks until BG-37's
Compose service replaces it; port 55432 avoids a PostgreSQL already listening on 5432.

**Impact:** the documented development URL is
`postgresql://backgammon:backgammon@127.0.0.1:55432/backgammon`.

### Q019-CONCURRENCY-TESTS
**Question:** How is concurrency tested on PostgreSQL?

**Decision:** I004: units of work read the match, stage their appends, then commit
together through `asyncio.gather`, each on its own connection, for 20 rounds with two
writers (different command ids, then the same one) and one round with five.

**Rationale:** the contract suite interleaves commits in one task; only concurrent commits
exercise PostgreSQL's own waiting and its unique indexes.

**Impact:** about a second of test time.

### Q020-IMPORT-CONTRACT
**Question:** How do the import contracts keep the database in the adapters?

**Decision:** a forbidden contract, on direct imports: `backgammon_server.api`,
`backgammon_server.application` and `backgammon_server.contracts` import neither
`sqlalchemy`, `alembic` nor `psycopg`. Together with the existing contracts (the
application imports no database framework, directly or not; only `main` imports
`infrastructure`), only `infrastructure/` and `main.py` can.

**Rationale:** direct imports only, because `contracts` imports `main`, which imports the
adapters from BG-36 on.

**Impact:** BG-36 wires the database in `main.py` without a contract change.

### Q021-PROPERTY-BUDGET
**Question:** How large is the codec's property test?

**Decision:** a twentieth of the profile's examples, at least 25 (25 locally, 100 in CI,
5,000 at night), each a walk of up to 40 commands.

**Rationale:** each example runs the decider many times; the protocol's property tests
already walk matches on the same budget.

**Impact:** the cost is recorded in the plan.

### Q022-TIMES
**Question:** How are times stored?

**Decision:** `timestamptz`; the readers refuse naive values and convert what they read to
UTC.

**Rationale:** the clock port gives timezone-aware times; a database in another zone must
not change what reads back.

**Impact:** none beyond C005.
