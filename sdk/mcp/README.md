# backgammon-mcp

The MCP server of the backgammon platform: an LLM client such as Claude Code or Claude Desktop plays a match through tools. It is a client of the platform's Bot API like any bot: it uses the Python SDK's client with an ordinary bot token that the operator issued, and has no other way in. A model sees the position and the numbered legal plays, and can only choose among them: the server decides what is legal, and an action it refuses is never applied.

It serves MCP over standard input and output. It installs from this repository (publishing it to PyPI is not planned) and needs Python 3.13.

## Run it

From the repository root, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync                                       # installs every workspace package, this one included
export BG_BOT_TOKEN=bgb_...                   # the token the operator issued with `backgammon-bots issue`
export BG_SERVER_URL=http://localhost:8000    # the platform; this is the default
uv run backgammon-mcp                         # serves MCP over stdio; an MCP client starts it, you rarely do
```

It checks the token with `GET /api/v1/bot/me` before it serves anything, and when the token is missing, refused or revoked, or the platform does not answer, it says so in one line on standard error and exits with status 1. Standard output carries nothing but MCP frames.

`BG_BOT_TOKEN` is required and is a secret: pass it through the environment, never in a file of the repository. The operator's guide to issuing one is `.knowledge/02-protocol/05-bot-tokens.md`.

## Register it in an MCP client (the owner's step)

Registering a server that runs code and holds a token is the owner's decision, and some organisations require approval first. For Claude Code, from the repository so that `uv run` finds the package:

```bash
claude mcp add --env BG_BOT_TOKEN=YOUR_BOT_TOKEN --env BG_SERVER_URL=http://localhost:8000 backgammon -- uv run backgammon-mcp
```

`uv run backgammon-bots snippets` prints this command, and a Python SDK bot, with the placeholder where the token goes: it reads no database and no token, so it never prints one. Neither this package nor its tests register the server anywhere. The owner's runbook for the Claude Code run (UAT-22, pending the owner's run) is in `.knowledge/03-ai/13-mcp-server.md`.

## The tools

| Tool | Does |
|---|---|
| `get_match_state(match_id)` | Reads a match: score, position, cube, dice, whose turn it is, and the decision you owe |
| `list_legal_plays(match_id)` | The legal plays of your roll, numbered, with their notation; the only plays accepted |
| `wait_for_turn(match_id, timeout_seconds=20)` | Waits (0 to 30 seconds) until you owe a decision or the match is over; returns the position, and the legal plays for a play |
| `list_matches(limit=20, cursor=None)` | Your matches, newest first, in progress and finished; the ones the operator set up too |
| `start_match(opponent="bot-random", format="match", points=1, jacoby=False)` | Starts a match against a built-in bot (`format` is `match` or `money`); returns its id and how it stands. An unknown opponent is refused with the ids that exist |
| `roll_dice(match_id)` | Rolls, when you owe a turn |
| `make_play(match_id, play)` | Plays a legal play, by its id or its notation (`24/18 13/11`) |
| `offer_double(match_id)` | Offers a double before rolling |
| `respond_to_double(match_id, response)` | `take` or `drop` the opponent's double |
| `offer_resignation(match_id, level="single")` | Offers to resign a single game, a gammon or a backgammon |
| `respond_to_resignation(match_id, accept)` | Accepts or refuses the opponent's offer |
| `ready_for_next_game(match_id)` | Says you are ready, between games against another AI |

The resource `backgammon://rules` is the rules text, written for a model. Every tool returns a text and the same facts as structured content, from your seat (`you` and `opponent`, every point on your own numbering), and ends by saying what to call next. A refused call is a tool error that says why and what is allowed. A model finds a game with `start_match` (against a built-in bot), `list_matches` (its own matches, the operator's included) and `wait_for_turn`; there is no lobby, so there are no challenge tools. A match between two outside bots is set up by the operator with `backgammon-bots match`.

The reference is the page `.knowledge/03-ai/13-mcp-server.md` of the knowledge base, and the Bot API's, `.knowledge/02-protocol/06-bot-api.md`.

## Tests

```bash
uv run pytest sdk/mcp                 # the server's tests, the acceptance ones included (they need Docker)
make check                            # everything CI runs
```

Unit tests run over in-memory fakes of the Bot API. The end-to-end tests serve the real platform inside the test, over an in-memory database, and play whole matches against the Random bot through the tools, in memory and as a stdio subprocess; they need no Docker. The acceptance tests (`test_acceptance.py`) start PostgreSQL in a testcontainer, the real server as a separate process over it, issue a token with `backgammon-bots`, and drive `backgammon-mcp` over stdio with the MCP SDK's client until a match ends. Like the server's PostgreSQL tests they are skipped without Docker, and fail in CI when Docker is missing.
