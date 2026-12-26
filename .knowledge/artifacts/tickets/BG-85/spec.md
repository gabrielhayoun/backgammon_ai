# Spec: Docker-free development: PostgreSQL tests, a development database and the browser stack suite, natively

**File:** `.knowledge/artifacts/tickets/BG-85/spec.md`
**Task ID:** BG-85
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `conf/BG-85-docker-free`, uncommitted; Q002, Q004 and Q005 are
worth the owner's confirmation)

---

## Overview

- **Summary.** The owner said on 2026-12-26: "do everything without docker you don't need it it
  makes my computer crash". Three things still assumed Docker, and each now runs natively:
  - **the PostgreSQL tests**: `BG_TEST_DATABASE_URL` names a server that runs already, and the tests
    create their databases on it instead of starting a container;
  - **the development database**: `make db-local-up`, `make db-local-down` and `make
    db-local-url` run a PostgreSQL from the programs on the `PATH`, in a git-ignored folder;
  - **the browser stack suite**: `make e2e-native` runs what `make e2e-stack` runs in containers
    as processes on this machine, in memory or on PostgreSQL.
- **Problem.** The project asked for Docker in three places (AGENTS.md, "Environment Setup"): a
  local `make test-backend` skipped the PostgreSQL tests and the MCP server's acceptance test
  without it, `make db-up` was Compose, and the stack suite needed the Linux image and Compose
  2.24.4. A machine that cannot run Docker could not exercise PostgreSQL, the operator's specs or
  the real-game specs at all.
- **Goals.** Make each path runnable natively; keep every Docker path for anyone who has Docker;
  keep CI on containers; make Docker optional everywhere and required nowhere; touch neither
  `.github/`, the Dockerfile nor the Compose files.

## Success Criteria

- **S001-TESTS**: with `BG_TEST_DATABASE_URL` set to a running server, `make check` runs the
  PostgreSQL tests (none skipped) and leaves no database behind; without it, they skip and the
  message names the variable.
- **S002-DEV-DB**: `make db-local-up` starts a PostgreSQL on `127.0.0.1:55440`, `make db-migrate`
  migrates it with the URL `make db-local-url` prints, `make api` serves over it, and `make
  db-local-down` stops it with its data kept.
- **S003-STACK**: `make e2e-native` runs the stack suite in Chromium in memory, and with
  `E2E_DATABASE_URL` also the operator's specs, then stops everything it started; WebKit, the
  iPhone profile and Firefox run only on request (Q008).
- **S006-QUIET**: every Playwright context starts with the app's sound preference off, and a
  spec of the sound opts back in; it is verified in Chromium (Q011).
- **S004-DOCS**: the getting-started chapter, `AGENTS.md` and the running page put the native path
  first and describe Docker as optional.
- **S005-QUALITY**: `make check`, `make docs` and `pre-commit` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-TEST-SERVER** (`backend/server/tests/server_postgres.py`): `PostgresServer` uses the server
  of `BG_TEST_DATABASE_URL` when it is set, and a container otherwise. Its template and per-test
  databases are `bg_test_<process id>_template` and `bg_test_<process id>_<n>`; each is dropped after
  its test, and the session's end drops the template and any left over. It drops and creates
  nothing whose name is not of that form. The MCP server's tests share it.
- **F002-SCRATCH** (`backend/server/scripts/scratch_database.py`): what the test server and the
  browser suite share: the names (`scratch_name`, `is_scratch_name`), the URL with another database
  (`with_database`), a URL without its password for a message (`redacted`), `create_database`,
  `drop_database` (both refuse a name that is not a scratch name, before connecting) and
  `create_migrated_database`. As a command (`create`, `drop NAME`, the server's URL in
  `E2E_DATABASE_URL`) it makes and drops the browser suite's database.
- **F003-LOCAL-DB** (`backend/server/scripts/local_postgres.py`, the Makefile): `LocalPostgres`
  initialises `.local/postgres` if it is new (`initdb`, trust, UTF-8), starts it with `pg_ctl` on
  `127.0.0.1:55440` with no Unix socket, creates the `backgammon` database, and stops only its
  own folder's server. `BG_LOCAL_DB_PORT` changes the port and `BG_PG_BIN` names the programs'
  folder.
- **F004-RUNNER** (`frontend/scripts/native-stack.ts`, `e2e-native.ts`, `make e2e-native`): builds,
  then starts the app over `frontend/dist`, the fake Anthropic API and the operator's bridge (the
  last two only with a database), with `compose.e2e.yaml`'s settings; chooses the browsers
  (Chromium by default); runs Playwright on `playwright.stack.config.ts`; stops everything.
- **F006-QUIET** (`frontend/e2e/support/sound.ts`, both Playwright configs, `e2e/stack/sound.spec.ts`):
  `use.storageState` is the stored preferences with `sound: false` for the app's origin
  (`soundOff`), so no context plays the game's Web Audio sounds; `soundOn` is the opt-in.
- **F005-DOCS**: `.knowledge/00-getting-started/01-setup.md`, `03-daily-workflow.md`,
  `.knowledge/05-operations/01-running-it.md`, `AGENTS.md`, the Makefile's help, the blueprint's
  ticket.

**Non-Functional Requirements**

- **N001-NO-DOCKER**: nothing here runs, builds or needs Docker, and none of it was validated with
  Docker. The Docker paths (`make db-up`, `make e2e-stack`, `make e2e-docker`, the container of
  the PostgreSQL tests) are as they were.
- **N002-SECRET-URL**: a database URL is a secret. No message, log or output of this ticket
  holds a password: errors name the server's host and port (`redacted`), the runner passes the URL in
  the environment and never in an argument, and a planted canary password is tested to appear in
  no output.
- **N003-ONLY-ITS-OWN**: a test run drops only `bg_test_*` and the browser run only `bg_e2e_*`
  databases (F002), and `make db-local-down` stops only the server of `.local/postgres`. A
  PostgreSQL that runs elsewhere, on any port, is never stopped.
- **N004-NO-NEW-DEPENDENCY**: no package is added; the scripts use `psycopg`, SQLAlchemy and Alembic
  (the server's own) and Playwright (the project's).
- **N005-PORTS**: the development database is on 55440, which clashes with 5432, 55432 and the
  ports the project uses (3000, 3100, 8000, 8001); the stack run's three ports are free ones that
  the operating system gives.

**Edge Cases**

- **E001-UNREACHABLE-URL**: `BG_TEST_DATABASE_URL` that cannot be used (the server is down, the
  user is refused, the text is not a URL) fails the test, in or out of CI (Q002).
- **E002-STALE-RUN**: a run that was killed leaves `bg_test_<pid>_*` or `bg_e2e_<pid>_*` databases
  on the server. They are harmless, named for the dead process, and a later run never reuses the
  name; the developer drops them with `DROP DATABASE`.
- **E003-PORT-TAKEN**: another program on 55440 stops `make db-local-up` before it starts
  anything, and the message names `BG_LOCAL_DB_PORT`.
- **E004-NO-POSTGRESQL**: without `initdb` and `pg_ctl`, `make db-local-up` says how to install
  PostgreSQL and exits 1; `make db-local-down` with no data folder does nothing and needs neither.
- **E005-SOUND**: headless WebKit (the iPhone profile too) and Firefox play the game's Web Audio
  sounds aloud through the machine's speakers; Playwright mutes only Chromium. The runner uses
  Chromium alone unless asked (Q008), and says so when it is asked for the others.
- **E006-SERVICE-DIES**: a service that exits before it answers fails the run at once, naming
  it and its log, instead of waiting two minutes.

**Out of Scope**

- The visual baselines (`make e2e-docker`, `make e2e-update`): screenshots are compared only in the
  Linux image, which is Docker by definition (BG-17). No native run changes a baseline.
- `.github/`: CI keeps its containers; the Dockerfile and the Compose files; `README.md` (BG-79).
- `make docker-up`, `make observability-up`: they stay Docker's, for whoever wants the Compose
  stack.

## Technical Approach

- **One server, two ways to find it.** `PostgresServer` already hid how the server was found
  behind `database`, `drop` and `stop`. A named server replaces the container's start and the
  container's disposal by the drop of what the run made; the rest (a template migrated once, a
  copy per test) is shared.
- **Names that cannot collide and cannot hurt.** A scratch name carries the process id, and the
  only functions that create or drop refuse any other name, so a bug or a wrong URL cannot drop
  `postgres` or a developer's database.
- **The runner is processes and a few settings.** Everything `compose.e2e.yaml` decides (the arena's
  pace, the budget, the dummy key, the fake's address) is a function of the ports and the
  database (`stackSettings`), tested; the process handling (`Services`) is tested with real child
  processes, including one that ignores SIGTERM.

### Related ADRs

ADR-009 (PostgreSQL), ADR-010 (scope), ADR-013 (the operator's commands). No new ADR: this is a way
to run what the ADRs decided, not a decision of the architecture.

### Code Quality Considerations (Coding Standards IDs)

- **Y415**, **Z303**: tests first, real servers over mocks; **PY500**, **PY501**: errors named for
  what the developer can do; **PY401**: docstrings; **TZ201**: no default exports; **Z309**: no
  secret in an output.

## Detailed Component Design

- **C001-TEST-SERVER** (`server_postgres.py`): `PostgresServer(start, environ, process_id)`;
  `database(migrated=)`, `drop(url)`, `maintenance_url()`, `stop()`; `NATIVE_URL`
  (`BG_TEST_DATABASE_URL`); `unavailable` names the variable.
- **C002-SCRATCH** (`scratch_database.py`): see F002.
- **C003-LOCAL** (`local_postgres.py`): `LocalPostgres(data_dir, port, environ)` with `up`, `down`,
  `status`, `url`, `maintenance_url`, `server_options`; `find_program`, `listening`.
- **C004-RUNNER** (`native-stack.ts`): `cleanEnvironment`, `stackSettings`, `chooseProjects`,
  `playwrightArguments`, `freePort`, `Services` (`start`, `untilHealthy`, `untilExit`, `stopAll`,
  `names`); `app-server.ts`'s `stopServer` takes a grace time. `e2e-native.ts` strings them
  together.
- **C005-MAKE** (`Makefile`): `db-local-up`, `db-local-down`, `db-local-url`, `e2e-native`;
  `.gitignore` lists `/.local/`.

## Testing Strategy

- **U001**: `test_scratch_database.py` (names, URLs, the refusals before connecting, a real server's
  create and drop, the command, the canary password), `test_postgres_availability.py` (the skip's
  message), `test_local_postgres.py` (URLs, options, finding the programs, the messages).
- **I001**: the test server on a named server (the session's own server serves as the "existing"
  one, container or native): the names, the template's drop, other databases untouched, two runs
  side by side, a named server that is not there (fails, never skips, no password in the message).
  `test_local_postgres.py` starts a real server in a temporary folder on a free port: TCP only,
  the data kept across a restart, a port taken, a migration.
- **U002**: `native-stack.test.ts` (the settings against `compose.e2e.yaml`'s, the choice of
  browsers, the arguments, a free port, the services with real children).
- **E001**: `make e2e-native`, in memory and with a database, in Chromium, WebKit and the iPhone
  profile.
- **M001**: `make db-local-up`, `make db-migrate`, the API on it, `make db-local-down`.

## Risk Assessment

- **R001-DIFFERENT-SERVER**: the tests run on the developer's PostgreSQL, whose version or locale may
  differ from `postgres:17.11` of the container. CI keeps the container, which is the reference;
  a local pass is a good sign, not the proof.
- **R002-ORPHAN**: a killed run leaves a child. `Services` stops its children on success, failure
  and SIGINT or SIGTERM; a SIGKILL of the runner itself leaves them, as it would any process
  manager. The ports are free ones, so a stray server cannot clash with the next run.
- **R003-ONE-PORT**: two checkouts use 55440 for their development database; the second gets the
  message of E003 and sets `BG_LOCAL_DB_PORT`.

## Open Questions

Every question is decided for this ticket.

### Q001-VARIABLE
**Decision:** one variable for the tests, `BG_TEST_DATABASE_URL`, holding the **maintenance
database's** URL (`.../postgres`), and one for the browser run, `E2E_DATABASE_URL`, of the same
kind. **Rationale:** the tests and the run make databases, so they need a server, not a database;
two names keep an exported test URL from silently turning an in-memory `make e2e-native` into a
PostgreSQL run. **Impact:** `E2E_DATABASE_URL=$BG_TEST_DATABASE_URL make e2e-native` is the one
line to use both.

### Q002-FAIL-NOT-SKIP
**Decision:** a `BG_TEST_DATABASE_URL` that cannot be used fails the test whatever `CI` says.
**Rationale:** the skip exists for a machine that has no PostgreSQL; a developer who named a server
asked for those tests, and a skip would let a wrong port look like a pass. **Impact:** the message
names the variable, the server's host and port and the error, never the password.

### Q003-NAMES
**Decision:** `bg_test_<process id>_template`, `bg_test_<process id>_<n>` and `bg_e2e_<process
id>_<random>`. The container path uses the same names. **Rationale:** the process id keeps two
runs on one server apart, the prefix is the guard of N003, and one scheme means one code path.
**Impact:** the old `migrated_template` and `test_<n>` names are gone; nothing else used them.

### Q004-LOCAL-DB-IN-PYTHON
**Decision:** the development database is a Python script (`local_postgres.py`) that the Makefile
calls, not shell in the Makefile. **Rationale:** it has logic (is it running, is the port taken,
which programs, the message) that is tested, including against a real server in a temporary
folder; a Makefile recipe would not be. It runs under `uv run`, which every other target does.
**Impact:** `make db-local-*` need `uv`, as the rest of the project does.

### Q005-NEW-TARGET
**Decision:** `make e2e-native` is a new target beside BG-77's `make e2e-prod`, which stays as the
quick one (one or two specs, in memory, `ARGS`). They share `app-server.ts`'s `stopServer`.
**Rationale:** `e2e-prod` is how a spec is tried; `e2e-native` is `make e2e-stack` without
containers: all the projects, the fake and the bridge, a database, and the settings of
`compose.e2e.yaml`. Merging them would give one target two jobs and make its default (all browsers,
a probe of Firefox) wrong for the quick run. **Impact:** two targets that serve the same build.

### Q006-PRODUCTION-BUILD
**Decision:** the app serves `frontend/dist` (`BG_STATIC_DIR`), as the image does, and Vite does
not run. **Rationale:** the stack suite is defined against production (BG-30 Q001: one origin for
the page, the API and the sockets); the dev server would add a proxy that production does not
have. **Impact:** the target builds first, about ten seconds.

### Q007-SCRATCH-DB-FOR-E2E
**Decision:** with `E2E_DATABASE_URL` the run makes its own database, migrated, and drops it at
the end; it does not use the database the URL names. **Rationale:** `compose.e2e.yaml`'s database is
empty at every start (a tmpfs), and the operator's specs read the day's spend and tokens, which an
earlier run's data would change; the developer's own database must never be what a test run
writes to. **Impact:** a server is needed, not a database.

### Q008-CHROMIUM-ONLY
**Decision:** `make e2e-native` runs Chromium alone, plus the operator project with a database.
`E2E_PROJECTS=chromium,webkit,mobile-safari,firefox` (or `all`) opts in to the others, and the
runner says that they are not muted. **Rationale:** the owner heard the game's sounds from their
speakers during a WebKit run (2026-12-26): Playwright launches Chromium muted and nothing else,
so the other three engines play aloud. An earlier version of the runner ran every profile and
probed Firefox, which does not launch on the owner's machine (BG-77 Q007); both were dropped.
**Impact:** the default run is quiet and covers one engine; the engines that Chromium does not
cover (WebKit, Firefox) are the owner's call, and `make e2e-stack` runs them in the Linux image.
The in-memory run that was made before the change ran Chromium, WebKit and the iPhone profile
(Q011's record).

### Q009-FREE-PORTS
**Decision:** the app, the fake and the bridge take ports that the operating system gives
(`freePort`), not 8000, 8272 and 8300. **Rationale:** the ticket's rule that ports clash with nothing,
on a machine where several checkouts and agents run servers. **Impact:** the port changes at
each run; the output and the logs say it, and the browsers get it from `E2E_BASE_URL`.

### Q010-CLEAN-ENVIRONMENT
**Decision:** the stack's processes get the environment of this machine without any `BG_*`,
`ANTHROPIC_*`, `OPENAI_*` or `E2E_*` variable, and then the stack's own. **Rationale:** the compose
file pins every setting "so that nothing from this machine's environment or `.env` reaches the
stack"; the native run keeps the same promise, and a real key in a shell can never be sent to the
fake or spent. **Impact:** `E2E_PROJECTS` and `E2E_DATABASE_URL` are read by the runner and removed
from what its children see.

### Q011-QUIET
**Decision:** every Playwright context starts with the stored preference `bg.preferences.v1` =
`{"version":1,"sound":false}` for the app's origin, set by `use.storageState` in the stack and
playground configs (`soundOff(baseURL)`, `e2e/support/sound.ts`); a spec that stores its own
preferences (the accessibility sweep) writes `sound: false` in them; a spec of the sound opts back in
with `test.use({ storageState: soundOn(baseURL) })`. **Rationale:** `storageState` is a documented
context option that is set once at the start, so a page that changes another preference and reloads
keeps what it wrote (an init script would have to guard against overwriting that), and manual
`browser.newContext()` calls inherit it. **Impact:** no spec tests the sound today, so none opts
in; `e2e/stack/sound.spec.ts` checks, through the settings page, that a page, a context made by
hand and a reload keep it off and that `soundOn` turns it on. It was verified in Chromium only, at
the owner's request: that WebKit and Firefox are quiet too is **not verified**.
