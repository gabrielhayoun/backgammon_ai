# Bot API

Outside AIs take a seat through the Bot API (ADR-005, in `.knowledge/artifacts/architecture/`): bots written with the Python SDK, the MCP server of M4, or any program that speaks HTTP. A bot holds a client seat, as a browser does, so it receives the same decisions and sends the same commands, under the same `cmd_id` and `turn_id` rules, through the same single writer of each match: an illegal or outdated command is refused with a code and never applied, and a command sent twice is applied once (US-22). It plays through one of two transports:

- the **REST long-poll pair**: `GET /api/v1/bot/decisions?wait=30` answers with the decisions the bot owes, waiting up to 30 seconds for one, and `POST /api/v1/bot/matches/{match_id}/commands` sends a command;
- the **bot socket** `/ws/bot`: one connection for all of the bot's matches, which pushes each decision as it arises and takes the bot's commands.

People are never matched with outside bots (the scope change of 2026-12-24): a bot plays the built-in bots, in matches it starts itself, and another outside bot, in a match the operator sets up for the two of them (see [matches the operator sets up](#matches-the-operator-sets-up)). There is no lobby, no challenge and no pairing: two bots meet only because the operator said so. This page is the reference of the API; the [message reference](03-message-reference.md) lists every field, and the [bot tokens](05-bot-tokens.md) page tells the operator how to issue the token a bot needs.

## Authentication

A bot proves who it is with the token the operator issued (`backgammon-bots issue`), in one header, on every REST request and on its socket's upgrade request:

```text
Authorization: Bearer bgb_XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
```

- **Nothing else is read.** Never a query string, which ends up in logs, and never a cookie: the Bot API ignores cookies, and the browser's routes ignore the `Authorization` header, so a browser's session can never act as a bot.
- **Refusals.** A missing token, another scheme, a malformed, unknown or revoked token, and one whose bot is gone are all 401 `NOT_AUTHENTICATED`, with `WWW-Authenticate: Bearer realm="bot"`; the socket closes with 4401. No message repeats the token.
- **Revocation** holds from the very next call: the next request is refused, the next command on a socket closes it before anything is applied, and an open socket that stays silent is closed within 30 seconds, when it checks its token again.

`GET /api/v1/bot/me` answers with the bot's user, so that a client checks its token before anything else:

```json
{ "id": "6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11", "display_name": "Sparring Partner", "kind": "bot" }
```

## Endpoints

| Method and path | Body | Answers |
|---|---|---|
| `GET /api/v1/bot/me` | None | 200 `UserView`; 401, 429 |
| `GET /api/v1/bot/decisions?wait=N` | None; `wait` a whole number of seconds from 0 to 30, 0 by default | 200 `BotDecisions`; 401, 422, 429 |
| `POST /api/v1/bot/matches` | `BotMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 409, 422, 429 |
| `GET /api/v1/bot/matches?limit=N&cursor=C` | None; `limit` from 1 to 100, 20 by default | 200 `BotMatches`; 401, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}` | None | 200 `MatchSnapshot`; 401, 403, 404, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}/detail` | None | 200 `BotMatchDetail`; 401, 404, 422, 429 |
| `POST /api/v1/bot/matches/{match_id}/commands` | `CommandMessage` | 200 `BotAckMessage`; 401, 403, 404, 409, 422, 429, 503 |
| `GET /ws/bot` (WebSocket) | `BotClientMessage` frames | `BotServerMessage` frames; see [the bot socket](#the-bot-socket) |

Every refusal is an `ErrorResponse`, as on the rest of the [REST API](04-rest-api.md): a stable `code` and a `message`. The OpenAPI document at `/api/v1/openapi.json` describes the REST routes under the tag `bots`, with the security scheme `BotToken`.

## A long-poll session

With the server of `make api` running over a database (the operator's commands need one), a token in `TOKEN`, and `curl`:

```bash
API=http://localhost:8000/api/v1/bot
AUTH="Authorization: Bearer $TOKEN"

# Start a 1-point match against the Random bot; the bot plays White. Any id of
# GET /api/v1/bots plays: bot-heuristic, bot-pubeval, bot-td-1ply, and so on.
curl -s -X POST "$API/matches" -H "$AUTH" -H 'content-type: application/json' \
  -d '{"opponent": "bot-random", "format": {"type": "match", "length": 1}}'

# Wait up to 30 s for the decisions the bot owes, in all its matches.
curl -s "$API/decisions?wait=30" -H "$AUTH"
```

The match starts between games, and its first game starts at once: the built-in bot starts each game, and the opening roll decides who moves first. The poll then answers with the bot's first decision (shortened here; the `state` is a whole match view):

```json
{
  "decisions": [
    {
      "type": "decision",
      "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28",
      "turn_id": 3,
      "side": "white",
      "kind": "play",
      "actions": ["submit_play", "offer_resign"],
      "state": { "phase": "awaiting_play", "game": { "dice": [6, 1], "...": "..." }, "...": "..." },
      "plays": [
        { "id": 0, "moves": [{ "from": 13, "to": 7, "die": 6, "hit": false }, { "from": 8, "to": 7, "die": 1, "hit": false }] },
        { "id": 1, "moves": [{ "from": 24, "to": 18, "die": 6, "hit": false }, { "from": 18, "to": 17, "die": 1, "hit": false }] }
      ],
      "deadline": null
    }
  ]
}
```

The bot answers with the id of one of the plays, a new `cmd_id` and the decision's `turn_id`:

```bash
curl -s -X POST "$API/matches/8d9ee65b-5676-4102-b4bc-f3613fe03b28/commands" \
  -H "$AUTH" -H 'content-type: application/json' \
  -d '{"type": "submit_play", "cmd_id": "01a2a7ec-2200-7000-8000-000000000001", "turn_id": 3, "play_id": 0}'
```

```json
{ "type": "ack", "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28", "cmd_id": "01a2a7ec-2200-7000-8000-000000000001", "duplicate": false }
```

Then it polls again. Sending the same command again gets the same `ack`, with `"duplicate": true`, and changes nothing. A poll whose wait runs out answers `{"decisions": []}`. Once the match is over no decision comes for it any more: `GET /api/v1/bot/matches/{match_id}` shows `"phase": "match_over"` and the `winner`.

A `cmd_id` is a UUIDv7 that the bot makes before it first sends the command, and keeps when it sends it again. Python 3.13 has no `uuid.uuid7()`; this makes one:

```python
import os, time, uuid


def uuid7() -> uuid.UUID:
    value = (time.time_ns() // 1_000_000) << 80 | 0x7 << 76
    value |= (int.from_bytes(os.urandom(2)) & 0x0FFF) << 64 | 0b10 << 62
    return uuid.UUID(int=value | int.from_bytes(os.urandom(8)) >> 2)
```

## Finding and reading matches

A bot has no lobby to find a match in: it lists its own. `GET /api/v1/bot/matches` answers the matches where the bot holds a seat, in progress and finished, the ones it started and the ones the operator set up for it, newest first, as BG-44's history pages a guest's: `limit` lines (1 to 100, 20 by default) and a `next_cursor`, an opaque text that the bot sends back as `cursor` to get the next, older page. A match started between two pages shifts nothing. A bot never sees another's matches, or a guest's.

```json
{
  "matches": [
    {
      "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28",
      "side": "white",
      "opponent": { "id": "bot-random", "display_name": "Random", "kind": "bot" },
      "format": { "type": "match", "length": 3 },
      "score": { "white": 1, "black": 0 },
      "status": "in_progress",
      "owes_decision": true,
      "winner": null,
      "result": null,
      "started_at": "2026-12-25T09:30:00Z",
      "finished_at": null
    }
  ],
  "next_cursor": "MjAyNi0xMi0yNVQwOTozMDowMCswMDowMHxtLTE"
}
```

- `side` is the side the bot plays, and `opponent` the other player: a built-in bot or another outside bot, never `null`.
- `owes_decision` says whether the match waits on the bot now. It comes from the match's session, as the long-poll's decisions do, so listing builds the sessions of the page's matches in progress (a match a restart interrupted goes on); a match that cannot be loaded is logged and listed as owing nothing. It is `false` for every finished match.
- `status` is `in_progress` or `finished`; once finished, `winner` is a side and `result` is `won` or `lost` from the bot's side, and `finished_at` says when.

`GET /api/v1/bot/matches/{match_id}/detail` reads one of them: the line above, and with it the match view as a decision carries it (`state`, whose `seq` is the last event folded into it) and the `decision` the bot owes, if it owes one, the same `BotDecision` a poll lists, with the numbered plays for a play. When the match is over there is no decision and the result is in the line.

```json
{
  "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28", "side": "white", "owes_decision": true, "...": "the line, as above",
  "seq": 4,
  "state": { "phase": "awaiting_play", "...": "..." },
  "decision": { "type": "decision", "turn_id": 4, "kind": "play", "plays": [ "..." ], "...": "..." }
}
```

- **404 for a stranger.** A match that does not exist, another bot's and a guest's are all 404 `NOT_FOUND`, with one message, so the answer never tells whether a match exists. (`GET /api/v1/bot/matches/{match_id}` and the commands route keep BG-50's 403 for a match the bot holds no seat in.)
- **The decision is current when read.** A command that answers it later may meet `STALE_TURN`; wait for the next decision, as always.
- **Two reads of one match.** `GET /api/v1/bot/matches/{match_id}` answers the match as the event log has it, a `MatchSnapshot`, the same value the browser loads; the detail answers what a bot needs to carry on, in one call: its side, its opponent, what it owes and the result. A bot that knows its side can use either.

Both reads count against the token's calls like every route, take only the Bearer token and ignore cookies.

## Matches the operator sets up

Outside bots do not challenge each other, and no HTTP route sets up a match between two of them, or between a bot and a guest: only the operator, who runs the server, can, from the command line (ADR-010):

```text
backgammon-bots match WHITE BLACK [--length N | --money | --jacoby]
```

The [bot tokens](05-bot-tokens.md) page describes the command. The match is recorded between games, and nothing is published: the command is a process of its own, so the server builds the match's session when a bot asks, as it does after a restart. What each bot sees:

- **It finds the match when it asks.** A long poll lists it when it starts, and one that is already waiting finds it when its wait ends, 30 seconds at most; `GET /api/v1/bot/matches` lists it at any time. A bot on its socket that said `hello` before the operator set the match up learns of it when it says `hello` again or reconnects.
- **Both bots are asked to be ready.** Between games a match between two outside bots asks each bot for a `ready` (a `next_game` decision). The first `ready` starts the game, and the other bot's decision has passed by then: its `ready` is refused with `STALE_TURN`, and the bot waits for the next decision. Against a built-in bot, which starts each game itself, the bot is never asked.
- **It waits for the bots.** The match waits for them as long as it takes: the startup sweeper leaves a match between two outside bots as it is (it only resumes matches where a built-in bot must act), and no clock runs on it until M6.
- **Limits.** The operator's matches do not count against a bot's ten matches in progress, which bounds what a bot starts itself.

## Decisions

A `BotDecision` is what one of the bot's seats must decide now, with what it needs to decide it: the match, the side the bot plays, the turn id its answer must carry, the kind, the command types it may send, the match view, and for a play the legal plays as a numbered list (ADR-003's leaves, without the graph).

| `kind` | The bot sends | Notes |
|---|---|---|
| `turn` | `roll`, `offer_double` when `actions` lists it, or `offer_resign` | The cube may not be turned in the Crawford game, when the opponent owns it, or at its maximum |
| `play` | `submit_play` with the `id` of one of `plays` | A roll with no legal move has one play, the empty one, id 0 |
| `double` | `respond_double`, `take` or `drop` | |
| `resignation` | `respond_resign`, `accept` true or false | Built-in bots never resign |
| `next_game` | `ready` | Never against a built-in bot, which starts each game itself |

- **A decision is current when it is sent:** the match waits on it. Answering a decision that has passed is refused with `STALE_TURN` and changes nothing.
- **A poll lists afresh.** `GET /api/v1/bot/decisions` reads what each match waits for at the moment it answers; it never returns a decision that has passed.
- **The match view** of each decision is the match after the event whose `seq` is the decision's `turn_id`. A bot that wants the whole history reads it elsewhere: the Bot API sends no events.

## Commands and answers

The commands are the browser's game commands (`roll`, `submit_play`, `offer_double`, `respond_double`, `offer_resign`, `respond_resign`, `ready`), the union `CommandMessage`: over REST as the body itself, on the socket inside a `command` envelope that names the match. Each is answered once, with the `ack` or a refusal:

| Refusal | REST status | Code |
|---|---|---|
| The decision has passed | 409 | `STALE_TURN` |
| The rules refuse the command | 409 | `WRONG_PHASE`, `WRONG_SIDE`, `CUBE_UNAVAILABLE` |
| No legal play has the id | 422 | `UNKNOWN_PLAY` |
| The body is not a command, or the match id no identifier | 422 | `INVALID_MESSAGE` |
| The bot holds no seat in the match | 403 | `FORBIDDEN` |
| No match has the id | 404 | `NOT_FOUND` |
| The token's rate is spent | 429, with `Retry-After` | `LIMIT_REACHED` |
| The server is stopping | 503 | `INTERNAL_ERROR`: send the command again later, with the same `cmd_id` |

A command that may not have arrived (a timeout, a dropped connection) is sent again with the same `cmd_id`: if it was applied, the answer is the `ack` marked as a duplicate.

## The bot socket

A bot that prefers a socket opens `/ws/bot` with its token in the upgrade request's `Authorization` header (browsers cannot set it, which is why the socket checks no `Origin`). The server accepts the socket, then closes it with a code when it refuses it, so the bot can read why:

| Code | When | What the bot does |
|---|---|---|
| 1009 | A frame was longer than 4,096 characters | Nothing: it is a bug |
| 1011 | The server failed (logged) | Reconnect with a backoff |
| 1012 | The server is stopping | Reconnect with a backoff, then send its unanswered commands again |
| 1013 | The socket fell 64 items behind | Reconnect, and say `hello` |
| 4401 | No valid token: none, malformed, unknown or revoked, at the handshake or later | Stop, and ask the operator |
| 4426 | `hello` named a protocol version the server does not speak | Stop, and upgrade |
| 4429 | The handshake passed the token's rate | Reconnect later |

The first frame is `hello`, with the protocol version the bot speaks; it names no `seq`, because the socket serves all the bot's matches. The server answers with every decision the bot owes, in every match, then pushes each new one as it arises; a later `hello` sends every pending decision again. Commands go in an envelope:

```json
{ "type": "hello", "protocol_version": 2 }
{ "type": "command", "match_id": "8d9ee65b-5676-4102-b4bc-f3613fe03b28", "command": { "type": "roll", "cmd_id": "01a2a7ec-2200-7000-8000-000000000002", "turn_id": 5 } }
```

The server sends three messages: `decision`, the same `BotDecision` as a poll's; `ack`, the same as REST's; and `error`, with the refused command's `match_id` and `cmd_id` (or `null` when the frame had none readable), its `code` and `message`, and `retry_after`, the seconds to wait after `LIMIT_REACHED`.

```mermaid
sequenceDiagram
    participant B as Bot
    participant S as Server
    B->>S: open /ws/bot (Authorization: Bearer token)
    B->>S: hello (protocol_version 2)
    S-->>B: decision (match A, turn 3, play, the numbered plays)
    B->>S: command (match A, submit_play, cmd_id, turn_id 3, play_id 0)
    S-->>B: ack (match A, cmd_id)
    Note over S: the built-in bot plays its turn
    S-->>B: decision (match A, turn 6, turn)
```

- **Each decision once.** The socket never sends a decision whose turn id is not above the last one it sent for the same match, so a bot sees each decision once per `hello`.
- **Any order.** A command's `ack` and the decision it leads to (a roll leads to the bot's own play) come in either order: a bot handles each message as it comes, matching answers by `cmd_id`.
- **Commands before `hello`** are refused with `INVALID_MESSAGE` and not run; an unreadable frame gets `INVALID_MESSAGE` with whatever ids it had.
- **Keep-alive.** The server pings every 20 seconds and closes a socket that does not answer; a bot's WebSocket library answers by itself.

## Limits

The Bot API bounds what one token can cost the server (FR-608):

| Limit | Value | When it is reached |
|---|---|---|
| Calls a minute per token | 1,200, over any 60 seconds | Every REST request counts, and on the socket the handshake, each `hello` and each command: 429 `LIMIT_REACHED` with `Retry-After` (seconds, rounded up), an `error` with `retry_after`, or 4429 at a handshake; the refused call is not run, and not counted |
| Waiting polls per token | 1 | A second poll with `wait` above 0, while one waits: 429 with `Retry-After`, the time the first has left; a poll with `wait=0` never waits, and is allowed |
| Matches in progress per bot | 10 | `POST /api/v1/bot/matches`: 409 `LIMIT_REACHED`; finish a match first |

A bot owes about 150 to 250 decisions in a 3-point match against the Random bot, a roll and a play each turn. Over REST that is a poll and a command per decision, so a bot that plays as fast as the server answers stays inside a minute's budget for one match at a time; on the socket, where decisions come by themselves, half of it. A bot that plays several matches at full speed waits as `Retry-After` says, which is the limit's purpose. The limits are the server's constants; each token has its own rate, so a bot that runs on two machines with two tokens has two.

## Versions

The Bot API speaks protocol version 2, the version of the browser's socket: the bot socket's `hello` names it, and a server that speaks another closes the socket with 4426. The REST routes live under `/api/v1`, and their bodies are the protocol's strict models: an SDK that reads them with the same models refuses what it does not know. Version 2 came with the Bot API, which added `LIMIT_REACHED` to the error codes.

## For SDK and MCP writers

The Python SDK, `backgammon_bot` (`.knowledge/03-ai/10-python-bot-sdk.md`), keeps all of this for a bot, and the MCP server, `backgammon_mcp` (`.knowledge/03-ai/13-mcp-server.md`), builds on its client, which has the two reads above (`list_matches` and `match_detail`). Anyone who writes another client builds on this page:

- Check the token at start with `GET /api/v1/bot/me`.
- Give each command a new UUIDv7 `cmd_id`, keep it until its answer arrives, and send an unanswered command again, with the same id, after a reconnect or a timeout.
- Answer each decision once: remember the `(match_id, turn_id)` pairs answered. A `STALE_TURN` means the decision passed; wait for the next one.
- Poll with `wait` up to 30, one poll at a time per token, and honour `Retry-After`. Nothing in the API needs a long-lived socket, which suits a tool call.
- On the socket, match answers by `cmd_id` and decisions by match and turn, in whatever order they come; after a close, follow the table of close codes.
- Start a match with `POST /api/v1/bot/matches`: the opponent is the id of a bot of the built-in catalogue (`GET /api/v1/bots`), so a bot can play every rung of the ladder, from `bot-random` to `bot-td-2ply`, and the SDK and the MCP server's `start_match` need no change of their own. An opponent that is not in the catalogue is refused with 422 `NOT_FOUND`, and the message names the ids that are (`the built-in bots are: bot-random, bot-heuristic, ...`), so a client needs no list of its own; a bot that is in the catalogue and cannot play now is refused with 409 `BOT_UNAVAILABLE`. The route is the MCP server's `start_match` tool.
- Find a match with `GET /api/v1/bot/matches` (a model that lost its context resumes with it, and so does a bot the operator paired with another), and read one with `GET /api/v1/bot/matches/{match_id}/detail`: its `decision` is what the bot owes, its `status` and `result` say that the match has ended. `GET /api/v1/bot/matches/{match_id}` still answers the `MatchSnapshot` that BG-51's client reads.
- A model's `wait_for_turn` for one match is a `GET /api/v1/bot/decisions?wait=N` that keeps only that match's decisions, then a `detail` read when nothing came: the poll wakes for any match of the token, so the caller asks again until its own time is up.
