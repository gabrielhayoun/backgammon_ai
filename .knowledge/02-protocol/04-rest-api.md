# REST API

Everything that is not live play goes through a REST API under `/api/v1` (ADR-005, in `.knowledge/artifacts/architecture/`): a browser becomes a guest, reads who it is, lists the built-in bots, starts a match against one, loads it, lists its own matches and replays them. Live play goes through the match's WebSocket, as the [handshake and reconnect](02-handshake-and-reconnect.md) page describes. Outside bots play through the Bot API under `/api/v1/bot`, with a Bearer token, which the [Bot API](06-bot-api.md) page describes. Every body is one of the protocol's models, listed in the [message reference](03-message-reference.md); the server's `backgammon_server.api` package serves them, as a thin layer over the use cases (ADR-002).

## Endpoints

| Method and path | Session | Body | Answers |
|---|---|---|---|
| `GET /api/v1/health` | None | None | 200 `HealthResponse`; 503 when the database does not answer |
| `POST /api/v1/guest-sessions` | Optional | None | 201 `UserView` and the session cookie; 200 `UserView` when the cookie already names a valid session; 403, 429 |
| `GET /api/v1/me` | Required | None | 200 `UserView`; 401, 429 |
| `GET /api/v1/bots` | None | None | 200 `BotCatalogue` |
| `POST /api/v1/matches` | Required | `CreateMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 409, 422, 429 |
| `GET /api/v1/matches/{match_id}` | Required | None | 200 `MatchSnapshot`; 401, 403, 404, 422, 429 |
| `GET /api/v1/me/matches` | Required | None; query `limit`, `cursor` | 200 `MatchHistory`; 401, 422, 429 |
| `GET /api/v1/matches/{match_id}/replay` | Required | None; query `after`, `limit` | 200 `MatchReplay`; 401, 403, 404, 422, 429 |
| `POST /api/v1/arena/matches` | Required | `StartExhibitionRequest` | 201 `ExhibitionSummary` and `Location`; 401, 403, 409, 422, 429 |
| `GET /api/v1/arena/matches` | Required | None; query `limit`, 1 to 50 | 200 `Exhibitions`; 401, 422, 429 |
| `GET /api/v1/bot/me` | Bot token | None | 200 `UserView`; 401, 429 |
| `GET /api/v1/bot/decisions` | Bot token | None; query `wait`, 0 to 30 | 200 `BotDecisions`; 401, 422, 429 |
| `POST /api/v1/bot/matches` | Bot token | `BotMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 409, 422, 429 |
| `GET /api/v1/bot/matches` | Bot token | None; query `limit`, `cursor` | 200 `BotMatches`; 401, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}` | Bot token | None | 200 `MatchSnapshot`; 401, 403, 404, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}/detail` | Bot token | None | 200 `BotMatchDetail`; 401, 404, 422, 429 |
| `POST /api/v1/bot/matches/{match_id}/commands` | Bot token | `CommandMessage` | 200 `BotAckMessage`; 401, 403, 404, 409, 422, 429, 503 |

Every refusal is an `ErrorResponse`: a stable `code` and a `message` (see [refusals](#refusals)). The bot routes take no cookie, only `Authorization: Bearer <token>`; the [Bot API](06-bot-api.md) page explains them, their long-poll, the bot's list of its matches (BG-60) and their limits. No route sets up a match between two outside bots, or between a bot and a guest: the operator does it from the command line (`backgammon-bots match`).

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
| `bg_session=<session id>` | An opaque, unguessable token (256 random bits); the session itself lives on the server, which keeps only the hash of the id |
| `HttpOnly` | Scripts never read it, so a cross-site script cannot steal the session |
| `SameSite=Lax` | Cross-site requests that change something (a `POST` from another site) arrive without it |
| `Path=/` | Both `/api` and `/ws` receive it; no `Domain`, so only this host does |
| `Max-Age=2592000` | The cookie ends with its session: the session's lifetime, 30 days by default; the server sets it again whenever the session slides |
| `Secure` | Browsers send it over HTTPS only; local development turns it off (see [settings](#settings)) |

A browser whose cookie already names a valid session gets 200 and that session's user, with no new user, so a client may call the endpoint every time it starts; the cookie is set again only when the session slides (below). A cookie that names an unknown or expired session gets a new guest and a new cookie.

### What the server keeps

A guest's session id is a secret: whoever holds it acts as the guest, and the guest's matches and replays are reachable by nothing else. The server therefore stores the SHA-256 hash of the id, never the id (ADR-010): `sessions` holds `token_hash`, so a leaked table or backup opens no session, and the id is in no log, error message or `repr`. A request's cookie is hashed first, and the hashes are compared in constant time. The migration that introduced this (`0005`) hashed the sessions that existed, so no guest lost its session; downgrading it deletes the sessions, since hashes cannot be turned back into ids, and a guest then starts again with a new guest.

### A session that slides

A session lasts `BG_SESSION_LIFETIME_DAYS` (30) from its creation or last extension. A guest who keeps coming back keeps its session: a request that uses a session at least `BG_SESSION_RENEWAL_HOURS` (24) after its last extension extends it to its full lifetime again, and the same response sets the cookie again, with the same value and a fresh `Max-Age`:

```text
HTTP/1.1 200 OK
set-cookie: bg_session=Q2Fk...opaque...; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure
```

Within the interval nothing is written and no cookie is sent, so a session costs one write a day however busy it is. A guest who stays away for the whole lifetime loses its session, and an expired session is never revived: the guest starts again. Only REST requests slide a session; a match socket's handshake reads it as it stands, because a handshake cannot set a cookie, and the page calls `POST /api/v1/guest-sessions` when it starts.

### Requests from other pages

A browser sends the cookie whichever page makes a request, so a hostile page could make the visitor's browser post to this API. `SameSite=Lax` keeps the cookie off a cross-site `POST`, and the server adds a second guard, the one the match socket has: a `POST`, `PUT`, `PATCH` or `DELETE` on a cookie route is refused with 403 `FORBIDDEN` unless its `Origin` is on `BG_ALLOWED_ORIGINS` (see the [handshake page](02-handshake-and-reconnect.md)). It is checked before the session is read, so a cross-site `POST /api/v1/guest-sessions` can neither replace a visitor's cookie nor learn anything about it.

- A browser sends `Origin` on every cross-origin request and on every unsafe same-origin one, and no page can drop or change it. A request with no `Origin`, such as `curl`, a script or a test, is not a browser's and cannot ride on a visitor's cookie: it goes on, and its cookie decides.
- `Origin: null`, which a sandboxed frame, a `data:` page or a page under `Referrer-Policy: no-referrer` sends, is on no list: it is refused. The app sets no such policy, and a deployment must not add one to the pages that call this API.
- `GET` requests are never checked: they change nothing. The Bot API's routes are not checked either: a page cannot attach the Bearer token they need.
- A deployment serving the page from its own origin names that origin in `BG_ALLOWED_ORIGINS`, as the socket already needs; the Compose stack does for `localhost` and `127.0.0.1` on its published port. Every refusal is logged with the origin and the variable's name.

### Limits

The server counts abuse in its own memory (one instance, ADR-005), and answers a call past a limit with 429 `LIMIT_REACHED` and `Retry-After` in whole seconds, without running it:

| What | Per | Limit |
|---|---|---|
| Guests created by `POST /api/v1/guest-sessions` (a request with a valid session creates none and is not counted) | Client address | `BG_GUEST_SESSIONS_PER_HOUR` an hour, 120 by default |
| Calls to the cookie routes | Guest | 600 a minute |
| Matches started by `POST /api/v1/matches` | Guest | 60 an hour |

A real game never meets them: the game goes over the socket, which these limits do not count, and a page makes a handful of REST calls. The address is the one the connection reports: the server never reads `X-Forwarded-For`, which any client can write. Behind a reverse proxy, tell uvicorn which proxies to trust (its `FORWARDED_ALLOW_IPS` setting), and it replaces the address by the forwarded one for those proxies only; without that, every visitor shares the proxy's address. The addresses of one IPv6 `/64` share a limit, and so do requests with no address.

### Guests that never play

A guest with no match is a user nobody will miss. The operator removes them with `backgammon-guests clean-up` (against `BG_DATABASE_URL`, like `backgammon-bots`): the guests that hold no seat in any match and none of whose sessions expired less than `BG_GUEST_RETENTION_DAYS` (30) ago or expires later, with their sessions. It prints how many guests and sessions it removed, and the cutoff. A guest with any match is never removed, however old its sessions: an expired session takes away a guest's way in, not its data, so its matches, their logs and its history stay (ADR-010). Schedule it with cron, or in Compose with `docker compose run --rm app backgammon-guests clean-up`.

## Who is asking

Every protected endpoint turns the cookie into the user behind it, the request's principal. The use cases then check what that user may do, whatever the transport, so the WebSocket channel and later the bot API meet the same rules:

- no cookie, an unknown session or an expired one: 401 `NOT_AUTHENTICATED`;
- starting a match needs a person with the player role: a bot, or a user without the role, gets 403 `FORBIDDEN`;
- loading a match needs a seat in it: anyone else gets 403 `FORBIDDEN`. Watch-only access arrives with M5's live AI arena, for bot-against-bot matches only;
- the history lists the principal's own matches and nobody else's, and a replay needs a seat in the match: no role reads another guest's matches (ADR-010). Guests and bots hold the one role there is, the player role; accounts, and the roles that went with them, are gone.

Outside bots do not use the cookie: they present a Bearer token that the operator issued from the server's command line, and no route of this API registers a bot or issues a token. See [bot tokens](05-bot-tokens.md). The two credentials never mix: the cookie routes ignore an `Authorization` header, and the bot routes ignore cookies, so a browser's session can never act as a bot; the bot's principal then meets the same checks inside the use cases (a seat to act in a match, a bot to use the Bot API).

## The built-in bots

`GET /api/v1/bots` lists the bots that play inside the server, weakest first (BG-63). It needs no cookie and answers only 200: it holds nothing private, so the page that shows it may load before its guest has a session. The answer is a `BotCatalogue`:

```json
{
  "bots": [
    { "id": "bot-random", "display_name": "Random", "summary": "Plays a random legal play. Never doubles, always takes.", "rung": 1, "available": true,
      "rating": { "fibs_rating": 255.64, "matches_played": 1280, "matches_won": 0,
                  "vs_pubeval": { "games": 1000, "points_per_game": -2.503, "low": -2.547, "high": -2.459 } } },
    { "id": "bot-td-1ply", "display_name": "TD 1-ply", "summary": "The same network, looking one roll ahead.", "rung": 6, "available": true,
      "rating": { "fibs_rating": 1868.03, "matches_played": 1280, "matches_won": 898,
                  "vs_pubeval": { "games": 1000, "points_per_game": 0.512, "low": 0.431, "high": 0.593 } } },
    { "id": "bot-td-2ply", "display_name": "TD 2-ply", "summary": "The same network, looking two rolls ahead; it may take a few seconds a move.", "rung": 7, "available": true, "rating": null,
      "difficulties": [], "default_difficulty": null, "commentary": "analysis" },
    { "id": "bot-claude-opus-5-5", "display_name": "Claude Opus 5.5", "summary": "Anthropic's strongest Claude here chooses each play and says why in one line; ...", "rung": 10, "available": true, "rating": null,
      "difficulties": ["easy", "medium", "hard"], "default_difficulty": "medium", "commentary": "comment" }
  ],
  "ratings_run": { "as_of": "2026-12-28", "match_length": 5, "matches": 5460, "matches_per_pair": 60, "cube": true }
}
```

(Four of the bots, to show the shapes; every bot has `difficulties`, `default_difficulty` and `commentary`, left out of the first two lines here.)

- **The ladder.** Seven bots, from the weakest: `bot-random`, `bot-heuristic`, `bot-pubeval`, `bot-heuristic-1ply`, `bot-td-0ply`, `bot-td-1ply` and `bot-td-2ply`, then four bots of the TD variants (BG-88): `bot-td-expert-80-0ply`, `bot-td-expert-deep-0ply`, `bot-td-expert-80-1ply` and `bot-td-expert-deep-1ply`. The bot ladder page, `.knowledge/03-ai/03-bot-ladder.md`, says how each plays and how they were measured. `rung` is the place in the list, from 1; the order is the one the server gives, and a client keeps it.
- **Ratings.** `rating` is the bot's entry in the offline ratings report (BG-59): its FIBS rating, the matches it was rated on and won and, in `vs_pubeval`, its points per game against PubEval over duplicate-dice money games with the 95% interval (`null` for PubEval itself, the yardstick). It is `null` when the report has no entry for the bot (the TD 2-ply bot has none yet), and for every bot, with `ratings_run` `null` too, when the report is missing, damaged or of another version, which the server logs and goes on. The ratings are relative, and bots-only: every bot started at 1500 and the ratings say how the bots compare, not how strong any of them is. `ratings_run` says what they rest on, so a page can show it: the date of the last run, the length of the rated matches in points (`match_length`), how many matches the run rated and how many each pair played, and whether they were played with the cube.
- **The order.** The list is in the ladder's fixed order, the order the bots were measured in; ratings are shown, not sorted by. The report agrees with that order for every bot it rates but two: Heuristic and PubEval are level on the ladder (the interval of Heuristic against PubEval holds zero), and the report's own check finds their order swapping between seeds, so they keep the ladder's order. A bot with no rating keeps its place.
- **Availability.** `available` is false for a bot that cannot play now: the TD bots when the committed champion cannot be loaded. The list still names it, so a page can show it disabled, and a request for it is refused with 409 `BOT_UNAVAILABLE`.
- **Claude** (BG-65). After the ladder come the three Claude bots, one per model: `bot-claude-haiku-5-5`, `bot-claude-sonnet-5-5` and `bot-claude-opus-5-5`, with no rating. They are listed only while the server can call Claude: an API key is set, the operator's kill switch is off and the day's budget allows a call; otherwise they are absent, and the others keep their rungs. A Claude bot that has become unavailable (the switch, the budget) is refused with 409 `BOT_UNAVAILABLE`; on a server without a key it does not exist, and is refused as unknown. The Claude page, `.knowledge/03-ai/07-claude.md`, describes the guards.
- **ChatGPT** (BG-84). After the Claude bots come the two ChatGPT bots, one per OpenAI model, weakest first: `bot-gpt-6-luna` and `bot-gpt-6-3-astra`, with no rating, listed on the same terms with `BG_OPENAI_API_KEY` (and `BG_OPENAI_KILL_SWITCH` off): the operator's live switch and the day's budget are shared with Claude's. The LLM players page, `.knowledge/03-ai/16-llm-players.md`, describes them.
- **Levels.** `difficulties` lists what a match may choose for a bot with levels (the Claude and ChatGPT bots: `easy`, `medium` and `hard`, which set the effort of each call), and `default_difficulty` what it plays at when the request chooses none; a ladder bot has `[]` and `null`.
- **Commentary** (BG-69). `commentary` says how the bot talks about its plays (the lines of BG-66's `commentary` arrays, which the [message reference](03-message-reference.md) describes): `"comment"` for a bot that says in a line why it played (the Claude and ChatGPT bots), `"analysis"` for a bot that says its own numbers after each play (the three TD bots: win and gammon chances), and `"none"` for a bot that says nothing (Random, Heuristic, PubEval and Heuristic 1-ply). It is always present. The server sets it from the catalogue's own entry, so that a client says "this bot does not comment" without knowing any bot by its id (ADR-003: if the client needs a rule, the server is missing a field). It does not announce a `notice`: any metered bot may fall back to the heuristic bot, and the notice line says so itself when it happens. A bot that is no longer listed (Claude, while the switch or the budget hides it) has no entry to read: a client that holds a match against it shows the lines it receives and no more.

## Starting and loading a match

`POST /api/v1/matches` starts a match against a bot of the catalogue, where the user plays White, or in hot-seat, where the user plays both sides on one device. A match to points plays the Crawford rule; a money session plays the Jacoby rule if it asks for it. The `opponent` is `hot_seat` or the `id` of a bot that `GET /api/v1/bots` lists; `random` still names `bot-random`, for clients generated before the catalogue. `difficulty` is how hard a bot with levels plays, one of its `difficulties`, or `null` for its `default_difficulty`; it is always sent, like every key of the protocol, and ignored for any other opponent (BG-65). The match keeps it with its seats, across restarts.

```json
{ "opponent": "bot-claude-opus-5-5", "format": { "type": "match", "length": 5 }, "difficulty": "hard" }
```

A guest may have at most 5 matches against bots in progress, where a match is in progress while it is unfinished and its last event is less than an hour old: a guest who closes the tab leaves a match that nothing ends, and it must not lock the guest out. Hot-seat matches never count. The sixth is refused with 409 `LIMIT_REACHED`, and so is a second match against a Claude bot, any model, while one is in progress. Only the catalogue's bots can be asked for: the id of a registered outside bot is refused as unknown, since people are never matched with outside bots.

The answer is 201 with the new match's `MatchSnapshot` and `Location: /api/v1/matches/{match_id}`. The match starts between games, at `seq` 1: `phase` is `game_over`, `game_number` 0 and `game` `null`, and its first game starts on the match's socket: against a bot when the player's first `hello` arrives, in hot-seat with a `ready` command.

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

## The arena

`POST /api/v1/arena/matches` starts an **exhibition** (BG-67, ADR-017): a match between any two bots of the catalogue, Claude included, which plays itself while anyone with a session watches it. The request names both bots by their catalogue ids (they may be the same bot), a format as `CreateMatchRequest` does, and the difficulty of each seat, which every request sends, `null` for a bot's default or a bot without levels. Colours only label the sides: the opening roll decides who moves first.

```json
{ "white": "bot-claude-opus-5-5", "black": "bot-td-1ply",
  "format": { "type": "match", "length": 3 },
  "white_difficulty": "hard", "black_difficulty": null }
```

The answer is 201 with the new exhibition's `ExhibitionSummary`, whose `match_id` is the match's id and whose `Location` is `/api/v1/matches/{match_id}`. The bots decide in the arena's own process pool, each decision taking at least `BG_ARENA_PACE` seconds, and the match is watched on its socket (see [watching an exhibition](02-handshake-and-reconnect.md#watching-an-exhibition)). A match with a paid seat counts against the daily money cap and the kill switch exactly as a match against Claude does: an unavailable bot is 409 `BOT_UNAVAILABLE`.

The arena's limits are 409 `LIMIT_REACHED`: the arena holds at most `BG_ARENA_MATCHES` exhibitions in progress (2 by default; 0 closes it), a guest has one, and at most `BG_ARENA_PAID_MATCHES` (1) have a paid seat. An exhibition is in progress while it is unfinished and its last event is less than ten minutes old. A guest may start 20 in an hour (429, with `Retry-After`). Only a person starts one; a bot token does not.

`GET /api/v1/arena/matches` lists the exhibitions, the live and the finished, newest first, `limit` of them (default 20, at most 50): each line has both players, the difficulty of each seat, the format, the score, the `status`, the `winner`, `paid`, and the times. A finished exhibition is an ordinary stored match, so its replay and its win-probability chart are read like any match's, and anyone with a session may read an exhibition's snapshot and replay (`GET /api/v1/matches/{match_id}` and `/replay`): it is the one public match. A guest's own match is still private to its seats.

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
    { "seq": 1, "event": { "type": "match_created", ... }, "state": { ...the match view after the event... }, "analysis": null, "commentary": [] },
    { "seq": 3, "event": { "type": "opening_rolled", ... }, "state": { ... },
      "analysis": {
        "white": { "win": 0.5163, "gammon": 0.1356, "backgammon": 0.0044, "equity": 0.0481 },
        "black": { "win": 0.4837, "gammon": 0.1196, "backgammon": 0.0049, "equity": -0.0481 }
      },
      "commentary": [
        { "seq": 3, "author": "bot-claude-opus-5-5", "side": "black", "kind": "comment",
          "text": "Splitting my back checkers to meet his 6-1." }
      ] }
  ],
  "next_after": 250
}
```

- A **frame** is an `event` message of the socket without its `type`: the same event and match view, so a viewer applies live and replayed events alike. The first frame of every match is its `match_created` event, whose state is the match before its first game; the last frame's state is the match as `GET /api/v1/matches/{match_id}` serves it, the same `seq` included.
- A match **in progress** replays the events it has so far, with `status` `in_progress`; `version` is the `seq` of its last event now.
- A replay is **paged**, because a log has no bound: a page holds `limit` frames (1 to 500, default 250) after the `seq` `after` (default 0). While `next_after` is not `null`, ask again with `after` set to it; past the end, a page has no frames. Every page folds the whole log on the server.
- Only a holder of a seat reads a replay: a bot's seat counts, a stranger, an admin included, gets 403, except for an exhibition, which anyone with a session reads (BG-67). An unknown match is 404.
- A frame carries **what the bots said with its event** (BG-66): `commentary`, up to 3 `CommentaryView` lines, the same as the live `event` message carried (see [commentary](03-message-reference.md#commentary)): Claude's comment on a play, a TD bot's analysis line, the notice that Claude fell back to the heuristic bot. Like every key it is always written: `[]` for most events, and for every event of a match against a bot that does not comment. The text is plain; a viewer renders it as text. It follows the replay's own access rule: nobody reads the commentary of a match they may not replay.

**The analysis of a frame** (BG-64) is what the TD champion thinks of the position the frame shows, for the replay's win-probability chart (BG-70, which plots `win` and `gammon` of the viewer's side as they come, with no flip, and draws no chart for a replay whose frames are all `null`). Like every key of the protocol it is always written: a `PositionAnalysis`, or `null`.

- **What the numbers are.** The network's chances for a single game, without the cube: each side's chance of winning (`win`), of winning a gammon or a backgammon (`gammon`) and of winning a backgammon (`backgammon`), and its `equity`, the points a game it expects, from -3 to +3. They are not an equity with the cube and not a solved position. Both sides are written: `black.win` is `1 - white.win`, the chance that one side loses a gammon is the other side's `gammon`, and the equities are opposite, up to rounding.
- **Which position.** The board of the game in progress with the side on turn about to roll. A play passes the turn, so the frame after it shows the position the next roll starts from. A roll, an offer of the cube and its answer, an offer of a resignation and its rejection change neither the board nor the side on turn, so those frames repeat the position they follow. The dice on the board are not part of the value.
- **The end of a game is exact.** The play that bears off the last checker, the dropped double or the accepted resignation that ends a game, the `game_won` after it, and a `match_won` after that carry the result: the winner's `win` is 1 and the loser's 0, `gammon` and `backgammon` follow the level the game was won by, and the `equity` is the level's points, whatever the cube says.
- **`null`.** A frame with no board (`match_created`, `game_started`, an opening roll that ties) and a forfeit have no analysis; and when the server has no champion, or the network fails, every frame of the page is `null`, with the replay otherwise unchanged: an analysis problem is never an error response.
- **Cost.** The page's distinct positions go to the network in one batch, in a worker thread: about 1 ms for a page of 400 frames, a fraction of the time the fold of the log takes. Nothing is cached; a position's value never changes, and a match in progress is analysed like a finished one.

The browser's history page (`/history`) asks for 20 matches at a time and follows `next_cursor`; its replay viewer (`/matches/{match_id}/replay?frame=N`) reads every page of a replay, 500 frames at a time, before it shows the match. It checks what the schemas cannot say: frame numbers without a gap from the `after` asked, a `next_after` that is the last frame of its page, and as many frames as the last page's `version`; a replay that does not add up is refused as an unreadable answer. `frame` is the `seq` of the event shown, so a link opens the same moment.

## Refusals

| Status | Code | When |
|---|---|---|
| 401 | `NOT_AUTHENTICATED` | No session cookie, or its session is unknown or has expired; on a bot route, no bot token, or a malformed, unknown or revoked one, with `WWW-Authenticate: Bearer realm="bot"` |
| 403 | `FORBIDDEN` | The user may not start this match, or holds no seat in the match it loads, replays or acts in; or a `POST`, `PUT`, `PATCH` or `DELETE` of a cookie route comes from a page that is not on `BG_ALLOWED_ORIGINS` |
| 404 | `NOT_FOUND` | No match has this id, or no endpoint is served at the path |
| 405 | `INVALID_MESSAGE` | The endpoint does not accept this method; `Allow` lists the ones it does |
| 409 | `STALE_TURN`, `WRONG_PHASE`, `WRONG_SIDE`, `CUBE_UNAVAILABLE` | A bot's command answers a decision that has passed, or the rules refuse it |
| 409 | `LIMIT_REACHED` | A bot already plays as many matches as it may at once, or a guest already has as many matches against bots in progress as it may; or the player already has a match against a Claude bot in progress (BG-65); or the arena is closed or full, the guest has an exhibition in progress, or the exhibitions with a paid bot are all playing (BG-67) |
| 409 | `BOT_UNAVAILABLE` | The bot the request names is in the catalogue but cannot play now (BG-63): a TD bot without its champion, or Claude while the kill switch is on or the day's budget is spent (BG-65) |
| 422 | `INVALID_MESSAGE` | The body, the match id or a query parameter is not valid: malformed JSON, a missing or unknown field, a wrong type (the models are strict: `"5"` is not a length), a value out of range, a `cursor` this API did not write |
| 422 | `NOT_FOUND` | The opponent is no bot of the catalogue; the message lists the ids that are |
| 422 | `UNKNOWN_PLAY` | A bot's `submit_play` names no legal play |
| 429 | `LIMIT_REACHED` | A bot token made all the calls its rate allows lately, or already has a poll waiting; or, on a cookie route, an address created too many guests, a guest made too many calls, or started too many matches; `Retry-After` gives the seconds to wait |
| 500 | `INTERNAL_ERROR` | The server failed; the message reveals nothing, and the failure is logged |
| 503 | `INTERNAL_ERROR` | The server is stopping while a bot's command or poll runs; send it again later, with the same `cmd_id` |

The message says what was wrong, for logs and developers; clients map the code:

```json
{ "code": "INVALID_MESSAGE", "message": "body.format.match.length: Input should be less than or equal to 64" }
```

The same errors map to the same codes on the WebSocket channels: `STALE_TURN` and the engine's codes (`WRONG_PHASE`, `WRONG_SIDE`, `UNKNOWN_PLAY`, `CUBE_UNAVAILABLE`) come from turn commands, which only the Bot API takes over REST.

## The OpenAPI document

The server describes the API in an OpenAPI 3.1 document at `/api/v1/openapi.json`, and serves Swagger UI at `/api/v1/docs` to browse and try it. The document holds:

- the operations, with stable ids, the arena's `start_exhibition` and `list_exhibitions` among them (`check_health`, `create_guest_session`, `read_me`, `start_match`, `load_match`, `list_my_matches`, `replay_match`, and the Bot API's `read_bot`, `wait_for_decisions`, `start_bot_match`, `load_bot_match` and `send_bot_command`) and the tags `health`, `sessions`, `matches`, `history` and `bots`;
- every status above with its body, refusals included, as `ErrorResponse`;
- the session cookie as the `SessionCookie` security scheme, required by every operation of a person but the health check and the guest session, where it is optional; and the bot token as the `BotToken` scheme (HTTP Bearer), required by every operation of the Bot API;
- the protocol's schemas, one per model, exactly as `backgammon_protocol.json_schemas()` writes them, so the WebSocket unions can join them in one document.

`make gen-types` exports this document to `contracts/openapi.json`, with the WebSocket unions added to its schemas, and generates the TypeScript client from it (ADR-006); the [overview](01-overview.md) describes both. The operation ids name the client's functions (`checkHealth`, `createGuestSession`, `readMe`, `startMatch`, `loadMatch`, `listMyMatches`, `replayMatch`, and the Bot API's, which the browser never calls), so renaming one is a contract change.

## Settings

The server reads its settings from environment variables with the `BG_` prefix. An unset or empty variable takes its default, and the server refuses to start on a value it cannot read, naming the variable.

| Variable | Values | Default | Effect |
|---|---|---|---|
| `BG_ENV` | `development`, `production` | `production` | Where the server runs |
| `BG_COOKIE_SECURE` | `true` or `false` (also `1`, `0`, `yes`, `no`, `on`, `off`) | `true` | Whether the session cookie is Secure; `false` is refused unless `BG_ENV` is `development` |
| `BG_ALLOWED_ORIGINS` | Origins separated by commas, such as `https://play.example.com` | The frontend's development server in development; none in production | The pages that may open a match's socket (see the [handshake page](02-handshake-and-reconnect.md)) and change something with a guest's cookie (see [requests from other pages](#requests-from-other-pages)) |
| `BG_SESSION_LIFETIME_DAYS` | A whole number of days, at least 1 | 30 | How long a session lasts from its creation or last extension, and so the cookie's `Max-Age` |
| `BG_SESSION_RENEWAL_HOURS` | A whole number of hours, at least 1 and shorter than the lifetime | 24 | How soon after its last extension a session in use is extended again |
| `BG_GUEST_RETENTION_DAYS` | A whole number of days, at least 1 | 30 | How long after its last session expired a guest without a match is removed by `backgammon-guests clean-up` |
| `BG_GUEST_SESSIONS_PER_HOUR` | A whole number, at least 1 | 120 | How many guests one client address may create in an hour |
| `BG_CLAUDE_KILL_SWITCH` | `true` or `false` | `false` | The kill switch of every paid model until the operator sets it with `backgammon-bots llm` (BG-65) |
| `BG_CLAUDE_DIFFICULTY` | `easy`, `medium`, `hard` | `medium` | A Claude match's difficulty when the request chooses none |
| `BG_OPENAI_KILL_SWITCH` | `true` or `false` | `false` | Turns the ChatGPT bots off, and them alone: they leave the catalogue and running matches fall back to the heuristic bot (BG-84) |
| `BG_OPENAI_DIFFICULTY` | `easy`, `medium`, `hard` | `medium` | A ChatGPT match's difficulty when the request chooses none |
| `BG_LLM_DAILY_BUDGET_USD` | A number of US dollars, 0 or more | 100 | The most the paid calls of a UTC day may cost; 0 turns the paid models off |
| `BG_LLM_DEADLINE` | A number of seconds, above 0 | 45 | How long a paid call may take before the heuristic bot plays instead |
| `BG_LLM_USAGE_RETENTION_DAYS` | A whole number of days, at least 1 | 90 | How long the record of a paid call is kept before `backgammon-bots llm clean-up` removes it |
| `BG_ARENA_MATCHES` | A whole number, 0 or more | 2 | How many exhibitions between two bots play at once; 0 turns the arena off (BG-67) |
| `BG_ARENA_PACE` | A number of seconds, 0 or more | 1.5 | The least time each decision of an exhibition takes, so that a person can follow; 0 for none |
| `BG_ARENA_PAID_MATCHES` | A whole number, 0 or more | 1 | How many exhibitions with a paid model play at once; 0 refuses every paid exhibition |
| `BG_ARENA_WORKERS` | A whole number, at least 1 | 2 | The worker processes of the arena's own pool, which start on first use |

`BG_ANTHROPIC_API_KEY` is not a setting: only the code that builds the Claude client reads it, and it never appears in a log, an error or a response.

Some browsers refuse a Secure cookie over `http://localhost`: Chromium and recent Firefox accept one, while WebKit has historically refused it, and BG-30's end-to-end run in WebKit confirms which. Local development therefore runs with `BG_ENV=development` and `BG_COOKIE_SECURE=false`; production cannot.

## Running it locally

`make api` runs the API on `http://localhost:8000`, with reload and the development settings. With `curl` and a cookie jar:

```bash
curl -i -c cookies.txt -X POST http://localhost:8000/api/v1/guest-sessions
curl -b cookies.txt http://localhost:8000/api/v1/me
curl http://localhost:8000/api/v1/bots
curl -i -b cookies.txt -H 'content-type: application/json' \
  -d '{"opponent": "bot-td-1ply", "format": {"type": "match", "length": 5}, "difficulty": null}' \
  http://localhost:8000/api/v1/matches
```

A page that is not allowed gets the refusal, and a client that names no origin does not need the allowlist:

```bash
curl -i -X POST -H 'Origin: https://evil.example' http://localhost:8000/api/v1/guest-sessions   # 403
curl -i -X POST http://localhost:8000/api/v1/guest-sessions                                      # 201
```

A bot's session, with a token from `backgammon-bots issue` (the server needs `BG_DATABASE_URL` for the operator's commands), is on the [Bot API](06-bot-api.md) page. Open `http://localhost:8000/api/v1/docs` to browse the API.
