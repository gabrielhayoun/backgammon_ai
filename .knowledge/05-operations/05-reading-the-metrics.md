# Reading the Metrics

What the server counts and times, how to read it from `GET /metrics`, who may, and the optional Prometheus and Grafana profile that shows it as a dashboard with alert rules. The decision behind it is ADR-018 (`.knowledge/artifacts/architecture/ADR-018-observability.md`); the logs, which answer "what happened to this match", are on the page before this one.

## Turning it on

The metrics are off unless asked, because the endpoint shows the server's internals.

| Setting | Values | Default |
|---|---|---|
| `BG_METRICS_ENABLED` | `true`, `false` | `true` when `BG_ENV=development`, `false` in production |
| `BG_METRICS_TOKEN` | a secret of at least 16 characters | none |

- **Development** serves `GET /metrics` to anyone, unless a token is set. The Compose stack is a development stack (`BG_ENV=development`), so it serves them too, on the app's port.
- **A token that is set is always asked for**, in any environment: `Authorization: Bearer <BG_METRICS_TOKEN>`, compared in constant time. Everyone else gets `401` with `WWW-Authenticate: Bearer`, the same answer for no header, a wrong token, another scheme and a cookie. A cookie is never read, and neither is a query string. The `401` is an `INFO` line in the log (`http.request` on `/metrics` with `error_code` `NOT_AUTHENTICATED`); a good scrape is `DEBUG`.
- **Production with the metrics on and no token does not start**: `BG_METRICS_TOKEN` is required, so an exposed endpoint is never open by forgetting. The token is a secret from the environment: it is never in a log line, a `repr` or an error message, and the redactor masks it as any `*_TOKEN` variable.
- **Off**, the route does not exist: `404` in the API's own JSON error, in the Docker image too (the single-page app never answers it).
- **Do not publish the endpoint.** It is for Prometheus on the same host or network, or for `curl` from a shell; the token protects it, but it is not an account, and there is no reason for the open internet to reach it.

Read it by hand:

```bash
BG_ENV=development make api &                     # the metrics are on in development
curl -s http://localhost:8000/metrics | grep '^backgammon_'
curl -s -H "Authorization: Bearer $BG_METRICS_TOKEN" http://localhost:8000/metrics
```

## The metrics

Every name starts with `backgammon_`; the process, platform and garbage collector come with the library's own names (`process_*`, `python_*`). Counters end in `_total`, a histogram has `_bucket`, `_sum` and `_count`. Rates are per process: a restart resets a counter, which `rate` and `increase` in the dashboard and the rules handle.

| Metric | Type | Labels | What it says |
|---|---|---|---|
| `backgammon_http_requests_total` | counter | `method`, `route`, `status` | Requests, by the route's template, never the path |
| `backgammon_http_request_duration_seconds` | histogram | `method`, `route` | How long a request took; a bot's long poll (`/api/v1/bot/decisions`) waits on purpose |
| `backgammon_sockets_open` | gauge | `kind` (`player`, `watcher`, `bot`) | Open WebSockets |
| `backgammon_socket_closes_total` | counter | `kind`, `code` | Closed sockets, by close code (`1000`, `1001`, `1005`, `1006`, `1009`, `1011`, `1012`, `1013`, `4401`, `4403`, `4404`, `4426`, `4429`; any other is `other`) |
| `backgammon_commands_total` | counter | `action`, `outcome` (`applied`, `repeated`) | Commands carried out, by action (`RollDice`, `ChoosePlay`, ...); the commands a built-in bot's seat sends are counted too |
| `backgammon_commands_refused_total` | counter | `error_code` | Commands refused, by the wire's code (`STALE_TURN`, `WRONG_PHASE`, ...), on the match socket, the bot socket and the Bot API's REST command |
| `backgammon_bot_decision_seconds` | histogram | `bot_id` | How long a built-in bot's agent took to decide, an exhibition's pace excluded |
| `backgammon_bot_fallbacks_total` | counter | `bot_id`, `reason` | Decisions that a fallback made, by reason (`deadline`, `worker_lost`, `policy_failed`, `pool_closed`, a model's `refusal`, `max_tokens`, `timeout`, `api_error`, `switched_off`, `budget_spent`, `not_configured`, ...) |
| `backgammon_pool_workers` | gauge | `kind` (`guests`, `arena`) | Worker processes of a pool |
| `backgammon_pool_busy_workers` | gauge | `kind` | Workers running a decision |
| `backgammon_pool_queued_decisions` | gauge | `kind` | Decisions waiting for a worker |
| `backgammon_database_up` | gauge | `storage` (`postgresql`, `memory`) | `1` when the database answers within the health check's three seconds |
| `backgammon_match_sessions_active` | gauge | none | Live match sessions (a session retires after ten idle minutes) |
| `backgammon_arena_exhibitions_running` | gauge | none | Exhibitions in progress in this process |
| `backgammon_arena_exhibitions_started_total` | counter | `paid` | Exhibitions started, with whether a paid model plays |
| `backgammon_arena_exhibitions_finished_total` | counter | none | Exhibitions that ended |
| `backgammon_llm_calls_total` | counter | `provider`, `model`, `outcome` | Paid model calls, by how they ended (`played`, `refusal`, `timeout`, ...) |
| `backgammon_llm_tokens_total` | counter | `provider`, `model`, `kind` (`input`, `output`, `cache_read`, `cache_write`) | Tokens billed |
| `backgammon_llm_cost_usd_total` | counter | `provider`, `model` | What the calls cost at list price, in US dollars |
| `backgammon_llm_budget_usd` | gauge | none | The day's cap (`BG_LLM_DAILY_BUDGET_USD`) |
| `backgammon_llm_spent_today_usd` | gauge | none | What the UTC day's calls cost so far |
| `backgammon_llm_budget_used_ratio` | gauge | none | Spent over cap; `0` when the cap is `0`, since the paid models are then off on purpose |

Some of them are read when the endpoint is scraped, not recorded as things happen: the database, the sessions, the exhibitions running, the pools and the day's spend (the gauges). A reading that fails is left out of that scrape (the spend gauges disappear; `database_up` says `0`), and the server writes a `metrics.sample_failed` line if the reading itself broke.

### What a label can be

A label takes its value from a set that the code bounds (ADR-018): a match, a guest, a session, a token, an address, a path or a command is never a label, so the number of series does not grow with them; a test creates a hundred matches and shows it. The values a client or a provider could choose are bounded again by the metrics themselves: a method that is not a standard one is `other`, a status outside 100 to 599 is `0`, a close code that is not in the list above is `other`, a bot that is not in the catalogue is `external`, a model the server has no price for is `other`, and a fallback reason that is not in the list is `other`.

## The profile: Prometheus and Grafana

The Compose profile `observability` adds Prometheus, with the alert rules, and Grafana, with one dashboard. Nothing is hosted and nothing is installed: both run their unmodified images, and every file they read is in `observability/`.

```bash
make observability-up     # the stack with its metrics; Prometheus on :9090, Grafana on :3300
make observability-down   # stops the two; the stack and every volume stay
```

`make docker-up` does not start the profile. The two services are published on `127.0.0.1` only (`BG_PROMETHEUS_PORT`, `BG_GRAFANA_PORT` change the ports; 9090 and 3300 clash with none of 3000, 3100, 8000, 8001 and 55432).

| What | Where |
|---|---|
| Prometheus, <http://localhost:9090> | `observability/prometheus/prometheus.yml` scrapes `app:8000/metrics` every 15 seconds; `/alerts` shows the rules |
| The alert rules | `observability/prometheus/alerts.yml` |
| Grafana, <http://localhost:3300> | `observability/grafana/provisioning/` (the data source, the dashboard provider) and `observability/grafana/dashboards/backgammon.json` (the dashboard, "Backgammon AI") |

Grafana is anonymous as a Viewer on the loopback, and its admin password (`BG_GRAFANA_ADMIN_PASSWORD`, `admin` by default) is for development only. The dashboard has a section for the requests (rate by status, latency, the 5xx share), the sockets and matches, the bots (latency, fallbacks and their share), the pool and the database, the paid model (the day's budget used, the spend against the cap, the tokens, the calls and the cost) and the arena, and the process (it shows data in the container: the process collector reads `/proc`, which macOS has not).

### The alert rules

There is no alert manager: a rule that fires shows in Prometheus's `/alerts` and nowhere else, which is enough to read in a demo or a debugging session.

| Alert | Fires when |
|---|---|
| `BackendDown` | Prometheus cannot scrape the app for a minute: it is down, or `/metrics` is off or asks for a token |
| `DatabaseDown` | `backgammon_database_up` is `0` for a minute |
| `BotFallbackRateHigh` | A bot's fallback decides over 20% of its decisions for ten minutes (at least ten decisions) |
| `BotDecisionSlow` | A built-in bot's p95 decision time is over 5 seconds, `BG_BOT_DEADLINE`'s default, for ten minutes |
| `PaidModelDecisionSlow` | A Claude bot's p95 decision time is over 45 seconds, `BG_LLM_DEADLINE`'s default |
| `ErrorRateRising` | Over 5% of the requests are 5xx for five minutes, at more than one request in ten seconds |
| `LlmBudgetAbove80Percent` | The day's paid calls have cost over 80% of the cap for five minutes |

A server that sets another deadline edits the two numbers in `alerts.yml`; a test (`backend/server/tests/test_observability_files.py`) fails when they stop being the settings' defaults, and also when the dashboard or a rule names a metric that the server does not serve, so neither can drift from the code.

### A production-mode stack

A stack that runs `BG_ENV=production` asks for the token (and `BG_METRICS_ENABLED=true`). Put the token in a file next to `prometheus.yml`, mount it into the Prometheus container and uncomment the `authorization` block of the scrape job, which names `credentials_file`. Prometheus then sends it as a Bearer token.

### What was not run

The profile's files are checked by tests (the YAML and JSON parse, the profile's shape, every metric against the registry), and the endpoint by a manual run. Starting the profile, checking the rules with `promtool check rules` and looking at the dashboard in Grafana need Docker, which was off when the profile was written: do that first when it is on, and record it.
