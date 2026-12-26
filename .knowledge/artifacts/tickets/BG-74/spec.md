# Spec: Prometheus metrics, and an optional dashboard and alert rules in Compose (ADR-018)

**File:** `.knowledge/artifacts/tickets/BG-74/spec.md`
**Task ID:** BG-74
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-74-metrics-observability`, uncommitted, on `main` at
2320e79; the profile itself was never started, since Docker is off)

---

## Overview

- **Summary.** Give the server numbers (FR-606, PRD section 9.3): how many requests and
  how fast, how many sockets and matches, how long each bot takes and how often its
  fallback plays, how busy the pool is, whether the database answers, what the paid models
  have used today. They are served in the Prometheus text format at `GET /metrics`, off by
  default in production. An optional Compose profile runs Prometheus and one Grafana
  dashboard with alert rules, all kept in the repository, so a reviewer can read them
  without hosting anything.
- **Problem.** BG-73 made the logs searchable ("what happened to this match"); nothing
  answers "how often" or "how fast", and nothing warns that Claude's budget is nearly spent
  or that the bots fall back more than they should.
- **Goals.** One metrics port in the application and one `prometheus-client` adapter; a
  bounded label set (ADR-018, decision 9) that a test proves; an endpoint that is off unless
  asked and needs a secret outside development; a profile, a dashboard and alert rules that
  a test keeps in step with the registry.

## Success Criteria

- **S001-ENDPOINT**: `GET /metrics`, outside `/api/v1` and outside the OpenAPI document,
  serves the Prometheus text format only when `BG_METRICS_ENABLED` is true; off, it is a
  404 in the API's own JSON error, in the Docker image too (the single-page app never
  answers it).
- **S002-ACCESS**: outside development the endpoint needs `Authorization: Bearer
  <BG_METRICS_TOKEN>`, compared in constant time; any other request, with or without a
  cookie, gets 401 (Q003). Enabled without a token outside development, the server refuses
  to start. The token is a secret from the environment, never a field of a line, with a
  hidden `repr`.
- **S003-FAMILIES**: the registry has every family of the table below, with only the labels
  of ADR-018's allowed list.
- **S004-BOUNDED**: a test creates a hundred matches, plays commands and bot decisions in
  them, and shows that the number of series does not grow with them; hostile input (a
  method, a close code, a path, a model, a reason) cannot add series.
- **S005-PORT**: the use cases are timed and counted through a port of the application;
  `lint-imports` stays green, and only the adapter imports `prometheus_client`.
- **S006-PROFILE**: `compose.yaml` has the profile `observability` (Prometheus, Grafana),
  started by `make observability-up`, bound to `127.0.0.1`, images pinned at least 14 days
  old, the data source and one dashboard provisioned from `observability/`; `make
  docker-up` starts none of it.
- **S007-RULES**: `observability/prometheus/alerts.yml` holds the five alerts of the ticket
  (fallback rate, decision latency above the deadline, database down, error rate, budget
  above 80%), with no alert manager.
- **S008-DRIFT**: a test reads the dashboard and the rules, and fails when a metric they
  name is not in the registry.
- **S009-DOCS**: the operator's page lists the metrics, the endpoint's rules and the
  profile; `AGENTS.md` and the server README document the settings, the make target and the
  files.
- **S010-VALIDATED**: `make check`, `make docs` and `pre-commit` on the changed files pass.

## Requirements Analysis

**Functional Requirements**

- **F001-SETTINGS**: `Settings.metrics_enabled` (`BG_METRICS_ENABLED`: on in development,
  off in production, unless told) and `Settings.metrics_token` (`BG_METRICS_TOKEN`: a
  `SecretStr`, at least 16 characters), refused when invalid (Q004, Q011).
- **F002-PORT**: `application/metrics.py`: `Metrics` (what the server records),
  `MetricsExposition` (what the endpoint serves), `NO_METRICS` (the null object), `Sample`,
  `PoolLoad` and the closed vocabularies the adapter bounds its labels with (Q002).
- **F003-ADAPTER**: `infrastructure/metrics.py`: `PrometheusMetrics`, over its own
  `CollectorRegistry` with the process, platform and garbage collector collectors; counters
  and histograms for what happens, a collector for what is read at the scrape (Q006).
- **F004-ENDPOINT**: `api/metrics.py`: `metrics_router(exposition, token=)`; the access
  rules of S001 and S002; `/metrics` is a path of the server for the single-page app (Q003).
- **F005-REQUESTS**: `RequestLog` records each request (method, route template, status,
  seconds) once it is done; its request line for `/metrics` is `DEBUG` unless the request
  fails or is refused (Q012).
- **F006-SOCKETS**: `SocketConnection.serve` records the socket open and, in its `finally`,
  closed with its code.
- **F007-COMMANDS**: `HandleTurnCommand` records a command applied or repeated, by action;
  the match socket, the bot socket and the Bot API's REST command record a refusal by error
  code (Q010).
- **F008-BOTS**: a `TimedSeating` wraps each agent the seatings build: it times the
  decision of the agent itself, without an exhibition's pace, and counts the fallback and
  its reason (Q007).
- **F009-POOL**: `PolicyPool.load()` tells how many workers there are, how many decisions
  run and how many wait (Q008).
- **F010-LLM**: `UsageRecorder.record` records each paid call by provider, model and
  outcome, its tokens by kind and its cost.
- **F011-ARENA**: `StartExhibition` records a start, by whether a paid model plays;
  `MatchSession` records an exhibition's end (Q009); the sessions count the exhibitions
  running.
- **F012-SAMPLE**: at each scrape the composition root's sampler reads what is not an
  event: whether the database answers, the live sessions, the exhibitions running, each
  pool's load and the day's spend against the budget (Q006).
- **F013-PROFILE**: the Compose profile, `make observability-up` and `-down`, Prometheus's
  configuration, the alert rules, Grafana's provisioning and one dashboard (Q010, Q013).
- **F014-DOCS**: the operator's page `.knowledge/00-getting-started/05-reading-the-metrics.md`
  and its index entry, `AGENTS.md`, the server README, `architecture.md`.

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-002's layers hold: the application's `metrics.py` imports the
  standard library only; `prometheus_client` is imported by `infrastructure/metrics.py`
  only (an import contract says so).
- **N002-DEPENDENCY**: one runtime dependency, `prometheus-client>=0.26.0,<0.27`: 0.26.0 is
  from 2026-07-24, and 0.27.0 (2026-12-15) is younger than the 14 days the repository
  waits (Q001).
- **N003-NO-SECRET**: no token, cookie, session, address, path or id is a label or a
  value; the token never reaches a line, a `repr` or an error.
- **N004-COST**: a metric that is off costs one call of a null object; a scrape costs a
  ping of the database, which the health check already makes.
- **N005-COVERAGE**: every new module at 100% line and branch coverage; the server's total
  stays above 90%.

**Edge Cases**

- **E001-HOSTILE-METHOD**: a request with a method that is not a standard one counts as
  `other`; a status outside 100 to 599 counts as 0.
- **E002-UNMATCHED**: a path that no route took is the route `unmatched`, one series, never
  the path; the single-page app's files are the route `static`.
- **E003-CLIENT-CLOSE-CODE**: a client may close a socket with any code; the series keep
  the codes the server and WebSocket's registered ones use, and count the rest as `other`.
- **E004-PROBE-FAILS**: a database probe that fails or takes over the health check's
  timeout is `0`; a spend that cannot be read leaves the spend gauges out of that scrape.
- **E005-MEMORY-STORE**: without a database (development) `backgammon_database_up` has
  `storage="memory"` and is 1.
- **E006-NO-BUDGET**: a budget of 0 (the paid models off) has a ratio of 0, so the alert
  does not fire for a model that is switched off on purpose.
- **E007-OTHER-PLATFORM**: the process collector reads `/proc`: on macOS only the platform
  and garbage collector families appear; on Linux, the container, all three.
- **E008-RESTART**: counters restart at 0 with the process; the dashboard and the rules use
  `rate` and `increase`, which handle it.

**Out of Scope**

- Tracing and any hosted service (ADR-018); an alert manager and any notification.
- Authentication of Prometheus's own interface and Grafana's beyond a loopback bind.
- Metrics of the CLIs, the frontend's metrics and the benchmark's use of the histograms
  (BG-75).

## Technical Approach

- `prometheus-client` over a registry of its own (not the process's default one), so that
  two apps in one process (tests) never share a family.
- The recording methods are plain synchronous calls that never block and never raise; the
  adapter does the bounding of every label value, so a caller cannot add a series.
- Everything that is a level, not an event, is read at the scrape by one custom collector
  from a `Sample` the sampler built just before (async: the database probe and the day's
  spend are awaited).

### The metrics

Every name starts with `backgammon_`. Labels are fields of ADR-018's allowed list.

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `backgammon_http_requests_total` | counter | `method`, `route`, `status` | Requests, by route template |
| `backgammon_http_request_duration_seconds` | histogram | `method`, `route` | Request latency |
| `backgammon_sockets_open` | gauge | `kind` (`player`, `watcher`, `bot`) | Open WebSockets |
| `backgammon_socket_closes_total` | counter | `kind`, `code` | Closed sockets, by close code |
| `backgammon_commands_total` | counter | `action`, `outcome` (`applied`, `repeated`) | Commands carried out |
| `backgammon_commands_refused_total` | counter | `error_code` | Commands refused, by the wire's code |
| `backgammon_bot_decision_seconds` | histogram | `bot_id` | One decision of a built-in bot, pace excluded |
| `backgammon_bot_fallbacks_total` | counter | `bot_id`, `reason` | Decisions that a fallback made |
| `backgammon_pool_workers` | gauge | `kind` (`guests`, `arena`) | Worker processes of a pool |
| `backgammon_pool_busy_workers` | gauge | `kind` | Workers running a decision |
| `backgammon_pool_queued_decisions` | gauge | `kind` | Decisions waiting for a worker |
| `backgammon_database_up` | gauge | `storage` | 1 when the database answers |
| `backgammon_match_sessions_active` | gauge | none | Live match sessions |
| `backgammon_arena_exhibitions_running` | gauge | none | Exhibitions in progress here |
| `backgammon_arena_exhibitions_started_total` | counter | `paid` | Exhibitions started |
| `backgammon_arena_exhibitions_finished_total` | counter | none | Exhibitions that ended |
| `backgammon_llm_calls_total` | counter | `provider`, `model`, `outcome` | Paid model calls |
| `backgammon_llm_tokens_total` | counter | `provider`, `model`, `kind` (`input`, `output`, `cache_read`, `cache_write`) | Tokens billed |
| `backgammon_llm_cost_usd_total` | counter | `provider`, `model` | What the calls cost, in US dollars |
| `backgammon_llm_budget_usd` | gauge | none | The day's cap (`BG_LLM_DAILY_BUDGET_USD`) |
| `backgammon_llm_spent_today_usd` | gauge | none | What the UTC day's calls cost so far |
| `backgammon_llm_budget_used_ratio` | gauge | none | Spent over cap; 0 when the cap is 0 |
| `process_*`, `python_*` | | | The process, the platform and the garbage collector |

### Related ADRs

- ADR-018 (the scope, the labels), ADR-002 (layers), ADR-010 (a secret from the
  environment, never an account), ADR-012 (the pool and its fallbacks), ADR-014 (paid
  calls and their budget), ADR-017 (the arena).

### Code Quality Considerations (Coding Standards IDs)

- Y102, Y103, Y104: the port, the adapter, the composition root; PY102: Protocols;
  PY507: the token's error is a settings error; Z200: no Prometheus type in the use cases;
  Z304 and Y406: hostile labels and the hundred matches; PY109: no `Any`.

## Detailed Component Design

| Module | Role |
|---|---|
| `application/metrics.py` | `Metrics`, `MetricsExposition`, `NO_METRICS`, `Sample`, `PoolLoad`, `FALLBACK_REASONS`, `SocketKind` |
| `infrastructure/metrics.py` | `PrometheusMetrics`, the collectors, the label bounds |
| `infrastructure/timed.py` | `TimedAgent`, `TimedSeating` |
| `api/metrics.py` | `metrics_router`, the access rules |
| `api/request_log.py`, `api/connection.py`, `api/bot_connection.py`, `api/bots.py` | recording requests, sockets, refusals |
| `application/handle_turn_command.py`, `match_session.py`, `match_sessions.py`, `exhibitions.py`, `llm_guards.py` | recording commands, exhibitions, paid calls |
| `backgammon_ai/pool.py` | `PolicyPool.load()`, `PoolLoad` |
| `main.py` | the adapter, the sampler, the settings' rules |
| `compose.yaml`, `Makefile`, `observability/` | the profile and its files |

**Public interfaces**

```python
class Metrics(Protocol):
    def request(
        self, *, method: str, route: str, status: int, seconds: float
    ) -> None: ...
    def socket_opened(self, kind: SocketKind) -> None: ...
    def socket_closed(self, kind: SocketKind, code: int) -> None: ...
    def command_applied(self, action: str, *, repeated: bool) -> None: ...
    def command_refused(self, error_code: str) -> None: ...
    def bot_decided(
        self, bot_id: str, seconds: float, *, fallback: str | None
    ) -> None: ...
    def llm_call(self, usage: LlmUsage) -> None: ...
    def exhibition_started(self, *, paid: bool) -> None: ...
    def exhibition_finished(self) -> None: ...


class MetricsExposition(Protocol):
    content_type: str

    async def render(self) -> bytes: ...
```

## Data Model

None: nothing is stored. No wire or REST contract changes (`/metrics` is outside the OpenAPI
document, so `contracts/openapi.json` is unchanged).

## Testing Strategy

- **U001**: the settings (`test_metrics_settings.py`): the default by environment, the
  token's length, the refusal without a token in production, the `repr`.
- **U002**: the adapter (`test_metrics_adapter.py`): each recording method, the bounds
  (hostile method, status, code, bot, model, reason), the sampled gauges, a failing probe,
  the exposition's text and content type, two registries apart.
- **U003**: the pool's load (`backend/ai/tests/test_pool.py`).
- **U004**: the instrumentation with a recording fake (`test_metrics_recording.py`):
  commands, sessions, exhibitions, paid calls, the timed agent.
- **U005**: the endpoint's access rules (`test_api_metrics.py`): off is 404 (and not the
  app's page), a missing, wrong or cookie-only request is 401, the right token is 200, a
  development server without a token is open, the token is compared in constant time.
- **I001**: a scenario (`test_metrics_scenarios.py`): play a match against a bot, make a
  Claude call with the fake client and run an exhibition, then read `/metrics` and find
  each family.
- **I002**: the bound (`test_metrics_cardinality.py`): a hundred matches do not grow the
  series; the series of one match are those of two.
- **I003**: the drift test (`test_observability_files.py`): the YAML and JSON parse, the
  profile's shape (loopback ports, pinned tags, the profile name), every metric named by
  the dashboard and the rules is in the registry, the deadlines in the rules are the
  settings' defaults.
- **Manual**: `BG_ENV=development BG_METRICS_ENABLED=true` on port 8174, a few moves
  against Random, then `/metrics`. Not run: `promtool` and the profile itself (Docker is
  off); recorded as deviations.

## Risk Assessment

- **R001-CARDINALITY**: a label that a client chooses. Mitigated by the adapter's bounds
  and the test of a hundred matches.
- **R002-EXPOSURE**: the endpoint shows internals. Off by default in production, a secret
  token when on, a loopback bind in Compose, and the docs say not to publish it.
- **R003-DRIFT**: the dashboard and the rules name a metric the code renamed. Mitigated by
  the drift test.
- **R004-UNTESTED-PROFILE**: the profile, Prometheus's configuration and the dashboard
  were never run (Docker is off). Mitigated by the parse and shape tests and by the
  metrics' own manual run; the first `make observability-up` is the owner's check.

## Open Questions

### Q001-LIBRARY

Hand-write the text format, or take `prometheus-client`? **Decision:** take it. A text
writer with histograms, escaping and the process collector is about 150 lines to get
right; the library is small, pure Python and the reference. The 0.26 line, since 0.27.0 is
younger than 14 days.

### Q002-PORT

**Decision:** two Protocols in the application, a recording one and an exposition one,
and a null object, `NO_METRICS`, as the default of every collaborator that records, so a
test or a server with metrics off passes nothing. The delivery layer records through the
same port (requests, sockets), since the application layer is where ports live.

### Q003-ACCESS

Which refusal, 404 or 401? **Decision:** off is 404 (the route does not exist, as far as
a scan can tell). On and refused is 401 with `WWW-Authenticate: Bearer`: Prometheus shows
the reason, an operator who forgot the token finds out at once, and the answer is the
same for a missing token, a wrong one and a cookie (a cookie is never read). The error is
the API's `ErrorResponse` with the code `NOT_AUTHENTICATED`, which the request line
carries.

### Q004-DEFAULT-AND-TOKEN-RULE

**Decision:** `BG_METRICS_ENABLED` defaults to true in development and false in
production (Compose follows `BG_ENV`, so on in its development default). A token that is
set is always required; without one, development is open and production refuses to start
(`SettingsError` naming `BG_METRICS_TOKEN`), so an exposed endpoint is never open by
forgetting.

### Q005-BOUNDS-IN-THE-ADAPTER

**Decision:** the adapter, not each caller, bounds every label whose values a client or a
provider could influence: the method, the status, the close code, the bot, the model, the
fallback reason; the rest come from closed unions of the code (the actions, the error
codes, the outcomes). A value outside the set is `other` (or `external` for a bot).

### Q006-SAMPLED-GAUGES

How are levels read? **Decision:** a custom collector over the last `Sample`; the endpoint
awaits the sampler, then renders. A reading that failed is left out of that scrape rather
than kept stale. The sampler is built by the composition root, which knows the pools, the
sessions, the database and the budget; the adapter knows none of them.

### Q007-BOT-TIME-AT-THE-AGENT

BG-73's `bot.decided` duration includes an exhibition's pace. **Decision:** the histogram
is the agent's own time: a `TimedSeating` wraps the agents inside the pace, measures
`decide`, and re-reports the fallbacks it saw, so the session's log line is unchanged and
the paced seat still has its minimum.

### Q008-POOL-LOAD

**Decision:** `PolicyPool` counts the decisions in flight (submitted and not yet answered
or dropped); `load()` returns the workers, `min(in flight, workers)` busy and the rest
queued. It is a count of the pool's own, not the executor's private queue.

### Q009-EXHIBITION-LIFECYCLE

**Decision:** started where the use case writes the match; finished where the session
adopts the state that ends an exhibition (once, on the transition); running read from the
live sessions, so a restart's resumed exhibition counts and a dead one does not.

### Q010-REFUSALS-WHERE-THE-CODE-IS-KNOWN

**Decision:** at the three places that map an error to the wire's code for a command:
the match socket, the bot socket and the Bot API's REST command (BG-73 Q010). The other
REST refusals are in `backgammon_http_requests_total` by status.

### Q011-TOKEN-LENGTH

**Decision:** at least 16 characters, as one `openssl rand -hex 16` gives; a shorter one
is refused, the message naming the variable and never the value.

### Q012-QUIET-ENDPOINT

**Decision:** the scrape is a probe: `/metrics` joins the quiet routes (`DEBUG`), and a
quiet route's line is `INFO` when the request is refused (status 400 or more), so a wrong
token is visible and a healthy scrape every 15 seconds is not.

### Q013-PROFILE

**Decision:** services in `compose.yaml` under `profiles: [observability]`; `make
observability-up` runs `docker compose --profile observability up --detach --wait` for
the whole stack, and `observability-down` stops and removes the two services only.
Prometheus `v3.16.0` (2026-11-05) and Grafana `13.3.3` (2026-12-08), both older than 14
days, on `127.0.0.1:9090` and `127.0.0.1:3300` (`BG_PROMETHEUS_PORT`,
`BG_GRAFANA_PORT`). Prometheus scrapes `app:8000/metrics` every 15 seconds without a token
(the stack is development); a production-mode stack adds `authorization` to the scrape
config, which the page shows. Grafana is the unmodified image, anonymous as a Viewer on the
loopback; none of its code is in the repository, only the dashboard's JSON (AGPL, from the
ticket).

### Q014-DRIFT-TEST

**Decision:** the test tokenises each PromQL expression (strings, label matchers and
numbers removed), allows PromQL's own words and `up`, and requires every other identifier
to be a sample name of the registry (a counter's `_total`, a histogram's `_bucket`, `_sum`
and `_count`). Recording rules are not used, so every name is a raw metric.
