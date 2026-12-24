# REST API

Everything that is not live play goes through a REST API under `/api/v1` (ADR-005, in `.knowledge/artifacts/architecture/`): a browser becomes a guest, reads who it is, starts a match and loads it. Live play goes through the match's WebSocket, as the [handshake and reconnect](02-handshake-and-reconnect.md) page describes. Every body is one of the protocol's models, listed in the [message reference](03-message-reference.md); the server's `backgammon_server.api` package serves them, as a thin layer over the use cases (ADR-002).

## Endpoints

| Method and path | Session | Body | Answers |
|---|---|---|---|
| `GET /api/v1/health` | None | None | 200 `HealthResponse`; 503 when the database does not answer |
| `POST /api/v1/guest-sessions` | Optional | None | 201 `UserView` and the session cookie; 200 `UserView` when the cookie already names a valid session |
| `GET /api/v1/me` | Required | None | 200 `UserView`; 401 |
| `POST /api/v1/matches` | Required | `CreateMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 422 |
| `GET /api/v1/matches/{match_id}` | Required | None | 200 `MatchSnapshot`; 401, 403, 404, 422 |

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
- loading a match needs a seat in it, or the admin role: anyone else gets 403 `FORBIDDEN`. Watch-only access arrives with M5's live AI arena, for bot-against-bot matches only.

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

## Refusals

| Status | Code | When |
|---|---|---|
| 401 | `NOT_AUTHENTICATED` | No session cookie, or its session is unknown or has expired |
| 403 | `FORBIDDEN` | The user may not start this match, or holds no seat in the match it loads |
| 404 | `NOT_FOUND` | No match has this id, or no endpoint is served at the path |
| 405 | `INVALID_MESSAGE` | The endpoint does not accept this method; `Allow` lists the ones it does |
| 422 | `INVALID_MESSAGE` | The body or the match id is not valid: malformed JSON, a missing or unknown field, a wrong type (the models are strict: `"5"` is not a length), a value out of range |
| 422 | `NOT_FOUND` | The opponent names no bot |
| 500 | `INTERNAL_ERROR` | The server failed; the message reveals nothing, and the failure is logged |

The message says what was wrong, for logs and developers; clients map the code:

```json
{ "code": "INVALID_MESSAGE", "message": "body.format.match.length: Input should be less than or equal to 64" }
```

The same errors map to the same codes on the WebSocket channel: `STALE_TURN` and the engine's codes (`WRONG_PHASE`, `WRONG_SIDE`, `UNKNOWN_PLAY`, `CUBE_UNAVAILABLE`) come from turn commands, which the REST API of M2 does not take.

## The OpenAPI document

The server describes the API in an OpenAPI 3.1 document at `/api/v1/openapi.json`, and serves Swagger UI at `/api/v1/docs` to browse and try it. The document holds:

- the five operations, with stable ids (`check_health`, `create_guest_session`, `read_me`, `start_match`, `load_match`) and the tags `health`, `sessions` and `matches`;
- every status above with its body, refusals included, as `ErrorResponse`;
- the session cookie as the `SessionCookie` security scheme, required by every operation but the health check and the guest session, where it is optional;
- the protocol's schemas, one per model, exactly as `backgammon_protocol.json_schemas()` writes them, so the WebSocket unions can join them in one document.

`make gen-types` exports this document to `contracts/openapi.json`, with the WebSocket unions added to its schemas, and generates the TypeScript client from it (ADR-006); the [overview](01-overview.md) describes both. The operation ids name the client's functions (`checkHealth`, `createGuestSession`, `readMe`, `startMatch`, `loadMatch`), so renaming one is a contract change.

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
