# EPIC-02-PLAYABLE-SLICE: M2 Playable Slice

**Epic Details:**
Deliver the first playable game, in three lanes that meet at the `Agent` contract (BG-20).

- **Platform lane:** the wire protocol, the server with in-memory repositories, REST and
  WebSocket, guest sessions, the move-graph UI, animation and sound, Docker Compose; play
  against Random and hot-seat (BG-19, BG-21 to BG-30).
- **Built-in AI lane:** Heuristic, PubEval, process-pool agents and the arena CLI (BG-20,
  BG-31 to BG-33).
- **External AI lane:** the Claude agent, tested through the arena and a fake client (BG-34).
- **Done when:** a 5-point match against Random can be played in the browser; reconnect and
  duplicate-command e2e tests pass; Heuristic wins at least 90% against Random.

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-19 | Wire protocol package | Platform | Medium | `ft/BG-19-wire-protocol` |
| BG-20 | Policy and Agent contracts, RandomPolicy and process-pool agents | Built-in AI | High | `ft/BG-20-policy-agent-pool` |
| BG-21 | Server application layer with in-memory repositories | Platform | High | `ft/BG-21-server-application-core` |
| BG-22 | MatchSession actor and seat orchestration | Platform | High | `ft/BG-22-match-session-actor` |
| BG-23 | REST API v1 and guest sessions | Platform | Medium | `ft/BG-23-rest-api-guest-sessions` |
| BG-24 | WebSocket match channel with reconnect and idempotent commands | Platform | High | `ft/BG-24-websocket-match-channel` |
| BG-25 | Contract export and TypeScript client generation | Platform | Medium | `conf/BG-25-contract-codegen` |
| BG-26 | Frontend app shell, WsClient and GameSession | Platform | High | `ft/BG-26-frontend-session-layer` |
| BG-27 | Move-graph input and game room UI | Platform | High | `ft/BG-27-move-input-game-room` |
| BG-28 | Animation queue and sound | Platform | Medium | `ft/BG-28-animation-sound` |
| BG-29 | Docker image and Compose stack | Platform | Medium | `conf/BG-29-docker-compose` |
| BG-30 | Playable-slice end-to-end tests | Platform | Medium | `test/BG-30-playable-slice-e2e` |
| BG-31 | Arena CLI | Built-in AI | Medium | `ft/BG-31-arena-cli` |
| BG-32 | HeuristicPolicy | Built-in AI | Medium | `ft/BG-32-heuristic-policy` |
| BG-33 | PubEvalPolicy | Built-in AI | Medium | `ft/BG-33-pubeval-policy` |
| BG-34 | Claude agent with fake-client tests | External AI | High | `ft/BG-34-claude-agent` |

- [ ] **BG-19: Wire protocol package**

**Issue Type:** Task

**Summary:** Wire protocol package

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, backend, protocol, contracts

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-19-wire-protocol`

**Description:**
Create `backend/protocol` (`backgammon_protocol`), the single definition of the wire
contract (ADR-005, ADR-006): Pydantic v2 discriminated unions for every WebSocket message
and the REST bodies of the playable slice, mappers from engine values, and golden protocol
fixtures shared with the frontend.

**Acceptance Criteria:**
- [ ] `backend/protocol` is a workspace member that depends only on the engine and Pydantic;
  deptry and import-linter agree
- [ ] Client-to-server messages: `hello` (`protocol_version`, `last_seq`), `roll`,
  `submit_play` (`play_id`), `offer_double`, `respond_double` (take or drop), `offer_resign`
  (`level`), `respond_resign` (`accept`), `ready`; every game command carries a `cmd_id`
  (UUIDv7) and a `turn_id`
- [ ] Server-to-client messages: `snapshot`, `event` (with `seq`), `ack` (`cmd_id`,
  `duplicate`), `error` (`cmd_id`, `code`, including `STALE_TURN`), `presence`,
  `decision_required` (`turn_id`, `kind`, optional `graph` and `deadline`)
- [ ] DTOs for the snapshot, the events and the PlayGraph (nodes, edges, leaves with ids),
  with tested mappers from engine values
- [ ] A `protocol_version` constant; the JSON Schema of every union exports
  deterministically
- [ ] Golden protocol fixtures (messages, a snapshot, a graph) in `contracts/fixtures/`
  validate against the models
- [ ] mypy strict, with the Pydantic plugin, passes

**Technical Details:**

**Packages and Paths:**
- `backend/protocol/` (`pyproject.toml`, `src/backgammon_protocol/`, `tests/`)
- `contracts/fixtures/`

**Dependencies:**
- Blocks: BG-23, BG-24, BG-25
- Is Blocked By: BG-10, BG-12
- Related To: BG-21

**Testing Requirements:**
- Unit Tests: parse and serialise every message type (parametrised); discriminator errors;
  mappers from engine events and graphs
- Integration Tests: the fixtures validate; generated messages round-trip through JSON
  (Hypothesis)
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 2: Wire Protocol and Contracts
- Technical Decisions > Decision 5 and Decision 6
- PRD: FR-108, FR-202, FR-604

**Implementation Notes:**
- Protocol models stay at the delivery edge: the server's `application/` never imports them
  (ADR-002).
- Breaking changes bump `protocol_version`; new fields start optional
  (`.claude/rules/contracts.md`).
- Standards: PY107, PY110, PY301, Y404, Z200.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-19/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-19-wire-protocol`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the WebSocket protocol docs page)
- [ ] API documented (message reference)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-20: Policy and Agent contracts, RandomPolicy and process-pool agents**

**Issue Type:** Task

**Summary:** Policy and Agent contracts, RandomPolicy and process-pool agents

**Effort Estimate:** High (for reference only)

**Labels:** m2, ai-builtin, backend, ai, concurrency

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Built-in AI lane

**Branch:** `ft/BG-20-policy-agent-pool`

**Description:**
Create `backend/ai` (`backgammon_ai`) with the two AI contracts, a synchronous `Policy` and
an asynchronous `Agent`, the `RandomPolicy`, and `PolicyAgent`, which runs any policy in a
spawn-based process pool with a deadline and a fallback, so bot thinking never blocks the
server (ADR-012). The platform lane needs it for bot seats, and every other bot builds on
it.

**Acceptance Criteria:**
- [ ] A `Policy` protocol (`choose_play`, `cube_action`, `respond_double`) and an `Agent`
  protocol (`decide(DecisionRequest)` returning a `Decision`) are defined separately;
  `DecisionRequest` and `Decision` are frozen value objects covering play, cube and
  resignation decisions
- [ ] `RandomPolicy` picks uniformly among `legal_plays()` using an injected, seeded random
  source; the same seed gives the same choices
- [ ] `PolicyAgent` runs its policy in a spawn-based process pool; when the deadline passes
  or a worker fails, it returns the fallback policy's decision
- [ ] The fallback policy is injected; production wiring uses `HeuristicPolicy` once BG-32
  lands, and tests may inject `RandomPolicy`
- [ ] A test shows the event loop stays responsive while a slow policy thinks
- [ ] ADR-012 (Policy/Agent split and the process pool) is written and accepted, and settles
  how policy bots answer resignation offers
- [ ] `backgammon_ai` declares only what it imports (deptry): the engine, numpy when a
  policy needs it, and the Anthropic SDK only through the `[llm]` extra (BG-34)

**Technical Details:**

**Packages and Paths:**
- `backend/ai/` (`pyproject.toml`, `src/backgammon_ai/` with `policies/` and the agents
  module, `tests/`)
- `.knowledge/artifacts/architecture/` (ADR-012)

**Dependencies:**
- Blocks: BG-22, BG-31, BG-32, BG-33, BG-34
- Is Blocked By: BG-9, BG-12
- Related To: BG-21

**Testing Requirements:**
- Unit Tests: `RandomPolicy` determinism and legality; each decision kind
- Integration Tests: `PolicyAgent` with real spawned workers: deadline exceeded, worker
  crash, fallback; loop responsiveness
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI
- Technical Decisions > Decision 12: Policy/Agent Split and the Process Pool
- Open Questions (resignation answers for policy bots)
- PRD: FR-301, FR-302, FR-303

**Implementation Notes:**
- Policies must be picklable for the spawn start method; the composition root creates the
  pool once.
- The server's `application/` imports only the `Agent` protocol (ADR-002).
- Standards: PY102, PZ113, Y103, Y205, Y220, PZ201.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-20/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-20-policy-agent-pool`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the AI docs page)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-21: Server application layer with in-memory repositories**

**Issue Type:** Task

**Summary:** Server application layer with in-memory repositories

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, backend

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-21-server-application-core`

**Description:**
Create `backend/server` (`backgammon_server`) and its framework-free `application/` layer:
one class per use case for the playable slice, the ports they need as `Protocol`s, the
"one command, one unit of work" flow, and in-memory adapters that pass a repository contract
suite PostgreSQL will also run in M3.

**Acceptance Criteria:**
- [ ] One class per use case for the slice: create a guest; start a match against a bot or
  in hot-seat; handle a turn command (roll, submit play, double, take or drop, resign,
  accept or reject); read a match snapshot
- [ ] Ports as `Protocol`s: a match repository (append events with an expected version;
  unique `seq` and `cmd_id` per match), user and session repositories, an event publisher,
  a dice source, and the clock and id sources
- [ ] Each command is one unit of work: load the snapshot; decide; append the events with
  the expected version, plus the snapshot and read models; commit; publish only after the
  commit
- [ ] Dice are drawn from the dice source and committed as events before anything is
  published; a test with a recording publisher proves the order
- [ ] A repeated `cmd_id` returns the original result marked as a duplicate and changes
  nothing; a stale `turn_id` is refused with `STALE_TURN`; an expected-version conflict is
  detected
- [ ] Seat and role checks run inside the use cases against a `Principal`
- [ ] In-memory adapters pass a repository contract suite written to run against PostgreSQL
  later
- [ ] `main.py` is the composition root, wired by hand; import-linter enforces that
  `application/` imports neither FastAPI nor any adapter

**Technical Details:**

**Packages and Paths:**
- `backend/server/` (`pyproject.toml`, `src/backgammon_server/application/`,
  `src/backgammon_server/infrastructure/` for the in-memory adapters, `main.py`, `tests/`)

**Database Changes (if any):**
- None: in-memory repositories only. The PostgreSQL schema arrives in M3 (ADR-009).

**Dependencies:**
- Blocks: BG-22, BG-23
- Is Blocked By: BG-12
- Related To: BG-19, BG-20

**Testing Requirements:**
- Unit Tests: each use case against in-memory fakes
- Integration Tests: the repository contract suite; a scripted complete game through the use
  cases with a seeded dice source
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 3: Server Application Core; Component 4: Server
  Infrastructure and Delivery
- Technical Decisions > Decision 2 and Decision 4
- Data Architecture > Data Flow
- PRD: FR-109, FR-202, FR-205, FR-603

**Implementation Notes:**
- Use cases see engine types only, never protocol models or JSON (ADR-002); domain errors
  are mapped to error codes in `api/` (BG-23, BG-24).
- Standards: Y100, Y102, Y103, Y104, Y233, PY102, Z200, Z303.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-21/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-21-server-application-core`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the architecture page's server section)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-22: MatchSession actor and seat orchestration**

**Issue Type:** Task

**Summary:** MatchSession actor and seat orchestration

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, backend, concurrency

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-22-match-session-actor`

**Description:**
Implement the single-writer `MatchSession` actor (ADR-005): one per active match, fed by an
asyncio queue through which every command flows, whatever its source, bot decisions
included. After each command it works out which seat must act, and it drives bot seats
through the `Agent` contract.

**Acceptance Criteria:**
- [ ] Each active match has exactly one `MatchSession`, which takes commands one at a time
  from an asyncio queue; concurrent submitters are serialised
- [ ] After each committed command, the session finds the acting seat and publishes
  `decision_required` (with the graph for a play) to that seat only
- [ ] Seat kinds: a human principal; both seats held by one principal (hot-seat); an agent
  seat that calls `Agent.decide` and feeds the decision back through the same queue
- [ ] Sessions are created lazily, and rebuilt from the snapshot and the log on the first
  `hello` or command
- [ ] A headless integration test plays a complete match between a scripted human seat and
  the Random agent with seeded dice
- [ ] The startup sweeper that resumes bot games is left to M3, when matches persist

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (session and seats)

**Database Changes (if any):**
- None.

**Dependencies:**
- Blocks: BG-24
- Is Blocked By: BG-20, BG-21
- Related To: BG-23

**Testing Requirements:**
- Unit Tests: queue ordering; acting-seat computation for every phase; hot-seat
- Integration Tests: concurrent submitters; a complete match against Random; an agent that
  misses its deadline gets the fallback; a stateful test that interleaves commands from
  several sources
- E2E Tests: none (BG-30)
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 3: Server Application Core
- Technical Decisions > Decision 5: Real-Time Protocol
- Risks and Mitigations > Risk 4
- PRD: FR-301, FR-303, FR-110

**Implementation Notes:**
- Never block the event loop: CPU work goes through the process pool from BG-20.
- Sessions share no mutable state (PZ203).
- Standards: Y222, PZ113, PZ203, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-22/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-22-match-session-actor`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the concurrency section of the architecture
  page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-23: REST API v1 and guest sessions**

**Issue Type:** Task

**Summary:** REST API v1 and guest sessions

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, backend, api, security

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-23-rest-api-guest-sessions`

**Description:**
Add the FastAPI delivery layer for the playable slice: guest sessions behind an opaque
server-side cookie, a `Principal` for every request, and the REST endpoints under `/api/v1`
that the frontend needs to start and load matches. FastAPI stays a thin layer over the use
cases (ADR-002).

**Acceptance Criteria:**
- [ ] A guest visit creates a real guest user and an opaque server-side session, sent in an
  HttpOnly, Secure, SameSite=Lax cookie; guests are unrated
- [ ] Every request resolves a `Principal`; protected endpoints answer 401 without a session
  and 403 to non-participants
- [ ] The endpoints below exist, with request and response bodies from
  `backgammon_protocol`
- [ ] Domain errors map to typed error responses with stable codes
- [ ] The OpenAPI document describes every endpoint and schema
- [ ] Settings come from the environment with the `BG_` prefix (`BG_ENV`); the backend
  listens on port 8000

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/api/` (REST routers),
  `backend/server/src/backgammon_server/infrastructure/` (sessions, settings)

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- Create a guest session:
  - Method: POST
  - Path: `/api/v1/guest-sessions`
  - Request Schema: empty body
  - Response Schema: the guest principal (id, display name, kind); sets the session cookie
  - Status Codes: 201
- Read the current principal:
  - Method: GET
  - Path: `/api/v1/me`
  - Request Schema: none
  - Response Schema: the principal
  - Status Codes: 200, 401
- Start a match:
  - Method: POST
  - Path: `/api/v1/matches`
  - Request Schema: opponent (`random` or `hot_seat`); a match length N, or a money game
    with the Jacoby option
  - Response Schema: the match id and its seats
  - Status Codes: 201, 401, 422
- Load a match:
  - Method: GET
  - Path: `/api/v1/matches/{id}`
  - Request Schema: none
  - Response Schema: the snapshot DTO
  - Status Codes: 200, 401, 403, 404
- Health check (for Compose):
  - Method: GET
  - Path: `/api/v1/health`
  - Request Schema: none
  - Response Schema: status
  - Status Codes: 200

**Database Changes (if any):**
- None: users and sessions are in memory until M3.

**Dependencies:**
- Blocks: BG-24 (cookie authentication), BG-25 (OpenAPI), BG-26, BG-29
- Is Blocked By: BG-19, BG-21
- Related To: BG-22

**Testing Requirements:**
- Unit Tests: principal resolution; error mapping
- Integration Tests: FastAPI test client with the in-memory adapters: cookie flags; the 401,
  403, 404 and 422 paths; create a match and load it
- E2E Tests: BG-30
- Manual Testing: browse the OpenAPI docs locally

**Related Sections from Blueprint:**
- Major Components > Component 4: Server Infrastructure and Delivery
- Technical Decisions > Decision 10 (guest sessions)
- PRD: FR-201, FR-601, FR-604, FR-605

**Implementation Notes:**
- Check in the spec how each browser handles `Secure` cookies on `http://localhost`; WebKit
  is part of the e2e matrix.
- Standards: Y102, Y103, PY501, PY513, Z200.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-23/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-23-rest-api-guest-sessions`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the REST reference)
- [ ] API documented (OpenAPI)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-24: WebSocket match channel with reconnect and idempotent commands**

**Issue Type:** Task

**Summary:** WebSocket match channel with reconnect and idempotent commands

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, backend, api, realtime, security

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-24-websocket-match-channel`

**Description:**
Serve `/ws/matches/{id}` (ADR-005). Players connect with their session cookie, send `hello`
with the last `seq` they saw, receive the missed events or a snapshot and then the pending
decision, send commands, and get acknowledgements, events and errors. Every browser turn
takes this path.

**Acceptance Criteria:**
- [ ] The socket authenticates with the session cookie, and refuses connections whose
  `Origin` is not on the allowlist (cross-site WebSocket hijacking)
- [ ] After `hello` with `last_seq`, up to 200 missed events are replayed in order; a larger
  gap gives a `snapshot`; then the pending `decision_required` is re-sent to the acting seat
- [ ] Commands go through the match's `MatchSession`; every command gets an `ack` or an
  `error` carrying its `cmd_id`
- [ ] A repeated `cmd_id` gets the same `ack` again, with `duplicate` set, and changes
  nothing; a stale `turn_id` gets an `error` with `STALE_TURN`
- [ ] An unsupported `protocol_version` is refused with an explicit error code (behaviour
  fixed in the spec)
- [ ] `presence` messages report seats connecting and disconnecting; `decision_required`
  reaches the acting seat only
- [ ] Spectators are left to M4; non-participants are refused

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/api/` (WebSocket handlers)

**API Endpoints (if any):**
- Method: GET with a WebSocket upgrade
- Path: `/ws/matches/{id}`
- Request Schema: the client-to-server union from `backgammon_protocol`
- Response Schema: the server-to-client union from `backgammon_protocol`
- Status Codes: 101 on upgrade; close codes for unauthenticated, forbidden and unknown
  matches, fixed in the spec

**Database Changes (if any):**
- None.

**Dependencies:**
- Blocks: BG-26, BG-29, BG-30
- Is Blocked By: BG-19, BG-22, BG-23
- Related To: BG-25

**Testing Requirements:**
- Unit Tests: message routing; error mapping
- Integration Tests: test-client scenarios: reconnect with a gap of 200 or fewer events and
  with a larger gap; duplicate command; stale turn; disallowed origin; non-participant;
  unsupported protocol version; a stateful test that injects disconnects between commands
- E2E Tests: BG-30
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 4: Server Infrastructure and Delivery
- Technical Decisions > Decision 5: Real-Time Protocol
- Data Architecture > Data Flow
- Risks and Mitigations > Risk 4
- PRD: FR-202, FR-601, FR-603

**Implementation Notes:**
- Events are published only after the commit (ADR-004).
- Proposed: a send queue per connection, so a slow client cannot hold up its match session.
- Standards: Y221, PZ113, PY500, PY510.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-24/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-24-websocket-match-channel`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the WebSocket protocol docs page: reconnect and error codes)
- [ ] API documented (message flows)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-25: Contract export and TypeScript client generation**

**Issue Type:** Task

**Summary:** Contract export and TypeScript client generation

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, contracts, backend, frontend, ci

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `conf/BG-25-contract-codegen`

**Description:**
Close the loop between Python and TypeScript (ADR-006). The backend's `export-contracts`
writes `contracts/openapi.json`, WebSocket unions included; `@hey-api/openapi-ts`, pinned,
generates a typed SDK, Zod validators and TanStack Query options into
`frontend/src/shared/api/generated/`; and CI fails when the committed output drifts. This is
where `make gen-types` arrives.

**Acceptance Criteria:**
- [ ] An `export-contracts` command writes a deterministic `contracts/openapi.json` that
  includes the WebSocket message unions
- [ ] `@hey-api/openapi-ts`, at an exact pinned version, generates the SDK, the Zod schemas
  and the Query options into `frontend/src/shared/api/generated/`; the output is committed
  and marked `linguist-generated` in `.gitattributes`
- [ ] `make gen-types` regenerates everything, and `make check-types` fails when
  regenerating would change committed files
- [ ] `ci.yml` gains a path-filtered contract-drift job that feeds `ci-ok`
- [ ] Vitest validates the golden protocol fixtures with the generated Zod schemas
- [ ] Generated files are never edited by hand and are excluded from the linters

**Technical Details:**

**Packages and Paths:**
- `backend/server/` (`export-contracts`), `contracts/openapi.json`
- `frontend/src/shared/api/generated/`, `frontend/package.json` (generator pinned)
- `Makefile`, `.github/workflows/ci.yml`, `.gitattributes`

**Dependencies:**
- Blocks: BG-26
- Is Blocked By: BG-6 (`ci.yml`), BG-19, BG-23
- Related To: BG-14 (fixture schema), BG-24

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: the drift check fails on a deliberately changed model (shown once in
  the pull request); fixtures validate in Vitest
- E2E Tests: none
- Manual Testing: regenerate twice and confirm there is no diff

**Related Sections from Blueprint:**
- Major Components > Component 2: Wire Protocol and Contracts
- Technical Decisions > Decision 6: Contract Code Generation
- Risks and Mitigations > Risk 7
- PRD: FR-504

**Implementation Notes:**
- The CI change is approved with the build plan.
- Map generated DTOs to branded domain types in `src/shared`, never inside the generated
  folder (TY107).
- Standards: TY405, TY107, TZ103.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-25/`
- [ ] Implemented and reviewed in a pull request from `conf/BG-25-contract-codegen`
- [ ] Drift check proven; tests passing
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (how to regenerate contracts; `AGENTS.md` quick reference)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-26: Frontend app shell, WsClient and GameSession**

**Issue Type:** Task

**Summary:** Frontend app shell, WsClient and GameSession

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, frontend, realtime

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-26-frontend-session-layer`

**Description:**
Give the frontend its runtime: the router and providers in `src/app`, a new-game screen, and
the two classes that talk to the server. `WsClient` handles the connection, `hello`,
reconnects, command ids and validated frames; `GameSession` applies snapshots and events in
`seq` order and exposes the pending decision. Both sit behind Zustand vanilla stores.

**Acceptance Criteria:**
- [ ] TanStack Router routes: a play page (new game against Random or hot-seat; match length
  or money game, with the optional Jacoby rule) and a game room at `/matches/{id}`; a
  TanStack Query provider; the guest session is created on first use
- [ ] `WsClient` connects to `/ws/matches/{id}`, sends `hello` with the last applied `seq`,
  reconnects with backoff, gives each command a UUIDv7 `cmd_id`, and after a reconnect
  resends unacknowledged commands with the same id
- [ ] Every incoming frame is parsed with the generated Zod schemas and mapped to read-only,
  branded domain types; an invalid frame is reported, never cast into shape
- [ ] `GameSession` applies snapshots and events in `seq` order, ignores duplicates, and
  exposes the pending decision and its graph from a Zustand vanilla store
- [ ] `STALE_TURN` and the other error codes become user-facing messages and trigger a
  resync
- [ ] Coverage: `src/shared` at least 90%, `src/features` at least 80%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/app/` (router, providers), `frontend/src/features/` (play and game features),
  `frontend/src/shared/` (`WsClient`, `GameSession`, stores)

**Frontend Components (if any):**
- Component Name: play page (new game) and game route shell (names fixed in the spec)
- Props: route parameters (the match id)
- State: `GameSession` in a Zustand vanilla store; REST data through TanStack Query
- Styling: Tailwind v4 with theme tokens

**Dependencies:**
- Blocks: BG-27, BG-29
- Is Blocked By: BG-23 (guest session, match creation), BG-24, BG-25
- Related To: BG-28

**Testing Requirements:**
- Unit Tests: `WsClient` against a fake socket (reconnect, resend, duplicates);
  `GameSession` ordering and duplicate handling
- Integration Tests: features with MSW mocking only the network edge
- E2E Tests: BG-30
- Manual Testing: start a game against Random from the play page in the dev server

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA
- Technical Decisions > Decision 5 and Decision 6
- PRD: FR-201, FR-202, FR-604

**Implementation Notes:**
- Classes for services, functions for components (`.claude/rules/frontend.md`); cancellation
  through `AbortSignal`; typed events instead of string-based ones.
- Standards: TY106, TY107, TY300, TY405, TY500, TY502, TY503, TY604, TZ103, TZ300.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-26/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-26-frontend-session-layer`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (TSDoc on `WsClient` and `GameSession`; the frontend docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-27: Move-graph input and game room UI**

**Issue Type:** Task

**Summary:** Move-graph input and game room UI

**Effort Estimate:** High (for reference only)

**Labels:** m2, platform, frontend, accessibility

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-27-move-input-game-room`

**Description:**
Let people play. `MoveGraph` walks the server's graph, a `move-input` reducer turns clicks,
drags and keys into graph steps, and the game room puts the board, player cards, score and
action bar together, hot-seat mode included. The client only follows edges; it has no rules
code (ADR-003).

**Acceptance Criteria:**
- [ ] `MoveGraph`, in `src/domain`, gives the movable checkers and their destinations at the
  current node, applies an edge, undoes to the previous node, and detects a forced path and
  a reached leaf
- [ ] The `move-input` reducer has the states idle, selected, dragging and choosing, as a
  discriminated union with exhaustive handling
- [ ] Click-to-move and Pointer Events drag work with mouse, pen and touch, without a
  drag-and-drop library
- [ ] Forced moves play automatically; undo and confirm stay local until confirm sends
  `submit_play` with the leaf id
- [ ] Keyboard play: roving focus over the overlay; shortcuts for roll, undo, confirm,
  double and resign; live-region announcements of each move; typed notation resolving to a
  graph path (Should)
- [ ] Game room: player cards (name, pip count), score with a Crawford badge, an action bar
  that offers only valid actions (roll, double, take or drop, resign with a level, undo,
  confirm), and a moves tab; the chat and commentary tabs come in M4 and M5
- [ ] Hot-seat: one device acts for both sides; the board orientation (PRD OQ-14) is
  decided in the spec
- [ ] fast-check properties pass: every walk ends at a leaf; undo restores the previous
  node; no destination outside the graph is ever offered; every path to a leaf submits that
  leaf's id
- [ ] Coverage: `src/domain` at least 95%, `src/features` at least 80%

**Technical Details:**

**Packages and Paths:**
- `frontend/src/domain/` (`MoveGraph`, `move-input` reducer, notation)
- `frontend/src/features/` (game room), on top of the board from BG-15

**Frontend Components (if any):**
- Component Name: game room, action bar, player card, score board, moves tab (names fixed in
  the spec)
- Props: the `GameSession` view and command callbacks
- State: the `move-input` reducer locally; the `GameSession` store from BG-26
- Styling: Tailwind v4 and theme tokens; React Aria Components for buttons, dialogs and
  menus

**Dependencies:**
- Blocks: BG-28, BG-30
- Is Blocked By: BG-10 (graph fixtures), BG-15, BG-26
- Related To: BG-13

**Testing Requirements:**
- Unit Tests: reducer transitions (parametrised); `MoveGraph` on the graph fixtures in
  `contracts/fixtures/`
- Integration Tests: Testing Library on the game room, querying by role and name
- E2E Tests: keyboard-only turn and hot-seat in BG-30
- Manual Testing: play a full game with mouse, touch emulation and keyboard

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA
- Technical Decisions > Decision 3 and Decision 7
- PRD: FR-110, FR-404, FR-405, FR-406

**Implementation Notes:**
- If a rule seems to be needed in TypeScript, the server is missing a field
  (`.claude/rules/frontend.md`).
- Standards: Y225, TY106, TY107, TY300, TY302, TY400, Z300, plus the React IDs from BG-13.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-27/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-27-move-input-game-room`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (keyboard shortcuts; the frontend docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-28: Animation queue and sound**

**Issue Type:** Task

**Summary:** Animation queue and sound

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, frontend, ux, accessibility

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `ft/BG-28-animation-sound`

**Description:**
Make the game feel alive. An `AnimationQueue` plays server events in order: checkers keep
stable ids and hop, hit checkers fly to the bar, dice tumble, and reduced motion is
respected. Web Audio plays the sounds.

**Acceptance Criteria:**
- [ ] `AnimationQueue` plays events strictly in `seq` order and never shows a state the
  server did not send; when the queue is empty, the board equals the `GameSession` state
- [ ] Checkers keep stable ids; each hop takes about 220 ms times the speed setting; hit
  checkers fly to the bar; dice tumble
- [ ] With `prefers-reduced-motion`, movement animations are replaced by instant updates
- [ ] Dice, checker and hit sounds play through Web Audio; sound can be turned off (Could)
- [ ] The animation speed can be changed, and is kept locally until preferences sync in M3

**Technical Details:**

**Packages and Paths:**
- `frontend/src/shared/` (`AnimationQueue`, audio service), `frontend/src/features/`
  (animated board parts)

**Frontend Components (if any):**
- Component Name: animated checker and dice parts (names fixed in the spec)
- Props: the event stream from `GameSession`
- State: the animation queue
- Styling: Motion for transitions; theme tokens

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-27
- Related To: BG-30 (end-to-end runs use reduced motion)

**Testing Requirements:**
- Unit Tests: queue ordering; catching up after a resync; the reduced-motion path
- Integration Tests: the game room with animations enabled and disabled
- E2E Tests: covered indirectly by BG-30
- Manual Testing: watch a full game at several speeds, with and without reduced motion

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA (feel)
- PRD: FR-407, FR-408, US-07

**Implementation Notes:**
- Audio is a `shared` service, so features never touch the Web Audio API directly.
- Standards: TY502, TY503, Y221.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-28/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-28-animation-sound`
- [ ] Tests written and passing; coverage gates met
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (settings and accessibility notes)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-29: Docker image and Compose stack**

**Issue Type:** Task

**Summary:** Docker image and Compose stack

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, infrastructure, docker

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `conf/BG-29-docker-compose`

**Description:**
Package the slice: one multi-stage `Dockerfile` whose non-root runtime serves the API and the
built SPA from a single uvicorn worker, and Compose files to run it locally, to develop with
reload and Vite, and to run the end-to-end tests. This is where `make docker-up` arrives.

**Acceptance Criteria:**
- [ ] The multi-stage `Dockerfile` builds the SPA and installs only the server's dependency
  closure (no `backgammon_training`); the runtime user is not root; one uvicorn worker serves
  `/api`, `/ws` and the SPA
- [ ] `compose.yaml` runs the app with a health check; PostgreSQL and the one-shot migration
  job join in M3
- [ ] `compose.override.yaml` (development) enables reload and runs Vite on port 3000,
  proxying `/api` and `/ws` to the backend
- [ ] `compose.e2e.yaml` runs the stack for the browser tests
- [ ] `make docker-up` and `make docker-down` start and stop the stack; after
  `make docker-up`, `http://localhost:3000` serves the app
- [ ] No Redis or other extra services

**Technical Details:**

**Packages and Paths:**
- `Dockerfile`, `compose.yaml`, `compose.override.yaml`, `compose.e2e.yaml`, `Makefile`,
  `.dockerignore`

**Database Changes (if any):**
- None: in-memory adapters in M2.

**Dependencies:**
- Blocks: BG-30
- Is Blocked By: BG-23, BG-24, BG-26
- Related To: BG-25

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: build the image and wait for the health check
- E2E Tests: BG-30 runs against `compose.e2e.yaml`
- Manual Testing: `make docker-up`, play a few moves, check the container's user

**Related Sections from Blueprint:**
- Major Components > Component 11: Tooling, CI, Containers and Docs
- Technical Decisions > Decision 5 (one instance, no Redis)
- PRD: FR-506, US-32

**Implementation Notes:**
- If end-to-end runs use seeded dice (blueprint open question), enable them only in
  `compose.e2e.yaml`, never in production settings.
- Secrets come from the environment and `.env`, never from the image.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-29/`
- [ ] Implemented and reviewed in a pull request from `conf/BG-29-docker-compose`
- [ ] Image builds and the health check passes
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (README quick start; getting-started chapter)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-30: Playable-slice end-to-end tests**

**Issue Type:** Task

**Summary:** Playable-slice end-to-end tests

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, platform, testing, e2e

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Platform lane

**Branch:** `test/BG-30-playable-slice-e2e`

**Description:**
Prove the slice works end to end in real browsers: a guest against a bot, reconnecting, a
duplicated command, a keyboard-only turn and hot-seat, run against `compose.e2e.yaml` on
every pull request through `e2e.yml`. Also record the manual 5-point match against Random
that closes M2.

**Acceptance Criteria:**
- [ ] Playwright specs on Chromium, Firefox, WebKit and mobile cover: a guest playing the
  Random bot; a reconnect mid-turn that resumes with the pending decision; a duplicated
  command acknowledged as a duplicate and applied once; a keyboard-only turn; a hot-seat
  game
- [ ] The suite runs in `e2e.yml` on pull requests against `compose.e2e.yaml`, and is green
- [ ] An axe scan of the game room reports no violations
- [ ] The manual acceptance run is recorded in the pull request: `make docker-up`, a full
  5-point match against Random at `http://localhost:3000`, and a hot-seat game

**Technical Details:**

**Packages and Paths:**
- `frontend/e2e/`, `.github/workflows/e2e.yml`, `compose.e2e.yaml`

**Dependencies:**
- Blocks: completion of EPIC-02-PLAYABLE-SLICE
- Is Blocked By: BG-18, BG-24, BG-27, BG-29
- Related To: BG-28

**Testing Requirements:**
- Unit Tests: none
- Integration Tests: none
- E2E Tests: as in the acceptance criteria
- Manual Testing: the recorded 5-point match against Random and the hot-seat game

**Related Sections from Blueprint:**
- Major Components > Component 10: Frontend SPA; Component 11: Tooling, CI, Containers and
  Docs
- Risks and Mitigations > Risk 4 and Risk 10
- PRD: SM-05, SM-06, UAT-04 to UAT-12

**Implementation Notes:**
- Run with reduced motion for speed and stability, and keep traces on failure.
- How the duplicate-command spec resends a frame with the same `cmd_id` is decided in the
  spec.
- Standards: Y406, Z301, Z302, TY603.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-30/`
- [ ] Specs reviewed in a pull request from `test/BG-30-playable-slice-e2e`
- [ ] Suite green in `e2e.yml`; manual run recorded
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (how to run the e2e suite locally)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-31: Arena CLI**

**Issue Type:** Task

**Summary:** Arena CLI

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, ai-builtin, backend, ai, cli

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Built-in AI lane

**Branch:** `ft/BG-31-arena-cli`

**Description:**
An offline arena, `backgammon-arena`, that pits any two registered policies against each
other with seeded dice and reports wins and points per game with confidence intervals. It
also lets a person play a policy from the terminal. From now on, every bot's strength is
measured with it.

**Acceptance Criteria:**
- [ ] `uv run backgammon-arena <policy> <policy> --games N --seed S` plays N games and
  reports wins and points per game with their confidence intervals
- [ ] Policies are looked up by name in a registry: `random` now; `heuristic`, `pubeval` and
  `claude` register as they land
- [ ] The same seed gives identical results
- [ ] A duplicate-dice mode (pairs of games with the same dice and swapped sides) is
  available (Should; the M4 gating needs it)
- [ ] A terminal mode lets a person play a policy by typing moves
- [ ] A short smoke run is part of the test suite

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/arena/`; the `backgammon-arena` console script in
  `backend/ai/pyproject.toml`

**Dependencies:**
- Blocks: BG-32, BG-33, BG-34
- Is Blocked By: BG-20
- Related To: BG-12

**Testing Requirements:**
- Unit Tests: statistics (confidence intervals on known inputs); seed determinism
- Integration Tests: Random against Random comes out near even; terminal mode with scripted
  input
- E2E Tests: none
- Manual Testing: play a game against Random in the terminal

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI
- PRD: FR-311, US-24

**Implementation Notes:**
- The arena runs fully offline, on the engine and the decider; no server is involved.
- Standards: Y231, Y103, PY302, Y404.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-31/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-31-arena-cli`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (CLI help; the AI docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-32: HeuristicPolicy**

**Issue Type:** Task

**Summary:** HeuristicPolicy

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, ai-builtin, backend, ai

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Built-in AI lane

**Branch:** `ft/BG-32-heuristic-policy`

**Description:**
The first real bot: a hand-written evaluation that chooses among the legal plays. It also
becomes the fallback for every agent (missed deadlines, worker failures, Claude failures),
so it must be fast and always legal.

**Acceptance Criteria:**
- [ ] `HeuristicPolicy` scores each legal play with a documented hand-written evaluation and
  picks the best, with a deterministic tie-break
- [ ] `uv run backgammon-arena heuristic random --games 1000 --seed 1` gives at least 90%
  wins
- [ ] Cube and resignation behaviour follow a documented baseline rule (blueprint open
  question, settled in this spec)
- [ ] The production composition root wires `HeuristicPolicy` as the `PolicyAgent` fallback
- [ ] A decision fits well inside the agent deadline (target measured and set in the spec)

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/policies/`

**Dependencies:**
- Blocks: BG-34
- Is Blocked By: BG-20, BG-31
- Related To: BG-33

**Testing Requirements:**
- Unit Tests: evaluation features on hand-built positions; a property that the policy always
  returns a legal play
- Integration Tests: the 1,000-game arena run above (with a short run in the regular suite)
- E2E Tests: none
- Manual Testing: play the heuristic bot from the terminal

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI
- Open Questions (cube behaviour before the TD-based `CubeStrategy`)
- PRD: FR-302, FR-303, SM-07, UAT-13

**Implementation Notes:**
- The evaluation features (for example pip count, blots, made points, primes, anchors) are
  chosen in the spec.
- Standards: Y220, PY302, Y414.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-32/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-32-heuristic-policy`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the evaluation explained on the AI docs page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-33: PubEvalPolicy**

**Issue Type:** Task

**Summary:** PubEvalPolicy

**Effort Estimate:** Medium (for reference only)

**Labels:** m2, ai-builtin, backend, ai

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / Built-in AI lane

**Branch:** `ft/BG-33-pubeval-policy`

**Description:**
Implement Tesauro's published PubEval evaluator, the standard baseline that every later bot,
the M4 TD network included, is measured against.

**Acceptance Criteria:**
- [ ] `PubEvalPolicy` encodes positions the way the published reference does and applies the
  published race and contact weights to choose a play
- [ ] Encodings and scores match the reference implementation on a set of test positions
- [ ] Sanity check: PubEval beats Random in a seeded arena run (more than 50% wins with 95%
  confidence)
- [ ] Arena results against Random and against Heuristic are recorded in the pull request
- [ ] Cube behaviour follows the same documented baseline as Heuristic until `CubeStrategy`
  arrives in M4

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/policies/`

**Dependencies:**
- Blocks: none in M2 (it is the baseline for the M4 gating and the M5 leaderboard)
- Is Blocked By: BG-20, BG-31
- Related To: BG-32

**Testing Requirements:**
- Unit Tests: encoding and scoring against reference values
- Integration Tests: arena runs against Random and Heuristic
- E2E Tests: none
- Manual Testing: none

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI
- PRD: FR-302, FR-313, DEP-12

**Implementation Notes:**
- numpy is allowed in `backgammon_ai` (ADR-002); credit the source in the README's credits.
- Standards: PY302, PY611.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-33/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-33-pubeval-policy`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (the AI docs page; README credits)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-34: Claude agent with fake-client tests**

**Issue Type:** Task

**Summary:** Claude agent with fake-client tests

**Effort Estimate:** High (for reference only)

**Labels:** m2, ai-external, backend, ai, llm

**Parent Epic:** EPIC-02-PLAYABLE-SLICE (M2 Playable Slice)

**Milestone / Lane:** M2 Playable slice / External AI lane

**Branch:** `ft/BG-34-claude-agent`

**Description:**
The in-app Claude opponent as an `Agent` in `backgammon_ai.llm`: one Messages API call per
decision, choosing among numbered legal plays with a one-line comment, and every failure
falling back to the heuristic bot. In M2 it is tested only through the arena and a fake
client; it reaches players in M5.

**Acceptance Criteria:**
- [ ] `ClaudeAgent` implements `Agent` in `backgammon_ai.llm`, behind the optional `[llm]`
  extra; the Anthropic client is injected, and tests use a fake
- [ ] One Messages API call per decision, with structured output `{play_id, comment}`; plays
  are numbered in the prompt; `play_id` is range-checked in code; forced `tool_choice` is
  not used
- [ ] Settings: model `claude-opus-5-5` by default, changeable; effort mapped from the
  difficulty and always set explicitly; the server-side refusal fallback on; a 60 s timeout
  with one retry; the key read from `BG_ANTHROPIC_API_KEY`
- [ ] Forced moves skip the call; the system prompt is cached; the prompt asks for a
  one-line comment, never for reasoning, and contains game state only
- [ ] The heuristic policy decides on a refusal, a `max_tokens` stop, invalid or
  out-of-range output, a timeout after the retry, or any API error; each branch has a
  fake-client test
- [ ] Without an API key, or with the kill-switch setting on, the agent reports itself
  unavailable, so the product can hide it (product guards in M5)
- [ ] `backgammon-arena claude heuristic` runs with the fake client in the test suite, and
  with a real key locally when the owner chooses
- [ ] Cube and resignation decisions follow the approach chosen in ADR-014 (blueprint open
  question)
- [ ] ADR-014 (Claude opponent and cost controls) is written and accepted

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/llm/`; the `[llm]` extra in `backend/ai/pyproject.toml`
- `.knowledge/artifacts/architecture/` (ADR-014)

**Dependencies:**
- Blocks: none in M2 (the M5 bot picker builds on it)
- Is Blocked By: BG-20, BG-31, BG-32
- Related To: BG-33

**Testing Requirements:**
- Unit Tests: prompt building (numbering, forced-move skip, caching flag, explicit effort);
  output parsing and range checks; every fallback branch with the fake client
- Integration Tests: an arena run with the fake client
- E2E Tests: none
- Manual Testing: an optional live run with a real key (spend needs the owner's OK)

**Related Sections from Blueprint:**
- Major Components > Component 6: Claude Opponent
- Technical Decisions > Decision 14: Claude Opponent and Cost Controls
- Risks and Mitigations > Risk 5
- PRD: FR-306, FR-307, INT-01, UAT-14

**Implementation Notes:**
- Re-load the `claude-api` skill before implementing, to confirm the exact SDK bindings
  (structured output, effort, prompt caching, refusal handling).
- Never log the API key; record token usage per call, for the quota work in M5 (Should).
- Standards: Y103, Y405, PZ113, PY500, PY507, Z303.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-34/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-34-claude-agent`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the AI docs page; `.env.example` lists the key)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---
