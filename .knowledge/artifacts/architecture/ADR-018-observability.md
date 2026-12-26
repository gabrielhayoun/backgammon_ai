# ADR-018: Observability: structured logs, then metrics, nothing hosted

**Status**: Accepted

**Date**: 2026-12-26

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (the layers: the logging context lives in the application, the handler in infrastructure, the request line in the delivery layer), [ADR-005](ADR-005-real-time-protocol.md) (one instance, one writer per match: the ids that already travel with commands), [ADR-010](ADR-010-guest-only-identity.md) (session ids and bot tokens are secrets; a guest's user id is not), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (the fallback a bot's decision reports), [ADR-014](ADR-014-claude-opponent-and-cost-controls.md) (paid calls and their guards), [ADR-017](ADR-017-live-arena-and-watch-only-connections.md) (the arena and its watchers)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-73/spec.md`, `.knowledge/artifacts/tickets/BG-73/plan.md`; the metrics that follow are BG-74's

## Context

Until M6 the server logged with ad-hoc `logging` calls: free text, no ids, and, because nothing configured the root logger, no line below `WARNING` ever reached the operator. A line could not say which request, socket, match or command it belonged to, so a bug in one match could not be followed across the socket, the match session's queue and the store. Three more things push for a decision now:

- **BG-74 needs a vocabulary.** Metrics, a dashboard and alert rules name the same things as the logs (routes, close codes, error codes, bots, models). Two vocabularies would drift.
- **The server runs secrets.** Session cookies, bot Bearer tokens, API keys and a database URL with a password all pass through code that logs. A log is the easiest place to leak them.
- **There is no money for hosted tooling.** The project is solo and free: no log service, no tracing vendor, no paging.

## Decision

1. **Scope.** Observability here is, in this order:
   - **structured JSON logs**, correlated by request, connection, match and command (BG-73, this ADR);
   - **Prometheus-format metrics**, off by default (BG-74);
   - **an optional Compose profile** with Prometheus, one Grafana dashboard and alert rules, all kept in the repository (BG-74).

   **Not covered:** distributed tracing (one process, no hops: a request id and a command id are the trace) and any hosted service (logs go to the standard error stream and are read with `docker compose logs`, `jq` and a terminal).
2. **The standard library, no new dependency.** A small `logging.Formatter` writes the JSON, and `contextvars` carry the ids. `structlog` and `python-json-logger` were weighed and not taken: the server needs one formatter, one context and one helper, about 300 lines in all, and a typed vocabulary that a third-party processor chain would not give.
3. **The line.**
   - `BG_LOG_FORMAT` is `json` (the default in production) or `text` (the default in development); `BG_LOG_LEVEL` is `INFO` by default.
   - A JSON line is one object on one line: `time` (UTC, ISO 8601, milliseconds, `Z`), `level`, `logger`, `event`, `message`, then the correlation ids that apply, then the event's fields, then `exc_type` and `exception` (the traceback as one string) for an error. A key that does not apply is left out, never `null`.
   - Only the process's own environment configures the logs (`create_app()` without an `environ`): a test or a tool that passes its own keeps its logging.
4. **Stable names, checked by the type checker.**
   - `event` is `<area>.<what>` from a closed `Literal` (`EventName`), and the fields are a `TypedDict` (`EventFields`): `event("command.refused", user_id=..., error_code=...)` builds a call's `extra`, and an unknown event or field name fails `mypy --strict`. A test keeps the set, the code and the operator's page (`.knowledge/00-getting-started/04-reading-the-logs.md`) in step, and another checks that no logging call of the server lacks an event.
   - A line from a library, or from the `backgammon_ai` package, has the event `log`; the formatter keeps only the fields that the contract names, with scalar values.
   - The field names never change meaning; a new event may add a field. The correlation ids are `request_id`, `connection_id`, `match_id` and `command_id`.
5. **Correlation by context.**
   - **Request id:** the first layer of the app (outside Starlette's error middleware) accepts `X-Request-ID` when it is 8 to 64 letters, digits, dots, underscores or hyphens, starting with a letter or a digit, makes 16 random hex digits otherwise, and echoes it in the response.
   - **Connection id:** each WebSocket gets one in the same layer.
   - **Match and command ids** are set where the use case runs. Where a match's socket is served and where a command is carried out (`HandleTurnCommand`) bind `match_id` and `command_id`.
   - **Across the session's queue.** A match session carries out a command in a task of its own, so a context variable would not follow it. Each submission keeps the sender's correlation, and the session binds it again around the use case: one command's lines share their ids from the socket's frame to the event's append. A bot's decision starts from nothing but its match, so that a human's command that set the match going is not its sender.
6. **One request line, and errors once.**
   - The same layer writes `http.request` when the response is done: the method, the route *template*, the status, the duration and, for a refusal, the error code; never a query string, a path that no route took, a header or a body. uvicorn's access log is off (`--no-access-log` in `make api` and the Dockerfile, and in code), together with its access-like lines for a WebSocket, so each request is logged once.
   - An exception that nothing handled is logged there once, with its traceback and the request's ids (PY510), and the request is answered with the 500 that the error handlers sent: it is not raised on to uvicorn, which would log it again. An error that a boundary handles (a use case's failure, a socket's task) is logged where it is handled, and never again as it travels.
7. **Levels and volume.** `INFO` is what happened, `WARNING` what the operator may want to fix, `ERROR` what failed. A quiet server writes its start-up lines and a connect and a close for each socket; play adds a line for each command and each bot decision, which a person or the arena's pace limits; nothing writes a line for each event of a match, a replay or a catch-up. The request line of a probe (`/api/v1/health`) is `DEBUG` unless it fails; BG-74's metrics endpoint follows the same rule. Libraries that log a line for each call stay at `WARNING`.
8. **No secret is ever logged.**
   - **By construction:** a line carries ids, never a credential. Session ids and bot tokens are secrets and are never an id, a field or a message; a guest's `user_id` is the most a line says about who acts. Cookies, `Authorization` headers, bodies, query strings, prompts and model answers are never logged. Reprs of values that hold a secret hide it (`SessionGrant`, `NewToken`, `IssuedToken`, `BotToken`, the settings' `SecretStr`).
   - **As a net:** the handler's redactor masks the literal secrets that the process holds (the database URL and its password, every `*_API_KEY`, `*_TOKEN`, `*_SECRET` and `*_PASSWORD` variable) and what a secret looks like (`bgb_` tokens, `Bearer` values, the session cookie, API keys, a URL's password), in the message, the fields and the traceback, in both formats.
   - **Tested, not promised:** a scenario plants a canary for the session cookie, a bot token, `BG_ANTHROPIC_API_KEY`, `BG_OPENAI_API_KEY` and a database URL's password, drives the REST API, a match's socket, the Bot API and a failing database, makes an exception quote the secrets, and asserts that no canary is in any line of either format.
9. **Label cardinality, for BG-74.** A metric label takes its values from a set that the code bounds. The fields of the contract divide in two:
   - **May be labels:** `method`, `route` (the template, never the path), `status`, `error_code`, `kind`, `code`, `action`, `reason`, `outcome`, `provider`, `model`, `fallback`, `paid`, `storage`, and `bot_id` for a built-in bot of the catalogue only (an outside bot is one label value, `external`).
   - **Never labels:** `request_id`, `connection_id`, `match_id`, `command_id`, `user_id`, `white`, `black`, `turn_id`, `origin`, `path`, any session, token, address or other value a client chooses. They stay in logs, where a line per event costs nothing in series.

   BG-74's test creates a hundred matches and shows that the number of series does not grow.
10. **Where the parts live (ADR-002).** The ids, the event names and the `event()` helper are in `application/logs.py` (stdlib only, so that every layer may use it); the formatters, the redactor and `configure_logging` are in `infrastructure/logs.py`, which only the composition root imports; the request line, the request id and the connection id are in `api/request_log.py`, which gets its id factory from the composition root, since the delivery layer mints no ids. The agents that fall back report why on a side channel of the `backgammon_ai` package (`report_fallback`), which the match session reads to log whether the fallback played.

## Rationale

- **The logs are the first and cheapest signal.** They need no server, no scrape and no dashboard, and a reviewer can read them from `docker compose logs`. Metrics (BG-74) answer "how often"; the logs answer "what happened to this match".
- **Ids by context, not by argument.** Threading a request id through every use case would put an HTTP concern in the application. A context variable keeps the use cases free of it, and the one place where a task boundary cuts the chain, the session's queue, carries the ids explicitly.
- **A closed vocabulary.** An operator and a dashboard can rely on names that the compiler checks; a free-text log cannot be alerted on.
- **The request line outside the error middleware.** It is the only layer that sees the answer of a failure and can log the exception with the request's ids once, instead of leaving it to the server's own log.
- **A net under the rule.** Nobody logs a credential on purpose; a driver's error message that quotes a URL is how it happens. The redactor makes that case safe, and the canary test keeps it so.

Alternatives considered:

- **`structlog` or `python-json-logger`:** rejected; a dependency for a formatter and a context of this size, and neither gives a typed vocabulary.
- **OpenTelemetry tracing and a collector:** rejected; one process has no hops to trace, and a collector is something to run and pay for.
- **uvicorn's access log, formatted as JSON:** rejected; it logs the path and the query string, knows neither the route template nor the error code, and sits outside the request's ids.
- **A hosted log or metrics service:** rejected; no money, and no need at this scale.
- **A line for each event of a match:** rejected; the event store already is that record, and a replay or a catch-up would write hundreds of lines.

## Consequences

### Positive

- One request, one socket, one match or one command is followed across the server with one `jq` filter.
- BG-74 names its metrics and labels from this vocabulary, and the alert rules can be checked against it.
- A leaked secret has to get past the construction rules, the reprs and the redactor, and a test that plants canaries fails when it does.

### Negative

- Every logging call of the server carries an `event`, and adding an event means editing the `Literal`, the operator's page and the test that compares them.
- An unhandled exception no longer reaches uvicorn: a test client does not raise it, and the 500 and the log line are all that show it.
- The redactor works on text: a secret that a library transforms (encodes, truncates) before it logs is outside its reach.

### Neutral

- The CLIs (`backgammon-bots`, `backgammon-guests`) keep writing to the standard output; only the server's process is configured.
- The duration of a bot's decision includes an exhibition's pace; BG-74 times the agent itself.

## Related Guidelines

**Guidelines (Y###) - what to follow:**
- **Y102-SEPARATION-OF-CONCERNS**: the request, the socket and the log's format stay in the delivery layer and the adapters; the use cases know only the context's ids.
- **Y103-DEPENDENCY-INJECTION**: the composition root configures the logs and hands the delivery layer its id factory; nothing creates them inside.
- **PY510-LOGGING-EXCEPTIONS**: an error is logged with its context, once, where it is handled.
- **PY507-CUSTOM-EXCEPTIONS**: the failures keep their own exception types; the line says the type, never a secret.
- **Y406-INTEGRATION-TESTS**: the scenarios drive the real app and read the real lines.
- **Z113-SPECULATIVE-GENERALITY**: no logging dependency until it earns its place.

**Anti-patterns (Z###) - what to avoid:**
- **Z200-LEAKY-ABSTRACTION**: an HTTP request id passed as an argument through every use case would leak the delivery layer into the application.
- **Z304-MISSING-EDGE-CASES**: "no secret is logged" is tested with planted canaries, in both formats, including the failure path.

## References

- `.knowledge/00-getting-started/04-reading-the-logs.md`: the operator's page, with every event and field.
- `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-06-SHIP.md`: BG-73 and BG-74.
