# Python Bot SDK

`backgammon_bot` (`sdk/python`, BG-51) lets a Python program play on the platform with a token that the operator issued. It is a client of the Bot API (`.knowledge/02-protocol/06-bot-api.md`) and keeps its rules for the bot, so that a bot only decides: the Bearer header, the protocol version, UUIDv7 command ids, resends after a lost answer, duplicates, rate limits, close codes and the end of a match are the SDK's. The SDK reaches the server only over the network (ADR-002), reads every reply with the models of `backgammon_protocol`, and is the base of the M4 MCP server.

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

To run it, get a token from the operator. On your own server: `backgammon-bots create NAME` and `backgammon-bots issue BOT` against a PostgreSQL database (`make db-up`; `.knowledge/02-protocol/05-bot-tokens.md` is the operator's guide), then `make api` with `BG_DATABASE_URL` set, and `BG_BOT_TOKEN=bgb_... python bot.py`. The repository's example, `sdk/python/examples/random_bot.py`, is this bot with a command line: `--transport socket|poll`, `--opponent`, `--length`, `--matches`; `BG_SERVER_URL` names the server (`http://localhost:8000` by default).

## What the SDK holds

| Module | Holds |
|---|---|
| `bot` | The `Bot` protocol |
| `client` | `BotClient`: the REST routes, and the two transports |
| `long_poll`, `socket_transport` | `LongPollTransport` and `SocketTransport` |
| `ports` | `Transport`, `BotApi`, `PollApi`: what the runner and the transports ask of each other |
| `runner` | `BotRunner`, `MatchResult`, `SeenTurns` |
| `errors` | One hierarchy under `BotSdkError` |
| `ids`, `backoff`, `bearer` | `uuid7`, `Backoff`, the `Authorization` header |

Import-linter keeps three rules: the SDK imports neither the server, the engine nor the AI package (the protocol imports the engine itself, so only the SDK's own imports count); the platform's packages never import it; and only `client` imports `httpx2` and only `socket_transport` imports `websockets`. The SDK's own modules form layers, with the runner on top.

## The `Bot` protocol

Every method is asynchronous, so that a bot may call a model or a database to choose, and one runner serves several matches from one event loop. A bot that computes for long should do it in a thread (`await asyncio.to_thread(...)`): the socket's keep-alive needs the loop to be free. The methods may run for different matches at the same time, so a bot keeps per-match state by `decision.match_id`.

| Method | Asked when | Answer | Default |
|---|---|---|---|
| `choose_play(decision)` | a `play` decision | one of `decision.plays` | none: it must be written |
| `offer_double(decision)` | a `turn` decision that lists `offer_double` among its `actions` | `True` to double, `False` to roll | never double |
| `respond_to_double(decision)` | a `double` decision | `"take"` or `"drop"` | take |
| `respond_to_resignation(decision)` | a `resignation` decision | `True` to accept | accept |
| `next_game(decision)` | a `next_game` decision, between two outside bots only | nothing; the runner then says `ready` | nothing |

A class subclasses `Bot` to inherit the defaults (Protocol subclassing, which mypy understands: a subclass that forgets `choose_play` cannot be made), or defines all five without subclassing. A bot answers with a `PlayView` of the decision, not a number: the runner checks that it is one of the legal plays, and a play that is not ends the run with `InvalidChoiceError` before anything is sent. The server decides what is legal and the SDK sends only what it was offered, so a bot cannot make an illegal move.

## The client

`BotClient(base_url, token, *, http=None)` holds the token and calls the REST routes. `base_url` is `http://` or `https://` (a path prefix is kept); the socket's address follows from it (`ws://` or `wss://`).

| Method | Route | Returns |
|---|---|---|
| `me()` | `GET /api/v1/bot/me` | the bot's `UserView`; checks the token |
| `start_match(request)` | `POST /api/v1/bot/matches` | the new `MatchSnapshot` |
| `match(match_id)` | `GET /api/v1/bot/matches/{id}` | the match as it stands; its phase says when it is over |
| `list_matches(limit=20, cursor=None)` | `GET /api/v1/bot/matches` | a page of the bot's own matches, newest first, with `next_cursor` (BG-60) |
| `match_detail(match_id)` | `GET /api/v1/bot/matches/{id}/detail` | the match's line, its view and the decision the bot owes, with the numbered plays; its `status` and `result` say when it is over (BG-60) |
| `poll(wait=30)` | `GET /api/v1/bot/decisions?wait=N` | the decisions the bot owes |
| `send(match_id, command)` | `POST /api/v1/bot/matches/{id}/commands` | the `BotAckMessage` |
| `long_poll(wait=30)`, `socket()` | | a transport |

It sends the token in the `Authorization` header of each request, and nothing else (no query string, no cookie), and reads each reply with the protocol's strict models. The errors it raises:

| Server's reply | Error |
|---|---|
| 401 | `TokenRejectedError`: ask the operator for another token |
| 429 | `TooManyCallsError`, with the `Retry-After` the server sent |
| 5xx, no answer, a timeout | `ConnectionLostError`: the call may or may not have arrived; send it again |
| 409, 422, 403, 404 | `CommandRefusedError`, with the server's `code` (`STALE_TURN`, `WRONG_PHASE`, ...) and its `message`, the server's words without the code |
| a body the models refuse | `ProtocolViolationError`: the SDK may be older than the server |

An `httpx2` client may be passed in (the caller then closes it); otherwise the client makes its own and closes it with `aclose()` or `async with`.

## The two transports

Both implement `Transport`: `connect`, `receive` (the next decisions), `send` (a command; the answer is its `ack`), `close`, and `pushes_decisions`. They raise only the SDK's errors.

- **The bot socket** (`client.socket()`, `SocketTransport`): `connect` opens `/ws/bot` with the Bearer header and sends `hello` with the pinned protocol version (`PROTOCOL_VERSION`, 2: a test fails when the protocol's version moves). One task reads the socket and sorts what it reads: a decision to the queue that `receive` reads; an `ack` or an `error` that names a `cmd_id` to the `send` waiting for it, so that an ack and the decision it leads to are handled in either order; an `error` with no `cmd_id` (a refused `hello`) to `receive`. A command with no answer within 30 seconds is a lost connection, since a resend of the same id is safe. The close code becomes the error every wait gets:

| Close code | Error | The runner |
|---|---|---|
| 4401 | `TokenRejectedError` | stops |
| 4426 | `UnsupportedVersionError` | stops |
| 4429 | `TooManyCallsError` (no time given) | reconnects after the backoff |
| 1009 | `ProtocolViolationError` | stops |
| 1011, 1012, 1013, a drop (1006), any other | `ConnectionLostError` | reconnects after the backoff |

- **The long-poll** (`client.long_poll()`, `LongPollTransport`): a poll to receive and a POST to send; there is no connection to open. The server lists every pending decision on each poll, so this transport does not push, and the runner waits for its answers before it polls again: REST then costs two calls a decision.

## The runner

`BotRunner(bot, api, transport, *, backoff, idle_check, grace, ...)` joins a bot to a transport. Its public methods:

- `await run()`: play every decision the server sends, until `stop()`; for matches that the operator or another client set up;
- `await play_matches(request, *, count=1, concurrency=1)`: start `count` matches against a built-in bot (`request` names the opponent, such as `bot-random`, and the format), at most `concurrency` at a time, play everything the server sends meanwhile, and return a `MatchResult` for each match once it is over, in the order they ended (`match_id`, `side`, `winner`, the final points and `won`);
- `stop()`: no new answer starts, the answers in flight get `grace` seconds (5 by default), the transport closes and the running call returns. Cancelling the running task (Ctrl-C) closes everything at once.

Both first call `api.me()`, so that a bad token fails before anything starts. The rules the runner keeps:

- **Each decision once.** The runner remembers the highest turn id it has seen for each match (`SeenTurns`; turn ids only grow), and ignores a decision that is not above it: a `hello` after a reconnect and a poll both list again what is pending.
- **One command, one id.** A command gets a new UUIDv7 `cmd_id` when the bot has answered, and every resend carries the same one. A resend that follows a lost connection goes out as soon as the transport has reconnected, ahead of any decision the new connection brings; otherwise after the backoff. The server applies the command once and answers a repeat with an `ack` marked `duplicate`, which is success.
- **Wait as told.** A refused call waits the `Retry-After` (or `retry_after`) the server gave and is repeated; a lost connection waits `Backoff` (0.5 s doubling to 30 s, with a quarter of jitter, starting over after a message arrives).
- **A stale answer is dropped.** `STALE_TURN` means the decision passed: the next one arrives by itself.
- **Bugs are loud.** Any other refusal (`WRONG_PHASE`, `UNKNOWN_PLAY`, `FORBIDDEN`...), a bot that raises, a bot that answers with no valid choice, and every error that the tables above say stops the runner, end the run: the running call raises it, after everything is cleaned up.
- **The end of a match.** No decision comes for a finished match, so the runner reads a match it started (`GET /api/v1/bot/matches/{id}`) when nothing has happened for it for `idle_check` seconds (1 by default), and reports it when its phase is `match_over`. That is one call a match, and one more for each time the opponent takes longer than `idle_check`.

## Limits it meets

The Bot API allows 1,200 calls a minute for each token, one waiting poll for each token and 10 matches in progress for each bot. Over REST a bot spends a poll and a POST on each decision, and on the socket a command and, now and then, a read of a match; a bot that plays as fast as the server answers stays inside the minute's budget for one match at a time, and waits as the server says when it does not. Run `play_matches` with a `concurrency` of at most 10.

## Secrets

The token is held in a private slot of the client and the socket transport, sent only in the `Authorization` header, and never put in a URL, an error message, a log line or a `repr`; a token no header can carry (empty, a space, a line break) is refused when the client is made, without being repeated. The runner logs matches, turns and the reasons of failures. Run with `logging.basicConfig(level=logging.INFO)` to see them (the HTTP client logs its requests too, with no header).

## Tests

The SDK has 100% line and branch coverage, enforced by `make test-backend`.

- The runner is tested over in-memory fakes of `Transport` and `BotApi`: each kind of decision and the command it makes, the dedupe, a resend with the same id, limits, stale turns, every fatal error, reconnecting and its waits, the poll's drain, stopping and its grace, cancelling, and `play_matches` with its idle check. A Hypothesis test drives a fake server that breaks as a list of faults says (a command lost before the server, an applied command whose answer is lost, a refused call, a dropped link) and checks that the match always ends, that each command is applied once, that two commands never answer one decision, and that a resend carries the same id.
- The client runs against an `httpx2` mock transport that stands for the REST routes; the socket transport runs against a real WebSocket server that a test scripts, so that frames, close codes and handshakes are real.
- The end-to-end tests (`sdk/python/tests/test_real_server.py`) run the composition root's app, with the Random bot in its process pool over an in-memory database, under uvicorn on a local port inside the test, and play the example bot through whole matches over each transport, two matches at once over one socket, a command line run, a revoked token before and during a match, and, behind a proxy that cuts the connection after the server has applied a command and before the bot hears, the resume: the resend is acknowledged as a duplicate and the command is in the match's log once. The token comes from the operator's use cases (`build_operator`), as `backgammon-bots issue` calls them; the command itself needs PostgreSQL, so the tests that need Docker (BG-35's) stay with the server's suite.

## What the MCP server builds on

`backgammon_mcp` (BG-61, the page `13-mcp-server.md` of this chapter) reuses `BotClient`: `me()` at start, `match_detail()` to read a position and what the bot owes, `list_matches()` to find a match, `send()` with a UUIDv7 from `uuid7()` and the decision's `turn_id`, `poll()` for `wait_for_turn`; its errors are the SDK's, so a refusal, a limit and a lost connection map to tool errors the same way. It does not need the runner, since a model decides inside a tool call; it needs the rules above (the same id on a resend, no retry loop on a limit) and the secrets test. Its package asks the client through a port of its own, which the client satisfies as it stands.
