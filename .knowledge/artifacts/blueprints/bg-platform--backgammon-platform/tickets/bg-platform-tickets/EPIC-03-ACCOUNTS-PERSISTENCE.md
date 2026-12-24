# EPIC-03-ACCOUNTS-PERSISTENCE: M3 Persistence and AI Connections

**Scope Change (2026-12-24):** the owner dropped online play between people and user
accounts (PRD, "Scope Change"; ADR-010), so this epic is re-planned. Its title changes; its
key and this file keep their names, so links and specs stay valid. BG-38 to BG-41
(accounts) are dropped and keep only their heading and the reason. BG-42 to BG-46 and BG-49
to BG-51 are re-scoped, and say how. BG-52 is new: it carries the guest-session hardening
that BG-38 held.

**Epic Details:**
Make matches durable and open the platform to outside AIs, in three lanes that share one
foundation: BG-35 puts PostgreSQL behind the ports M2 defined, and most of the platform and
external AI work builds on it. The built-in AI lane needs only M2's AI lane.

- **Platform lane:** PostgreSQL 17+ with SQLAlchemy 2 (async) and Alembic, checked by BG-21's
  repository contract suite through testcontainers (ADR-009); a restart that resumes a match
  without re-rolling; hardened guest sessions, since a guest's cookie is now the only key to
  its history (ADR-010); the preset picker and the theme editor, stored in the browser; the
  history and replay of a guest's own matches (BG-35 to BG-37, BG-42 to BG-46, BG-52).
- **Built-in AI lane:** an expectiminimax search over the 21 rolls, with a top-k root filter,
  batched evaluation and a transposition table, on an evaluator contract that the M4 network
  will reuse (BG-47, BG-48).
- **External AI lane:** bot users with hashed Bearer tokens that the operator issues from the
  server's command line, the Bot API (`/ws/bot` and the REST long-poll pair) and the Python
  SDK `backgammon_bot` (BG-49 to BG-51).
- **Dropped on 2026-12-24:** accounts with email and password, GitHub and Google sign-in, the
  account screens and the account emails (BG-38 to BG-41).
- **Done when:** a restart mid-match resumes; a replay matches the snapshot; 1-ply beats
  0-ply; an SDK bot finishes a match with a token the operator issued.
- **First to start:** BG-35 needs only BG-21 and can start at once; BG-47 starts when
  Heuristic (BG-32) lands. The frontend tickets wait for M2's app shell (BG-26), and BG-42
  and BG-43 need no backend at all. The external AI lane waits for the database wiring
  (BG-36), and the Bot API for the match socket (BG-24) too.
- **Owner's setup:** none. With no accounts there are no OAuth apps to register and no email
  provider to approve; the operator issues bot tokens with BG-49's command, and every test
  runs without a secret.

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-35 | PostgreSQL repositories with SQLAlchemy and Alembic | Platform | High | `ft/BG-35-postgres-repositories` |
| BG-36 | Durable matches: database wiring, startup sweeper and restart test | Platform | Medium | `ft/BG-36-durable-matches` |
| BG-37 | PostgreSQL and the migration job in Docker Compose | Platform | Low | `conf/BG-37-compose-database` |
| BG-38 | ~~Accounts with email and password, guest upgrade, sessions and roles~~ **Dropped** (2026-12-24) | Platform | High | none |
| BG-39 | ~~GitHub and Google sign-in with OAuth and PKCE~~ **Dropped** (2026-12-24) | Platform | Medium | none |
| BG-40 | ~~Sign-up, sign-in and account menu in the frontend~~ **Dropped** (2026-12-24) | Platform | Medium | none |
| BG-41 | ~~Account emails: address verification and password reset~~ **Dropped** (2026-12-24) | Platform | Medium | none |
| BG-42 | Preset picker and preferences in the browser (re-scoped) | Platform | Medium | `ft/BG-42-preset-picker` |
| BG-43 | Theme editor with preview, contrast warnings and colour-blind simulation (re-scoped) | Platform | High | `ft/BG-43-theme-editor` |
| BG-44 | Match history and replay API (re-scoped) | Platform | Medium | `ft/BG-44-history-replay-api` |
| BG-45 | Match history page and replay viewer (re-scoped) | Platform | Medium | `ft/BG-45-history-replay-viewer` |
| BG-46 | M3 end-to-end tests and acceptance runs (re-scoped) | Platform | Medium | `test/BG-46-m3-acceptance-e2e` |
| BG-47 | Evaluator contract and expectiminimax n-ply search | Built-in AI | High | `ft/BG-47-expectiminimax-search` |
| BG-48 | Fast search: batched evaluation, transposition table and time budget | Built-in AI | Medium | `ft/BG-48-fast-search` |
| BG-49 | Bot users and hashed bot tokens issued by the operator (re-scoped) | External AI | Medium | `ft/BG-49-bot-tokens` |
| BG-50 | Bot API: bot WebSocket and REST long-poll (re-scoped) | External AI | High | `ft/BG-50-bot-api` |
| BG-51 | Python bot SDK with an example bot (re-scoped) | External AI | High | `ft/BG-51-python-bot-sdk` |
| BG-52 | Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits and clean-up (new) | Platform | Medium | `ft/BG-52-guest-session-hardening` |

- [ ] **BG-35: PostgreSQL repositories with SQLAlchemy and Alembic**

**Issue Type:** Task

**Summary:** PostgreSQL repositories with SQLAlchemy and Alembic

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, backend, database, persistence

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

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
- Blocks: BG-36, BG-37, BG-44, BG-49, BG-52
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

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
- Blocks: BG-37, BG-49, BG-50, BG-52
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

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
- Related To: BG-49 (the operator's commands run in the app container, against this
  database)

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

**Status:** Dropped (scope change 2026-12-24): nobody has an account any more, so there is
nothing to register, upgrade or sign in to; ADR-010 now records guest-only identity, and
the guest-session hardening this ticket held (hashed session ids, Origin checks on unsafe
requests, rate limits, guest clean-up) moved to BG-52.

---

- [ ] **BG-39: GitHub and Google sign-in with OAuth and PKCE**

**Status:** Dropped (scope change 2026-12-24): with no accounts there is nothing to sign in
to, so neither GitHub nor Google sign-in, nor the OAuth apps the owner would have
registered, is needed.

---

- [ ] **BG-40: Sign-up, sign-in and account menu in the frontend**

**Status:** Dropped (scope change 2026-12-24): with no accounts there are no sign-up,
sign-in or account screens, and every visitor plays as a guest.

---

- [ ] **BG-41: Account emails: address verification and password reset**

**Status:** Dropped (scope change 2026-12-24): without accounts there is no address to
verify and no password to reset, so no email is sent and neither an email provider nor
Mailpit is needed (PRD OQ-07 is closed).

---

- [ ] **BG-42: Preset picker and preferences in the browser**

**Issue Type:** Task

**Summary:** Preset picker and preferences in the browser

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, frontend, themes

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `ft/BG-42-preset-picker`

**Scope Change (2026-12-24):** re-scoped from "Preference sync and the preset picker". With
no accounts nothing is stored on the server: no preferences endpoint, no `preferences`
table, no upload on sign-up, and no dependency on BG-35 or BG-38. The branch is renamed to
match.

**Description:**
Remember each player's look and feel in the browser (FR-410, US-12): the active theme (a
preset or a custom `ThemeV1`), the animation speed and sound. A preferences service in the
frontend owns the choice in a Zustand vanilla store, as BG-16 planned, and keeps it in local
storage. The settings page gains the preset picker.

**Acceptance Criteria:**
- [ ] A preferences service with a Zustand vanilla store (TY712) owns the active choice: the
  theme (a preset id or a custom `ThemeV1`), the animation speed and sound, with a version
  field, kept in local storage; BG-16's light and dark default applies when nothing is
  stored
- [ ] Every stored theme is parsed with `parseTheme` before use (TY405); a stored value that
  no longer parses, or local storage that is unavailable or full, falls back to the
  default, and the page still works
- [ ] A settings page offers the six presets with React Aria Components (BG-16 Q009), the
  animation speed and sound; a change applies at once, without a reload, and survives a
  reload
- [ ] `ThemeV1` is frozen from this release on (ADR-008, decision 7): a test fails if the
  schema stops accepting a stored V1 theme
- [ ] Nothing reaches the server: no endpoint and no table are added
- [ ] Coverage: `src/shared` at least 90%, `src/features` at least 80%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/shared/` (the preferences service and its store),
  `frontend/src/features/settings/`, `frontend/src/app/` (providers)

**Frontend Components (if any):**
- Component Name: settings page, preset picker, speed and sound controls (names fixed in the
  spec)
- Props: none (the page reads the preferences service)
- State: the preferences service's Zustand vanilla store, kept in local storage
- Styling: Tailwind v4 with theme tokens; React Aria Components

**Dependencies:**
- Blocks: BG-43, BG-46
- Is Blocked By: BG-16, BG-26
- Related To: BG-28 (animation speed and sound)

**Testing Requirements:**
- Unit Tests: the store's transitions (nothing stored, a stored preset, a stored custom
  theme, a stored value that no longer parses, a storage failure); the schema freeze
- Integration Tests: the settings page with Testing Library, by role and name
- E2E Tests: BG-46 (persistence across reloads, UAT-17)
- Manual Testing: choose a preset, reload, open a new tab; clear the site's data and find
  the default again

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (themes: preferences in the browser's local
  storage)
- Technical Decisions > Decision 8: Theme System
- PRD: FR-402, FR-410, US-12, UAT-17, DATA-08

**Implementation Notes:**
- The scope change settles the old open question of how the server would store a theme: it
  stores none, so ADR-008's single Zod schema stays the only one.
- Local storage belongs to one browser: another browser, or a cleared site, starts from the
  default (ADR-010).
- BG-28's animation speed, already kept in local storage until this ticket, moves into the
  preferences service.
- Standards: TY405, TY712, TY107, TZ410, Z113.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-42/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-42-preset-picker`
- [ ] Tests written and passing; frontend coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the frontend docs page on preferences)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-43: Theme editor with preview, contrast warnings and colour-blind simulation**

**Issue Type:** Task

**Summary:** Theme editor with preview, contrast warnings and colour-blind simulation

**Effort Estimate:** High (for reference only)

**Labels:** m3, platform, frontend, themes, accessibility

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `ft/BG-43-theme-editor`

**Scope Change (2026-12-24):** re-scoped to browser storage only: a saved theme lives in the
browser's local storage, through BG-42's preferences service, and is shared only as a JSON
file or a link, never through the server.

**Description:**
Let players design their own theme (FR-409, UF-07): start from a preset, edit the colour
tokens with a live board preview, read the contrast checks as warnings, look at the board
through a colour-blind simulation, then save the theme in the browser, or share it as JSON
or a link. The editor reuses the theme domain (`parseTheme`, `COLOR_TOKENS`,
`checkThemeContrast`; BG-16 D008) and saves through the preferences service (BG-42).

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
- [ ] Saving applies the theme everywhere and stores it in the browser's local storage,
  through the preferences service; nothing is sent to the server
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
- A saved theme belongs to one browser; to use it elsewhere, a player exports it as a file or
  a link (ADR-010).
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `ft/BG-44-history-replay-api`

**Scope Change (2026-12-24):** re-scoped to a guest's own matches: the history belongs to
the guest behind the session cookie, no role reads another guest's matches, and there is no
upgrade to an account to survive.

**Description:**
Give every guest the history of its own matches, and every match a replay (FR-207, US-10).
A history read model, written in the same unit of work as the events (ADR-004), lists a
guest's matches with the opponent, the result and the dates. The replay endpoint folds the
log with the engine and returns one frame per event, the event and the match view after it,
so the client shows any moment of a match without rules code (ADR-003, BG-19 Q006).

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
- [ ] A guest lists only its own matches, and only a match's participants read its replay;
  anyone else gets 403, and no role reads another guest's matches (ADR-010; the admin role
  goes away in BG-52). A guest reaches its history through its session cookie alone, so a
  new guest starts with an empty history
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
- Related To: BG-25 (the generated client), BG-36 (the same match row), BG-52 (the guest
  session that keys the history)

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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `ft/BG-45-history-replay-viewer`

**Scope Change (2026-12-24):** re-scoped to a guest's own matches; the page also tells the
guest that its history belongs to this browser.

**Description:**
Let guests review their own games (US-10, UF-10): a history page lists their matches, and a
replay viewer shows any match on the board, with a scrubber over every event, a move list in
step with it, and full keyboard control. The viewer only shows the frames the server sends;
it works out no position itself (ADR-003).

**Acceptance Criteria:**
- [ ] A history page lists the guest's own matches (opponent, result, score, date) page by
  page; each row opens its replay; an empty history says how to start a match
- [ ] The page says that the history belongs to this browser: clearing its cookies, or
  playing from another browser, starts a new and empty history (ADR-010)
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `test/BG-46-m3-acceptance-e2e`

**Scope Change (2026-12-24):** re-scoped without the account flows: no sign-up, sign-in or
sign-out, no guest upgrade (UAT-16 removed), and theme persistence within one browser
instead of across browsers (UAT-17 re-scoped).

**Description:**
Prove the milestone's journeys in real browsers against the PostgreSQL stack, and gather the
evidence that closes M3: a restart mid-match that resumes without re-rolling, a guest who
keeps its history and its theme across reloads, and a replay whose end equals the final
snapshot.

**Acceptance Criteria:**
- [ ] Playwright specs on Chromium, Firefox, WebKit and mobile, against `compose.e2e.yaml`
  with PostgreSQL, cover: a guest who plays a match, changes the theme and reloads, then
  still has both, the match in its history and the theme on the board (UAT-17); a second
  browser context that starts as a new guest, with an empty history and the default theme
  (ADR-010); a finished match replayed to its final position (UAT-18)
- [ ] A spec restarts the app mid-match and checks that the board resyncs with the dice
  already rolled and that the match goes on (UAT-15); if a spec cannot restart the container
  reliably (decided in the spec), the recorded manual run covers it
- [ ] axe reports no violations on the settings, theme editor, history and replay pages
- [ ] The suite runs in `e2e.yml` on pull requests and is green
- [ ] The pull request records the manual runs (`docker compose restart app` mid-match,
  theme persistence across reloads, a replay checked against its snapshot) and links BG-47's
  arena run and BG-51's SDK run, so the four M3 done-when criteria are evidenced in one place

**Technical Details:**

**Packages and Paths:**
- `frontend/e2e/`, `compose.e2e.yaml`; `.github/workflows/e2e.yml` only if the stack needs
  it

**Dependencies:**
- Blocks: completion of EPIC-03-ACCOUNTS-PERSISTENCE
- Is Blocked By: BG-30, BG-37, BG-42, BG-45
- Related To: BG-36, BG-43, BG-47, BG-51, BG-52

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: as in the acceptance criteria
- Manual Testing: the recorded runs listed above

**Related Sections from Blueprint:**
- Implementation Phases > Phase 4: M3 Persistence and AI Connections (done when)
- Major Components > Component 10: Frontend SPA; Component 11: Tooling, CI, Containers and
  Docs
- Risks and Mitigations > Risk 4 and Risk 10
- PRD: SM-08, SM-09, UAT-15, UAT-17, UAT-18 (UAT-16 was removed)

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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Built-in AI lane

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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Built-in AI lane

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

- [ ] **BG-49: Bot users and hashed bot tokens issued by the operator**

**Issue Type:** Task

**Summary:** Bot users and hashed bot tokens issued by the operator

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, ai-external, backend, cli, security

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / External AI lane

**Branch:** `ft/BG-49-bot-tokens`

**Scope Change (2026-12-24):** re-scoped from "Bot accounts and hashed bot tokens". With no
accounts, bots have no owners: the operator registers them and issues their tokens from the
server's command line (ADR-010). The bot-owner role, the bot-management endpoints and the
dependency on BG-38 are gone.

**Description:**
Let outside bots in without accounts (FR-308, US-20, ADR-010). The operator, whoever runs
the server, registers each outside bot as a user of kind bot, owned by nobody, and issues its
credentials: random Bearer secrets, shown once, stored only as hashes and revocable at once.
The operator does this from the server's command line, against the server's database; no
HTTP request can. A request with a valid token acts as the bot's `Principal`, so outside
bots meet the same seat and permission checks as everyone else (FR-205).

**Acceptance Criteria:**
- [ ] A server command line (names fixed in the spec, for example
  `backgammon-server bots ...`) lets the operator register a bot (a display name), list the
  bots, rename one and retire one. It runs against `BG_DATABASE_URL`, and refuses with a
  clear message without it, since the in-memory store lives inside the server's process;
  whether development without a database gets a token another way is fixed in the spec
- [ ] The same command line issues a token for a bot, with an optional label, and prints its
  secret once; lists a bot's tokens by label, prefix, creation and last use; and revokes a
  token
- [ ] A token has a recognisable prefix, for secret scanners, and 256 random bits; only its
  SHA-256 hash is stored, and checks compare in constant time (ADR-010)
- [ ] `Authorization: Bearer <token>` resolves to the bot's principal through a use case; a
  missing, unknown or revoked token, or a retired bot, gives 401; a revoked token is refused
  from the very next request (UAT-24)
- [ ] The operator's use cases are wired into the command line only: no HTTP route registers
  a bot or issues a token, so no guest session and no bot token can reach them
- [ ] `GET /api/v1/bot/me` answers with the bot's user, so a client can check its token
- [ ] A Bearer token is never accepted where a cookie is expected, and the bot endpoints
  ignore cookies, so a browser session can never act as a bot
- [ ] The new tables pass the contract suite on both backends
- [ ] The docs show how the operator issues and revokes a token, locally (against
  `make db-up`) and in the Compose stack (`docker compose exec app ...`); an operator page
  may follow in M5 (FR-316)

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (registering and retiring bots,
  issuing and revoking tokens, resolving a token), `infrastructure/` (token generation and
  hashing, repositories), `api/` (`GET /api/v1/bot/me` and the Bearer dependency)
- The command line's module and its console script, beside `main.py`, whose composition
  root it reuses (place fixed in the spec)
- `backend/protocol/src/backgammon_protocol/` (bodies), migrations

**API Endpoints (if any):** proposed path; the final shape is fixed in the spec.
- Read the bot behind a token:
  - Method: GET
  - Path: `/api/v1/bot/me`
  - Request Schema: none (`Authorization: Bearer`)
  - Response Schema: the bot's user
  - Status Codes: 200, 401

**Database Changes (if any):**
- Bots are `users` rows of kind bot, owned by nobody (`User.owner_id` stays empty);
  bot-specific fields go into a `bots` table only if the spec needs one
- Table: `bot_tokens` (id, bot, label, prefix, hash, creation, last use, revocation)
- Indexes: unique hash

**Dependencies:**
- Blocks: BG-50, BG-51
- Is Blocked By: BG-35, BG-36
- Related To: BG-23 (the principal resolution it mirrors), BG-37 (the commands run in the app
  container, against the Compose database), BG-52 (the cookie side of ADR-010)

**Testing Requirements:**
- Unit Tests: token generation and hashing; each refusal of the Bearer resolution; the
  command line's arguments and output (the secret printed once, and never again)
- Integration Tests: the use cases on both backends; the command line against PostgreSQL; a
  revocation takes effect at once; no HTTP route reaches an operator use case
- E2E Tests: none (BG-51's runs use real tokens)
- Manual Testing: issue a token with the command line against `make db-up`, call
  `GET /api/v1/bot/me` with it, revoke it and call again

**Related Sections from Blueprint:**
- Technical Decisions > Decision 10: Guest-Only Identity
- Major Components > Component 4 (hashed bot tokens that the operator issues); Component 8:
  Bot SDK
- Data Architecture > Data Models (identity); Data Security
- Risks and Mitigations > Risk 8
- PRD: FR-205, FR-308, FR-601, FR-608, US-20, UAT-24, DATA-04, OQ-11

**Implementation Notes:**
- A token never appears in logs, error messages or URLs. A fast hash suits a high-entropy
  secret, so tokens are not hashed with a password hash (ADR-010).
- No per-owner limit on bots any more (PRD OQ-11): the operator decides which bots exist,
  and the Bot API's abuse limits stay in BG-50.
- Standards: Y233, Y103, PY105, PY501, PY507, Z200, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-49/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-49-bot-tokens`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the REST reference; how the operator issues and revokes a
  token; the `AGENTS.md` quick reference)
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / External AI lane

**Branch:** `ft/BG-50-bot-api`

**Scope Change (2026-12-24):** re-scoped only in who bots meet: people are never matched
with outside bots, and a bot's token comes from the operator (BG-49). The dependencies still
hold.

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
  formats people have. Bots never challenge people, who are not matched online (scope change
  of 2026-12-24); challenges between outside bots come with the M4 MCP server and the M5
  arena. The rule that only people start matches is relaxed for this case alone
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

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / External AI lane

**Branch:** `ft/BG-51-python-bot-sdk`

**Scope Change (2026-12-24):** re-scoped where it met accounts: the integration test and the
quick start get their token from the operator's command (BG-49) instead of an owner's
account, so the test runs the server over PostgreSQL, and the dependency on BG-38 becomes
one on BG-49.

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
  and making points, in about 50 lines) and a README quick start: get a token from the
  operator (on your own server, issue one with BG-49's command), set `BG_BOT_TOKEN`, run the
  bot
- [ ] An integration test starts the real server as a separate process, over PostgreSQL in a
  testcontainer (BG-35) with development settings, issues a bot and a token with BG-49's
  command against the same database, and runs the example bot through a whole match against
  the Random bot, once over each transport (SM-09, UAT-19); like BG-35's suite, it is
  skipped locally without Docker, with the reason, and always runs in CI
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
- Is Blocked By: BG-49, BG-50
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

- [ ] **BG-52: Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits and clean-up**

**Issue Type:** Task

**Summary:** Guest-session hardening: hashed ids, sliding expiry, Origin checks, rate limits
and clean-up

**Effort Estimate:** Medium (for reference only)

**Labels:** m3, platform, backend, api, security, auth

**Parent Epic:** EPIC-03-ACCOUNTS-PERSISTENCE (M3 Persistence and AI Connections)

**Milestone / Lane:** M3 Persistence and AI connections / Platform lane

**Branch:** `ft/BG-52-guest-session-hardening`

**Scope Change (2026-12-24):** new. It carries the parts of the dropped BG-38 that guests
still need, as ADR-010 decides.

**Description:**
Protect the guest session now that it is the only key to a guest's history (ADR-010).
Session ids are stored hashed; a session in use slides forward, so a returning guest keeps
its history; unsafe requests that rely on the cookie must come from an allowed origin, which
closes BG-23's R006 and BG-24's R007; guest creation is rate-limited; guests that never
started a match are cleaned up; and the code drops what only accounts needed.

**Acceptance Criteria:**
- [ ] Session ids are stored as SHA-256 hashes of their 256-bit tokens, in both stores; a
  migration hashes the existing rows in place, so no guest loses its session; resolving a
  cookie hashes it first, and a leaked table opens no session
- [ ] Sliding expiry: a session used again is extended to its full lifetime, at most once per
  interval, and the cookie's `Max-Age` follows; the lifetime and the interval are settings
  (`BG_` names and defaults fixed in the spec), and tests control them through the injected
  clock
- [ ] Unsafe requests that rely on the cookie (`POST`, `PUT`, `PATCH`, `DELETE`) are refused
  with 403 unless their `Origin` is on `BG_ALLOWED_ORIGINS`, through the same
  `admits_origin` the match socket uses (BG-24); how a request without an `Origin`, or with
  `Origin: null`, is treated is fixed in the spec (BG-24 Q004 warns about strict referrer
  policies); Bearer requests to the bot endpoints are not affected
- [ ] Guest creation is rate-limited per client address, through an in-process limiter behind
  a port (one instance, ADR-005), and answers 429 with `Retry-After`; the limits, and how
  the address is read behind a proxy, are fixed in the spec
- [ ] Guest clean-up (PRD OQ-06): a command removes the guests that have no match and whose
  session expired more than a set time ago (proposal: 30 days); a guest with any match is
  never removed; each run reports what it removed
- [ ] The `registered` user kind and the bot-owner and admin roles, which nobody can be
  granted any more, are removed from the application, the protocol and the generated client
  (ADR-010); whether `protocol_version` changes is decided in the spec
- [ ] The contract suite covers the hashed sessions, the sliding expiry and the clean-up on
  both backends

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (resolving a session, the limiter's
  port, the clean-up use case, the principal), `infrastructure/` (the hasher, the limiter,
  both stores, the settings), `api/` (the Origin check, renewing the cookie, the 429
  answer), `main.py`
- `backend/protocol/src/backgammon_protocol/` (`UserKind`), `contracts/openapi.json` and
  `frontend/src/shared/api/generated/` (regenerated, never edited), migrations
- `.knowledge/artifacts/architecture/architecture.md` (the delivery section),
  `.knowledge/02-protocol/` (the REST reference and the message reference)

**API Endpoints (if any):**
- No new endpoint. Every unsafe route that relies on the cookie gains the Origin check
  (403 `FORBIDDEN`), and `POST /api/v1/guest-sessions` gains a 429.

**Database Changes (if any):**
- Columns: `sessions` keeps a hash of the id instead of the id, and its expiry moves when it
  slides
- Migrations: one revision, which hashes the existing session ids in place
- Indexes: the hash keys the table; the clean-up's query gets what it needs (fixed in the
  spec)

**Dependencies:**
- Blocks: none in M3
- Is Blocked By: BG-24, BG-35, BG-36
- Related To: BG-23 (the cookie), BG-44 (the history a guest keeps), BG-49 (the Bearer side
  of ADR-010)

**Testing Requirements:**
- Unit Tests: hashing and resolving; the sliding expiry with a fake clock; the Origin rule
  for each method, with and without an `Origin`; the limiter with a fake clock; the
  clean-up's choice of guests
- Integration Tests: FastAPI's test client on both backends: a cross-site `POST` refused and
  a same-site one accepted; a session renewed and its cookie sent again; a 429 past the
  limit; the migration hashing existing rows; a guest with a match surviving the clean-up
- E2E Tests: none beyond BG-46's journeys, which keep passing
- Manual Testing: post to `/api/v1/guest-sessions` from a page on another origin and see the
  refusal; inspect `sessions` with `psql` and find only hashes

**Related Sections from Blueprint:**
- Technical Decisions > Decision 10: Guest-Only Identity
- Major Components > Component 4 (auth)
- Data Architecture > Data Models (identity); Data Storage (retention); Data Security
- Risks and Mitigations > Risk 8
- PRD: FR-201, FR-205, FR-601, FR-607, DATA-01, DATA-03, OQ-06, RISK-07

**Implementation Notes:**
- `application/` may not import `secrets`, `random` or `uuid` (import-linter), so hashes
  and limits come from ports implemented in `infrastructure/`.
- Never log a session id; compare secrets in constant time.
- Removing the `registered` kind changes the wire contract (`UserKind`) and the generated
  client: the frontend must not rely on it.
- Standards: Y100, Y103, Y104, PY105, PY501, PY507, Y414, Z200, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-52/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-52-guest-session-hardening`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference; the architecture page's
  delivery section; `AGENTS.md` lists the new settings)
- [ ] API documented (OpenAPI)
- [ ] Migration tested (upgrade and downgrade)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---
