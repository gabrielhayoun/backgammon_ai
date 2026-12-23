# ADR-002: Layering and package boundaries

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-001](ADR-001-toolchain-and-workspace.md) (the workspace that makes packages physical), [ADR-003](ADR-003-legal-move-graph.md) (why the frontend holds no rules), [ADR-004](ADR-004-event-sourced-match-decider.md) (the match logic inside the engine), [ADR-006](ADR-006-contract-codegen.md) (the contract between server and client)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

The same rules and use cases are reached through many doors: browsers over WebSocket and REST, built-in bots inside the server, external bots through the Bot API, LLM clients through the MCP server, the offline arena and the training loop. The rules also run millions of times inside AI search and self-play, where any framework code is pure overhead.

The infrastructure under the use cases will change. Matches live in memory in M2 and in PostgreSQL from M3, and authentication, event publication and the LLM provider are all replaceable. Tests should not need any of them.

In the frontend, rendering, networking and game logic easily blur together inside React components, which makes each of them hard to test and to reuse.

Finally, the structure is part of what the project demonstrates, so tools must enforce it; a document alone would not.

## Decision

Apply ports and adapters (hexagonal architecture) at two levels: between packages and inside them. Dependencies always point inward, toward the engine.

### Package dependency direction

```mermaid
flowchart BT
    engine["backgammon_engine"]
    protocol["backgammon_protocol"]
    ai["backgammon_ai"]
    training["backgammon_training"]
    server["backgammon_server"]
    bot["backgammon_bot (sdk/python)"]
    mcp["backgammon_mcp (sdk/mcp)"]

    protocol --> engine
    ai --> engine
    training --> ai
    server --> protocol
    server --> ai
    bot --> protocol
    mcp --> bot
```

An arrow means "may import". A package may also import what its dependencies import, provided it declares it. Everything else is forbidden.

| Package | Role | May depend on |
|---|---|---|
| `backgammon_engine` | Pure rules: value objects, move generation and the move graph, the match decider, GNU Backgammon codecs | Nothing: standard library only, zero runtime dependencies, no I/O |
| `backgammon_protocol` | The wire contract: Pydantic models for every REST body and WebSocket message | The engine, Pydantic |
| `backgammon_ai` | Policies, search, neural evaluation, cube strategy, agents, the Claude opponent | The engine, numpy; the Anthropic SDK only through the `llm` extra |
| `backgammon_training` | Offline TD(λ) self-play, gating and model promotion | The engine and the AI package. Never installed in the server image |
| `backgammon_server` | Use cases, match sessions, persistence, auth, REST and WebSocket delivery | The engine, the protocol and the AI package. Never training, never the SDKs |
| `backgammon_bot` | Python SDK for external bots | The protocol (and the engine through it). It reaches the server only over the network |
| `backgammon_mcp` | MCP server for LLM clients | The bot SDK and the protocol. It holds an ordinary bot token and has no other access |

### Layers inside the server

- `application/`: one class per use case, the `MatchSession` actors, and the ports they need, written as `typing.Protocol`s (repositories, the event publisher, the dice source). It imports the engine and the `Agent` protocol of the AI package (detailed in ADR-012), and never FastAPI, SQLAlchemy or any adapter.
- `infrastructure/`: the adapters that implement those ports: database access and migrations, authentication, the agent process pool, settings.
- `api/`: the delivery layer, with the REST routers and WebSocket handlers. It maps protocol messages to use-case calls, and results back to protocol messages.
- `main.py`: the composition root. It is the only module that imports every layer, and it wires the adapters into the use cases by hand.

`api/` and `infrastructure/` both depend on `application/` and never on each other; `application/` depends on neither.

### Layers inside the frontend

Imports flow one way: `src/app` (router, providers, shell) → `src/features/*` (lobby, game, replay, settings and the rest) → `src/shared` (generated API client, `WsClient`, UI kit, audio, storage) → `src/domain` (pure TypeScript: board geometry, pips, the move graph and its input reducer, notation, theme tokens). Each feature exposes only its `index.ts`, and `src/domain` uses neither React nor I/O.

### Enforcement

1. **Package declarations** (ADR-001). Each package declares only the dependencies the table allows, and deptry fails when code imports something its package does not declare.
2. **import-linter contracts** in the root `pyproject.toml`. The engine may not import frameworks or third-party libraries (FastAPI, Starlette, Pydantic, SQLAlchemy, httpx, numpy, Anthropic); the server's layers form a layers contract; the server may not import training; the SDKs may not import the server. A contract is added as each package or layer appears.
3. **eslint-plugin-boundaries** enforces the frontend direction and the feature entry points.
4. All of them run in `make lint`, which is part of `make check` and of CI.

## Rationale

- **Use cases stay testable and reusable.** Use cases only see ports, so M2 runs entirely on in-memory fakes and M3 swaps in PostgreSQL without touching them. The browser, bot and MCP paths call the same use cases, so the role checks against the caller's `Principal` live in one place.
- **The engine can go anywhere.** With no dependencies and no I/O it runs inside search loops and spawned training workers at full speed, comes with the bot SDK for free, and can reach 100% branch coverage without any framework in its tests.
- **Wiring by hand.** A hand-written composition root keeps dependency injection explicit and easy to debug. The project is small enough that a container framework would add indirection without saving code.
- **Physical boundaries beat conventions.** A rule that lives only in a document erodes; a contract that fails CI does not. Separate packages also keep the training code and its dependencies out of the server image.
- **Alternatives considered:**
  - *A classic layered monolith with FastAPI types throughout:* the framework leaks into the domain, and every test needs the web stack.
  - *One package guarded by import-linter alone:* better than nothing, but every module could still import every installed library, and the server image would carry the training code.
  - *Separate services:* the single-writer match session and its event log want one process, and network hops and extra deployments buy nothing at this scale.

## Consequences

### Positive

- Rules and use cases are tested without a database, a network or a browser.
- Adapters can be replaced (in-memory to PostgreSQL, one LLM provider to another) without touching the use cases.
- Boundary violations fail `make check` and CI instead of depending on code review.
- The frontend's `src/domain` is plain TypeScript, quick to test with fast-check properties.

### Negative

- More code at the edges: ports, adapters, and mapping between engine value objects, protocol models and database rows.
- The hand-wired composition root grows with every use case and must be kept tidy.
- Contributors have to learn where code belongs, and a failing contract feels like friction until the layout is familiar.
- The contracts must be extended as packages and layers appear.

### Neutral

- Protocol models stay in `api/`: the use cases work with engine types and know nothing about JSON.
- FastAPI is only the delivery layer, so adding or replacing a transport touches `api/` and `main.py` only.
- The server image includes numpy through `backgammon_ai`, because the server hosts the built-in bots; only training stays out.

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **Y102-SEPARATION-OF-CONCERNS**: rules, use cases, adapters and delivery live in separate packages and layers.
- **Y103-DEPENDENCY-INJECTION**: the composition root passes adapters into the use cases.
- **Y104-DEPENDENCY-INVERSION**: the application owns its ports, and the infrastructure implements them.
- **Y233-REPOSITORY-PATTERN**: persistence is reached only through repository ports.
- **Y106-MODULE-STRUCTURE**: the frontend is organised by feature, not by kind of file.
- **PY102-USE-PROTOCOLS**: ports are `typing.Protocol`s.
- **TY204-DEPENDENCY-DIRECTION**: frontend imports flow `app` → `features` → `shared` → `domain`.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **Z100-TIGHT-COUPLING**: use cases never name a concrete adapter.
- **Z101-CIRCULAR-DEPS**: the package graph is acyclic by construction.
- **Z200-LEAKY-ABSTRACTION**: ORM rows, FastAPI request objects and HTTP clients never cross into the application layer.
- **TZ200-CIRCULAR-DEPS**: the boundaries rules also keep the frontend's module graph acyclic.

## References

- `pyproject.toml` (the import-linter contracts), the ESLint configuration in `frontend/`
- `.claude/rules/backend.md` and `.claude/rules/frontend.md`
- [Hexagonal architecture, by Alistair Cockburn](https://alistair.cockburn.us/hexagonal-architecture/)
- [import-linter](https://import-linter.readthedocs.io/)
- [eslint-plugin-boundaries](https://github.com/javierbrea/eslint-plugin-boundaries)
