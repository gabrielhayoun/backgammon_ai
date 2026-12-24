# backgammon-server

The backgammon server. It turns what players, bots and later LLM clients ask for into
commands for the rules engine, keeps every match as an event log, and checks who may do
what. Its use cases depend on `backgammon-engine` only; the delivery layer adds the wire
protocol (`backgammon-protocol`) and FastAPI, and PostgreSQL arrives in M3.

The package follows the layers of ADR-002:

- `application/`: one class per use case (create a guest, resolve a session, start a
  match, handle a turn command, read a match snapshot), the ports they need as
  `Protocol`s, and their value objects. It knows no framework and no adapter.
- `infrastructure/`: the adapters behind the ports. In M2: an in-memory database with
  real commit and rollback, secure and seeded dice sources, the system clock, random ids
  and an in-process event bus; and the settings, read from `BG_` environment variables.
- `api/`: the REST API v1 under `/api/v1` (BG-23), a thin FastAPI layer over the use
  cases: guest sessions behind an opaque HttpOnly cookie, the current user, starting and
  loading a match, a health check. Every body is a protocol model, every refusal an
  `ErrorResponse` with a stable code, and the OpenAPI document is served at
  `/api/v1/openapi.json`.
- `main.py`: the composition root, wired by hand; `create_app()` is the factory uvicorn
  serves (`make api` runs it on port 8000).

Each command is one unit of work: load the match's snapshot and newer events, decide with
the engine, append the events with the expected version together with the new snapshot,
commit, and only then publish. Dice are drawn from the dice source and committed as events
before anyone sees them; a repeated command id returns the original result; a stale turn
id is refused.

See `.knowledge/artifacts/architecture/architecture.md` (the server's sections),
`.knowledge/02-protocol/04-rest-api.md` (the REST API) and ADR-002, ADR-004 and ADR-005
for the design.
