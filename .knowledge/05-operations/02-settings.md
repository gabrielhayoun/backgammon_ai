# Settings

Every setting of the platform, in one place. The server reads only its process environment, in variables with the `BG_` prefix; none is required, and an unset or empty one takes its default. A setting that is invalid stops the server at start-up with a message that never repeats a secret. A git-ignored `.env` file is read by Docker Compose only, never by the server itself. Keep every secret out of committed files.

The server's own list is the `Settings` class of `backend/server/src/backgammon_server/infrastructure/settings.py`; `AGENTS.md` repeats it for agents. This page groups it by what an operator decides.

## The server

| Setting | Default | What it does |
|---|---|---|
| `BG_ENV` | `production` | `production` or `development`. Production refuses an insecure cookie, a missing database and (with the metrics on) a missing metrics token |
| `BG_DATABASE_URL` | none | The PostgreSQL database, a secret never logged. Without it, development keeps everything in memory and warns at start-up, and production refuses to start |
| `BG_COOKIE_SECURE` | `true` | Whether the session cookie is `Secure`. `false` is refused unless `BG_ENV` is `development` |
| `BG_ALLOWED_ORIGINS` | the dev server in development, none in production | The origins whose pages may open a match's WebSocket and change something with a guest's cookie (a `POST`, `PUT`, `PATCH` or `DELETE`), separated by commas. Production must name its own |
| `BG_STATIC_DIR` | unset | The folder of the built frontend, which the server then serves beside the API, with `index.html` for the app's routes. The Docker image sets it to `/app/static`. The server refuses to start if the folder holds no `index.html` |
| `BG_LOG_FORMAT` | `json` in production, `text` in development | How a log line is written (see Reading the logs) |
| `BG_LOG_LEVEL` | `INFO` | The least severe level logged: `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` |
| `BG_METRICS_ENABLED` | `true` in development, `false` in production | Whether `GET /metrics` serves the Prometheus metrics. Off, the route answers 404 |
| `BG_METRICS_TOKEN` | none | The Bearer token `/metrics` asks for: a secret of at least 16 characters. A token that is set is always required; production with the metrics on and no token refuses to start |

## Guests and sessions

| Setting | Default | What it does |
|---|---|---|
| `BG_SESSION_LIFETIME_DAYS` | `30` | How long a guest's session lasts from its creation or last extension; also the cookie's `Max-Age` |
| `BG_SESSION_RENEWAL_HOURS` | `24` | How soon after its last extension a session in use is extended again: at least 1, and shorter than the lifetime |
| `BG_GUEST_RETENTION_DAYS` | `30` | How long after its last session expired a guest that never started a match is removed by `backgammon-guests clean-up`. A guest with a match is never removed |
| `BG_GUEST_SESSIONS_PER_HOUR` | `120` | How many guests one client address may create an hour. Behind a reverse proxy, uvicorn's own `FORWARDED_ALLOW_IPS` makes the address the visitor's |

## The built-in bots

| Setting | Default | What it does |
|---|---|---|
| `BG_BOT_DEADLINE` | `5` | The seconds a bot's decision may take in the process pool before the heuristic bot decides instead |
| `BG_BOT_BUDGET` | `4` | The seconds the TD 2-ply bot's search may take; under the deadline |
| `BG_POOL_WORKERS` | one for each processor (`2` on a one-core host) | The worker processes of the guests' pool; each costs about 53 MiB resident once started (the performance page) |

## The arena

| Setting | Default | What it does |
|---|---|---|
| `BG_ARENA_MATCHES` | `2` | How many exhibitions between two bots are in progress at once. `0` turns the arena off |
| `BG_ARENA_PACE` | `1.5` | The seconds each decision of an exhibition takes at least, so that a person can follow. `0` for no pacing |
| `BG_ARENA_PAID_MATCHES` | `1` | How many exhibitions have a paid model playing in them at once. `0` refuses every paid exhibition |
| `BG_ARENA_WORKERS` | `2` | The worker processes of the arena's own pool, started on first use, so that a guest's bot never waits behind an exhibition |

## The paid models

The Claude and ChatGPT bots are off unless a key is set. The daily budget and the kill switch are shared by every provider.

| Setting | Default | What it does |
|---|---|---|
| `BG_ANTHROPIC_API_KEY` | none | Enables the three Claude bots, one for each model. A secret, never logged |
| `BG_OPENAI_API_KEY` | none | Enables the two ChatGPT bots of the catalogue, one for each model, after Claude's (BG-84), and the arena command's ChatGPT bots. A secret, never logged |
| `BG_CLAUDE_KILL_SWITCH`, `BG_OPENAI_KILL_SWITCH` | `false` | `true` turns that provider off, even with a key. In the server `BG_CLAUDE_KILL_SWITCH` is the initial value of the live switch, which stops every paid model and that `backgammon-bots llm off` and `on` set in the database (read within five seconds); `BG_OPENAI_KILL_SWITCH` is the ChatGPT bots' own, fixed at start-up: it hides them and hands their running matches to the heuristic bot, and leaves Claude alone |
| `BG_CLAUDE_MODEL`, `BG_OPENAI_MODEL` | `claude-opus-5-5`, `gpt-6.3-astra` | The model of the arena command's LLM bot; the server seats one bot for each model and ignores them |
| `BG_CLAUDE_DIFFICULTY`, `BG_OPENAI_DIFFICULTY` | `medium` | `easy`, `medium` or `hard`, which sets the effort of the calls; in the server, the difficulty of a match that chooses none |
| `BG_LLM_DAILY_BUDGET_USD` | `100` | The most the paid calls of a UTC day may cost, in US dollars, for every provider together. `0` turns the paid models off. Once a call would pass it, the paid bots are hidden, no match against one starts and running ones fall back to the heuristic bot until the next UTC day |
| `BG_LLM_DEADLINE` | `45` | The seconds a paid model's call may take in the server before the heuristic bot plays instead |
| `BG_LLM_USAGE_RETENTION_DAYS` | `90` | How long the record of a paid call is kept before `backgammon-bots llm clean-up` removes it |

The arena command `backgammon-arena` loads the `BG_*` variables of a git-ignored dotenv file with `--env-file PATH`, without showing the keys.

## Docker Compose

`compose.yaml` reads these from the environment, or from a git-ignored `.env` beside it. Each has a safe default for a developer's machine, and none is baked into an image. Compose never reads `BG_DATABASE_URL` from the host: it builds the container's URL from the password, so a URL exported for `make api` cannot leak into the stack.

| Variable | Default | What it does |
|---|---|---|
| `BG_PORT` | `8000` | The port the app is published on, on `127.0.0.1` only |
| `BG_ENV`, `BG_COOKIE_SECURE` | `development`, `false` | The stack speaks plain HTTP. Behind TLS set `BG_ENV=production BG_COOKIE_SECURE=true` |
| `BG_ALLOWED_ORIGINS` | the page of `BG_PORT`, on `localhost` and `127.0.0.1` | The development override adds port 3000 |
| `BG_DATABASE_PASSWORD` | `backgammon` | The database's password, for development only; the data volume keeps the password it was created with |
| `BG_DB_PORT` | `55432` | The port the development override publishes the database on, on `127.0.0.1` only |
| `BG_BUILD_CA_FILE` | unset | The root certificate of a network that intercepts TLS, for the image's downloads only; the Makefile sets it from `NODE_EXTRA_CA_CERTS` |
| `BG_PROMETHEUS_PORT`, `BG_GRAFANA_PORT` | `9090`, `3300` | The ports of the optional `observability` profile, on `127.0.0.1` only |
| `BG_GRAFANA_ADMIN_PASSWORD` | `admin` | Grafana's admin password, for development only |

Compose also passes these to the app as they are, empty (so the server's defaults) when unset: `BG_LOG_FORMAT` (`json` here), `BG_LOG_LEVEL`, `BG_METRICS_ENABLED`, `BG_METRICS_TOKEN`, the four `BG_ARENA_*` settings, `BG_ANTHROPIC_API_KEY`, `BG_CLAUDE_KILL_SWITCH`, `BG_CLAUDE_DIFFICULTY`, `BG_OPENAI_API_KEY`, `BG_OPENAI_KILL_SWITCH`, `BG_OPENAI_DIFFICULTY`, `BG_LLM_DAILY_BUDGET_USD`, `BG_LLM_DEADLINE` and `BG_LLM_USAGE_RETENTION_DAYS`. The image installs the server's `llm` extra, which holds both providers' SDKs, so a key is all a provider's bots need.

## Clients of the server

These are not the server's settings.

| Setting | Default | Read by | What it does |
|---|---|---|---|
| `BG_BOT_TOKEN` | required | the SDK's example bot and `backgammon-mcp` | The token the operator issued with `backgammon-bots issue` |
| `BG_SERVER_URL` | `http://localhost:8000` | the same | The server's address |
| `BG_DEV_API_URL` | `http://localhost:8000` | the frontend's dev server | Where `/api` and `/ws` are forwarded |

## Rules of thumb

- **A secret is an environment variable, never a file in git.** The keys, the database URL and the metrics token are masked by the log redactor and hidden from every `repr`.
- **Production needs five settings:** a database, an allowed-origins list, a secure cookie, a metrics token when the metrics are on, and, behind a proxy, `FORWARDED_ALLOW_IPS`. The Deployment page lists them with the rest of the checklist.
- **The money is capped twice:** by `BG_LLM_DAILY_BUDGET_USD` and by the arena's `BG_ARENA_PAID_MATCHES`; either at `0` turns the paid exhibitions off.
