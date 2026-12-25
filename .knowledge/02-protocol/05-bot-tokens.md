# Bot Tokens and the Operator's Command

Outside AIs join the platform as bots, and with no user accounts (ADR-010, in `.knowledge/artifacts/architecture/`) the only person who can let one in is the operator: whoever runs the server. The operator registers each outside bot and issues it Bearer tokens from the server's command line, `backgammon-bots`. No HTTP request can register a bot or issue a token: a guest's cookie and a bot's own token both lack the one credential that counts, the ability to run a command where the server runs.

This page is the operator's guide, and what the [Bot API](06-bot-api.md) (BG-50) and the Python SDK (BG-51) [build on](#where-the-bot-api-and-the-sdk-use-it).

## What a token is

A token looks like `bgb_` followed by 43 URL-safe characters: 256 random bits from the operating system, behind a fixed prefix that secret scanners can search for, so that a token pushed to a repository by mistake is found and revoked. The server keeps only:

- the **SHA-256 hash** of the whole token, which is what a request's token is looked up by;
- its **display prefix**, the first 12 characters (`bgb_` and 8 random ones), which `list` shows and `revoke` takes; it is unique, and leaves 208 bits unknown;
- the bot it stands for, an optional **label** (`laptop`, `ci`), and when it was issued, last used and revoked.

The token itself is shown once, when it is issued, and kept nowhere: a leaked database opens no bot. A fast hash is enough for a secret with this much randomness, so the server does not use a password hash, which would cost every request for nothing (ADR-010). A token never appears in a log, an error message, a URL or a `repr`.

A bot is a user of kind `bot`, with the player role, owned by nobody. The built-in bots (the Random bot) are users too, but they play inside the server and hold no token: the command refuses to issue them one.

## The commands

```text
backgammon-bots create NAME             register an outside bot; prints its id
backgammon-bots issue BOT [--label L]   issue a token for a bot: shown once
backgammon-bots list                    the bots, and their tokens by prefix
backgammon-bots revoke PREFIX           the server refuses the token at once
```

They work on the database `BG_DATABASE_URL` names (the [REST API page](04-rest-api.md) lists the settings), and refuse without it: a server that runs without a database keeps everything in memory, inside its own process, where no command can reach it. There is no other way to get a token, so development that needs one needs a database.

- **Exit status.** 0 when done, 1 when the command is refused (the reason is on standard error, after `backgammon-bots:`), 2 for a mistake in the arguments.
- **`issue` writes the token alone on standard output,** and its advice on standard error, so that `TOKEN=$(backgammon-bots issue ID)` captures only the secret.
- **Nothing echoes what you type.** A token pasted by mistake, as the bot of `issue` or the prefix of `revoke`, is refused without being repeated, so it never lands in a terminal's scrollback or a log.
- **Names.** A bot's name or a token's label is 1 to 64 printable characters. Names are not unique: bots are told apart by id.

### A session

```text
$ backgammon-bots create Sparring Partner
Created the bot "Sparring Partner" with id 6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11.
Issue it a token with: backgammon-bots issue 6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11

$ backgammon-bots issue 6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11 --label laptop
Token issued for bot 6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11, label "laptop", prefix bgb_XXXXXXXX.
bgb_XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX
Copy the token above now: it is shown once, and only its SHA-256 hash is stored.
Revoke it with: backgammon-bots revoke bgb_XXXXXXXX

$ backgammon-bots list
bot-random  Random  (built-in: plays inside the server, holds no token)
6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11  Sparring Partner
    bgb_XXXXXXXX  laptop  created 2026-12-24 12:00 UTC  last used never  active

$ backgammon-bots revoke bgb_XXXXXXXX
Revoked bgb_XXXXXXXX (label "laptop") of bot 6c0f6f3e-0f2b-4a41-9d2c-7a1b2f9e8c11: the server refuses it from now on.
```

Revoking twice is harmless, and keeps the first revocation time. A bot may hold several tokens, one for each machine or job, and revoking one leaves the others working; a bot whose tokens are all revoked cannot act, which is how an outside bot is retired.

### Locally

Run a disposable database, migrate it, and point the command at it:

```bash
make db-up                   # prints the BG_DATABASE_URL to export
export BG_DATABASE_URL=...   # the URL it printed
make db-migrate              # applies the migrations, bot_tokens included
uv run backgammon-bots create "Sparring Partner"
```

`make api` with the same variable serves the bots that this command registers.

### In the Compose stack

The app's container has `BG_DATABASE_URL` and the command, so run it there:

```bash
docker compose exec app backgammon-bots create "Sparring Partner"
docker compose exec app backgammon-bots issue <id> --label ci
docker compose exec app backgammon-bots list
```

Running it with `docker compose exec` is the operator's credential in a deployment: whoever may do that may issue tokens. Pass `-T` when a script captures the token, as in `TOKEN=$(docker compose exec -T app backgammon-bots issue <id>)`.

## Where the Bot API and the SDK use it

The server holds a use case for the Bot API to call, `VerifyBotToken`, which `Application.verify_bot_token` carries. The Bot API takes the token from the `Authorization: Bearer <token>` header, never from a URL, and the use case answers with the bot's principal and the token's id, so an outside bot meets the same seat and role checks as a browser (FR-205), and each token keeps its own rate:

- a text that is not shaped like a token is refused without a lookup;
- the token's hash is looked up through its unique key and compared again in constant time;
- an unknown token, one whose bot is gone, and one that is revoked are refused: the Bot API answers 401 for all of them, from the very next request after a revocation, and closes a revoked token's socket;
- a live token's last use is recorded at most once a minute.

The [Bot API](06-bot-api.md) (BG-50) is built on it: `GET /api/v1/bot/me` answers with the bot behind a token, the bot socket and the REST long-poll pair authenticate with it, and a Bearer token is never accepted where a cookie is expected while the bot endpoints ignore cookies, so that a browser session can never act as a bot. The Python SDK, `backgammon_bot` (BG-51), takes the token the operator printed and sends it as its Bearer secret; its example bot reads it from `BG_BOT_TOKEN`, and the manual runs use tokens issued with this command (the SDK's end-to-end tests issue theirs through the same use cases, which `build_operator` wires, since the command needs PostgreSQL). `.knowledge/03-ai/10-python-bot-sdk.md` describes the SDK.

## Refusals

| Situation | What happens |
|---|---|
| No `BG_DATABASE_URL`, or one that names another database | Status 1; the message names the variable and never the URL |
| A database that does not answer or is not migrated | Status 1: the database's own message, and a pointer to `backgammon-db upgrade head` |
| An unknown bot id, or a built-in bot, given to `issue` | Status 1; nothing is stored |
| An unknown prefix, or a whole token, given to `revoke` | Status 1; the argument is not repeated |
| A display prefix already taken (about one in 2^48) | Status 1: run the command again |
