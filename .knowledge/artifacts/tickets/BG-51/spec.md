# Spec: Python bot SDK with an example bot

**File:** `.knowledge/artifacts/tickets/BG-51/spec.md`
**Task ID:** BG-51
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-51-python-bot-sdk`, uncommitted; Q002, Q008, Q010
and Q012 are worth the owner's confirmation)

---

## Overview

- **Summary.** Make writing an outside bot a matter of minutes (Component 8, FR-309, US-21).
  The new workspace member `sdk/python` (distribution `backgammon-bot`, import
  `backgammon_bot`) offers:
  - `BotClient`: the Bot API's REST routes, with a Bearer token, over `httpx2`;
  - two transports behind one port, `LongPollTransport` and `SocketTransport` (the bot
    socket, over `websockets`), both reached from the client;
  - a `Bot` protocol with one asynchronous method per decision, and defaults for the cube
    and for resignations;
  - `BotRunner`, which runs a bot until it is stopped: it reconnects with backoff, gives each
    command a UUIDv7 `cmd_id`, resends an unanswered command with the same id, answers each
    decision once, honours the limits, starts matches against a built-in bot and tells when
    they are over;
  - an example bot in `sdk/python/examples/` that picks a random legal play.
- **Problem.** BG-50 opened the Bot API, but a bot author must still write the plumbing the
  API's page lists: the Bearer header, the protocol version, UUIDv7 ids, resends,
  duplicates, rate limits, close codes, the end of a match. M3's last done-when criterion,
  "an SDK bot finishes a match with a token the operator issued", has nothing to run, and
  the M4 MCP server (BG-61) needs a client to build on.
- **Goals.** One small package a bot depends on and nothing else; the server reached only
  over the network (ADR-002); every server message validated by the protocol's own models;
  a runner whose rules (never twice, same id on a resend, wait as told) are tested against
  faults, and a real server run, over each transport, that shows an example bot finishing a
  match.

## Success Criteria

- **S001-PACKAGE**: `sdk/python` is a uv workspace member (`members = ["backend/*",
  "sdk/*"]`, ADR-001) that depends on `backgammon-protocol`, `httpx2` and `websockets`
  only; import-linter forbids it to import the server, the engine or the AI package, and
  forbids the platform's packages to import it (AC 1).
- **S002-CLIENT**: `BotClient` checks its token (`GET /api/v1/bot/me`), starts and reads
  matches, polls, sends commands over REST, and opens the bot socket, all with the Bearer
  header alone; it validates every reply with the protocol's models and pins protocol
  version 2 (AC 2).
- **S003-BOT-PROTOCOL**: the `Bot` protocol has `choose_play`, `offer_double`,
  `respond_to_double`, `respond_to_resignation` and `next_game`, each given the decision
  with its legal plays, with defaults for all but the first (AC 3).
- **S004-RUNNER**: `BotRunner` reconnects with backoff, gives each command a UUIDv7
  `cmd_id`, resends an unanswered command with the same id, and answers each decision once
  (AC 4).
- **S005-EXAMPLE**: `sdk/python/examples/random_bot.py` and the README's quick start run
  against a local server with a token the operator issued (AC 5).
- **S006-REAL-SERVER**: a test starts the real server (the composition root's app, served
  by uvicorn on a local port, in the test process), issues a bot and a token through the
  operator's use cases, and runs the example bot through a whole match against the Random
  bot over each transport (AC 6; Q010).
- **S007-RESUME**: a test cuts the connection in the middle of a turn, after the server has
  applied the command and before the bot hears the answer, and shows that the runner
  resumes and that the command was applied once, on each transport (AC 7).
- **S008-DOCUMENTED**: the SDK's README, a page in the AI chapter, `architecture.md`,
  `AGENTS.md` and the repository tour follow; reST docstrings everywhere (DoD).
- **S009-VALIDATED**: `make check`, `make docs`, `pre-commit` on the changed files; the SDK
  at 100% line and branch coverage; a manual run of the example bot over each transport
  against a local server, with a token the operator's command issued.

## Requirements Analysis

**Functional Requirements**

- **F001-ERRORS**: a hierarchy under `BotSdkError`, so that callers catch what they can act
  on: `ConnectionLostError` and `TooManyCallsError` (both retried by the runner),
  `TokenRejectedError`, `UnsupportedVersionError`, `ProtocolViolationError`,
  `InvalidChoiceError` (all fatal), `CommandRefusedError` (the server refused a command or a
  request, with its code) and `InvalidServerUrlError`. No message holds the token.
- **F002-IDS**: `uuid7()` makes a UUIDv7 command id that the protocol's `CommandId` accepts
  (Python 3.13 has none); its clock and entropy can be injected.
- **F003-BACKOFF**: `Backoff(initial, factor, maximum, jitter)`: the wait before attempt
  `n`, exponential and capped, reduced by up to `jitter` of itself.
- **F004-BOT**: the `Bot` protocol (F-S003). `choose_play` returns one of the decision's
  `PlayView`s. The defaults: never double, take a double, accept a resignation, nothing to
  do between games.
- **F005-PORTS**: `Transport` (`pushes_decisions`, `connect`, `receive`, `send`, `close`) and
  `BotApi` (`me`, `start_match`, `match`) in `ports.py`; the runner knows only these.
- **F006-CLIENT**: `BotClient(base_url, token, *, http=None, timeout=...)`: `me`,
  `start_match`, `match`, `poll(wait)`, `send(match_id, command)`, `long_poll()`,
  `socket()`, `aclose` and the async context manager. REST statuses map to errors (Q004).
- **F007-LONG-POLL**: `LongPollTransport(client, wait=30)`: `receive` is one poll, `send`
  one POST; `connect` and `close` do nothing, since REST holds no connection.
- **F008-SOCKET**: `SocketTransport(url, token, ...)`: `connect` opens the socket and says
  `hello` with the pinned version; a reader task sorts the frames; `receive` returns each
  decision as it comes; `send` sends a `command` envelope and returns the matching `ack`,
  whichever order the ack and the next decision arrive in; a close code ends every wait
  with the error it means (Q004).
- **F009-RUNNER-SERVE**: `BotRunner(bot, api, transport, ...)`: `run()` plays every decision
  the server sends until `stop()`; the first thing it does is `api.me()`, so that a bad
  token fails at once.
- **F010-RUNNER-MATCHES**: `play_matches(request, count=1, concurrency=1)` starts `count`
  matches against a built-in bot, at most `concurrency` at a time, plays them, and returns a
  `MatchResult` for each once it is over (Q006, Q007).
- **F011-RUNNER-RULES**: it answers each `(match_id, turn_id)` once (Q005); gives each
  command a new `cmd_id` and keeps it across resends; resends after a lost connection, a
  failed call or a server that is stopping, as soon as the transport has reconnected (Q015); waits `Retry-After` or `retry_after` on a
  limit; drops an answer that is `STALE_TURN`; stops on any other refusal.
- **F012-RUNNER-STOP**: `stop()` ends the run: no new answer starts, answers in flight get a
  grace period, the transport closes, and `run` returns (Q016).
- **F013-EXAMPLE**: `examples/random_bot.py`: a `Bot` that picks a random legal play, and a
  `main` that reads `BG_BOT_TOKEN` and `BG_SERVER_URL`, takes the transport, the opponent
  and the match length as options, and plays.
- **F014-EXPORTS**: the package exports what a bot author uses, including the wire models
  its signatures name (`BotDecision`, `PlayView`, `MatchSnapshot`, `BotMatchRequest`,
  `MatchToPoints`).

**Non-Functional Requirements**

- **N001-LAYERING**: the SDK imports the protocol and its two libraries; the libraries are
  imported only by the client and the socket transport; the runner imports neither; the
  import contracts of S001 hold.
- **N002-NO-SECRETS**: the token is held in a private slot, sent in the `Authorization`
  header only, never in a URL, a log line, an error message or a `repr` (BG-49, N004).
- **N003-NO-LEAKS**: every task the runner and the socket start is cancelled and awaited
  when it ends, normally or not; the socket and the HTTP client the SDK made are closed.
- **N004-TYPED**: `mypy --strict`, no `Any`; the package ships `py.typed`.
- **N005-ONE-STYLE**: every interface is asynchronous; none mixes sync and async (PZ113).
- **N006-COVERAGE**: `backgammon_bot` at 100% line and branch coverage.
- **N007-DEPENDENCIES**: nothing new in `uv.lock` but the member itself; `httpx2` and
  `websockets` are already locked.

**Edge Cases**

- **E001-BAD-TOKEN**: `me()` answers 401: `TokenRejectedError` before anything starts; a
  socket closed with 4401, at any time: the same, and the runner stops.
- **E002-VERSION**: close 4426, or an `error` of `UNSUPPORTED_PROTOCOL_VERSION`:
  `UnsupportedVersionError`, fatal.
- **E003-RATE-REST**: 429 with `Retry-After`: the runner waits that long, then repeats the
  call (a refused call was not run, so the same `cmd_id` is safe).
- **E004-RATE-SOCKET**: an `error` of `LIMIT_REACHED` with `retry_after`: the same. 4429 at
  the handshake: reconnect after the backoff.
- **E005-SECOND-POLL**: 429 because another poll of the token waits: the runner waits and
  polls again.
- **E006-STALE**: `STALE_TURN`: the decision passed; the answer is dropped, the next
  decision comes by itself.
- **E007-DUPLICATE-ACK**: the answer to a resend is an `ack` with `duplicate: true`: it is
  success.
- **E008-ORDER**: the next decision arrives before the `ack` of the command that led to it:
  both are handled when they come.
- **E009-RECONNECT-DECISIONS**: after a reconnect the server sends every pending decision
  again (`hello`) or a poll lists them afresh: those already answered or being answered are
  ignored.
- **E010-CLOSE-CODES**: 1011, 1012, 1013 and an abnormal close: reconnect with backoff;
  1009: `ProtocolViolationError`; 4429: reconnect later.
- **E011-SERVER-STOPPING**: 503 over REST, or `INTERNAL_ERROR`: resend later, same `cmd_id`.
- **E012-BAD-REPLY**: a reply the protocol's strict models refuse (an unknown field, a
  version the SDK does not know): `ProtocolViolationError`, with what was wrong.
- **E013-REFUSED**: any other refusal of a command (`WRONG_PHASE`, `UNKNOWN_PLAY`,
  `FORBIDDEN`...): `CommandRefusedError` ends the run, since it is a bug.
- **E014-BAD-CHOICE**: a bot that returns a play that is not among the decision's:
  `InvalidChoiceError`, nothing is sent.
- **E015-MATCH-ENDED**: no decision comes for a finished match: after a quiet period the
  runner reads the match, sees `match_over` and records the result.
- **E016-TOO-MANY-MATCHES**: `count` above `concurrency` never starts more than
  `concurrency` matches at once; a `LIMIT_REACHED` (409) at the start is a refusal.
- **E017-STOP-WHILE-WAITING**: `stop()` while a poll waits or a bot thinks: the run ends
  within the grace period; the poll is cancelled and the server frees its slot.
- **E018-CANCELLED**: cancelling `run()` (Ctrl-C) closes everything.

**Out of Scope**

- A synchronous bot interface, and a CLI of the SDK itself (the example has one).
- Challenges, a bot's list of matches (BG-60), the MCP server (BG-61, BG-62).
- Publishing the SDK to PyPI (the owner's OK); it installs from the repository.
- Offering a resignation from a `Bot` method: the SDK answers resignations, it does not
  start them; a bot that wants to resign uses `BotClient.send` with the command.
- Decision deadlines (M6), and events on the bot socket (BG-50, Q002).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: errors, ids, backoff; the `Bot` protocol and
  the ports; the REST client over a fake server (`httpx2.MockTransport`); the socket
  transport over a scripted fake server (a real `websockets` server in the test); the
  runner over in-memory fakes of the ports, with a property test that injects faults; the
  example; the real server; the docs.
- **Why a port for the transport.** The two transports differ in shape (a push that
  delivers decisions and answers in any order, a pull that answers each command at once)
  but the runner's rules do not: one `Transport` port makes the rules testable once, with a
  fake, and lets the MCP server (BG-61) use the client without the runner.
- **Integration points.** The protocol's `bot.py` (decisions, acks, errors, the request),
  `messages.py` (the seven commands), `rest.py` (`MatchFormat`, `ErrorResponse`),
  `snapshot.py` (`MatchSnapshot`, `UserView`); the server only over the network. Root
  `pyproject.toml`, `Makefile`, `docs/conf.py`, `AGENTS.md`, `uv.lock`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the SDK reaches the server only over the
  network; it depends on the protocol)
- `ADR-005 - Real-time protocol` (one seat contract; the long-poll and the socket)
- `ADR-006 - Contract generation` (the Pydantic models are the one definition; the SDK
  reads them, never redefines them)
- `ADR-010 - Guest-only identity` (Bearer tokens for bots; the operator issues them)
- `ADR-001 - Toolchain and workspace` (a uv workspace member)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y102, Y103 (the runner is built by hand from its ports), Y225, Y406, Y414
  (a property test of the runner's rules), Y415, Z303 (in-memory fakes and a real fake
  server, no mocks), Z304.
- **Anti-patterns avoided:** Z200 (no token in a log, message, URL or `repr`), Z113 (no
  second client for the MCP server: it reuses this one).
- **Python:** PY102 (ports are Protocols), PY126 (no ABC: the `Bot` protocol is explicitly
  subclassed for its defaults), PY201, PY501 and PY507 (one hierarchy), PZ113 (all async).

## Detailed Component Design

- **C001-ERRORS**: `errors.py`.
- **C002-IDS**: `ids.py`: `uuid7`; `bearer.py`: `bearer_header`, the one place that builds
  and checks the `Authorization` header.
- **C003-BACKOFF**: `backoff.py`: `Backoff`.
- **C004-BOT**: `bot.py`: `Bot`.
- **C005-PORTS**: `ports.py`: `Transport`, `BotApi`, `PollApi`.
- **C006-CLIENT**: `client.py`: `BotClient`, the status mapping, the URL of the socket.
- **C007-LONG-POLL**: `long_poll.py`: `LongPollTransport`.
- **C008-SOCKET**: `socket_transport.py`: `SocketTransport`.
- **C009-RUNNER**: `runner.py`: `BotRunner`, `MatchResult`, `SeenTurns`.
- **C010-EXPORTS**: `__init__.py`: the public names, `PROTOCOL_VERSION`.
- **C011-EXAMPLE**: `examples/random_bot.py`.

**Public interfaces**

```python
class Bot(Protocol):
    async def choose_play(self, decision: BotDecision) -> PlayView: ...
    async def offer_double(self, decision: BotDecision) -> bool: ...       # default False
    async def respond_to_double(self, decision: BotDecision) -> Literal["take", "drop"]: ...
    async def respond_to_resignation(self, decision: BotDecision) -> bool: ...  # default True
    async def next_game(self, decision: BotDecision) -> None: ...          # default nothing

class BotClient:
    def __init__(self, base_url: str, token: str, *, http: AsyncClient | None = None) -> None
    async def me(self) -> UserView
    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot
    async def match(self, match_id: str) -> MatchSnapshot
    async def poll(self, wait: int = 30) -> tuple[BotDecision, ...]
    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage
    def long_poll(self, wait: int = 30) -> LongPollTransport
    def socket(self) -> SocketTransport
    async def aclose(self) -> None

class BotRunner:
    def __init__(self, bot: Bot, api: BotApi, transport: Transport, *, ...) -> None
    async def run(self) -> None
    async def play_matches(self, request: BotMatchRequest, *, count: int = 1,
                           concurrency: int = 1) -> tuple[MatchResult, ...]
    def stop(self) -> None
```

**Algorithms**

- **L001-SERVE** (`BotRunner._serving`): `me()`; start the pump; yield; on exit stop the
  pump, give the answers in flight the grace period, cancel what is left, close the
  transport. A fatal error of the pump or of an answer is kept and ends the run (`halt`);
  `run` and `play_matches` re-raise it once everything is cleaned up.
- **L002-PUMP**: loop: `connect()`; then `receive()` until it raises. For each decision not
  seen (L003) start an answer task. A pull transport waits for the answers in flight before
  its next `receive` (Q004). `ConnectionLostError`: wait the backoff, reconnect.
  `TooManyCallsError`: wait what it says (or the backoff), reconnect. Anything else is
  fatal. The backoff restarts at zero after a `receive` returns.
- **L003-DEDUPLICATE**: `SeenTurns` keeps the highest turn id seen for each match (a bounded
  least-recently-used table). A decision is new when its turn id is above it, which is
  what `(match_id, turn_id)` uniqueness means, since turn ids only grow within a match.
- **L004-ANSWER**: ask the bot (by the decision's kind), build the command with a new
  `cmd_id`, then repeat `send` until it answers: `ConnectionLostError` waits the backoff,
  `TooManyCallsError` waits as told, `STALE_TURN` ends the answer quietly, another refusal
  is fatal. The command object is made once, so every resend carries its `cmd_id`.
- **L005-WATCH** (`BotRunner._watch`): for a match the runner started: sleep `idle_check`;
  if anything happened for the match meanwhile (a decision, an answer), sleep again; else
  read the match, retrying as L004 does; when its phase is `match_over`, record the
  result and end.
- **L006-BACKOFF**: `delay(n) = min(maximum, initial * factor ** n) * (1 - jitter * u)`
  with `u` in `[0, 1)` drawn by the runner.
- **L007-UUID7**: 48 bits of Unix milliseconds, the version, 12 random bits, the variant,
  62 random bits, as the Bot API page's snippet.
- **L008-SOCKET-READER**: one task reads the socket: a decision goes to the queue `receive`
  reads; an `ack` or an `error` that names a `cmd_id` settles the `send` that waits on it
  (a late one for a gone `send` is dropped); an `error` without a `cmd_id` is a refusal of
  the `hello` or of a frame, and ends `receive` with its meaning; when the socket closes,
  the close code becomes the error `receive` raises and every `send` that waits gets.

## Data Model

- **M001-MATCH-RESULT**: `MatchResult(match_id, side, winner, white_points, black_points,
  won)`: frozen, slotted; made from the final `MatchSnapshot` and the bot's user id.
- **M002-CLOSE-CODES**: as the Bot API page: 4401 `TokenRejectedError`; 4426
  `UnsupportedVersionError`; 4429 `TooManyCallsError` (no time given); 1009
  `ProtocolViolationError`; every other close `ConnectionLostError`.
- **M003-HTTP-STATUSES**: 401 `TokenRejectedError`; 429 `TooManyCallsError(Retry-After)`;
  409, 422, 403, 404 `CommandRefusedError(code)`; 5xx and every transport error
  `ConnectionLostError`; a body the models refuse `ProtocolViolationError`.
- No database and no wire change: nothing under `backend/` changes.

## Testing Strategy

**Unit Test Scenarios**

- **U001-IDS-BACKOFF**: `uuid7` shape, order in time, the protocol accepts it; `Backoff`
  doubles, caps and jitters (a Hypothesis property: never negative, never above the cap,
  never below `(1 - jitter)` of the unjittered delay).
- **U002-BOT**: each default; a subclass overrides one.
- **U003-CLIENT** (over `httpx2.MockTransport`, an in-memory fake of the Bot API): each
  call's request (path, method, only the Bearer header, no cookie, JSON body), each status
  of M003, a body the models refuse, a timeout and a refused connection, the URL of the
  socket for `http` and `https`, a bad URL, the injected client left open, the token in no
  `repr` or message.
- **U004-SOCKET** (a scripted `websockets` server on a local port): hello carries version
  2 and the Bearer header; decisions in order; an ack before and after the next decision;
  every `error` code; every close code of M002; a frame the models refuse; a send with no
  socket; an ack that never comes; a `hello` refused with `LIMIT_REACHED`; a refused
  handshake; `close` twice.
- **U005-RUNNER** (in-memory fakes of the ports): each decision kind and its command; the
  defaults; dedupe; a resend with the same id after a lost connection; reconnect backoff
  (recorded sleeps); rate limits; stale turns; fatal errors; a pull transport's drain;
  `stop` and grace; cancelling; `play_matches` (results, count, concurrency, idle check,
  refused start); an invalid choice.
- **U006-PROPERTY**: a Hypothesis test drives a fake server with a random list of faults (a
  call lost before the server, a call lost after it applied, a refused call, a lost
  connection): the match always ends, and no command is applied twice, however many times
  it was sent.
- **U007-EXAMPLE**: the example bot picks a legal play; its `main` reads the environment,
  refuses without a token, and plays against a fake.

**Integration Test Scenarios** (a real server in the test's event loop)

- **I001-WHOLE-MATCH**: the example bot plays a 1-point match against the Random bot over
  the socket and over the long-poll; the match is over, the result agrees with the
  server's, and every command the bot sent is in the match's log once.
- **I002-LOST-ANSWER**: a proxy between the SDK and the server cuts the connection after the
  server has answered a play and before the bot hears; the runner resumes; the command is
  in the log once and its resend was acknowledged as a duplicate (S007), on each transport.
- **I003-MANY-MATCHES**: two matches at once over one socket, and three one after the other.
- **I004-REVOKED**: a revoked token: `me()` refuses it with `TokenRejectedError`; a token
  revoked in the middle of a run closes its socket (4401) and the runner stops with it.
- **I005-PACKAGE**: the import contracts (`make lint`); the public names; the pinned
  version equals the protocol's.

## Risk Assessment

- **R001-PROTOCOL-BUMP**: a protocol version 3 would leave the SDK speaking 2. Impact
  low. Mitigation: the SDK pins its own constant, and a test fails when it differs from the
  protocol's, so a bump forces a review of the SDK.
- **R002-REST-BUDGET**: a poll and a POST per decision spend 2 of the 1,200 calls a minute;
  idle checks spend a few more. Mitigation: the pull drain (Q004) avoids repeated polls,
  idle checks wait a full quiet period.
- **R003-SLOW-BOT**: a bot method that blocks the event loop for long stalls the socket's
  keep-alive. Mitigation: documented; heavy work goes to `asyncio.to_thread`.
- **R004-IN-PROCESS-SERVER**: the real-server tests share one event loop with the server.
  A bug that blocks the loop would hang them. Mitigation: every wait in them has a
  deadline.
- **R005-HTTPX2**: `httpx2` is a fork's successor that few projects use yet. Mitigation:
  the workspace already pins it for Starlette's test client; the SDK touches it in one
  module, and an import contract keeps it so.

## Open Questions

Every question is decided for this ticket; BG-46 and BG-61 can rely on the answers.

### Q001-PACKAGE
**Question:** Which package, which dependencies, and may it use the protocol's models?

**Decision:** `sdk/python`, distribution `backgammon-bot`, import `backgammon_bot`, a
workspace member through the root's `members = ["backend/*", "sdk/*"]`. It depends on
`backgammon-protocol` and reuses its models: the protocol depends on the engine and
Pydantic only, so the direction is allowed (ADR-002 lists the protocol as the SDK's
dependency, and the engine "through it"), and one definition of the wire means no drift
(ADR-006). It imports neither the engine nor the server: an import contract forbids both
(indirect imports through the protocol are allowed). The libraries are `httpx2` (the
HTTP client the workspace already pins, released 2026-12-07) and `websockets` (17.4, the
server's WebSocket library, which has a client): both are in `uv.lock`, so the lockfile
only gains the member.

**Rationale:** the ticket asks for the protocol and a chosen HTTP and WebSocket client;
reusing locked packages avoids the 14-day rule and a second WebSocket stack.

**Impact:** S001, N007; the contracts in the root `pyproject.toml`.

### Q002-ASYNC
**Question:** Are the `Bot` methods synchronous or asynchronous?

**Decision:** Asynchronous, and so is every other interface of the SDK. The runner serves
several matches at once from one event loop, a bot may call a model or a database to
choose, and the MCP server is asynchronous too. A bot that computes for long wraps the work
in `asyncio.to_thread`, which the docs say. No synchronous wrapper: a bot with one `await`
less is not worth a second interface (PZ113).

**Rationale:** one interface never mixes both; the socket's keep-alive needs a free loop.

**Impact:** F004, R003; the README's bot is three `async def`.

### Q003-BOT-PROTOCOL
**Question:** What is the `Bot` protocol, and how do defaults work for a Protocol?

**Decision:** `Bot` is a `typing.Protocol` with five methods (F004). A class gets the
defaults by subclassing `Bot` explicitly (`class MyBot(Bot)`), which mypy supports: the
protocol's methods with a body are inherited, and `choose_play`, whose body is a
docstring only, is abstract, so a subclass that forgets it cannot be built. A class that
does not subclass must define all five. `choose_play` returns a `PlayView` of the
decision, not an id, so a bot cannot answer with a number it made up; the runner checks
membership anyway (E014). `offer_double` is asked on a `turn` decision that lists
`offer_double` among its `actions`; `respond_to_double` answers `"take"` or `"drop"`;
`respond_to_resignation` returns whether to accept; `next_game` is told a game is over and
returns nothing, then the runner says `ready`. The defaults never double, take, accept and
do nothing: the plainest bot that never gives a game away.

**Rationale:** the ticket asks for one method per decision with defaults a bot may
override; Protocol subclassing gives exactly that without an ABC (PY126).

**Impact:** U002, F004.

### Q004-TRANSPORTS
**Question:** What do the two transports share, and how do they map the Bot API's
refusals?

**Decision:** The `Transport` port (F005). A transport raises the SDK's errors (M002,
M003) and nothing of `httpx2` or `websockets` reaches the runner. `pushes_decisions` is true
for the socket, false for the long-poll. A pull transport lists every pending decision on
each poll, so a runner that polled again before its answer had landed would get the same
decision back, and again: it would spend the minute's calls on repeats. The runner
therefore, for a pull transport, waits for the answers in flight before its next
`receive`; that keeps REST at two calls a decision. `LongPollTransport.send` is
`BotClient.send`; `SocketTransport.send` waits for its `ack` or `error`, matched by `cmd_id`,
and gives up after 30 seconds with `ConnectionLostError`, since a resend of the same id is
safe on any socket.

**Rationale:** the runner's rules are one piece of code, tested once; the drain rule is a
property of REST, kept at the edge of the port.

**Impact:** F005, F007, F008, L002, R002.

### Q005-RUNNER-RULES
**Question:** How does the runner keep "never twice" and "same id on a resend"?

**Decision:** Two tables of one kind each. Decisions: `SeenTurns` keeps the highest turn id
per match (L003), so a decision that a `hello` or a poll lists again is ignored, whether
it is being answered or was. Commands: each answer task builds its command once and
repeats `send` until it settles, so a resend is the same object with the same `cmd_id`; the
server answers a duplicate with the `ack` marked so, which is success. Faults: a lost
connection or a 5xx is retried after the backoff, a limit after the time it names, a
`STALE_TURN` is dropped, any other refusal ends the run with `CommandRefusedError`, as does
any error of the bot's own methods: a bug must be loud.

**Rationale:** BG-50's page lists exactly these (the "For SDK and MCP writers" section).

**Impact:** L002 to L004, E003 to E013, U005, U006.

### Q006-END-OF-MATCH
**Question:** How does the runner know a match is over?

**Decision:** No decision comes for a finished match, so the runner reads the match
(`GET /api/v1/bot/matches/{id}`) when nothing has happened for it for `idle_check` seconds
(1 by default), and records the result when the phase is `match_over` (L005). Matches the
runner did not start are not watched: `run()` plays until stopped.

**Rationale:** BG-50's page says so; reading after every answer would spend a call per
decision, reading only when quiet costs one call per match plus one per slow opponent turn.

**Impact:** L005, E015; a match's tail costs one `idle_check`.

### Q007-STARTING-MATCHES
**Question:** How does a bot start matches, and how many at once?

**Decision:** `BotRunner.play_matches(request, count, concurrency)` starts `count` matches
with the request (an opponent among the built-in bots and a format), at most `concurrency`
at a time (1 by default, which also stays far under the server's 10 matches in progress),
plays everything the server sends meanwhile, and returns the results in the order the
matches ended. `run()` is for matches the operator or another client set up, and plays
until `stop()`.

**Rationale:** "starts N matches against a built-in bot, and stops cleanly" (the ticket's
brief); a concurrency of one keeps a simple bot's state simple.

**Impact:** F010, E016, I003.

### Q008-VERSION-PIN
**Question:** How does the SDK pin the protocol version?

**Decision:** `backgammon_bot.PROTOCOL_VERSION = 2` is the SDK's own constant, sent in
`hello`. A test asserts it equals `backgammon_protocol.PROTOCOL_VERSION`, so a bump of the
protocol fails the SDK's tests until the SDK is reviewed for it. The REST routes carry no
version header: their bodies are the strict models.

**Rationale:** the ticket says the client "pins the `protocol_version` it speaks"; a
constant read from the protocol would follow it silently.

**Impact:** R001, I005.

### Q009-SECRETS
**Question:** How is the token kept out of every output?

**Decision:** `BotClient` and `SocketTransport` keep it in a private slot, send it in the
`Authorization` header (per request, so an injected `httpx2` client is never given it as a
default), define `__repr__` without it, and no error message includes it. The runner logs
match ids and counts, never headers. A test plants a token and searches every message,
`repr` and log record of a scenario for it.

**Rationale:** BG-49 N004; BG-61 repeats the test for the MCP server.

**Impact:** N002, U003, U004.

### Q010-REAL-SERVER-TEST
**Question:** How does the integration test run the real server, and where is the token
from?

**Decision:** The ticket proposed a separate process over PostgreSQL in a testcontainer.
This ticket runs the composition root's app (`create_app` over `build_application` and an
in-memory database, development settings, the real process pool and the real Random bot)
under uvicorn on a local port **inside the test's own event loop**, and the SDK talks to it
over real sockets with the real `httpx2` and `websockets`. The token comes from
`build_operator`'s use cases over the same database, because the `backgammon-bots` command
needs PostgreSQL. The bot socket, the long-poll, the rate limiter, the match sessions and
the Random bot are all the real ones; what the test does not run is PostgreSQL (BG-35's
contract suite and BG-36's restart test cover it) and a separate server process. The manual
run of this ticket uses a separate process with a token from the command line. The cut
connection of S007 is a small TCP proxy in the test.

**Rationale:** the caller asked for a real server in the test process; it runs in every
environment, with no Docker, so the SM-09 evidence is never skipped.

**Impact:** S006, S007, I001 to I004; a deviation from the ticket's AC 6, reported.

### Q011-EXAMPLE
**Question:** Which example bot?

**Decision:** A bot that picks a random legal play, in about 40 lines with its `main`,
at `sdk/python/examples/random_bot.py`; the README's 20-line bot is the same class. The
ticket proposed a greedy bot that prefers hits; the brief of this work asks for a random
one, which is the smaller example and shows the `Bot` protocol without a strategy. The
`main` reads `BG_BOT_TOKEN` and `BG_SERVER_URL` (`http://localhost:8000` by default),
refuses to start without a token, and takes `--transport`, `--opponent`, `--length` and
`--matches`.

**Rationale:** an example is read, not played; a strategy would hide the protocol.

**Impact:** F013, U007.

### Q012-WORKSPACE
**Question:** Where does the SDK plug into the repository's tooling?

**Decision:** Root `pyproject.toml`: the workspace members, ruff's `src`, pytest's
`testpaths` and `pythonpath`, coverage's `source_pkgs`, import-linter's `root_packages`
and four new contracts (S001, and the SDK's own layers and library confinement). The
Makefile: `PY_PACKAGES` gains `sdk/python` (mypy and deptry run on it; the type check also
covers `examples/`), and `test-backend` enforces 100% for the SDK. `docs/conf.py`:
autoapi reads `sdk/python/src`. `AGENTS.md` and the repository tour: `sdk/python` is no
longer planned. CI: `ci.yml`'s paths filter already sends `sdk/**` to the backend job, so
**no workflow changes**; `e2e.yml`'s nightly matrix (one job per backend package) does not
list the SDK and is left alone, since a change to it awaits the owner's OK. The Docker image
is unaffected: its frozen sync of the server's closure works without the SDK's folder
(checked).

Two shared files change besides: mypy's `mypy_path` gains the SDK's `examples/` (its tests
import the example bot), and `sdk/python/tests/conftest.py` registers the Hypothesis profiles
that `backend/conftest.py` registers for the backend, which pytest loads for nothing under
`sdk/`. `pydantic` is declared as a direct dependency (the SDK reports its validation
errors); it is in the lockfile already.

**Rationale:** "follow how the other packages are listed everywhere they are listed".

**Impact:** S001, S009.

### Q013-UUID7
**Question:** How are command ids made?

**Decision:** `uuid7()` in the SDK, as the Bot API page's snippet, with an injectable
clock and entropy for tests. Ids from the same millisecond are not ordered: the protocol
asks for a valid version 7 only.

**Rationale:** Python 3.13 has no `uuid.uuid7`.

**Impact:** F002, U001.

### Q014-DOCS
**Question:** Where are the docs?

**Decision:** `sdk/python/README.md` (install, a 20-line bot, running it against a local
server); a new page `.knowledge/03-ai/10-python-bot-sdk.md` (the SDK's design, API, the
rules the runner keeps, errors, testing, and what the MCP server builds on), with the
chapter and master indexes; `architecture.md`'s component table and a section; a pointer
from the Bot API page's "For SDK and MCP writers" and the bot-token page.

**Rationale:** the ticket names `.knowledge/03-ai/` and the README's feature tour.

**Impact:** S008.

### Q015-RESEND-AT-RECONNECT
**Question:** When is a command sent again after a lost connection?

**Decision:** As soon as the pump has reconnected, not after a wait chosen before the length
of the outage was known. The runner numbers its connections: a call that failed on
connection `n` waits for the backoff or for connection `n + 1`, whichever comes first, then
sends again with the same command. The resend goes out ahead of any decision that the new
connection brings, since the bot can only answer such a decision after it has travelled; so
a command that was applied before the connection broke is acknowledged as a duplicate before
the game goes on. A long-poll has no connection to lose, so its calls wait the backoff.

**Rationale:** the ticket says "resends an unacknowledged command with the same id after a
reconnect"; the first version of the runner waited its own backoff, and in the real-server
test the match could end before the resend, which proved nothing.

**Impact:** L004, I002; `BotRunner._until_reconnected`.

### Q016-STOP-GRACE
**Question:** Who gets a grace period?

**Decision:** Answers in flight get `grace` seconds (5 by default) only when the caller
stopped the run with `stop()`. After a failure, when the run is cancelled, or when
`play_matches` has seen its matches end, they are cancelled at once: the commands that ended
those matches were applied, and one that is still being resent could only wait for a
reconnection that nobody needs any more.

**Rationale:** a property test found a run that returned only after the grace, because an
answer whose ack had been lost was still retrying when its match was found over.

**Impact:** F012, E017, E018.
