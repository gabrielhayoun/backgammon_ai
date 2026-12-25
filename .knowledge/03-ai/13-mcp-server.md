# MCP Server

`backgammon_mcp` (`sdk/mcp`, BG-61) lets an LLM client such as Claude Code or Claude Desktop play a match. It is a stdio MCP server built on the MCP Python SDK, and a client of the Bot API (`.knowledge/02-protocol/06-bot-api.md`) like the Python bot SDK it builds on (`.knowledge/03-ai/10-python-bot-sdk.md`): it calls the platform through the SDK's `BotClient` with an ordinary bot token that the operator issued, and has no other way in, so a model gets no access that a bot does not have. A model sees the position and the numbered legal plays and can only choose among them: the server decides what is legal (ADR-003), and an action it refuses is never applied.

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

An MCP client starts the server itself. Registering a server that runs code and holds a token is the owner's decision, and company policy requires approval from IT and Security first, so no agent and no pull request does it (BG-62 records whether the owner has). For Claude Code, run this from the repository, so that `uv run` finds the package:

```bash
claude mcp add --env BG_BOT_TOKEN=bgb_... --env BG_SERVER_URL=http://localhost:8000 backgammon -- uv run backgammon-mcp
```

The operator's steps before it, on your own server: `make db-up`, `make db-migrate`, `backgammon-bots create "My model"`, `backgammon-bots issue <the bot's id>` (the token is shown once), and `make api` with `BG_DATABASE_URL` set. A match for the model is started with the Python SDK's client (`BotClient.start_match`) until BG-62 gives it a tool for that; `backgammon-bots match WHITE BLACK` sets one up between two outside bots.

## The tools

Names are verbs, arguments are few, and every refusal says why and what is allowed. A model names a match by its id, which `list_matches` gives.

| Tool | Arguments | Does |
|---|---|---|
| `get_match_state` | `match_id` | Reads a match: the score, the position, the cube, the dice, whose turn it is, and the decision the model owes, if any. Read-only |
| `list_legal_plays` | `match_id` | The legal plays of the roll, numbered, with their notation; the only plays `make_play` accepts. Read-only; only when a play is owed |
| `wait_for_turn` | `match_id`, `timeout_seconds` (0 to 30, 20 by default) | Waits until a decision is owed or the match is over. Returns `your_turn` with the position (and the legal plays for a play), `match_over` with the result, or `keep_waiting`: call it again. Read-only |
| `list_matches` | `limit` (1 to 100), `cursor` | The bot's matches, newest first, with the opponent, the score, whose turn it is and the result. Read-only |
| `roll_dice` | `match_id` | Rolls, when a turn is owed |
| `make_play` | `match_id`, `play` | Plays a legal play, named by its id (`3`) or its notation (`24/18 13/11`) |
| `offer_double` | `match_id` | Offers a double, before rolling, when the cube is in the middle or the bot's and doubling is allowed |
| `respond_to_double` | `match_id`, `response` | `take` or `drop` the opponent's double |
| `offer_resignation` | `match_id`, `level` (`single`, `gammon` or `backgammon`; `single` by default) | Offers to resign at a level; the opponent accepts or refuses |
| `respond_to_resignation` | `match_id`, `accept` | Accepts or refuses the opponent's offer |
| `ready_for_next_game` | `match_id` | Says the bot is ready, between the games of a match against another outside bot; a built-in bot starts its games itself |

`ready_for_next_game` is the one tool beyond the list of the ticket: in a match that the operator set up for two outside bots, each bot is asked to be ready between games, and without it a model could not play past the first game. The planned challenge tools do not exist (the operator sets up a match between two outside bots, and `list_matches` finds it), and `start_match` comes with BG-62.

The reading tools are annotated read-only and idempotent; the others change a match, and `respond_to_double` and `offer_resignation`, which can give a game up, are annotated destructive. Each tool has an output schema, and returns the text a model reads and the same facts as MCP structured content.

### The resource

`backgammon://rules` (Markdown, about 900 words) is the rules text for a model: how the server and the model share the work (the server rolls and decides what is legal, the model chooses among the listed plays, and any other play is refused), the board and the notation, dice and plays, the cube, gammons and backgammons, the Crawford and Jacoby rules, resigning, and what the server decides. The server's `instructions`, which a client shows at the handshake, point to it and give the loop of a game.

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
| `ports`, `rules`, `settings` | `BotGateway`, the rules text, the variables |
| `errors` | `ConfigurationError` and `ToolRefusal` under `McpServerError` |

Import-linter keeps four rules: the package never imports the server, the engine or the AI package (the protocol imports the engine itself, so only its own imports count); nothing imports it; only `server` imports the MCP SDK; and the modules form layers, with `cli` on top. The MCP SDK is pinned (`mcp==2.3.0`, released 2026-10-02): its second major version renamed FastMCP to `MCPServer`, so one module uses its bindings (RISK-11), and a change of version is a decision. Of its 13 new locked packages the newest is 21 days old; the workspace's `constraint-dependencies` hold back three that had younger releases.

## Tests

`backgammon_mcp` has 100% line and branch coverage, enforced by `make test-backend`.

- **Over fakes.** `FakeGateway` fakes the port: it holds the matches, refuses a command whose `turn_id` is not the decision's, answers a repeated `cmd_id` as a duplicate, and injects faults. The Player's tests cover each tool's command, every refusal, the wait (at once, woken, run out, clamped, other matches' decisions, the end of a match, two waits at once, a limit) and the resends. The notation has a Hypothesis round-trip property, and the texts are checked word for word on the opening position.
- **Over a session.** An MCP client is connected in memory to the server (`Client(server)`): the tool list with its annotations, descriptions and output schemas, the text and structured content of each result, tool errors, arguments the schemas refuse, and the resource. A scripted match is played to its end through the tools alone, once over the Player's port and once over the SDK's real client and an in-memory fake of the Bot API's HTTP routes, which is also where the secrecy scan runs.
- **On the real platform.** `sdk/mcp/tests/test_end_to_end.py` serves the composition root's app, with the Random bot in its process pool over an in-memory database, under uvicorn inside the test (the SDK's `sdk_server`), and a stand-in model plays a whole 1-point match through the tools, by ids and by notation; once offering a double; a resignation the bot accepts ends one; an illegal id, garbled notation and an action out of turn change nothing; a play that answers a decision another client of the bot had answered is refused as stale; and, behind a proxy that cuts the connection after the platform applied a play, the resend is acknowledged as a duplicate and the play is in the log once. `test_stdio.py` plays a whole match through the server started as `python -m backgammon_mcp` in a real subprocess, over stdio, with the MCP SDK's stdio client, and checks that a start with no or a refused token exits with status 1, an empty standard output and the reason on standard error. None of it needs Docker.

## What BG-62 must know

- **Add to this server, not around it.** `start_match` starts a match through `BotClient.start_match`, so the Player's port, `BotGateway`, gains `start_match`; add the tool in `server.py` beside the others, its view in `views.py` and its text in `render.py`. `list_matches` and `wait_for_turn` exist already, as the ticket of BG-62 describes them (the wait is bounded by its timeout and never longer than 30 seconds).
- **The wait is the Bot API's long-poll in slices**, so an acceptance test that expects `wait_for_turn` to return promptly when the model owes a decision gets it; one that waits for the end of a match sees it within three seconds of it.
- **A model must read before it acts.** An action on a match that this server session has not shown the model refuses once and shows the match; a stdio test that drives the tools without `get_match_state` or `wait_for_turn` first meets it.
- **The opening decision is usually a play**, not a roll: the opening roll decides who moves, and the winner of it owes a play with the dice already rolled. `wait_for_turn` returns the legal plays with it.
- **Registering the server is not done.** The registration command is above; the owner approves and runs it.
- **The test helpers.** `mcp_model.Model` plays a match through a session, `mcp_platform.FakePlatform` is the in-memory Bot API over `httpx2.MockTransport`, and the end-to-end tests reuse the SDK's `sdk_server.serving`, `LossyProxy` and `LiveServer.commands_applied`.
