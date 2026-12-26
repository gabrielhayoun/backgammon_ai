# Handshake and Reconnect

A player's connection to a match is a WebSocket on `/ws/matches/{match_id}` (ADR-005, in `.knowledge/artifacts/architecture/`). This page follows one connection: how it opens and why it may be refused, the `hello` that catches it up, the events and decisions it receives, the commands it sends and their answers, presence, its limits, and how it closes. The [message reference](03-message-reference.md) gives every field; the [overview](01-overview.md) explains the ids; the [REST API](04-rest-api.md) creates the session and the match.

## Opening a connection

The page opens `wss://<its host>/ws/matches/{match_id}`, or `ws://` without TLS. In development the frontend's server on port 3000 forwards `/ws` to the API, like `/api`. The browser sends two things by itself: the `bg_session` cookie that `POST /api/v1/guest-sessions` set, and the `Origin` of the page. The server checks them in this order, so that nothing is learned before the step allowed to learn it:

| Check | Refusal |
|---|---|
| The `Origin` header, when there is one, is on the allowlist | No socket at all: the handshake fails with HTTP 403 |
| The server is not stopping | Accepted, then closed with 1012 |
| The cookie names a valid session | Accepted, then closed with 4401 |
| The path names a match: an identifier of 1 to 64 letters, digits, `-` or `_`, that exists | Accepted, then closed with 4404 |
| The user holds a seat in it, or the match is an exhibition between two bots (a watcher) | Accepted, then closed with 4403 |
| For a watcher: fewer than 100 watchers on the match and 10 on the client's address | Accepted, then closed with 4429 |

Anyone who holds no seat is refused, except as a watcher of an *exhibition*: a match between two bots of the catalogue that a guest started in the arena (see [watching an exhibition](#watching-an-exhibition)). A guest's own match, a match the operator set up and a guessed id are never watched. The application decides who may take part, through its `GetParticipation` and `GetWatching` use cases, as it decides everything else.

### The Origin allowlist

A browser sends its cookies with every request to the server, whichever page makes it, so a hostile site could open a match's socket in its visitor's browser and play with the visitor's session: cross-site WebSocket hijacking. A browser names the page's origin on every WebSocket handshake, and no page can change it, so the server admits only the origins of `BG_ALLOWED_ORIGINS`:

| `BG_ENV` | `BG_ALLOWED_ORIGINS` unset | Set |
|---|---|---|
| `development` | `http://localhost:3000` and `http://127.0.0.1:3000`, the frontend's development server | Exactly the listed origins |
| `production` | None: every browser is refused until the deployment names its own origin | Exactly the listed origins |

The same list guards the REST API: a `POST`, `PUT`, `PATCH` or `DELETE` on a cookie route from a page that is not on it gets 403 `FORBIDDEN` (see [requests from other pages](04-rest-api.md#requests-from-other-pages)), so a deployment names its own origin once, for both. The socket's handshake reads the session as it stands and never extends it: a handshake cannot set the cookie again, so only REST requests slide a session.

The variable is a comma-separated list such as `https://play.example.com,https://www.example.com`. Each entry is `http` or `https`, a host and an optional port, and nothing else; the server writes it as browsers do (lower case, without the scheme's default port) and refuses to start on an entry it cannot read, naming the variable. A client that sends no `Origin` at all, such as a script or a bot, is not a browser and cannot borrow anyone's cookie: it passes this check, and its cookie decides. Refusals are logged with the origin.

A browser cannot read the status of a failed handshake, only that the socket closed with 1006. That suits a hostile page. Every other refusal happens after the socket opens, with a close code the client can read.

### Close codes

| Code | Meaning | What a client does |
|---|---|---|
| 1009 | A frame was longer than 4,096 characters | Nothing: it is a bug |
| 1011 | The server failed (logged) | Reconnect with a backoff |
| 1012 | The server is stopping | Reconnect with a backoff, then send its unanswered commands again |
| 1013 | The connection fell too far behind (see below) | Reconnect at once, and catch up with `hello` |
| 4401 | No cookie, or an unknown or expired session | Start a guest session, then reconnect |
| 4403 | The user holds no seat in the match, and it is not an exhibition | Stop |
| 4404 | No such match, or an id that cannot be one | Stop |
| 4426 | `hello` named a protocol version the server does not speak | Stop, and load the current version of the app |
| 4429 | A watcher passed its bound: 100 on the match, or 10 on the client's address | Reconnect later |

The application's refusals are 4000 plus the HTTP status REST gives the same refusal, and 4426 echoes 426 Upgrade Required. A close's reason is a short fixed text, for logs. A client that closes its own socket uses 1000, and a dropped network shows as 1006.

## Saying hello

The first message on a connection is `hello`: the protocol version the client speaks and the `seq` of the last event it applied, 0 for none. A game command sent before it is answered with `INVALID_MESSAGE`, carrying its `cmd_id`, and is not run.

A `hello` whose version is not 2 gets an `error` with `UNSUPPORTED_PROTOCOL_VERSION` and no command id, then the socket closes with 4426. `hello` keeps its shape in every version, so the refusal is always readable, and the close code is readable whatever the version.

Any other `hello` is answered in order:

1. **The catch-up.** When 200 events or fewer were missed, each of them as an `event` message, in order, with the match after it and the commentary stored beside it (BG-66: what the bots said, once, with their events); when more were missed, or when `last_seq` is beyond the match's log (a client that outlived the server's memory), one `snapshot` of the match as it stands, with the 20 most recent lines of commentary, so that what was just said is not lost with the events it skipped; when nothing was missed, nothing.
2. **`presence`**, the seats connected now.
3. **`decision_required`** for each decision this user owes now: one, or none when it is the other seat's turn or the match is over.

From then on the connection receives each new event of the match as it is committed, the decisions this user owes as they arise, and the presence whenever it changes.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: open /ws/matches/{id}, with the cookie and the page's Origin
    C->>S: hello (protocol_version 2, last_seq 7)
    alt 200 events or fewer were missed
        S-->>C: event (seq 8), event (seq 9), ...
    else more were missed, or last_seq is beyond the log
        S-->>C: snapshot (seq 412)
    end
    S-->>C: presence (white online, black online)
    S-->>C: decision_required (turn_id, kind, actions, graph)
    C->>S: submit_play (cmd_id, turn_id, play_id)
    S-->>C: event (play_made, seq 10)
    S-->>C: ack (cmd_id, duplicate false)
```

`hello` may be sent again at any time on the same connection, for instance after a gap or a `STALE_TURN`: the server catches the connection up from the new `last_seq`, then sends the presence and the decisions owed again. A client that has loaded the match over REST can say `hello` with that snapshot's `seq`.

A `hello` also wakes a match whose session is not running (a new match, a server that restarted, or ten minutes without a command): against a bot, the session then starts the game, or lets the bot play the turn it owes, and those events arrive live after the catch-up.

## Applying events in order

Every event carries its `seq`, its gap-free position in the match's log, and `state`, the match after it. A client keeps the `seq` of the last event it applied and, for each `event` message:

- **the next one** (`seq` is the last one plus 1): it replaces its view with `state`, plays the event (animation, sound, move list) and records `seq`;
- **one it has applied** (`seq` is not above the last one): it ignores it, since a second `hello` replays what the client may already have;
- **one after a gap** (`seq` is more than one above): it missed events, and sends `hello` again with the last `seq` it applied, or reconnects.

A `snapshot` replaces everything: the client takes its `state` and its `seq`. Because every event carries the state after it, a client never applies an event itself, and the view it shows is always one the server sent.

The server keeps its side of this: after the catch-up, each connection sends every event once, in order, without gaps. The connection reads the catch-up and forwards the live events through the same queue, so an event committed during the catch-up is sent once, after it; and should a batch ever start further on, the connection catches up from the store before sending it.

## Decisions

`decision_required` goes only to the connections of the user who must act, and names the side, since one client holds both sides in hot-seat. Its `kind` says what the side must decide, `actions` lists the command types it may send now (and nothing else is accepted), and a play decision carries the legal-move graph of the roll. The client walks the graph, one edge per checker move, and submits the play id of the leaf it reaches with `submit_play`.

A connection sends a decision only while it is current: when its `turn_id` is the `seq` of the last event the connection has sent. A decision that the events have already overtaken is dropped, so a client never sees a decision for a turn it has seen pass. A decision stays pending until the side acts; every `hello` sends it again, with the same `turn_id`. Against a bot, the server starts each game itself, so a `next_game` decision never comes; in hot-seat, the person says `ready`.

## Sending commands

A game command carries two ids:

- **`cmd_id`**, a UUIDv7 the client creates before the first send. When the connection drops before the answer arrives, the client sends the command again after reconnecting, with the same `cmd_id`.
- **`turn_id`**, the `turn_id` of the `decision_required` the command answers.

A connection runs its commands one at a time, through the match's session (the match's single writer), and reads the next frame once the command has its answer. The server answers every command with exactly one message carrying its `cmd_id`:

| Answer | When |
|---|---|
| `ack`, `duplicate: false` | The command was applied; its events came before the `ack` |
| `ack`, `duplicate: true` | The command had been applied already, under the same `cmd_id`; nothing changes, and the client may forget it |
| `error`, `STALE_TURN` | Its `turn_id` is not the current decision's: the client acted on a decision that has passed, such as a double clicked just as the opponent's turn began |
| `error`, `WRONG_PHASE`, `WRONG_SIDE`, `UNKNOWN_PLAY` or `CUBE_UNAVAILABLE` | The rules refused the action; the message says why |
| `error`, `FORBIDDEN` | The user may not play, for lack of the player role |
| `error`, `INVALID_MESSAGE` | The frame was not a valid client message, or came before `hello`; the error carries the frame's `cmd_id` when it had a valid one, and `null` otherwise |
| `error`, `INTERNAL_ERROR` | The server failed; the failure is logged, and the message reveals nothing |

The codes and messages are those REST gives the same errors. A command's events come before its `ack`, and the `decision_required` it leads to may come before or after the `ack`: a client applies events by `seq` and matches answers by `cmd_id`, whatever their order.

A client keeps each command it sent until its answer arrives. After a reconnect it sends the unanswered ones again, with the same `cmd_id`: those the server applied come back as duplicates, and the others are applied once. A server that stops while a command waits answers nothing and closes the socket with 1012, so the command is sent again after reconnecting.

## Presence

A seat is `online` while its holder has at least one connection to the match that has said `hello`, and a bot's seat is always `online`, since every bot of M2 decides in the server. Each `hello` gets the presence after its catch-up; the match's other connections get it whenever it changes, when a holder's first connection says `hello` or its last one closes. A second tab of the same user changes nothing.

## Watching an exhibition

An **exhibition** (BG-67, ADR-017) is a match between two bots of the catalogue, started by `POST /api/v1/arena/matches`. It plays itself, each decision taking at least `BG_ARENA_PACE` seconds, and anyone with a session may watch it on the match's socket as a **watcher**: a connection that holds no seat. The opening, the Origin allowlist and the session are those of a player's socket.

A watcher sends `hello` with the last `seq` it applied, and nothing else. The server speaks to it in a `WatcherMessage`, a union beside `ServerMessage`, so players' clients are unchanged:

1. `welcome`: `role` is `watcher`, `perspective` is the side drawn at the bottom of the board (always `white`, for every watcher) and `white` and `black` are the two players. A watcher has no other way to learn who plays, since the events name no names and it may not read the match through REST except as an exhibition's snapshot.
2. The catch-up, exactly as a player's: the events it missed, each with the match after it, or a `snapshot` when it missed more than 200.
3. The `presence` of the two seats, which are bots and always `online`. A watcher never counts in it.
4. Then every event, in order, as the match commits it.

A watcher never receives a `decision_required` and never builds the match's session: it only reads the log. A command it sends is never applied: the server answers it, after `hello`, with an `error` whose `code` is `FORBIDDEN` and whose `cmd_id` is the command's, and a command before `hello` is asked for its `hello` as for any client. A watcher that reconnects sends `hello` with its last `seq`, as a player does, and a finished exhibition gives the whole log and nothing more. Once an exhibition is over, its snapshot and its replay are read through REST by anyone with a session, like any match.

```mermaid
sequenceDiagram
    participant W as Watcher
    participant C as MatchChannels
    participant S as MatchSession (bots)

    W->>C: socket, cookie, Origin
    C-->>W: accepted (4403 if the match is no exhibition)
    W->>C: hello (last_seq)
    C-->>W: welcome (watcher, white, the players)
    C-->>W: events missed, then presence
    S-->>C: events, as committed
    C-->>W: event (seq, state)
    W->>C: roll (a command)
    C-->>W: error FORBIDDEN (nothing applied)
```

## Frames, compression and slow clients

- **Frames.** A client's frame is one JSON object, as text or as UTF-8 bytes, of at most 4,096 characters; the longest message is under 200. A longer frame closes the socket with 1009.
- **Compression.** The server offers `permessage-deflate`, which browsers accept: a `decision_required` for a large double, about 270 KB of JSON, travels as about 15 KB.
- **Keep-alive.** The server pings every 20 seconds and closes a connection that does not answer within 20 seconds; browsers answer by themselves.
- **Slow clients.** Each connection has its own queue of what it must send, so a slow client never holds up its match. When a client falls 64 items behind, the server closes its socket with 1013; the client reconnects and catches up with `hello`, which loses nothing.
- **Stopping.** When the server stops, it closes every socket with 1012 and refuses new ones the same way.

## The browser's client

The frontend speaks this page through two classes of `frontend/src/shared` (BG-26):

- **`WsClient`** opens the socket on the page's own host, sends `hello` with the last applied `seq` on every connection, then the commands still unanswered, with their `cmd_id`. It reads every frame with the generated `zServerMessage` schema and maps it to the frontend's domain types; a frame that fails is reported and never used. After a close it follows the table of close codes above: at once on 1013; a new guest session, then a reconnection, on 4401; never again on 4403, 4404, 4426 and 1009; and after a backoff otherwise (500 ms doubling to 30 seconds, with jitter), which starts again once a connection delivers a valid frame.
- **`GameSession`** applies events in `seq` order and ignores those it has applied, sends `hello` again after a gap or a refused command, takes a snapshot whole, and keeps a decision only while its `turn_id` is the last `seq` it applied; it forgets the decision when a connection opens, until the server sends it again.

## Turn ids

The server chooses turn ids: a decision's turn id is the `seq` of the last event when the decision was issued, which the fixtures follow too. Every committed command appends at least one event, so the number changes with every decision and never repeats, and a command that answers an older decision is stale.
