# Spec: Durable matches: database wiring, startup sweeper and restart test

**File:** `.knowledge/artifacts/tickets/BG-36/spec.md`
**Task ID:** BG-36
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-36-durable-matches`, uncommitted; Q002, Q007
and Q008 are worth the owner's confirmation)

---

## Overview

- **Summary.** Run the server on PostgreSQL and prove that a restart never loses or
  re-rolls a match (US-09, SM-08, UAT-15):
  - `BG_DATABASE_URL` selects the store: PostgreSQL when it is set, the in-memory store
    otherwise, with a warning at startup that nothing will survive a restart;
  - the composition root opens the database once, seeds the built-in bots at startup
    (get, then add), and disposes of the database after the match sessions close;
  - a port method lists the unfinished matches, backed by a `finished` column and a
    partial index (revision `0002`);
  - at startup, a sweeper resumes every match that waits on a bot, so a bot interrupted
    mid-turn plays on without anyone reconnecting (ADR-005);
  - `GET /api/v1/health` answers 503 when the database does not answer.
- **Problem.** BG-35 built the PostgreSQL adapters, but `main.py` still wires the
  in-memory store: a restart loses every match, guest and session. And even with a
  durable store, a bot whose decision a restart cancels would wait forever, since only a
  client's `hello` or command builds a match's session (BG-22).
- **Goals.** The application layer gains one port method and the sweeper, nothing else;
  `make api` and the tests keep working without a database; the restart is proved over
  a real PostgreSQL, with seeded dice, at the application level and through the app
  uvicorn serves.

## Success Criteria

- **S001-STORE-SELECTION**: with `BG_DATABASE_URL` set, the server uses PostgreSQL;
  without it, the in-memory store, and it warns at startup that nothing survives a
  restart; production does not refuse yet (Q002); the URL is never logged (AC 1).
- **S002-ENGINE-LIFECYCLE**: the composition root opens the database engine once and
  disposes of it in `shutdown_application`, after the match sessions close (AC 2).
- **S003-SEEDING**: the built-in bots are seeded idempotently at startup with their fixed
  ids, so a restart finds the same users (AC 3).
- **S004-UNFINISHED-PORT**: `MatchRepository.unfinished` lists the unfinished matches,
  all of them or one user's; the contract suite covers it on both stores; the match row
  gains a `finished` flag derived from the snapshot whenever the row is written (AC 4).
- **S005-SWEEPER**: at startup, the sweeper builds, through `MatchSessions`, the session
  of each unfinished match where an agent seat must act; the session asks the agent, so
  a decision a restart interrupted is made again; the other matches stay lazy (AC 5).
- **S006-RESTART**: an integration test over PostgreSQL plays part of a match against
  the Random bot with seeded dice, stops the application once while the person must act
  and once while the bot must, builds a new one over the same database, and shows the
  same position and dice, no event lost or repeated, the bot's turn completed by the
  sweeper, and new dice drawn only for new rolls (AC 6).
- **S007-HEALTH**: `GET /api/v1/health` answers 200 while the database answers and 503
  when it does not, for the Compose health check (AC 7, FR-605).
- **S008-GREEN-AND-DOCUMENTED**: reST docstrings; the server sections of
  `architecture.md`, the daily-workflow page and `AGENTS.md`; `make check`, `make docs`
  and `pre-commit` pass; backend coverage at least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-DATABASE-FOR-SETTINGS**: `database_for(settings)` returns a `PostgresDatabase`
  for `BG_DATABASE_URL`, or a new, empty `InMemoryDatabase` when it is unset. An invalid
  URL raises `SettingsError` naming `BG_DATABASE_URL` and the scheme, never the URL.
- **F002-BUILD-OVER-A-DATABASE**: `build_application(database=…, agents=…)` wires the use
  cases and the sessions over the given store (an empty in-memory one by default) and
  the given agents (the built-in ones by default). Building connects to nothing.
- **F003-START**: `start_application(app)`, which the lifespan awaits before serving,
  says which store holds the data, seeds the built-in bots, then sweeps.
- **F004-SEEDING**: `seed_users(unit_of_work, users)` adds, in one unit of work, each user
  the store does not hold, and keeps those it holds as they are stored.
- **F005-SHUTDOWN**: `shutdown_application(app)` closes the match sessions, then the pool,
  then disposes of a PostgreSQL database; calling it again does nothing.
- **F006-UNFINISHED**: `MatchRepository.unfinished(*, user_id=None) -> tuple[MatchId,
  ...]`: the matches whose state is not `MATCH_OVER`, oldest first (by creation time, then
  id); with `user_id`, only those where the user holds a seat. The unit of work's own
  staged rows count.
- **F007-FINISHED-COLUMN**: `matches.finished`, true once the match is over, written from
  the snapshot by `rows.match_row`; revision `0002` adds it, backfills it, and indexes the
  unfinished matches.
- **F008-SWEEP**: `MatchSessions.sweep()` lists the unfinished matches of each agent's
  user, loads each once, and builds and starts the session of those where an agent seat
  must act now; it returns their ids. A match it cannot load is logged and skipped.
- **F009-HEALTH**: the health route takes an optional database probe. Without one, or
  when the probe answers within `DATABASE_TIMEOUT` (3 s), it answers 200
  `{"status": "ok"}`; when the probe says no or times out, 503 with an `ErrorResponse`
  (`INTERNAL_ERROR`). The OpenAPI document gains the 503.
- **F010-PROBE**: `PostgresDatabase.ping()` asks the database `SELECT 1` and raises
  `StorageError` when it does not answer; the composition root's probe turns that into
  `False` and logs a warning, without the URL.
- **F011-DOCS**: the server sections of `architecture.md` (wiring, lifecycle, sweeper,
  health); the daily-workflow page (running the server on `make db-up`); `AGENTS.md`
  (`BG_DATABASE_URL`); the settings' and `main.py`'s docstrings.

**Non-Functional Requirements**

- **N001-LAYERING**: the application gains `unfinished` and `sweep` only; the delivery
  layer sees the probe as a callable, never an adapter; import-linter unchanged.
- **N002-SECRETS**: the URL and its password appear in no log line and no error message.
- **N003-STARTUP-COST**: one query per agent user, then one load per unfinished bot
  match; only the matches that wait on a bot keep a session.
- **N004-NO-PROTOCOL-CHANGE**: `HealthResponse` and `ErrorCode` are unchanged; only the
  OpenAPI document and the generated client gain the documented 503.
- **N005-WARNINGS-AS-ERRORS**: every engine is disposed of and every pool closed, so the
  suite's warnings-as-errors stays green.

**Dependencies**

- **D001-BG-35**: `PostgresDatabase`, `StorageError`, the rows and tables, the migrations,
  the `database_url` and `empty_database_url` fixtures, the contract suite.
- **D002-BG-22**: `MatchSessions`, `acting_seats`, `GatedAgent` and the session rig.
- **D003-BG-23-AND-BG-24**: `create_app`, its lifespan, the channels, the health route.
- **D004-NO-NEW-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.
- **D005-SHARED-FILES**: `main.py`, `api/health.py`, `api/app.py`, `api/__init__.py`,
  `application/ports.py`, `application/match_sessions.py`, `infrastructure/memory.py`,
  the PostgreSQL `tables`, `rows`, `repositories` and `database` modules,
  `contracts/openapi.json`, the generated client, the tests named in the plan,
  `architecture.md`, the daily-workflow page, `AGENTS.md`. Others work on the frontend
  and `backend/ai/` in parallel: every edit is small and additive.

**Edge Cases**

- **E001-DATABASE-DOWN-AT-STARTUP**: the startup fails (`StorageError`) and the lifespan
  disposes of what it opened; no password in the message.
- **E002-DATABASE-DOWN-WHILE-SERVING**: the health check answers 503; requests fail with
  500 `INTERNAL_ERROR`, as any storage failure.
- **E003-NOT-MIGRATED**: the startup fails, naming the missing table or column.
- **E004-INVALID-URL**: refused when the app is built, naming the variable only.
- **E005-BOT-ALREADY-STORED**: kept as stored: a restart adds nothing.
- **E006-UNLOADABLE-MATCH**: logged with its id; the sweep goes on.
- **E007-BETWEEN-GAMES**: a match against a bot between games (new, or after a game)
  waits on the bot, which starts the next game: resumed.
- **E008-PERSON-TO-ACT**: a match that waits on its person is not resumed; the person's
  `hello` builds it.
- **E009-CLIENT-SEATS-ONLY**: hot-seat matches, and later external bots' (client seats,
  BG-22 Q007), are never resumed.
- **E010-FINISHED**: never listed, never resumed.
- **E011-SHUTDOWN-MID-DECISION**: the agent's decision is cancelled; the next start asks
  again.
- **E012-STAGED-ROWS**: `unfinished` sees the unit of work's own new and changed rows,
  and no other unit of work sees them before the commit.
- **E013-UNREADABLE-SNAPSHOT-IN-BACKFILL**: a row whose snapshot has no readable phase is
  backfilled as unfinished; its next write sets the flag right.
- **E014-PROBE-TOO-SLOW**: a probe that takes longer than `DATABASE_TIMEOUT` counts as no
  answer.

**Out of Scope**

- Compose, its database service and the migration job (BG-37); refusing to run
  production without a database (BG-37, Q002).
- The browser-level restart (BG-46); the history read model (BG-44); bot tokens (BG-49);
  the Bot API (BG-50); the guest clean-up (BG-52).
- More than one server instance, and a sweep that races another server.
- Protocol changes: `HealthResponse` stays `{"status": "ok"}`.

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the port and both stores (contract suite),
  the column and revision `0002`; the sweeper on the in-memory session rig; the probe and
  the health route; the composition root (store selection, seeding, start and shutdown);
  then the restart tests over PostgreSQL, the contract regeneration and the docs.
- **Lifecycle.**

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant M as main.create_app
    participant L as lifespan
    participant D as Database
    participant S as MatchSessions
    U->>M: build the app (inside its event loop)
    M->>D: PostgresDatabase(BG_DATABASE_URL), or InMemoryDatabase
    U->>L: startup
    L->>D: seed the built-in bots (get, then add)
    L->>S: sweep: resume the matches that wait on a bot
    U->>L: shutdown
    L->>S: close the sessions (agents cancelled)
    L->>D: close the pool's workers, then dispose of the engine
```

### Related ADRs

- `ADR-002 - Layering and package boundaries` (only `main.py` knows the adapters)
- `ADR-004 - Event-sourced match decider` (the log and the snapshot that survive)
- `ADR-005 - Real-time protocol` (lazy rebuild; "a sweeper resumes bot games at startup")
- `ADR-009 - Persistence and repository contract tests` (the store, the contract suite)
- `ADR-010 - Guest-only identity` (guests and bots; one instance)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y103 (dependency injection: the store, the agents), Y206 (the sweeper only
  builds sessions; deciding stays the session's), Y233 (the new port method), Y406 and
  Y415 (integration tests first), Y404 (parametrised stores).
- **Anti-patterns avoided:** Z303 (real stores, no mocks), Z304 (edge cases above), Z113
  (no retry loop, no readiness route, no setting nobody needs yet), Z200 (no URL in
  logs).
- **Python:** PY102 (the port), PY505 (cleanup in `finally`), PY502 (errors chained),
  PY400 to PY405; **avoids** PZ113 (the probe is async, the seeding async, nothing mixed).

## Detailed Component Design

- **C001-PORT**: `application/ports.py`: **A001-UNFINISHED**
  `async def unfinished(self, *, user_id: UserId | None = None) -> tuple[MatchId, ...]`
  on `MatchRepository` (F006).
- **C002-MEMORY-STORE**: `InMemoryMatchRepository.unfinished`: the committed rows
  overlaid by the staged ones, filtered on the state's phase and the seats, sorted by
  `(created_at, match_id)`.
- **C003-POSTGRES-STORE**: `tables.matches` gains `finished` and the index (M001, M002);
  `rows.match_row` writes `finished`; `PostgresMatchRepository.unfinished` selects
  `(id, created_at)` of the unfinished rows (and the user's), overlays the stage, sorts.
- **C004-MIGRATION**: `migrations/versions/0002_unfinished_matches.py` (L001).
- **C005-PING**: **A002-PING** `PostgresDatabase.ping() -> None` (F010).
- **C006-SWEEPER**: **A003-SWEEP** `MatchSessions.sweep() -> tuple[MatchId, ...]` (L002).
- **C007-HEALTH-ROUTE**: `api/health.py`: `type DatabaseProbe = Callable[[],
  Awaitable[bool]]`, `DATABASE_TIMEOUT: Final = 3.0`, **A004-HEALTH-ROUTER**
  `health_router(database_probe: DatabaseProbe | None = None, *, timeout: float =
  DATABASE_TIMEOUT)`; `create_api` passes its new `database_probe` keyword on.
- **C008-COMPOSITION-ROOT**: `main.py`:
  - `type Database = InMemoryDatabase | PostgresDatabase`;
  - **A005-DATABASE-FOR** `database_for(settings: Settings) -> Database`;
  - **A006-BUILD** `build_application(*, database=None, dice=None, clock=None, ids=None,
    agents=None) -> Application`; `Application` gains `database` and `bots`;
  - **A007-SEED** `async def seed_users(unit_of_work: UnitOfWorkFactory, users:
    Iterable[User]) -> tuple[User, ...]` (the users it added);
  - **A008-START** `async def start_application(application: Application) -> None`;
  - **A009-PROBE** `database_probe(database: Database) -> DatabaseProbe | None`;
  - `shutdown_application` disposes of the database; `create_app` builds the store from
    the settings unless given an application, starts it in its lifespan, and stops it in
    the lifespan's `finally`.

**Algorithms**

- **L001-REVISION-0002**: upgrade: add `finished boolean NULL`; `UPDATE matches SET
  finished = COALESCE(snapshot ->> 'phase' = 'match_over', false)`; set it `NOT NULL`;
  create `ix_matches_unfinished ON matches (created_at, id) WHERE NOT finished`.
  Downgrade: drop the index, then the column.
- **L002-SWEEP**: refuse if closed; in one unit of work, collect (without duplicates, in
  order) `unfinished(user_id=…)` of each user in the agent map; then for each match, under
  the build lock: skip it if its session is live; build it (load and seats); start and
  keep it if `acting_seats` names an agent seat, else drop it unstarted. Any exception of
  one match is logged with its id and the sweep goes on.
- **L003-START**: log the store (a warning naming `BG_DATABASE_URL` for memory; an info
  line without the URL for PostgreSQL); `seed_users(database.unit_of_work, bots)`;
  `match_sessions.sweep()`; log how many bots were added and matches resumed.
- **L004-LIFESPAN**: `try: await start_application(app); yield; finally: close the
  channels; await shutdown_application(app)`, so a failed startup also disposes.

## Data Model

- **M001-FINISHED**: `matches.finished boolean NOT NULL`, no server default: only the
  store writes it, from `record.state.phase is Phase.MATCH_OVER`.
- **M002-UNFINISHED-INDEX**: `ix_matches_unfinished` on `(created_at, id)` `WHERE NOT
  finished`: it lists the unfinished matches in the port's order; the user filter reads
  the rows it finds.
- Nothing else changes; revision `0002` follows `0001`.

## Testing Strategy

**Unit Test Scenarios** (no database)

- **U001-DATABASE-FOR**: unset gives an empty in-memory store; a URL gives a
  `PostgresDatabase` without connecting; an invalid URL raises `SettingsError` naming
  `BG_DATABASE_URL` and not the password (F001, E004).
- **U002-SEEDING**: seeding adds the missing users and returns them; again, adds nothing;
  a stored user with another name is kept as stored (F004, E005).
- **U003-START-IN-MEMORY**: `start_application` on memory warns that nothing survives a
  restart, naming `BG_DATABASE_URL`; the Random bot exists afterwards (F003).
- **U004-SWEEP**: on the in-memory rig: a bot interrupted mid-play is asked again; a match
  between games is started by its bot; matches waiting on their person, hot-seat matches
  and finished ones stay lazy; a live session is kept; an unloadable match is logged and
  skipped; a closed registry refuses (F008, E006 to E011).
- **U005-HEALTH-ROUTE**: no probe, or a probe saying yes: 200; a probe saying no, or too
  slow: 503 with the `ErrorResponse`; the OpenAPI document lists the 503 (F009, E014).
- **U006-ROWS**: `match_row` writes `finished` false in a game and true once the match is
  over (F007).
- **U007-REVISION-OFFLINE**: `upgrade 0001:0002 --sql` writes the column, the backfill and
  the index; `downgrade 0002:0001 --sql` drops them (L001).
- **U008-CREATE-APP**: `create_app` with an application stops it at the lifespan's end;
  a guest plays the Random bot once the lifespan has started (seeding) (F003, F005).

**Integration Test Scenarios** (PostgreSQL, through testcontainers)

- **I001-CONTRACT**: the `unfinished` contract tests on both stores: none; all, in
  creation order, without the finished one; one user's (either seat, hot-seat); a match
  that ends leaves the list; staged rows count for their unit of work only (F006, E012).
- **I002-REVISION-0002**: on a database at `0001` with a finished, an unfinished and a
  damaged row, `upgrade` backfills the flag, `downgrade` removes the column and index;
  head is `0002`; the schema still matches the tables (L001, E013).
- **I003-RESTART-PERSON-TO-ACT**: the real Random bot in its pool, seeded dice; stop when
  the guest must play rolled dice; a new application over the same database shows the
  same state, dice and log, resumes nothing, gives the guest the same decision; her play
  draws no dice; every die drawn afterwards is in a new roll event (S006).
- **I004-RESTART-BOT-TO-ACT**: a gated agent holds the bot's play with its dice rolled;
  stop; the new application's sweeper builds the session (before any client), the real
  bot plays the kept dice, no die is drawn until the guest's next roll, and the log keeps
  every earlier event once (S006, E011).
- **I005-APP-OVER-POSTGRES**: `create_app` with `BG_DATABASE_URL`: a guest starts a match
  against Random; a second app over the same database knows the guest's cookie and the
  match, and its sweeper has started the game; health answers 200; neither the URL nor
  its password is logged (S001 to S003, S005).
- **I006-HEALTH-DOWN**: once the app runs, its database is dropped: health answers 503
  (S007, E002).
- **I007-STARTUP-DOWN**: a URL to a closed port: the startup fails with `StorageError`,
  showing no password (E001).
- **I008-FULL-VALIDATION**: `make check`, `make docs`, `pre-commit` on the changed files;
  the restart tests three times.

**Test Data Requirements**

- **T001-SEEDED-DICE**: `SeededDiceSource` in the first application; a recording wrapper
  of seeded dice in the second, whose draws the tests compare with the new roll events.
- **T002-GATED-BOT**: `server_sessions.GatedAgent`, answered with `ROLL` at the bot's
  turn start and never at its play.

## Risk Assessment

- **R001-TIMING**: the restart tests run real worker processes and a database. Impact
  medium, probability low. Mitigation: they wait on conditions (`eventually`), never on
  delays; they run three times before review.
- **R002-ABANDONED-MATCHES**: every unfinished bot match is loaded at each startup, and
  abandoned ones never finish. Impact low now, growing. Mitigation: only one query per
  agent user plus one load each; BG-52's clean-up can bound them; the row can later
  store who must act if loads become slow.
- **R003-CANCELLED-PROBE**: a probe cut by its timeout cancels a connection attempt.
  Impact low. Mitigation: SQLAlchemy's pool cleans up cancelled checkouts; only a
  database that hangs reaches it.
- **R004-PARALLEL-SHARED-FILES**: the generated client and shared docs may change in
  parallel. Mitigation: additive edits; `make gen-types` after a rebase.

## Open Questions

Every question is decided for this ticket.

### Q001-STORE-SELECTION
**Question:** How does the server pick its store?

**Decision:** `BG_DATABASE_URL` set: PostgreSQL; unset: a new in-memory store, and a
warning at startup that nothing survives a restart. The URL is read by `Settings` as a
secret (BG-35) and checked when the database is built; an invalid one is a
`SettingsError` that names the variable and the scheme, never the URL.

**Rationale:** the tests, the contract export and `make api` without a database keep
working with no setting; a misconfigured deployment is loud.

**Impact:** `create_app` documents the choice; `AGENTS.md` and the daily workflow say how
to run on `make db-up`.

### Q002-PRODUCTION-WITHOUT-A-DATABASE
**Question:** Does production refuse to start without a database?

**Decision:** not in BG-36: every environment starts in memory with the warning. BG-37,
which gives Compose its database and the app its `BG_DATABASE_URL`, adds the refusal in
the same change: a `Settings` rule refusing `BG_ENV=production` without
`BG_DATABASE_URL`, like the Secure-cookie rule; the tests and the contract export that
build a production app without a database then pass `BG_ENV=development`.

**Rationale:** M3 promises that matches survive restarts (US-09), so a production server
in memory is a misconfiguration; but Compose (BG-29) runs the app in production with no
database until BG-37, and `make docker-up` must not break in between.

**Impact:** BG-37 owns the refusal and its test changes.

### Q003-ENGINE-LIFECYCLE
**Question:** Where is the engine created and disposed of?

**Decision:** `create_app` builds `PostgresDatabase` once, through `database_for`;
uvicorn calls the factory inside its event loop, and the engine binds to no loop before
its first connection, which the lifespan makes. `shutdown_application` disposes of it
last: after the sessions close (their units of work end) and the pool closes.

**Rationale:** BG-35's hand-off; SQLAlchemy's async pool creates its queue on first use,
so building it in the factory is safe for `TestClient` too, which runs the app in a loop
of its own.

**Impact:** tests build `PostgresDatabase(url)` and pass it to `build_application`.

### Q004-STARTUP
**Question:** What runs at startup, and what if the database does not answer?

**Decision:** `start_application`, awaited by the lifespan before the server takes
requests: the store's log line, the seeding, the sweep. A database that does not answer,
or is not migrated, fails the startup at once; the lifespan's `finally` still shuts the
application down. No retry loop: Compose starts the app after the database is healthy and
migrated (BG-37).

**Rationale:** fail fast, with the database's own message; the sweep must run before any
`hello`, which keeps the sweeper and the clients from racing at startup.

**Impact:** `make api` with `BG_DATABASE_URL` needs `make db-migrate` first.

### Q005-SEEDING
**Question:** How are the built-in bots seeded?

**Decision:** `seed_users`: in one unit of work, `get` each user and `add` the missing
ones, then commit. A stored user is kept as it is, so its creation time stays the first
start's. The in-memory store is no longer seeded at construction: one path for both
stores, through the ports.

**Rationale:** BG-35's hand-off ("get-then-add"); one server instance (ADR-005), so no
concurrent seeder; renaming a built-in bot would need a port to change users, which no
ticket needs yet (Z113).

**Impact:** tests that use `build_application()` directly start it first.

### Q006-UNFINISHED-PORT
**Question:** What does the query port return?

**Decision:** A001: the ids of the matches not over (`MATCH_OVER` is the only end:
won or forfeited), oldest first by `(created_at, id)`, optionally those where a user holds
either seat; staged rows of the unit of work count.

**Rationale:** ids are what the sweeper and the later callers (BG-49's operator
commands, BG-50's bot decisions) need first; a fixed order keeps both stores and the logs
deterministic; read-your-own-writes is the ports' rule.

**Impact:** both stores implement it; the contract suite tests it.

### Q007-FINISHED-FLAG
**Question:** What does the row gain, and how is it migrated?

**Decision:** M001 and M002 in revision `0002`, written with `backgammon-db revision
--rev-id 0002`; L001 backfills existing rows from their snapshot's phase, a row without a
readable phase counting as unfinished. No server default.

**Rationale:** the ticket's flag with an index; the partial index stays small as matches
end, and serves "all" in order; a default would let a careless insert disagree with its
snapshot. The schema-comparison test keeps `tables.py` and the revision equal.

**Impact:** BG-44 adds its own indexes for the history (user ids, all matches).

### Q008-SWEEPER-RULE
**Question:** Which matches does the sweeper resume?

**Decision:** L002: the unfinished matches of each agent's user whose acting seats
include an agent seat: a bot to roll, play, answer, or start the next game. Matches that
wait on their person, and matches with client seats only, stay lazy. The sweeper builds
sessions only; the session asks the agent (BG-22), whose decision comes back through the
queue as the bot's command.

**Rationale:** the AC asks for the sessions of unfinished matches with an agent seat; of
those, the ones that wait on a person gain nothing from a session (the person's `hello`
builds it) and abandoned ones would each hold a session for ten minutes after every
restart.

**Impact:** `MatchSessions` gains `sweep()`; external bots (client seats) wait for their
own client (BG-50).

### Q009-HEALTH
**Question:** Does `GET /api/v1/health` report the database, or a separate readiness
route?

**Decision:** the health route itself: 200 `{"status": "ok"}` when the store answers
(always in memory); 503 `{"code": "INTERNAL_ERROR", "message": "the server is up, but its
database does not answer"}` when `PostgresDatabase.ping()` raises `StorageError` or takes
longer than 3 seconds. No protocol change; the OpenAPI document gains the 503 and the
generated client is regenerated.

**Rationale:** BG-37's Compose health check calls this route (its AC); a status code is
what Compose and load balancers read; every refusal of the API is an `ErrorResponse`, and
5xx statuses already map to `INTERNAL_ERROR`. One instance makes a liveness/readiness
split moot: an app without its database serves nothing.

**Impact:** `create_api(…, database_probe=…)`; the 503 joins `contracts/openapi.json`.

### Q010-AGENTS-SEAM
**Question:** How does a test stop the first application while the bot must act?

**Decision:** `build_application(agents=…)` replaces the built-in agents (Y103), so the
first application holds the Random bot's play with `GatedAgent`; the second uses the real
`PolicyAgent` in its pool.

**Rationale:** the real bot answers in milliseconds, so only a gate makes the stop
deterministic; the second half proves the real bot completes the turn.

**Impact:** production never passes it.

### Q011-RESTART-TESTS
**Question:** At which level is the restart proved?

**Decision:** twice: the two scenarios of the AC at the application level
(`build_application`, `start_application`, `shutdown_application`, the use cases and
`MatchSessions`), where seeded dice, gates and logs are in reach; and once through
`create_app` and `TestClient` with `BG_DATABASE_URL` (I005), the closest to UAT-15.

**Rationale:** the application level asserts the dice and the log exactly; the app level
proves the settings, the lifespan, the cookie and the sweeper end to end.

**Impact:** BG-46 adds the browser-level restart.
