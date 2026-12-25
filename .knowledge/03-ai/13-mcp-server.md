# MCP Server

`backgammon_mcp` (`sdk/mcp`, BG-61 and BG-62) lets an LLM client such as Claude Code or Claude Desktop play a match. It is a stdio MCP server built on the MCP Python SDK, and a client of the Bot API (`.knowledge/02-protocol/06-bot-api.md`) like the Python bot SDK it builds on (`.knowledge/03-ai/10-python-bot-sdk.md`): it calls the platform through the SDK's `BotClient` with an ordinary bot token that the operator issued, and has no other way in, so a model gets no access that a bot does not have. A model sees the position and the numbered legal plays and can only choose among them: the server decides what is legal (ADR-003), and an action it refuses is never applied.

## Running it

The server reads two variables and serves MCP over standard input and output:

| Variable | Meaning |
|---|---|
| `BG_BOT_TOKEN` | Required. The token the operator issued with `backgammon-bots issue` (`.knowledge/02-protocol/05-bot-tokens.md`). A secret: it goes in the environment only |
| `BG_SERVER_URL` | The platform's address; `http://localhost:8000` by default (`make api`). An unset or empty variable takes the default |

```bash
BG_BOT_TOKEN=bgb_... uv run backgammon-mcp        # or: python -m backgammon_mcp
```

Before it serves anything it checks the token with `GET /api/v1/bot/me`. When the token is missing, refused or revoked, when the platform does not answer, or when the address is not `http://` or `https://`, it prints one line on standard error and exits with status 1:

```text
backgammon-mcp: BG_BOT_TOKEN is not set: set it to the bot token the operator issued with `backgammon-bots issue`
```

Standard output carries nothing but MCP frames: the package prints nothing, and the MCP SDK's own logging goes to standard error.

### Registering it in Claude Code (the owner's step)

An MCP client starts the server itself. Registering a server that runs code and holds a token is the owner's decision, and company policy requires approval from IT and Security first, so no agent and no pull request does it, and none of them reads or changes a client's MCP configuration. Until the owner has registered it and run Claude Code, the automated acceptance test below is the evidence that a model can finish a match, and UAT-22 stays pending. For Claude Code the command, run from the repository so that `uv run` finds the package, is:

```bash
claude mcp add --env BG_BOT_TOKEN=YOUR_BOT_TOKEN --env BG_SERVER_URL=http://localhost:8000 backgammon -- uv run backgammon-mcp
```

`backgammon-bots snippets [--server-url URL]` prints it, beside a Python SDK bot, ready to copy: `YOUR_BOT_TOKEN` stands where the token goes, and the command reads no database and no token, so it can never print one. The operator's steps before it and the whole run are in "The Claude Code acceptance run" below.

## The tools

Names are verbs, arguments are few, and every refusal says why and what is allowed. A model names a match by its id, which `list_matches` gives.

| Tool | Arguments | Does |
|---|---|---|
| `get_match_state` | `match_id` | Reads a match: the score, the position, the cube, the dice, whose turn it is, and the decision the model owes, if any. Read-only |
| `list_legal_plays` | `match_id` | The legal plays of the roll, numbered, with their notation; the only plays `make_play` accepts. Read-only; only when a play is owed |
| `wait_for_turn` | `match_id`, `timeout_seconds` (0 to 30, 20 by default) | Waits until a decision is owed or the match is over. Returns `your_turn` with the position (and the legal plays for a play), `match_over` with the result, or `keep_waiting`: call it again. Read-only |
| `list_matches` | `limit` (1 to 100), `cursor` | The bot's matches, newest first, with the opponent, the score, whose turn it is and the result. Read-only |
| `start_match` | `opponent` (`bot-random` by default), `format` (`match` or `money`; `match`), `points` (1 to 64; 1), `jacoby` (false) | Starts a match against a built-in bot and returns its id and how it stands, read once it exists, so the model may act at once. The opening roll decides who moves first. An opponent that is not built in is refused with the ids that are |
| `roll_dice` | `match_id` | Rolls, when a turn is owed |
| `make_play` | `match_id`, `play` | Plays a legal play, named by its id (`3`) or its notation (`24/18 13/11`) |
| `offer_double` | `match_id` | Offers a double, before rolling, when the cube is in the middle or the bot's and doubling is allowed |
| `respond_to_double` | `match_id`, `response` | `take` or `drop` the opponent's double |
| `offer_resignation` | `match_id`, `level` (`single`, `gammon` or `backgammon`; `single` by default) | Offers to resign at a level; the opponent accepts or refuses |
| `respond_to_resignation` | `match_id`, `accept` | Accepts or refuses the opponent's offer |
| `ready_for_next_game` | `match_id` | Says the bot is ready, between the games of a match against another outside bot; a built-in bot starts its games itself |

`ready_for_next_game` is the one tool beyond the ticket's list: in a match that the operator set up for two outside bots, each bot is asked to be ready between games, and without it a model could not play past the first game. The planned challenge tools do not exist (see "Finding a game").

The reading tools are annotated read-only and idempotent; the others change a match, and `respond_to_double` and `offer_resignation`, which can give a game up, are annotated destructive. Each tool has an output schema, and returns the text a model reads and the same facts as MCP structured content.

### The resource

`backgammon://rules` (Markdown, about 900 words) is the rules text for a model: how the server and the model share the work (the server rolls and decides what is legal, the model chooses among the listed plays, and any other play is refused), the board and the notation, dice and plays, the cube, gammons and backgammons, the Crawford and Jacoby rules, resigning, and what the server decides. The server's `instructions`, which a client shows at the handshake, point to it and give the loop of a game.

## Finding a game

There is no lobby. People are never matched with outside bots and outside bots do not challenge each other (ADR-010), so a model finds a game in three ways, all through the tools:

| Way | Tool | When |
|---|---|---|
| Start one | `start_match` | Against a built-in bot, at any time: `opponent`, `format`, `points`, `jacoby`. The bot plays White; the opening roll decides who moves first. A bot plays at most ten matches at once: at the limit the tool says so and points to `list_matches` |
| Find one | `list_matches` | The bot's own matches, in progress and finished, the ones it started and the ones the operator set up for it, newest first. A model that lost its context resumes with it |
| Wait for the turn | `wait_for_turn` | A match is found, and the model waits until it owes a decision, or the match is over. It takes a match id and a timeout of 0 to 30 seconds, and answers before the time is up: `your_turn` (the position, and the legal plays for a play), `match_over` (the result) or `keep_waiting` (call it again). A model cannot hold a socket, and the tool returns before any client's own limit on a tool call |

`list_challenges`, `create_challenge` and `accept_challenge` are not built: they would be a lobby for bots, which the scope change of 2026-12-24 left out. A match between two outside bots is set up by the operator, who runs the server: `backgammon-bots match WHITE BLACK` (`.knowledge/02-protocol/05-bot-tokens.md`). Each bot finds it with `list_matches`, and `wait_for_turn` starts it by reading it, as BG-60 describes; between its games each bot is asked to be ready (`ready_for_next_game`).

`start_match` takes any id the server accepts, and the package holds no list: `bot-random` is the only built-in bot today, and when it is not the opponent asked for, the platform's refusal names the ones that are (`Nothing was started: no built-in bot has id bot-nobody: ...; the built-in bots are: bot-random.`). The catalogue of M5 (BG-63) widens the answer with no change here.

A model that never answers does not stall the platform: a match waits for its bot, and there is no clock on it until M6 (BG-50's limits). It counts among the bot's ten matches in progress until it ends; a model that gave up resumes it with `list_matches`, or ends it with `offer_resignation`, which the built-in bots accept.

## What a model sees

Every view is from the bot's seat: `you` and `opponent` replace `white` and `black`, and every point number is on the bot's own numbering (it moves from 24 to 1; the opponent's checkers are shown on the same numbering, the bar is 25 and off is 0), which is also the numbering of the legal plays. A model never translates. The opening position, as `get_match_state` writes it:

```text
Match 8d9ee65b-5676-4102-b4bc-f3613fe03b28: you play white against Random. Match to 1 point (Crawford rule).
Score: you 0, opponent 0. Game 1.
Position, on your numbering (you move from point 24 down to point 1; your home board is points 1 to 6; the bar is 25 and off is 0):
  point 24: you x2
  point 19: opponent x5
  point 17: opponent x3
  point 13: you x5
  point 12: opponent x5
  point 8: you x3
  point 6: you x5
  point 1: opponent x2
Bar: you 0, opponent 0. Borne off: you 0, opponent 0. Pips: you 167, opponent 167.
Cube: 1, in the middle: either player may double.
Dice: not rolled yet. On turn: you. Position id: 4HPwATDgc/ABMA.
It is your turn to start. Choose one: roll_dice, offer_double, offer_resignation (roll_dice rolls; offer_double turns the cube before you roll).
```

The structured content is the same facts as a `MatchState`: its points, bar, borne off, pips, dice, cube and owner, score, Crawford state, who is on turn and `owed`, the decision owed with its kind, its `turn_id`, the tools that answer it and, for a play, how many legal plays there are. `list_legal_plays` returns them numbered:

```text
Legal plays for 6-1 (turn 4), 3 in all. Pass one id, or its notation, to make_play: no other play is accepted.
  0: 24/18 18/17
  1: 13/7 8/7
  2: 24/18 6/5
Notation is from your side: 13/7 moves a checker from point 13 to point 7, bar is the bar, off is a checker borne off and * is a hit.
```

A play is written `from/to` for each move, with `bar` and `off`, and `*` after a hit. The server reads a model's notation leniently, in any order, spacing or case, with chains (`24/18/17`) and counts (`8/5(2)`), and compares the checkers' starting and ending points; a text that names no legal play is refused with the list of plays. The package never decides what is legal.

### A session

A model's first calls on a real platform, as the server answered them (positions are shortened to `...`, and ids to their first characters). The opponent won the opening roll, so the match starts with nothing owed:

```text
> start_match {"opponent": "bot-random", "points": 1}
Started a new match.
Match 1e9fdace-...: you play white against Random. Match to 1 point (Crawford rule).
Score: you 0, opponent 0.
You owe nothing now: the opponent is to move. Call wait_for_turn.

> wait_for_turn {"match_id": "1e9fdace-...", "timeout_seconds": 10}
It is your turn.
...
It is your turn to start. Choose one: roll_dice, offer_double, offer_resignation (roll_dice rolls; offer_double turns the cube before you roll).

> roll_dice {"match_id": "1e9fdace-..."}
You rolled the dice. Call list_legal_plays to see the roll and your legal plays. If the roll allows no move the turn passes by itself: call wait_for_turn.

> wait_for_turn {"match_id": "1e9fdace-...", "timeout_seconds": 10}
It is your turn.
...
Dice: 5 and 5. On turn: you. Position id: xGfiATDgc/ABMA.
You owe a play: 4 legal plays. Call list_legal_plays, then make_play with a play's id. You may also call offer_resignation.
Legal plays for 5-5 (turn 6), 4 in all. Pass one id, or its notation, to make_play: no other play is accepted.
  0: 13/8 13/8 13/8 13/8
  1: 13/8 13/8 13/8 8/3
  2: 13/8 13/8 8/3 8/3
  3: 13/8 8/3 8/3 8/3

> make_play {"match_id": "1e9fdace-...", "play": "24/1"}
Error executing tool make_play: Nothing was sent. No legal play is written '24/1'.
Legal plays for 5-5 (turn 6), 4 in all. ...

> make_play {"match_id": "1e9fdace-...", "play": 0}
You played 0: 13/8 13/8 13/8 13/8. Call wait_for_turn to see what comes next.

(the model goes on, one wait_for_turn and one answer at a time, until wait_for_turn says the match is over)

> list_matches {}
Your matches, newest first:
  1e9fdace-...: against Random, match to 1 point, you 1 to 0, finished, you won

> start_match {"opponent": "bot-nobody"}
Error executing tool start_match: Nothing was started: no built-in bot has id bot-nobody: a bot plays one of the bots that decide in the server; the built-in bots are: bot-random.
```

## The loop and its rules

A game is `wait_for_turn`, then what it says the model owes, then `wait_for_turn` again, until `match_over`:

```mermaid
sequenceDiagram
    participant M as Model (MCP client)
    participant S as backgammon-mcp
    participant P as Platform (Bot API)
    M->>S: wait_for_turn(match, 20)
    S->>P: GET /matches/{id}/detail, then GET /decisions?wait=3
    P-->>S: the decision owed, with the numbered plays
    S-->>M: your_turn, the position, the legal plays
    M->>S: make_play(match, 1)
    S->>P: POST /matches/{id}/commands (submit_play, cmd_id, turn_id)
    P-->>S: ack
    S-->>M: You played 1: 13/7 8/7. Call wait_for_turn.
```

- **A model answers what it was shown.** The server remembers, for each match, the last decision it showed the model, and each action carries that decision's `turn_id` and a new UUIDv7 `cmd_id`. If the match moved on since, the platform refuses the command as stale, nothing is applied, and the model is told to read the match again. An action on a match the model has not looked at refuses once, and shows the match.
- **What the decision does not allow is refused before it is sent.** `make_play` on a turn, `roll_dice` when a play is owed, a double in the Crawford game, anything when it is the opponent's move: a tool error that says why (`offer_double is not an action you may take now (this is the Crawford game, in which nobody may double)`) and which tools answer what is owed.
- **A command that got no answer is sent again, with the same id.** `BotClient` never retries, so the tool sends the same command object up to three times, pausing a second and then two. A command the platform applied before the answer was lost comes back as a duplicate `ack` and the result says so; if nothing ever answers, the model is told that the command may or may not have been applied, and to read the match. A later command carries a new id, and cannot be applied twice, since the decision it answers is numbered.
- **A limit is told, not waited out.** A 429 becomes a tool error that names the seconds `Retry-After` asked for, with no retry inside the server: the model decides what to do with the time, and a tool call stays short.
- **Waiting.** The Bot API has no wait for one match, so `wait_for_turn` reads the match's detail, then long-polls `/decisions` for at most three seconds at a time, and reads the match again after each poll, until the model's time is up. The slices matter: a poll wakes for a decision in any match of the token and nothing wakes it when a match ends on the opponent's move, so the end is seen within three seconds. A poll that answers at once with another match's decisions makes the wait rest a second. A lock serialises waits, because a token has one waiting poll; a call never blocks longer than its timeout.
- **Between games.** Against a built-in bot the model is never asked to be ready. Between two outside bots both are asked, and the second answer is stale: `ready_for_next_game` reports it like any stale turn, and the next call is `wait_for_turn`.

## Secrets and stdout

The token is read once by `read_settings`, whose `Settings` hides it from its `repr`, and handed to `BotClient`, which keeps it in a private slot and sends it in the `Authorization` header only. No module of the package reads it again. The messages that quote an error quote the SDK's, which never hold the token, or the platform's own words, and the fallback names only the kind of error. A test provokes every failure (a limit, a lost connection, a crash, a body no model reads, a stranger's match, a lost answer, a revoked token) over the SDK's real client and searches every result, the tool list, the resource, the logs and both streams for the planted token and for any `bgb_` text.

## What the package holds

| Module | Holds |
|---|---|
| `cli` | The `backgammon-mcp` command: the settings, the token check, one line on stderr and status 1 when it cannot start |
| `server` | `build_server`: the MCP SDK's `MCPServer`, the tools, the resource; the only user of the MCP SDK |
| `player` | `Player`: what each tool does, over the `BotGateway` port |
| `describe`, `render` | The platform's models as the views a model reads, and the views as text |
| `views`, `notation` | The views (the tools' output schemas); plays written and read in notation |
| `ports`, `rules`, `settings` | `BotGateway` (the Bot API's routes the tools use, `start_match` included), the rules text, the variables |
| `errors` | `ConfigurationError` and `ToolRefusal` under `McpServerError` |

Import-linter keeps four rules: the package never imports the server, the engine or the AI package (the protocol imports the engine itself, so only its own imports count); nothing imports it; only `server` imports the MCP SDK; and the modules form layers, with `cli` on top. The MCP SDK is pinned (`mcp==2.3.0`, released 2026-10-02): its second major version renamed FastMCP to `MCPServer`, so one module uses its bindings (RISK-11), and a change of version is a decision. Of its 13 new locked packages the newest is 21 days old; the workspace's `constraint-dependencies` hold back three that had younger releases.

## Tests

`backgammon_mcp` has 100% line and branch coverage, enforced by `make test-backend`.

- **Over fakes.** `FakeGateway` fakes the port: it holds the matches, refuses a command whose `turn_id` is not the decision's, answers a repeated `cmd_id` as a duplicate, and injects faults. The Player's tests cover each tool's command, every refusal, the wait (at once, woken, run out, clamped, other matches' decisions, the end of a match, two waits at once, a limit) and the resends. The notation has a Hypothesis round-trip property, and the texts are checked word for word on the opening position.
- **Over a session.** An MCP client is connected in memory to the server (`Client(server)`): the tool list with its annotations, descriptions and output schemas, the text and structured content of each result, tool errors, arguments the schemas refuse, and the resource. A scripted match is played to its end through the tools alone, once over the Player's port and once over the SDK's real client and an in-memory fake of the Bot API's HTTP routes, which is also where the secrecy scan runs.
- **On the real platform.** `sdk/mcp/tests/test_end_to_end.py` serves the composition root's app, with the Random bot in its process pool over an in-memory database, under uvicorn inside the test (the SDK's `sdk_server`), and a stand-in model plays a whole 1-point match through the tools, by ids and by notation; once offering a double; a resignation the bot accepts ends one; an illegal id, garbled notation and an action out of turn change nothing; a play that answers a decision another client of the bot had answered is refused as stale; and, behind a proxy that cuts the connection after the platform applied a play, the resend is acknowledged as a duplicate and the play is in the log once. `test_stdio.py` plays a whole match through the server started as `python -m backgammon_mcp` in a real subprocess, over stdio, with the MCP SDK's stdio client, and checks that a start with no or a refused token exits with status 1, an empty standard output and the reason on standard error. Two more tests have the model start its match with `start_match` (a 1-point match played to its end, and a money session with the Jacoby rule), and one shows the real server refusing an unknown opponent with the names of the built-in bots. None of that needs Docker; the acceptance test below does.

## The acceptance test

`sdk/mcp/tests/test_acceptance.py` is the end-to-end test of the MCP lane (BG-62). It runs everything the way an operator does, in separate processes that meet over the network, a database and standard input and output, with nothing of the Bot API faked:

1. PostgreSQL 17 in a testcontainer, migrated (`server_postgres`, the helper of the server's own PostgreSQL tests);
2. the real server, `uvicorn backgammon_server.main:create_app`, as a separate process over it, on a free port;
3. the operator's `backgammon-bots create` and `issue`, which print the bot's token;
4. `backgammon-mcp`, started for that bot with the environment an MCP client gives it (`BG_BOT_TOKEN`, `BG_SERVER_URL`), and driven over stdio by the MCP SDK's own client through the tools alone, by a stand-in model (`mcp_model.Model`) that reads each result and calls the next tool, as the tools' texts tell a model to.

Four scenarios, each with its own database, server and bot (about 13 seconds each):

- **A whole match.** `start_match`, then `wait_for_turn`, `roll_dice`, `list_legal_plays` and `make_play` (by id and by notation) until the match against the Random bot is over; the match list shows it finished, and the server's own snapshot says `match_over`.
- **The cube.** The model offers a double the first time it may (`offer_double`), and the match still ends. The Random bot never doubles, so `respond_to_double` is covered by the unit tests.
- **A match the operator sets up.** `backgammon-bots match BOT bot-random --length 1`; `list_matches` finds it in progress, and the model plays it out.
- **Mistakes.** An illegal id, garbled notation, an action out of turn and an unknown opponent are tool errors that leave the match as `get_match_state` describes it and the `seq` of its last event as the server reads it. Then another client of the same bot rolls first, so that the model's decision is stale: the model's `roll_dice` is refused as stale, the match log is as the other client left it, and the model reads the match and plays on to the end.

Like the server's other PostgreSQL tests it is skipped on a machine without Docker, saying why (`PostgreSQL is not available for this test`), and with `CI` set, as GitHub Actions sets it, it fails instead of skipping, so CI always runs it (`make test-backend`). The three processes it starts are stopped when each scenario ends; the container is labelled `backgammon-ai.tests=postgres` and removed when it stops. Its processes are not measured by the coverage gate: `backgammon_mcp`'s 100% comes from the other tests.

## The Claude Code acceptance run (the owner's runbook)

**Status: UAT-22 is pending the owner's run. It has not passed.** Registering the server needs the owner, and company policy requires IT and Security approval, which has not been given; an agent never registers it. The acceptance test above is the evidence until then. When the owner has run this, the pull request (or the next one) records the result, and until then it says that the run is pending.

**Before you start:** the approval of IT and Security to register an MCP server that runs `uv run backgammon-mcp` and holds a bot token; Docker; the `claude` command; `uv sync` done in the repository. The token goes in Claude Code's configuration when you register it: use a token with a label of its own, and revoke it at the end.

1. **A database and the platform.** In a terminal at the repository root:

   ```bash
   make db-up                          # prints the BG_DATABASE_URL to export
   export BG_DATABASE_URL=...          # the URL it printed
   make db-migrate
   make api                            # the platform on http://localhost:8000; leave it running
   ```

2. **A bot and its token.** In a second terminal, with the same `BG_DATABASE_URL` (`BOT_ID` is the id that `create` prints):

   ```bash
   uv run backgammon-bots create "Claude Code"                 # prints the bot id
   uv run backgammon-bots issue BOT_ID --label claude-code     # prints the token once: copy it now
   uv run backgammon-bots snippets                             # prints the registration command to copy
   ```

3. **Register the server** (after the approval), from the repository root, with the token in place of `THE_TOKEN`:

   ```bash
   claude mcp add --env BG_BOT_TOKEN=THE_TOKEN --env BG_SERVER_URL=http://localhost:8000 backgammon -- uv run backgammon-mcp
   claude mcp list                     # `backgammon` should be connected
   ```

   The check starts `backgammon-mcp`, which verifies the token with `GET /api/v1/bot/me`: a wrong token, a platform that is not running or a missing `uv` shows as a failed connection, and `claude mcp get backgammon` says more.

4. **Run Claude Code** in the repository (`claude`) and give it this prompt:

   > Use the `backgammon` MCP server to play a backgammon match. Read the `backgammon://rules` resource first. Start a match to 1 point against `bot-random` with `start_match`, then play it to the end: call `wait_for_turn`, do what it says you owe, and call `wait_for_turn` again, until it says the match is over. Choose only among the legal plays the server lists. When the match is over, tell me who won, the score, and how many tool calls you made, and mention any call the server refused.

   Claude Code asks before it calls a tool of a new server: a match takes about a hundred calls, so allow the server's tools for the session when it asks (`claude --help` shows the flag for allowed tools in your version).

5. **What to check.** UAT-22 passes when all of these hold:
   - Claude called `start_match` and got a match id, and used `wait_for_turn`, `roll_dice`, `list_legal_plays` and `make_play` without help from you;
   - it played only legal plays; if the server refused a call, Claude read the reason and carried on (note which calls were refused, and why);
   - it ended with the match over and told you the result. Confirm it from the server's side, with a second look that does not go through Claude: `curl -s -H "Authorization: Bearer <the token>" "http://localhost:8000/api/v1/bot/matches?limit=1"` shows the match with `"status": "finished"` and its `result`;
   - the token appears nowhere in what Claude showed, and the platform's terminal has no error.

6. **Record it** in the pull request: `UAT-22: passed on <date>, Claude Code <claude --version>, model <name>, match <id>, <won or lost> <score>, <number of tool calls> calls, <refused calls, if any>`. If it did not pass, record what happened instead: the tool texts are the first thing to change.

7. **Clean up.** `claude mcp remove backgammon`; `uv run backgammon-bots list` shows the token's prefix and `uv run backgammon-bots revoke <prefix>` makes the platform refuse it at once; stop `make api` and run `make db-down`.

**A second run (optional).** The operator sets up a match between the MCP bot and another outside bot, such as one written with the Python SDK: create and issue a second bot, then `uv run backgammon-bots match <the MCP bot's id> <the second bot's id> --length 1`. Start the second bot with `BotRunner.run()` (`.knowledge/03-ai/10-python-bot-sdk.md`; the example bot only plays matches it starts), and ask Claude Code to find its match with `list_matches` and play it. Between the games of a longer match both bots are asked to be ready, and Claude uses `ready_for_next_game`.
