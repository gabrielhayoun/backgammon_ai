# REST API

Everything that is not live play goes through a REST API under `/api/v1` (ADR-005, in `.knowledge/artifacts/architecture/`): a browser becomes a guest, reads who it is, starts a match, loads it, lists its own matches and replays them. Live play goes through the match's WebSocket, as the [handshake and reconnect](02-handshake-and-reconnect.md) page describes. Every body is one of the protocol's models, listed in the [message reference](03-message-reference.md); the server's `backgammon_server.api` package serves them, as a thin layer over the use cases (ADR-002).

## Endpoints

| Method and path | Session | Body | Answers |
|---|---|---|---|
| `GET /api/v1/health` | None | None | 200 `HealthResponse`; 503 when the database does not answer |
| `POST /api/v1/guest-sessions` | Optional | None | 201 `UserView` and the session cookie; 200 `UserView` when the cookie already names a valid session |
| `GET /api/v1/me` | Required | None | 200 `UserView`; 401 |
| `POST /api/v1/matches` | Required | `CreateMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 422 |
| `GET /api/v1/matches/{match_id}` | Required | None | 200 `MatchSnapshot`; 401, 403, 404, 422 |
| `GET /api/v1/me/matches` | Required | None; query `limit`, `cursor` | 200 `MatchHistory`; 401, 422 |
| `GET /api/v1/matches/{match_id}/replay` | Required | None; query `after`, `limit` | 200 `MatchReplay`; 401, 403, 404, 422 |

Every refusal is an `ErrorResponse`: a stable `code` and a `message` (see [refusals](#refusals)).

The health check is for Docker Compose and load balancers: it answers `{"status": "ok"}` while the server runs and its PostgreSQL database answers within three seconds, and 503 `INTERNAL_ERROR` ("the server is up, but its database does not answer") otherwise (BG-36). A server that keeps its data in memory answers 200 while it runs.

## Guest sessions

`POST /api/v1/guest-sessions` makes a browser a guest: a real user of kind `guest`, named `Guest` and the last four characters of its id, who plays unrated. The answer is the guest's `UserView`, and a cookie that carries the id of its new session:

```text
HTTP/1.1 201 Created
set-cookie: bg_session=Q2Fk...opaque...; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure
content-type: application/json

{"id":"03529a28-2ac8-45ba-b08d-dcda60a0edd7","display_name":"Guest EDD7","kind":"guest"}
```

| Attribute | Why |
|---|---|
| `bg_session=<session id>` | An opaque, unguessable token (256 random bits); the session itself lives on the server |
| `HttpOnly` | Scripts never read it, so a cross-site script cannot steal the session |
| `SameSite=Lax` | Cross-site requests that change something (a `POST` from another site) arrive without it |
| `Path=/` | Both `/api` and `/ws` receive it; no `Domain`, so only this host does |
| `Max-Age=2592000` | The cookie ends with its session, 30 days after it starts |
| `Secure` | Browsers send it over HTTPS only; local development turns it off (see [settings](#settings)) |

A browser whose cookie already names a valid session gets 200 and that session's user, with no new user and no new cookie, so a client may call the endpoint every time it starts. A cookie that names an unknown or expired session gets a new guest and a new cookie.

## Who is asking

Every protected endpoint turns the cookie into the user behind it, the request's principal. The use cases then check what that user may do, whatever the transport, so the WebSocket channel and later the bot API meet the same rules:

- no cookie, an unknown session or an expired one: 401 `NOT_AUTHENTICATED`;
- starting a match needs a person with the player role: a bot, or a user without the role, gets 403 `FORBIDDEN`;
- loading a match needs a seat in it, or the admin role: anyone else gets 403 `FORBIDDEN`. Watch-only access arrives with M5's live AI arena, for bot-against-bot matches only;
- the history lists the principal's own matches and nobody else's, and a replay needs a seat in the match: no role reads another guest's matches, the admin role included (ADR-010).

Outside bots do not use the cookie: they present a Bearer token that the operator issued from the server's command line, and no route of this API registers a bot or issues a token. See [bot tokens](05-bot-tokens.md).

## Starting and loading a match

`POST /api/v1/matches` starts a match against the Random bot, where the user plays White, or in hot-seat, where the user plays both sides on one device. A match to points plays the Crawford rule; a money session plays the Jacoby rule if it asks for it.

```json
{ "opponent": "random", "format": { "type": "match", "length": 5 } }
```

The answer is 201 with the new match's `MatchSnapshot` and `Location: /api/v1/matches/{match_id}`. The match starts between games, at `seq` 1: `phase` is `game_over`, `game_number` 0 and `game` `null`, and its first game starts on the match's socket: against the Random bot when the player's first `hello` arrives, in hot-seat with a `ready` command.

```json
{
  "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28",
  "seq": 1,
  "seats": {
    "white": { "id": "03529a28-2ac8-45ba-b08d-dcda60a0edd7", "display_name": "Guest EDD7", "kind": "guest" },
    "black": { "id": "bot-random", "display_name": "Random", "kind": "bot" }
  },
  "state": {
    "settings": { "length": 5, "crawford": true, "jacoby": false, "max_cube": 64, "variant": "standard" },
    "phase": "game_over",
    "score": { "white": 0, "black": 0 },
    "game_number": 0,
    "crawford": "none",
    "game": null,
    "resignation": null,
    "winner": null
  }
}
```

`GET /api/v1/matches/{match_id}` answers the same snapshot as the match stands: its seats, and its state after its last event, whose `seq` it carries. A match id is an identifier of the protocol: letters, digits, `-` and `_`, at most 64 characters.

## History and replay

A guest's history belongs to its session cookie (ADR-010): another browser, a cleared cookie or an expired session is another guest, with an empty history and no way to reach the old one.

### The history

`GET /api/v1/me/matches` lists the matches where the user holds a seat, newest first by the time they started: the matches against the Random bot, which count for the guest who played them, and the hot-seat matches. It answers a `MatchHistory`.

```json
{
  "matches": [
    {
      "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28",
      "seats": {
        "white": { "id": "03529a28-2ac8-45ba-b08d-dcda60a0edd7", "display_name": "Guest EDD7", "kind": "guest" },
        "black": { "id": "bot-random", "display_name": "Random", "kind": "bot" }
      },
      "opponent": { "id": "bot-random", "display_name": "Random", "kind": "bot" },
      "format": { "type": "match", "length": 5 },
      "score": { "white": 5, "black": 2 },
      "status": "finished",
      "winner": "white",
      "result": "won",
      "started_at": "2026-12-24T12:00:00Z",
      "finished_at": "2026-12-24T12:31:07Z"
    }
  ],
  "next_cursor": "MjAyNi0xMi0yNFQxMjowMDowMCswMDowMHw4ZDllZTY1Yi01Njc2LTQxMDItYmM0Yi1mMzYxM2ZlMDNiMjg"
}
```

| Field | Meaning |
|---|---|
| `opponent` | The user on the other side; `null` in hot-seat, where the guest plays both sides |
| `format` | The request's format: `{ "type": "match", "length": n }` or `{ "type": "money", "jacoby": boolean }` |
| `score` | The points each side has won so far |
| `status` | `in_progress` or `finished` |
| `winner` | The side that won, `null` while the match is played |
| `result` | `won` or `lost` for the guest's side; `null` while the match is played, and in hot-seat, where `winner` says which side won |
| `started_at`, `finished_at` | When the match was created and, once it is over, when it ended (`null` before) |

Pages are keyset pages. `limit` is 1 to 100 and defaults to 20. `next_cursor` is `null` on the last page; otherwise send it back, as it is, as `cursor`: it is opaque, and a text this API did not write is a 422. A match that starts between two requests shifts nothing, because the cursor names the last match of the page by its start time and id, which never change. A new guest gets `{ "matches": [], "next_cursor": null }`.

### The replay

`GET /api/v1/matches/{match_id}/replay` returns the match's events in `seq` order, each with the match view after it, so that a scrubber shows any moment without a rule of its own (ADR-003). It answers a `MatchReplay`:

```text
{
  "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28",
  "seats": { "white": { ... }, "black": { ... } },
  "settings": { "length": 5, "crawford": true, "jacoby": false, "max_cube": 64, "variant": "standard" },
  "status": "finished",
  "version": 312,
  "frames": [
    { "seq": 1, "event": { "type": "match_created", ... }, "state": { ...the match view after the event... } },
    { "seq": 2, "event": { "type": "game_started", ... }, "state": { ... } }
  ],
  "next_after": 250
}
```

- A **frame** is an `event` message of the socket without its `type`: the same event and match view, so a viewer applies live and replayed events alike. The first frame of every match is its `match_created` event, whose state is the match before its first game; the last frame's state is the match as `GET /api/v1/matches/{match_id}` serves it, the same `seq` included.
- A match **in progress** replays the events it has so far, with `status` `in_progress`; `version` is the `seq` of its last event now.
- A replay is **paged**, because a log has no bound: a page holds `limit` frames (1 to 500, default 250) after the `seq` `after` (default 0). While `next_after` is not `null`, ask again with `after` set to it; past the end, a page has no frames. Every page folds the whole log on the server.
- Only a holder of a seat reads a replay: a bot's seat counts, a stranger, an admin included, gets 403. An unknown match is 404.

The win-probability chart of the replay arrives with the TD network in M4, as an optional field of each frame; the scrubber needs nothing more.

The browser's history page (`/history`) asks for 20 matches at a time and follows `next_cursor`; its replay viewer (`/matches/{match_id}/replay?frame=N`) reads every page of a replay, 500 frames at a time, before it shows the match. It checks what the schemas cannot say: frame numbers without a gap from the `after` asked, a `next_after` that is the last frame of its page, and as many frames as the last page's `version`; a replay that does not add up is refused as an unreadable answer. `frame` is the `seq` of the event shown, so a link opens the same moment.

## Refusals

| Status | Code | When |
|---|---|---|
| 401 | `NOT_AUTHENTICATED` | No session cookie, or its session is unknown or has expired |
| 403 | `FORBIDDEN` | The user may not start this match, or holds no seat in the match it loads or replays |
| 404 | `NOT_FOUND` | No match has this id, or no endpoint is served at the path |
| 405 | `INVALID_MESSAGE` | The endpoint does not accept this method; `Allow` lists the ones it does |
| 422 | `INVALID_MESSAGE` | The body, the match id or a query parameter is not valid: malformed JSON, a missing or unknown field, a wrong type (the models are strict: `"5"` is not a length), a value out of range, a `cursor` this API did not write |
| 422 | `NOT_FOUND` | The opponent names no bot |
| 500 | `INTERNAL_ERROR` | The server failed; the message reveals nothing, and the failure is logged |

The message says what was wrong, for logs and developers; clients map the code:

```json
{ "code": "INVALID_MESSAGE", "message": "body.format.match.length: Input should be less than or equal to 64" }
```

The same errors map to the same codes on the WebSocket channel: `STALE_TURN` and the engine's codes (`WRONG_PHASE`, `WRONG_SIDE`, `UNKNOWN_PLAY`, `CUBE_UNAVAILABLE`) come from turn commands, which the REST API of M2 does not take.

## The OpenAPI document

The server describes the API in an OpenAPI 3.1 document at `/api/v1/openapi.json`, and serves Swagger UI at `/api/v1/docs` to browse and try it. The document holds:

- the seven operations, with stable ids (`check_health`, `create_guest_session`, `read_me`, `start_match`, `load_match`, `list_my_matches`, `replay_match`) and the tags `health`, `sessions`, `matches` and `history`;
- every status above with its body, refusals included, as `ErrorResponse`;
- the session cookie as the `SessionCookie` security scheme, required by every operation but the health check and the guest session, where it is optional;
- the protocol's schemas, one per model, exactly as `backgammon_protocol.json_schemas()` writes them, so the WebSocket unions can join them in one document.

`make gen-types` exports this document to `contracts/openapi.json`, with the WebSocket unions added to its schemas, and generates the TypeScript client from it (ADR-006); the [overview](01-overview.md) describes both. The operation ids name the client's functions (`checkHealth`, `createGuestSession`, `readMe`, `startMatch`, `loadMatch`, `listMyMatches`, `replayMatch`), so renaming one is a contract change.

## Settings

The server reads its settings from environment variables with the `BG_` prefix. An unset or empty variable takes its default, and the server refuses to start on a value it cannot read, naming the variable.

| Variable | Values | Default | Effect |
|---|---|---|---|
| `BG_ENV` | `development`, `production` | `production` | Where the server runs |
| `BG_COOKIE_SECURE` | `true` or `false` (also `1`, `0`, `yes`, `no`, `on`, `off`) | `true` | Whether the session cookie is Secure; `false` is refused unless `BG_ENV` is `development` |
| `BG_ALLOWED_ORIGINS` | Origins separated by commas, such as `https://play.example.com` | The frontend's development server in development; none in production | The pages that may open a match's socket (see the [handshake page](02-handshake-and-reconnect.md)) |

Some browsers refuse a Secure cookie over `http://localhost`: Chromium and recent Firefox accept one, while WebKit has historically refused it, and BG-30's end-to-end run in WebKit confirms which. Local development therefore runs with `BG_ENV=development` and `BG_COOKIE_SECURE=false`; production cannot.

## Running it locally

`make api` runs the API on `http://localhost:8000`, with reload and the development settings. With `curl` and a cookie jar:

```bash
curl -i -c cookies.txt -X POST http://localhost:8000/api/v1/guest-sessions
curl -b cookies.txt http://localhost:8000/api/v1/me
curl -i -b cookies.txt -H 'content-type: application/json' \
  -d '{"opponent": "random", "format": {"type": "match", "length": 5}}' \
  http://localhost:8000/api/v1/matches
```

Open `http://localhost:8000/api/v1/docs` to browse the API.
