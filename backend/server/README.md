# backgammon-server

The backgammon server. It turns what players, bots and later LLM clients ask for into
commands for the rules engine, keeps every match as an event log, and checks who may do
what. Its use cases depend on `backgammon-engine` and on the agent contract of
`backgammon-ai` (for the bots' seats); the delivery layer adds the wire protocol
(`backgammon-protocol`) and FastAPI, and the PostgreSQL adapters add SQLAlchemy, Alembic
and psycopg (M3).

The package follows the layers of ADR-002:

- `application/`: one class per use case (create a guest, resolve a session, start a
  match, handle a turn command, read a match snapshot), the ports they need as
  `Protocol`s, and their value objects. It knows no framework and no adapter.
- `infrastructure/`: the adapters behind the ports. In M2: an in-memory database with
  real commit and rollback, secure and seeded dice sources, the system clock, random ids
  and an in-process event bus; and the settings, read from `BG_` environment variables.
  In M3, `infrastructure/postgres/`: the PostgreSQL store (ADR-009), whose units of work
  stage their writes and commit them in one transaction, a storage codec that keeps
  events and snapshots as versioned JSON, and the Alembic migrations with the
  `backgammon-db` command (`make db-migrate`). The same repository contract suite checks
  both stores; its PostgreSQL run starts a container with testcontainers.
- `api/`: the REST API v1 under `/api/v1` (BG-23), a thin FastAPI layer over the use
  cases: guest sessions behind an opaque HttpOnly cookie, the current user, starting and
  loading a match, a guest's own match history and the replay of a match (BG-44), a
  health check. Every body is a protocol model, every refusal an
  `ErrorResponse` with a stable code, and the OpenAPI document is served at
  `/api/v1/openapi.json`. And the live channel of each match, the WebSocket
  `/ws/matches/{match_id}` (BG-24): an Origin allowlist, the session cookie and the
  seats decide who may open it; `hello` catches a client up by replay or snapshot;
  commands go through the match sessions and get an `ack` or an `error`; events,
  decisions and presence fan out to each connection through its own bounded queue.
  And the Bot API (BG-50): with the Bearer token the operator issued, an outside bot
  waits for its decisions on the long-poll `GET /api/v1/bot/decisions?wait=N` or on its
  socket `/ws/bot`, sends the browser's commands through the same match sessions,
  starts matches against the built-in bots, lists its own matches and reads one in
  detail (BG-60), and meets abuse limits kept by a rate limiter behind a port
  (`.knowledge/02-protocol/06-bot-api.md`).
- Logs (BG-73, ADR-018): every line the server writes is one event with a stable name and
  stable fields (`BG_LOG_FORMAT` is `json` in production and `text` in development,
  `BG_LOG_LEVEL` is `INFO`). `application/logs.py` holds the event names, the `event()`
  helper and the context variables that carry the request, connection, match and command
  ids; `infrastructure/logs.py` the JSON and text formatters and the redactor that masks
  secrets; `api/request_log.py` the outermost layer, which gives each request and socket
  its id, echoes `X-Request-ID` and writes the one request line, with uvicorn's access
  log off. The events and fields are in `.knowledge/05-operations/04-reading-the-logs.md`.
- Metrics (BG-74, ADR-018): `GET /metrics`, outside `/api/v1`, in the Prometheus text
  format, only when `BG_METRICS_ENABLED` is true (on in development, off in production);
  with `BG_METRICS_TOKEN` set it needs `Authorization: Bearer <token>`, compared in
  constant time (everyone else, a cookie included, gets 401), and production with the
  metrics on and no token refuses to start. The use cases, the sessions, the sockets and
  the requests record through a port (`application/metrics.py`, `NO_METRICS` by default),
  and `infrastructure/metrics.py` is its only adapter over `prometheus-client`: counters
  and histograms for what happens, and one collector for the levels read at each scrape
  (the database, the sessions, the pools' load, the day's spend: `main.server_sampler`).
  Labels are the fields ADR-018 allows, bounded by the adapter: a hundred matches add no
  series. `infrastructure/timed.py` times a bot's own decision, an exhibition's pace
  excluded. The metrics, the endpoint's rules and the Compose profile (Prometheus, one
  Grafana dashboard, alert rules: `make observability-up`, files in `observability/`)
  are in `.knowledge/05-operations/05-reading-the-metrics.md`.
- `main.py`: the composition root, wired by hand; `create_app()` is the factory uvicorn
  serves (`make api` runs it on port 8000). The server keeps its data in the PostgreSQL
  database `BG_DATABASE_URL` names, or in memory without it, and says so at startup;
  the app's lifespan seeds the built-in bots, resumes the matches that wait on a bot
  (BG-36), and disposes of the database when the server stops.
- `bots_cli.py`: the `backgammon-bots` command (BG-49), the operator's tool for outside
  bots: `create`, `issue`, `list`, `revoke` and `match` (a match between two bots, BG-60),
  on the database `BG_DATABASE_URL` names.
  Tokens are `bgb_` and 256 random bits, shown once and stored as SHA-256 hashes;
  `VerifyBotToken`, in the application `main.py` builds, turns a presented token into the
  bot's principal for the Bot API. No route reaches the operator's use cases
  (`.knowledge/02-protocol/05-bot-tokens.md`).
- `contracts.py`: the `export-contracts` command (BG-25), on top of the composition root:
  it reads the served app's OpenAPI document, adds every schema of the wire protocol,
  WebSocket unions included, and writes `contracts/openapi.json`, from which
  `make gen-types` generates the TypeScript client.

`scripts/record_landing_match.py` (BG-76) is not part of the package: it records the match
that the landing page's hero replays. It builds the composition root over an in-memory
database with seeded dice, a fixed clock and fixed ids, puts the real app over it
(`create_app`), starts an exhibition through the arena's route with FastAPI's test client
(two free built-in bots deciding in-process at a fixed depth, so a seed names one match),
and writes the replay endpoint's answer, one frame to a line, to
`frontend/src/features/landing/landing-match.json`. `make record-landing` runs it with the
committed pair (TD 2-ply against TD 0-ply) and seed (2); `ARGS="--check"` compares only.
Its tests are in `tests/test_record_landing_match.py`.

`benchmarks/` (BG-75) is not part of the package either: the server's performance
benchmark, a client of the server as a browser is. `make bench-server` starts the real
application as a process of its own (`bench_serve.py`: the composition root with seeded dice,
served by uvicorn on port 8175), plays guests against it with the protocol package's own
models (`bench_guest.py`), and reports the commands' round trip, the throughput and the
resident memory with N matches at once, a reconnect that catches up 200 events, and every
rung of the bot ladder against its deadline through a process pool, on the in-memory store
and, with `BG_BENCH_DATABASE_URL`, on PostgreSQL. `targets.json` records the targets that
close PRD OQ-04, and `make bench-server-check` holds a short run to them with a tolerance and
prints a verdict. The figures, their margins and how to read them are in
`.knowledge/05-operations/07-performance.md`; the tests are `tests/test_bench_*.py` and
`tests/test_server_benchmark.py`.

Each command is one unit of work: load the match's snapshot and newer events, decide with
the engine, append the events with the expected version together with the new snapshot,
commit, and only then publish. Dice are drawn from the dice source and committed as events
before anyone sees them; a repeated command id returns the original result; a stale turn
id is refused.

Every command of an active match goes through its `MatchSession`, the match's single
writer (BG-22): it takes commands one at a time from a queue, tells the client seat that
must act what it must decide, and asks a bot's `Agent` for the bot's decisions, which come
back through the same queue. `MatchSessions` builds the sessions from the store on first
use, sweeps at startup for the matches that wait on a bot, and stops them at shutdown;
`main.py` wires the Random bot to a `PolicyAgent` that thinks in one shared process pool
(`backgammon-ai`).

See `.knowledge/artifacts/architecture/architecture.md` (the server's sections),
`.knowledge/02-protocol/04-rest-api.md` (the REST API),
`.knowledge/02-protocol/02-handshake-and-reconnect.md` (the match channel) and ADR-002,
ADR-004 and ADR-005 for the design.
