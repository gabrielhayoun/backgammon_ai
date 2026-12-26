# Spec: Structured logs with request, match and command correlation (ADR-018)

**File:** `.knowledge/artifacts/tickets/BG-73/spec.md`
**Task ID:** BG-73
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-73-structured-logs`, uncommitted, on `main` at
be8f612)

---

## Overview

- **Summary.** Make the server's logs something an operator can search (FR-606, NFR
  Observability): every line is one event with a stable name and stable fields, carries the
  request, socket connection, match and command that it belongs to, and never holds a
  secret. ADR-018 records the whole observability scope, so BG-74's metrics and the optional
  dashboard follow from it.
- **Problem.** The server logged with ad-hoc free-text calls, nothing configured the root
  logger (so no `INFO` line was ever shown), no line had an id, and the one request log was
  uvicorn's, with the path and the query string.
- **Goals.** One JSON line per event; one id chain from a socket's frame to the event's
  append; one request line per request; a redactor and a canary test that show no secret
  reaches a line; an operator's page; no new dependency.

## Success Criteria

- **S001-ADR**: ADR-018 is accepted and listed in the ADR list of `architecture.md`; it
  records the scope (JSON logs, Prometheus metrics later, an optional dashboard and alert
  rules; no tracing, nothing hosted), the field names, the label-cardinality rule for BG-74
  and the rule that no secret is logged.
- **S002-SETTINGS**: `BG_LOG_FORMAT` (`json` by default in production, `text` in
  development) and `BG_LOG_LEVEL` (`INFO`) are settings, in any case, refused when invalid.
- **S003-LINE**: a JSON line has `time` (UTC, ISO 8601), `level`, `logger`, `event`,
  `message` and the correlation ids that apply; an exception adds `exc_type` and
  `exception`; a line is one line.
- **S004-IDS**: `X-Request-ID` is accepted when well formed, otherwise generated, and
  echoed; a socket gets a connection id; one command's lines (`socket.connected`,
  `command.applied`, `socket.closed`) share the connection, match and command ids.
- **S005-COVERED**: each request (method, route template, status, duration, error code),
  socket connects, closes and close codes, commands applied, refused and repeated, each bot
  decision (bot, time, fallback), the sweeper, the arena, each paid call (outcome, tokens)
  and every error once, at the boundary, are logged.
- **S006-ONCE**: uvicorn's access log is off in `make api`, the Dockerfile's commands and
  in code; a request is logged once; an unhandled exception is logged once.
- **S007-VOLUME**: a quiet server writes only start-up lines and a connect and a close for
  each socket; a replay or a catch-up writes no line per event.
- **S008-CANARIES**: planted canaries for a session cookie, a bot Bearer token,
  `BG_ANTHROPIC_API_KEY`, `BG_OPENAI_API_KEY` and a database URL's password are in no line
  of a scenario over the REST API, a match's socket, the Bot API and a failing database, in
  either format; the reprs of settings and tokens hide their secrets.
- **S009-DOCS**: the operator's page lists the events and fields and the `jq` recipes;
  `AGENTS.md` and the server README document the settings; a test keeps the page, the event
  set and the code in step.
- **S010-VALIDATED**: `make check`, `make docs` and `pre-commit` on the changed files pass.

## Requirements Analysis

**Functional Requirements**

- **F001-SETTINGS**: `Settings.log_format` and `Settings.log_level`; the format defaults by
  `BG_ENV`.
- **F002-VOCABULARY**: `application/logs.py`: `EventName` (a closed `Literal`),
  `EventFields` (a `TypedDict`), `event(name, **fields)` building a call's `extra`, and the
  correlation context (`Correlation`, `bind`, `bind_correlation`, `fresh`, `current`) (Q002).
- **F003-HANDLER**: `infrastructure/logs.py`: `JsonFormatter`, `TextFormatter`, `Redactor`,
  `secrets_of` and `configure_logging`, which installs one handler on the root logger,
  brings uvicorn's loggers under it and keeps HTTP libraries at `WARNING`.
- **F004-REQUEST-LOG**: `api/request_log.py`: `RequestLog`, a plain ASGI layer outside
  Starlette's error middleware: request id (Q003), connection id, the request line, the
  one log of an unhandled exception (Q004).
- **F005-COMMAND-IDS**: `HandleTurnCommand` binds the match and command ids and logs
  `command.applied` and `command.repeated`; the sockets log `command.refused` and
  `command.failed` with the error code; a `MatchSession` keeps the sender's correlation in
  each submission and binds it again around the use case (Q005).
- **F006-SOCKETS**: `SocketConnection.serve` writes `socket.connected` and `socket.closed`
  (code, who ended it) even when the task is cancelled (Q012); admission refusals write
  `socket.refused`; a slow client `socket.slow`.
- **F007-BOTS**: `MatchSession._ask` logs `bot.decided` (bot, duration, action, whether the
  fallback played and why) from a fresh correlation; the agents that fall back report why
  through `backgammon_ai.fallbacks` (Q006).
- **F008-LLM**: `UsageRecorder.record` logs `llm.call` (provider, model, effort, outcome,
  cost, duration, tokens); `MeteredSeat` and `StandbySeat` report their fallbacks.
- **F009-EXISTING**: every ad-hoc logging call of the server has an event and its
  fields, with its message kept.
- **F010-UVICORN**: `--no-access-log` in `make api` and the Dockerfile's two commands;
  `BG_LOG_FORMAT` and `BG_LOG_LEVEL` pass through `compose.yaml` (`json` by default).
- **F011-DOCS**: ADR-018, the operator's page `.knowledge/00-getting-started/
  04-reading-the-logs.md`, `AGENTS.md`, the server README, `architecture.md`.

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-002's layers hold: the application's `logs.py` imports only the
  standard library; the handler is imported by the composition root only; the delivery layer
  mints no id (Q013).
- **N002-NO-DEPENDENCY**: no package is added (Q001).
- **N003-NO-SECRET**: no credential, body, query string, prompt or answer in any line.
- **N004-COVERAGE**: every new module at 100% line and branch coverage; the server's total
  stays above 90%.

**Edge Cases**

- **E001-MALFORMED-ID**: an `X-Request-ID` with spaces, a newline, a bad length or other
  characters is replaced, never echoed.
- **E002-UNMATCHED**: a path that no route took is logged as route `unmatched`; its path is
  not in the line.
- **E003-CANCELLED-SOCKET**: a connection that the server cancels still writes its
  `socket.closed` line, with code 1006 and reason `cancelled`.
- **E004-BOT-OWN-COMMANDS**: a bot's decision, and the command the session sends as the
  bot, carry the match id and a command id but no request or connection id.
- **E005-FOREIGN-LINE**: a line from a library or `backgammon_ai` has the event `log`; the
  formatter keeps only the contract's fields, with scalar values.
- **E006-LEAK-BY-ERROR**: an exception whose message quotes a secret (a driver's error with
  the URL) is masked in the message, the fields and the traceback.
- **E007-LATE-LINE**: the formatter reads the correlation when it formats, in the task
  that logs, so a line logged from a callback still has the ids of its task.

**Out of Scope**

- Metrics, the dashboard and alert rules (BG-74); tracing; any hosted service.
- Logging of the CLIs (`backgammon-bots`, `backgammon-guests`), which print to the standard
  output.
- Rotating, shipping or retaining logs: the container runtime's.

## Technical Approach

- The standard library's `logging`, one formatter class pair, `contextvars` (Q001).
- A line's event and fields travel in the record's `extra` (`event`, `fields`); the
  correlation is read from the context at format time.
- The request layer wraps the whole middleware stack (a `FastAPI` subclass overriding
  `build_middleware_stack`), so it sees the 500 that Starlette's error middleware sends.

### Related ADRs

- ADR-018 (this ticket), ADR-002 (layers), ADR-005 (one writer per match), ADR-010 (secrets
  and ids), ADR-012 (fallbacks), ADR-014 (paid calls).

### Code Quality Considerations (Coding Standards IDs)

- Y102, Y103: concerns separated and dependencies passed; PY510: an error once, where it is
  handled; PY507; Z113: no dependency; Z200: no HTTP id threaded through the use cases;
  Z304 and Y406: canaries and scenarios; PY109: no `Any`; PY107: the closed `Literal`.

## Detailed Component Design

| Module | Role |
|---|---|
| `application/logs.py` | `EventName`, `EventFields`, `event()`, `Correlation`, `bind`, `bind_correlation`, `fresh`, `current` |
| `infrastructure/logs.py` | `JsonFormatter`, `TextFormatter`, `Redactor`, `secrets_of`, `configure_logging` |
| `api/request_log.py` | `RequestLog`, `accepted_request_id`, `sequential_ids`, `QUIET_ROUTES` |
| `api/app.py` | `_ObservedApi`, `create_api(correlation_ids=)` |
| `api/errors.py` | leaves the error code on the request for the request line |
| `api/connection.py`, `bot_connection.py`, `channels.py`, `bot_channels.py`, `origins.py` | socket events, command refusals, origin refusals |
| `application/handle_turn_command.py`, `match_session.py`, `match_sessions.py`, `llm_guards.py`, `exhibitions.py`, `bot_decisions.py` | command, bot, sweep, paid-call and arena events |
| `infrastructure/llm.py`, `catalogue.py`, `ratings.py`, `analysis.py`, `commentary.py` | their events; fallback reports |
| `main.py` | `configure_logging` for the process's own environment; start-up events; `RandomIdSource.new_correlation_id` |
| `backgammon_ai/fallbacks.py` | `watching_fallbacks`, `report_fallback` |

**Public interfaces**

```python
def event(name: EventName, **fields: Unpack[EventFields]) -> dict[str, object]: ...


def configure_logging(
    settings: Settings, *, environ=None, stream=None
) -> logging.Handler: ...


class RequestLog:
    def __init__(self, app: ASGIApp, *, new_id: IdFactory) -> None: ...


def report_fallback(reason: str) -> None: ...
```

## Data Model

None: nothing is stored, and no wire or REST contract changes (`contracts/openapi.json` is
unchanged; `X-Request-ID` is a header, not a schema).

## Testing Strategy

- **U001**: the vocabulary and the context (`test_logs.py`): events, concurrent tasks'
  isolation, inheritance, `fresh`, restoration after a failure.
- **U002**: the formatters on every level and with an exception, one line, dropped fields,
  text quoting and injection; the redactor and `secrets_of`; `configure_logging`
  (replacement, level, uvicorn, quiet libraries); the settings and their reprs.
- **U003**: the request id's validation and the id factory (`test_request_log.py`).
- **U004**: `backgammon_ai.fallbacks` and the agents' reports (`test_fallbacks.py`,
  `test_policy_agent.py`, `test_llm_agent.py`).
- **I001**: scenarios over the test client (`test_logs_scenarios.py`): the request line
  once, the echoed id, unmatched and templated routes, a probe at `DEBUG`, a failure once;
  one command's ids; a repeated and a refused command; a bot's decisions; the fallback's
  reason; volume; start-up.
- **I002**: the canary scan in both formats over the REST API, a socket, the Bot API and an
  unreachable database; the reprs.
- **I003**: a contract test: the events used in the code, the events declared and the
  operator's page agree; every logging call of the server names an event.
- **Manual**: `make api`-style run on port 8173 with `BG_LOG_FORMAT=json`; create a guest,
  start a match, play a turn over a socket, read the lines with `jq`.

## Risk Assessment

- **R001-DUPLICATE**: uvicorn logs the same request or exception again. Mitigated by
  `--no-access-log`, by the code that disables its access logger and drops its
  access-like lines, and by the request layer swallowing the exception it logged (Q004).
- **R002-SECRET**: a secret is logged by a library's message. Mitigated by the redactor
  (literal values and shapes) and the canary test.
- **R003-VOLUME**: a line per command and decision on a busy arena. Bounded by the pace
  (`BG_ARENA_PACE`) and the arena's limits; documented in the operator's page.
- **R004-DRIFT**: the vocabulary and its page drift. A test compares them.

## Open Questions

### Q001-STDLIB

Which logging stack? **Decision:** the standard library, with a formatter and context
variables of about 300 lines; no `structlog` or `python-json-logger`.

### Q002-EVENT-VOCABULARY

How does a call say its event? **Decision:** `extra=event("area.what", field=...)`: a
closed `Literal` of names and a `TypedDict` of fields, checked by `mypy --strict`; the
record holds `event` and `fields`; the formatter keeps only the contract's fields.

### Q003-REQUEST-ID-FORMAT

What is well formed? **Decision:** 8 to 64 characters of letters, digits, `.`, `_` and `-`,
starting with a letter or a digit (a UUID, a ULID, a hex string); anything else is replaced
by 16 random hex digits. A new id is never derived from the bad one.

### Q004-OUTERMOST-LAYER

Where does the request layer sit? **Decision:** outside Starlette's error middleware (a
`FastAPI` subclass wraps `build_middleware_stack`), so it sees the 500 and logs the
exception once. It does not raise it on after the response is sent, so uvicorn does not
log it again; a test client no longer raises an unhandled exception, and the existing test
that expected it now checks the 500 and the one line.

### Q005-SESSION-CARRIES-CORRELATION

How do the ids cross the match session's queue? **Decision:** each `_Submission` keeps the
sender's `Correlation`, and `MatchSession._run` binds it around `_process`. A session's own
commands and its bots' decisions start from the match id only (`fresh`).

### Q006-FALLBACK-CHANNEL

How does the session know that a bot's fallback played, without changing `Decision`?
**Decision:** a context-variable side channel in `backgammon_ai.fallbacks`: the session
opens `watching_fallbacks()` around `decide`, and `PolicyAgent`, `ClaudeAgent`,
`MeteredSeat` and `StandbySeat` call `report_fallback(reason)`; it costs nothing when nobody
watches. BG-74 can count fallbacks by reason from it.

### Q007-PROCESS-ENVIRONMENT-ONLY

Who configures the logs? **Decision:** `create_app()` without an `environ` (the process's
own, as uvicorn calls it). A caller that passes its own (tests, `export-contracts`) keeps
its logging; a conftest fixture restores the loggers a test changed.

### Q008-PROBES-AT-DEBUG

Does the health check write a line every ten seconds? **Decision:** its request line is
`DEBUG` (`QUIET_ROUTES`) unless it fails (5xx is `WARNING`).

### Q009-REDACTOR

**Decision:** a last net on the formatted message, fields and traceback: literal secrets
of the process (the database URL and password, every variable named `*API_KEY`, `*_TOKEN`,
`*_SECRET`, `*PASSWORD`; at least six characters) and shapes (`bgb_` tokens, `Bearer`
values, `bg_session=`, `sk-` keys, a URL's password).

### Q010-REFUSALS-AT-THE-BOUNDARY

Where is a refused command logged, with its error code? **Decision:** where the code is
known: the match socket and the bot socket (`command.refused`). The Bot API's REST commands
and every other REST refusal carry the code on their request line (`error_code`).

### Q011-UVICORN-LINES

**Decision:** `--no-access-log` where uvicorn starts, `uvicorn.access` disabled in code,
and the access-like lines that uvicorn writes at `INFO` for a WebSocket (they carry the
query string) and its `connection open/closed` lines dropped by a filter; its other lines
(start-up, shutdown) come through the same handler.

### Q012-CLOSE-ON-CANCEL

What does `socket.closed` say when the server cancels the connection? **Decision:** it is
written in a `finally`, with code 1006 and reason `cancelled`.

### Q013-ID-FACTORY

The delivery layer may not draw random numbers or make ids (ADR-002's contract).
**Decision:** `create_api(correlation_ids=)` takes a factory; the composition root passes
`RandomIdSource().new_correlation_id`, and tests get counting ids.
