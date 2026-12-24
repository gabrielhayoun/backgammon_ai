# Spec: WebSocket match channel with reconnect and idempotent commands

**File:** `.knowledge/artifacts/tickets/BG-24/spec.md`
**Task ID:** BG-24
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-24-websocket-match-channel`, uncommitted;
Q003, Q004, Q006, Q011 and Q012 are worth the owner's confirmation)

---

## Overview

- **Summary.** Serve `/ws/matches/{match_id}`, the live channel of a match (ADR-005), in
  the server's delivery layer:
  - the handshake checks the page's `Origin` against an allowlist from the settings
    (`BG_ALLOWED_ORIGINS`), then authenticates the session cookie and refuses anyone
    who holds no seat in the match, each refusal with its own close code;
  - the client says `hello` with the last `seq` it applied, and the server catches it up:
    up to 200 missed events replayed in order, each with the match after it, or a
    `snapshot` for a larger gap; then `presence`; then the decisions the client owes;
  - commands go through BG-22's `MatchSessions`, one at a time per connection, and each
    gets one `ack` (with `duplicate` for a repeated `cmd_id`) or one `error` carrying its
    `cmd_id` (`STALE_TURN` for a stale `turn_id`);
  - every connection has its own bounded send queue and sender task, fed by listeners
    on BG-21's event bus and BG-22's decision bus, so a slow client never holds up its
    match: a connection that falls too far behind is closed and catches up when it
    reconnects;
  - two small use cases give the socket what it may know: a participant's place in a
    match, and what it missed.
- **Problem.** BG-21 to BG-23 built the use cases, the single writer of each match and
  the REST API, but no browser can play: nothing carries commands from a browser to the
  match sessions, nothing delivers events and decisions as they happen, and nothing
  helps a client that dropped to catch up. Every browser turn of the playable slice
  takes this path (FR-202, FR-601, FR-603), and BG-26's `WsClient` and BG-30's
  end-to-end tests are built on its exact behaviour.
- **Goals.**
  - The behaviour ADR-005 promises (reconnect, idempotent commands, stale turns,
    decisions to the acting seat only), with every refusal and close code fixed here.
  - Security at the edge: cross-site WebSocket hijacking refused before anything else,
    nothing learned before authentication, participants only.
  - No blocking: a socket never makes a match session wait, and a slow client costs only
    its own connection.
  - Proven by tests written first, through Starlette's `TestClient`, including a scripted
    match against the Random bot with seeded dice and a stateful test that drops the
    connection between commands (Y414).

## Success Criteria

- **S001-ORIGIN-AND-COOKIE**: the socket refuses a page whose `Origin` is not on the
  allowlist at the handshake (no WebSocket opens), and authenticates with the session
  cookie, closing with 4401 when it cannot (AC 1).
- **S002-CATCH-UP**: after `hello` with `last_seq`, up to 200 missed events are replayed
  in order, a larger gap gives a `snapshot`, then `presence`, then the pending
  `decision_required` is re-sent to the acting seat (AC 2).
- **S003-COMMANDS**: commands go through the match's `MatchSession` (by way of
  `MatchSessions`); every command gets exactly one `ack` or `error` carrying its
  `cmd_id` (AC 3).
- **S004-DUPLICATES-AND-STALE-TURNS**: a repeated `cmd_id` gets an `ack` with
  `duplicate: true` and changes nothing; a stale `turn_id` gets `error` `STALE_TURN`
  (AC 4).
- **S005-PROTOCOL-VERSION**: a `hello` that names another version than 1 gets `error`
  `UNSUPPORTED_PROTOCOL_VERSION`, then the socket closes with 4426 (AC 5, Q008).
- **S006-PRESENCE-AND-DECISIONS**: `presence` reports seats connecting and
  disconnecting; `decision_required` reaches the connections of the acting seat's
  holder only (AC 6).
- **S007-PARTICIPANTS-ONLY**: a principal that holds no seat, an administrator included,
  is refused with 4403; spectators are M4 (AC 7).
- **S008-NO-BLOCKING**: each connection has a bounded send queue drained by its own
  task; listeners never wait; a connection that overflows its queue is closed with 1013;
  the server closes every socket with 1012 when it stops.
- **S009-TESTED**: unit, `TestClient` integration, property and stateful tests, a scripted
  match against the Random bot with seeded dice, and one through the composition root
  with the real process pool; the server's tests pass three runs in a row; the backend
  stays at least 90% covered, the new code at 100% line and branch (DoD).
- **S010-DOCUMENTED**: the handshake page of the wire protocol chapter is true to the
  implementation (flows, close codes, the Origin allowlist, error codes); the delivery
  layer section of `architecture.md`, `AGENTS.md`'s settings and reST docstrings are
  updated (DoD).
- **S011-VALIDATED**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports` and `uv run pre-commit run --files` on every created or changed
  file pass; a manual run against `make api` plays a few turns against Random.

## Requirements Analysis

**Functional Requirements**

- **F001-WEBSOCKET-LIBRARY**: `backgammon-server` depends on `websockets>=17.4,<18`, so
  that uvicorn (whose `auto` setting then picks its sans-I/O `websockets` implementation)
  can serve sockets. No module of the server imports it: the app speaks ASGI through
  Starlette's `WebSocket` (Q001, F018).
- **F002-ALLOWED-ORIGINS**: `BG_ALLOWED_ORIGINS`, a comma-separated list of origins
  (`http` or `https`, a host, an optional port, nothing else), read into
  `Settings.allowed_origins` in canonical form. Unset, it is the frontend's development
  server in development (`http://localhost:3000`, `http://127.0.0.1:3000`) and nothing in
  production; an entry that is not an origin is refused at start-up with the variable
  named (Q003, V001).
- **F003-ENDPOINT**: `create_api` serves the WebSocket route `/ws/matches/{match_id}` when
  the composition root gives it the match channels; the route is not part of the OpenAPI
  document (A001, A009, Q002).
- **F004-ORIGIN-CHECK**: before accepting, a socket whose `Origin` header is present and
  not on the allowlist is refused: the app closes it before the handshake completes, so
  the ASGI server answers HTTP 403 and no WebSocket opens. A socket without `Origin`
  (not a browser) passes this check (L001, Q003, E001 to E003).
- **F005-AUTHENTICATION**: once accepted, the socket resolves the `bg_session` cookie with
  BG-23's `authenticate`; no cookie, an unknown session or an expired one closes it with
  4401 (L001, Q005).
- **F006-AUTHORIZATION**: the match id must be an identifier of the protocol (otherwise
  4404), and `GetParticipation` must find the principal in one of its seats: no such
  match closes with 4404, a principal without a seat (an administrator included) with
  4403, anything else with 1011, logged (L001, Q005, Q009).
- **F007-FRAMES**: frames are JSON, as text or UTF-8 bytes, read with
  `parse_client_message`; one that is not a valid client message gets `error`
  `INVALID_MESSAGE`, with the frame's `cmd_id` when it has a readable one, and the
  connection carries on. A frame longer than 4,096 characters (or bytes) closes the
  socket with 1009 (V003, Q015).
- **F008-HELLO**: `hello` comes first: a game command before it gets `error`
  `INVALID_MESSAGE` with its `cmd_id` and is not run. A `hello` whose version is not
  `PROTOCOL_VERSION` gets `error` `UNSUPPORTED_PROTOCOL_VERSION` (no `cmd_id`), then the
  socket closes with 4426. Any other `hello`, the first or a later one, joins the
  connection to its match's channel (the first time), then queues: the catch-up from
  `last_seq`, the current `presence`, and the decisions the principal owes now, from
  `MatchSessions.pending_decisions` (L002, Q007, Q008).
- **F009-CATCH-UP**: when the connection's sender reaches a catch-up, it asks `CatchUp`
  for what was missed after `last_seq`: 200 events or fewer are sent as `event`
  messages in `seq` order, each with the match after it; more, or a `last_seq` beyond the
  log, give one `snapshot` of the match as it stands; a `last_seq` equal to the match's
  version sends nothing (L004, L005, Q009, Q010, E008 to E011).
- **F010-LIVE-EVENTS**: every batch of events the use cases publish after a commit
  reaches every joined connection of the match; each connection sends each event once,
  in `seq` order, with the match after it: events it has sent already are skipped, and a
  gap (an event later than the next one) makes it catch up from the last `seq` it sent
  (L004, Q011, E016).
- **F011-DECISIONS**: each `PendingDecision` the match sessions announce reaches the
  joined connections of its holder only, and becomes
  `decision_message(state, side, turn_id=turn_id)`, the graph of a play included. A
  connection sends a decision only while it is current: its `turn_id` must be the `seq`
  the connection has sent (it catches up first when the decision is ahead, and drops it
  when the match has moved on). In hot-seat the one holder gets both sides' decisions
  (L004, Q011, E015, E020).
- **F012-COMMANDS**: each game command maps one to one to a `TurnCommand` (M007) and goes
  through `MatchSessions.submit`, one at a time per connection: the next frame is read
  once the command is answered. The answer is `ack` with the outcome's `duplicate`, or
  `error` with the code and message of BG-23's `refusal_for` (M006); a failure is logged
  and answered `INTERNAL_ERROR` with a message that reveals nothing.
  `MatchSessionClosedError` (the server is stopping) closes the socket with 1012 and
  answers nothing: the client sends the command again after reconnecting (L003, Q014).
- **F013-PRESENCE**: a seat is `online` while its holder has at least one connection to
  the match that has said `hello`, and a bot's seat is always `online`. Each `hello` gets
  the current `presence` after its catch-up; the match's other joined connections get it
  whenever it changes: a holder's first connection joining, its last one closing (L006,
  Q013, E019 to E021).
- **F014-SEND-QUEUE**: each connection queues what it must send in one bounded FIFO (64
  items) drained by its own sender task; listeners and the reader only put, never wait.
  A full queue closes the connection at once with 1013 (L007, Q012).
- **F015-SHUTDOWN**: `MatchChannels.close()` closes every open socket with 1012 and
  refuses new ones the same way; the app's lifespan calls it before
  `shutdown_application` (L007, Q014).
- **F016-USE-CASES**: two use cases in `application/`, each checking its principal first:
  `GetParticipation` (the sides a participant holds and both players) and `CatchUp` (the
  missed events with the match after each, or the snapshot); `load_players` joins
  `loading.py` and `GetMatchSnapshot` uses it (A010 to A013, Q009).
- **F017-COMPOSITION-ROOT**: `Application` gains `get_participation` and `catch_up`;
  `create_app` builds `MatchChannels` over the application with the settings'
  allowlist, adds it as a listener of `events` and `decisions`, gives it to
  `create_api`, and closes it in the lifespan before the application shuts down (Q018).
- **F018-IMPORT-CONTRACT**: one more import-linter contract: no module of
  `backgammon_server` imports `websockets` or `wsproto` (Q001).
- **F019-DOCS**: the handshake page of `.knowledge/02-protocol/` rewritten to match the
  implementation, its index line, the REST page's settings table, the delivery layer
  section (and the turn flow's order of `ack` and events) of `architecture.md`,
  `AGENTS.md`'s settings, the server README (Q020).

**Non-Functional Requirements**

- **N001-BOUNDARIES**: `api/` imports the application, the protocol, FastAPI and
  Starlette, never an adapter; `application/` gains no import of the protocol or a
  framework; no module imports a WebSocket library; only `main.py` wires (ADR-002).
- **N002-NON-BLOCKING**: listeners return without awaiting anything; a match session
  never awaits a socket; the reader awaits only its own command's answer. The dearest
  work per message runs in the connection's sender: a `decision_required` for the
  largest double measured (837 nodes, 268 KiB of JSON) takes about 12 ms to build and
  1 ms to write; the whole-log fold of a catch-up grows with the log, about 11 µs an
  event (R001).
- **N003-SECURITY**: the Origin check comes before anything else, so a cross-site page
  learns nothing, not even whether its visitor has a session; refusals carry fixed
  close reasons of at most 123 bytes, never user data; frames are bounded; failures are
  logged and answered without detail (Y221 delivery, PY510).
- **N004-TYPES**: `mypy --strict` passes on the code and the tests; no `Any` in the
  server's own signatures (PY109): Starlette's messages are read through a small
  `FrameSocket` protocol of `Mapping[str, object]`.
- **N005-DOCSTRINGS**: reST docstrings on every public module, class and function, with
  doctests where an example helps (PY400 to PY405, Y413).
- **N006-COVERAGE**: the backend gate (90%) holds and the new code is at 100% line and
  branch coverage.
- **N007-DETERMINISTIC-TESTS**: no test depends on timing: tests wait only for frames
  that must come, with a bound (10 s) that only a failing test reaches; three
  consecutive runs of the server's tests pass.
- **N008-COMPRESSION**: uvicorn's `websockets` implementation negotiates
  `permessage-deflate` by default (12-bit windows, memLevel 5): the largest decision
  measured shrinks from 268 KiB to 15 KiB (5.6%) in about 1 ms.
- **N009-CI-TIME**: the socket properties scale with the Hypothesis profile like BG-22's
  and add a few seconds to the CI backend job; measured.

**Dependencies**

- **D001-PROTOCOL**: BG-19: `parse_client_message`, `InvalidMessageError` and its
  `cmd_id`, `PROTOCOL_VERSION`, the server messages, `event_message`,
  `decision_message`, `match_snapshot` (through BG-23's `snapshot_view`), `WIN_LEVELS`,
  `IDENTIFIER_PATTERN`, `MAX_IDENTIFIER_LENGTH`.
- **D002-APPLICATION**: BG-21: `ResolvePrincipal`, `require_participant`, `load_match`,
  `MatchSnapshot`, `TurnCommand`, `TurnOutcome`, the errors; BG-22: `MatchSessions`
  (`submit`, `pending_decisions`), `PendingDecision`, `MatchSessionClosedError`; the
  in-process buses `LocalEventBus` and `LocalDecisionBus`.
- **D003-REST**: BG-23: `SESSION_COOKIE_NAME`, `authenticate`, `refusal_for` (codes and
  messages, statuses ignored), `snapshot_view`, `create_api`, the lifespan in
  `create_app`.
- **D004-WEBSOCKETS**: `websockets` 17.4, uploaded to PyPI on 2026-10-30, with no
  dependencies of its own; checked with `https://pypi.org/pypi/websockets/17.4/json`.
  It is the newest release, 55 days old on 2026-12-24.
- **D005-PARALLEL-TICKETS**: BG-25 (`export-contracts`, `contracts/openapi.json`, CI),
  BG-18 (workflows, `Makefile`, docs) and BG-31 (`backend/ai/`) are built at the same
  time; this ticket touches neither `frontend/`, `backend/ai/` nor `.github/`, and every
  edit of a shared file is small and additive (R005).
- **D006-DOWNSTREAM**: BG-26 (`WsClient`, `GameSession`), BG-29 (Compose sets
  `BG_ALLOWED_ORIGINS`), BG-30 (reconnect and duplicate-command end-to-end tests).

**Edge Cases**

- **E001-NO-ORIGIN**: a client that sends no `Origin` (a script, a bot, the test client)
  passes the origin check; the cookie still decides.
- **E002-NULL-ORIGIN**: `Origin: null` (a sandboxed frame, a file) is not on any
  allowlist: refused.
- **E003-ORIGIN-SPELLING**: the allowlist is canonical (lower-case scheme and host, no
  default port); the header is compared as browsers send it, already canonical.
- **E004-EXPIRED-SESSION**: an expired or unknown session closes with 4401, like a
  missing cookie.
- **E005-MALFORMED-MATCH-ID**: an id that is not an identifier names no match: 4404,
  without reading the store.
- **E006-ADMIN-WITHOUT-SEAT**: REST lets an administrator read any match; the socket
  refuses one that holds no seat (4403): spectating is M4.
- **E007-COMMAND-BEFORE-HELLO**: answered `INVALID_MESSAGE` with its `cmd_id`, not run.
- **E008-SECOND-HELLO**: a later `hello` on the same connection resynchronises it from its
  `last_seq`, then sends `presence` and the pending decisions again.
- **E009-LAST-SEQ-BEYOND-LOG**: a `last_seq` above the match's version (a client that
  outlived the server's memory in M2) gets a `snapshot`.
- **E010-NOTHING-MISSED**: a `last_seq` equal to the version replays no event.
- **E011-THE-THRESHOLD**: exactly 200 missed events are replayed; 201 give a snapshot;
  `last_seq` 0 on a short match replays the whole log from `match_created`.
- **E012-BINARY-FRAME**: a binary frame holding UTF-8 JSON is read like text.
- **E013-OVERSIZED-FRAME**: closes with 1009.
- **E014-UNREADABLE-FRAME**: not JSON, or no readable `cmd_id`: `INVALID_MESSAGE` with
  `cmd_id: null`.
- **E015-STALE-DECISION-IN-QUEUE**: a decision overtaken by events the connection has
  already sent is dropped, never sent.
- **E016-GAP-IN-LIVE-EVENTS**: a batch that starts after the next `seq` makes the
  connection catch up through `CatchUp` first; it cannot happen in M2's single process,
  but the connection heals instead of skipping.
- **E017-DROP-WHILE-A-COMMAND-RUNS**: a client that disconnects while its command runs
  never gets its answer; the command is applied once or not at all, and the client's
  resend after reconnecting gets the `ack`, with `duplicate` when it had been applied.
- **E018-SHUTDOWN-DURING-A-COMMAND**: the command's sender gets no answer; the socket
  closes with 1012.
- **E019-TWO-TABS**: both connections of one holder get the events and decisions;
  closing one changes no presence.
- **E020-HOT-SEAT**: one holder gets both sides' decisions and shows both seats online.
- **E021-BOT-SEAT**: a bot's seat is always `online`.
- **E022-FIRST-HELLO-STARTS-A-BOT-GAME**: in a match against a bot, the first `hello`
  builds the session, which starts the game itself (BG-22 Q005): its events reach the
  client live, after the catch-up.
- **E023-CLIENT-GONE**: answers and events for a socket whose client has gone are
  dropped; the connection ends without error.

**Out of Scope**

- Spectators and their channel (M4), `/ws/lobby` (M4), `/ws/bot` and the long-polling bot
  API (M3), chat (M4), decision deadlines and clocks (M6).
- An Origin check on unsafe REST methods: left to ADR-010 (Q004).
- Rate limits and per-user connection limits; a `hello` timeout (Q007).
- Fan-out across server instances (PostgreSQL `LISTEN`/`NOTIFY`, ADR-005).
- The frontend client (BG-26), the exported contract (BG-25), Compose (BG-29), the
  browser tests (BG-30).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the dependency, the settings and the
  import contract; the two use cases; the pure parts of the socket (origins, command and
  answer mapping, presence); the per-connection event feed; the connection (reader,
  sender, queue, aborts); the hub of match channels and its listeners; the route and the
  composition root; integration tests through `TestClient`; properties and the stateful
  test; the documents; validation and a manual run.
- **One sender per connection.** Everything a connection sends goes through one FIFO,
  drained by one task that also performs the catch-up reads, so the order of the queue is
  the order of the socket: the hello's catch-up comes before the live events queued after
  it, and the connection can skip the events it has sent and heal any gap (Q010, Q011).
- **The application decides what a participant may know.** `GetParticipation` and
  `CatchUp` check the principal like every use case (FR-205); the socket only maps
  messages, routes deliveries and keeps its own queue (ADR-002).
- **Technology.** FastAPI's WebSocket route over Starlette's `WebSocket`; uvicorn serves
  it with the `websockets` library (Q001); Pydantic models of the protocol on the wire;
  `asyncio` queues and tasks; Hypothesis for properties and a stateful machine.
- **Integration points.**
  - `backend/server/src/backgammon_server/application/`: `participation.py`,
    `catch_up.py` (new); `loading.py`, `get_match_snapshot.py`, `__init__.py`.
  - `backend/server/src/backgammon_server/api/`: `origins.py`, `commands.py`,
    `feed.py`, `connection.py`, `channels.py` (new); `paths.py`, `app.py`,
    `__init__.py`.
  - `backend/server/src/backgammon_server/infrastructure/settings.py`,
    `backend/server/src/backgammon_server/main.py`.
  - `backend/server/pyproject.toml`, `uv.lock`, the root `pyproject.toml` (one contract).
  - The documents of F019.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (a thin delivery layer; only `main` wires;
  protocol models stay in `api/`)
- `ADR-004 - Event-sourced match decider` (events published after the commit; the fold)
- `ADR-005 - Real-time protocol` (the endpoint, `hello`, replay or snapshot, ids, the
  single writer, in-process fan-out)
- `ADR-003 - Server-authoritative legal-move graph` (the graph in `decision_required`)
- No new ADR: the decisions below refine ADR-005 in the delivery layer and are recorded
  as Q### entries; ADR-010 (planned) will cover authentication and CSRF as a whole.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y221-OBSERVER-PATTERN: the match channels subscribe to the event and decision buses
    and fan out to their connections (C010).
  - Y222-COMMAND-PATTERN: each frame maps to one `TurnCommand` with its own id (C007).
  - Y100-SINGLE-RESPONSIBILITY, Y102-SEPARATION-OF-CONCERNS, Y107-COHESION: one module
    per concern of the socket (origins, mapping, feed, connection, hub).
  - Y103-DEPENDENCY-INJECTION: the hub, connections and use cases get everything through
    their constructors; the composition root wires them.
  - Y314-MAGIC-NUMBERS: the replay limit, the queue size, the frame size and the close
    codes are named constants.
  - Y404, Y406, Y407, Y412, Y413, Y414-PROPERTY-TESTING, Y415-TDD, Y416.
- **Anti-patterns avoided:** Z100-TIGHT-COUPLING (the connection knows the hub through a
  protocol), Z102-GOD-OBJECTS (the hub routes, the connection talks, the feed orders),
  Z113-SPECULATIVE-GENERALITY (no spectators, lobby or rate limits), Z200-LEAKY-ABSTRACTION
  (no repository reached from `api/`), Z300 and Z303 (real use cases and in-memory
  stores, fakes only for sockets that must stall), Z304-MISSING-EDGE-CASES (E001 to
  E023).
- **Python:** PY102-USE-PROTOCOLS (`FrameSocket`, `ChannelHub`, `ChannelUseCases`),
  PY105-NEWTYPE, PY107-LITERAL-TYPES, PY108-FINAL, PY109-AVOID-ANY, PY118-STRICT-MODE,
  PY201-PUBLIC-API, PY301-FROZEN-DATACLASSES and PY319 (the new values),
  PY400 to PY405, PY500-SPECIFIC-EXCEPTIONS (only the two error boundaries catch
  `Exception`, as BG-22's session does, and they log), PY501, PY507, PY510-LOGGING-EXCEPTIONS,
  PY511-ASSERT-FOR-BUGS.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC (listeners are async and never
  wait; the hub's routing methods are sync; no port mixes the two), PZ103 (frames are
  parsed, never cast), PZ115 (behaviour in plain classes, values in frozen dataclasses),
  PZ201-GLOBAL-STATE (no module-level hub), PZ203-SHARED-MUTABLE-REFS (each connection
  owns its queue and its view of the log).

## Detailed Component Design

- **C001-SETTINGS**: `infrastructure/settings.py` gains `allowed_origins:
  tuple[str, ...]`, read from `BG_ALLOWED_ORIGINS` (F002): a before-validator splits the
  text on commas and drops empty entries; an after-validator puts each origin in
  canonical form (V001) and drops repeats; a model before-validator fills the default by
  environment, `DEVELOPMENT_ORIGINS` in development and none in production.
  - **Follows:** Y314, PY107. **Avoids:** PZ201.
- **C002-PARTICIPATION**: `application/participation.py`: **A010-GET-PARTICIPATION**,
  `GetParticipation(unit_of_work=...)`, `async execute(principal, match_id) ->
  Participation`: load the match, `require_participant` (the sides), `load_players`.
  Raises `MatchNotFoundError`, `NotAParticipantError`, `UserNotFoundError` (corrupt data).
  - **Follows:** Y100, Y103. **Avoids:** Z200.
- **C003-CATCH-UP**: `application/catch_up.py`: **A011-CATCH-UP**,
  `CatchUp(unit_of_work=...)`, `async execute(principal, match_id, *, after: int, most:
  int) -> MissedEvents | MatchSnapshot` (L005); **A012-FOLD-EVENTS**,
  `fold_events(state: MatchState | None, events: Iterable[RecordedEvent]) ->
  tuple[FoldedEvent, ...]`, each event with the match after it. Raises `ValueError` for a
  negative `after` or `most` (a programming error of the caller).
  - **Follows:** Y100, PY302. **Avoids:** Z203 (the engine folds; nothing is restated).
- **C004-LOADING**: `application/loading.py` gains **A013-LOAD-PLAYERS**, `async
  load_players(uow, record) -> tuple[Player, Player]`, White's then Black's, raising
  `UserNotFoundError` for a seat whose user is missing; `GetMatchSnapshot` uses it
  instead of its private helper.
- **C005-PATHS**: `api/paths.py` gains `MATCH_CHANNEL_PATH`
  (`"/ws/matches/{match_id}"`) and `match_channel_path(match_id)`.
- **C006-ORIGINS**: `api/origins.py`: **A002-ADMITS-ORIGIN**,
  `admits_origin(origin: str | None, allowed: frozenset[str]) -> bool`: true without an
  `Origin`, otherwise exactly when it is on the allowlist.
- **C007-COMMANDS**: `api/commands.py`, pure mappings:
  - `type CommandMessage = RollMessage | ... | ReadyMessage`, the seven game commands;
  - **A003-TURN-COMMAND**, `turn_command(match_id, message) -> TurnCommand` (M007);
  - **A004-ANSWERS**, `ack_message(cmd_id, outcome)`, `error_message(cmd_id, refusal)`
    (a BG-23 `ErrorResponse` as an `error`), `invalid_frame_message(error)`,
    `hello_first_message(cmd_id)`, `unsupported_version_message(version)`.
  - **Follows:** Y222, PY107. **Avoids:** PZ103.
- **C008-FEED**: `api/feed.py`: `REPLAY_LIMIT = 200`; **A005-MATCH-FEED**, `MatchFeed`,
  one connection's view of its match's log: the `seq` it has sent and the match after
  it; `async catch_up(after)`, `async events(batch)`, `async decision(decision)`, each
  returning the server messages to send now (L004).
  - **Follows:** Y100, Y102. **Avoids:** Z102.
- **C009-CONNECTION**: `api/connection.py`: `CloseCode` (each with its fixed
  `reason`), `MAX_FRAME_SIZE = 4096`, `SEND_QUEUE_LIMIT = 64`, the `FrameSocket` and
  `ChannelHub` protocols, `ConnectionPorts` (the hub, the sessions, the catch-up and the
  queue's size, which every connection shares, like BG-22's `SessionPorts`), and
  **A006-CONNECTION**, `Connection(socket, *, principal, participation, ports)`: a reader
  task, a sender task, the bounded queue between, the `deliver_events`,
  `deliver_decision` and `deliver_presence` entry points for the hub, `abort(code)`, and
  `async serve()` (L002, L003, L007).
  - **Follows:** Y103, PY102. **Avoids:** PZ113, PZ203.
- **C010-CHANNELS**: `api/channels.py`: the `ChannelUseCases` protocol,
  **A014-PRESENCE-OF**, `presence_of(white, black, connected) -> PresenceMessage`, and
  **A007-MATCH-CHANNELS**, `MatchChannels(use_cases, *, allowed_origins,
  queue_limit=SEND_QUEUE_LIMIT)`: `async serve(websocket, match_id)` (the handshake
  of L001, then the connection), `join(connection) -> PresenceMessage` and
  `leave(connection)` (L006), the listeners `async on_events(match_id, events)` and
  `async on_decision(decision)`, `close()`; **A008-ROUTER**,
  `match_channel_router(channels) -> APIRouter`.
  - **Follows:** Y221, Y103. **Avoids:** Z100, PZ201.
- **C011-APP**: **A009-CREATE-API**, `create_api(..., channels: MatchChannels | None =
  None)` includes the socket's router when given; the REST API is unchanged.
- **C012-COMPOSITION-ROOT**: `main.py` (F017): wiring only.
- **C013-PACKAGES-AND-CONTRACTS**: `backend/server/pyproject.toml` (the dependency,
  `websockets` in deptry's DEP002 ignores), `uv.lock`, the contract of F018 appended to
  the root `pyproject.toml`.
- **C014-DOCS**: F019.
- **C015-TEST-SUPPORT**: `backend/server/tests/server_sockets.py`: a `SocketRig` (the use
  cases, the sessions, the real buses and the hub over an in-memory database, with a
  seeded or scripted dice source and in-process agents), a `Peer` (one test client's
  socket: sends messages, reads frames with a bounded wait, parses each with the
  protocol), command builders with fixed UUIDv7 ids, and a two-person match builder.

**Public interface: A001-MATCH-CHANNEL**

- Method: GET with a WebSocket upgrade; path `/ws/matches/{match_id}`.
- Request: the `bg_session` cookie; the browser's `Origin`; then `ClientMessage` frames.
- Response: 101 on upgrade, then `ServerMessage` frames; HTTP 403 for a refused `Origin`;
  the close codes of M001.

**Algorithms**

- **L001-HANDSHAKE** (`MatchChannels.serve`):
  1. `Origin` present and not allowed: close before accepting (HTTP 403), log a warning.
  2. Accept. If the channels are closed: close 1012.
  3. `authenticate` the cookie: an `AuthenticationError` closes 4401.
  4. The match id must fully match `IDENTIFIER_PATTERN` within `MAX_IDENTIFIER_LENGTH`:
     otherwise close 4404.
  5. `GetParticipation`: `NOT_FOUND` closes 4404, `FORBIDDEN` 4403, anything else 1011
     (logged); the code comes from `refusal_for`.
  6. Build the `Connection` and `serve()` it until it ends; forget it afterwards.
- **L002-HELLO** (the reader): version check (F008); `join` the hub (it returns the
  presence now, and tells the others when presence changed); queue the catch-up from
  `last_seq`, then that presence; await `pending_decisions(principal, match_id)` and
  queue each decision. A closed registry aborts with 1012.
- **L003-COMMAND** (the reader): before `hello`, answer `INVALID_MESSAGE`; otherwise
  `submit` the mapped command and queue the `ack`, or the `error` of `refusal_for`,
  logging a failure; on `MatchSessionClosedError`, abort with 1012.
- **L004-SENDER** (`MatchFeed` in the sender task), with `seq` and `state` the last event
  sent and the match after it:
  - a catch-up asks `CatchUp` (`after`, `most=REPLAY_LIMIT`): `MissedEvents` become
    `event_message(seq, event, state)` for each, `MatchSnapshot` becomes one `snapshot`
    (`snapshot_view`); `seq` and `state` follow;
  - a live batch: each event at or below `seq` is skipped; the next one is folded
    (`fold_events`) and sent; a later one triggers a catch-up from `seq` first, after
    which it is at or below `seq`;
  - a decision: ahead of `seq`, catch up first; then sent if its `turn_id` equals `seq`,
    dropped otherwise.
- **L005-CATCH-UP** (the use case): load the match and check the participant; if
  `after <= version` and `version - after <= most`, read the whole log once, fold it
  (`fold_events` from nothing) and return the events after `after`, with the final state
  and version of that same read; otherwise read the players and return the snapshot of
  the loaded match.
- **L006-PRESENCE**: `presence_of(white, black, connected)`: each side `online` when its
  player is a bot or its user is among the users of the joined connections; `join` and
  `leave` compare the presence before and after and, when it changed, deliver it to every
  other joined connection of the match; a match whose last connection leaves is
  forgotten.
- **L007-ENDING** (`Connection.serve`): run the reader, the sender and a wait on the
  abort signal; when the first ends, cancel the others, leave the hub (synchronously, so
  that it happens even if the task is cancelled), wait for the cancelled tasks with
  `asyncio.wait` (not `gather`, which would replace a cancellation of the serving task
  by its children's), then close the socket: 1011 if a task failed (logged), the abort's
  code if aborted (a client that has gone makes the close a no-op), nothing if the client
  left or the sender closed after the unsupported-version error. Queue overflow and
  `close()` abort; the reader returns on a disconnect, aborts on an oversized frame or a
  closed registry, and ignores the frames that follow a queued close.

## Data Model

- **M001-CLOSE-CODES** (`CloseCode`, an `IntEnum`), each with a fixed reason:

| Code | Name | When | What a client does |
|---|---|---|---|
| HTTP 403 | (no socket) | `Origin` not on the allowlist | Nothing: it is misconfigured or hostile |
| 1009 | `MESSAGE_TOO_BIG` | A frame over 4,096 characters | Nothing: it is a bug |
| 1011 | `INTERNAL_ERROR` | The server failed | Reconnect with backoff |
| 1012 | `SERVICE_RESTART` | The server is stopping | Reconnect with backoff, resend unanswered commands |
| 1013 | `TRY_AGAIN_LATER` | The connection's send queue overflowed | Reconnect at once, `hello` with its `last_seq` |
| 4401 | `NOT_AUTHENTICATED` | No cookie, or an unknown or expired session | Start a guest session, then reconnect |
| 4403 | `FORBIDDEN` | The principal holds no seat in the match | Stop |
| 4404 | `NOT_FOUND` | No such match, or a malformed id | Stop |
| 4426 | `UNSUPPORTED_PROTOCOL_VERSION` | `hello` names another version | Stop, and load the current app |

- **M002-PARTICIPATION**: `Participation(match_id, sides: frozenset[Side], white: Player,
  black: Player)`, a frozen, slotted dataclass.
- **M003-MISSED-EVENTS**: `FoldedEvent(recorded: RecordedEvent, state: MatchState)` and
  `MissedEvents(events: tuple[FoldedEvent, ...], state: MatchState, version: int)`, the
  match after the last missed event (or now, when none was missed); frozen and slotted.
- **M004-OUTGOING**: what a connection's queue holds, private frozen dataclasses: a ready
  message (`ack`, `error`, `presence`), a catch-up from a `seq`, a published batch, a
  pending decision, and a close request (used after `UNSUPPORTED_PROTOCOL_VERSION`).
- **M005-SETTINGS**: `Settings.allowed_origins: tuple[str, ...]` (C001).
- **M006-ERROR-CODES** of the socket's answers, from `refusal_for` and the parser:

| Error | `code` |
|---|---|
| `InvalidMessageError` (the parser), a command before `hello` | `INVALID_MESSAGE` |
| `hello` with another version | `UNSUPPORTED_PROTOCOL_VERSION` |
| `StaleTurnError` | `STALE_TURN` |
| `WrongPhaseError`, `WrongSideError`, `CubeUnavailableError` (and its subclasses), `UnknownPlayError` | `WRONG_PHASE`, `WRONG_SIDE`, `CUBE_UNAVAILABLE`, `UNKNOWN_PLAY` |
| `RoleRequiredError`, `NotAParticipantError` | `FORBIDDEN` |
| `MatchNotFoundError` | `NOT_FOUND` |
| anything else (logged) | `INTERNAL_ERROR`, with BG-23's generic message |
| `MatchSessionClosedError` | none: the socket closes with 1012 |

- **M007-COMMAND-MAPPING**: `roll` → `RollDice`; `submit_play` → `ChoosePlay(play_id)`;
  `offer_double` → `Double`; `respond_double` → `AnswerDouble(take=response == "take")`;
  `offer_resign` → `Resign(level)` (the inverse of the protocol's `WIN_LEVELS`);
  `respond_resign` → `AnswerResignation(accept)`; `ready` → `StartNextGame`. The
  `cmd_id` becomes `CmdId(str(cmd_id))`, its canonical text, and the `turn_id` a
  `TurnId`.
- **Validation rules:**
  - **V001-ORIGIN-FORMAT**: an allowed origin is `http` or `https`, a host, an optional
    port, and no user, path, query or fragment; it is stored lower-case, with the
    default port dropped and an IPv6 host in brackets.
  - **V002-MATCH-ID**: 1 to 64 characters of `[A-Za-z0-9_-]`, the protocol's identifier.
  - **V003-FRAME-SIZE**: at most 4,096 characters of text, or bytes.
  - **V004-PROTOCOL-VERSION**: `hello.protocol_version == PROTOCOL_VERSION` (1).
- **Immutability.** The new values are frozen and slotted (PY301, PY319); the queue items
  are private and frozen; the hub's rooms and the feed's `seq` are the only mutable state,
  each owned by one object (PZ203).

## Testing Strategy

**Unit Test Scenarios**

- **U001-SETTINGS-ORIGINS**: the defaults (development, production); a list with spaces,
  case, default ports, an IPv6 host, repeats and an empty entry; each invalid form (no
  scheme, `ftp`, a path, a query, a user, no host, a bad port) refused naming
  `BG_ALLOWED_ORIGINS` (F002, V001).
- **U002-PACKAGE**: the runtime dependencies include `websockets`; the application and
  the delivery layer export exactly their modules' public names; the new values are
  frozen and slotted (F001, F016).
- **U003-GET-PARTICIPATION**: one side against a bot; both in hot-seat; the players;
  `NotAParticipantError` for a stranger and for an administrator; `MatchNotFoundError`
  (F016, E006).
- **U004-CATCH-UP**: replays of none, some, exactly `most`; a snapshot for `most + 1`, for
  `after` beyond the version, for `after` 0 on a long match; the states are the folds;
  `NotAParticipantError`; `ValueError` for negative arguments (F009, E009 to E011).
- **U005-ORIGINS**: none passes, a listed one passes, an unlisted one, `null` and a case
  variant fail (F004, E001 to E003).
- **U006-COMMAND-MAPPING**: each of the seven messages maps to its `TurnCommand`
  (parametrised); every wire level has an engine level (F012, M007).
- **U007-ANSWERS**: an `ack` keeps the id and the duplicate flag; `error_message` of each
  row of M006 (refusals of the application and the engine, a failure with the generic
  message); an invalid frame keeps its readable `cmd_id`; hello-first and
  unsupported-version messages (F007, F008, F012).
- **U008-PRESENCE-OF**: bots online, connected users online, others offline, hot-seat
  both (F013, E020, E021).
- **U009-FEED**: a replay and a snapshot set `seq`; live events after the catch-up are
  sent once; repeats are skipped; a gap catches up first; a current decision is sent
  with its graph; a stale one is dropped; one ahead catches up first (F009 to F011, E015,
  E016).
- **U010-HUB-ROUTING**: events reach every joined connection of the match and no other;
  decisions reach the holder's connections only; presence is delivered to the others
  only when it changes; leaving the last connection forgets the match; `close()` aborts
  every connection (F010, F011, F013, F015). Shown end to end by I009, I010 and I012;
  the hub's own tests add what reaches a match nobody follows (it arrives through the
  catch-up) and a handshake whose use case fails (1011, logged).
- **U011-CONNECTION-OVERFLOW**: with a socket that never finishes sending, the queue fills
  and the connection closes with 1013 (F014); with fake sockets, the same tests show the
  first abort's code standing, a gone client's close ignored, a failing task closing
  with 1011 and logged, a client that left while the sender wrote ending without a close,
  the frames after a refused `hello` ignored, and a frame without a payload refused.

**Integration Test Scenarios** (Starlette's `TestClient`, one per test, in a `with`
block so that every socket shares the app's event loop)

- **I001-ORIGIN**: a disallowed origin and `null` are refused at the handshake; a listed
  origin and no origin connect (S001, F004).
- **I002-AUTHENTICATION**: no cookie, an unknown session and an expired one close with
  4401 (S001, F005, E004).
- **I003-AUTHORIZATION**: an unknown match and a malformed id close with 4404; a stranger
  and an administrator without a seat with 4403 (S007, F006, E005, E006).
- **I004-HELLO-AND-REPLAY**: `hello` with 0 against a bot replays the log, then
  `presence` (both online), then the game the first `hello` started arrives live, then
  the decision of the person (E022); `hello` with a later `seq` replays only what follows
  (S002, F008, F009).
- **I005-SNAPSHOT**: a hot-seat match of more than 201 events: `hello` 0 gets a
  `snapshot` at the version; `hello` one event short of 200 behind gets the replay;
  `hello` beyond the log gets a snapshot (S002, E009, E011).
- **I006-COMMANDS**: a valid command is acknowledged after its events; resending its
  `cmd_id` gets `duplicate: true` and no event; a stale `turn_id` gets `STALE_TURN`; an
  illegal action gets the engine's code; a command before `hello` gets
  `INVALID_MESSAGE` (S003, S004, F012, E007).
- **I007-FRAMES**: invalid JSON, an unknown type and a bad field get `INVALID_MESSAGE`
  with the readable `cmd_id` or `null`; a binary frame is read; an oversized frame closes
  with 1009 (F007, E012 to E014).
- **I008-PROTOCOL-VERSION**: `hello` version 2 gets the error, then close 4426 (S005).
- **I009-DECISIONS-TO-THE-ACTING-SEAT**: in a two-person match, only the acting seat's
  connection gets `decision_required`, and the other gets the events; a probe frame shows
  nothing else was queued for it (S006, F011).
- **I010-PRESENCE**: in a two-person match, each `hello` gets the presence; a second
  person joining and leaving updates the first; a second tab changes nothing (S006,
  F013, E019).
- **I011-SECOND-HELLO**: a later `hello` on the same connection replays from its
  `last_seq` and re-sends the pending decision (E008).
- **I012-SHUTDOWN**: closing the channels closes an open socket with 1012 and refuses a
  new one; closing the match sessions makes a command close the socket with 1012
  (F015, E018).
- **I013-SCRIPTED-MATCH**: a person plays a 3-point match against the Random bot (an
  in-process agent with a seeded policy) over the socket with seeded dice, answering
  each current decision, until `match_won`; every command acknowledged once, the events
  gap-free from 1, the client's final view equal to the stored match (S003, S009).
- **I014-COMPOSITION-ROOT**: `create_app` serves the socket; production refuses a
  browser origin by default and development admits the Vite one; a 1-point match
  against the real Random bot in the real process pool, played over the socket to its
  end; the lifespan closes the channels, the sessions and the pool (F017, S009).
- **I015-OPENAPI-UNCHANGED**: the app with the socket has exactly the REST app's OpenAPI
  document (F003).
- **I016-STATEFUL-RECONNECTS**: a Hypothesis state machine plays a hot-seat match over
  sockets that it opens, drops (also right after sending a command, before its answer)
  and reopens, resending unanswered commands and old ones: every resend of an applied
  command is a duplicate, no command is applied twice, every connection's events are
  gap-free and in order, and after each catch-up the client's view is the stored match
  (S002 to S004, E017).
- **I017-BACKEND-GATES**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports`, pre-commit on every changed file; the server's tests three times
  in a row (S011, N007).

**Property Test Scenarios** (Hypothesis, Y414)

- **U012-PROP-CATCH-UP**: along random match walks stored in the in-memory database, for
  any `after` and `most`, `CatchUp` replays exactly the events after `after` with the
  folded states when the gap fits, and otherwise returns the snapshot of the match now
  (F009).
- **U013-PROP-FEED**: for any catch-up point and any sequence of live batches drawn from
  the log (repeats, overlaps and gaps included) and decisions, the feed sends every
  event after the catch-up point exactly once, in order, each with the stored state, and
  only current decisions (F010, F011).

**Test Data Requirements**

- **T001-USERS**: BG-21's users (`ALICE`, `BOB`, `ADMIN`, `RANDOM`), with sessions stored
  in the rig's database; an expired session from the manual clock.
- **T002-MATCHES**: matches against the Random bot and in hot-seat from `StartMatch`; a
  two-person match (Alice and Bob) stored through a unit of work; a long hot-seat match
  played through `HandleTurnCommand` with seeded dice.
- **T003-COMMAND-IDS**: fixed UUIDv7s from one timestamp and a counter.
- **T004-WALKS**: BG-19's `match_walks()` strategy for the properties.

## Risk Assessment

- **R001-WHOLE-LOG-FOLD**: `CatchUp` folds the whole log to give each replayed event its
  state, a cost that grows with the match: replaying 200 events took 3.3 ms on a log of
  300 events (a 5-point match), 11 ms on 1,000 and 34 ms on 3,000 (a long money
  session), on the event loop. Impact low in M2, probability certain. Mitigation:
  measured; M3 can fold from a stored snapshot older than `after` when one exists.
- **R002-UVICORN-DEFAULTS**: uvicorn accepts frames up to 16 MiB before the app sees
  them, pings every 20 s and closes after 20 s without a pong. Impact low (the app
  closes frames over 4 KiB with 1009). Mitigation: BG-29 may pass `--ws-max-size`.
- **R003-TEST-CLIENT-CANCELLATION**: `TestClient` cancels the app as soon as a test leaves
  a socket's block, so cleanup that awaits could be cut short. Impact medium (flaky
  presence tests), probability certain. Mitigation: leaving the hub is synchronous and
  runs first; tests read only frames that must come, with a bound.
- **R004-PRODUCTION-ORIGINS**: production allows no browser origin until
  `BG_ALLOWED_ORIGINS` is set. Impact medium (a deployment where no browser can play),
  probability medium. Mitigation: refusals are logged with the origin; BG-29 and hosting
  set the variable; documented in `AGENTS.md` and the handshake page.
- **R005-PARALLEL-MERGE**: BG-25 may edit `main.py`, `api/app.py`,
  `backend/server/pyproject.toml` and `uv.lock` at the same time. Impact low,
  probability medium. Mitigation: additive edits, listed in the plan; `uv lock` after the
  rebase.
- **R006-ORDER-OF-ANSWERS**: a command's `ack` follows its events, and the decision it
  leads to may come before or after the `ack`. Impact medium (a client that waits for the
  `ack` before showing a decision would stall), probability low. Mitigation: documented
  on the handshake page; BG-26 handles any order; the tests accept both.
- **R007-GUEST-SESSION-OVERWRITE**: BG-23's R006 stays open until ADR-010 (Q004).
  Impact low, probability low.
- **R008-LARGE-DECISIONS**: a double's graph reaches 400 KB and about 12 to 17 ms of CPU
  in the sender. Impact low (one task, between frames), probability low. Mitigation:
  measured; compression on the wire (N008).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that
BG-25, BG-26, BG-29, BG-30 and M3 can rely on them.

### Q001-WEBSOCKET-LIBRARY
**Question:** uvicorn needs a WebSocket implementation. `websockets` or `wsproto`?

**Decision:** `websockets>=17.4,<18` (17.4, uploaded 2026-10-30, no dependencies), a
runtime dependency of `backgammon-server`, listed in deptry's DEP002 ignores like uvicorn
since no module imports it. An import contract keeps it that way (F018).

**Rationale:** uvicorn's `auto` setting prefers it, through its maintained sans-I/O
implementation; it has no dependencies and C speed-ups; uvicorn negotiates
`permessage-deflate` with it by default, which shrinks the graphs of `decision_required`
twentyfold (N008); and it ships an asyncio client, which the manual check uses and the
bot SDK (M3) can use. `wsproto` is pure Python and has no client. The upper bound keeps
the next major version for Dependabot to propose.

**Impact:** U002; `uv.lock`; the manual run.

### Q002-ENDPOINT-AND-MODULES
**Question:** Where does the socket live, and how is it split?

**Decision:** the route `/ws/matches/{match_id}`, outside `/api/v1` as ADR-005 has it,
in five new modules of `api/`: `origins.py`, `commands.py`, `feed.py`, `connection.py`
and `channels.py`. `create_api` includes the route when the composition root passes the
channels; FastAPI leaves WebSocket routes out of the OpenAPI document.

**Rationale:** one concern per module (Y100); BG-23's tests build REST-only apps, which
stay valid; BG-25's exported document is unchanged (I015).

**Impact:** U002; I015.

### Q003-ORIGIN-ALLOWLIST
**Question:** How is cross-site WebSocket hijacking refused?

**Decision:** before accepting, a socket whose `Origin` header is not on
`BG_ALLOWED_ORIGINS` is closed, so the handshake fails with HTTP 403 and no WebSocket
opens. The list defaults to `http://localhost:3000` and `http://127.0.0.1:3000` in
development and to nothing in production; entries are canonical origins (V001). A
socket without `Origin` passes, and the cookie decides. Each refusal is logged as a
warning with the origin, so that a deployment that forgot its own origin sees why (the
default logging shows warnings, not information). The check comes first, before the
cookie is read.

**Rationale:** browsers always send `Origin` on a WebSocket handshake, and a hostile page
cannot forge it, so the allowlist stops hijacking; a client without `Origin` is not a
browser and cannot ride a visitor's cookie, so refusing it would add friction and no
safety. Checking first means a cross-site page cannot tell whether its visitor has a
session. Production has no safe default: its origin is the deployment's, and an empty
list fails closed and visibly. Vite's development proxy forwards the browser's
`Origin`, hence the development defaults.

**Impact:** U001, U005, I001, I014; BG-29 sets the variable; `AGENTS.md`.

### Q004-REST-UNSAFE-METHODS
**Question:** BG-23's R006 and Q019: should the allowlist also guard REST's unsafe
methods now?

**Decision:** no; ADR-010 (M3) decides CSRF for REST as a whole. The allowlist is a
setting and `admits_origin` a pure function, so a middleware can reuse both.

**Rationale:** SameSite=Lax and JSON bodies already keep every route that changes a
user's data out of reach of a cross-site request; the gap left (a cross-site form that
replaces a guest's session, BG-23 R006) costs a guest its unfinished matches, which M2
cannot recover anyway. An Origin check on REST has pitfalls of its own that deserve that
design (same-origin requests under a strict referrer policy send `Origin: null`).

**Impact:** R007; out of scope.

### Q005-REFUSALS-AFTER-ACCEPT
**Question:** Refuse an unauthenticated or unauthorised socket at the handshake (an HTTP
status), or accept it and close it with a code?

**Decision:** accept, then close with a code of M001 and a fixed reason: 4401, 4403,
4404. Only the origin is refused at the handshake.

**Rationale:** a browser cannot read the status of a failed handshake: every failure is
1006 to it, so BG-26's `WsClient` could not tell an expired session (start a new one) from
a network drop (retry). Close codes reach it. The origin is the exception because a
hostile page deserves no socket at all.

**Impact:** I002, I003; BG-26's reconnect policy.

### Q006-CLOSE-CODES
**Question:** Which close codes, and what does each mean?

**Decision:** M001. Application refusals are 4000 plus the HTTP status REST gives the
same refusal (4401, 4403, 4404), and 4426 (426 Upgrade Required) for an unsupported
protocol version; transport conditions use the registered codes 1009, 1011, 1012 and
1013. Reasons are fixed texts under 123 bytes.

**Rationale:** one mnemonic rule for the client; registered codes where one exists; RFC
6455 limits a close reason to 123 bytes, and fixed texts leak nothing.

**Impact:** `CloseCode`; the handshake page's table; BG-26 retries on 1011, 1012 and
1013, renews the session on 4401, and stops otherwise.

### Q007-HELLO-FIRST
**Question:** What may a client send before `hello`, and may it send `hello` again?

**Decision:** before its first `hello`, a connection receives nothing but answers to its
own frames, and a game command gets `INVALID_MESSAGE` without being run. `hello` may come
again at any time; each resynchronises the connection from its `last_seq`. There is no
`hello` timeout: uvicorn's keepalive pings close dead sockets, and a silent participant's
socket costs two tasks.

**Rationale:** joining the match (events, decisions, presence) at the first `hello`, right
before its catch-up, is what makes the stream gap-free (Q010); a command before it would
be answered while the client has not caught up. The handshake page already offers a
second `hello` to a client that sees a gap. `INVALID_MESSAGE` keeps the closed set of
codes (a new code would need a new protocol version).

**Impact:** I006, I011; E007, E008.

### Q008-UNSUPPORTED-VERSION
**Question:** BG-19 Q003 left BG-24 to fix what follows a refused version.

**Decision:** the server sends `error` `UNSUPPORTED_PROTOCOL_VERSION` with `cmd_id: null`
and the versions in its message, then closes with 4426 once the error is sent: the close
is queued behind the error, and the frames that still arrive meanwhile are ignored.

**Rationale:** a server speaks one version, so there is nothing to negotiate; the close
code is readable whatever version the client speaks, while the `error` helps a client of
this version's shape and a developer.

**Impact:** I008; BG-26 shows "please reload" on 4426.

### Q009-CATCH-UP-USE-CASES
**Question:** Delivery never touches repositories. What does the socket ask of the
application?

**Decision:** two use cases: `GetParticipation` at the handshake (the participant check,
the sides and both players, for presence), and `CatchUp` for every catch-up (the missed
events with the match after each, or the snapshot, under `most`). Both check the
principal with `require_participant`. `load_players` is shared with `GetMatchSnapshot`.

**Rationale:** the participant check is a rule (FR-205) and belongs to the use cases;
`GetMatchSnapshot` admits administrators, whom the socket refuses. The threshold is the
socket's (ADR-005), so it is an argument; the fold is the engine's.

**Impact:** U003, U004, U012.

### Q010-WHO-READS-THE-CATCH-UP
**Question:** Events committed between the catch-up read and the connection's
subscription could be lost or sent twice. Who reads the catch-up, and when?

**Decision:** the connection joins the hub at its first `hello`, then queues the catch-up
as an item; its sender task performs the read when it reaches that item, so every live
batch queued before it was committed before the read, and every batch after it is
compared with the `seq` the read gave.

**Rationale:** with one queue and one sender, the order of the queue is the order of the
socket: no lock, no buffer of held events, no window between a read and a subscription.

**Impact:** L002, L004; U009, U013, I016.

### Q011-EVENT-STREAM-AND-STALE-DECISIONS
**Question:** How does a connection keep its events gap-free and its decisions current?

**Decision:** the feed keeps the `seq` it has sent and the state after it; live events at
or below it are skipped, the next one is folded with `fold_events` and sent, and a later
one makes it catch up first. A decision is sent only when its `turn_id` equals that `seq`
(after a catch-up if it is ahead); one the stream has overtaken is dropped.

**Rationale:** clients get exactly the stream the handshake page promises, even after a
race or a second `hello`; a decision announced for a turn the client has already seen
pass would only earn a `STALE_TURN`. Every decision is a `PendingDecision` whose
`turn_id` is the version it was issued at (BG-22), so the comparison is exact.

**Impact:** U009, U013; the handshake page's ordering guarantees.

### Q012-SEND-QUEUE-AND-OVERFLOW
**Question:** What happens when a client reads too slowly?

**Decision:** each connection's queue holds at most 64 items (a ready message, a batch of
events, a decision or a catch-up); putting into a full queue closes the connection at
once with 1013, and it sends nothing more. The client reconnects and catches up with
`hello`.

**Rationale:** a slow client must not hold up its match session (ADR-005), and blocking a
listener would; dropping messages silently would break the stream; closing loses nothing,
since the catch-up restores everything. In a slice where people and bots wait on each
other, 64 items is many turns behind: only a stalled client gets there.

**Impact:** U011; BG-26 reconnects at once on 1013.

### Q013-PRESENCE
**Question:** When is a seat online?

**Decision:** while its holder has at least one connection to the match that has said
`hello`; a bot's seat always, since every bot of M2 decides in the server. Each `hello`
gets the current presence; the others get it when it changes.

**Rationale:** BG-19 Q016 (the whole presence, "a bot seat is online while its agent
runs"); counting from `hello` ignores sockets that never spoke the protocol; sending only
changes keeps the stream quiet when a second tab opens. External bots (M3) will report
their own connections.

**Impact:** U008, U010, I010.

### Q014-ERRORS-AND-SHUTDOWN
**Question:** How are failures answered, and what happens when the server stops?

**Decision:** M006 for answers; the reader catches every exception a command raises (an
error boundary, like BG-22's session) and logs failures. `MatchSessionClosedError` closes
the socket with 1012 and answers nothing. An unexpected exception in a connection's tasks
is logged and closes with 1011. At shutdown, the lifespan calls `MatchChannels.close()`
(1012 for every socket, and for new ones), then `shutdown_application`.

**Rationale:** BG-22 Q012 (report a failure the client cannot fix, or close); an `error`
for an interrupted command would invite the client to give it up, while a 1012 makes it
resend it with the same `cmd_id` after reconnecting, the recovery ADR-005 designed.

**Impact:** U007, I012.

### Q015-FRAME-LIMITS
**Question:** Which frames are read?

**Decision:** text frames, and binary frames holding UTF-8 JSON, up to 4,096 characters
(bytes); longer ones close with 1009.

**Rationale:** the longest client message is under 200 bytes; the protocol's parser reads
both kinds; a bound keeps a client from making the server parse megabytes (uvicorn
accepts 16 MiB).

**Impact:** I007; R002.

### Q016-ANSWER-ORDER
**Question:** In which order does a client see a command's answer, its events and the
next decision?

**Decision:** the command's events first (they are published inside the use case, after
the commit), then the `ack`; the decision the command leads to may come before or after
the `ack`. Nothing reorders them.

**Rationale:** BG-22's ordering note; holding events back until the `ack` would need a
buffer per command for no gain: a client that applies events by `seq` and matches answers
by `cmd_id` handles any order.

**Impact:** R006; the turn flow of `architecture.md` and the handshake page say so.

### Q017-COMPRESSION-AND-KEEPALIVE
**Question:** BG-19 suggested `permessage-deflate` for the large graphs. Does the app do
anything?

**Decision:** no: uvicorn's `websockets` implementation offers it by default, and
browsers accept it; its pings (every 20 s, 20 s to answer) close dead connections.

**Rationale:** N008's measurement; no code, no setting.

**Impact:** the manual run shows the negotiated extension.

### Q018-WIRING
**Question:** Who builds the hub and subscribes it to the buses?

**Decision:** the composition root: `create_app` builds `MatchChannels(application,
allowed_origins=settings.allowed_origins)`, adds it to `application.events` and
`application.decisions`, passes it to `create_api(..., channels=...)`, and closes it in
the lifespan. `Application` gains `get_participation` and `catch_up`; it satisfies the
`ChannelUseCases` protocol.

**Rationale:** BG-21 Q016 and BG-22 Q006 expected the listeners to be registered where
the server is wired (ADR-002's hand-wired root); `create_api` stays a pure builder.

**Impact:** I014; the test rig wires the same way.

### Q019-TESTS
**Question:** How is the socket tested without flakiness?

**Decision:** every integration test opens one `TestClient` in a `with` block, so the app,
its sessions and every socket share one event loop; the rig mirrors the composition root
with in-process agents and scripted or seeded dice; a `Peer` reads frames through the
socket's portal with a 10 s bound and parses each with the protocol, so every frame the
server sends is checked against the contract; absence is shown by a probe frame whose
answer must come next. The catch-up and feed properties run a twentieth of the profile's
examples, at least 25 (25 locally, 100 in CI), like BG-22's; the state machine, whose
examples open sockets, a fortieth, at least 10 (10 locally, 50 in CI), of 20 steps each.
The real process pool appears in one test.

**Rationale:** BG-22's lesson: wait for what must happen, never for time; BG-23's
`TestClient` habits; the state machine's examples each open sockets, so they are dearer
than BG-22's properties.

**Impact:** N007, N009; the plan's measurements.

### Q020-DOCS
**Question:** What is documented where?

**Decision:** the handshake page of the wire protocol chapter becomes the socket's
reference: the endpoint, the Origin allowlist and its setting, authentication, close
codes, `hello` and the catch-up, presence, decisions, commands and answers with their
order and codes, frames and compression, slow clients and shutdown. Its index line, the
REST page's settings table, the delivery layer section of `architecture.md` (and the
turn flow's order), `AGENTS.md`'s settings and the server README follow.

**Rationale:** BG-19 Q021 left the server's side of the page to BG-24; the DoD asks for
the WebSocket page with reconnect and error codes and for the message flows.

**Impact:** S010; `make docs`.
