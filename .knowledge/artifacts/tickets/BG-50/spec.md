# Spec: Bot API: bot WebSocket and REST long-poll

**File:** `.knowledge/artifacts/tickets/BG-50/spec.md`
**Task ID:** BG-50
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-50-bot-api`, uncommitted; Q003, Q007, Q009 and
Q011 are worth the owner's confirmation)

---

## Overview

- **Summary.** Open the seat contract to outside bots (ADR-005, FR-308, US-22). A bot
  authenticates with the Bearer token the operator issued (BG-49) and plays through one of
  two transports:
  - the REST long-poll pair: `GET /api/v1/bot/decisions?wait=N` returns the decisions its
    seats owe, waiting up to N seconds for one, and
    `POST /api/v1/bot/matches/{match_id}/commands` sends a command;
  - the bot socket `/ws/bot`: after `hello`, it pushes every decision the bot owes, in all
    its matches, and takes its commands.
  Either way the commands are the browser's (`cmd_id`, `turn_id`, acks, duplicates,
  `STALE_TURN`), through the same single-writer `MatchSessions`. A bot can also start a
  match against a built-in bot (`POST /api/v1/bot/matches`), read it, and check its token
  (`GET /api/v1/bot/me`). Abuse limits bound what a token can cost.
- **Problem.** BG-49 lets the operator issue tokens, but nothing accepts them: an outside
  AI cannot play, the SDK (BG-51) has nothing to speak to, and M3's last done-when
  criterion ("an SDK bot finishes a match with a token the operator issued") is out of
  reach.
- **Goals.** One seat contract for browsers and bots; a long-poll that is bounded, never
  blocks the event loop, never polls the database while it waits and leaks nothing when a
  client goes away; a socket that reuses BG-24's channel; a revocation that holds from the
  next call; a small rate limiter behind a port that BG-52 reuses.

## Success Criteria

- **S001-MESSAGES**: `backgammon_protocol` has the bot messages (a decision with its match
  id, turn id, kind, match view and numbered plays; the command envelope with a match id;
  acks and errors), the union of the seven game commands, the REST bodies, and the
  `LIMIT_REACHED` code; they are in the exported contract and the golden fixtures, and
  `PROTOCOL_VERSION` is 2 (AC 1).
- **S002-LONG-POLL**: `GET /api/v1/bot/decisions?wait=N` (0 to 30) answers the pending
  decisions at once, or when one arrives, or an empty list after N seconds; a client that
  disconnects ends its poll at once (AC 2).
- **S003-REST-COMMANDS**: `POST /api/v1/bot/matches/{match_id}/commands` submits through
  `MatchSessions.submit` with the bot's principal and answers the `ack` (duplicate flag
  included) or a refusal with its code (AC 3, AC 6).
- **S004-SOCKET**: `/ws/bot` authenticates with the Bearer token of the upgrade request and
  ignores cookies; after `hello` it sends every pending decision of every match the bot
  plays, then each new one, and takes commands; a revoked token's socket is closed (AC 4).
- **S005-BOT-MATCHES**: `POST /api/v1/bot/matches` starts a match between the bot and a
  built-in bot, in the formats people have; only this case lets a bot start a match (AC 5).
- **S006-LIMITS**: matches in progress per bot, calls per minute per token and one waiting
  poll per token, with the values of Q009, through a limiter behind a port with an
  in-memory adapter on an injected clock (AC 7).
- **S007-AUTH**: `GET /api/v1/bot/me` answers the bot's user; a missing, malformed,
  unknown or revoked token is 401 (4401 on the socket); bot endpoints ignore cookies and
  cookie endpoints ignore Bearer tokens (BG-49's AC 6 and 7).
- **S008-DOCUMENTED**: a Bot API page in the protocol chapter, with a long-poll session in
  `curl` and the socket flow; the message reference, the REST page, the overview, the
  bot-token page and `architecture.md` follow (AC 8, DoD).
- **S009-VALIDATED**: `make check` (contract drift included), `make docs`, `pre-commit` on
  the changed files; the backend packages touched stay at 100% line and branch coverage; a
  manual match over PostgreSQL with a token from `backgammon-bots`.

## Requirements Analysis

**Functional Requirements**

- **F001-COMMAND-UNION**: `CommandMessage`, the discriminated union of the seven game
  commands (every client message but `hello`), named in the schema export.
- **F002-BOT-MESSAGES**: `BotHelloMessage` (`hello`: `protocol_version`),
  `BotCommandMessage` (`command`: `match_id`, `command`), union `BotClientMessage`;
  `BotDecision` (`decision`), `BotAckMessage` (`ack`: `match_id`, `cmd_id`, `duplicate`),
  `BotErrorMessage` (`error`: `match_id`, `cmd_id`, `code`, `message`, `retry_after`),
  union `BotServerMessage`; REST bodies `BotDecisions` and `BotMatchRequest`; parsers
  `parse_bot_client_message` and `parse_bot_server_message`; mapper `bot_decision` (M001).
- **F003-VERSION**: `ErrorCode` gains `LIMIT_REACHED`; `PROTOCOL_VERSION` becomes 2; the
  browser's constant, its tests and the fixtures follow (Q003).
- **F004-BEARER**: the API reads `Authorization: Bearer <token>` and nothing else (no query
  string, no cookie), resolves it with `VerifyBotToken`, which now returns an
  `AuthenticatedBot` (the principal and the token's id), and counts the call against the
  token's rate (Q004, Q009).
- **F005-ME**: `GET /api/v1/bot/me` answers the bot's `UserView`.
- **F006-DECISIONS-USE-CASE**: `ListBotDecisions.execute(principal)`: a bot principal;
  the decisions it owes in each of its unfinished matches, oldest match first, building
  their sessions as `hello` does; a match that cannot be loaded is logged and skipped.
- **F007-LONG-POLL**: `GET /api/v1/bot/decisions?wait=N`, L001 (Q005).
- **F008-REST-COMMAND**: `POST /api/v1/bot/matches/{match_id}/commands`, a `CommandMessage`
  body read in JSON mode, answered 200 `BotAckMessage` or a refusal (Q006).
- **F009-START-BOT-MATCH**: `StartBotMatch.execute(principal, NewMatch)`: a bot principal,
  an opponent among the built-in bots (those with an agent), at most
  `MAX_MATCHES_IN_PROGRESS` unfinished matches per bot, checked under a lock; the bot plays
  White; the match's session is started at once (Q007).
- **F010-BOT-MATCH-ROUTES**: `POST /api/v1/bot/matches` (201 `MatchSnapshot`, `Location`)
  and `GET /api/v1/bot/matches/{match_id}` (the snapshot, through `GetMatchSnapshot`).
- **F011-SOCKET**: `/ws/bot`, L002 to L004 (Q008).
- **F012-LIMITER**: port `RateLimiter.acquire(key) -> timedelta | None`; adapter
  `InMemoryRateLimiter(limit=, window=, clock=)` (Q010).
- **F013-REFUSALS**: `LIMIT_REACHED` (429 with `Retry-After` for rates and polls, 409 for
  matches in progress); 401 on a bot route carries `WWW-Authenticate: Bearer`;
  `MatchSessionClosedError` over REST is 503 (Q011).
- **F014-WIRING**: `Application` gains `list_bot_decisions`, `start_bot_match` and
  `bot_calls`; `create_app` builds the `BotChannels`, subscribes them to the decision bus,
  passes them to `create_api` and closes them in the lifespan (Q012).

**Non-Functional Requirements**

- **N001-LAYERING**: the application imports no framework, protocol model or adapter and
  draws no randomness; `api/` imports no adapter; the import contracts are unchanged.
- **N002-NO-BLOCKING**: a waiting poll awaits an `asyncio.Event` with a timeout; no loop
  sleeps or reads the store while waiting; listeners only queue or set events.
- **N003-NO-LEAKS**: every task a poll or a socket starts is cancelled and awaited when it
  ends, normally, by a disconnect or by a failure; subscriptions and the waiting-poll slot
  are released in `finally` blocks.
- **N004-SECRETS**: a token is read only from the `Authorization` header; it never appears
  in a log, a message, a `repr` or a URL; a socket keeps the presented token for its
  re-checks in a private slot, as the ASGI scope keeps the header anyway.
- **N005-COVERAGE**: the server and protocol packages stay at 100% line and branch
  coverage.
- **N006-NO-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.

**Edge Cases**

- **E001-NO-TOKEN**: no header, another scheme, `Bearer` without a value: 401 / 4401.
- **E002-MALFORMED-TOKEN**: refused without a lookup (BG-49): 401 / 4401.
- **E003-COOKIE-ON-A-BOT-ROUTE**: a valid session cookie and no Bearer: 401 / 4401.
- **E004-BEARER-ON-A-COOKIE-ROUTE**: a valid token and no cookie on `/api/v1/me`, a match
  route or `/ws/matches/{id}`: 401 / 4401.
- **E005-REVOKED-MID-CONNECTION**: the socket's next command closes it with 4401 and is
  never applied; an idle socket is closed by the periodic re-check.
- **E006-POLL-TIMEOUT**: nothing arrives: `{"decisions": []}` after `wait` seconds.
- **E007-POLL-DISCONNECT**: the client leaves while its poll waits: the poll ends at once,
  its subscription and slot are released, no task remains.
- **E008-SECOND-POLL**: a second waiting poll of the same token: 429 with `Retry-After`;
  a poll with `wait=0` never waits and is allowed.
- **E009-DUPLICATE**: a repeated `cmd_id` gets the `ack` with `duplicate: true` on either
  transport, also across transports.
- **E010-STALE-TURN**: 409 `STALE_TURN`, or `error` `STALE_TURN` on the socket.
- **E011-ILLEGAL**: `UNKNOWN_PLAY` (422), `WRONG_PHASE` and the others (409); nothing is
  applied.
- **E012-NOT-A-PARTICIPANT**: 403 `FORBIDDEN` for another's match; 404 for no match.
- **E013-UNKNOWN-OPPONENT**: an opponent that is not a built-in bot: 422 `NOT_FOUND`.
- **E014-TOO-MANY-MATCHES**: 409 `LIMIT_REACHED`; concurrent starts cannot pass the limit.
- **E015-RATE**: the call past the limit: 429 / `error` `LIMIT_REACHED` with `retry_after`
  / close 4429 at a handshake; nothing is run.
- **E016-COMMAND-BEFORE-HELLO**: `error` `INVALID_MESSAGE`, not run.
- **E017-STALE-PUSH**: the socket never sends a decision older than one it sent for the
  same match, and never sends one twice; a second `hello` sends every pending one again.
- **E018-SHUTDOWN**: sockets close with 1012; waiting polls return at once.

**Out of Scope**

- Challenges between outside bots (M4, with the MCP server) and the M5 arena; a bot's
  list of matches; events on the bot socket; decision deadlines (M6).
- Settings for the limits (constants for now, Q009); rate limits keyed by client address
  (BG-52).
- The SDK (BG-51).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the protocol; the application's port,
  errors, values and use cases; the limiter adapter; the socket base class shared with
  BG-24; the Bearer dependency, the feed and the REST routes; the bot socket; the wiring;
  the contract, the browser's version and the docs.
- **Seats.** Outside bots hold client seats (BG-22 Q007): their decisions come through the
  decision bus like a browser's, so both transports wait on that in-process feed (one
  instance, ADR-005) and never poll the store.
- **Integration points.** `backgammon_protocol` (`bot.py`, `messages.py`, `mappers.py`,
  `vocabulary.py`, `schema.py`); the server's `application/` (`access.py`, `errors.py`,
  `ports.py`, `bot_tokens.py`, `verify_bot_token.py`, `start_match.py`, new
  `bot_decisions.py` and `start_bot_match.py`), `infrastructure/limits.py`, `api/` (new
  `bearer.py`, `bot_feed.py`, `bot_connection.py`, `bot_channels.py`, `bots.py`; changed
  `connection.py`, `errors.py`, `commands.py`, `views.py`, `paths.py`, `app.py`), and
  `main.py`; `contracts/`; the browser's protocol version and error sentences.

### Related ADRs

- `ADR-005 - Real-time protocol` (`/ws/bot` and the long-poll pair; one writer per match)
- `ADR-010 - Guest-only identity` (Bearer tokens for bots only; limits are adapters)
- `ADR-012 - Policy/Agent split` (built-in bots are agent seats; outside bots client seats)
- `ADR-003 - Legal-move graph` (bots get the leaves as a numbered list)
- `ADR-002`, `ADR-006` (layers; the contract is generated)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y101 (a sync limiter, an async feed), Y103, Y104 (the limiter is a port),
  Y221 (the feed observes the decision bus), Y222 (one command, one unit of work), Y406,
  Y415.
- **Anti-patterns avoided:** Z200 (no token in a log, message or URL), Z303 (real use cases
  over the in-memory store; fakes only for a socket that must stall), Z304 (E001 to E018),
  Z113 (no list of matches, no limit settings).
- **Python:** PY102, PY105, PY126 (the socket base class shares its implementation),
  PZ113 (no interface mixes sync and async), PY500, PY510 (error boundaries log).

## Detailed Component Design

- **C001-PROTOCOL**: `backgammon_protocol/bot.py` (the bot messages and bodies, the
  parsers), `messages.py` (`CommandMessage`, the shared check of a decision's actions),
  `mappers.py` (`bot_decision`), `vocabulary.py` (`LIMIT_REACHED`), `schema.py` (roots:
  `CommandMessage`, `BotClientMessage`, `BotServerMessage`, `BotDecisions`,
  `BotMatchRequest`).
- **C002-APPLICATION-VALUES**: `AuthenticatedBot(principal, token_id)` in `bot_tokens.py`;
  `RateLimitedError(retry_after)` and `TooManyMatchesError`, both `LimitReachedError`, in
  `errors.py`; `RateLimiter` in `ports.py`; `require_bot_player` in `access.py`.
- **C003-USE-CASES**: `ListBotDecisions` (`bot_decisions.py`), `StartBotMatch` and
  `MAX_MATCHES_IN_PROGRESS` (`start_bot_match.py`), `record_new_match` shared with
  `StartMatch` (`start_match.py`); `VerifyBotToken` returns an `AuthenticatedBot`.
- **C004-LIMITER**: `infrastructure/limits.py`: `InMemoryRateLimiter`.
- **C005-SOCKET-BASE**: `api/connection.py`: `SocketConnection`, the reader, sender,
  bounded queue, aborts and close of BG-24, which `Connection` (the match socket) and
  `BotConnection` extend.
- **C006-BEARER**: `api/bearer.py`: `BOT_SCHEME` (`HTTPBearer`, OpenAPI `BotToken`),
  `bearer_secret`, `authenticate_bot`, `count_call`, `bot_dependency`.
- **C007-FEED**: `api/bot_feed.py`: `BotFeed`: subscribers per bot user, `on_decision`,
  `wait` (L001), `close`.
- **C008-BOT-CONNECTION**: `api/bot_connection.py`: `BotConnection`, `BotConnectionPorts`.
- **C009-BOT-CHANNELS**: `api/bot_channels.py`: `BotUseCases`, `BotChannels` (the feed, the
  socket's handshake and connections, the decision-bus listener, `close`).
- **C010-ROUTES**: `api/bots.py`: `bot_router(channels)`: the five REST routes and the
  socket route; `api/paths.py`: `BOT_PREFIX`, `BOT_CHANNEL_PATH`, `bot_match_path`.
- **C011-MAPPINGS**: `api/commands.py`: `bot_ack_message`, `bot_error_message`;
  `api/views.py`: `bot_decision_view`; `api/errors.py`: the new refusals and headers.
- **C012-WIRING**: `main.py`: `BOT_CALLS_PER_MINUTE`, the limiter, the two use cases,
  `create_app` and its lifespan.

**Public interfaces**

| Method and path | Auth | Body | Answers |
|---|---|---|---|
| `GET /api/v1/bot/me` | Bearer | None | 200 `UserView`; 401, 429 |
| `GET /api/v1/bot/decisions?wait=N` | Bearer | None; `wait` 0 to 30, default 0 | 200 `BotDecisions`; 401, 422, 429 |
| `POST /api/v1/bot/matches` | Bearer | `BotMatchRequest` | 201 `MatchSnapshot` and `Location`; 401, 403, 409, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}` | Bearer | None | 200 `MatchSnapshot`; 401, 403, 404, 422, 429 |
| `POST /api/v1/bot/matches/{match_id}/commands` | Bearer | `CommandMessage` | 200 `BotAckMessage`; 401, 403, 404, 409, 422, 429, 503 |
| `GET /ws/bot` (upgrade) | Bearer | `BotClientMessage` frames | `BotServerMessage` frames; the close codes of M002 |

**Algorithms**

- **L001-LONG-POLL** (`BotFeed.wait(caller, timeout)`): if `timeout > 0` and the token
  already waits, refuse (`RateLimitedError`, the time left of that poll); hold the slot,
  subscribe a bell to the bot's user, then list the decisions; while none and time is
  left, wait for the bell (with the time left), clear it and list again; release the bell
  and the slot in `finally`. The route races it with a watcher of the ASGI `receive`
  (`http.disconnect`), cancels and awaits whichever is left.
- **L002-SOCKET-HANDSHAKE** (`BotChannels.serve`): read the Bearer token from the upgrade
  request; accept; closing channels: 1012; verify (an authentication error: 4401, anything
  else: 1011, logged); count the call (refused: 4429); serve a `BotConnection`.
- **L003-SOCKET-READER**: frames up to 4,096 characters (else 1009); `hello`: another
  version gets `UNSUPPORTED_PROTOCOL_VERSION` then 4426; otherwise count the call,
  subscribe to the feed (the first time), forget what was sent, and queue a listing;
  `command` before `hello`: `INVALID_MESSAGE`; otherwise re-verify the token (refused:
  4401, nothing applied), count the call (refused: `error` `LIMIT_REACHED` with
  `retry_after`), submit through `MatchSessions`, queue the `ack` or `error` with the match
  id; `MatchSessionClosedError`: 1012.
- **L004-SOCKET-SENDER**: a listing sends each decision of `ListBotDecisions`; a notice
  that a match changed reads that match's pending decisions from its session; either way a
  decision is sent only if its turn id is above the last one sent for its match, which it
  becomes. A re-check task verifies the token every `TOKEN_CHECK_INTERVAL` (30 s) and
  closes with 4401 when it is refused.
- **L005-RATE** (`InMemoryRateLimiter.acquire`): drop the key's uses older than the window;
  if fewer than `limit` remain, record now and admit; otherwise answer the time until the
  oldest leaves the window. Keys whose last use left the window are evicted, oldest first.

## Data Model

- **M001-BOT-DECISION**: `type: "decision"`, `match_id`, `turn_id`, `side`, `kind`,
  `actions` (as `decision_required`'s, same rules), `state` (`MatchView`), `plays` (a
  numbered list of `PlayView`, for a play decision only), `deadline` (null).
- **M002-BOT-CLOSE-CODES**: 1009 (frame too big), 1011 (failure), 1012 (stopping), 1013
  (fell 64 items behind), 4401 (no valid token, at the handshake or after a revocation),
  4426 (unsupported version), 4429 (the handshake passed the token's rate).
- **M003-LIMITS**: 1,200 calls a minute per token (each REST request, each socket
  handshake, `hello` and `command`), one waiting poll per token, 10 matches in progress per
  bot.
- No database change: a bot's matches come from BG-36's `unfinished` query.

## Testing Strategy

**Unit Test Scenarios**

- **U001-PROTOCOL**: each bot message reads from a hand-written frame and writes it back;
  the decision's rules (plays exactly for a play, actions per kind); `CommandMessage` and
  the parsers; `bot_decision` against hand-written expectations; the schema roots; the
  fixtures; `PROTOCOL_VERSION` is 2.
- **U002-LIMITER**: admits up to the limit, refuses with the time left, admits again as
  uses leave the window, keys apart, eviction of idle keys, refused uses not counted.
- **U003-USE-CASES**: `ListBotDecisions` (no match, a waiting match, a match waiting on the
  opponent, a broken match skipped and logged, a person refused); `StartBotMatch` (the
  seats, the session started, the opponent refused, the limit, concurrent starts, a person
  refused); `VerifyBotToken` returns the token's id.
- **U004-FEED**: a pending decision at once; one that arrives while waiting; a timeout; a
  second waiting poll refused with the time left; `wait=0` beside a waiting poll; the bell
  released on cancel; `close()` ends every wait.
- **U005-SOCKET-BASE**: BG-24's connection tests, unchanged, pass on the refactored class.
- **U006-MAPPINGS AND REFUSALS**: the bot ack and error, the decision view, 429 with
  `Retry-After`, 409, 503, `WWW-Authenticate`.

**Integration Test Scenarios** (Starlette's `TestClient`)

- **I001-AUTH**: E001 to E004 on every bot route and both sockets; `/bot/me`.
- **I002-POLL**: at once, after a wait, timeout, second poll, a disconnect through a raw
  ASGI call.
- **I003-REST-COMMANDS**: ack, duplicate, stale turn, illegal play, wrong phase, another's
  match, no match, a body that is not a command.
- **I004-BOT-MATCHES**: start, location, read, unknown opponent, the limit.
- **I005-SOCKET**: hello and the pending decisions, live decisions, a second hello,
  commands and answers, command before hello, version, frames, a rate refusal, a revoked
  token on a command and by the re-check, shutdown.
- **I006-WHOLE-MATCHES**: a bot plays a whole match against the Random bot (in-process,
  seeded dice) over each transport; one through `create_app` with a token from
  `build_operator`.
- **I007-STATEFUL**: a Hypothesis state machine interleaves polls, REST and socket
  commands (fresh, duplicate, stale) and socket reconnects: no command is applied twice,
  every resend is a duplicate, every decision answered is current or refused as stale.
- **I008-WIRING**: the bot routes in the OpenAPI document with the `BotToken` scheme; no
  route registers a bot or issues a token (BG-49's test, adjusted).

## Risk Assessment

- **R001-POLL-AND-SHUTDOWN**: uvicorn waits for in-flight requests before the lifespan's
  shutdown, so a waiting poll can delay a stop by up to 30 s. Impact low. Mitigation:
  documented; `docker compose stop` cuts it after its timeout.
- **R002-REVOCATION-WINDOW**: an idle socket of a revoked token may receive decisions for
  up to 30 s; it can never act. Impact low. Mitigation: commands re-verify; documented.
- **R003-PROTOCOL-BUMP**: version 2 touches the browser's constant and tests. Impact low.
  Mitigation: the browser and the server ship together; one constant, tests read it.
- **R004-SHARED-FILES**: `connection.py`, `errors.py`, `main.py` and the browser's tests
  are shared with other tickets. Mitigation: behaviour-preserving refactor, additive edits.

## Open Questions

Every question is decided for this ticket; BG-51 and BG-52 can rely on the answers.

### Q001-SCOPE
**Question:** What is built beyond the ticket's four endpoints?

**Decision:** BG-49's leftovers (`GET /api/v1/bot/me`, the Bearer dependency, the cookie
and Bearer separation) and `GET /api/v1/bot/matches/{match_id}`: the `Location` of a new
bot match must name something a bot can read, a bot learns there that a match it plays
has ended (no decision will come), and the M4 MCP server's `get_match_state` needs it. No
list of a bot's matches, no events on the socket.

**Rationale:** the smallest API with which the SDK can start, play and finish a match.

**Impact:** BG-51's runner reads a match to know it is over.

### Q002-MESSAGES
**Question:** What do the bot messages look like?

**Decision:** Two unions of their own, so that the browser's unions do not change:
`BotClientMessage` (`hello` with `protocol_version` only, since a bot socket follows no
single log; `command`, an envelope of a match id and a `CommandMessage`) and
`BotServerMessage` (`decision`, `ack`, `error`). A decision carries the match view and,
for a play, the legal plays as a numbered list of `PlayView` (ADR-003's leaves, without
the graph); `ack` and `error` add the match id, and `error` a `retry_after` for
`LIMIT_REACHED`. The REST command body is the `CommandMessage` itself, and the REST ack is
the socket's `ack`, so an SDK builds and reads the same values on both transports. The
socket sends no events: each decision brings the view the bot needs.

**Rationale:** ADR-005's one seat contract with the fewest new shapes; the envelope reuses
the browser's commands unchanged.

**Impact:** U001; the message reference.

### Q003-PROTOCOL-VERSION
**Question:** Does the protocol version change?

**Decision:** Yes, to 2. The bot unions are new and break no reader, but `LIMIT_REACHED`
joins `ErrorCode`, a closed set the server sends, and the overview's rules make that a
breaking change. The browser's constant becomes 2 and it gains a sentence for the code;
the fixtures are regenerated; the SDK pins 2.

**Rationale:** the rule exists for readers that pin a version, and BG-51 is the first.

**Impact:** R003; the overview and the handshake page.

### Q004-BEARER
**Question:** How is the token read, and what does a route learn from it?

**Decision:** Only from `Authorization: Bearer <token>`, through FastAPI's `HTTPBearer`
(the OpenAPI scheme `BotToken`); the socket parses the same header of its upgrade request.
No query string and no cookie is ever read by a bot route, and no cookie route reads the
header. `VerifyBotToken.execute` now returns an `AuthenticatedBot`: the principal and the
token's id, which keys the per-token limits and is not a secret. Every refusal is 401
`NOT_AUTHENTICATED` (4401) with `WWW-Authenticate: Bearer`, and no message repeats the
token.

**Rationale:** ADR-010; RFC 6750; a key that is neither the secret nor its hash.

**Impact:** BG-49's tests read `.principal`.

### Q005-LONG-POLL
**Question:** How does a poll wait, and what does it return?

**Decision:** `wait` is a whole number of seconds from 0 to 30, 0 by default. L001: the
poll lists the decisions the bot owes now (building the sessions of its unfinished
matches, like `hello`); with none, it waits on a bell that the decision bus rings for the
bot's user, re-lists when it rings, and answers `{"decisions": []}` when the time runs
out. Its client's disconnect ends it at once. A waiting poll is not re-verified while it
waits: a revocation holds from the next call.

**Rationale:** the ticket's in-process feed; listing afresh means a poll never returns a
decision already overtaken.

**Impact:** U004, I002; R001.

### Q006-REST-COMMANDS
**Question:** How is a command's body read and answered?

**Decision:** The body is a `CommandMessage`, validated in JSON mode by a wrap validator,
because FastAPI validates bodies in Python mode, where the protocol's strict UUID refuses
the text of a `cmd_id`; the OpenAPI document still names `CommandMessage`. The command goes
through `MatchSessions.submit` with the bot's principal, mapped by BG-24's `turn_command`;
the answer is 200 `BotAckMessage`, or the REST refusal of the error (`refusal_for`).

**Rationale:** one parser per transport, one contract; the strict models stay strict.

**Impact:** I003.

### Q007-BOT-MATCHES
**Question:** How does a bot start a match, and against whom?

**Decision:** `BotMatchRequest` names the opponent by the user id of a built-in bot (one
that decides in the server through an agent, such as `bot-random`) and a format as people
have. `StartBotMatch` lets bots, and only bots, start such a match; the bot plays White;
the opening roll decides who moves first. An opponent that is not a built-in bot is 422
`NOT_FOUND`, as `CreateMatchRequest`'s unknown bot is, rather than the ticket's proposed
404: the path exists, the body names nothing. The match's session starts at once, so a bot
on the socket gets its first decision without a poll.

**Rationale:** bots never challenge people (scope change of 2026-12-24); ids leave room for
more built-in bots without a contract change.

**Impact:** I004.

### Q008-SOCKET
**Question:** How does `/ws/bot` behave?

**Decision:** L002 to L004 and M002. It reuses BG-24's reader, sender and bounded queue
through a base class, the command mapping and `refusal_for`, and its close codes follow
the same rule (4000 plus the REST status). It checks no `Origin`: a browser cannot attach
an `Authorization` header to a socket and cookies are ignored, so a hostile page has
nothing to ride on. Decisions are pulled from the match's session when the bus says it
changed, sent once each and never older than the last one sent for that match; a second
`hello` sends every pending one again.

**Rationale:** reuse over fork; a bot holds one socket for all its matches.

**Impact:** I005.

### Q009-LIMITS
**Question:** Which abuse limits, with which values?

**Decision:** 1,200 calls a minute per token, counted over every Bot API call (each REST
request, each socket handshake, `hello` and `command`), so that no call is free, `wait=0`
loops included; one waiting poll per token; 10 matches in progress per bot. Refusals are
`LIMIT_REACHED`: 429 with `Retry-After` (whole seconds, rounded up) for the first two, 409
for the third; on the socket an `error` with `retry_after`, or 4429 at the handshake. The
values are constants, injectable for tests; a setting can follow when an operator needs
one.

**Rationale:** a bot owes about 150 to 250 decisions in a 3-point match against the
Random bot; over REST each costs a poll and a command, so one match played as fast as the
server answers fits a minute's budget, which the manual run measured: at 600 a minute, the
first value tried, a full-speed bot met the limit in its third game. Ten matches bound the
sessions and the built-in bots' CPU a bot can hold.

**Impact:** U002, E014, E015.

### Q010-LIMITER
**Question:** What is the reusable limiter?

**Decision:** The port `RateLimiter` in `application/ports.py`: `acquire(key: str) ->
timedelta | None` admits and counts a use, or answers how long until one is admitted,
counting nothing. It is synchronous: an in-process count does no I/O (ADR-005's single
instance); a shared store would need an asynchronous port. `InMemoryRateLimiter(limit,
window, clock)` keeps a sliding window of each key's uses, on the injected clock, and
evicts idle keys. Each limit is its own instance; BG-52 builds one keyed by client address
for guest creation and raises `RateLimitedError` from its answer.

**Rationale:** exact ("at most N in any window"), deterministic under a manual clock,
bounded memory.

**Impact:** BG-52 reuses it.

### Q011-REFUSALS
**Question:** How do the new refusals map?

**Decision:** `RateLimitedError` → 429 `LIMIT_REACHED` with `Retry-After`;
`TooManyMatchesError` → 409 `LIMIT_REACHED`; `InvalidBotTokenError` and
`RevokedBotTokenError` → 401 with `WWW-Authenticate: Bearer`; `MatchSessionClosedError` →
503 `INTERNAL_ERROR` with its own message over REST (the socket keeps 1012). `Refusal`
gains headers.

**Rationale:** the client can act on each: wait, finish a match, ask the operator, retry.

**Impact:** U006.

### Q012-WIRING
**Question:** Who builds what?

**Decision:** `build_application` builds the limiter (`InMemoryRateLimiter` on the
application's clock) and the two use cases; the built-in opponents are the agents' bots.
`create_app` builds `BotChannels(application)`, adds it to the decision bus and passes it
to `create_api(..., bots=...)`, which serves the bot routes and socket only when given
them; the lifespan closes them before the application shuts down.

**Rationale:** BG-24's pattern; REST-only test apps stay as they are.

**Impact:** I006, I008.
