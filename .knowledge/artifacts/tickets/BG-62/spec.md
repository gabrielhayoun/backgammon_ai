# Spec: MCP game finding and the Claude Code acceptance run

**File:** `.knowledge/artifacts/tickets/BG-62/spec.md`
**Task ID:** BG-62
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-62-mcp-game-finding`, uncommitted; Q001, Q003,
Q004 and Q009 are worth the owner's confirmation; UAT-22 is pending the owner's run)

---

## Overview

- **Summary.** Finish the MCP server (Component 9, FR-310, INT-06, US-20, US-25, US-26,
  UF-09, UAT-22) by letting a model start and find games without a lobby, and prove that it
  plays a whole match. The ticket adds:
  - the tool `start_match`, which starts a match against a built-in bot through
    `POST /api/v1/bot/matches`; with BG-61's `list_matches` (the bot's own matches, the
    operator's included) and `wait_for_turn`, a model finds a game in three ways, and the
    planned challenge tools do not exist;
  - `backgammon-bots snippets`, the operator's copy-ready snippets for the Python SDK and
    for registering the MCP server, with a placeholder where the token goes;
  - the automated acceptance test: the real server as a separate process over PostgreSQL,
    the operator's real commands, and `backgammon-mcp` driven over stdio by the MCP SDK's
    client until a match ends;
  - the documentation, with the owner's runbook for the Claude Code run (UAT-22), which an
    agent cannot do.
- **Problem.** BG-61's server can read and act, but a model has no way to begin a match:
  the tests started theirs with the SDK's client. And the M4 criterion, "an MCP client
  finishes a full match against a built-in bot through `backgammon-mcp`, over stdio, with
  an operator-issued token", has no test that runs the pieces the way an operator does.
- **Goals.** A model starts a match with one call and gets the id and the position; an
  unknown opponent is refused with the names the server accepts; the acceptance test is
  the end-to-end test of the MCP lane and runs in CI; the owner can run Claude Code against
  a local platform from the documentation alone.

## Success Criteria

- **S001-START**: `start_match(opponent="bot-random", format="match", points=1,
  jacoby=false)` starts a match through the Bot API and returns the new match's id and
  state, as text and as structured content; the model has been shown the match, so it may
  act at once (AC 1).
- **S002-REFUSALS**: an opponent that is no built-in bot is refused with the ids the server
  accepts; a bot at its limit of matches is told to read `list_matches`; a request the
  platform's models refuse is refused before it is sent (AC 1).
- **S003-FIND**: `list_matches` (BG-61) lists the matches in progress and finished,
  including the operator's; `wait_for_turn` (BG-61) is bounded by its timeout of at most 30
  seconds; both are covered again by the acceptance test (AC 1, AC 2).
- **S004-NO-CHALLENGES**: `list_challenges`, `create_challenge` and `accept_challenge` do
  not exist; the docs say why (AC 3).
- **S005-SNIPPETS**: `backgammon-bots snippets [--server-url URL]` prints a snippet for the
  Python SDK and the command that registers the MCP server (`claude mcp add --env
  BG_BOT_TOKEN=YOUR_BOT_TOKEN ... backgammon -- uv run backgammon-mcp`); it reads no
  database and no token, and a test shows that no token can appear in it (AC 6).
- **S006-ACCEPTANCE**: an automated test starts PostgreSQL 17 in a testcontainer, the real
  server as a separate process over it, issues a bot and a token with `backgammon-bots`,
  spawns `backgammon-mcp` as a subprocess, and drives it over stdio with the MCP SDK's
  client, through the tools alone, until a match against the Random bot ends; the cube tool
  is used; a match the operator sets up is found with `list_matches` and played out;
  skipped locally without Docker, with the reason, always run in CI (AC 4).
- **S007-MISTAKES**: an illegal play, a play from a stale turn, an action out of turn and
  an unknown opponent each get a tool error and leave the match unchanged, and the model
  then plays the match to its end (AC 5).
- **S008-DOCS**: the MCP page of the AI chapter gives the registration command, the tools,
  a transcript, the operator's steps and the owner's runbook; UAT-22 is recorded as pending
  the owner's run, not passed (AC 7).
- **S009-VALIDATED**: `make check`, `make docs`, `pre-commit` on the changed files; the new
  and changed code of `backgammon_mcp` and of the SDK at 100% line and branch coverage.

## Requirements Analysis

**Functional Requirements**

- **F001-GATEWAY-START**: `BotGateway` gains `start_match(request) -> MatchSnapshot`,
  which the SDK's `BotClient` satisfies as it stands.
- **F002-PLAYER-START**: `Player.start_match(opponent, scoring, points, *, jacoby)`: write
  the request (refusing what the models refuse), send it, read the new match (which shows
  it to the model), and return `MatchStarted`.
- **F003-VIEW**: `MatchStarted(match_id, state)` and its text, `started_text`: "Started a
  new match.", then the match as `get_match_state` writes it, ending with what to call.
- **F004-TOOL**: the tool `start_match` in `server.py`, annotated as acting (not read-only,
  not idempotent, not destructive, not open-world), with a schema whose arguments all have
  defaults: `opponent` (a string of 1 to 64 characters), `format` (`match` or `money`),
  `points` (1 to 64), `jacoby` (boolean).
- **F005-SERVER-TEXTS**: the server's `instructions` and the module's docstring say how a
  model finds a game.
- **F006-SNIPPETS**: `backgammon-bots snippets [--server-url URL]`; `URL` is an http or
  https address, a usage error otherwise (status 2); the output is shell-safe.
- **F007-SERVER-NAMES**: the server's refusal of an opponent that is not built in names the
  built-in bots (the one change under `backend/`).
- **F008-SDK-MESSAGE**: `CommandRefusedError.message`, the server's words without the code
  (the one change in the SDK).
- **F009-ACCEPTANCE**: the test helpers `mcp_stack` (the server process, the operator's
  commands, the stdio parameters) and the tests of `test_acceptance.py`; `Model.start`
  and `Model.until_owed`.
- **F010-DOCS**: the MCP page, the package README, the bot-tokens page, the Bot API page,
  the SDK's pages, the architecture table and `AGENTS.md`.

**Non-Functional Requirements**

- **N001-LAYERING**: nothing new imports the MCP SDK outside `server.py`; the package still
  makes no HTTP call itself (the SDK's client does); import-linter agrees.
- **N002-NO-SECRETS**: the secrecy scan of BG-61 also provokes every failure of
  `start_match`; the snippets never read a token.
- **N003-PROCESSES**: the acceptance test stops every process and container it starts; its
  processes are the commands an operator types, found next to the test's interpreter.
- **N004-COVERAGE**: `backgammon_mcp` and `backgammon_bot` stay at 100%; the acceptance
  tests do not count towards it (they run in other processes).
- **N005-TIME**: each acceptance scenario takes about 13 seconds (the server's start, then a
  1-point match against Random), and fails by a deadline of 300 seconds instead of hanging.

**Edge Cases**

- **E001-OPPONENT-OPENS**: after the start the opponent may move first: nothing is owed,
  and the text says to call `wait_for_turn`.
- **E002-START-THEN-LOST-READ**: the match was created but reading it failed (a limit, a
  lost answer): the refusal names the new match's id and says to call `get_match_state`,
  so the id is never lost.
- **E003-BAD-ID**: an opponent id with characters an id may not hold (a space, a slash), or
  points that are 0 or 65 when the Player is called directly: refused before any request.
- **E004-INAPPLICABLE-ARGUMENT**: `points` with a money session and `jacoby` with a match
  are not used.
- **E005-LIMIT**: a bot already plays ten matches: the platform's 409 `LIMIT_REACHED`, told
  with the platform's words and a pointer to `list_matches`.
- **E006-OPERATOR-MATCH-NOT-STARTED**: a match the operator set up has no decision until
  the bot connects: `list_matches` shows it in progress, and `wait_for_turn` starts it by
  reading it (BG-60), which the acceptance test shows.

**Out of Scope**

- Registering the server in Claude Code or any MCP client, by an agent or a test: the
  owner's step, and company policy requires IT and Security approval (Q009). No MCP
  client configuration is read or changed.
- `list_challenges`, `create_challenge`, `accept_challenge`: they would be a lobby for
  bots (the blueprint's decision).
- A second built-in bot, or ratings: the catalogue is BG-63, and `start_match` accepts
  whatever ids the server accepts, with no change here.
- Anything in the CI workflows: the existing `ci` run already runs `make test-backend`
  with `CI` set, and the paths filter already lists `sdk/**`.

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the SDK's `message` and the server's names;
  the snippets; the port's fake and the Player; the view and its text; the tool in an
  in-memory session; the whole-match tests with the tool over the real in-process
  platform; the acceptance tests; the docs.
- **Why the Player reads after starting.** The start answers a snapshot, which has no
  decision; reading the detail gives the state a model needs, with what it owes, and
  remembers the decision the model was shown, so that `roll_dice` can follow at once (the
  server refuses an action on a match it has not shown, BG-61 E001).
- **Why the names come from the server.** The blueprint says BG-63 widens the opponents
  with no change here, so the package holds no list: the server's refusal names them.
- **Integration points.** `BotClient.start_match` (BG-51), `POST /api/v1/bot/matches`
  (BG-50), `GET /api/v1/bot/matches` and `/detail` (BG-60), `backgammon-bots` (BG-49,
  BG-60), `server_postgres` (BG-35), `mcp_model`, `mcp_platform` (BG-61).

### Related ADRs

- `ADR-010 - Guest-only identity` (an operator-issued bot token is the only way in; no
  lobby, no challenges)
- `ADR-002 - Layering and package boundaries`, `ADR-003 - Legal-move graph`,
  `ADR-005 - Real-time protocol`, `ADR-009 - PostgreSQL` (the acceptance test's database)

### Code Quality Considerations (Coding Standards IDs)

- **General:** Y406, Z301, Z302, Z304, Y412 (the ticket's), Y415, Z200 (no token in the
  snippets), Z303 (fakes for the unit tests, the real thing for acceptance).
- **Python:** PY102 (the port stays a Protocol), PY501 and PY507 (`ToolRefusal`), PZ113.

## Detailed Component Design

- **C001-PORT**: `ports.BotGateway.start_match`.
- **C002-PLAYER**: `player.Player.start_match`, `_request`, `_start_refusal`.
- **C003-VIEW**: `views.MatchStarted`; `render.started_text`.
- **C004-TOOL**: `server.start_match`, `server.DEFAULT_OPPONENT`, `server.INSTRUCTIONS`.
- **C005-SNIPPETS**: `bots_cli.snippets`, `bots_cli._server_url`, the `snippets` sub-command.
- **C006-SERVER-NAMES**: `application.start_bot_match.StartBotMatch.execute`.
- **C007-SDK**: `errors.CommandRefusedError.message`.
- **C008-STACK**: `mcp_stack.running`, `Platform`, `mcp_command`.

**Public interfaces**

```python
class BotGateway(Protocol):
    async def start_match(self, request: BotMatchRequest) -> MatchSnapshot: ...

class Player:
    async def start_match(
        self, opponent: str, scoring: Literal["match", "money"], points: int, *, jacoby: bool
    ) -> MatchStarted: ...

# the tool, as a model sees it
start_match(opponent: str = "bot-random", format: "match" | "money" = "match",
            points: int = 1, jacoby: bool = False) -> MatchStarted

def snippets(server_url: str) -> str
```

**Algorithms**

- **L001-START** (`Player.start_match`): write the request (E003); send it, mapping the
  platform's refusals (L002); read the new match (the Player remembers its decision); a
  refusal in that read names the match (E002); describe the match.
- **L002-START-REFUSAL**: a `CommandRefusedError` is told as "Nothing was started: " and
  the platform's words, with a pointer to `list_matches` for `LIMIT_REACHED`; any other
  error of the SDK is told as for the other tools (a limit names its wait, a lost
  connection says to try again, a revoked token says to ask the operator).
- **L003-ACCEPTANCE** (`mcp_stack.running`): `backgammon-bots create`, then `issue`; start
  `python -m uvicorn backgammon_server.main:create_app --factory` on a free port with the
  settings in its environment; wait for `GET /api/v1/health`; yield the platform; at the
  end ask the server to stop and, after 30 seconds, kill it.

## Data Model

- **M001-STARTED**: `MatchStarted` with its JSON Schema as the tool's `outputSchema`.
- No database change, no wire change: the models of `backgammon_protocol` are unchanged.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SDK-MESSAGE**: `CommandRefusedError.message` is the server's words alone.
- **U002-SERVER-NAMES**: an opponent that is no built-in bot, an outside bot or a person
  is refused with the names of the built-in bots.
- **U003-SNIPPETS**: the output names both snippets, the placeholder, the address (default,
  given, quoted, refused); it needs no database and never holds a token, even with one in
  the environment; `--help` names the command.
- **U004-PLAYER-START** (over `FakeGateway`): the request for a match and for a money
  session with and without Jacoby; the model may act at once; the opponent opening; an
  unknown opponent with the names; the limit; a request refused before it is sent; a limit,
  a lost connection and a refusal of the platform; a match that started but could not be
  read.
- **U005-TEXT**: `started_text` for a match whose first decision is owed and for one the
  opponent opens.
- **U006-SERVER** (an MCP session in memory): the tool is offered, its schema and its
  annotations; its result as text and structure; each format; arguments the schema refuses
  start nothing; an unknown opponent is a tool error that names the built-in bots.
- **U007-SECRECY**: the BG-61 scan also provokes the failures of `start_match`.

**Integration Test Scenarios**

- **I001-REAL-IN-PROCESS** (the SDK's `sdk_server`, in memory): a model starts a match with
  the tool and plays it to its end; a money session with Jacoby; the real server's refusal
  of an unknown opponent names `bot-random`.
- **I002-ACCEPTANCE** (PostgreSQL, a server process, `backgammon-bots`, `backgammon-mcp`
  over stdio): a whole match through the tools alone; a match in which the model offers the
  double; a match the operator sets up, found with `list_matches` and played; the mistakes
  (illegal id, garbled notation, an action out of turn, an unknown opponent, a stale roll
  by another client of the bot), each leaving the match's log where it was, then the match
  played to its end.
- **I003-PACKAGE**: the import contracts and the type check (`make lint`, `make typecheck`).

**Manual**

- **MT001-CLAUDE-CODE** (the owner; UAT-22): the runbook in the MCP page.
- **MT002-OPERATOR-MATCH** (the owner, optional): the operator sets up a match between the
  MCP bot and the SDK's example bot with `backgammon-bots match`.

## Risk Assessment

- **R001-DOCKER-IN-CI**: the acceptance test needs Docker, as the server's PostgreSQL tests
  do. Impact low: `CI` set fails a missing Docker instead of skipping, and GitHub's runners
  have it. Mitigation: `server_postgres.unavailable`.
- **R002-SLOW-START**: the server process takes about two seconds to start. Impact low.
  Mitigation: each scenario shares nothing and takes about 13 seconds; a deadline of 300
  seconds fails a hang.
- **R003-LEAKED-PROCESSES**: a test that is killed leaves its server. Impact low.
  Mitigation: `terminate`, then `kill`, in a `finally`; the container is labelled and
  removed when it stops.
- **R004-NAMES-IN-MESSAGE**: the server's refusal lists the built-in bots. Impact low: the
  ids are public (they are the opponents of the picker).

## Open Questions

Every question is decided for this ticket.

### Q001-ARGUMENTS
**Question:** What are `start_match`'s arguments, and their defaults?
**Decision:** `opponent` (default `bot-random`), `format` (`match` or `money`, default
`match`), `points` (1 to 64, default 1) and `jacoby` (default false). Flat arguments suit a
model better than a nested format object, and every argument has a default, so that
"start a match" is one call without arguments. The default is a 1-point match against
Random, the shortest game: a model that wants more says so. `points` is ignored in a money
session and `jacoby` in a match (E004). The ticket's "a match format" is `format`, `points`
and `jacoby` together. The bot plays White, as BG-50 fixes; the opening roll decides who
moves first.

### Q002-RESULT
**Question:** What does the tool return?
**Decision:** `MatchStarted(match_id, state)`: the id, and the match as `get_match_state`
would write it, read right after the start. Reading it is what lets the model act at once
(BG-61 E001) and tells it what it owes; if the opponent opens, `owed` is none and the text
says to call `wait_for_turn`. A failed read does not lose the id (E002).

### Q003-NAMES
**Question:** Where do "the names the server accepts" come from?
**Decision:** From the server's refusal. `StartBotMatch` already refuses an opponent that is
not built in (422 `NOT_FOUND`) but did not say which are; its message now ends with
"the built-in bots are: bot-random" (sorted, from the set it was built with). The package
holds no list, so BG-63's catalogue widens the answer with no change here. This is the one
change under `backend/`, with its test; the SDK's `CommandRefusedError` gains `message`, the
server's words without the code, so that the refusal quotes them alone. Worth the owner's
confirmation, since BG-61 changed nothing under `backend/`.

### Q004-NO-LOBBY
**Question:** What about `list_challenges`, `create_challenge` and `accept_challenge`?
**Decision:** They are not built, and the docs say why: people are never matched with
outside bots and outside bots do not challenge each other (ADR-010), so a challenge would be
a lobby for bots. A model finds a game three ways: `start_match` against a built-in bot,
`list_matches` for the bot's own matches (the operator sets up a match between two outside
bots with `backgammon-bots match`, and it appears there), and `wait_for_turn` for the
decision it owes. The server's `instructions` say so in one sentence.

### Q005-SNIPPETS
**Question:** What is the name and the shape of the snippets command?
**Decision:** `backgammon-bots snippets [--server-url URL]`, in the operator's tool, where
the operator already is. It reads no database and no token (it runs before the settings
are read), so it works on a machine with no `BG_DATABASE_URL`, and it cannot print a token.
It prints a Python SDK bot (the README's twenty lines, with the server's address as the
default) with the two `export` lines, and the registration command with `--env
BG_BOT_TOKEN=YOUR_BOT_TOKEN --env BG_SERVER_URL=URL backgammon -- uv run backgammon-mcp`,
beside the reminder that registering is the owner's decision. `YOUR_BOT_TOKEN` is a
placeholder that is safe in a shell, not a bracketed one that a shell would read as a
redirection. The address defaults to `http://localhost:8000`, is stripped of a trailing
slash, and is shell-quoted when it needs it.

### Q006-ACCEPTANCE-SHAPE
**Question:** How is "the real server as a separate process over PostgreSQL" built?
**Decision:** `mcp_stack.running`: the database is `server_postgres.POSTGRES` (the server's
own helper, so that the container, the template and the skip-or-fail rule are the same;
`sdk/mcp/tests/conftest.py` stops the session's container, and the root's `pytest`
`pythonpath` already lists `backend/server/tests`, with `mypy_path` now too). The server is
`python -m uvicorn backgammon_server.main:create_app --factory` with `BG_ENV=development`,
`BG_COOKIE_SECURE=false` and `BG_DATABASE_URL`, on a free port, its output in a file of the
test's temporary folder. The operator's commands are the installed console scripts
(`backgammon-bots create`, `issue`, `match`), found beside the test's interpreter, and the
MCP server is the `backgammon-mcp` console script started through the MCP SDK's
`StdioServerParameters` with `BG_BOT_TOKEN` and `BG_SERVER_URL`: the commands an MCP client
registers. Each scenario has its own database, server and bot, so scenarios share nothing.

### Q007-SCENARIOS
**Question:** Which scenarios, and what does "unchanged" mean?
**Decision:** Four: a whole match; a match with the double offered (the cube tool "when
offered": the Random bot never doubles, so `respond_to_double` is covered by the unit
tests); a match the operator sets up, found with `list_matches`; and the mistakes. Unchanged
is read two ways: the match as `get_match_state` describes it, and the `seq` of the last
event of the match as the server reads it through a second client of the same bot; both
read while the opponent is idle, since it is the model's move. The stale turn is made by
that second client rolling first, so that the model's decision has passed; the model's
`roll_dice` is then refused as stale, the `seq` is as the other client left it, and the
model reads the match and plays on to its end.

### Q008-OPERATOR-MATCH
**Question:** Does the acceptance test cover the operator's matches?
**Decision:** Yes, one scenario: `backgammon-bots match BOT bot-random --length 1`, then
`list_matches` finds it in progress, and the model plays it with `wait_for_turn`. It is the
automated half of the ticket's manual run (the MCP bot against the SDK's example bot, which
stays the owner's, MT002).

### Q009-CLAUDE-CODE
**Question:** What does this ticket do about the Claude Code run (UAT-22)?
**Decision:** Nothing is registered, by this ticket or by an agent: registering a server that
runs code and holds a token needs the owner, and company policy requires IT and Security
approval, which has not been given. The MCP page gains the owner's runbook (the commands,
a prompt for Claude Code, what to check, how to unregister), and UAT-22 is recorded as
pending the owner's run, not passed, in the page, the plan and the pull request. The
automated acceptance test is the evidence until then. Worth the owner's confirmation.

### Q010-ABANDONED-MATCHES
**Question:** What if a model never answers?
**Decision:** The Bot API's rule applies and this ticket documents it: a match between a bot
and a built-in bot waits for the bot, and is counted among the bot's ten matches in progress
until it ends; there is no clock on it until M6. A model that gives up leaves the match
where it is, and may resume it with `list_matches`; a bot at its limit is told so by
`start_match` and finishes or resigns one first. The built-in bots accept a resignation,
which ends the game, and the match when it is the last game (the in-process test shows it).
