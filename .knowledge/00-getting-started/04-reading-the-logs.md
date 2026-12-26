# Reading the Logs

What the server writes to its log and how to read it: the two formats, the settings that choose them, the ids that tie the lines of one request, socket, match or command together, how to filter with `jq`, and the events and fields a line can carry. The decision behind it is ADR-018 (`.knowledge/artifacts/architecture/ADR-018-observability.md`).

## The format

The server writes one line for each event to its standard error stream.

| Setting | Values | Default |
|---|---|---|
| `BG_LOG_FORMAT` | `json`, `text` | `json` in production, `text` when `BG_ENV=development` |
| `BG_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |

In **JSON** each line is one object, so a line never holds a newline: a traceback is one string in `exception`. Every line has these keys:

| Key | Meaning |
|---|---|
| `time` | UTC, ISO 8601, in milliseconds, such as `2026-12-26T09:41:07.512Z` |
| `level` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` |
| `logger` | The Python logger, which is the module that wrote the line |
| `event` | A stable name, such as `command.applied` (see "The events"); `log` for a line a library or the `backgammon_ai` package wrote |
| `message` | A sentence for a person; never parse it, read the fields |

After them come the **correlation ids** that apply, then the **fields** of the event, and for an error `exc_type` and `exception`. An id or field that does not apply to a line is left out, never `null`.

In **text** the same content is one readable line, `time LEVEL logger message key=value ...`, with a traceback after it. It is for a developer's terminal; use JSON for anything a program reads.

What a line never holds: a query string, a request or response body, a prompt or an answer of a model, a cookie, a token or a key. A guest's `user_id` is the most that a line says about who acts. As a last net, the handler masks the secrets the process holds (the database URL and its password, every `*_API_KEY`, `*_TOKEN`, `*_SECRET` and `*_PASSWORD` variable) and what a secret looks like (a bot token, a `Bearer` value, the session cookie, an API key, a URL's password) with `[redacted]`.

## The ids

| Id | Set by | Tells you |
|---|---|---|
| `request_id` | The request's first layer: the client's `X-Request-ID` when it is 8 to 64 letters, digits, dots, underscores or hyphens, otherwise 16 random hex digits. It is echoed in the response's `X-Request-ID` header | Every line of one HTTP request |
| `connection_id` | The first layer of a WebSocket, a new one for each connection | Every line of one socket, and of the commands it sent |
| `match_id` | Where a match's socket is served, and where a command is carried out | Every line of one match in that scope |
| `command_id` | Where a command is sent and carried out; it is the `cmd_id` of the command | The lines of one command |

One command's lines share their ids from the socket's frame to the event's append: the match session carries the sender's ids across its queue, so `command.applied` has the `connection_id` of the socket that sent the command. A bot's own decision and the command it sends start from nothing but the `match_id`, since no request or socket sent them.

## Reading them

In development the logs go to the terminal, so pipe the standard error stream:

```bash
BG_LOG_FORMAT=json make api 2>&1 | jq -R 'fromjson? | select(.event == "http.request")'
```

`-R 'fromjson?'` skips any line that is not JSON, such as the reloader's. In the Compose stack the app logs JSON by default (`BG_LOG_FORMAT` changes it):

```bash
docker compose logs --no-log-prefix app | jq -R 'fromjson?'                          # everything
docker compose logs --no-log-prefix app | jq -R 'fromjson? | select(.level == "ERROR")'
docker compose logs --no-log-prefix app | jq -R 'fromjson? | select(.match_id == "MATCH-ID")'
docker compose logs --no-log-prefix app | jq -R 'fromjson? | select(.event == "bot.decided" and .fallback)'
docker compose logs --no-log-prefix app | jq -R 'fromjson? | select(.event == "http.request" and .duration_ms > 500)'
docker compose logs --no-log-prefix app | jq -R 'fromjson? | select(.event == "llm.call") | {model, outcome, cost_usd}'
```

To follow one request, take its `request_id` from the response's `X-Request-ID` header and select it; for a command, select its `command_id`. Every request is logged **once**, by this server: uvicorn's own access log is off (`--no-access-log`).

## How much it writes

At `INFO` a quiet server writes only its start-up lines and, for each socket, a connect and a close. Play adds one line for each command and each bot decision, which a person or the arena's pace limits; nothing writes a line for each event of a match, of a replay or of a catch-up. The health check's request line, which the Compose health check makes every ten seconds, and the metrics scrape's (`/metrics`), which Prometheus makes every fifteen, are `DEBUG` unless the request fails or is refused (a wrong token is an `INFO` line with `error_code` `NOT_AUTHENTICATED`). Libraries that would write a line for each call (`httpx`, `anthropic`, `openai`) stay at `WARNING`.

## The events

The levels are the usual ones: `INFO` for what happened, `WARNING` for what the operator may want to fix, `ERROR` for what failed, logged once, where it was handled.

### The server

| Event | Level | When | Fields |
|---|---|---|---|
| `server.storage` | `INFO`, or `WARNING` for memory | At start-up, where the data lives | `storage` (`postgresql` or `memory`) |
| `server.ready` | `INFO` | The server is ready | `added`, `available`, `total`, `resumed` |
| `server.config` | `WARNING` | A setting or an extra limits what the server offers | `variable` (the name, never the value) |
| `sweep.completed` | `INFO` | The start-up sweeper resumed the matches that wait on a bot | `scanned`, `resumed` |
| `sweep.match_failed` | `ERROR` | One match could not be resumed; the sweep goes on | |
| `health.database` | `WARNING` | The database does not answer the health check | |

### Requests

| Event | Level | When | Fields |
|---|---|---|---|
| `http.request` | `INFO`; `DEBUG` for the health check and the metrics scrape, unless refused; `WARNING` for a 5xx | One for each request, when the response is done | `method`, `route` (the template, such as `/api/v1/matches/{match_id}`; `unmatched` when no route took it), `status`, `duration_ms`, and for a refusal `error_code` |
| `http.failed` | `ERROR` | A request raised an exception that nothing handled, or a use case failed: logged here once, with `exc_type` and `exception` | `method`, `route` |
| `http.origin_refused` | `WARNING` | A page whose origin is not on `BG_ALLOWED_ORIGINS` tried to change something | `method`, `origin` |

### Sockets

| Event | Level | When | Fields |
|---|---|---|---|
| `socket.connected` | `INFO` | A socket was admitted | `kind` (`player`, `watcher` or `bot`), `user_id` |
| `socket.closed` | `INFO` | A socket ended | `kind`, `user_id`, `code` (the close code), `reason` (`client_left`, `server_closed`, `failed` or `cancelled`) |
| `socket.refused` | `INFO`; `WARNING` for an origin | A socket was refused: wrong origin (`403`), no session or no seat (`4401`, `4403`, `4404`), too many watchers or a token over its rate (`4429`) | `kind`, `code`, `reason` (`origin`, `admission` or `watchers`), for an origin `origin` |
| `socket.slow` | `WARNING` | A client fell too far behind; it is closed with `1013` and catches up | `kind`, `user_id`, `limit` |
| `socket.failed` | `ERROR` | The connection's task failed, or admission failed | `kind`, `user_id`, `reason`, `route` |
| `socket.token_unchecked` | `WARNING` | The store could not check a bot socket's token; the socket stays open | `kind`, `user_id` |

### Commands

| Event | Level | When | Fields |
|---|---|---|---|
| `command.applied` | `INFO` | The command's events were appended | `user_id`, `action` (such as `RollDice`, `ChoosePlay`), `turn_id` |
| `command.repeated` | `INFO` | The match had recorded the command id already: the answer is the first one, nothing changed | `user_id`, `action` |
| `command.refused` | `INFO` | The command was refused: a stale turn, a wrong phase, an unknown play | `user_id`, `error_code` |
| `command.failed` | `ERROR` | The command failed in the server | `user_id` |
| `session.failed` | `ERROR` | A match session failed after a command and carries on | |
| `session.own_command_overtaken` | `INFO` | A command the session sent as a bot lost to another writer; nothing changed | |
| `session.own_command_failed` | `ERROR` | A command the session sent as a bot failed | |

The REST commands of the Bot API are not logged as `command.refused`: their request line carries the `error_code`.

### Bots and the arena

| Event | Level | When | Fields |
|---|---|---|---|
| `bot.decided` | `INFO` | A bot's seat decided | `bot_id`, `turn_id`, `action`, `duration_ms` (as the match saw it: an exhibition's pace is in it), `fallback` (the fallback decided instead), and when it did `reason` (`deadline`, `worker_lost`, `policy_failed`, `pool_closed`, a model's `refusal`, `max_tokens`, `timeout`, `api_error`, `switched_off`, `budget_spent`, `not_configured`) |
| `bot.failed` | `ERROR` | A seat's agent raised an error; the seat waits | `bot_id`, `turn_id` |
| `bot.match_unloadable` | `ERROR` | One of an outside bot's matches could not be loaded | `bot_id` |
| `arena.started` | `INFO` | A guest started an exhibition | `user_id`, `white`, `black`, `paid` |

A refused exhibition is an HTTP refusal: read `error_code` on its `http.request` line.

### Metrics

| Event | Level | When | Fields |
|---|---|---|---|
| `metrics.sample_failed` | `WARNING` | The levels that `/metrics` reads when it is scraped (database, sessions, pools, the day's spend) could not be read; the scrape is served without them. Read the numbers themselves in `05-reading-the-metrics.md` | `exc_type`, `exception` |

### Paid models

A paid model's lines say how a call ended and what it used. They never hold the prompt, the answer or the key.

| Event | Level | When | Fields |
|---|---|---|---|
| `llm.call` | `INFO` | One for each paid call recorded | `provider`, `model`, `effort`, `outcome`, `cost_usd`, `duration_ms`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` |
| `llm.fallback` | `INFO` | A seat stops calling its model for now (kill switch, budget, not configured) | `bot_id`, `reason` |
| `llm.timeout` | `WARNING` | A call passed `BG_LLM_DEADLINE`; the heuristic bot plays | `provider`, `model`, `duration_ms` |
| `llm.agent_failed` | `ERROR` | A model's agent raised an error; the heuristic bot plays | `provider`, `model` |
| `llm.guard_failed` | `ERROR` | The kill switch or budget could not be read for a seat | `provider`, `model` |
| `llm.record_failed` | `ERROR` | A call's record could not be stored; the day's spend still counts it | `provider`, `model` |
| `llm.switch_unreadable` | `ERROR` | The kill switch could not be read; it stays as it was | |
| `llm.switch_invalid` | `WARNING` | The kill switch holds a value that is neither `true` nor `false`; it counts as on | |
| `llm.spend_unreadable` | `ERROR` | The day's spend could not be read; no paid call starts | |

### Reports and analyses

| Event | Level | When | Fields |
|---|---|---|---|
| `ratings.unreadable`, `ratings.invalid`, `ratings.inconsistent` | `WARNING` | The ratings report cannot be read, is not a report, or gives a result the server leaves out | `path`, and for the last `bot_id` |
| `analysis.unavailable` | `WARNING` | The TD champion cannot be loaded, so replays carry no analysis | |
| `analysis.failed` | `ERROR` | The network failed on some positions | `total` |
| `commentary.failed` | `ERROR` | A TD bot's analysis line could not be made; it says nothing | |
| `catalogue.unavailable` | `WARNING` | The TD bots are unavailable: the champion cannot be loaded | |

## The fields

`method`, `route`, `status`, `duration_ms`, `error_code`, `kind`, `code`, `reason`, `origin`, `user_id`, `bot_id`, `action`, `fallback`, `turn_id`, `provider`, `model`, `effort`, `outcome`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`, `cost_usd`, `storage`, `variable`, `path`, `paid`, `white`, `black`, `scanned`, `resumed`, `added`, `available`, `total` and `limit`. Their names are stable: a new event may add a field, and a name never changes its meaning. `user_id`, `bot_id`, `white` and `black` are user ids; `cost_usd` is in US dollars; `duration_ms` in milliseconds.
