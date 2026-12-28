---
created: 2026-12-23
author: Hayoun-Gabriel
id: bg-platform
related_prd: .knowledge/artifacts/requirements/backgammon-platform-prd.md
related_hld: none (this blueprint is the HLD)
status: delivered
---

# Backgammon Platform - Technical Blueprint

**Final status (2026-12-28): delivered.** Milestones M0 to M6 are complete, and the final acceptance (BG-81, `.knowledge/artifacts/tickets/BG-81/acceptance-report.md`) records the evidence for every scenario of the PRD. The platform runs locally and is not deployed: ADR-016 is accepted as the local-only decision. Three items wait for the owner: Claude Code's run over MCP (UAT-22, pending IT and Security approval), the first live ChatGPT game (no credit on the OpenAI account) and a live Claude game in the browser (UAT-25, covered by recorded evidence). Each risk below ends with its outcome.

Approved by Hayoun-Gabriel on 2026-12-23, together with the build plan it is derived from.
The options and rationale below come from that plan and from the ADRs in
`.knowledge/artifacts/architecture/`; no external research was performed for this
blueprint.

## Scope Change (2026-12-24)

On 2026-12-24 the owner dropped online play between people and user accounts (PRD, "Scope
Change"). This blueprint is updated to match; decision and component numbers are kept.

- **Removed:** the lobby, invites, quick match, matchmaking and chat; spectating people's
  games; player ratings, player leaderboards and profiles; email and password, GitHub and
  Google sign-in, account emails, preferences synced to the server and account-based roles;
  the admin pages and clocks that went with them.
- **Kept:** play against the built-in bots and hot-seat; the theme picker and editor, stored
  in the browser; the Bot API with hashed bot tokens, the Python SDK and the MCP server;
  PostgreSQL persistence with the history and replays of a guest's own matches; every AI
  lane, including the Claude opponent, the live AI arena and the bot leaderboard; shipping.
- **What changes here:**
  - Decision 10 becomes guest-only identity (ADR-010, accepted): people are guests behind
    BG-23's session cookie, outside bots use tokens the operator issues, and nobody has an
    account;
  - Decision 11 rates bots only;
  - Decision 14's cost guards become global: an API key present, a kill-switch and the
    operator's daily budget;
  - the frontend (Component 10) loses its sign-in, lobby, profile and admin screens;
  - the Bot SDK (Component 8) and the MCP server (Component 9) use operator-issued tokens;
  - the data architecture loses its account tables (identities, server-side preferences,
    people's ratings);
  - the implementation phases are re-planned: M3 Persistence and AI connections, M4
    TD-Gammon and the MCP server, M5 AI in the product, M6 Ship, each with its done-when.

## Business Context Reference

**PRD Reference**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`

*For detailed business goals, scope, user stories, and success criteria, see the related PRD above.*

**Technical Focus**:
- This blueprint focuses on technical architecture and implementation strategy.
- Business requirements and user workflows are documented in the PRD: goals G1 to G5,
  user stories US-01 to US-33 and requirements FR-101 to FR-608.
- The blueprint translates them into packages, boundaries, contracts, data and a phased
  delivery from M0 to M6.

In short, the PRD asks for a web backgammon platform with complete match-play rules (G1),
durable play for guests, with the history and replays of their own matches (G2, re-scoped
on 2026-12-24 from online play and accounts), built-in and external AI players behind one
seat contract (G3), a polished, accessible and themeable board (G4), and a codebase that
works as an engineering showcase (G5).

## Scope

**PRD Scope Reference**: See section 6 of the PRD for the complete functional scope, milestone
by milestone.

**Technical Scope** (what this blueprint covers):
- **Major technical components:** seven Python packages (`backgammon_engine`,
  `backgammon_protocol`, `backgammon_ai`, `backgammon_training`, `backgammon_server`,
  `backgammon_bot`, `backgammon_mcp`), the React frontend, the `contracts/` folder, and the
  tooling, CI, container and docs set-up.
- **Architecture patterns and design decisions:** ports and adapters, an event-sourced match
  decider, a server-authoritative legal-move graph, single-writer match actors, and the
  Policy/Agent split for AI.
- **Integration points and interfaces:** REST, WebSockets, the bot long-poll API, MCP, the
  Anthropic Messages API and GitHub.
- **Data models and storage strategy:** an append-only match event log with snapshots and
  read models in PostgreSQL; in-memory fakes before M3 and in unit tests.
- **Non-functional requirements:** performance, scalability, reliability, security,
  observability and maintainability.
- **Delivery:** seven phases, one per milestone. Every milestone, M0 to M6, is decomposed into
  tickets under `tickets/` next to this file (M4 to M6 on 2026-12-25).

### Technical Assumptions

- Python 3.13 in a uv workspace (members `backend/*`, and `sdk/*` once the SDKs exist), with
  ruff at 88 columns, mypy in strict mode, import-linter and deptry (ADR-001).
- Node.js 24 LTS with npm; the Vite dev server runs on port 3000, the backend on port 8000
  from M2, and the docs preview on port 8001.
- The Makefile is the single entry point and stays compatible with GNU Make 3.81 (macOS).
- One application instance with one uvicorn worker; no Redis. PostgreSQL `LISTEN`/`NOTIFY`
  is the upgrade path if more instances are ever needed (ADR-005).
- PostgreSQL 17+ from M3; in-memory repositories in M2 and in unit tests.
- A multi-stage Docker image and Docker Compose for local runs; hosting only if a fully free
  option exists when M6 starts.
- GitHub Actions for CI, GitHub Pages for the docs, GitHub Issues as the tracker.
- Evergreen browsers on desktop and mobile, from 390 px wide.
- The Anthropic API is optional: the `[llm]` extra and `BG_ANTHROPIC_API_KEY` enable the
  Claude opponent, which is hidden otherwise.
- Server settings use the `BG_` prefix (`BG_ENV`, `BG_DATABASE_URL` from M3,
  `BG_ANTHROPIC_API_KEY`) and live in a git-ignored `.env`.

## Architecture Overview

**High-Level Architecture**:

```mermaid
flowchart LR
    spa["Browser SPA<br/>React + TypeScript"]
    sdkbot["External bot<br/>backgammon_bot"]
    llmclient["Claude Code or<br/>Claude Desktop"]
    mcp["backgammon_mcp<br/>stdio MCP server"]

    subgraph server["backgammon_server, one instance"]
        api["api<br/>REST and WebSockets"]
        app["application<br/>use cases, MatchSession actors, ports"]
        infra["infrastructure<br/>db, auth, agents pool, settings"]
    end

    engine["backgammon_engine<br/>pure rules"]
    ai["backgammon_ai<br/>policies, search, neural, llm"]
    pool["process pool<br/>CPU-bound policies"]
    db[("PostgreSQL 17+<br/>from M3")]
    anthropic["Anthropic<br/>Messages API"]
    training["backgammon_training<br/>offline self-play"]

    spa -->|"REST, /ws/matches/{id}"| api
    sdkbot -->|"/ws/bot or long-poll"| api
    llmclient -->|"stdio"| mcp
    mcp -->|"Bot API"| api
    api --> app
    infra -.->|"implements ports"| app
    app --> engine
    infra --> pool
    pool --> ai
    ai --> engine
    infra --> db
    ai -->|"llm extra"| anthropic
    training -.->|"model files"| ai
```

- **Clients.** Browsers use REST under `/api/v1` and the match WebSocket. External bots use
  `/ws/bot` or the REST long-poll pair. LLM clients run `backgammon_mcp`, which talks to the
  same Bot API with an ordinary bot token.
- **Server.** `api/` maps protocol messages to use cases; `application/` holds the use cases,
  the ports and one `MatchSession` actor per active match; `infrastructure/` implements the
  ports (database, auth, agents pool, settings); `main.py` wires everything by hand.
- **Rules.** Every decision about legality and match flow is made by `backgammon_engine`,
  which has no dependencies and does no I/O. The frontend only walks the legal-move graph
  the server sends.
- **AI.** Built-in policies run in a process pool behind the `Agent` protocol; the Claude
  opponent is an `Agent` that calls the Anthropic API; training runs offline and only hands
  model files to `backgammon_ai`.
- **Data flow.** A command enters the match's actor queue, becomes one unit of work (load,
  decide, append, commit) and its events are published to the seats and spectators after the
  commit (see Data Architecture).

**Package Boundaries** (ADR-002):

| Package | Path | Role | May depend on |
|---|---|---|---|
| `backgammon_engine` | `backend/engine` | Value objects, move generation, PlayGraph, MatchDecider, GNUBG codecs | Standard library only; no I/O |
| `backgammon_protocol` | `backend/protocol` | Pydantic models for every REST body and WebSocket message | Engine, Pydantic |
| `backgammon_ai` | `backend/ai` | Policies, search, neural evaluation, cube strategy, agents, Claude opponent, arena | Engine, numpy; Anthropic SDK only through the `llm` extra |
| `backgammon_training` | `backend/training` | Offline TD(λ) self-play, gating, promotion | Engine, AI; never in the server image |
| `backgammon_server` | `backend/server` | Use cases, match sessions, persistence, auth, REST and WebSocket delivery | Engine, protocol, AI; never training or the SDKs |
| `backgammon_bot` | `sdk/python` | Python SDK for external bots | Protocol (and the engine through it); reaches the server only over the network |
| `backgammon_mcp` | `sdk/mcp` | MCP server for LLM clients | Bot SDK, protocol |

Inside the server, `api/` and `infrastructure/` depend on `application/` and never on each
other; `application/` depends only on the engine and on the AI package's `Agent` protocol.
Inside the frontend, imports flow `app` → `features` → `shared` → `domain`. import-linter,
deptry and eslint-plugin-boundaries enforce all of this in `make lint`.

**Repository Layout**:

```text
backgammon_ai/
├── backend/
│   ├── engine/        # backgammon_engine: board, dice, cube, play, movegen/, match/, variants, codecs
│   ├── protocol/      # backgammon_protocol: wire contract (M2)
│   ├── ai/            # backgammon_ai: policies/, search/, neural/, cube/, llm/, arena/ (M2+)
│   ├── training/      # backgammon_training: TD(λ) self-play and gating CLI (M4)
│   └── server/        # backgammon_server: application/, infrastructure/, api/, main.py (M2)
├── sdk/
│   ├── python/        # backgammon_bot: BotClient, Bot, BotRunner, examples/ (M3)
│   └── mcp/           # backgammon_mcp: MCP server over stdio (M4)
├── frontend/          # React + TypeScript (Vite): src/{app,domain,features,shared,styles}, e2e/
├── contracts/         # openapi.json (generated) and fixtures/ shared by pytest and Vitest (M1+)
├── docs/              # Sphinx site; mirrors .knowledge pages at build time
├── .knowledge/        # PRD, blueprint, ADRs, ticket specs and plans, knowledge chapters
└── pyproject.toml, uv.lock, Makefile, Dockerfile and compose*.yaml (M2), AGENTS.md, CLAUDE.md
```

**Technology Stack**:
- **Frontend technologies:** React 19 with the React Compiler; TypeScript strict with
  `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes` and `erasableSyntaxOnly`; Vite;
  TanStack Router and Query; Zustand vanilla stores; Tailwind v4 with CSS variables; React
  Aria Components; Motion; React Hook Form with Zod 4; Pointer Events (no drag-and-drop
  library); lucide-react; Web Audio.
- **Backend technologies:** Python 3.13; FastAPI; Pydantic v2; SQLAlchemy 2 (async) with
  Alembic; numpy for AI; the Anthropic SDK in the `[llm]` extra; the MCP Python SDK
  (FastMCP). (Authlib and argon2id left the plan with accounts on 2026-12-24.)
- **Database and data storage:** PostgreSQL 17+ from M3; in-memory adapters in M2 and in unit
  tests; one repository contract suite runs against both (testcontainers).
- **Infrastructure and deployment:** one multi-stage `Dockerfile` (non-root runtime serving the
  API and the built SPA from a single uvicorn worker); `compose.yaml`,
  `compose.override.yaml`, `compose.e2e.yaml`; GitHub Actions; Dependabot. Hosting only if
  fully free (Hugging Face Spaces or Render, with Neon Postgres; GitHub Pages for docs).
- **Third-party services and APIs:** Anthropic Messages API; MCP clients; GitHub Actions,
  Pages, Issues and Dependabot.
- **Quality tooling:** ruff, mypy strict (with the Pydantic plugin), import-linter, deptry,
  pytest with Hypothesis and testcontainers; ESLint (typescript-eslint strict type-checked,
  react-hooks, jsx-a11y, boundaries) and Prettier; Vitest with Testing Library, MSW 2 and
  fast-check; Playwright with axe; pre-commit with local hooks only.
- **Docs:** Sphinx with MyST, sphinx-autoapi, Furo and Mermaid, built with warnings as errors.

**Architectural Principles**:
1. **Pure engine.** The rules live in a package with zero runtime dependencies and immutable
   value objects (PY301). Everything depends on it, never the reverse (Y102, Y108).
2. **Ports and adapters.** Use cases talk only to `Protocol` ports (PY102, Y104); adapters
   implement them, and FastAPI is only the delivery layer (Y102, Y103, Y233). Package
   boundaries plus import-linter enforce the direction (ADR-002).
3. **The server decides what is legal, and sends a move graph.** No rules code exists in
   TypeScript; every legal move order works (ADR-003).
4. **One seat contract.** Browser humans, in-process bots, external bots and MCP-connected
   LLMs act through the same commands and events, and the same role checks run inside the
   use cases against a `Principal`.
5. **Event-sourced matches.** A match is an append-only event log (Y235); dice are recorded
   before they are broadcast, so a restart never re-rolls; snapshots are mementos (Y228); the
   same log feeds replays, reconnection and training data (ADR-004).
6. **Class-oriented and typed.** Frozen dataclass value objects (PY301), `Protocol` ports
   (PY102), one class per use case or service (Y100), mypy strict (PY118), reST docstrings
   (PY400), 88 columns (PY406). React components stay functional; services and domain logic
   are classes (`WsClient`, `GameSession`, `BoardGeometry`, `MoveGraph`).
7. **Test first.** Every ticket goes through `/spec`, `/plan` and `/implement`, test-first
   (Y415), with property-based tests for rules (Y414) and in-memory fakes rather than mocks
   (Z303).
8. **Standards are cited by ID** in specs, plans and pull requests: general Y/Z, Python
   PY/PZ, TypeScript TY/TZ (`.claude/context/coding-standards.md`).

## Major Components

### Component 1: Game Engine (`backgammon_engine`)

**Purpose**: The rules of backgammon as pure, immutable Python. Every other package depends
on it, and it depends on nothing.

**Responsibilities**:
- Value objects: `Side`, `Dice`, `CheckerMove`, `Play`, `Board`, `Cube`, `MatchSettings`,
  `GameState` and `MatchState`, with `NewType` ids (PY105). `Board` uses GNUBG-style 2×26
  counts aligned to each side's pip numbers (25 = bar, 0 = off), so flipping perspective is a
  swap.
- Invariants as code contracts (PY127): counts are never negative; checkers are conserved per
  variant; no point holds checkers of both sides; dice are present only while a play is
  awaited.
- Variants as data: a `Variant(start_layout, checkers_per_side)` registry (Y231); a
  `MoveRules` strategy only when movement itself differs (Y105, Y220).
- Move generation (`movegen/`): a slow, obviously correct reference oracle and a fast
  depth-first generator with make/unmake. Rules: bar entry first; use the maximum number of
  dice; play the higher die when only one can be used; doubles give four moves; bear off by
  the exact die, or by a higher die from the highest occupied point; a hit suspends bearing
  off. Leaves are deduplicated by the GNUBG position key.
- `legal_plays()` for the AI and `play_graph()` for interfaces (ADR-003).
- Match flow (`match/`): phase enum (`TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`,
  `RESIGN_OFFERED`, `GAME_OVER`, `MATCH_OVER`), a transition table held as data, and a
  `MatchDecider` with `decide(state, command)` and `evolve(state, event)` (Y222, Y235,
  ADR-004). Cube with a maximum value, Crawford and post-Crawford games, Jacoby in money
  games, resignations (single, gammon, backgammon) on one's own turn, scoring (cube times 1,
  2 or 3; a dropped double pays the value before the double). Beavers are deferred.
- Codecs: GNUBG Position ID and Match ID for import, export, fixtures and a database column.

**Interfaces**:
- A Python API only; exact names are fixed in the specs of BG-7 to BG-12.
- Domain events: `MatchCreated`, `GameStarted`, `OpeningRolled`, `DiceRolled`, `PlayMade`,
  `TurnPassed`, `CubeOffered`, `CubeTaken`, `CubeDropped`, `ResignOffered`, `ResignAccepted`,
  `ResignRejected`, `GameWon`, `MatchWon`, `MatchForfeited`.
- No clock and no random generator: drawn dice travel in commands (ADR-004).

**Technology**:
- Python 3.13 standard library only; frozen, slotted dataclasses (PY301, PY319).
- Hypothesis properties, about 60 golden positions, a stateful decider test; 100% branch
  coverage.

**Scalability Considerations**:
- Pure CPU work: one graph per roll on the server, millions of calls in search and training.
- A movegen benchmark is recorded in M1 and run nightly. If pure Python is too slow, a
  Rust/PyO3 generator can sit behind the same interface, checked against the oracle.

### Component 2: Wire Protocol and Contracts (`backgammon_protocol`, `contracts/`)

**Purpose**: The single definition of everything that crosses the network, and the generated
artefacts that carry it to TypeScript (ADR-005, ADR-006).

**Responsibilities**:
- Pydantic v2 models discriminated on a `type` field.
  - Client to server: `hello` (`protocol_version`, `last_seq`), `roll`, `submit_play`
    (`play_id`), `offer_double`, `respond_double` (take or drop), `offer_resign` (`level`),
    `respond_resign` (`accept`), `ready`. Every game command carries a `cmd_id` (UUIDv7) and
    the `turn_id` it acts on.
  - Server to client: `snapshot`, `event` (`seq`), `ack` (`cmd_id`, `duplicate`), `error`
    (`cmd_id`, `code`), `presence`, and `decision_required` (`turn_id`, `kind`, optional
    `graph` and `deadline`), sent to the acting seat only.
- REST request and response bodies, including the snapshot and PlayGraph shapes.
- `protocol_version`, bumped on any breaking change; new fields start optional.
- `export-contracts` writes `contracts/openapi.json`, including the WebSocket unions.
- Golden fixtures in `contracts/fixtures/` (positions, move graphs, notation), shared by
  pytest and Vitest.

**Interfaces**:
- JSON over REST and WebSockets.
- Generated TypeScript SDK, Zod validators and TanStack Query options under
  `frontend/src/shared/api/generated/`, never edited by hand.

**Technology**: Pydantic v2; mypy with the Pydantic plugin; `@hey-api/openapi-ts`, pinned.

**Scalability Considerations**: Messages are small; the largest is `decision_required` with a
graph, which still fits one WebSocket frame (ADR-003).

### Component 3: Server Application Core (`backgammon_server.application`)

**Purpose**: The use cases and the per-match concurrency model, free of any framework.

**Responsibilities**:
- One class per use case (Y100): guest sessions, starting matches, turn commands, bots and
  their tokens, queries such as history and replay, and the operator's commands.
- Role and seat checks inside each use case against a `Principal`, a guest or a bot, so the
  browser, bot and MCP paths get identical checks (ADR-010).
- Ports as `Protocol`s: repositories, the event publisher, the dice source, and the clock and
  id sources the use cases need.
- One command is one unit of work: load the snapshot; decide; append the events with the
  expected version (plus snapshot, read models and rating changes); commit; publish.
- One single-writer `MatchSession` actor per active match, fed by an asyncio queue. Commands
  from WebSockets, REST, timers and bot decisions all go through the same queue.
- Sessions are rebuilt lazily on the first `hello` or command; from M3 a sweeper resumes bot
  games at startup.

**Interfaces**: Called by `api/`; depends on the engine and on the `Agent` protocol of
`backgammon_ai` (ADR-012); implemented against by `infrastructure/`.

**Technology**: asyncio, `typing.Protocol`, frozen dataclasses for commands and results.

**Scalability Considerations**: Matches are independent and each is serialised by its own
actor; CPU-heavy bot thinking runs in the process pool, so the event loop never blocks.

### Component 4: Server Infrastructure and Delivery (`backgammon_server.infrastructure`, `backgammon_server.api`)

**Purpose**: The adapters behind the application's ports, and the HTTP and WebSocket delivery
layer.

**Responsibilities**:
- `infrastructure/`:
  - In-memory repositories (M2 and unit tests); PostgreSQL repositories with SQLAlchemy 2
    async and Alembic (M3), checked by the same repository contract suite (Z303).
  - Auth (ADR-010): guest sessions behind an opaque server-side cookie (M2); session ids
    stored hashed, sliding expiry, Origin checks on unsafe cookie requests, rate-limited
    guest creation, and hashed bot tokens that the operator issues from the command line
    (M3). No passwords and no OAuth.
  - The agents pool that runs `PolicyAgent` and `ClaudeAgent` instances.
  - Settings with the `BG_` prefix.
- `api/`:
  - REST routers under `/api/v1`; WebSockets `/ws/matches/{id}` (M2; watch-only connections
    to bot matches in M5) and `/ws/bot` (M3); the bot long-poll pair (M3). The `/ws/lobby`
    socket was dropped with online play on 2026-12-24.
  - Mapping between protocol messages and use-case calls, typed error codes, the session
    cookie check and the WebSocket Origin allowlist, and a health endpoint.
- `main.py`: the composition root, wired by hand (Y103); it also serves the built SPA in the
  container.

**Interfaces**: REST and WebSockets (ADR-005); PostgreSQL; the operator's command line.

**Technology**: FastAPI, uvicorn, Pydantic v2, SQLAlchemy 2 async, Alembic, testcontainers.

**Scalability Considerations**: One instance with in-process fan-out; the long-poll waits up
to 30 s; `LISTEN`/`NOTIFY` is the scale-out path, and the expected-version append already
rejects a second writer.

### Component 5: Built-in AI (`backgammon_ai`)

**Purpose**: Bots from Random to TD-Gammon, usable both as server seats and offline in the
arena, search and training.

**Responsibilities**:
- Two protocols, never mixing sync and async (PZ113): `Policy` is synchronous and CPU-only
  (`choose_play`, `cube_action`, `respond_double`); `Agent` is the asynchronous seat contract
  (`decide(DecisionRequest)` returns a `Decision`).
- `PolicyAgent` runs policies in a spawn-based process pool with a deadline and a heuristic
  fallback.
- Ladder: Random, Heuristic, PubEval (M2); expectiminimax n-ply search over the 21 distinct
  rolls with a top-8 root filter, batched evaluation and a transposition table (M3); TD
  network at 0-ply and n-ply (M4).
- `CubeStrategy`: Janowski for money games, match-equity-table take points for matches (with
  the TD network, M4).
- Arena: an offline CLI (`backgammon-arena`) with seeds and terminal play (M2); matches to n
  points with the cube, and FIBS ratings for the built-in bots from seeded round-robins played
  offline in the arena, kept as a committed report (M4); live, paced bot-against-bot matches
  and the bot leaderboard (M5). Only bots are rated.

**Interfaces**: Python APIs; the `backgammon-arena` console script; agents consumed by the
server's infrastructure.

**Technology**: Python, numpy, `multiprocessing` with the spawn start method.

**Scalability Considerations**: The pool is sized to the machine's cores; deadlines bound
latency; arena throughput follows the movegen benchmark.

### Component 6: Claude Opponent (`backgammon_ai.llm`)

**Purpose**: An `Agent` that asks Claude for each decision, safely and within budget.

**Responsibilities**:
- One Messages API call per decision, with structured output `{play_id, comment}`. Plays are
  numbered in the prompt and `play_id` is range-checked in code; forced `tool_choice` is not
  used.
- Default model `claude-opus-5-5`, changeable in settings; effort maps to difficulty and is
  always set explicitly; the server-side refusal fallback is on; calls time out after 60 s
  with one retry.
- Forced moves skip the call; the system prompt is cached; Claude is asked for a one-line
  comment, never for its reasoning.
- The heuristic bot plays the move on a refusal, a `max_tokens` stop, invalid output or an
  API error.
- Cost guards, all global since there are no accounts (2026-12-24): the bot is hidden when
  no API key is configured, a kill-switch, and the operator's daily budget (product-side in
  M5).

**Interfaces**: Implements `Agent`; reads `BG_ANTHROPIC_API_KEY` and its settings; takes an
injected client, so tests use a fake.

**Technology**: The Anthropic SDK in the optional `[llm]` extra. The `claude-api` skill is
re-loaded when this is implemented, to confirm the exact SDK bindings.

**Scalability Considerations**: I/O-bound and asynchronous; the daily budget and the
kill-switch bound cost; timeouts bound latency.

### Component 7: Training (`backgammon_training`)

**Purpose**: Offline TD(λ) self-play training and gating. Never installed in the server image.

**Responsibilities**:
- Network: 196 inputs (Tesauro's encoding, always from the side on roll), 80 hidden units,
  5 outputs.
- Training: TD(λ = 0.7), learning rate 0.1 decaying to 0.01, greedy self-play, numpy only,
  checked with a finite-difference gradient test.
- Models stored as `weights.npz` plus `manifest.json`. A model is promoted only if its points
  per game against the champion beat it with 95% confidence over 10,000 duplicate-dice games.
  The champion (about 65 KB) is committed.

**Interfaces**: A training and gating CLI; model files read by `backgammon_ai`.

**Technology**: numpy (ADR-013, planned).

**Scalability Considerations**: CPU-bound and offline, on the developer's machine; self-play
can be spread over processes.

### Component 8: Bot SDK (`backgammon_bot`)

**Purpose**: Make writing an external bot a matter of minutes.

**Responsibilities**: `BotClient` (bot WebSocket or long-poll), a `Bot` protocol, a
`BotRunner` that reconnects and manages command ids, and an example bot.

**Interfaces**: The Bot API (ADR-005) with a Bearer bot token, which the operator issues;
there is no bot owner or self-service token (ADR-010).

**Technology**: Python; depends on `backgammon_protocol` and reaches the server only over the
network (ADR-002).

**Scalability Considerations**: One process per bot; the long-poll path tolerates hosts that
sleep.

### Component 9: MCP Server (`backgammon_mcp`)

**Purpose**: Let LLM clients such as Claude Code play through MCP.

**Responsibilities**:
- Tools to find a game (`start_match` against a built-in bot, `list_matches` for the bot's own
  matches, `wait_for_turn`), read it (`get_match_state`, `list_legal_plays`) and act
  (`roll_dice`, `make_play`, `offer_double`, `respond_to_double`, `offer_resignation`,
  `respond_to_resignation`); the `backgammon://rules` resource. Since people are not matched
  online (2026-12-24) there is no lobby: the planned `list_challenges`, `create_challenge` and
  `accept_challenge` are not built, and a match between two outside bots is one that the
  operator sets up from the command line (EPIC-04, BG-60 and BG-62).
- An ordinary bot token (`BG_BOT_TOKEN`), issued by the operator, and no special access.

**Interfaces**: MCP over stdio; the Bot API through `backgammon_bot`.

**Technology**: The MCP Python SDK (FastMCP).

**Scalability Considerations**: One process per LLM client session.

### Component 10: Frontend SPA (`frontend/`)

**Purpose**: The player-facing application.

**Responsibilities**:
- `src/app`: router, providers, shell. `src/domain`: pure TypeScript for board geometry and
  pips, the move graph and its input reducer, notation, theme tokens and presets.
  `src/features/*`: game, history and replay, arena (watch-only), bots (the picker and the
  bot leaderboard), settings (themes and the theme editor) and landing. The sign-in, lobby,
  profile and admin screens were dropped on 2026-12-24, and the operator's bot management is
  the command line, with no page (EPIC-05). `src/shared`: generated API client, `WsClient`,
  UI kit, audio, storage, a11y.
- Board: SVG drawing plus an HTML overlay of 27 buttons for focus, roles and testability;
  `BoardGeometry` in checker diameters; the viewer always at the bottom, with the home side
  mirrored in the geometry; points at least 24 px wide on a 390 px phone.
- Interaction: `MoveGraph` and a `move-input` reducer with the states idle, selected,
  dragging and choosing (Y225, TY106, TY400); click-to-move and Pointer Events drag; forced
  moves play automatically; undo and confirm stay local until confirmed; keyboard play with
  roving focus, shortcuts, typed notation and live-region announcements.
- Feel: stable checker ids, hops of about 220 ms times the speed setting, hit checkers fly to
  the bar, dice tumble; an `AnimationQueue` plays events in order and respects reduced
  motion; Web Audio for sound.
- Themes: CSS-variable tokens for UI, board, points, checkers, dice, cube and background; a
  versioned `ThemeV1` schema with hex colours only; six presets; preferences and the
  player's own themes in the browser's local storage (M3), with no server-side sync.
- A dev-only `/dev/playground` that renders every fixture in every preset.

**Interfaces**: REST through the generated SDK and TanStack Query; WebSockets through
`WsClient`, with frames validated by the generated Zod schemas (TY405) and DTOs mapped to
branded types (TY107).

**Technology**: As listed in the technology stack; tests with Vitest (MSW mocks only the
network edge, TY604), fast-check properties for the move graph, Playwright on Chromium,
Firefox, WebKit and mobile, with axe.

**Scalability Considerations**: A static bundle served by the app container; performance and
accessibility budgets are enforced in M6.

### Component 11: Tooling, CI, Containers and Docs

**Purpose**: Make the right thing the easy thing: one entry point, one required check,
reproducible builds and generated documentation.

**Responsibilities**:
- Makefile targets from M0: `make setup`, `make dev`, `make check`, `make test`,
  `make test-backend`, `make test-frontend`, `make lint`, `make format`, `make typecheck`,
  `make docs`, `make validate-context` (plus `make help`, `make docs-serve` and
  `make clean`). Later: `make e2e` (M1), `make gen-types` and `make docker-up` (M2),
  `make db-migrate` (M3).
- pre-commit with local hooks only, running the locked tools (ADR-001).
- CI: `ci.yml` (path-filtered backend, frontend and context jobs, plus a contract-drift job
  from M2, rolled up into one required `ci-ok` check); `e2e.yml` (browser tests on pull
  requests and nightly; the nightly run adds 100,000-example properties and the movegen
  benchmark), from M1; `docs.yml` (Sphinx to GitHub Pages); `pr-summary.yml`; Dependabot.
- Containers (M2): the multi-stage `Dockerfile`; `compose.yaml` (the app with health checks;
  PostgreSQL and a one-shot migration job join in M3); `compose.override.yaml` (reload, and
  Vite on port 3000 proxying `/api` and `/ws`); `compose.e2e.yaml`. No mail service: no
  email is sent since accounts were dropped.
- Docs: Sphinx with warnings as errors; the architecture overview, the ADRs and the
  getting-started chapter are mirrored from `.knowledge/` at build time.
- README: badges, demo video, theme strip, demo link or one-command start, feature tour,
  Mermaid architecture diagram, layout, tech choices linked to ADRs, engineering practices,
  credits.

**Interfaces**: GitHub Actions, Docker, GitHub Pages.

**Technology**: GNU Make (3.81-compatible), pre-commit, GitHub Actions, Docker, Sphinx.

**Scalability Considerations**: Path-filtered jobs keep pull-request checks fast; heavy runs
are nightly.

## Data Architecture

**Data Models**:
- **Identity** (ADR-010): `users` (kind: guest or bot; roles) with `sessions` for guests,
  whose ids are stored hashed; outside bots are `users` rows owned by nobody, with hashed
  `bot_tokens` that the operator issues (a `bots` table only if bot-specific fields need
  one). Guests and bots are users, so seats and history work the same way for both. The
  `identities` table and the registered kind were dropped with accounts on 2026-12-24.
- **Play:** `matches` (settings, players, score, version, snapshot) with `games` and the
  append-only `match_events`, unique on `(match_id, seq)` and on `(match_id, cmd_id)`.
- **Ratings:** `ratings` and `rating_changes` (FIBS, for bots only, from round-robins
  between bots; people and money games are never rated).
- **Preferences:** none on the server. The `ThemeV1` JSON and the settings live in the
  browser's local storage (re-scoped on 2026-12-24).
- **LLM usage:** `llm_usage`, per day, for the operator's daily budget and the spend.
- **Ownership:** the engine owns the shape of commands, events and states; the server owns
  persistence; read models are updated in the same transaction as the events (ADR-004).
- **Schema principles:** events are immutable facts, so a shape change needs versioning and
  upcasting; snapshots are caches that must equal the fold of the log; GNUBG Position and
  Match IDs are stored alongside for debugging and import.

**Data Flow**:

```mermaid
sequenceDiagram
    participant C as Client (browser, bot or MCP)
    participant A as api (WebSocket or REST)
    participant S as MatchSession (one per match)
    participant U as Use case
    participant R as Repositories
    participant P as Publisher
    C->>A: submit_play with cmd_id, turn_id and play_id
    A->>S: enqueue the command
    S->>U: run one unit of work
    U->>R: load the snapshot and newer events
    U->>U: decide(state, command) returns events
    U->>R: append events with the expected version, then commit
    U->>P: publish after the commit
    P-->>C: ack, then event with its seq
    P-->>C: decision_required with the graph, to the acting seat only
```

- Dice are drawn by the injected dice source in the application layer, travel in the command,
  and are committed as events before anyone sees them (ADR-004).
- Reconnecting clients send `hello` with their `last_seq`: up to 200 missed events are
  replayed, otherwise a snapshot is sent; then the pending decision is re-sent (ADR-005).
- Bot decisions computed in the process pool come back as commands through the same actor
  queue.
- Training reads exported game records and writes model files; it never touches the live
  database.

**Data Storage**:
- PostgreSQL 17+ only, from M3. Before that, and in unit tests, in-memory adapters honour the
  same repository contract suite.
- No Redis and no cache server; snapshots are the only cache.
- Model files and golden fixtures are versioned in the repository.
- Retention of guest data is open (PRD OQ-06), and settled in BG-52: guests with matches are
  kept, guests without matches are cleaned up after their session expires. There are no
  accounts to delete.

**Data Security**:
- No passwords exist. Bot tokens are stored as hashes and shown once; browser sessions are
  opaque and server-side, and from M3 their ids are stored hashed (ADR-010).
- Secrets live in the environment (`BG_` prefix) and a git-ignored `.env`; a pre-commit hook
  detects private keys.
- No personal data is collected: guests have generated names, and nobody gives an email.
  Prompts sent to Claude contain game state only.
- Transport security comes from the host's TLS when deployed; encryption at rest depends on
  the database provider (decided with ADR-016).

## Integration Points

### Internal Integrations

**Frontend ↔ Server (REST)**:
- Generated SDK and TanStack Query options over `/api/v1`, authenticated by the session
  cookie.
- Data exchanged: guest sessions, matches, snapshots, a guest's history and replays (M3) and
  the rest of the REST surface; preferences stay in the browser.
- Error handling: typed error responses validated with the generated Zod schemas.

**Frontend ↔ Server (match WebSocket)**:
- `WsClient` on `/ws/matches/{id}`, with the cookie and an Origin allowlist.
- Data exchanged: the ADR-005 message unions.
- Error handling: `error` codes such as `STALE_TURN`; automatic reconnect with `hello` and
  `last_seq`; duplicate commands acknowledged again.

**Server application ↔ Engine**:
- In-process calls: `MatchDecider.decide` and `evolve`, `play_graph`, `legal_plays`, codecs.
- Error handling: domain exceptions from a per-package hierarchy (PY501, PY507), mapped to
  error codes by `api/`.

**Server ↔ Built-in AI (agents pool)**:
- The `Agent` protocol; `PolicyAgent` sends work to the spawn-based pool.
- Data exchanged: `DecisionRequest` and `Decision`.
- Error handling: deadline exceeded or worker failure gives the heuristic fallback; the
  decision returns through the actor queue.

**Server ↔ PostgreSQL** (M3):
- Repositories over SQLAlchemy async; one transaction per command.
- Error handling: an expected-version conflict or a duplicate `cmd_id` is caught and
  answered (retry or duplicate `ack`), never surfaced as a crash.

**Protocol ↔ Frontend (code generation)**:
- `export-contracts` writes `contracts/openapi.json`; `@hey-api/openapi-ts` generates the
  client; CI fails on drift (ADR-006).

**Training ↔ AI**:
- Model files (`weights.npz`, `manifest.json`) are read by `backgammon_ai`; gating reuses the
  arena's duplicate-dice runner.

**Bot SDK and MCP server ↔ Server**:
- Only over the network, through the Bot API (ADR-002, ADR-005).

**Docs ↔ Knowledge base**:
- `docs/conf.py` mirrors `.knowledge/artifacts/architecture/` and
  `.knowledge/00-getting-started/` at build time.

### External Integrations

**Anthropic Messages API**:
- Purpose: the Claude opponent's decisions and one-line comments.
- API or protocol: HTTPS through the Anthropic SDK (`[llm]` extra).
- Authentication: `BG_ANTHROPIC_API_KEY`, server-side only.
- Error handling and fallbacks: 60 s timeout, one retry, then the heuristic bot plays.
- Rate limits and quotas: global guards only, since there are no accounts: a kill-switch and
  the operator's daily budget; the amount is an open question (PRD OQ-03).

**GitHub and Google OAuth**: removed on 2026-12-24, with accounts.

**MCP clients** (M4):
- Purpose: let Claude Code, Claude Desktop and other MCP clients take a seat.
- API or protocol: MCP over stdio to `backgammon_mcp`, which uses the Bot API.
- Authentication: an ordinary bot token, issued by the operator.
- Error handling: tool errors explain why an action was refused.

**GitHub platform**:
- Purpose: CI (Actions), docs hosting (Pages), the tracker (Issues), dependency updates
  (Dependabot).
- Authentication: repository settings; enabling Pages, Issues and Dependabot needs the
  owner's OK.

**Hosting providers** (M6, only if fully free):
- Purpose: a public demo.
- Candidates: Hugging Face Spaces (Docker, no card, sleeps when idle) or Render Free (sleeps
  after about 15 minutes), with Neon Free Postgres; GitHub Pages for the docs.
- Error handling: matches are rebuilt on reconnect after the host wakes.

**Email**: removed on 2026-12-24. Without accounts no email is sent, so neither a provider
nor Mailpit is needed (PRD OQ-07 is closed).

## Technical Decisions

### Decision 1: Toolchain and Workspace

**Context**: The ML template mixed Poetry and uv, three line lengths and two Python versions.
The platform needs several Python packages and a TypeScript app, all run the same way by
people, agents, hooks and CI.

**Options Considered**:
1. Option A: keep Poetry with one package. Familiar, but no native workspaces, and it keeps
   the contradiction with `AGENTS.md` and CI.
2. Option B: a uv workspace of small packages, npm for the frontend, one Makefile. One
   lockfile, dependency groups, uv installs Python itself; packages make boundaries physical.
3. Option C: one repository per package. Strong isolation, but heavy for a solo developer
   and it breaks atomic changes to the shared contract.

**Decision**: Option B, with Python 3.13, ruff at 88 columns, mypy strict, import-linter,
deptry, local pre-commit hooks, Node 24 LTS with npm, and a GNU Make 3.81-compatible
Makefile.

**Consequences**: `make setup` installs everything; the server image carries only the
server's dependency closure; more `pyproject.toml` files to maintain.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-001-toolchain-and-workspace.md`

### Decision 2: Layering and Package Boundaries

**Context**: The rules must be reusable by the server, the AI, training and the SDK; the web
framework must not leak into the domain; the boundaries must survive a solo build.

**Options Considered**:
1. Option A: a layered monolith with FastAPI types throughout. Simple, but every test needs
   the web stack.
2. Option B: one package guarded by import-linter alone. Better, but every module can still
   import every installed library, and the server image would carry the training code.
3. Option C: workspace packages, ports and adapters inside the server, enforced by deptry,
   import-linter and eslint-plugin-boundaries.

**Decision**: Option C.

**Consequences**: Use cases run on in-memory fakes; adapters can be swapped; more mapping
code at the edges; the hand-wired composition root grows with the use cases.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-002-layering-and-package-boundaries.md`

### Decision 3: Server-Authoritative Legal-Move Graph

**Context**: The UI needs click, drag, undo and every legal move order, without any rules code
in TypeScript.

**Options Considered**:
1. Option A: duplicate the rules in TypeScript. Two implementations to keep in sync.
2. Option B: send a flat list of legal plays and prefix-match in the client. Cannot merge
   move orders and makes undo awkward.
3. Option C: send a pruned graph (nodes are partial positions with dice left, edges are
   single checker moves, leaves are legal plays) and submit the leaf id.

**Decision**: Option C.

**Consequences**: One rules implementation; a larger `decision_required` message; a graph is
built on every roll, so move generation must be fast (benchmark from M1); bots and MCP
clients use the same leaf ids as a numbered list.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-003-legal-move-graph.md`

### Decision 4: Event-Sourced Match Decider

**Context**: Dice must never be re-rolled after a restart; replays, reconnection and training
data all need the match history.

**Options Considered**:
1. Option A: one row of current state, updated in place. Loses history and needs a separate
   mechanism to protect the dice.
2. Option B: a dedicated event store service. Another service to run, against the
   single-instance, free-hosting goal.
3. Option C: a pure decider in the engine and an append-only PostgreSQL log with snapshots.

**Decision**: Option C.

**Consequences**: Restarts never re-roll; tests are deterministic with seeded dice; event
shapes need versioning; snapshots must equal the fold of the log.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-004-event-sourced-match-decider.md`

### Decision 5: Real-Time Protocol

**Context**: Browsers need live play and reconnection; bots and MCP clients need a simple pull
model; free hosts may sleep.

**Options Considered**:
1. Option A: REST polling only. Simple, but laggy and wasteful.
2. Option B: WebSockets everywhere with a broker such as Redis for fan-out. Extra
   infrastructure for a single instance.
3. Option C: WebSockets for browsers and bots, a REST long-poll pair for bots and MCP,
   in-process fan-out, and one single-writer actor per match.

**Decision**: Option C, with `seq`, `cmd_id` and `turn_id` guarding ordering, idempotency and
staleness.

**Consequences**: Reconnection by sequence number; duplicate commands are harmless; one
instance, with `LISTEN`/`NOTIFY` as the upgrade path.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-005-real-time-protocol.md`

### Decision 6: Contract Code Generation

**Context**: TypeScript must match the server's REST and WebSocket shapes exactly, and the
client must validate what it receives.

**Options Considered**:
1. Option A: hand-written TypeScript types. They drift.
2. Option B: generate types only. No runtime validation at the boundary.
3. Option C: `export-contracts` writes `contracts/openapi.json` (WebSocket unions included);
   `@hey-api/openapi-ts`, pinned, generates a typed SDK, Zod validators and TanStack Query
   options; the output is committed and CI fails on drift.

**Decision**: Option C. `backgammon_protocol` is the single source of the wire contract.

**Consequences**: Generated code is never edited by hand; `make gen-types` arrives in M2,
with the CI drift job.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-006-contract-codegen.md`

### Decision 7: SVG Board with an HTML Overlay

**Context**: The board must be crisp at any size, themeable, accessible and testable.

**Options Considered**:
1. Option A: Canvas. Fast, but no DOM semantics, so accessibility and testing suffer.
2. Option B: interactive SVG only. Focus and roles inside SVG behave unevenly across
   browsers.
3. Option C: SVG for drawing plus an HTML overlay of 27 buttons for input.

**Decision**: Option C.

**Consequences**: Focus, roles and test queries come from HTML; one `BoardGeometry` drives
both layers.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-007-svg-board-html-overlay.md`

### Decision 8: Theme System

**Context**: Six presets, a user theme editor, persistence and accessibility checks.

**Options Considered**:
1. Option A: hard-coded CSS per theme. Cannot support user themes.
2. Option B: free-form user CSS. Unsafe and impossible to validate.
3. Option C: CSS-variable tokens driven by a versioned `ThemeV1` schema that accepts hex
   colours only.

**Decision**: Option C, with Tailwind v4 reading the variables.

**Consequences**: Themes are data that can be validated, exported and shared; adding a token
needs a schema version. Since 2026-12-24 the chosen theme and the player's own themes are
stored in the browser only.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-008-theme-system.md`

### Decision 9: Persistence and Repository Contract Tests

**Context**: The event log, read models, guests, bots and their tokens need a database, and
the in-memory fakes must stay honest.

**Options Considered**:
1. Option A: SQLite. Easy locally, but weak for concurrent async writers and unlike the
   deployment target.
2. Option B: PostgreSQL only, with in-memory fakes and one repository contract suite run
   against both (testcontainers).
3. Option C: a document store. A poor fit for unique constraints on the log.

**Decision**: Option B.

**Consequences**: The same tests prove the fakes and the real adapters; Docker is needed for
the PostgreSQL run of the suite.

**ADR Reference**: ADR-009, persistence and contract tests (planned, M3).

### Decision 10: Guest-Only Identity (re-decided 2026-12-24; was Authentication and Sessions)

**Context**: People and bots need identities; WebSockets must resist cross-site hijacking.
On 2026-12-24 the owner dropped online play between people and user accounts, so people no
longer need anything beyond the guest session BG-23 built, while outside bots still need a
credential and nobody can own them.

**Options Considered**:
1. Option A: JWTs kept in browser storage. Exposed to XSS and hard to revoke.
2. Option B: accounts, the choice approved on 2026-12-23: an opaque server-side session
   cookie (HttpOnly, Secure, SameSite=Lax), argon2id passwords, OAuth with PKCE through
   Authlib, hashed bot Bearer tokens owned by accounts, and an Origin allowlist on
   WebSockets.
3. Option C: a hosted identity service. A paid or external dependency.
4. Option D: guest-only identity: the same opaque cookie for every person, hardened (session
   ids stored hashed, sliding expiry, Origin checks on unsafe cookie requests, rate-limited
   guest creation); hashed Bearer tokens for bots, issued by the operator from the command
   line; no accounts, passwords, OAuth or email.

**Decision**: Option D, from 2026-12-24.

**Consequences**: No personal data or password to protect, and no OAuth app or email
provider to register; revocation is immediate and the server stores sessions. A guest's
history lives in one browser, with no recovery; nothing can be limited per person, so the
Claude guards become global (Decision 14); every bot token goes through the operator.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-010-guest-only-identity.md`

### Decision 11: FIBS Rating for Bots

**Context**: Ratings must reflect backgammon match lengths. Since 2026-12-24 only bots are
rated: people no longer play each other, so player ratings were dropped.

**Options Considered**:
1. Option A: Elo. Ignores match length.
2. Option B: Glicko-2. More machinery, still not match-length aware.
3. Option C: the FIBS formula, which accounts for match length.

**Decision**: Option C, for bots only: seeded round-robins between the built-in bots, played
offline in the arena, update their ratings (M4), and the bot leaderboard shows them (M5).
People, money games and outside bots are never rated.

**Consequences**: Bot ratings are comparable with the wider backgammon world's convention;
the leaderboard pairs them with points per game against PubEval.

**ADR Reference**: ADR-011, FIBS rating for bots (planned, M4).

### Decision 12: Policy/Agent Split and the Process Pool

**Context**: CPU-bound bots must never block the event loop, and the same AI code must run
offline in the arena, search and training.

**Options Considered**:
1. Option A: one async interface for everything. Mixes sync and async (PZ113) and slows
   offline loops.
2. Option B: threads. Pure Python CPU work is bound by the GIL.
3. Option C: a synchronous `Policy` and an asynchronous `Agent`, with `PolicyAgent` running
   policies in a spawn-based process pool with a deadline and a heuristic fallback.

**Decision**: Option C.

**Consequences**: The loop stays responsive; policies must be picklable; spawning costs
start-up time once per worker.

**ADR Reference**: `.knowledge/artifacts/architecture/ADR-012-policy-agent-split-and-process-pool.md`

### Decision 13: numpy TD Training

**Context**: A TD-Gammon-sized network (196-80-5) must train by self-play.

**Options Considered**:
1. Option A: PyTorch or JAX. Heavy dependencies for a tiny network.
2. Option B: numpy only, with a finite-difference gradient test.

**Decision**: Option B.

**Consequences**: Light dependencies and a transparent implementation; the gradient code is
written and tested by hand.

**ADR Reference**: ADR-013, numpy TD training (planned, M4).

### Decision 14: Claude Opponent and Cost Controls

**Context**: An LLM opponent must only make legal plays, cannot stall a match, and must not
run up an unbounded bill.

**Options Considered**:
1. Option A: tool use with a forced `tool_choice`. Not used, by decision.
2. Option B: structured output `{play_id, comment}` over numbered plays, range-checked in
   code.
3. Option C: free-text moves parsed from notation. Fragile and easy to get wrong.

**Decision**: Option B, with the settings, fallbacks and cost guards listed in Component 6.
Since 2026-12-24 the cost guards are global, as there are no accounts to carry a quota: an
API key must be configured, the kill-switch must be off, and the operator's daily budget
must not be spent.

**Consequences**: Every failure path ends in a legal heuristic move; cost is bounded by the
daily budget and the kill-switch, though one visitor can spend a day's budget; the SDK
bindings are re-checked at implementation time.

**ADR Reference**: ADR-014, Claude opponent and cost controls (planned, M2, BG-34).

### Decision 15: Documentation Stack

**Context**: The docs must render the reStructuredText docstrings, the ADRs and Mermaid
diagrams, and fail on warnings.

**Options Considered**:
1. Option A: MkDocs. Pleasant, but weaker at rendering reST docstrings.
2. Option B: Sphinx with MyST, sphinx-autoapi, Furo and Mermaid.

**Decision**: Option B; the toolchain is already set in ADR-001 and the published site is
recorded when it goes live.

**Consequences**: One source for knowledge pages and docs; strict builds catch broken pages.

**ADR Reference**: ADR-015, docs stack (planned, M6).

### Decision 16: Deployment

**Context**: The plan allows deployment only on a fully free host.

**Options Considered**:
1. Option A: a fully free host (Hugging Face Spaces or Render, with Neon Postgres; GitHub
   Pages for docs).
2. Option B: a paid host. Out of scope.
3. Option C: local only, with `docker compose up` and a README demo video.

**Decision**: Deferred to M6: Option A if every part is genuinely free when checked,
otherwise Option C.

**Consequences**: The architecture tolerates sleeping hosts (lazy rebuild, startup sweeper).

**ADR Reference**: ADR-016, deployment (planned, M6).

## Non-Functional Requirements

**Performance**:
- Bot thinking never blocks the event loop: policies run in the process pool with a deadline
  and a heuristic fallback.
- Claude calls time out after 60 s with one retry; forced moves skip the call.
- Reconnection replays at most 200 events, otherwise sends one snapshot.
- Checker hops take about 220 ms times the speed setting.
- A movegen benchmark is recorded in M1 and run nightly; the server's numeric latency,
  throughput, catch-up, deadline and memory targets were set from a benchmark in M6 (PRD
  OQ-04, closed by BG-75: `.knowledge/05-operations/07-performance.md`).
- Lighthouse at least 90, accessibility at least 95, from M6.

**Scalability**:
- Portfolio scale: one instance, one uvicorn worker, one actor per active match.
- Horizontal scaling is out of scope; PostgreSQL `LISTEN`/`NOTIFY` is the upgrade path.
- Hosts that sleep are tolerated: sessions are rebuilt lazily, a sweeper resumes bot games.

**Reliability**:
- The event log is the source of truth; dice are committed before they are broadcast.
- Commands are idempotent by `cmd_id`; stale commands are refused; appends check the
  expected version.
- A restart mid-match resumes without re-rolling (M3).
- Bots fall back instead of stalling; the Claude opponent falls back to the heuristic bot.
- Backups depend on the hosting decision (ADR-016).

**Security** (ADR-010):
- Opaque guest session cookies (HttpOnly, Secure, SameSite=Lax), whose ids are stored hashed
  from M3; rate-limited guest creation; hashed bot tokens that the operator issues. No
  passwords and no OAuth.
- WebSocket Origin allowlist against cross-site WebSocket hijacking, applied from M3 to
  unsafe cookie-authenticated REST requests too.
- Roles and seats checked inside use cases against a `Principal`, a guest or a bot; operator
  actions are not reachable through the API.
- Validation at every boundary: Pydantic on the server, generated Zod schemas on the client
  (TY405).
- Secrets only in the environment; a private-key detection hook in pre-commit; Dependabot;
  `SECURITY.md`.
- LLM safety: global guards (an API key, the kill-switch and the operator's daily budget),
  range-checked `play_id`, prompts without personal data.

**Observability**:
- Health checks used by Docker Compose from M2.
- Structured server logs (proposed: correlated by match id and command id).
- Arena reports, the TD gating report and `llm_usage` records.
- The full observability scope is set in M6 (EPIC-06, BG-73 and BG-74, ADR-018): JSON logs
  correlated by request, match and command; Prometheus-format metrics, off by default; an
  optional Compose profile with one dashboard and alert rules. No tracing and no hosted
  service.

**Maintainability**:
- Code organisation: packages and layers per ADR-002, enforced in `make lint`.
- Testing strategy: test-first (Y415); properties for invariants (Y414); in-memory fakes
  (Z303); 100% branch coverage for the engine; backend at least 90%; frontend domain at
  least 95%, shared at least 90%, features at least 80%; Playwright end-to-end tests with axe.
- Documentation: reST docstrings (PY400, PY401); an ADR per decision; `.knowledge` chapters
  updated with each ticket; the docs site built with warnings as errors.

## Implementation Phases

### Phase 1: M0 Foundations

**Goals**: A clean monorepo where `make setup check docs validate-context` passes on a fresh
clone and CI is green.

**Components**:
- Component 11 (tooling, CI, docs skeleton, README skeleton).
- Skeletons of Component 1 (`backend/engine` with a smoke test) and Component 10 (Vite app
  with a smoke test).
- Process documents: this blueprint, the PRD, ADR-001 to ADR-006, the architecture overview,
  the getting-started chapter and the M0 to M2 tickets.

**Duration Estimate**: Not time-boxed (solo build); relative effort Medium.

**Dependencies**: The approved build plan.

**Deliverables**:
- The ML template removed; agent configuration reset (`CLAUDE.md`, `.claude/rules/`,
  `AGENTS.md`); hygiene files; the uv workspace and frontend skeleton; the Makefile;
  `ci.yml`, `docs.yml` and Dependabot.
- Validated by `make setup check docs validate-context` on a fresh clone and a green `ci-ok`.
- Tickets: BG-1 to BG-6.

### Phase 2: M1 Engine and Board

**Goals**: The complete rules engine, and the board with its six presets rendered from
fixtures.

**Components**: Component 1 complete; the board, geometry and themes of Component 10; the
nightly and browser-test parts of Component 11.

**Duration Estimate**: Not time-boxed; relative effort High.

**Dependencies**: Phase 1.

**Deliverables**:
- Value objects and invariants, the reference oracle and golden positions, the fast
  generator with differential and property tests and a benchmark, the PlayGraph, the codecs,
  and the decider (phases, cube, Crawford and Jacoby, resignations, scoring) with stateful
  tests.
- `BoardGeometry`, the SVG board and overlay, the six presets, the `/dev/playground` with
  visual baselines; React rules in the TypeScript standards pack; ADR-007 and ADR-008.
- `make e2e` arrives (Playwright for the playground baselines and axe scans), with
  `e2e.yml`.
- Validated by: engine at 100% branch coverage; properties at 2,000 examples in CI and
  100,000 nightly; goldens and benchmark in place; every fixture renders in all 6 presets;
  axe is clean.
- Tickets: BG-7 to BG-18.

### Phase 3: M2 Playable Slice

**Goals**: A game people can play in the browser, and the first real bots.

**Components**: Components 2, 3 and 4 (in-memory adapters); the game parts of Component 10;
Component 5 (Random, Heuristic, PubEval, process-pool agents, arena CLI); Component 6 (the
agent, tested through the arena and a fake client); Compose in Component 11.

**Duration Estimate**: Not time-boxed; relative effort High.

**Dependencies**: Phase 2 (PlayGraph and decider).

**Deliverables**:
- Platform lane: the protocol, the server with in-memory repositories, REST and WebSocket,
  guests, the move-graph UI, animation and sound, Docker and Compose; play against Random
  and hot-seat.
- Built-in AI lane: Heuristic, PubEval, process-pool agents, arena CLI.
- External AI lane: the Claude agent, tested through the arena and a fake client.
- `make gen-types` and `make docker-up` arrive; ADR-012 and ADR-014 are written.
- Validated by: a 5-point match against Random in the browser; reconnect and
  duplicate-command e2e tests pass; Heuristic wins at least 90% against Random.
- Tickets: BG-19 to BG-34.

### Phase 4: M3 Persistence and AI Connections

Re-planned on 2026-12-24; it was "M3 Accounts and Persistence".

**Goals**: Durable matches, the history and replays of a guest's own matches, and outside
AIs that can connect.

**Components**: PostgreSQL adapters, hardened guest sessions and the operator's bot tokens
in Component 4; history, replay, the preset picker and the theme editor (stored in the
browser) in Component 10; n-ply search in Component 5; Component 8 and the Bot API.

**Duration Estimate**: Not time-boxed; relative effort High.

**Dependencies**: Phase 3.

**Deliverables**:
- PostgreSQL and Alembic (`make db-migrate` and `make db-up` arrive); durable matches with
  the startup sweeper; hardened guest sessions; the history and replay of a guest's own
  matches; the preset picker and the theme editor, stored in the browser.
- Expectiminimax n-ply search, then fast search.
- Bot users with hashed tokens that the operator issues from the command line; the Bot API;
  the Python SDK.
- ADR-009 (persistence and contract tests) and ADR-010 (guest-only identity, accepted on
  2026-12-24).
- Tickets: EPIC-03, BG-35 to BG-52; BG-38 to BG-41 (accounts) were dropped on 2026-12-24.

**Done When**:
- a restart mid-match resumes without re-rolling, over PostgreSQL;
- the replay of a guest's finished match ends on the stored final snapshot;
- the search at 1-ply beats its own 0-ply play with 95% confidence in a duplicate-dice
  arena run;
- the example SDK bot finishes a whole match against a built-in bot with a token the
  operator issued, over the bot socket and over long-poll.

### Phase 5: M4 TD-Gammon and the MCP Server

Re-planned on 2026-12-24; it was "M4 Online Play".

**Goals**: The built-in AI learns, LLM clients play through MCP, and bots get ratings.

**Components**: Component 7; the TD network and `CubeStrategy` in Component 5; Component 9;
bot ratings across Components 3 to 5.

**Duration Estimate**: Not time-boxed; relative effort High.

**Dependencies**: Phase 4 (the evaluator contract and the fast search; the Bot API and the
SDK).

**Deliverables**:
- TD(λ) self-play training and gating, with the champion committed; the network as an
  evaluator at 0-ply and through the n-ply search; `CubeStrategy` (Janowski for money games,
  match-equity take points for matches).
- The MCP server (stdio), with its tools and the `backgammon://rules` resource, on an
  ordinary bot token issued by the operator.
- FIBS ratings for the built-in bots, from seeded round-robins between them, played offline
  in the arena (decided in EPIC-04: reproducible, and no live runner or table is needed) and
  kept with their history in a committed report.
- The network's probabilities available to the server, for the replay's win-probability
  chart; the chart itself is M5's (PRD OQ-08).
- ADR-011 (FIBS rating for bots) and ADR-013 (numpy TD training).
- Tickets: EPIC-04, BG-53 to BG-62.

**Done When**:
- the TD network beats PubEval with 95% confidence over 10,000 duplicate-dice games, and the
  gating report is recorded;
- Claude Code, with `backgammon-mcp` registered and an operator-issued token, finishes a
  full match against a built-in bot;
- a round-robin between the built-in bots updates each bot's FIBS rating and records the
  changes, and the same seed gives the same ratings.

### Phase 6: M5 AI in the Product

**Goals**: Every AI is one click away for players, people watch the AIs play each other,
and the operator manages bots without accounts.

**Components**: Components 5 and 6 surfaced in Component 10; watch-only connections in
Component 4; arena and leaderboard services.

**Duration Estimate**: Not time-boxed; relative effort Medium.

**Dependencies**: Phases 3 to 5.

**Deliverables**:
- A bot picker with the difficulty ladder, Claude included behind its global guards (an API
  key, the kill-switch and the operator's daily budget).
- The commentary panel in the game room.
- The live AI arena: paced bot-against-bot matches that anyone can watch through watch-only
  connections, which never receive a decision and cannot send a command.
- The bot leaderboard: FIBS ratings, and points per game against PubEval with confidence
  intervals.
- The replay's win-probability chart, from the network's probabilities (PRD OQ-08).
- Bot management for the operator, with ready-to-copy SDK and MCP snippets: BG-49's command
  line, extended. There is no operator page (decided in EPIC-05): a page would let an HTTP
  request register a bot or issue a token, which ADR-010 and BG-49 make impossible.
- Tickets: EPIC-05, BG-63 to BG-72.

**Done When**:
- an end-to-end test picks the heuristic bot in the picker and plays a match to its end;
- with an API key set, a match against Claude shows its comments and records its usage;
  turning the kill-switch on, or spending the day's budget, hides Claude, and running games
  fall back to the heuristic bot;
- an arena match can be watched live from another browser, and the watcher can neither act
  nor open a match with a person in it;
- the bot leaderboard shows each bot's rating and its points per game against PubEval with
  confidence intervals;
- the operator issues and revokes a bot token from the command line, and a revoked token
  is refused at once;
- the replay shows the win-probability chart.

### Phase 7: M6 Ship

**Goals**: Production polish and, if possible, a public demo.

**Components**: All; Component 11 above all.

**Duration Estimate**: Not time-boxed; relative effort Medium.

**Dependencies**: Phases 1 to 6.

**Deliverables**:
- Observability (JSON logs and metrics, with an optional dashboard and alert rules),
  performance and accessibility budgets, the landing page with its hero board, the live docs
  site, the README hero, deployment if a fully free host exists; ADR-015, ADR-016 and
  ADR-018 (observability).
- The admin pages and clocks were removed on 2026-12-24: there are no users or roles to
  administer, and clocks served timed matches between people online.
- Tickets: EPIC-06, BG-73 to BG-81.

**Done When**:
- Lighthouse scores at least 90, with accessibility at least 95, on the main pages, and a
  whole turn can be played by keyboard alone;
- the observability agreed for M6 is in place;
- the docs site is live on GitHub Pages, and the README carries its demo video;
- a demo URL is live, or ADR-016 records the local-only decision.

**Outcome (2026-12-28):** Lighthouse and the size budget are in place (BG-77); logs and metrics, the dashboard and the alert rules load (BG-73, BG-74); the docs site is built locally and not published, the owner's decision being recorded in ADR-015, and the README carries its animated demo (BG-78, BG-79); ADR-016 records the local-only decision (accepted 2026-12-28), so no demo URL exists; the final acceptance is BG-81.

## Risks and Mitigations

### Risk 1: Move-Generation Edge Cases

**Impact**: High
**Probability**: Medium
**Mitigation Strategy**: A reference oracle, differential property tests between the fast
generator and the oracle, about 60 golden positions, and an optional cross-check against GNU
Backgammon.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: No edge case has surfaced since M1. The reference oracle, the differential property tests, the stateful match tests and about 60 golden positions hold, the engine has 100% branch coverage, and the properties ran at the nightly profile of 100,000 examples in the final acceptance (see its report). The optional GNU Backgammon cross-check was not run.

### Risk 2: Pure-Python Speed for Search and Training

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: Benchmarks from M1, run nightly. If needed, a Rust/PyO3 generator
sits behind the same interface and is checked against the oracle.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: It did not bite. The fast generator is 12 times the reference (about 30,000 positions a second, BG-9's baseline held), the TD network's search batches positions (a 1-ply decision takes about 10 ms, a 2-ply one with a top-4 filter about 450 ms), and a 300,000-game training run takes 1.5 to 3 hours. No Rust generator was needed.

### Risk 3: TD Training Does Not Converge

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: Start from the known recipe; unit-test the perspective flip and the
training targets; plot a learning curve against PubEval. The n-ply heuristic bot ships either
way.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: The network converged. The champion beats PubEval by +0.387 points a game (95% interval +0.361 to +0.412, 10,000 duplicate-dice games), reproduced exactly in the final acceptance, and four more variants beat it by +0.39 to +0.46 (BG-87, BG-88).

### Risk 4: Real-Time Race Conditions

**Impact**: High
**Probability**: Medium
**Mitigation Strategy**: The single-writer actor; the `seq`, `cmd_id` and `turn_id` guards;
stateful tests that inject disconnects; reconnect and duplicate-command e2e tests.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: No race corrupted a match. The single-writer actor, the `seq`, `cmd_id` and `turn_id` guards and the stateful tests held; the reconnect, duplicate-command and restart checks pass, a server restart in the middle of a decision gives the same dice and legal plays, and the final acceptance found no re-roll.

### Risk 5: LLM Cost, Abuse and Latency

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: The operator's daily budget, the kill-switch, tight timeouts and the
fallback chain. Since 2026-12-24 there is no per-user quota, as there are no accounts: one
visitor can spend a day's budget, which stays bounded.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: Bounded as designed. The daily budget, the kill switch and the shared money cap hid Claude and ChatGPT when asked and recorded every call; the whole LLM tournament cost 84.56 US dollars, inside the owner's limit, and no automated test makes a paid call. One visitor could still spend a day's budget, which stays bounded.

### Risk 6: Scope for a Solo Build

**Impact**: High
**Probability**: High
**Mitigation Strategy**: Each milestone ships on its own; M2 is already a playable game; the
AI lanes can pause without blocking the platform.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: Delivered: every milestone shipped on its own, after the scope change of 2026-12-24 removed online play and accounts; the work after M6 (Docker-free development, the TD variants, ChatGPT, strategy notes, clips) was added without delaying the close.

### Risk 7: Contract Drift Between Server and Clients

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: Generated client code, a drift check in CI, golden fixtures shared by
pytest and Vitest, `protocol_version` bumps for breaking changes.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: No drift reached a release: `make check-types` is part of `make check` and was clean on a fresh clone, and the golden fixtures are read by pytest and Vitest.

### Risk 8: Security of Guest Sessions, Sockets and Tokens

**Impact**: High
**Probability**: Low
**Mitigation Strategy**: Cookie flags and session ids stored hashed; the Origin allowlist on
the sockets and on unsafe cookie requests; rate-limited guest creation; hashed bot tokens
issued by the operator; role checks in use cases; secret detection in pre-commit;
Dependabot (ADR-010). There are no accounts or passwords to take over.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: Nothing exploited. The final audit found no vulnerable npm package, one Python finding without a fix (Pillow 13.0.0, a development-only dependency) and no secret in the history. The server sets no security headers, which a public deployment would need and a local one does not; the review is on the deployment page.

### Risk 9: No Fully Free Host, or Hosts That Sleep

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: Lazy session rebuild and a startup sweeper; if nothing is free, stay
local and record it in ADR-016, with the README demo video standing in for a live link.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: Resolved by the local-only fallback. The check of 2026-12-26 found one fully free pair (Railway Free with Neon Free); the owner declined the accounts and any public exposure, and ADR-016 records the local-only decision, with the README's demo standing in for a live link.

### Risk 10: Flaky Browser Tests

**Impact**: Medium
**Probability**: Medium
**Mitigation Strategy**: Visual baselines generated in the CI Linux image; seeded dice and
reduced motion in end-to-end runs; Playwright traces kept on failure.
**Owner**: Hayoun-Gabriel
**Outcome (2026-12-28)**: Contained. In the final acceptance the first run of the stack suite in Chromium had one failure, a real spec bug (a bound on the bot list's length, outgrown by the catalogue), not flakiness; after its fix the suite passed, and so did a whole 5-point match. The other defect found was in the native runner, not the browsers. Under a loaded machine an earlier ticket lost five tests to Playwright's set-up timeouts, which a rerun cleared. Visual baselines come from the Linux image; WebKit and Firefox were not re-run in the final acceptance (they play sounds aloud, and Firefox does not start on the owner's macOS).

## Open Questions

Every question below was settled by 2026-12-28, in the ticket named or in the PRD's table (6.3), which carries what was left to a "Later" list.

- **Cube behaviour of Heuristic and PubEval before the TD-based `CubeStrategy` (M2 to M4).**
  Proposal: a simple, documented rule per policy; settle it in the BG-32 spec.
- **Resignation answers for policy bots.** `Policy` has no `respond_resign`; decide how
  `PolicyAgent` answers an offer (BG-20 spec, ADR-012).
- **Claude's cube and resignation decisions.** Ask Claude with a second structured output, or
  delegate to the heuristic bot? Settle it in the BG-34 spec and ADR-014.
- **Seeded dice in end-to-end runs.** Should `compose.e2e.yaml` enable a seeded dice source
  (never available in production), or should specs tolerate any roll? Settle it in the BG-29
  and BG-30 specs.
- **Protocol version mismatch.** What the server answers when `hello.protocol_version` is
  unsupported (BG-24 spec).
- **Hot-seat orientation** (PRD OQ-14), settled in BG-27.
- **Default maximum cube value** (PRD OQ-13), settled in BG-12.
- **Numeric performance targets** (PRD OQ-04), settled in BG-75 from `make bench-server`.
- **Replay win-probability evaluator before the TD network** (PRD OQ-08). Settled in
  EPIC-05: the chart waits for the TD network and is M5's (BG-64, BG-70).
- **Hosting and guest data retention** (PRD OQ-01, and OQ-06, settled in BG-52). The email
  provider question (OQ-07) closed with accounts on 2026-12-24.
- **Finding a game over MCP without a lobby** (2026-12-24). Settled in EPIC-04:
  `start_match` against a built-in bot, `list_matches` and `wait_for_turn`, and matches that
  the operator sets up between bots; no challenge tools (BG-60, BG-62).

## Dependencies

**External Dependencies**:
- Anthropic Messages API (API key and approved spend).
- MCP clients (Claude Code, Claude Desktop) for the M4 acceptance run.
- GitHub Actions, Pages, Issues and Dependabot (enabling them needs the owner's OK).
- PyPI and npm registries; `@hey-api/openapi-ts` pinned.
- Free hosting providers, only if they are fully free at M6.
- Published references: PubEval weights, the TD-Gammon recipe, the GNUBG ID formats, the FIBS
  formula; optionally GNU Backgammon itself for cross-checks.

**Internal Dependencies**:
- The accepted ADR-001 to ADR-008, ADR-010 and ADR-012, and the planned ADR-009, ADR-011
  and ADR-013 to ADR-016.
- The coding standards packs, extended with React rules in M1 (BG-13).
- The context tools (`.claude/tools/context/`), used by `make validate-context`.
- The workflow skills (`/spec`, `/plan`, `/implement`, `/adr`) and the `.knowledge` chapters.

## Success Metrics

**Technical Metrics**:
- Engine: 100% branch coverage; property tests at 2,000 examples in CI and 100,000 nightly;
  about 60 goldens; benchmark recorded and tracked nightly.
- Real time: reconnect and duplicate-command e2e tests pass; restarts never re-roll.
- AI: Heuristic wins at least 90% against Random; 1-ply beats 0-ply; TD beats PubEval with
  95% confidence; every Claude fallback branch is covered by fake-client tests.
- Frontend: every fixture renders in all six presets; axe is clean; Lighthouse at least 90
  with accessibility at least 95.
- Quality gates: `ci-ok` green on every pull request; coverage gates met per area.

**Business Metrics**:
- A full match can be played in the browser, against a bot or hot-seat (M2), survives a
  restart and can be replayed (M3); people do not play each other online (2026-12-24).
- An external SDK bot (M3) and Claude Code over MCP (M4) each finish a match; bots are rated
  by round-robin (M4) and ranked on the bot leaderboard (M5).
- `make docker-up` starts the stack in one command (M2); a demo URL or an ADR explaining the
  local-only decision (M6).
- The docs site is live and the README carries a demo video (M6).

## Related Documentation

- **PRD**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`
- **HLD**: This document.
- **Mockups**: None; from M1 the dev-only `/dev/playground` and its visual baselines are the
  visual reference for the board and themes.
- **ADRs**: in `.knowledge/artifacts/architecture/`:
  - `ADR-001-toolchain-and-workspace.md`
  - `ADR-002-layering-and-package-boundaries.md`
  - `ADR-003-legal-move-graph.md`
  - `ADR-004-event-sourced-match-decider.md`
  - `ADR-005-real-time-protocol.md`
  - `ADR-006-contract-codegen.md`
  - `ADR-007-svg-board-html-overlay.md`
  - `ADR-008-theme-system.md`
  - `ADR-010-guest-only-identity.md` (it takes the number reserved for "auth and sessions")
  - `ADR-012-policy-agent-split-and-process-pool.md`
  - Written and accepted after the approval: ADR-009 persistence and contract tests (M3);
    ADR-011 FIBS rating for bots (M4); ADR-013 numpy TD training (M4); ADR-014 Claude
    opponent and cost controls (M2, with global cost guards); ADR-015 docs stack (M6);
    ADR-016 deployment (M6; accepted 2026-12-28 as the local-only decision); ADR-017 live
    arena and watch-only connections (M5, BG-67); ADR-018 observability (M6, BG-73);
    ADR-019 TD model variants (BG-87).
- **Architecture overview**: `.knowledge/artifacts/architecture/architecture.md`
- **Tickets**: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets.md`
- **Coding standards**: `.claude/context/coding-standards.md`
- **Related Blueprints**: None.

**Note**: The PRD is the primary source for business goals, user stories, functional
requirements, and success criteria. This blueprint focuses on technical architecture and
implementation.
