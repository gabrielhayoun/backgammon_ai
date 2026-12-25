# Spec: `backgammon_mcp`: the server, its read and act tools and the rules resource

**File:** `.knowledge/artifacts/tickets/BG-61/spec.md`
**Task ID:** BG-61
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-61-mcp-server`, uncommitted; Q001, Q004, Q005 and
Q016 are worth the owner's confirmation)

---

## Overview

- **Summary.** Let an LLM client play (Component 9, FR-308, FR-310, US-25, US-26). The new
  workspace member `sdk/mcp` (distribution `backgammon-mcp`, import `backgammon_mcp`) is a
  stdio MCP server built on the MCP Python SDK. It reaches the platform only through the
  Bot API, with an ordinary operator-issued bot token, through the Python SDK's client. It
  offers:
  - four tools that read: `get_match_state`, `list_legal_plays`, `wait_for_turn` and
    `list_matches`;
  - seven tools that act, one Bot API command each: `roll_dice`, `make_play`,
    `offer_double`, `respond_to_double`, `offer_resignation`, `respond_to_resignation`
    and `ready_for_next_game`;
  - the resource `backgammon://rules`, a concise rules text written for a model;
  - a `backgammon-mcp` console script (and `python -m backgammon_mcp`) that serves them
    over stdio, reading `BG_BOT_TOKEN` and `BG_SERVER_URL`.
- **Problem.** BG-50 opened the Bot API and BG-51 gave it a client, but a language model
  cannot hold a socket, write a loop or keep a UUID: it calls tools, one at a time, and
  reads their answers. Until a server turns the Bot API into tools whose names, arguments
  and errors a model can use blind, the M4 criterion "Claude Code over MCP finishes a
  match" (BG-62) has nothing to run.
- **Goals.** A model sees the position and the legal plays and can only choose among them;
  every action is one command with the turn the model was shown, so nothing a model gets
  wrong is ever applied; the token reaches no tool result, log or error; the server stays
  the authority (ADR-003), so the package never works out a legal play.

## Success Criteria

- **S001-PACKAGE**: `sdk/mcp` is a uv workspace member (`members = ["backend/*", "sdk/*"]`,
  ADR-001) named `backgammon-mcp`, with the console script `backgammon-mcp`; it depends on
  `backgammon-bot`, `backgammon-protocol`, Pydantic and the pinned MCP SDK; import-linter
  forbids it to import the server, the engine or the AI package, which it reaches only
  over the network (ADR-002), and forbids anything to import it (AC 1).
- **S002-START**: it reads `BG_BOT_TOKEN` (required) and `BG_SERVER_URL` (default
  `http://localhost:8000`), checks the token with `GET /api/v1/bot/me`, and exits with
  status 1 and one line on stderr when the token is missing, refused or revoked, or the
  platform does not answer; stdout carries only MCP frames (AC 2).
- **S003-READ**: `get_match_state` returns the position as text and as structured content
  (points, bar, borne off, pips, dice, cube and owner, score, Crawford state, whose turn
  it is, what the model owes); `list_legal_plays` returns the numbered plays with their
  notation; both are read-only by their annotations (AC 3).
- **S004-ACT**: each acting tool sends its command with a UUIDv7 `cmd_id` and the
  `turn_id` of the decision the model was shown; `make_play` takes a play id or its
  notation; an action the turn or the rules do not allow is refused with a tool error
  that says why and what is allowed, and is never applied (AC 4).
- **S005-RULES**: the resource `backgammon://rules` states the board and its notation,
  dice and plays, the cube, gammons and backgammons, the Crawford rule, resignations and
  what the server decides, and that the legal plays come from the server and are the only
  ones accepted (AC 5).
- **S006-RESEND-LIMIT**: a command that was sent and not answered is sent again with the
  same `cmd_id`, so it is applied once; a 429 becomes a tool error naming the wait, never
  a retry loop (AC 6).
- **S007-SECRECY**: the token appears in no tool result, log line or error; a test
  searches the whole output of a scenario that provokes every kind of failure for a
  planted token (AC 7).
- **S008-TESTS**: unit tests over in-memory fakes; an MCP client session in memory plays a
  whole match through the tools against an in-memory fake of the Bot API's routes (AC 8);
  the package at 100% line and branch coverage; and, beyond the ticket, a whole 1-point
  match against the Random bot on the real app served in-process, in memory and as a
  stdio subprocess.
- **S009-DOCUMENTED**: the package README, a page in the AI chapter (the tool reference),
  `architecture.md`, `AGENTS.md`, the Bot API page and the SDK page; reST docstrings.
- **S010-VALIDATED**: `make check`, `make docs`, `pre-commit` on the changed files, and a
  manual run of the stdio server against a local app on port 8090, played with the SDK's
  stdio client.

## Requirements Analysis

**Functional Requirements**

- **F001-CLIENT-READS**: `BotClient.list_matches(limit, cursor)` (`GET
  /api/v1/bot/matches`) and `BotClient.match_detail(match_id)` (`GET
  /api/v1/bot/matches/{id}/detail`), the two reads of BG-60, with the SDK's usual error
  mapping and strict models, at the SDK's 100% coverage.
- **F002-SETTINGS**: `read_settings(environ)`: the token, required (an unset or empty one
  is a `ConfigurationError` that says where a token comes from), and the platform's
  address; an unset or empty address takes the default. The token is out of the `repr`.
- **F003-PORT**: `BotGateway` (`me`, `list_matches`, `match_detail`, `poll`, `send`), all
  asynchronous; the SDK's `BotClient` satisfies it as it stands.
- **F004-VIEWS**: frozen Pydantic views from the bot's seat (`you` and `opponent`, every
  point on the bot's own numbering): `MatchState` with its `Board` and `Owed`,
  `LegalPlays`, `TurnWait`, `MatchList`, `ActionResult`. They are the tools' output
  schemas.
- **F005-DESCRIBE**: a translation from the protocol's models to the views: the side's
  own numbering (the opponent's point `p` is the bot's `25 - p`), pip counts, the cube's
  owner, the score from the bot's side, the tools a decision allows (`TOOL_FOR`), the
  format in words, and why a double is not offered.
- **F006-NOTATION**: `write_play` (`24/18 18/17`, `bar/20*`, `6/off`, `no move`) and
  `find_plays(text, plays)`: the legal plays a written play names, whatever the order,
  spacing, stars or case, with chains (`24/18/17`) and counts (`8/5(2)`).
- **F007-RENDER**: every view as text a model reads, ending with what to do next in the
  names of the tools.
- **F008-READ-TOOLS**: `get_match_state(match_id)`, `list_legal_plays(match_id)`,
  `wait_for_turn(match_id, timeout_seconds=20)` (0 to 30), `list_matches(limit=20,
  cursor=None)`.
- **F009-ACT-TOOLS**: `roll_dice`, `make_play(match_id, play)`, `offer_double`,
  `respond_to_double(match_id, response)`, `offer_resignation(match_id, level="single")`,
  `respond_to_resignation(match_id, accept)`, `ready_for_next_game` (Q004).
- **F010-RULES**: the resource `backgammon://rules` (Markdown), and the server's
  `instructions` that point to it.
- **F011-ENTRY**: `backgammon-mcp` and `python -m backgammon_mcp`: read the settings,
  check the token, serve over stdio, say a problem on stderr and exit 1.

**Non-Functional Requirements**

- **N001-LAYERING**: `cli` over `server` over `player` over `describe` and `render` over
  `views` and `notation` over `ports`, `rules` and `settings` over `errors` (an
  import-linter layers contract); only `server` imports the MCP SDK (Q001); nothing but the
  SDK's client makes HTTP calls.
- **N002-NO-SECRETS**: the token lives in the SDK client's private slot only; no module of
  this package reads it after `read_settings`, and no message repeats it (BG-51, N002).
- **N003-STDOUT**: nothing but MCP frames on stdout; the package prints nothing, the MCP
  SDK's logging goes to stderr at WARNING, and the problems of a start are one stderr line.
- **N004-TYPED**: `mypy --strict`, no `Any` in the package, `py.typed`.
- **N005-ONE-STYLE**: every interface is asynchronous (PZ113).
- **N006-COVERAGE**: `backgammon_mcp` at 100% line and branch coverage, checked by
  `make test-backend` as the SDK and the engine are.
- **N007-DEPENDENCIES**: only releases at least 14 days old enter `uv.lock` (Q001).

**Edge Cases**

- **E001-NOT-LOOKED**: an action on a match the model was not shown: the match is read,
  remembered and described in the refusal, which asks the model to call again; nothing is
  sent.
- **E002-NOT-OWED**: nothing is owed (the opponent moves, or the match is over): the
  refusal says so and to call `wait_for_turn`; nothing is sent.
- **E003-NOT-LISTED**: the shown decision does not list the action (`make_play` on a
  turn, a double in the Crawford game): refused with the reason and the tools that answer.
- **E004-STALE**: the match moved on since the model looked: the server answers
  `STALE_TURN`, the refusal says so, the shown decision is forgotten, nothing is applied.
- **E005-UNKNOWN-PLAY**: a play id or notation that is no legal play: refused with the
  legal plays listed.
- **E006-LOST-ANSWER**: no answer to a command: sent again, the same object, up to three
  times, with a growing pause; applied before the answer was lost: the repeat is
  acknowledged as a duplicate and the result says so; no answer at all: the refusal says
  the outcome is open and to read the match.
- **E007-LIMIT**: 429 with or without `Retry-After`: a refusal naming the wait; never a
  retry loop.
- **E008-REVOKED**: 401 at any call: a refusal that tells the model to ask whoever runs the
  server for a new token; the token is not repeated.
- **E009-BAD-REPLY**: a reply the SDK's models refuse: a refusal that names the kind of
  error and that the versions may differ, and nothing of the reply.
- **E010-OTHER-MATCH**: a poll that answers at once with another match's decisions does
  not end or spin the wait: it rests and reads again.
- **E011-MATCH-ENDS**: a match that ends on the opponent's move wakes no poll: the wait
  polls in slices and reads the match after each, so it sees the end within a slice.
- **E012-TWO-WAITS**: two waits at once take turns: a token has one waiting poll.
- **E013-BETWEEN-GAMES**: against another outside bot both are asked to be ready and the
  second answer is stale: `ready_for_next_game` reports it like any stale turn, and the
  next call is `wait_for_turn`.

**Out of Scope**

- Game finding: `start_match`, and the planned challenge tools, which do not exist
  (BG-62); this ticket's tests start matches with the SDK's client.
- Registering the server in Claude Code or any MCP client: the owner's step, and company
  policy requires IT and Security approval (Q016, BG-62).
- A second transport (streamable HTTP, SSE), MCP prompts, MCP sampling and elicitation.
- Anything on the platform's side: nothing under `backend/` changes.

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the SDK's two reads; settings and errors;
  notation (with a Hypothesis round-trip); views and their translation; texts; the Player
  over an in-memory fake of the port; the MCP server in an in-memory session; the entry
  point; the whole-match tests; the docs.
- **Why a port of its own.** The tools ask a port, not the SDK's client (PY102, Y104): the
  Player's tests run on a fake that models the platform's turn rule and its faults, and
  the client satisfies the port structurally. The SDK's own `BotApi`, `PollApi` and
  `Transport` serve the runner, and none of them fits what a tool needs.
- **Why the server is thin.** One module, `server.py`, knows the MCP SDK's bindings
  (RISK-11): each tool is a few lines that call the Player, write the view and return
  both. A change of MCP SDK touches that file.
- **Integration points.** `backgammon_bot` (the client, its errors, `uuid7`),
  `backgammon_protocol` (every wire model), the MCP SDK (`MCPServer`, `Client`,
  `ToolError`), the Bot API's page (`.knowledge/02-protocol/06-bot-api.md`). Root
  `pyproject.toml`, `Makefile`, `docs/conf.py`, `AGENTS.md`, `uv.lock`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the package reaches the server only over
  the network)
- `ADR-003 - Legal-move graph` (the server decides what is legal; a model chooses among
  numbered plays)
- `ADR-005 - Real-time protocol` (`cmd_id` and `turn_id`; the long-poll that suits a tool
  call)
- `ADR-010 - Guest-only identity` (an operator-issued bot token is the only way in; no
  special access)
- `ADR-001 - Toolchain and workspace`, `ADR-006 - Contract generation` (the protocol's
  models are the one definition of the wire)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y103 (the Player is built by hand from its port), Y104, Y114, Y406, Y414 (a
  Hypothesis property of the notation), Y415, Z200 (no token anywhere), Z303 (fakes, not
  mocks), Z113 (no second client: the SDK's).
- **Python:** PY102 (the port is a Protocol), PY501 and PY507 (one hierarchy), PY109 (no
  `Any`), PZ113 (all asynchronous).

## Detailed Component Design

- **C001-ERRORS**: `errors.py`: `McpServerError`, `ConfigurationError`, `ToolRefusal`.
- **C002-SETTINGS**: `settings.py`: `Settings`, `read_settings`, `DEFAULT_SERVER_URL`.
- **C003-PORTS**: `ports.py`: `BotGateway`.
- **C004-NOTATION**: `notation.py`: `write_play`, `find_plays`, `NO_MOVE`.
- **C005-VIEWS**: `views.py`: the views of F004.
- **C006-DESCRIBE**: `describe.py`: the translation of F005.
- **C007-RENDER**: `render.py`: the texts of F007.
- **C008-RULES**: `rules.py`: `RULES`, `RULES_URI`.
- **C009-PLAYER**: `player.py`: `Player`, `Shown`, the constants.
- **C010-SERVER**: `server.py`: `build_server`, `serve_stdio`, `INSTRUCTIONS`.
- **C011-CLI**: `cli.py` and `__main__.py`: `run`, `main`.
- **C012-SDK-READS**: `backgammon_bot.client`: `list_matches`, `match_detail`.

**Public interfaces**

```python
class BotGateway(Protocol):
    async def me(self) -> UserView: ...
    async def list_matches(self, *, limit: int = 20, cursor: str | None = None) -> BotMatches: ...
    async def match_detail(self, match_id: str) -> BotMatchDetail: ...
    async def poll(self, wait: int) -> tuple[BotDecision, ...]: ...
    async def send(self, match_id: str, command: CommandMessage) -> BotAckMessage: ...

class Player:
    def __init__(self, gateway: BotGateway, *, sleep=asyncio.sleep, now=time.monotonic,
                 new_command_id=uuid7) -> None
    async def get_match_state(self, match_id: str) -> MatchState
    async def list_legal_plays(self, match_id: str) -> LegalPlays
    async def wait_for_turn(self, match_id: str, timeout_seconds: int) -> TurnWait
    async def list_matches(self, limit: int, cursor: str | None) -> MatchList
    async def roll_dice(self, match_id: str) -> ActionResult
    async def make_play(self, match_id: str, play: int | str) -> ActionResult
    async def offer_double(self, match_id: str) -> ActionResult
    async def respond_to_double(self, match_id: str, response: Literal["take", "drop"]) -> ActionResult
    async def offer_resignation(self, match_id: str, level: WinLevel) -> ActionResult
    async def respond_to_resignation(self, match_id: str, accept: bool) -> ActionResult
    async def ready_for_next_game(self, match_id: str) -> ActionResult

def build_server(player: Player) -> MCPServer
async def serve_stdio(player: Player) -> None
def run(environ, stderr, serve=serve_stdio, client_factory=None) -> int
```

**Algorithms**

- **L001-READ** (`Player._read`): `GET .../detail`; remember `Shown(decision, state)` when
  a decision is owed, forget it otherwise; return the detail.
- **L002-ANSWERABLE** (`Player._answerable`): take the shown decision for the match; none
  shown: read the match (L001) and refuse, describing it (E001, E002); the command is not
  in `decision.actions`: refuse with the reason and the tools that answer (E003).
- **L003-SEND** (`Player._send`): up to `RESEND_ATTEMPTS` sends of the one command object;
  `ConnectionLostError` pauses `attempt * RESEND_PAUSE` and tries again (the last pauses
  not); `CommandRefusedError` and every other SDK error become a refusal (L005), and a
  `STALE_TURN` forgets the shown decision; success forgets it too, since it is answered.
- **L004-WAIT** (`Player.wait_for_turn`): `deadline = now + clamp(timeout, 0, 30)`; under
  the polling lock, loop: read the match (L001); finished: `match_over`; a decision owed:
  `your_turn` (with the legal plays for a play); less than a second left: `keep_waiting`;
  else poll `min(remaining, POLL_SLICE)` seconds, and when the poll answered at once with
  decisions of other matches only, rest `OTHER_MATCH_PAUSE` (E010).
- **L005-REFUSAL**: 429: the wait named (rounded up) or "a little while"; 401: ask for a new
  token; no answer: try again in a moment; `STALE_TURN`: the match moved on; `NOT_FOUND` and
  `FORBIDDEN`: no such match, call `list_matches`; `UNKNOWN_PLAY`: call `list_legal_plays`;
  any other code: the platform's words and what the model owes; any other SDK error: its
  kind alone.
- **L006-CHOOSE** (`make_play`): a number, or a string of digits, is a play id; any other
  string is notation (F006); none found: refuse with the legal plays (E005); several (the
  same moves, different dice) make the same position: the lowest id.
- **L007-ENTRY** (`cli.run`): `read_settings`, build the client, `me()`, serve; a
  `McpServerError`, a lost connection (with the address to check) or any SDK error is one
  line on stderr and status 1.

## Data Model

- **M001-VIEWS**: the views of F004, whose JSON Schemas are the tools' `outputSchema`;
  each field has a description in its attribute docstring.
- **M002-TOOL-FOR**: `roll` to `roll_dice`, `submit_play` to `make_play`, `offer_double`,
  `respond_double` to `respond_to_double`, `offer_resign` to `offer_resignation`,
  `respond_resign` to `respond_to_resignation`, `ready` to `ready_for_next_game`; a test
  checks the table covers every command of the protocol.
- **M003-ANNOTATIONS**: the reading tools are read-only and idempotent; the acting tools
  are not read-only, not idempotent and not open-world; the answers that give a game up
  (`respond_to_double`, `offer_resignation`) are marked destructive.
- No database and no wire change: nothing under `backend/` changes.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SDK-READS**: the two client methods over `httpx2.MockTransport`: path, query,
  Bearer header, strict models, a stranger's match (404).
- **U002-SETTINGS-NOTATION**: settings; notation by example and by a Hypothesis property
  (what is written for a play is found as that play, in any order of its moves).
- **U003-DESCRIBE-RENDER**: each view from fixture matches (both sides, the bar, the
  tray, the cube, every decision kind, a finished match, a money session); the opening
  position's text word for word.
- **U004-PLAYER** (over `FakeGateway`, an in-memory fake that refuses a stale `turn_id`,
  answers a repeat as a duplicate and injects faults): each tool's command; every
  refusal; the wait (immediate, woken, run out, clamped, other matches, end of match, two
  at once, a limit); the resends and the lost answer.
- **U005-SERVER** (an MCP client session in memory): the tool list and its annotations,
  descriptions, titles and output schemas; text and structured content of each kind of
  result; tool errors; arguments the schemas refuse; the resource.
- **U006-ENTRY**: the settings, the refused token, the unreachable platform, a bad address,
  `main` and `python -m`, with stdout empty throughout.
- **U007-SECRECY**: a scenario over the SDK's real client and an in-memory fake of the Bot
  API's HTTP routes provokes every failure (429, a lost connection, a crash, a body no
  model reads, a stranger's match, a lost answer, a revoked token); the planted token is
  in no result, log or stream.

**Integration Test Scenarios**

- **I001-FAKE-API-MATCH**: an MCP session in memory plays a scripted match to its end
  through the tools alone, once against the fake Player port and once over the SDK's
  client (S008).
- **I002-REAL-MATCH**: on the real app served in-process (the SDK's `sdk_server`), a model
  plays a 1-point match against the Random bot through the tools, by ids and by notation;
  once offering a double; and a resignation the bot accepts ends it.
- **I003-MISTAKES**: an illegal id, a garbled notation and an action out of turn are tool
  errors that leave the state as it was; a play answering a decision another client of
  the bot had answered is refused as stale and applied by no one.
- **I004-LOST-ANSWER**: a proxy cuts the connection after the platform applied a play and
  before the bot hears; the tool resends it; it is acknowledged as a duplicate and is in
  the log once.
- **I005-STDIO**: the server started as `python -m backgammon_mcp`, with the environment
  of an MCP client, plays a whole match over stdio through the MCP SDK's stdio client;
  a start with no or a refused token exits 1 with stdout empty and the reason on stderr.
- **I006-PACKAGE**: the import contracts (`make lint`).

## Risk Assessment

- **R001-MCP-SDK-CHANGES**: the MCP Python SDK is at a new major version (RISK-11): 2.x
  renamed FastMCP to `MCPServer`, moved its types to `mcp_types` and changes often.
  Impact medium. Mitigation: the version is pinned exactly; one module uses the bindings;
  in-memory session tests and a real stdio test catch a change.
- **R002-LOOSE-MODEL**: a model may pass bad arguments, repeat an action or act on stale
  information. Impact low. Mitigation: the schemas refuse bad arguments, a decision is
  answered once, and the server's turn rule refuses what is stale.
- **R003-WAIT-LIMITS**: `wait_for_turn` costs a poll and two reads each slice. Impact low.
  Mitigation: slices of 3 seconds cost about 40 calls a minute against 1,200 allowed;
  the lock keeps one waiting poll.
- **R004-CLIENT-TIMEOUT**: an MCP client may cut a tool call that lasts long. Impact
  low. Mitigation: the default wait is 20 seconds and the longest 30; the tool says
  `keep_waiting` and the model calls it again.
- **R005-TRANSITIVE-DEPENDENCIES**: the MCP SDK brings 13 new locked packages, among them
  `cryptography`, for an OAuth feature stdio never uses. Impact low. Mitigation: none
  needed for stdio, every release is at least 14 days old, and the packages are all
  well-known; revisit if the footprint matters.

## Open Questions

Every question is decided for this ticket; BG-62 can rely on the answers.

### Q001-MCP-SDK
**Question:** Which MCP SDK, which version, and what is "FastMCP" now?

**Decision:** `mcp==2.3.0`, released 2026-10-02, the newest release on or before
2026-12-11 (the 14-day rule). Its second major version renamed FastMCP to `MCPServer`
(`mcp.server.mcpserver`); `mcp.server.fastmcp` only raises a pointer to the migration
guide. The ticket's "FastMCP" is therefore `MCPServer`, with the same `@tool` and
`@resource` decorators, structured output from a return annotation, and an in-process
`Client(server)` for tests. The version is pinned with `==` in `sdk/mcp/pyproject.toml`.
13 packages enter `uv.lock`, the newest 21 days old: attrs 26.1.0 (2026-03-19), cffi 2.1.1
(2026-08-03), cryptography 51.0.1 (2026-12-04), jsonschema 4.26.0 (2026-01-07),
jsonschema-specifications 2025.9.1 (2025-09-08), mcp 2.3.0 (2026-10-02), mcp-types 2.3.0
(2026-10-02), pycparser 3.12 (2026-10-22), pyjwt 2.15.1 (2026-09-28), python-multipart
0.0.34 (2026-11-16), referencing 0.37.0 (2025-10-13), rpds-py 2026.9.1 (2026-10-04) and
sse-starlette 3.7.1 (2026-11-22). Three of them had younger releases when this was
written (python-multipart 0.0.37, rpds-py 2026.12.2, sse-starlette 4.0.1), so the
workspace's `constraint-dependencies` hold them back, as it does for jiter and urllib3;
drop those lines when the releases are two weeks old. mcp 2.3.0 depends on `httpx2`, which
the workspace already locks.

### Q002-PACKAGE
**Question:** Where does it live, and what may it import?

**Decision:** `sdk/mcp`, distribution `backgammon-mcp`, import `backgammon_mcp`, in the
workspace through the root's `sdk/*` glob. It depends on `backgammon-bot` (the client, its
errors, `uuid7`), `backgammon-protocol` (the models), Pydantic (the views) and `mcp`. Four
import contracts: it never imports the server, the engine, the AI package or a server
framework (indirect imports through the protocol are allowed, as for the SDK); nothing
imports it; only `backgammon_mcp.server` imports the MCP SDK; and its layers run `cli`,
`server`, `player`, `describe | render`, `views | notation`, `ports | rules | settings`,
`errors`. The Makefile type-checks it with the other packages and makes
`test-backend` fail under 100% coverage of it. Its end-to-end tests import the SDK's
`sdk_server` helper, so the root's `pythonpath` and `mypy_path` list `sdk/python/tests`.

### Q003-PORT
**Question:** Does the Player use `BotClient` directly?

**Decision:** Through a port of its own, `BotGateway`, which `BotClient` satisfies
structurally. The SDK's `BotApi` is the runner's (`me`, `start_match`, `match`) and none of
its ports has `list_matches`, `match_detail` and both halves of the long-poll. The
alternative, adding the two reads to the SDK's ports, would widen what the runner's fakes
must implement for a tool's sake. The client gains the two reads of BG-60 (F001), with
tests, as the SDK's page says it will.

### Q004-TOOLS
**Question:** Which tools, and what is not in the ticket?

**Decision:** The ticket's two read tools and six acting tools, plus the two reads the brief
names for this ticket (`wait_for_turn`, `list_matches`), plus one that the brief does not
list: `ready_for_next_game`. Between the games of a match that the operator set up for two
outside bots, each bot is asked for a `ready` (the `next_game` decision), and without a tool
that sends it a model could never play past the first game of such a match. Against a built-in
bot it is never asked. It is a deviation from the ticket's list, worth the owner's
confirmation. `start_match` and the challenge tools are left to BG-62: this ticket's tests
start matches with the SDK's client. Names are verbs; arguments are few; a model names a
match by its id, which `list_matches` gives.

### Q005-SHOWN-DECISION
**Question:** What does the Player remember between calls?

**Decision:** The ticket says a tool call keeps no match state beyond the last decision's
`turn_id`. The Player keeps the last decision it showed for each match, with the match's
description (`Shown`). The `turn_id` alone would do for sending, but a model that writes a
play as notation needs the plays it was shown to resolve it, and a refusal that lists what
is allowed needs the decision's actions and the cube. It is forgotten as soon as it is
answered (or found stale), and replaced at every read, so it is never used for a second
command, and the server stays the authority: a command carries the shown `turn_id`, and
the server refuses it as stale if the match moved on.

### Q006-WAIT
**Question:** How does `wait_for_turn` work without a per-match wait?

**Decision:** As BG-60 says: read the match, then poll `/decisions` and read the match
again, until the time is up. Two details: the polls are slices of at most 3 seconds, since a
poll wakes for a decision in any match and nothing wakes it when a match ends on the
opponent's move; and a poll that answers at once with other matches' decisions makes the
wait rest a second, so it never spins. The caller's time is 0 to 30 seconds, 20 by default;
0 reads the match and returns. A lock serialises waits, because a token has one waiting
poll.

### Q007-RESEND
**Question:** How is a command that got no answer repeated?

**Decision:** Inside the tool call, the same command object, up to three sends with a pause
of 1 then 2 seconds, since the SDK's client never retries. Applied before the answer was
lost, the repeat is a duplicate and the result says so. When nothing ever answers, the
refusal says that the command may or may not have been applied and asks the model to read
the match. The cmd_id is not kept across calls: the next command carries a new id, and the
turn rule makes a double application impossible, because the decision it answers is
numbered, so a command that did go through meets `STALE_TURN`.

### Q008-LIMITS
**Question:** What happens at a 429?

**Decision:** A tool error that names the wait (`Retry-After`, rounded up, or "a little
while"), with no retry in the server: the model decides what to do with the time, and a
tool call stays short.

### Q009-PLAYS
**Question:** How does `make_play` name a play?

**Decision:** By id, as the Bot API numbers them (a number, or a string of digits), or by
notation. The notation is written from the bot's side: `from/to` for each move, `bar` and
`off`, `*` after a hit. It is read leniently: any order, any spacing and case, optional
stars, chains and counts, and compared by the checkers' starting and ending points (the
dice do not count, and two plays that differ only in them make the same position). A text
that names no legal play is refused with the list of plays; the package never decides
legality.

### Q010-PERSPECTIVE
**Question:** From whose seat are the views?

**Decision:** The bot's. `you` and `opponent` replace `white` and `black`, and every point
is on the bot's own numbering, which is the numbering of the legal plays: the opponent's
point `p` is shown on `25 - p`, the bar of a side is 25 and `off` is 0. The `side` stays in
the state for the platform's words. A model never translates between numberings.

### Q011-OUTPUT
**Question:** What does a tool return?

**Decision:** The MCP result's text content, written for a model, and the same facts as
structured content, validated against the view's JSON Schema, which is also the tool's
`outputSchema` (`Annotated[CallToolResult, View]`). Every text ends with what to call next.
The text is the primary channel and the structure the secondary: a client that shows only
the text loses nothing.

### Q012-ERRORS
**Question:** How is a refusal reported?

**Decision:** The Player raises `ToolRefusal`; the server turns it into `ToolError`, which
the MCP SDK reports as a result with `isError`. Argument errors (a wrong type, a timeout of
31) are refused by the SDK from the tools' schemas before any call. An unexpected exception
is the SDK's own "Error executing tool" with nothing of the exception, and a log line on
stderr.

### Q013-SECRETS
**Question:** How does the token stay secret?

**Decision:** It enters through `read_settings`, whose `Settings` hides it from its `repr`,
and goes into the SDK's client, which holds it in a private slot and sends it in the
`Authorization` header only. No module of this package reads it again. Messages that quote
an error quote the SDK's, which never hold it, or the platform's words; the generic
fallback names only the kind of error. A test provokes every failure over the real client
and searches results, listings, the resource, the logs and both streams for the planted
token and for any `bgb_` text.

### Q014-STARTUP
**Question:** What does a bad start look like?

**Decision:** One line on stderr, `backgammon-mcp: ...`, and status 1: the token missing
(with where to get one), refused or revoked (the SDK's words, which say to ask the
operator), the platform not answering (with `BG_SERVER_URL` to check) or an address that
is not http(s). The check is `GET /api/v1/bot/me`, before the server serves.
`python -m backgammon_mcp` is the same program, for clients that do not use the script.

### Q015-TESTS
**Question:** What does "an in-memory fake of the Bot API" mean here?

**Decision:** Two. `FakeGateway` fakes the port: it holds the matches, refuses a command
whose `turn_id` is not the decision's, answers a repeated command as a duplicate and
injects faults. `FakePlatform` puts the same world behind `httpx2.MockTransport`, so the
SDK's real client runs against it with the planted token, and the whole path from a tool
to the wire and back is exercised. The real-app tests reuse the SDK's `sdk_server` (the
real composition root, served by uvicorn in the test's loop, over the in-memory store), as
the ticket's brief asks; BG-62 adds the separate server process over PostgreSQL.

### Q016-REGISTRATION
**Question:** Does this ticket register the server in Claude Code?

**Decision:** No. Registering a server that runs code and holds a token is the owner's
step, and company policy requires IT and Security approval; it is BG-62's, which records
whether the owner has approved. The documentation gives the command for the owner:
`claude mcp add --env BG_BOT_TOKEN=... backgammon -- uv run backgammon-mcp`, run from the
repository so that `uv run` finds the package, with `BG_SERVER_URL` too when the platform
is not on `localhost:8000`.
