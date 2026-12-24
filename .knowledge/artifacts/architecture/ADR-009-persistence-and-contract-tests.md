# ADR-009: Persistence and repository contract tests

**Status**: Accepted

**Date**: 2026-12-24

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (the database is an adapter behind the application's ports), [ADR-004](ADR-004-event-sourced-match-decider.md) (the append-only log, snapshots and read models this ADR stores), [ADR-005](ADR-005-real-time-protocol.md) (a conflict ends as a duplicate or a stale turn; one server instance)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-35/spec.md`, `.knowledge/artifacts/tickets/BG-35/plan.md`, `.knowledge/artifacts/tickets/BG-21/spec.md` (Q003, Q004 and Q019), `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 9, Data Architecture)

## Context

The server keeps three kinds of data: matches, each an append-only log of events with a snapshot of its state (ADR-004); the users who sit at them; and the sessions behind the guests' cookies. Since M2 they live in memory, so a restart loses every match, and the promise that dice are never drawn twice holds only while the process lives.

The platform serves two kinds of users. Since the scope change of 2026-12-24, a person is a guest, known by the opaque session cookie, and a bot is a user too; outside AIs will connect through bot tokens later. The schema serves those two kinds and nothing else.

BG-21 already fixed the shape of storage, as ports the application owns:

- a unit of work, opened once per command, over a match, a user and a session repository, which commits all its writes or none;
- an append after an expected version, numbered by a gap-free `seq`, with each event's command id, a command id recorded at most once per match, and the events of a command readable again for a duplicate answer;
- conflicts, raised at the append or at the commit: the first unit of work to commit wins.

An in-memory store implements them, and a repository contract suite states the behaviour, written to run against the real store too.

The forces: one server instance on free hosting, so plain PostgreSQL with no extension; fakes that stay honest (Z303); fast, deterministic tests; and no SQL in the application (ADR-002).

## Decision

1. **PostgreSQL 17, through SQLAlchemy 2 and psycopg 3.** The adapters use SQLAlchemy's asyncio API with Core tables and explicit statements, not the ORM: the application's values are frozen dataclasses, and two small modules map them to rows and to JSON. psycopg 3 is the driver, for the async adapters and for the synchronous migrations alike. Alembic owns the schema.

2. **The schema.** Five tables, created by the baseline revision `0001`:

   | Table | Key | Holds |
   |---|---|---|
   | `users` | `id` | Guests and bots: kind, display name, roles, the bot's owner when it has one, creation time |
   | `sessions` | `id` | A guest's session: its user, creation and expiry times |
   | `matches` | `id` | The seats' users, the version, the snapshot (`jsonb`) with its schema version, GNU Backgammon's Position ID and Match ID, creation and update times |
   | `match_events` | `(match_id, seq)` | Each event: its type, schema version, payload (`jsonb`), command id and recording time |
   | `match_commands` | `(match_id, cmd_id)` | One row per command that recorded events: its first and last `seq` |

   - Ids are `text`, times `timestamptz`, read back in UTC.
   - Kinds and roles are the application's values, checked when they are read, not by the schema.
   - The log and the commands reference their match. Nothing references `users`: the ports let a session or a seat name a user the store does not hold, and the store enforces what the ports promise, no more.
   - Constraints are named by a convention (`pk_`, `fk_`, `ck_`), and CHECK constraints repeat only the invariants of the values themselves, such as `seq >= 1`.
   - Later tickets add the columns, tables and indexes their queries need, each in a revision of its own.

3. **Command ids.** A command that appends several events (`PlayMade`, then `GameWon`) cannot be unique on `(match_id, cmd_id)` in the log, so `match_commands` holds that uniqueness, and the range of its row reads the command's events back for a duplicate answer.

4. **The unit of work stages its writes.** A unit of work owns one `AsyncSession`, in READ COMMITTED. Its repositories check each write against what the unit of work sees, then stage it; reads see the staged writes before the database. `commit()` writes everything in one transaction (users, sessions, new and changed match rows, commands, then events) and commits it; any failure rolls it all back. Leaving the unit of work without a commit rolls back too.

5. **Optimistic concurrency on the expected version.** The append compares the expected version with the match's version as the unit of work sees it. At the commit, the primary key `(match_id, seq)` refuses a log that moved meanwhile, since any rival commit holds the first staged `seq`; the key of `match_commands` refuses a command id recorded meanwhile. Unique violations become the ports' errors by constraint name (`DuplicateIdError`, `VersionConflictError`, `DuplicateCommandError`); any other database error becomes an infrastructure `StorageError`, and statement parameters never appear in messages or logs.

6. **Events and snapshots as versioned JSON.** A storage codec writes each event as its type, a schema version and a payload in an explicit JSON shape, and each `MatchState` the same way, by hand rather than from the engine's field names. Every type is at version 1. A decoder reads only the current version of a type: when a type changes shape, its version goes up and an upcaster turns older payloads into the new shape as they are read; stored events are never rewritten. A snapshot that cannot be read, of another version or damaged, is rebuilt by folding the log: snapshots are caches. The Position ID and the Match ID are derived from the state on every write.

7. **Read models in the events' transaction.** The `matches` row is the only read model today. Each later one gets its table in its ticket's revision, and its rows join the stage of the unit of work that changes it, so they commit with the events.

8. **Migrations ship with the server.** Alembic's environment and revisions live inside the server package, configured in code. The `backgammon-db` command runs Alembic's commands against `BG_DATABASE_URL`, and `make db-migrate` runs `backgammon-db upgrade head`; the same commands write their SQL instead with `--sql`, without a database.

9. **The tests get a real database.** The repository contract suite runs, unchanged, against both stores. PostgreSQL runs in a container started by testcontainers from an image pinned to an exact tag (`postgres:17.11`): one container per test session, a template database migrated once, and a fresh database per test copied from the template. The reaper container is off, since it would mount the Docker socket, and a session fixture stops the container. Without Docker, a local run skips these tests and says why; when `CI` is set, it fails them.

## Rationale

- **psycopg over asyncpg.** One driver serves the async engine, Alembic's synchronous engine and the tests' administration. Its errors carry PostgreSQL's diagnostics, the constraint's name among them, and its binary wheels bundle libpq. asyncpg is faster, which this workload does not need, and would require an async migration environment and a second driver for synchronous work.
- **Staged writes over writing through.** PostgreSQL makes a second writer of a key wait until the first writer's transaction ends, so the first writer decides, not the first to commit. The ports say the first to commit wins, and the contract suite checks it within one task, where such a wait never ends. Deferrable constraints do not help: their check at the commit waits for the other writer too. Staging gives the ports' semantics exactly, and the transaction holds write locks only while it commits, never while a use case decides.
- **`match_commands` over a partial unique index.** Uniqueness on the first event of a command would need a flag column and another index on the largest table; a small table, keyed by the command, also reads the command's events through the log's primary key.
- **Core over the ORM.** The ORM wants mutable mapped classes and an identity map that nothing here needs; frozen values, explicit statements and two mapping modules keep every read and write visible.
- **JSON over columns for events and snapshots.** The engine owns their shapes (ADR-004); columns would put every event field into the schema and every engine change into a migration. Explicit, versioned JSON keeps the stored format a contract that a renamed field cannot break, and stays readable with `psql`.
- **A real database in the tests, over SQLite or mocks.** Only PostgreSQL shows PostgreSQL's locking, constraints and types, and the same suite on both stores proves the fakes (blueprint Decision 9). A database per test, copied from a template, costs about ten milliseconds.
- **Alternatives considered:**
  - *Writing through with deferrable constraints:* fails as above.
  - *A version column with `SELECT … FOR UPDATE`:* holds a row lock across the use case, and a second writer in the same task would wait forever.
  - *A CI service container instead of testcontainers:* the same tests would need another path locally; testcontainers serves both.

## Consequences

### Positive

- Matches, guests and sessions survive a restart, with the dice already drawn kept in the log.
- The fakes and the real store pass the same suite, so use-case tests on the fakes keep proving what production does.
- Conflicts behave as they always did: the first commit wins, and the application answers with a duplicate or a stale turn.
- The stored formats are explicit and versioned, and a damaged snapshot heals from the log.

### Negative

- The PostgreSQL unit of work keeps its own stage, a second implementation of "read your own writes" that only the contract suite keeps correct.
- The PostgreSQL tests need Docker; without it a local run skips them and its coverage drops.
- Each change to an event's shape needs a new schema version, an upcaster and a pinned test.
- Nothing references `users`, so the application keeps creating users before their sessions and matches.

### Neutral

- The database stack stays in `infrastructure/`; import-linter forbids it in the application, the delivery layer and the contract export.
- A command that commits writes all its rows in one short transaction, so the number of connections grows with concurrent commits, not with concurrent decisions.

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **Y233-REPOSITORY-PATTERN**: the repositories map rows to the application's values behind its ports.
- **Y114-ADAPTER-PATTERN**: SQLAlchemy and psycopg are adapted to the BG-21 ports, which do not change.
- **Y235-EVENT-SOURCING**: an append-only log; events are never updated or deleted.
- **Y228-MEMENTO-PATTERN**: snapshots are caches of the fold of the log, rebuilt when unreadable.
- **Y104-DEPENDENCY-INVERSION**: the use cases depend on ports; the adapters live in `infrastructure/`.
- **Y406-INTEGRATION-TESTS**: the contract suite, the migrations and the races run against a real PostgreSQL.
- **Y411-FAST-TESTS**: one container per session, a template database.
- **PY102-USE-PROTOCOLS**: the adapters satisfy the ports structurally.
- **PY501-EXCEPTION-HIERARCHY** and **PY502-RAISE-FROM**: database errors become the ports' errors or `StorageError`, chained to their cause.
- **PY503-CONTEXT-MANAGERS**: units of work, sessions and connections are opened and closed by context managers.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **Z303-OVER-MOCKING**: no mocked database; the fakes are proved against the real one.
- **Z200-LEAKY-ABSTRACTION**: no row, session or SQLAlchemy error leaves the adapters.
- **Z305-SLOW-TESTS**: no container or migration per test.
- **Z113-SPECULATIVE-GENERALITY**: no table, column, index or upcaster before a ticket needs it.

## References

- `backend/server/src/backgammon_server/infrastructure/postgres/` (the adapters, the codec and the migrations)
- `backend/server/tests/test_repository_contract.py`, `backend/server/tests/server_stores.py`
- [Unit of Work, by Martin Fowler](https://martinfowler.com/eaaCatalog/unitOfWork.html)
- [SQLAlchemy: asyncio support](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html)
- [psycopg 3](https://www.psycopg.org/psycopg3/docs/)
- [Alembic](https://alembic.sqlalchemy.org/)
- [testcontainers for Python](https://testcontainers-python.readthedocs.io/)
