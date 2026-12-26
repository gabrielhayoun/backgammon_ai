# Message Reference

Every message of the wire protocol, version 2, with its fields and an example. The models live in `backgammon_protocol`; the [overview](01-overview.md) explains how they are built and checked, the [handshake and reconnect](02-handshake-and-reconnect.md) page how a browser exchanges them, and the [Bot API](06-bot-api.md) page how a bot does. More examples, one or more for every message, event, decision kind and body, are in `contracts/fixtures/protocol-messages.json`.

## Conventions

- A frame is one JSON object; its `type` names its message.
- Every key is always present; a value that does not apply is `null`.
- Nothing is coerced, and no unknown field is accepted.
- Points are in the pip numbers of the side the value belongs to: 0 is that side's borne-off tray, 1 to 24 its points, 25 its bar. White's point `p` is Black's point `25 - p`.
- Dice are two faces in the order rolled, such as `[5, 2]`.

## Client messages

### hello

The first frame of a connection.

| Field | Type | Meaning |
|---|---|---|
| `protocol_version` | integer, from 1 | The version the client speaks |
| `last_seq` | integer, from 0 | The `seq` of the last event the client applied; 0 for none |

```json
{ "type": "hello", "protocol_version": 2, "last_seq": 7 }
```

### Game commands

The seven game commands make the union `CommandMessage`: every client message but `hello`. The Bot API takes the same union, as a REST body and inside the bot socket's envelope (see [bot messages](#bot-messages)). Every game command has these fields, besides `type`:

| Field | Type | Meaning |
|---|---|---|
| `cmd_id` | `CommandId` | A UUIDv7 in canonical text, created by the client, kept when the command is sent again |
| `turn_id` | `TurnId`, integer from 0 | The `turn_id` of the decision the command answers |

| `type` | More fields | What it asks |
|---|---|---|
| `roll` | None | Roll the dice; the server draws them |
| `submit_play` | `play_id` (integer from 0): the id of the leaf reached in the turn's graph | Play the dice |
| `offer_double` | None | Double, before rolling |
| `respond_double` | `response`: `take` or `drop` | Answer a double |
| `offer_resign` | `level`: `single`, `gammon` or `backgammon` | Offer to resign, on one's own turn, before or after rolling |
| `respond_resign` | `accept`: boolean | Answer a resignation |
| `ready` | None | Start the next game; the server rolls its opening |

```json
{
  "type": "submit_play",
  "cmd_id": "01a2a7ec-2200-7000-8000-000000000001",
  "turn_id": 4,
  "play_id": 5
}
```

## Server messages

### snapshot

The whole match, after a `hello` that missed more than 200 events, or a resync.

| Field | Type | Meaning |
|---|---|---|
| `snapshot` | `MatchSnapshot` | The match at the `seq` it names (see [the match view](#the-match-view)) |
| `commentary` | up to 20 `CommentaryView` | The most recent lines the bots said (BG-66, see [commentary](#commentary)), oldest first, so that a client that skipped events still sees what was just said; `[]` when nothing was said |

### event

One event of the match's log, and the match after it.

| Field | Type | Meaning |
|---|---|---|
| `seq` | integer, from 1 | The event's position in the log, without gaps |
| `event` | `MatchEvent` | What happened (see [match events](#match-events)) |
| `state` | `MatchView` | The match after the event; the client shows it as it is |
| `commentary` | up to 3 `CommentaryView` | What the bot that caused the event said with it (BG-66, see [commentary](#commentary)); `[]` for most events |

```json
{
  "type": "event",
  "seq": 8,
  "event": { "type": "dice_rolled", "side": "black", "dice": [5, 2] },
  "state": { "settings": "...", "phase": "awaiting_play", "game": "..." },
  "commentary": []
}
```

The `state` is shortened here; it is a full [match view](#the-match-view).

### Commentary

A bot says at most one line with each of its decisions (FR-315, BG-66). Each line is a `CommentaryView`, stored beside the event it belongs to (the first event its command recorded, so a play's comment is on the play) and sent with that event: on the live `event` message, on the events a reconnect replays, on the `snapshot` message (its most recent 20 lines), and on the `ReplayFrame` of the same event. Commentary is never part of the rules and never an event: a match is the same with or without it.

| Field | Type | Meaning |
|---|---|---|
| `seq` | integer, from 1 | The event it belongs to; on an `event` message and a replay frame it equals the event's `seq` |
| `author` | identifier | The bot that said it: its user id |
| `side` | `white` or `black` | The side the author played: an exhibition may seat the same bot on both sides |
| `kind` | `comment`, `analysis` or `notice` | `comment`: Claude's one-line comment on its play. `analysis`: a TD bot's own chances after its play, in a fixed template, `TD 2-ply: wins 61%, gammon 18%`. `notice`: the seat's notice that Claude is off for now and the heuristic bot plays, given once, at the play where the switch took effect |
| `text` | 1 to 200 characters | The line, in plain text |

```json
{ "seq": 14, "author": "bot-claude-opus-5-5", "side": "black", "kind": "comment",
  "text": "Making my five-point is worth the risk." }
```

The text is untrusted model output. The server cleans it before it stores it (it drops controls and invisible formatting characters, joins whitespace into single spaces and cuts a long line to 200 characters), and the models refuse a text that holds a control, a line break or an invisible formatting character; **a client renders it as text, never as markup**. Random, Heuristic, PubEval and Heuristic 1-ply say nothing: their events carry `[]`. A client that reconnects with `last_seq` receives the commentary of the events it missed with those events, once.

`protocol_version` stays 2: the field is new on server messages, `hello` and every client message are unchanged, and the generated client ignores keys it does not know.

### ack

| Field | Type | Meaning |
|---|---|---|
| `cmd_id` | `CommandId` | The command answered |
| `duplicate` | boolean | `true` when the command had been applied already, under the same id, and changed nothing now |

### error

| Field | Type | Meaning |
|---|---|---|
| `cmd_id` | `CommandId` or `null` | The refused command; `null` when the frame had no readable command id |
| `code` | `ErrorCode` | Why it was refused (see [error codes](#error-codes)) |
| `message` | text, not empty | What was wrong, in words, for logs and developers |

```json
{
  "type": "error",
  "cmd_id": "01a2a7ec-2200-7000-8000-00000000000a",
  "code": "STALE_TURN",
  "message": "the command answers turn 5, but the current decision is turn 7"
}
```

### presence

| Field | Type | Meaning |
|---|---|---|
| `white`, `black` | `online` or `offline` | Whether each seat's player is connected; a bot's seat is online while its agent runs |

### decision_required

Sent to the side that must act, and only to it.

| Field | Type | Meaning |
|---|---|---|
| `turn_id` | `TurnId` | The decision's id, which the answering command echoes |
| `side` | `white` or `black` | The side that must act |
| `kind` | `DecisionKind` | What it must decide |
| `actions` | array of `CommandType`, at least one, each once | The command types the side may send now, in canonical order |
| `graph` | `PlayGraphView` or `null` | The legal-move graph of the roll, for a play decision only |
| `deadline` | ISO 8601 date and time with an offset, or `null` | When the decision times out, if it does |

| Phase of the match | `kind` | `actions` | `graph` |
|---|---|---|---|
| `turn_start` | `turn` | `roll`; `offer_double` when the cube may be turned; `offer_resign` | `null` |
| `awaiting_play` | `play` | `submit_play`, `offer_resign` | The roll's graph |
| `cube_offered` | `double` | `respond_double` | `null` |
| `resign_offered` | `resignation` | `respond_resign` | `null` |
| `game_over` | `next_game` | `ready` | `null` |
| `match_over` | No decision | None | None |

The cube may not be turned in the Crawford game, when the opponent owns it, or when doubling would pass the match's maximum; the server asks the engine, and the list says the result.

```json
{
  "type": "decision_required",
  "turn_id": 7,
  "side": "black",
  "kind": "turn",
  "actions": ["roll", "offer_resign"],
  "graph": null,
  "deadline": null
}
```

## Watcher messages

A watcher of an exhibition (BG-67; see [watching an exhibition](02-handshake-and-reconnect.md#watching-an-exhibition)) sends `hello` and nothing else, and receives a `WatcherMessage`: `welcome`, then the `snapshot`, `event`, `presence` and `error` messages described above. It is a union beside `ServerMessage`, so the messages players receive are unchanged and `protocol_version` stays 2; a watcher never receives `ack` or `decision_required`.

### welcome

The first message a watcher gets after its `hello`.

| Field | Type | Meaning |
|---|---|---|
| `role` | `watcher` | What the connection is: it sees the match and cannot act in it |
| `perspective` | `white` or `black` | The side drawn at the bottom of the board: `white`, the same for every watcher |
| `white`, `black` | `UserView` | The two players, which a watcher has no other way to learn |

```json
{ "type": "welcome", "role": "watcher", "perspective": "white",
  "white": { "id": "bot-claude-opus-5-5", "display_name": "Claude Opus 5.5", "kind": "bot" },
  "black": { "id": "bot-td-1ply", "display_name": "TD 1-ply", "kind": "bot" } }
```

Every command a watcher sends is answered with an `error` whose `code` is `FORBIDDEN`:

```json
{ "type": "error", "cmd_id": "01a2a7ec-2200-7000-8000-000000000001", "code": "FORBIDDEN",
  "message": "a watcher only follows the match: it holds no seat, and no command it sends is ever applied" }
```

## Match events

An `event` message's `event` is one of these, named after the engine's events in snake case.

| `type` | Fields besides `type` | What happened |
|---|---|---|
| `match_created` | `settings`, `white`, `black` (seat ids) | A match was created, before its first game |
| `game_started` | `number` (from 1), `score` (before the game), `crawford` | A game started; its opening roll follows |
| `opening_rolled` | `dice` (White's die, Black's die), `opener` (a side, or `null` on a tie) | The opening roll; a tie starts nothing |
| `dice_rolled` | `side`, `dice` | The side on turn rolled |
| `play_made` | `side`, `moves` (up to four moves: `from`, `to`, `die`, `hit`) | The side on turn played: the canonical play |
| `turn_passed` | `side` | The roll allowed no move; the opponent's turn starts |
| `cube_offered` | `side`, the doubler | A double |
| `cube_taken` | `side`, the taker | The double was taken: the taker owns the cube at twice its value |
| `cube_dropped` | `side`, the side that dropped | The double was dropped; `game_won` follows |
| `resign_offered` | `side`, `level` | A resignation was offered |
| `resign_accepted` | `side`, the side that accepted | The resignation was accepted; `game_won` follows |
| `resign_rejected` | `side`, the side that rejected | The resignation was rejected; play goes on where it stopped |
| `game_won` | `winner`, `level`, `points` (from 1) | A game ended, and what it scored |
| `match_won` | `winner` | A side reached the match's length |
| `match_forfeited` | `side`, the side that gave up | The match ended by forfeit; the opponent wins it |

## The match view

A `MatchView` mirrors the engine's match state.

| Field | Type | Meaning |
|---|---|---|
| `settings` | `SettingsView` | `length` (from 1, or `null` for a money session), `crawford`, `jacoby`, `max_cube` (from 1) and `variant` (its name) |
| `phase` | `Phase` | `turn_start`, `awaiting_play`, `cube_offered`, `resign_offered`, `game_over` or `match_over` |
| `score` | `ScoreView` | `white`, `black`: the points each side has won |
| `game_number` | integer, from 0 | The current or last game; 0 before the first |
| `crawford` | `CrawfordStatus` | `none`, `crawford` or `post_crawford` |
| `game` | `GameView` or `null` | The game in progress or just ended; `null` before the first game and while a new game waits for its opening roll |
| `resignation` | `WinLevel` or `null` | The level offered while a resignation is pending |
| `winner` | `white`, `black` or `null` | The match's winner, once it is over |

A `GameView` holds:

| Field | Type | Meaning |
|---|---|---|
| `board` | `CheckerCounts` | `white`, `black`: 26 counts each, in that side's own pip numbers |
| `turn` | `white` or `black` | The side on turn; while an offer is pending, the side that made it |
| `cube` | `CubeView` | `value` (1, 2, 4...) and `owner` (a side, or `null` while centred) |
| `dice` | two faces, or `null` | The dice to play, as rolled; after the opening roll, White's die then Black's |
| `position_id` | `PositionId` | GNU Backgammon's Position ID of the board with `turn` on roll, for export and bug reports |

A `MatchSnapshot` adds what the server knows: `match_id`, `seq` (the last event folded into `state`), `seats` (`white` and `black`, each a `UserView`) and `state`, the `MatchView`.

## The legal-move graph

A `PlayGraphView` has the shape of `contracts/fixtures/play-graphs.json`.

| Field | Type | Meaning |
|---|---|---|
| `nodes` | array, at least one | Every node, in id order: the root (0) first, the leaves last, in play order |
| `nodes[].id` | integer | The node's index |
| `nodes[].dice_left` | up to four faces | The dice still to play, the higher first; `[]` at a leaf |
| `nodes[].play_id` | integer or `null` | A leaf's play id |
| `nodes[].edges` | array | The moves from here, in decreasing order of `from`, then `die`: `from`, `to`, `die`, `hit`, and `target`, the later node the move leads to |
| `plays` | array, at least one | The legal plays in play-id order, each with its `id` and its canonical `moves` |

Every path from the root ends in a leaf, and every order of every legal play is a path. A roll with no legal move has a single node, the root, which is the leaf of play 0, the empty play.

## Bot messages

The Bot API's messages (BG-50) make two unions of their own, so that the browser's do not change: `BotClientMessage`, what a bot sends on `/ws/bot`, and `BotServerMessage`, what the server sends it. The long-poll's answer and the REST command's `ack` are the same models.

### Bot client messages

| `type` | Fields besides `type` | What it does |
|---|---|---|
| `hello` | `protocol_version` (integer, from 1) | Opens the socket; the server answers with every decision the bot owes. It names no `seq`: the socket follows no single log |
| `command` | `match_id`; `command`: a `CommandMessage`, with its `cmd_id` and `turn_id` | A game command for one of the bot's matches |

```json
{
  "type": "command",
  "match_id": "m-01a2a7ed",
  "command": { "type": "roll", "cmd_id": "01a2a7ec-2200-7000-8000-000000000014", "turn_id": 7 }
}
```

### Bot server messages

`decision`, a `BotDecision`: a decision one of the bot's seats owes.

| Field | Type | Meaning |
|---|---|---|
| `match_id` | `Identifier` | The match that awaits it |
| `turn_id` | `TurnId` | The decision's id, which the answering command echoes; also the `seq` of the last event folded into `state` |
| `side` | `white` or `black` | The side the bot plays |
| `kind` | `DecisionKind` | What it must decide |
| `actions` | array of `CommandType` | The command types it may send now, as `decision_required` lists them |
| `state` | `MatchView` | The match as it stands |
| `plays` | array of `PlayView`, or `null` | For a play, every legal play in play-id order: `id` and the canonical `moves`; `null` otherwise |
| `deadline` | ISO 8601 date and time, or `null` | When the decision times out, if it does |

A play decision lists at least one play, and only a play decision lists plays; its actions follow the rules of `decision_required`.

`ack`, a `BotAckMessage`: `match_id`, `cmd_id` and `duplicate`, as the match socket's `ack` with the match added; `POST /api/v1/bot/matches/{match_id}/commands` answers it too.

`error`, a `BotErrorMessage`:

| Field | Type | Meaning |
|---|---|---|
| `match_id` | `Identifier` or `null` | The refused command's match; `null` when the frame named none |
| `cmd_id` | `CommandId` or `null` | The refused command; `null` when the frame had no readable one |
| `code` | `ErrorCode` | Why it was refused |
| `message` | text, not empty | What was wrong, in words |
| `retry_after` | integer from 1, or `null` | For `LIMIT_REACHED`, the seconds to wait before sending again |

```json
{
  "type": "error",
  "match_id": "m-01a2a7ed",
  "cmd_id": "01a2a7ec-2200-7000-8000-000000000015",
  "code": "LIMIT_REACHED",
  "message": "too many calls with this bot token: at most 1200 a minute; send again in 3 s",
  "retry_after": 3
}
```

## Error codes

| Code | Meaning |
|---|---|
| `INVALID_MESSAGE` | The frame, or a REST body, is not a valid message |
| `UNSUPPORTED_PROTOCOL_VERSION` | `hello` names a version the server does not speak |
| `STALE_TURN` | The command's `turn_id` is not the current decision's |
| `WRONG_PHASE` | The match's phase does not accept the command |
| `WRONG_SIDE` | The sender may not act now |
| `UNKNOWN_PLAY` | The `play_id` names no leaf of the turn's graph |
| `CUBE_UNAVAILABLE` | The cube may not be turned: the Crawford game, the opponent's cube, or the maximum |
| `NOT_AUTHENTICATED` | No session, or no valid bot token (HTTP 401) |
| `FORBIDDEN` | The principal may not act on this match (HTTP 403) |
| `NOT_FOUND` | No such match (HTTP 404) |
| `LIMIT_REACHED` | An abuse limit refused the call: too many calls (HTTP 429, with `Retry-After`), a second waiting poll (429), or too many matches in progress (409); added in version 2 |
| `BOT_UNAVAILABLE` | A built-in bot of the catalogue cannot play now (HTTP 409, on the routes that start a match); sent by REST only, so the sockets' protocol version stays 2 (BG-63) |
| `INTERNAL_ERROR` | A failure the client cannot fix |

## REST bodies

The routes, their statuses and the session cookie are on the [REST API](04-rest-api.md) page; the bodies are these.

| Body | Fields | Used by |
|---|---|---|
| `BotCatalogue` | `bots`: the `CatalogueBot` values, weakest first; `ratings_run`: the `RatingsRun` they rest on, or `null` | `GET /api/v1/bots` |
| `CatalogueBot` | `id`, `display_name` (1 to 64 characters), `summary` (1 to 300), `rung` (from 1), `available`, `rating`: a `BotRating` or `null`, `difficulties`, `default_difficulty` and `commentary` (a `BotCommentary`, BG-69) | The bots of a `BotCatalogue` |
| `BotRating` | `fibs_rating`, `matches_played`, `matches_won`, and `vs_pubeval`: a `PubEvalRecord` or `null` | `CatalogueBot.rating` |
| `PubEvalRecord` | `games`, `points_per_game` against PubEval, and its 95% interval `low` to `high` | `BotRating.vs_pubeval` |
| `RatingsRun` | `as_of`, the date of the last rating run; `match_length` in points; `matches`, over all pairs; `matches_per_pair`; `cube` | `BotCatalogue.ratings_run` |
| `CreateMatchRequest` | `opponent` (`hot_seat`, or the id of a catalogue bot such as `bot-td-1ply`; `random` is the legacy name of `bot-random`); `format`: `{ "type": "match", "length": 1 to 64 }` or `{ "type": "money", "jacoby": boolean }` | `POST /api/v1/matches` |
| `BotMatchRequest` | `opponent`: the user id of a built-in bot of the catalogue, such as `bot-random` or `bot-td-1ply`; `format`, as in `CreateMatchRequest` | `POST /api/v1/bot/matches` |
| `BotDecisions` | `decisions`: the `BotDecision` values the bot owes, oldest match first, possibly none | `GET /api/v1/bot/decisions` |
| `BotMatches` | `matches`: `BotMatchSummary` lines, newest first, at most 100; `next_cursor`, an opaque text to send back as `cursor`, or `null` | `GET /api/v1/bot/matches` |
| `BotMatchSummary` | `match_id`, `side` (the bot's), `opponent` (`UserView`), `format`, `score`, `status` (`in_progress` or `finished`), `owes_decision`, `winner`, `result` (`won` or `lost` from the bot's side), `started_at`, `finished_at`; the last three are `null` while the match is played | A line of `BotMatches`, and the head of `BotMatchDetail` |
| `BotMatchDetail` | A `BotMatchSummary`'s fields, and `seq` (the last event folded into `state`), `state` (a `MatchView`) and `decision`: the `BotDecision` the bot owes, or `null` (always `null` once the match is over) | `GET /api/v1/bot/matches/{match_id}/detail` |
| `CommandMessage` | A game command (see [game commands](#game-commands)) | `POST /api/v1/bot/matches/{match_id}/commands` |
| `BotAckMessage` | `type` (`ack`), `match_id`, `cmd_id`, `duplicate` | The answer to a bot's command |
| `MatchSnapshot` | See [the match view](#the-match-view) | The answer to starting and to loading a match, a person's or a bot's |
| `UserView` | `id`, `display_name` (1 to 64 characters), `kind` (`guest` or `bot`) | `POST /api/v1/guest-sessions`, `GET /api/v1/me`, `GET /api/v1/bot/me`, and the seats |
| `MatchHistory` | `matches`: up to 100 `MatchSummary`; `next_cursor`: an opaque text, or `null` on the last page | `GET /api/v1/me/matches` |
| `MatchSummary` | `match_id`, `seats`, `opponent` (`null` in hot-seat), `format` (as in `CreateMatchRequest`), `score`, `status`, `winner`, `result`, `started_at`, `finished_at` | The lines of a `MatchHistory` |
| `MatchReplay` | `match_id`, `seats`, `settings`, `status`, `version`, `frames`: up to 500 `ReplayFrame`; `next_after`: a `seq`, or `null` on the last page | `GET /api/v1/matches/{match_id}/replay` |
| `ReplayFrame` | `seq`, `event` (a [match event](#match-events)), `state` (a [match view](#the-match-view)): an `event` message without its `type`; `analysis`, a `PositionAnalysis` or `null`; and `commentary`, up to 3 `CommentaryView` (see [commentary](#commentary)) | The frames of a `MatchReplay` |
| `CommentaryView` | `seq`, `author`, `side`, `kind` (`comment`, `analysis` or `notice`), `text` (1 to 200 characters of plain text) | `commentary` of `event` and `snapshot` messages and of replay frames |
| `PositionAnalysis` | `white` and `black`: the `SideChances` of each side in the position of a frame | `ReplayFrame.analysis` |
| `SideChances` | `win`, `gammon` (a gammon or a backgammon) and `backgammon`: chances from 0 to 1, with `win` at least `gammon` and `gammon` at least `backgammon`; `equity`: the points a game the side expects, from -3 to +3 | The sides of a `PositionAnalysis` |
| `StartExhibitionRequest` | `white`, `black`: ids of catalogue bots (they may be the same); `format`, as in `CreateMatchRequest`; `white_difficulty`, `black_difficulty`: `easy`, `medium`, `hard` or `null` for a bot's default (every key is sent) | `POST /api/v1/arena/matches` |
| `ExhibitionSummary` | `match_id`, `white` and `black` (`UserView`), `white_difficulty`, `black_difficulty`, `format`, `score`, `status` (`in_progress` or `finished`), `winner`, `paid` (a paid model plays in it), `started_at`, `finished_at` | The answer to starting an exhibition, and the lines of `Exhibitions` |
| `Exhibitions` | `matches`: up to 50 `ExhibitionSummary` lines, newest first | `GET /api/v1/arena/matches` |
| `HealthResponse` | `status`: `ok` | `GET /api/v1/health` |
| `ErrorResponse` | `code`, `message` | Every refused request |

A match always uses the Crawford rule; a money session chooses the Jacoby rule.

```json
{ "opponent": "bot-td-1ply", "format": { "type": "match", "length": 5 } }
```

## The closed sets

Each is a named type of the JSON Schema, and of the generated TypeScript.

| Name | Values |
|---|---|
| `Side` | `white`, `black` |
| `DieFace` | 1 to 6 |
| `Phase` | `turn_start`, `awaiting_play`, `cube_offered`, `resign_offered`, `game_over`, `match_over` |
| `WinLevel` | `single`, `gammon`, `backgammon` |
| `CrawfordStatus` | `none`, `crawford`, `post_crawford` |
| `DecisionKind` | `turn`, `play`, `double`, `resignation`, `next_game` |
| `CommentaryKind` | `comment`, `analysis`, `notice` |
| `BotCommentary` | `none`, `comment`, `analysis`: how a catalogue bot talks about its plays (BG-69) |
| `CommandType` | `roll`, `submit_play`, `offer_double`, `respond_double`, `offer_resign`, `respond_resign`, `ready` |
| `DoubleResponse` | `take`, `drop` |
| `PresenceStatus` | `online`, `offline` |
| `UserKind` | `guest`, `bot` |
| `Opponent` | an identifier: `hot_seat`, `random` (the legacy name of `bot-random`), or the id of a catalogue bot |
| `MatchStatus` | `in_progress`, `finished` |
| `MatchResult` | `won`, `lost` |
| `ErrorCode` | The codes of [error codes](#error-codes) |
