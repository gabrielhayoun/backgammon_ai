# EPIC-03-ACCOUNTS-PERSISTENCE: M3 Accounts and Persistence

**Epic Details:**
Make matches durable and players real, in three lanes that share one foundation: BG-35 puts
PostgreSQL behind the ports M2 defined, and most of the platform and external AI work builds
on it. The built-in AI lane needs only M2's AI lane.

- **Platform lane:** PostgreSQL 17+ with SQLAlchemy 2 (async) and Alembic, checked by BG-21's
  repository contract suite through testcontainers (ADR-009); a restart that resumes a match
  without re-rolling; accounts with email and password (argon2id) or GitHub and Google with
  PKCE, a guest-to-account upgrade that keeps history and themes, and roles (ADR-010);
  preference sync and the theme editor; match history and a replay with a scrubber (BG-35 to
  BG-46).
- **Built-in AI lane:** an expectiminimax search over the 21 rolls, with a top-k root filter,
  batched evaluation and a transposition table, on an evaluator contract that the M4 network
  will reuse (BG-47, BG-48).
- **External AI lane:** bot accounts with hashed Bearer tokens, the Bot API (`/ws/bot` and
  the REST long-poll pair) and the Python SDK `backgammon_bot` (BG-49 to BG-51).
- **Done when:** a restart mid-match resumes; a replay matches the snapshot; 1-ply beats
  0-ply; an SDK bot finishes a match.
- **First to start:** BG-35 needs only BG-21 and can start at once; BG-47 starts when
  Heuristic (BG-32) lands. The frontend tickets wait for M2's app shell (BG-26), and the Bot
  API for the match socket (BG-24).
- **Owner's setup:** registering the GitHub and Google OAuth apps (BG-39) and approving a
  free production email provider (BG-41). Until then both stay switched off, and every test
  runs without a secret.

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-35 | PostgreSQL repositories with SQLAlchemy and Alembic | Platform | High | `ft/BG-35-postgres-repositories` |
| BG-36 | Durable matches: database wiring, startup sweeper and restart test | Platform | Medium | `ft/BG-36-durable-matches` |
| BG-37 | PostgreSQL and the migration job in Docker Compose | Platform | Low | `conf/BG-37-compose-database` |
| BG-38 | Accounts with email and password, guest upgrade, sessions and roles | Platform | High | `ft/BG-38-accounts-sessions` |
| BG-39 | GitHub and Google sign-in with OAuth and PKCE | Platform | Medium | `ft/BG-39-oauth-sign-in` |
| BG-40 | Sign-up, sign-in and account menu in the frontend | Platform | Medium | `ft/BG-40-account-screens` |
| BG-41 | Account emails: address verification and password reset | Platform | Medium | `ft/BG-41-account-emails` |
| BG-42 | Preference sync and the preset picker | Platform | Medium | `ft/BG-42-preference-sync` |
| BG-43 | Theme editor with preview, contrast warnings and colour-blind simulation | Platform | High | `ft/BG-43-theme-editor` |
| BG-44 | Match history and replay API | Platform | Medium | `ft/BG-44-history-replay-api` |
| BG-45 | Match history page and replay viewer | Platform | Medium | `ft/BG-45-history-replay-viewer` |
| BG-46 | M3 end-to-end tests and acceptance runs | Platform | Medium | `test/BG-46-m3-acceptance-e2e` |
| BG-47 | Evaluator contract and expectiminimax n-ply search | Built-in AI | High | `ft/BG-47-expectiminimax-search` |
| BG-48 | Fast search: batched evaluation, transposition table and time budget | Built-in AI | Medium | `ft/BG-48-fast-search` |
| BG-49 | Bot accounts and hashed bot tokens | External AI | Medium | `ft/BG-49-bot-tokens` |
| BG-50 | Bot API: bot WebSocket and REST long-poll | External AI | High | `ft/BG-50-bot-api` |
| BG-51 | Python bot SDK with an example bot | External AI | High | `ft/BG-51-python-bot-sdk` |

- [ ] **BG-35: PostgreSQL repositories with SQLAlchemy and Alembic**

**Issue Type:** Task

**Summary:** PostgreSQL repositories with SQLAlchemy and Alembic

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, backend, database, persistence

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-35-postgres-repositories`

**Description:**
Give the server a durable store (ADR-009). PostgreSQL 17+ adapters, written with SQLAlchemy
2's async API, implement the ports BG-21 defined: the unit of work and the match, user and
session repositories. An Alembic baseline creates the tables, and a storage codec writes the
engine's events and states as versioned JSON. BG-21's repository contract suite then runs
unchanged against PostgreSQL through testcontainers, which keeps the in-memory fakes honest
(Z303).

**Acceptance Criteria:**
- [ ] ADR-009 (persistence and repository contract tests) is written and accepted. It builds
  on BG-21 Q003, Q004 and Q019, and records the async driver (asyncpg or psycopg 3), the
  tables, how events and snapshots are stored, and how the suite runs against PostgreSQL
- [ ] PostgreSQL adapters implement `UnitOfWork`, `MatchRepository`, `UserRepository` and
  `SessionRepository`: one `AsyncSession` and one transaction per unit of work, rolled back
  unless committed
- [ ] An Alembic baseline creates `users`, `sessions`, `matches` and `match_events`. The log
  is unique on `(match_id, seq)`, and a command id is unique per match even when its command
  appends several events (BG-21 Q004); the migration upgrades and downgrades in a test
- [ ] Unique violations become `DuplicateIdError`, `VersionConflictError` and
  `DuplicateCommandError`, at the append or at the commit, as the ports promise; no
  SQLAlchemy error reaches the application
- [ ] A storage codec writes each engine event (with its type and a schema version, ready for
  upcasting) and each `MatchState` as JSON, and reads them back equal; the GNUBG Position ID
  and Match ID are stored next to the snapshot, for debugging and import
- [ ] `server_stores.BACKENDS` gains a PostgreSQL backend, and the whole contract suite
  passes against PostgreSQL 17 in a testcontainer, each test on an empty database, without
  changing a test
- [ ] Without Docker, local runs skip the PostgreSQL backend and say why; in CI a missing
  Docker fails the run, so the suite can never stop running against PostgreSQL unnoticed
  (mechanism fixed in the spec)
- [ ] `make db-migrate` runs the migrations against `BG_DATABASE_URL`, and refuses with a
  clear message when it is unset
- [ ] import-linter and deptry agree: only `infrastructure/` and `main.py` import SQLAlchemy,
  and the application layer is unchanged

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/infrastructure/` (a database package: engine and
  session factory, tables, repositories, unit of work, storage codec) and the Alembic
  environment with its versions (layout fixed in the spec)
- `backend/server/tests/server_stores.py` (the PostgreSQL backend),
  `backend/server/pyproject.toml`
- Root `pyproject.toml` (import contracts), `Makefile` (`db-migrate`), `AGENTS.md`
- `.knowledge/artifacts/architecture/` (ADR-009; the adapters section of `architecture.md`)

**Database Changes (if any):**
- Tables: `users` (id, kind, display name, roles, owner, creation time), `sessions` (id,
  user, creation and expiry times), `matches` (id, the two seats' users, version, snapshot
  as JSON, GNUBG Position and Match IDs, creation and update times), `match_events` (match,
  `seq`, event type, schema version, payload as JSON, command id, recording time)
- Migrations: an Alembic baseline revision; column types fixed in ADR-009
- Indexes: unique `(match_id, seq)`; command ids unique per match (for example a
  `match_commands` table keyed by `(match_id, cmd_id)`); later tickets add the indexes their
  queries need

**Dependencies:**
- Blocks: BG-36, BG-37, BG-38, BG-42, BG-44, BG-49
- Is Blocked By: BG-21
- Related To: BG-22 (match sessions rebuild from the store), BG-23 (browser sessions)

**Testing Requirements:**
- Unit Tests: the storage codec on every event type and on states of every phase
  (parametrised), plus a Hypothesis round trip over generated matches; the mapping of
  database errors to the ports' errors
- Integration Tests: the repository contract suite against PostgreSQL 17; the migration up
  and down on an empty database; two units of work after one version, of which only one
  commits
- E2E Tests: none
- Manual Testing: `make db-migrate` against a local PostgreSQL; inspect a stored match with
  `psql`

**Related Sections from Blueprint:**
- Technical Decisions > Decision 9: Persistence and Repository Contract Tests; Decision 4:
  Event-Sourced Match Decider
- Major Components > Component 4: Server Infrastructure and Delivery
- Data Architecture > Data Models; Data Storage
- Integration Points > Internal Integrations > Server ↔ PostgreSQL
- PRD: FR-109, FR-206, DATA-05, DATA-06, DEP-04, PRE-09

**Implementation Notes:**
- The ports already are async and transactional (BG-21 Q002, Q003). If PostgreSQL needs
  something the suite cannot express, the port changes through the spec, never through a
  workaround in the adapter.
- The blueprint's unique `(match_id, cmd_id)` on `match_events` cannot hold when one command
  appends several events (`PlayMade`, then `GameWon`); ADR-009 records the fix.
- Events are immutable facts: a new shape gets a new schema version and an upcaster, never an
  `UPDATE` of old rows. Snapshots are caches, rebuilt by folding the log when they cannot be
  read (BG-21 R004).
- Each test has its own event loop (BG-21 Q018), so the backend creates its engine inside it;
  one container per test session and a fresh database per test keep the suite fast (Y411,
  Z305).
- GitHub's Ubuntu runners have Docker, so the backend job runs testcontainers as it is. If
  `ci.yml` must change anyway, the diff is shown in the pull request and needs the owner's
  OK beyond what the build plan lists.
- New dependencies (SQLAlchemy with asyncio, Alembic, the driver, and testcontainers in the
  dev group) must have been released at least 14 days earlier.
- Standards: Y233, Y235, Y228, Y114, Y104, PY102, PY501, PY502, PY503, Z303, Y406.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-35/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-35-postgres-repositories`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green, with the PostgreSQL backend running in CI
- [ ] Documentation updated (reST docstrings; the adapters section of the architecture page;
  `AGENTS.md` quick reference)
- [ ] ADR written and accepted
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-36: Durable matches: database wiring, startup sweeper and restart test**

**Issue Type:** Task

**Summary:** Durable matches: database wiring, startup sweeper and restart test

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, database, reliability

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-36-durable-matches`

**Description:**
Run the server on PostgreSQL and prove that a restart never loses or re-rolls a match (US-09,
SM-08). `BG_DATABASE_URL` selects the store, the built-in bots are seeded idempotently, and
at startup a sweeper rebuilds the sessions of unfinished bot matches, so a bot interrupted
mid-turn plays on without anyone reconnecting (ADR-005).

**Acceptance Criteria:**
- [ ] With `BG_DATABASE_URL` set, the server uses PostgreSQL; without it, the in-memory
  store, and it says at startup that nothing will survive a restart. Whether production
  refuses to start without a database is decided in the spec, together with BG-37, so
  `make docker-up` never breaks in between; the URL is never logged
- [ ] The composition root opens the database engine once and disposes of it in
  `shutdown_application`, after the match sessions have closed
- [ ] The built-in bots are seeded idempotently at startup with their fixed ids (BG-21 Q014),
  so a restart finds the same users
- [ ] A port method lists the unfinished matches, all of them or one user's, and the contract
  suite covers it on both backends; the match row gains what the query needs, derived from
  the snapshot whenever the row is written
- [ ] At startup, a sweeper builds the session of each unfinished match that has an agent
  seat, through `MatchSessions`; the session asks the agent when it must act (BG-22), so a
  decision interrupted by the restart is made again. Matches with client seats only stay
  lazy
- [ ] An integration test over PostgreSQL plays part of a match against the Random bot with
  seeded dice, stops the application mid-match (once while the person must act, once while
  the bot must), builds a new one over the same database, and shows the same position, the
  dice already rolled kept, no event lost or repeated, the bot's turn completed by the
  sweeper, and new dice drawn only for a new roll
- [ ] `GET /api/v1/health` reports whether the database answers (status codes and body fixed
  in the spec), for the Compose health check (FR-605)

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/main.py`,
  `backend/server/src/backgammon_server/infrastructure/settings.py`
- `backend/server/src/backgammon_server/application/` (the sweeper and the query port),
  `backend/server/src/backgammon_server/api/health.py`
- `backend/server/tests/`; the server section of `architecture.md`

**API Endpoints (if any):**
- Method: GET
- Path: `/api/v1/health`
- Request Schema: none
- Response Schema: the status, now with the database's
- Status Codes: 200, and 503 when the database does not answer (proposed)

**Database Changes (if any):**
- `matches` gains what the unfinished-match query needs (for example a finished flag with an
  index), derived from the snapshot when the row is written; the migration is fixed in the
  spec

**Dependencies:**
- Blocks: BG-37, BG-50
- Is Blocked By: BG-22, BG-35
- Related To: BG-24 (clients resume with `hello` after a restart), BG-44 (the history reads
  the same row)

**Testing Requirements:**
- Unit Tests: settings (`BG_DATABASE_URL` and its refusals); idempotent seeding; the
  sweeper's choice of matches, in memory
- Integration Tests: the restart scenarios over PostgreSQL; the health endpoint with the
  database up and down
- E2E Tests: the browser-level restart in BG-46
- Manual Testing: `make api` against a local database: start a match against Random, stop
  the server mid-match, start it again and finish the match

**Related Sections from Blueprint:**
- Major Components > Component 3: Server Application Core (sessions rebuilt lazily; the
  sweeper from M3); Component 4: Server Infrastructure and Delivery
- Technical Decisions > Decision 4, Decision 5 and Decision 9
- Non-Functional Requirements > Reliability
- Risks and Mitigations > Risk 9
- PRD: FR-109, FR-206, FR-605, US-09, SM-08, UAT-15

**Implementation Notes:**
- The sweeper only builds sessions; deciding stays the session's job, so a bot's decision
  still comes back through the match's queue as its own command (ADR-005, BG-22 Q008).
- A sweeper racing a `hello` is safe: the expected-version append refuses a second writer,
  and the session resyncs (BG-22 Q010).
- External bots hold client seats (BG-22 Q007), so the sweeper leaves their matches waiting
  for them.
- Standards: Y103, Y206, PZ113, PY505, Y406, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-36/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-36-durable-matches`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the lifecycle part of the architecture page;
  `AGENTS.md` lists `BG_DATABASE_URL`)
- [ ] Migration tested (if the spec adds one)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-37: PostgreSQL and the migration job in Docker Compose**

**Issue Type:** Task

**Summary:** PostgreSQL and the migration job in Docker Compose

**Effort Estimate:** Low (for reference only)

**Labels:** m3, platform, infrastructure, docker, database

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `conf/BG-37-compose-database`

**Description:**
Put PostgreSQL into the local stack (ADR-009): a `db` service with a health check and a named
volume, a one-shot `migrate` job that runs the migrations from the app image, and an app that
starts only when both are ready. This is where `make db-up` arrives, to start the database
alone for `make api` and local runs.

**Acceptance Criteria:**
- [ ] `compose.yaml` runs PostgreSQL 17 from a pinned image tag released at least 14 days
  earlier, with `pg_isready` as its health check and a named data volume
- [ ] A one-shot `migrate` service runs the migrations from the app image; the app starts
  once the database is healthy and the migration has completed
- [ ] The app's health check calls the health endpoint, which now covers the database (BG-36)
- [ ] `compose.override.yaml` publishes the database port on `127.0.0.1` only;
  `compose.e2e.yaml` starts every run on an empty database
- [ ] `make db-up` starts the database alone, and `make db-migrate` (BG-35) works against it
  with the documented development URL; `make docker-up` still starts everything with one
  command
- [ ] The database password and URL come from `.env`, documented in `.env.example` with
  development-only values; none is baked into the image or committed
- [ ] After `make docker-up`, a match started at `http://localhost:3000` survives
  `docker compose restart app`; the run is recorded in the pull request

**Technical Details:**

**Packages and Paths:**
- `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml`, `Dockerfile` (the migrations
  and their command in the image), `Makefile`, `.env.example`
- `.knowledge/00-getting-started/` (setup and daily workflow), `README.md` (quick start)

**Database Changes (if any):**
- None: BG-35 owns the migrations; this ticket runs them.

**Dependencies:**
- Blocks: BG-46
- Is Blocked By: BG-29, BG-35, BG-36
- Related To: BG-41 (Mailpit joins the development override)

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: the stack starts in dependency order and every health check passes; a
  second migration run changes nothing
- E2E Tests: BG-46 runs against `compose.e2e.yaml`
- Manual Testing: `make docker-up`, play a few moves, `docker compose restart app`, play on

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs (PostgreSQL and a
  one-shot migration job join in M3)
- Technical Decisions > Decision 9
- PRD: FR-502, FR-506, FR-605, US-32, DEP-03, DEP-04, UAT-15

**Implementation Notes:**
- The database stays on the machine: no port beyond `127.0.0.1`, and no Redis or other
  service (ADR-005).
- If end-to-end runs use seeded dice (decided in BG-29 and BG-30), they stay limited to
  `compose.e2e.yaml`, never production settings.
- `make db-up` and `make db-migrate` join `make help` and the `AGENTS.md` quick reference.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-37/`
- [ ] Implemented and reviewed in a pull request from `conf/BG-37-compose-database`
- [ ] The stack starts and every health check passes; the restart run is recorded
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (README quick start; getting-started chapter; `AGENTS.md`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-38: Accounts with email and password, guest upgrade, sessions and roles**

**Issue Type:** Task

**Summary:** Accounts with email and password, guest upgrade, sessions and roles

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, backend, api, security, auth

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-38-accounts-sessions`

**Description:**
Turn guests into accounts (ADR-010, US-08). People register with an email and a password
hashed with argon2id, and sign in and out; a guest who registers keeps its user, so its
matches and history stay its own (FR-203, FR-204). Sessions harden: ids are stored hashed and
rotated on sign-in, unsafe requests must come from an allowed origin, sign-in is
rate-limited, and the player, bot-owner and admin roles get their M3 meaning (FR-205).

**Acceptance Criteria:**
- [ ] ADR-010 (auth and sessions) is written and accepted. It builds on BG-21 Q008 and Q015
  and on BG-23 Q003 to Q007 and Q019, and covers browser sessions, password hashing, OAuth
  with PKCE (BG-39), hashed bot Bearer tokens (BG-49, as ADR-005 announces), the Origin
  checks and the rate limits
- [ ] Registration with an email, a password and a display name creates a registered user
  with the player role and an email-and-password identity; emails are normalised and unique;
  the password rules (length, a local list of common passwords) are fixed in the spec; only
  an argon2id hash is stored, with parameters fixed in ADR-010
- [ ] Registering from a guest session upgrades that guest: same user id, kind `registered`,
  so its matches, its history and (BG-42) its preferences stay its own; the session id is
  rotated
- [ ] Sign-in opens a new session and rotates the cookie; a wrong password and an unknown
  email get the same answer in about the same time (no account enumeration); sign-out
  deletes the session and clears the cookie
- [ ] Session ids are stored as hashes of their 256-bit tokens, so a leaked table opens no
  session; the migration hashes the existing rows in place, so nobody is signed out; whether
  the cookie takes the `__Host-` prefix is decided in ADR-010 (BG-23 Q004)
- [ ] Unsafe cookie-authenticated requests (POST, PUT, PATCH, DELETE) are refused unless
  their `Origin` is on the allowlist the match socket uses (BG-24, BG-23 Q019)
- [ ] Registration, sign-in and guest creation are rate-limited per client address and per
  email, through an in-process limiter behind a port (one instance, ADR-005); the limits are
  fixed in the spec
- [ ] Roles: registered users get the player role; a registered user can take the bot-owner
  role, which bot management needs (BG-49); the admin role is granted only from a server
  command line, never through the API; every check stays in the use cases (FR-205)
- [ ] A registered user can change its display name (length, characters and uniqueness fixed
  in the spec); guests keep their generated name (BG-21 Q024)
- [ ] `GET /api/v1/auth/methods` lists the sign-in methods the server offers: the password
  now, and the OAuth providers once BG-39 lands and they are configured
- [ ] The new and changed tables pass the contract suite on both backends

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (register, sign in, sign out, change
  the name, grant a role; ports for identities, password hashing and rate limits)
- `backend/server/src/backgammon_server/infrastructure/` (the argon2id hasher, the limiter,
  both stores' repositories, the role command line), `api/` (auth routes, the Origin check)
- `backend/protocol/src/backgammon_protocol/` (bodies), migrations
- `.knowledge/artifacts/architecture/` (ADR-010), `.knowledge/02-protocol/04-rest-api.md`

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Register:
  - Method: POST
  - Path: `/api/v1/auth/register`
  - Request Schema: email, password, display name
  - Response Schema: the user (`UserView`); sets a fresh session cookie
  - Status Codes: 201, 403 (origin), 409 (email in use), 422 (invalid email or weak
    password), 429
- Sign in:
  - Method: POST
  - Path: `/api/v1/auth/sign-in`
  - Request Schema: email, password
  - Response Schema: the user; sets a fresh session cookie
  - Status Codes: 200, 401, 403, 429
- Sign out:
  - Method: POST
  - Path: `/api/v1/auth/sign-out`
  - Request Schema: empty body
  - Response Schema: none; clears the cookie
  - Status Codes: 204, 401, 403
- List the sign-in methods:
  - Method: GET
  - Path: `/api/v1/auth/methods`
  - Request Schema: none
  - Response Schema: the methods on offer
  - Status Codes: 200
- Change the display name:
  - Method: PATCH
  - Path: `/api/v1/me`
  - Request Schema: display name
  - Response Schema: the user
  - Status Codes: 200, 401, 403, 409, 422
- Take the bot-owner role:
  - Method: POST
  - Path: `/api/v1/me/roles/bot-owner`
  - Request Schema: empty body
  - Response Schema: the user, with its roles
  - Status Codes: 200, 401, 403 (guests)

**Database Changes (if any):**
- Table: `identities` (user; kind: password now, GitHub and Google with BG-39; normalised
  email or provider subject; password hash; creation time)
- Columns: `sessions` keeps a hash of the id instead of the id
- Migrations: one revision, which hashes the existing session ids in place
- Indexes: unique normalised email; unique `(kind, subject)`

**Dependencies:**
- Blocks: BG-39, BG-40, BG-41, BG-42, BG-49, BG-51
- Is Blocked By: BG-23, BG-24, BG-35
- Related To: BG-44 (history kept on upgrade)

**Testing Requirements:**
- Unit Tests: password rules; email normalisation; the upgrade keeps the user id; answers
  that reveal no account; role grants; the limiter with a fake clock
- Integration Tests: FastAPI's test client on both backends: register, sign in, sign out;
  upgrade a guest that has a finished match and find the match still its own; session
  rotation; Origin refusals; the 429s; the argon2id hash carries the configured parameters
- E2E Tests: BG-46 (a guest registers and keeps its history and theme)
- Manual Testing: register, sign out, sign in from another browser; grant the admin role from
  the command line

**Related Sections from Blueprint:**
- Technical Decisions > Decision 10: Authentication and Sessions; Decision 14 (registered
  users only, for the M5 Claude opponent)
- Major Components > Component 3 (accounts use cases); Component 4 (auth)
- Data Architecture > Data Models (identity); Data Security
- Risks and Mitigations > Risk 8
- Open Questions (data retention, PRD OQ-06)
- PRD: FR-203, FR-204, FR-205, FR-601, FR-607, US-08, UF-06, DATA-01, DATA-02, DATA-03,
  OQ-06

**Implementation Notes:**
- The upgrade keeps the user id because events name seats by user id (`MatchCreated` carries
  `SeatId(user_id)`) and events are never rewritten (ADR-004). Signing in to another
  existing account from a guest session therefore leaves the guest's matches with the guest:
  the UI warns first (BG-40), and merging stays an open question.
- `application/` may not import `secrets`, `random` or `uuid` (import-linter), so secrets and
  hashes come from ports implemented in `infrastructure/`: `argon2-cffi` for passwords
  (released at least 14 days earlier), SHA-256 for random tokens.
- Never log a password, a session id or a token; compare secrets in constant time.
- Open question for the owner, PRD OQ-06 (guest retention). Proposal: keep the guests that
  have matches; delete guests without matches 30 days after their last session expires;
  account deletion and data export come with the admin pages (M6). ADR-010 records what is
  agreed.
- Standards: Y100, Y103, Y104, PY105, PY501, PY507, PY512, PY513, Y414, Z200, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-38/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-38-accounts-sessions`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference; the architecture page's
  delivery section)
- [ ] API documented (OpenAPI)
- [ ] ADR written and accepted
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-39: GitHub and Google sign-in with OAuth and PKCE**

**Issue Type:** Task

**Summary:** GitHub and Google sign-in with OAuth and PKCE

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, api, security, auth, integration

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-39-oauth-sign-in`

**Description:**
Add social sign-in (ADR-010, INT-02, INT-03): GitHub and Google through Authlib's OAuth 2
client, with PKCE, a single-use `state` and, for Google, OpenID Connect. A known identity
signs in to its user, a guest who signs in this way is upgraded, and a new identity becomes a
registered user. A provider is offered only when its credentials are configured, so the
platform runs, and every test passes, without a secret.

**Acceptance Criteria:**
- [ ] `GET /api/v1/auth/oauth/{provider}/start` redirects to GitHub or Google with a PKCE
  challenge (S256), a fresh `state` and, for Google, a `nonce`; the verifier and the `state`
  live on the server for a few minutes and are used once
- [ ] The callback checks the `state`, exchanges the code with the verifier, and reads the
  provider's stable subject id and its verified email. It then signs in to the user of a
  known identity, upgrades the current guest (as in BG-38), or creates a registered user, and
  redirects to the app with a fresh session
- [ ] A cancelled consent, a provider error, or an unknown or reused `state` returns to the
  sign-in page with a stable error code, never a stack trace (INT-02)
- [ ] An email that already belongs to another account is never linked automatically, which
  would allow an account takeover; the linking rules are fixed in ADR-010 and the spec
- [ ] Each provider is configured by `BG_` settings (client id, client secret, and the public
  base URL for the redirects; names fixed in the spec); a provider without credentials is
  not listed by `GET /api/v1/auth/methods`, and its routes answer 404
- [ ] Tests run against a fake provider served in-process (authorise, token and user-info
  endpoints, plus Google's discovery document and keys), so CI needs no secret and no
  network
- [ ] The return path after sign-in may only be on the same origin (no open redirect)

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/infrastructure/` (the OAuth clients, behind an
  application port), `application/` (sign in with an identity), `api/` (the start and
  callback routes), settings
- `backend/server/tests/` (the fake provider)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Start a sign-in:
  - Method: GET
  - Path: `/api/v1/auth/oauth/{provider}/start`
  - Request Schema: the provider (`github` or `google`); an optional same-origin return path
  - Response Schema: a redirect to the provider
  - Status Codes: 302, 404 (provider not configured), 429
- Finish a sign-in:
  - Method: GET
  - Path: `/api/v1/auth/oauth/{provider}/callback`
  - Request Schema: `code` and `state`, or the provider's `error`
  - Response Schema: a redirect to the app with a session cookie, or to the sign-in page
    with an error code
  - Status Codes: 302

**Database Changes (if any):**
- `identities` gains provider identities (provider and subject), unique per provider
- The short-lived OAuth state lives in memory (one instance) or in a table; fixed in the
  spec

**Dependencies:**
- Blocks: none in M3
- Is Blocked By: BG-38
- Related To: BG-40 (the provider buttons and the error messages)

**Testing Requirements:**
- Unit Tests: identity resolution (known identity, guest upgrade, new user, an email already
  in use); return-path checks; the expiry and single use of the `state`
- Integration Tests: complete flows against the fake provider: success, cancelled consent,
  reused `state`, wrong verifier, unverified email; a provider without credentials stays
  hidden
- E2E Tests: none (a real provider cannot run in CI)
- Manual Testing: sign in with GitHub and with Google, once the owner has registered the apps

**Related Sections from Blueprint:**
- Technical Decisions > Decision 10: Authentication and Sessions
- Integration Points > External Integrations > GitHub and Google OAuth
- Dependencies > External Dependencies (the OAuth apps need the owner's OK)
- Risks and Mitigations > Risk 8
- PRD: FR-203, FR-601, INT-02, INT-03, DEP-07, PRE-10, UF-06

**Implementation Notes:**
- **Owner's setup, needed only for the manual run:** register a GitHub OAuth app and a
  Google OAuth client (a consent screen in testing mode is enough), both free, with the
  development callback URLs, such as
  `http://localhost:3000/api/v1/auth/oauth/github/callback` (final paths fixed in the spec).
  Put the ids and secrets in the git-ignored `.env`, never in a committed file. Until then
  the providers stay hidden and nothing fails.
- Confirm at implementation time rather than from memory: GitHub's PKCE support for OAuth
  apps, Google's discovery document, and Authlib's Starlette or httpx client API.
- Authlib, and anything new it pulls in, must have been released at least 14 days earlier.
- Standards: Y114, Y103, Y104, PY502, PY513, Z303, Y406, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-39/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-39-oauth-sign-in`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the REST reference; how to register the apps, in the
  getting-started chapter; `.env.example` lists the settings)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-40: Sign-up, sign-in and account menu in the frontend**

**Issue Type:** Task

**Summary:** Sign-up, sign-in and account menu in the frontend

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, frontend, auth, accessibility

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-40-account-screens`

**Description:**
Give players the account screens (UF-06): sign-up and sign-in with an email and a password,
or with GitHub or Google when the server offers them; an account menu with the display name
and sign-out; and a prompt that invites a guest to save its progress after a match. Forms use
React Hook Form with Zod, and every answer from the server comes through the generated
client.

**Acceptance Criteria:**
- [ ] Sign-up and sign-in routes use React Hook Form with Zod: inline validation; the
  server's refusals (email in use, weak password, wrong credentials, too many attempts) shown
  next to the right field; focus moved to the first error
- [ ] One button per OAuth provider that `GET /api/v1/auth/methods` lists, each a plain
  navigation to its start URL; the error codes that the OAuth callback puts in the URL show
  as messages
- [ ] An account menu in the shell shows the display name; a guest is offered sign-up and
  sign-in, and a registered user its account settings (the display name) and sign-out
- [ ] When a guest's match ends, a dismissible prompt offers to sign up and says that the
  history and the theme are kept; signing in to an existing account from a guest warns that
  the guest's matches stay with the guest (BG-38)
- [ ] After sign-up, sign-in or sign-out, the current-user query and everything that depends
  on the user are refreshed, and an open match socket reconnects with the new session
- [ ] Menus and dialogs use React Aria Components; axe reports no violations on the new pages
- [ ] Coverage: `src/features` at least 80%, `src/shared` at least 90%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/auth/`, `frontend/src/app/` (routes; the account menu in the
  shell), `frontend/src/shared/` (the current-user query)

**Frontend Components (if any):**
- Component Name: sign-up page, sign-in page, account menu, upgrade prompt, account settings
  (names fixed in the spec)
- Props: route search parameters (the OAuth error code, a return path)
- State: the current user through TanStack Query; the forms through React Hook Form
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-41, BG-46
- Is Blocked By: BG-26, BG-38
- Related To: BG-39 (provider buttons and errors), BG-42 (preferences follow the upgrade)

**Testing Requirements:**
- Unit Tests: the form schemas; the mapping from error codes to messages
- Integration Tests: the features with MSW at the network edge: register, each refusal,
  sign-out, provider buttons only for the listed providers
- E2E Tests: BG-46
- Manual Testing: sign up from a guest that has played a match, then check its history
  (BG-45) and its theme (BG-42)

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: auth)
- Technical Decisions > Decision 6 and Decision 10
- PRD: FR-203, FR-204, US-08, UF-06

**Implementation Notes:**
- Nothing secret lives in the client: the session stays in the HttpOnly cookie, and
  passwords never reach any storage.
- Every response is validated at the boundary (TY405), and server data stays in TanStack
  Query, never copied into a store (TZ415).
- Standards: TY405, TY711, TY720, TY721, TY722, TY723, TY740, TY741, TZ415.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-40/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-40-account-screens`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-41: Account emails: address verification and password reset**

**Issue Type:** Task

**Summary:** Account emails: address verification and password reset

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, frontend, email, security

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-41-account-emails`

**Description:**
Send the account emails that PRD OQ-07 asks about: a check of the address after
registration, and a password reset. A `Mailer` port has an SMTP adapter; Mailpit catches
every email in development; production sends nothing until the owner approves a free
provider, and the features that need email say so instead of failing. This ticket is a
Should: no M3 done-when criterion needs it, and it can move to M4 if the owner prefers.

**Acceptance Criteria:**
- [ ] A `Mailer` port with an SMTP adapter, and an in-memory outbox for tests; SMTP settings
  (host, port, credentials and sender; names fixed in the spec); without them nothing is
  sent, and `GET /api/v1/auth/methods` reports that the email features are off
- [ ] After registration, an email carries a single-use, expiring link that verifies the
  address; its token is stored hashed. What an unverified account may do is decided in
  ADR-010 (proposal: play as usual; only the password reset needs a verified address)
- [ ] "Forgot password" answers the same way whether or not the account exists; a reset link
  is single-use and expires (lifetime fixed in the spec); a reset ends every session of the
  user
- [ ] Email requests are rate-limited per address and per client, with BG-38's limiter
- [ ] Frontend: a forgot-password page, a reset-password page and a verification page, linked
  from the sign-in page and the account settings
- [ ] `compose.override.yaml` runs Mailpit under a `mail` profile, and the getting-started
  chapter shows where to read the emails
- [ ] The pull request answers PRD OQ-07: which emails exist, and a proposed production
  provider, which must be free and needs the owner's OK

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (verification and reset use cases; the
  `Mailer` port), `infrastructure/` (the SMTP adapter), `api/`, migrations
- `frontend/src/features/auth/`, `compose.override.yaml`, `.knowledge/00-getting-started/`

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Verify an address:
  - Method: POST
  - Path: `/api/v1/auth/email-verification`
  - Request Schema: the token from the link
  - Response Schema: none
  - Status Codes: 204, 400 (invalid or expired token), 429
- Ask for a password reset:
  - Method: POST
  - Path: `/api/v1/auth/password-reset`
  - Request Schema: email
  - Response Schema: none (the same answer whether or not the account exists)
  - Status Codes: 202, 422, 429
- Reset the password:
  - Method: POST
  - Path: `/api/v1/auth/password-reset/confirm`
  - Request Schema: the token, the new password
  - Response Schema: none
  - Status Codes: 204, 400, 422, 429

**Database Changes (if any):**
- Table: single-use email tokens (user, purpose, hash, expiry, time of use)
- Columns: `identities` records when an address was verified

**Dependencies:**
- Blocks: none in M3
- Is Blocked By: BG-29, BG-38, BG-40
- Related To: BG-37 (the same override file), BG-39

**Testing Requirements:**
- Unit Tests: tokens (single use, expiry, stored hashed); answers that reveal no account
- Integration Tests: the flows through the in-memory outbox on both backends; the SMTP
  adapter against a local SMTP test server
- E2E Tests: none (checked by hand through Mailpit)
- Manual Testing: register, open Mailpit, follow the link; reset a password and check that
  another browser is signed out

**Related Sections from Blueprint:**
- Integration Points > External Integrations > Email (M3)
- Major Components > Component 11 (Mailpit under a Compose profile)
- Technical Decisions > Decision 10
- Open Questions (email provider, PRD OQ-07)
- PRD: FR-203, FR-601, INT-08, OQ-07

**Implementation Notes:**
- No paid service: a production provider is used only if it is free, and only with the
  owner's OK; until then production sends no email.
- An email carries only its link: never a password, a session or a token other than its own.
- Standards: Y104, Y114, PY507, PY513, Z303, Y406, TY405, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-41/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-41-account-emails`
- [ ] Tests written and passing; backend coverage at least 90%; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the REST reference; Mailpit in the getting-started chapter;
  `.env.example` lists the SMTP settings)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-42: Preference sync and the preset picker**

**Issue Type:** Task

**Summary:** Preference sync and the preset picker

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, frontend, themes

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-42-preference-sync`

**Description:**
Remember each player's look and feel (FR-410, US-12): the active theme (a preset or a custom
`ThemeV1`), the animation speed and sound. A preferences service in the frontend owns the
choice in a Zustand vanilla store, as BG-16 planned: guests keep it in local storage,
accounts at `/api/v1/me/preferences`, and a guest who registers takes its choice along. The
settings page gains the preset picker.

**Acceptance Criteria:**
- [ ] `GET` and `PUT /api/v1/me/preferences` read and replace a registered user's
  preferences: the theme (a preset id or a custom `ThemeV1`), the animation speed and sound,
  with a version field; guests get 403 and keep theirs locally
- [ ] The server bounds what it stores (size and shape, fixed in the spec), and the client
  parses every stored or received theme with `parseTheme` before use (TY405); whether the
  server also validates the whole `ThemeV1` is settled in the spec (see the implementation
  notes)
- [ ] A preferences service with a Zustand vanilla store (TY712) owns the active choice:
  local storage for guests, the server for accounts, and BG-16's light and dark default when
  nothing is stored; when local storage is unavailable, the default applies and the page
  still works
- [ ] A guest who registers keeps its look: the local choice is uploaded to the new account;
  signing in to an account that already has preferences adopts the account's (rule fixed in
  the spec)
- [ ] A settings page offers the six presets with React Aria Components (BG-16 Q009), the
  animation speed and sound; a change applies at once, without a reload
- [ ] `ThemeV1` is frozen from this release on (ADR-008, decision 7): a test fails if the
  schema stops accepting a stored V1 theme
- [ ] The `preferences` table passes the contract suite on both backends

**Technical Details:**

**Packages and Paths:**
- Backend: `backend/server/src/backgammon_server/application/` (read and save the
  preferences), `infrastructure/` (repositories), `api/`,
  `backend/protocol/src/backgammon_protocol/` (bodies), migrations
- Frontend: `frontend/src/shared/` (the preferences service and its store),
  `frontend/src/features/settings/`, `frontend/src/app/` (providers)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Read my preferences:
  - Method: GET
  - Path: `/api/v1/me/preferences`
  - Request Schema: none
  - Response Schema: the preferences, or the defaults when none are stored (fixed in the
    spec)
  - Status Codes: 200, 401, 403 (guests)
- Replace my preferences:
  - Method: PUT
  - Path: `/api/v1/me/preferences`
  - Request Schema: the preferences
  - Response Schema: the stored preferences
  - Status Codes: 200, 401, 403, 413, 422

**Database Changes (if any):**
- Table: `preferences` (user, version, theme as JSON, settings as JSON, update time)

**Frontend Components (if any):**
- Component Name: settings page, preset picker, speed and sound controls (names fixed in the
  spec)
- Props: none (the page reads the preferences service)
- State: the preferences service's Zustand vanilla store; the server copy through TanStack
  Query
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-43, BG-46
- Is Blocked By: BG-26, BG-35, BG-38
- Related To: BG-16, BG-28 (animation speed and sound), BG-40 (the upgrade path)

**Testing Requirements:**
- Unit Tests: the store's transitions (guest, account, upgrade, sign-in to an account that
  has preferences, storage failure); the schema freeze
- Integration Tests: the API on both backends; the settings page with MSW
- E2E Tests: BG-46 (persistence across reloads and browsers, UAT-17)
- Manual Testing: choose a preset as a guest, register, then sign in from another browser

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (themes: local storage for guests,
  `/api/v1/me/preferences` for accounts)
- Technical Decisions > Decision 8: Theme System
- Data Architecture > Data Models (preferences)
- PRD: FR-402, FR-410, US-12, UAT-17, DATA-08

**Implementation Notes:**
- Open question, settled in the spec: either the server stores the theme as bounded, opaque
  JSON and the client parses it with `parseTheme`, which keeps ADR-008's single Zod schema;
  or `ThemeV1` is mirrored as a Pydantic model, and both schemas are checked against shared
  fixtures in `contracts/fixtures/`. The second changes ADR-008's "one schema", so it needs a
  new ADR that supersedes that point: an accepted ADR is never rewritten.
- The last write wins between browsers; concurrent edits are not merged.
- Standards: TY405, TY711, TY712, TY107, TZ410, TZ415, Y233, Z113.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-42/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-42-preference-sync`
- [ ] Tests written and passing; backend coverage at least 90%; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the REST reference; the frontend docs page on preferences)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-43: Theme editor with preview, contrast warnings and colour-blind simulation**

**Issue Type:** Task

**Summary:** Theme editor with preview, contrast warnings and colour-blind simulation

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, frontend, themes, accessibility

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-43-theme-editor`

**Description:**
Let players design their own theme (FR-409, UF-07): start from a preset, edit the colour
tokens with a live board preview, read the contrast checks as warnings, look at the board
through a colour-blind simulation, then save the theme, or share it as JSON or a link. The
editor reuses the theme domain (`parseTheme`, `COLOR_TOKENS`, `checkThemeContrast`; BG-16
D008) and saves through the preferences service (BG-42).

**Acceptance Criteria:**
- [ ] The editor starts from any preset and edits every colour token by group (UI chrome,
  board, points, checkers, dice, cube) and the background kinds ADR-008 allows, with a hex
  field and a colour picker; an invalid value names its field
- [ ] A live preview draws the board (checkers on the points, on the bar and borne off, the
  dice and the cube) in the edited theme, inside a nested `ThemeProvider`, while the editor
  itself keeps the player's theme
- [ ] Contrast warnings come from `checkThemeContrast`: each failing pair is listed with its
  ratio, the minimum it misses and the tokens involved; whether a theme with warnings can be
  saved is decided in the spec (proposal: yes, with the warnings shown)
- [ ] A colour-blind simulation (protanopia, deuteranopia and tritanopia, plus greyscale)
  re-renders the preview; the transform is pure TypeScript in `src/domain`, tested on known
  colours
- [ ] Export and import as a JSON file, and as a link that carries the theme in the URL
  fragment (encoding and size bound fixed in the spec); every import goes through
  `parseTheme`, and a malformed or oversize theme is refused with the failing field named
- [ ] Saving applies the theme everywhere and stores it through the preferences service
- [ ] The editor works with the keyboard alone; axe reports no violations; a visual baseline
  of the editor and its preview is committed
- [ ] Coverage: `src/domain` at least 95%, `src/features` at least 80%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/domain/theme/` (the colour-blind simulation, the link encoding)
- `frontend/src/features/settings/` (the editor), `frontend/e2e/` (the baseline and the axe
  scan)

**Frontend Components (if any):**
- Component Name: theme editor, token group panel, preview, contrast panel, simulation
  switch, import and export controls (names fixed in the spec)
- Props: the starting theme; the save action of the preferences service
- State: a reducer for the draft theme (TY715); the saved theme in the preferences service
- Styling: Tailwind v4 with theme tokens; React Aria Components, including its colour fields
  and pickers (TY721)

**Dependencies:**
- Blocks: none in M3
- Is Blocked By: BG-16, BG-26, BG-42
- Related To: BG-15 (the board), BG-17 (the visual baseline set-up)

**Testing Requirements:**
- Unit Tests: the simulation's matrices on known colours; the link encoding's round trip
  (fast-check); the draft reducer's transitions
- Integration Tests: the editor with Testing Library, by role and name: edit, warn, import,
  export, save
- E2E Tests: the editor's baseline and axe scan in this ticket; an exported link opened in a
  fresh browser context
- Manual Testing: build a theme, export its link, open it in another browser

**Related Sections from Blueprint:**
- Technical Decisions > Decision 8: Theme System
- Major Components > Component 10: Frontend SPA (themes)
- PRD: FR-403, FR-409, FR-412, US-12, UF-07

**Implementation Notes:**
- No free CSS and no URL ever enters a theme: textures are chosen by id (ADR-008).
- Proposed: simulate by transforming the theme's colours, so the same board draws the
  simulation and a test can check it, rather than with a CSS filter over the page (decided in
  the spec).
- Standards: TY106, TY302, TY405, TY715, TY721, TY722, TY723, TZ103, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-43/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-43-theme-editor`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page; the link format; the README's theme
  strip)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-44: Match history and replay API**

**Issue Type:** Task

**Summary:** Match history and replay API

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, api, database

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-44-history-replay-api`

**Description:**
Give every player a match history and every match a replay (FR-207, US-10). A history read
model, written in the same unit of work as the events (ADR-004), lists a player's matches
with the opponent, the result and the dates. The replay endpoint folds the log with the
engine and returns one frame per event, the event and the match view after it, so the client
shows any moment of a match without rules code (ADR-003, BG-19 Q006).

**Acceptance Criteria:**
- [ ] `GET /api/v1/me/matches` lists the principal's matches, newest first and page by page:
  the opponent, the format, the score, the result from the player's side (won, lost or in
  progress; a hot-seat match shows which side won), and the start and end times
- [ ] The read model is written in the unit of work that changes it (BG-21 noted that M3's
  history extends `HandleTurnCommand`'s unit of work), and its queries pass the contract
  suite on both backends
- [ ] `GET /api/v1/matches/{id}/replay` returns each event in `seq` order with the match view
  after it, through the protocol's mappers; a match in progress returns its events so far
  (UF-10)
- [ ] The last frame's view equals the view of the stored snapshot, and a property test
  checks it on generated matches
- [ ] Participants read their own matches and admins any match; others get 403. A guest's
  history stays its own after the upgrade, since its user id does not change (BG-38)
- [ ] Response sizes are bounded: a long money session is paged or capped (fixed in the
  spec)
- [ ] PRD OQ-08 is settled in the spec. Proposal: the scrubber ships now, and the
  win-probability chart comes in M4, from the TD network's probabilities, as a new optional
  field

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the list and replay use cases, the
  read model's port), `infrastructure/`, `api/`
- `backend/protocol/src/backgammon_protocol/` (bodies), migrations

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- List my matches:
  - Method: GET
  - Path: `/api/v1/me/matches`
  - Request Schema: a page cursor and size (fixed in the spec)
  - Response Schema: match summaries and the next cursor
  - Status Codes: 200, 401, 422
- Replay a match:
  - Method: GET
  - Path: `/api/v1/matches/{id}/replay`
  - Request Schema: none (paging fixed in the spec)
  - Response Schema: the players, the settings and the frames
  - Status Codes: 200, 401, 403, 404

**Database Changes (if any):**
- The history's columns or table (for example the result, the final score and the end time,
  with an index on each seat's user and the time); the blueprint's `games` table only if the
  history needs it

**Dependencies:**
- Blocks: BG-45
- Is Blocked By: BG-19, BG-23, BG-35
- Related To: BG-25 (the generated client), BG-36 (the same match row), BG-38 (history kept
  on upgrade)

**Testing Requirements:**
- Unit Tests: the result of each kind of finished match, hot-seat included; the frame of each
  event type
- Integration Tests: the read model and its queries on both backends; API scenarios
  (paging, a match in progress, a stranger refused); the property that the last frame equals
  the snapshot
- E2E Tests: BG-46 (UAT-18)
- Manual Testing: replay a finished match against Random through the interactive API docs

**Related Sections from Blueprint:**
- Data Architecture > Data Models; Data Flow (read models in the events' transaction;
  snapshots equal the fold of the log)
- Technical Decisions > Decision 4: Event-Sourced Match Decider
- Major Components > Component 3: Server Application Core (queries)
- Open Questions (the replay's win-probability evaluator, PRD OQ-08)
- PRD: FR-207, US-10, UF-10, UAT-18, DATA-05, DATA-06, OQ-08

**Implementation Notes:**
- Frames are built on the server, as live events already carry the view after them (BG-19
  Q006); a finished match never changes, so its frames can be cached.
- Standards: Y228, Y233, Y235, PY302, Y414, Z113.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-44/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-44-history-replay-api`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-45: Match history page and replay viewer**

**Issue Type:** Task

**Summary:** Match history page and replay viewer

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, frontend, accessibility

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `ft/BG-45-history-replay-viewer`

**Description:**
Let players review their games (US-10, UF-10): a history page lists their matches, and a
replay viewer shows any match on the board, with a scrubber over every event, a move list in
step with it, and full keyboard control. The viewer only shows the frames the server sends;
it works out no position itself (ADR-003).

**Acceptance Criteria:**
- [ ] A history page lists the player's matches (opponent, result, score, date) page by
  page; each row opens its replay; an empty history says how to start a match
- [ ] The replay viewer shows the board read-only at the current frame, with the dice, the
  cube, the score and the Crawford badge, and highlights the current event in the move list
- [ ] A scrubber (a React Aria slider) reaches any event; buttons and keys step one event,
  one turn or one game either way and jump to the start or the end; a live region announces
  the current event
- [ ] The replay's position is kept in the URL, so a link opens the same moment (Should)
- [ ] At the last frame the board equals the match's final snapshot from
  `GET /api/v1/matches/{id}`, checked in a component test
- [ ] A match in progress shows its events so far, with a link to its game room
- [ ] Reduced motion is respected; axe reports no violations; coverage gates met

**Technical Details:**

**Packages and Paths:**
- `frontend/src/features/history/`, `frontend/src/features/replay/`, `frontend/src/app/`
  (routes)

**Frontend Components (if any):**
- Component Name: history page, replay viewer, scrubber, move list (names fixed in the spec)
- Props: the match id and the frame index, from the route
- State: the history and the frames through TanStack Query; the frame index in the URL
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-46
- Is Blocked By: BG-26, BG-27, BG-44
- Related To: BG-15 (the board), BG-28 (animated steps)

**Testing Requirements:**
- Unit Tests: frame navigation (next turn, next game) on fixture frames
- Integration Tests: Testing Library with MSW serving a recorded full match
- E2E Tests: BG-46 (a replay to the end shows the final position, UAT-18)
- Manual Testing: replay a finished 5-point match, by mouse and by keyboard

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (features: replay)
- Technical Decisions > Decision 3: Server-Authoritative Legal-Move Graph
- PRD: FR-207, US-10, UF-10, UAT-18

**Implementation Notes:**
- Reuse the game room's board and move list (BG-27) in a read-only mode rather than build a
  second board.
- Standards: TY707, TY711, TY720, TY721, TY723, TY724, TY725, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-45/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-45-history-replay-viewer`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (keyboard shortcuts of the replay; the frontend docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-46: M3 end-to-end tests and acceptance runs**

**Issue Type:** Task

**Summary:** M3 end-to-end tests and acceptance runs

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, testing, e2e

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Platform lane

**Branch:** `test/BG-46-m3-acceptance-e2e`

**Description:**
Prove the milestone's journeys in real browsers against the PostgreSQL stack, and gather the
evidence that closes M3: a restart mid-match that resumes without re-rolling, a guest who
registers and keeps its history and theme, preferences that follow an account to another
browser, and a replay whose end equals the final snapshot.

**Acceptance Criteria:**
- [ ] Playwright specs on Chromium, Firefox, WebKit and mobile, against `compose.e2e.yaml`
  with PostgreSQL, cover: sign-up, sign-out and sign-in; a guest who plays, changes the
  theme and registers, then still has both (UAT-16); a theme chosen by an account showing in
  a second browser context (UAT-17); a finished match replayed to its final position
  (UAT-18)
- [ ] A spec restarts the app mid-match and checks that the board resyncs with the dice
  already rolled and that the match goes on (UAT-15); if a spec cannot restart the container
  reliably (decided in the spec), the recorded manual run covers it
- [ ] axe reports no violations on the sign-in, sign-up, settings, history and replay pages
- [ ] The suite runs in `e2e.yml` on pull requests and is green
- [ ] The pull request records the manual runs (`docker compose restart app` mid-match, a
  guest upgrade, theme persistence across browsers, a replay checked against its snapshot)
  and links BG-47's arena run and BG-51's SDK run, so the four M3 done-when criteria are
  evidenced in one place

**Technical Details:**

**Packages and Paths:**
- `frontend/e2e/`, `compose.e2e.yaml`; `.github/workflows/e2e.yml` only if the stack needs
  it

**Dependencies:**
- Blocks: completion of EPIC-03-ACCOUNTS-PERSISTENCE
- Is Blocked By: BG-30, BG-37, BG-40, BG-42, BG-45
- Related To: BG-36, BG-43, BG-47, BG-51

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: as in the acceptance criteria
- Manual Testing: the recorded runs listed above

**Related Sections from Blueprint:**
- Implementation Phases > Phase 4: M3 Accounts and Persistence (validated by)
- Major Components > Component 10: Frontend SPA; Component 11: Tooling, CI, Containers and
  Docs
- Risks and Mitigations > Risk 4 and Risk 10
- PRD: SM-08, SM-09, UAT-15 to UAT-18

**Implementation Notes:**
- Reuse BG-30's set-up: a fresh database per run, reduced motion, traces kept on failure.
- The build plan approved `e2e.yml`; a change to it beyond running the suite against the new
  stack needs the owner's OK.
- Standards: Y406, Z301, Z302, TY603, TY740.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-46/`
- [ ] Specs reviewed in a pull request from `test/BG-46-m3-acceptance-e2e`
- [ ] Suite green in `e2e.yml`; manual runs recorded
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (how to run the e2e suite against PostgreSQL; the README's
  feature tour)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-47: Evaluator contract and expectiminimax n-ply search**

**Issue Type:** Task

**Summary:** Evaluator contract and expectiminimax n-ply search

**Effort Estimate:** High (for reference only)

**Labels:** m3, ai-builtin, backend, ai, search

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Built-in AI lane

**Branch:** `ft/BG-47-expectiminimax-search`

**Description:**
Add the search rung of the ladder (FR-302): `SearchPolicy` looks ahead over the opponent's 21
distinct rolls with expectiminimax, to any depth, on top of a static position evaluator. A
batch-first `Evaluator` contract lets Heuristic's evaluation plug in now, PubEval's next, and
the M4 network without change. The gate: the search at 1-ply beats the same evaluator at
0-ply in the arena.

**Acceptance Criteria:**
- [ ] An `Evaluator` protocol scores a batch of positions, each for the side on roll (a
  sequence in, a sequence of values out); the value scale and the perspective rule are fixed
  in the spec (see the implementation notes); `HeuristicEvaluator` adapts BG-32's
  evaluation, and a PubEval adapter joins once BG-33 has landed
- [ ] `SearchPolicy(evaluator, plies, top_k)` implements `Policy`. At 0 plies it picks the
  play whose resulting position evaluates best; at n plies it values each play by the
  average, over the opponent's 21 rolls (a double weighs 1/36, any other roll 2/36), of the
  opponent's best reply searched at n - 1 plies
- [ ] A top-k root filter (k = 8 by default) searches only the k plays with the best 0-ply
  values; a finished game scores its exact cubeless result (single, gammon or backgammon);
  ties break deterministically
- [ ] Properties: the policy always returns a legal play; with k covering every play, its
  1-ply choice equals a brute-force expectiminimax written for the test; the roll weights
  sum to one
- [ ] Cube and resignation answers follow the evaluator policy's documented baseline (BG-32)
  until `CubeStrategy` arrives in M4
- [ ] The arena registers the search bots (names fixed in the spec, for example
  `heuristic-1ply`); a duplicate-dice run shows 1-ply beating 0-ply with 95% confidence (the
  lower end of the points-per-game interval above zero), recorded in the pull request with
  the command, the seed, the number of games and the time taken; a short run is part of the
  test suite
- [ ] The time a 1-ply decision takes on a fixed set of positions is measured and recorded in
  the spec; it sets the default depth of any later server seat

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/search/` (the evaluator contract, expectiminimax,
  `SearchPolicy`)
- `backend/ai/src/backgammon_ai/arena/registry.py` (the entries), `backend/ai/tests/`
- `.knowledge/03-ai/` (the bot ladder; a page on the search)

**Dependencies:**
- Blocks: BG-48
- Is Blocked By: BG-20, BG-31, BG-32
- Related To: BG-9 (move-generation speed), BG-33 (the PubEval evaluator)

**Testing Requirements:**
- Unit Tests: the roll table and its weights; 0-ply equals the greedy choice; the scoring of
  finished games; the top-k selection; tie-breaks
- Integration Tests: brute-force cross-checks on small positions (bear-offs); the arena's
  short run; the recorded gate run
- E2E Tests: none
- Manual Testing: play the 1-ply bot in the terminal arena

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI (the ladder: n-ply search in M3)
- Technical Decisions > Decision 12 (the search is a `Policy`, run in the pool)
- Risks and Mitigations > Risk 2; Risk 3 (the n-ply heuristic bot ships either way)
- Success Metrics > Technical Metrics (1-ply beats 0-ply)
- PRD: FR-302, SM-09, US-24

**Implementation Notes:**
- Open question, settled in the spec: expectiminimax compares values of both sides'
  positions, but a heuristic score, or PubEval's, is not an equity. Proposal: an evaluator
  returns a value for the side on roll, and the search negates it for the other side; the
  spec checks that BG-32's score allows this, or wraps it (for example as the difference
  between the two sides' scores).
- The arena plays cubeless single money games (BG-31 Q001), which is what the gate measures.
- The policy stays picklable and keeps no state between decisions, so it runs in the pool
  like any `Policy` (ADR-012); Heuristic needs no numpy.
- Standards: Y220, Y103, PY102, PY302, Y404, Y414, PY600, PY601.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-47/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-47-expectiminimax-search`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the search on the AI docs pages; the bot
  ladder)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-48: Fast search: batched evaluation, transposition table and time budget**

**Issue Type:** Task

**Summary:** Fast search: batched evaluation, transposition table and time budget

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, ai-builtin, backend, ai, performance

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / Built-in AI lane

**Branch:** `ft/BG-48-fast-search`

**Description:**
Make the search fast enough to play at 2-ply and to carry the M4 network (Risk 2): evaluate
each node's positions in one batch, reuse values through a bounded transposition table, and
answer within a time budget with the deepest search completed. BG-47's plain search stays the
reference, and every optimisation is checked against it, as the fast move generator is
checked against the oracle (BG-8, BG-9).

**Acceptance Criteria:**
- [ ] The search evaluates all of a node's positions in one `Evaluator` call; with a
  vectorised evaluator (PubEval on numpy, once BG-33 has landed) the benchmark shows the gain
- [ ] A bounded transposition table, keyed by the position, the side on roll and the plies
  left, reuses values within a decision; its size and eviction are fixed in the spec, and it
  never changes a choice
- [ ] Differential properties: on generated positions, the fast search returns the same play
  and the same values as BG-47's reference search
- [ ] A time budget: the search deepens one ply at a time and, when the budget runs out,
  answers with the deepest completed search, so a `PolicyAgent` deadline (ADR-012) is met
  without the fallback; the clock is injected
- [ ] A search benchmark (fixed, seeded positions at 1-ply and 2-ply, reporting decisions per
  second and the table's hit rate) runs with `make bench`, never in `make check`
- [ ] A 2-ply against 1-ply arena run is recorded in the pull request, as a measurement
  rather than a gate

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/search/`, `backend/ai/benchmarks/` (new), `Makefile`
  (`bench`)

**Dependencies:**
- Blocks: none in M3 (the M4 network searches through it)
- Is Blocked By: BG-47
- Related To: BG-9 (the movegen benchmark), BG-18 (the nightly run), BG-33

**Testing Requirements:**
- Unit Tests: the table's bound and eviction; the budget with a fake clock
- Integration Tests: the differential property against the reference search; a short
  benchmark run
- E2E Tests: none
- Manual Testing: compare decision times at 1-ply and 2-ply on the benchmark positions

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI (batched evaluation and a transposition table)
- Risks and Mitigations > Risk 2: Pure-Python Speed for Search and Training
- Non-Functional Requirements > Performance
- PRD: FR-302, FR-303, OQ-04

**Implementation Notes:**
- A time-bounded search is not reproducible, so the arena keeps fixed depths and only the
  server uses the budget.
- Adding the search benchmark to the nightly run changes `e2e.yml`, which needs the owner's
  OK: the build plan lists only the movegen benchmark. Without that OK, the benchmark runs
  locally with `make bench`.
- Measure before optimising further (PY601); a native-code move generator stays out of scope
  unless the benchmarks prove it necessary (PRD section 6.2).
- Standards: PY600, PY601, PY604, PY611, Y414, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-48/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-48-fast-search`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the search page with the benchmark's results; `make help`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-49: Bot accounts and hashed bot tokens**

**Issue Type:** Task

**Summary:** Bot accounts and hashed bot tokens

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, ai-external, backend, api, security

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / External AI lane

**Branch:** `ft/BG-49-bot-tokens`

**Description:**
Let bot owners register external bots and give them credentials (FR-308, US-20), as ADR-010
decides. A bot is a user of kind bot, owned by a registered user; its tokens are random
Bearer secrets, shown once, stored only as hashes and revocable at once. A request with a
valid token acts as the bot's `Principal`, so external bots meet the same seat and role
checks as everyone else (FR-205).

**Acceptance Criteria:**
- [ ] A registered user with the bot-owner role creates bots (a display name), lists them,
  and renames or retires them; the number of bots per owner is limited (PRD OQ-11;
  proposal: 5)
- [ ] A bot's owner creates tokens with an optional label, sees each secret once, at
  creation, lists the tokens by label, prefix, creation and last use, and revokes them
- [ ] A token has a recognisable prefix, for secret scanners, and 256 random bits; only its
  hash is stored, and checks compare in constant time
- [ ] `Authorization: Bearer <token>` resolves to the bot's principal through a use case; a
  missing, unknown or revoked token, or a retired bot, gives 401; a revoked token is refused
  from the very next request (UAT-24)
- [ ] Only the owner, or an admin, manages a bot and its tokens (others get 404, fixed in the
  spec); the checks run in the use cases
- [ ] `GET /api/v1/bot/me` answers with the bot's user, so a client can check its token
- [ ] A Bearer token is never accepted where a cookie is expected, and the bot endpoints
  ignore cookies, so a browser session can never act as a bot
- [ ] The new tables pass the contract suite on both backends
- [ ] The docs show how to create and revoke a token from the interactive API docs while
  signed in; the bot-owner pages come in M5 (FR-316)

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (bot management, token resolution),
  `infrastructure/` (token generation and hashing, repositories), `api/` (the routes and the
  Bearer dependency)
- `backend/protocol/src/backgammon_protocol/` (bodies), migrations

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Create a bot:
  - Method: POST
  - Path: `/api/v1/bots`
  - Request Schema: display name
  - Response Schema: the bot
  - Status Codes: 201, 401, 403 (not a bot owner), 409 (bot limit reached), 422
- List my bots:
  - Method: GET
  - Path: `/api/v1/bots`
  - Request Schema: none
  - Response Schema: the owner's bots
  - Status Codes: 200, 401, 403
- Create a token:
  - Method: POST
  - Path: `/api/v1/bots/{bot_id}/tokens`
  - Request Schema: an optional label
  - Response Schema: the token's metadata and its secret, shown this once
  - Status Codes: 201, 401, 404
- List a bot's tokens:
  - Method: GET
  - Path: `/api/v1/bots/{bot_id}/tokens`
  - Request Schema: none
  - Response Schema: label, prefix, creation, last use and revocation of each token
  - Status Codes: 200, 401, 404
- Revoke a token:
  - Method: DELETE
  - Path: `/api/v1/bots/{bot_id}/tokens/{token_id}`
  - Request Schema: none
  - Response Schema: none
  - Status Codes: 204, 401, 404
- Read the bot behind a token:
  - Method: GET
  - Path: `/api/v1/bot/me`
  - Request Schema: none (`Authorization: Bearer`)
  - Response Schema: the bot's user
  - Status Codes: 200, 401

**Database Changes (if any):**
- Bots are `users` rows of kind bot with their owner (`User.owner_id` exists since BG-21);
  bot-specific fields go into a `bots` table if the spec needs one, as the blueprint lists
- Table: `bot_tokens` (id, bot, label, prefix, hash, creation, last use, revocation)
- Indexes: unique hash

**Dependencies:**
- Blocks: BG-50
- Is Blocked By: BG-35, BG-38
- Related To: BG-23 (the principal resolution it mirrors)

**Testing Requirements:**
- Unit Tests: token generation and hashing; each refusal of the Bearer resolution; ownership
  checks; the bot limit
- Integration Tests: the API on both backends; a revocation takes effect at once
- E2E Tests: none (BG-51's runs use real tokens)
- Manual Testing: create a token from the API docs, call `GET /api/v1/bot/me` with it,
  revoke it and call again

**Related Sections from Blueprint:**
- Technical Decisions > Decision 10: Authentication and Sessions
- Major Components > Component 4 (hashed bot tokens)
- Data Architecture > Data Models (identity); Data Security
- Risks and Mitigations > Risk 8
- PRD: FR-205, FR-308, FR-601, FR-608, US-20, UAT-24, DATA-04, OQ-11

**Implementation Notes:**
- A token never appears in logs, error messages or URLs; a fast hash suits a high-entropy
  secret, so tokens are not hashed with argon2id (ADR-010).
- Guests cannot own bots: the bot-owner role comes from BG-38.
- Standards: Y233, Y103, PY105, PY501, PY507, Z200, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-49/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-49-bot-tokens`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the REST reference; how to create a token)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-50: Bot API: bot WebSocket and REST long-poll**

**Issue Type:** Task

**Summary:** Bot API: bot WebSocket and REST long-poll

**Effort Estimate:** High (for reference only)

**Labels:** m3, ai-external, backend, api, realtime, protocol

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / External AI lane

**Branch:** `ft/BG-50-bot-api`

**Description:**
Open the seat contract to external bots (ADR-005, FR-308, US-22). A bot connects to
`/ws/bot`, or polls `GET /api/v1/bot/decisions?wait=30` and answers with
`POST /api/v1/bot/matches/{id}/commands`. Either way it receives the decisions its seats owe,
with the legal plays, and sends the commands a browser sends, through the same
`MatchSessions` and under the same `cmd_id` and `turn_id` rules. A bot can also start a match
against a built-in bot, so it can play without a person.

**Acceptance Criteria:**
- [ ] `backgammon_protocol` gains the bot messages: a decision with its match id, turn id,
  kind, match view and, for a play, the legal plays as a numbered list of leaf ids (ADR-003);
  the command union with a match id; acks and errors. They are exported with the contract,
  and `protocol_version` covers them
- [ ] `GET /api/v1/bot/decisions?wait=N` (N at most 30) returns the decisions the bot owes at
  once, or waits until one arrives or N seconds pass, then returns an empty list
- [ ] `POST /api/v1/bot/matches/{id}/commands` submits a command through
  `MatchSessions.submit` with the bot's principal, and answers with the `ack` (duplicate flag
  included) or an `error` with its code (`STALE_TURN`, an illegal play, not a participant,
  and so on)
- [ ] `/ws/bot` authenticates with the Bearer token on the upgrade request; after `hello`, it
  sends the pending decisions of every match the bot plays and takes commands for them; it
  ignores cookies, and the open sockets of a revoked token are closed
- [ ] `POST /api/v1/bot/matches` starts a match between the bot and a built-in bot, in the
  formats people have; bots cannot yet challenge people or other external bots (the lobby is
  M4, the live arena M5); the rule that only people start matches is relaxed for this case
  alone
- [ ] An illegal or outdated command is refused with an error code and never applied, and a
  repeated `cmd_id` gets the same answer again (US-22)
- [ ] Abuse limits (FR-608, PRD OQ-11): matches in progress per bot, commands per minute per
  token, and one waiting poll per token; the values are fixed in the spec
- [ ] A Bot API page joins the protocol chapter, with a long-poll session in `curl`

**Technical Details:**

**Packages and Paths:**
- `backend/protocol/src/backgammon_protocol/` (the bot messages)
- `backend/server/src/backgammon_server/api/` (the bot routes and socket),
  `backend/server/src/backgammon_server/application/` (a bot's decisions across its matches;
  a match against a built-in bot)
- `.knowledge/02-protocol/` (the Bot API page)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Wait for decisions:
  - Method: GET
  - Path: `/api/v1/bot/decisions`
  - Request Schema: `wait`, in seconds, at most 30
  - Response Schema: the pending decisions, possibly none
  - Status Codes: 200, 401, 429
- Send a command:
  - Method: POST
  - Path: `/api/v1/bot/matches/{id}/commands`
  - Request Schema: a command from the client-to-server union, with its `cmd_id` and
    `turn_id`
  - Response Schema: the `ack`, or an `error` with its code
  - Status Codes: 200, 401, 403, 404, 409 (`STALE_TURN`), 422, 429
- Start a match against a built-in bot:
  - Method: POST
  - Path: `/api/v1/bot/matches`
  - Request Schema: the built-in opponent and the format
  - Response Schema: the match id and its seats
  - Status Codes: 201, 401, 404 (no such built-in bot), 409 (too many matches), 422
- Bot socket:
  - Method: GET with a WebSocket upgrade
  - Path: `/ws/bot`
  - Request Schema: the bot's client-to-server union
  - Response Schema: the bot's server-to-client union
  - Status Codes: 101 on upgrade; close codes for a missing or revoked token, fixed in the
    spec

**Database Changes (if any):**
- None: the bot's open matches come from BG-36's query of unfinished matches.

**Dependencies:**
- Blocks: BG-51
- Is Blocked By: BG-19, BG-22, BG-24, BG-36, BG-49
- Related To: BG-25 (the export carries the bot messages)

**Testing Requirements:**
- Unit Tests: the bot messages (parse and serialise); the per-bot decision feed
- Integration Tests: test-client scenarios on both transports: a complete match against the
  Random bot with seeded dice; a duplicate command; a stale turn; an illegal play; a token
  revoked while its socket is open; a long-poll that times out; the limits; a stateful test
  that interleaves polls, commands and reconnects
- E2E Tests: BG-51's SDK runs
- Manual Testing: a long-poll session with `curl` against `make api`

**Related Sections from Blueprint:**
- Technical Decisions > Decision 5 (the long-poll pair and `/ws/bot`); Decision 3 (numbered
  leaf ids for bots); Decision 10
- Major Components > Component 4 (`/ws/bot` and the long-poll pair in M3); Component 8: Bot
  SDK
- Integration Points > Internal Integrations > Bot SDK and MCP server ↔ Server
- Risks and Mitigations > Risk 4 and Risk 8
- PRD: FR-301, FR-308, FR-603, FR-608, INT-05, US-22, OQ-11

**Implementation Notes:**
- External bots hold client seats (BG-22 Q007): their decisions come through the decision
  bus, like a browser's; the long-poll waits on that in-process feed, so neither transport
  polls the database (one instance, ADR-005).
- Proposed: the bot socket carries decisions, acks and errors, not every event; each decision
  brings the match view the bot needs.
- The M4 MCP server will call this API with an ordinary bot token, so nothing here may assume
  a long-lived socket.
- Standards: Y101, Y221, Y222, PZ113, PY500, PY510, Y406, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-50/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-50-bot-api`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the Bot API page; the message reference)
- [ ] API documented (OpenAPI and the bot message flows)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-51: Python bot SDK with an example bot**

**Issue Type:** Task

**Summary:** Python bot SDK with an example bot

**Effort Estimate:** High (for reference only)

**Labels:** m3, ai-external, sdk, python, ai

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Accounts and Persistence)

**Milestone / Lane:** M3 Accounts and persistence / External AI lane

**Branch:** `ft/BG-51-python-bot-sdk`

**Description:**
Make writing an external bot a matter of minutes (Component 8, US-21). `sdk/python`
(`backgammon_bot`) offers a `BotClient` over the bot socket or the long-poll pair, a `Bot`
protocol to implement, a `BotRunner` that reconnects, numbers commands and never sends one
twice, and an example bot. The milestone's last criterion closes here: the example bot
finishes a whole match against a built-in bot.

**Acceptance Criteria:**
- [ ] `sdk/python` joins the uv workspace (the root `pyproject.toml` lists `sdk/*`, ADR-001)
  and depends on `backgammon_protocol` and on an HTTP and WebSocket client chosen in the
  spec; import-linter forbids it to import the server, which it reaches only over the
  network (ADR-002)
- [ ] `BotClient` speaks both transports with a Bearer token, checks its token at start
  (`GET /api/v1/bot/me`), validates every message with the protocol models, and pins the
  `protocol_version` it speaks
- [ ] A `Bot` protocol has one method per decision (a play, a double, an answer to a double,
  an answer to a resignation, the next game), each given the decision with its legal plays;
  defaults cover the cube and resignations, and a bot may override them
- [ ] `BotRunner` runs a bot until stopped: it reconnects with backoff, gives each command a
  UUIDv7 `cmd_id`, resends an unacknowledged command with the same id after a reconnect, and
  never sends a decision twice (US-21)
- [ ] An example bot in `sdk/python/examples/` (proposal: a greedy bot that prefers hitting
  and making points, in about 50 lines) and a README quick start: create a token, set
  `BG_BOT_TOKEN`, run the bot
- [ ] An integration test starts the real server as a separate process (in-memory store,
  development settings), registers an owner, creates a bot and a token over HTTP, and runs
  the example bot through a whole match against the Random bot, once over each transport
  (SM-09, UAT-19)
- [ ] A test drops the connection in the middle of a turn and shows that the runner resumes
  and that the command is applied once
- [ ] The manual run against `make docker-up` is recorded in the pull request

**Technical Details:**

**Packages and Paths:**
- `sdk/python/` (`pyproject.toml`, `src/backgammon_bot/`, `examples/`, `tests/`,
  `README.md`)
- Root `pyproject.toml` (workspace member, pytest paths, import contracts), `uv.lock`
- `.knowledge/03-ai/` (a page on the SDK), the README's feature tour

**Dependencies:**
- Blocks: completion of EPIC-03-ACCOUNTS-PERSISTENCE (the SDK criterion); the M4 MCP server
  builds on it
- Is Blocked By: BG-38, BG-50
- Related To: BG-37 (the manual run against Compose), BG-47 (a stronger built-in opponent,
  once one is seated)

**Testing Requirements:**
- Unit Tests: the runner's states against a fake transport (reconnect, resend, duplicate
  ack, stale turn); message validation
- Integration Tests: the real-server runs above
- E2E Tests: none beyond the real-server runs
- Manual Testing: run the example bot against `make docker-up`

**Related Sections from Blueprint:**
- Major Components > Component 8: Bot SDK (`backgammon_bot`)
- Technical Decisions > Decision 2 (only over the network) and Decision 5
- Success Metrics > Business Metrics (an external SDK bot finishes a match)
- PRD: FR-309, INT-05, US-21, US-22, SM-09, UAT-19

**Implementation Notes:**
- Whether the `Bot` methods are synchronous, which is simplest to write, or asynchronous is
  decided in the spec; one interface never mixes both (PZ113).
- CI's backend job already runs on changes under `sdk/**`; pytest's `testpaths` gains `sdk`.
- Publishing the SDK to PyPI is out of scope and would need the owner's OK; it installs from
  the repository.
- New dependencies must have been released at least 14 days earlier.
- Standards: Y102, Y103, Y225, PY102, PY201, PZ113, Y414, Z303.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-51/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-51-python-bot-sdk`
- [ ] Tests written and passing; coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the SDK README; the SDK page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---
