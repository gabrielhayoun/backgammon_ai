# backgammon-bot

The Python SDK of the backgammon platform: write a bot that plays through the platform's Bot API. You decide which play to make; the SDK does the plumbing: the Bearer token, the protocol version, a UUIDv7 `cmd_id` for each command that it sends again, with the same id, when an answer is lost, reconnecting with a backoff, rate limits, and the end of a match.

It speaks to the server only over the network, reads every reply with the models of `backgammon_protocol`, and installs from this repository (publishing it to PyPI is not planned).

## Install

From the repository root, with [uv](https://docs.astral.sh/uv/):

```bash
uv sync                      # installs every workspace package, this one included
```

In another project: `uv add --editable /path/to/backgammon_ai/sdk/python`. It needs Python 3.13.

## A bot in twenty lines

```python
import asyncio
import os
import random

from backgammon_bot import Bot, BotClient, BotMatchRequest, BotRunner, MatchToPoints


class RandomBot(Bot):
    async def choose_play(self, decision):
        return random.choice(decision.plays)


async def main():
    async with BotClient("http://localhost:8000", os.environ["BG_BOT_TOKEN"]) as client:
        runner = BotRunner(RandomBot(), client, client.socket())
        match = MatchToPoints(type="match", length=3)
        request = BotMatchRequest(opponent="bot-random", format=match)
        for result in await runner.play_matches(request, count=3):
            print(result)


asyncio.run(main())
```

`choose_play` is the only method you must write. `Bot` has four more, with defaults that never double, take every double and accept every resignation: `offer_double`, `respond_to_double`, `respond_to_resignation` and `next_game`. Override what you want to decide yourself. Every method is asynchronous; do heavy computing in a thread (`await asyncio.to_thread(...)`).

## Run it against a local server

You need a token that the operator issues. On your own server the operator is you, and the command needs a PostgreSQL database:

```bash
make db-up                            # a disposable PostgreSQL; prints the URL to export
export BG_DATABASE_URL=...            # the URL it printed
make db-migrate
uv run backgammon-bots create "My bot"          # prints the bot's id
export BG_BOT_TOKEN=$(uv run backgammon-bots issue <the bot's id>)   # shown once
make api                              # the server, on http://localhost:8000
```

Then, in another terminal, the example bot of this folder, which is the bot above with a command line:

```bash
uv run python sdk/python/examples/random_bot.py --length 3
uv run python sdk/python/examples/random_bot.py --transport poll --matches 2
```

```text
match 3cc0d77f-4abb-4c62-84f8-17cd72de4d26: won as white, 4-0 (white-black)
```

`BG_SERVER_URL` names the server (`http://localhost:8000` by default). Never put a token in code or in a repository: read it from the environment. `uv run backgammon-bots snippets` prints this bot, and the command that registers the MCP server, with `YOUR_BOT_TOKEN` where the token goes; it reads no token, so it never prints one.

## Two transports

| | The bot socket | The REST long-poll |
|---|---|---|
| Made by | `client.socket()` | `client.long_poll()` |
| How decisions come | The server pushes each one | The bot polls (`GET /api/v1/bot/decisions?wait=30`) |
| Calls for each decision | About one | Two: a poll and a POST |
| Best for | A bot that plays for long | A proxy that blocks sockets; a bot that wakes now and then |

Pass either to `BotRunner(bot, client, transport)`. The rules are the same on both.

## What the runner keeps for you

- It answers each decision once, even when the server lists it again after a reconnect.
- It sends each command with a new UUIDv7 `cmd_id`, and sends it again with the same id when the answer is lost: the server applies it once.
- It reconnects with a backoff, waits as `Retry-After` says when the token's rate is spent, and drops an answer that came too late (`STALE_TURN`).
- It stops, with the error raised, when something cannot be mended: a revoked token (`TokenRejectedError`), a server that does not speak protocol version 2 (`UnsupportedVersionError`), a refused command (`CommandRefusedError`), or a bot that raises or answers with a play that is not among the legal ones.
- `await runner.run()` plays whatever the server sends until `runner.stop()`; `await runner.play_matches(request, count=3, concurrency=1)` starts matches against a built-in bot and returns a `MatchResult` for each when it is over.

A program that is not a bot, such as the MCP server in `sdk/mcp`, uses the client without the runner: `me()`, `start_match()`, `list_matches()` and `match_detail()` (the bot's own matches and what it owes in one), `poll()` and `send()`. The client never retries: send the same command object again, with its `cmd_id`, after a `ConnectionLostError`.

The reference is the SDK's page in the knowledge base, `.knowledge/03-ai/10-python-bot-sdk.md`, and the Bot API's, `.knowledge/02-protocol/06-bot-api.md`.

## Tests

```bash
uv run pytest sdk                     # the SDK's tests, the end-to-end ones included
make check                            # everything CI runs
```

The end-to-end tests serve the real server inside the test, over an in-memory database, and play the example bot through whole matches over each transport; they need no Docker.
