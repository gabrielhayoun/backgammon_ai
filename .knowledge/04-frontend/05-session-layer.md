# The Session Layer

How the page talks to the server and keeps one match's live state. The wire itself is the Wire protocol chapter (the handshake and reconnect page is the socket's reference); this page is the client's half.

## The wire is generated, and parsed

The server's Pydantic models are the only definition of the wire (ADR-006). `make gen-types` exports them to `contracts/openapi.json` and generates the client into `src/shared/api/generated/` (types, a Zod schema for each type, the SDK calls and TanStack Query options). That folder is never edited by hand, and `make check-types` fails when regenerating would change it.

Everything that arrives is parsed with its Zod schema and mapped to read-only, branded domain types in `src/shared/match` (`MatchSnapshot`, `MatchState`, `MatchEvent`, `Decision` with its `PlayGraph`), so no component sees a wire object, and an invalid frame is reported, never cast into shape. A field that a newer server adds does not break an older page; a missing field, a wrong type or an unknown `type` is refused. Ids are branded (`MatchId`, `UserId`, `CommandId`, `TurnId`, `PlayId`).

## The app shell

`src/app` is the composition root. `createAppContext(platform)` builds the services once: a TanStack Query client, the API client bound to the page's origin, and `GameSessions`, the registry of game sessions. The platform (location, WebSocket, timers) is passed in, so tests give it a fake socket and a manual clock. `createAppRouter` builds the router over the same services, and `App` renders the theme the guest chose.

## REST

`src/shared/api` holds the helpers: `startMatchAsGuest`, `loadMatchAsGuest` and the bot catalogue, on top of `ensureGuest`, `renewGuest` and `withGuest`. The guest session is created on first use, and a call refused with `NOT_AUTHENTICATED` renews it and runs once more. Every failure is an `ApiError` that is `refused` (the server's error code), `unreachable` or `invalid-response`, and `describeErrorCode` gives every code of the contract its own sentence.

## The socket: `WsClient`

`WsClient` is the transport of one match's socket for a player (ADR-005). `connect(signal)` opens `/ws/matches/{id}` and keeps the connection until the signal aborts. On every open it sends `hello` with the last applied `seq`, then the commands still unanswered. `send(command, turnId)` gives a command a UUIDv7 `cmd_id` and resolves with its outcome (`applied`, `refused` or `dropped`), never rejecting. A command stays pending until an `ack` or an `error` carries its id, and is sent again with the same id after every reconnect, so a duplicate is harmless. The socket factory, the scheduler, the random source and the id source are injected, which is how its tests run with no network and no real timers.

| Close code | What the client does |
|---|---|
| 1013 (fell behind) | Reconnects at once |
| 4401 (no valid session) | Renews the guest session, then reconnects after the backoff |
| 4403, 4404, 4426, 4429, 1009 | Stops for good: not a player, no such match, outdated page, too many watchers, frame too long |
| anything else | Reconnects after 500 ms doubling to 30 s, with equal jitter |

The backoff starts again once a connection delivers a valid frame. A browser sees a refused `Origin` as a closed socket (1006), so a misconfigured origin shows as endless reconnections.

## One match's state: `GameSession`

`GameSession` holds one match's live state in a Zustand vanilla store, read with `useSessionState(session, selector)`.

- **Order.** An `event` at `seq + 1` replaces the match with its state; one at or below is ignored; one further on is a gap, which sends one `hello` until the catch-up answers. A `snapshot` replaces everything.
- **Decisions.** A `decision_required` is pending only while its `turnId` is the current `seq`; an event or a new connection drops it, and the server sends it again after `hello`.
- **Actions.** `act(command)` sends a command for the pending decision if the decision lists its type, once: the turn waits for the outcome, so an `ack` that arrives after the next decision does not block it.
- **Notices.** A refused command or an error frame becomes a notice with the code's sentence, then a resync.
- **Commentary.** One list of what the bots said, merged once for each `(seq, author, kind)` so that a snapshot, an event and a reconnect never repeat a line. It is the only copy: the lines of one event, the latest notice of each seat and the words about a silent bot are functions of it.

`WatchSession` is the watcher's: the same order rules over a client with no `send`, with a welcome in place of a decision. `GameSessions.open(snapshot)` returns the one session of a match, and `useConnectedSession` connects it while a component is mounted.

## The game room

`src/features/game` sits on the session: the header (the title, the score with a **Crawford game** badge, a card for each player with its pip count, presence and **To play**, and the connection's status), the table (the board, the live region, the action bar, the shortcuts), the last event in words and the tabs.

- **Moves** lists the events applied since the page loaded; **Commentary** lists what the bots said. The Commentary tab exists exactly when a seat is held by a bot, and opens first when a bot comments. A line shows its author, its kind (**Comment** from Claude, **Analysis** from a network bot with its own chances, **Notice** from a seat that fell back to the heuristic bot) and its text.
- **The text is model output**: it is rendered as a React text node and never parsed as markup. Which bots comment is the server's to say, through the catalogue's `commentary` field, never a bot id in the sources.
- **The replay** (`/matches/$matchId/replay`) steps through a finished match event by event, with the same commentary and a win-probability chart of the network's estimate.

## Animation and sound

`AnimationQueue` follows the session's store and plays each applied event in `seq` order: a roll tumbles the dice (400 ms), an opponent's play hops one checker for each move (220 ms; 330 ms for a hit), and anything else shows the event's state at once. A speed of Slow, Normal or Fast scales every duration, and a snapshot, or more than three events waiting, jumps to the session's state. While the queue plays, the action bar waits and the board takes no input.

`SoundBoard` synthesises the dice, checker and hit sounds with the Web Audio API, with no audio files; features never touch Web Audio. When the system asks for reduced motion, every update is instant whatever the speed, and each event still sounds once.

## Testing the network edge

Tests fake only the network and the clock. MSW serves the REST API (guest session, matches, history, replay, refusals, network errors); a fake socket server records connections, delivers frames built from the golden protocol fixtures and drops a connection with a close code; a manual scheduler moves time only when a test advances it. The golden fixtures in `contracts/fixtures/` are the same ones the backend tests, so the two sides cannot drift apart unnoticed.
