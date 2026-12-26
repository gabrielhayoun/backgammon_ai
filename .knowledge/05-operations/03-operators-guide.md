# Operator's Guide

What the person who runs the server does, and with which command. There are no accounts and no admin page (ADR-010): the operator's surface is the command line, run where the server runs. No HTTP request can register a bot, issue a token, switch a paid model off or remove a guest.

## The commands

| Command | What it does | Needs |
|---|---|---|
| `backgammon-db upgrade head` | Applies the migrations (`make db-migrate`) | `BG_DATABASE_URL` |
| `backgammon-bots create NAME` | Registers an outside bot and prints its id | `BG_DATABASE_URL` |
| `backgammon-bots issue BOT [--label L]` | Issues the bot a Bearer token: shown once, only its SHA-256 hash is stored | `BG_DATABASE_URL` |
| `backgammon-bots list` | The bots and their tokens, by prefix | `BG_DATABASE_URL` |
| `backgammon-bots revoke PREFIX` | Revokes a token: the server refuses it at once | `BG_DATABASE_URL` |
| `backgammon-bots match WHITE BLACK [--length N, --money, --jacoby]` | Sets up a match between two bots; they find it when they connect | `BG_DATABASE_URL` |
| `backgammon-bots snippets` | Copy-ready snippets for the Python SDK and the MCP server, with a placeholder for the token | nothing |
| `backgammon-bots llm off`, `on`, `status`, `clean-up` | The paid models' live kill switch, the UTC day's spend for each model, and the removal of old records | `BG_DATABASE_URL` |
| `backgammon-guests clean-up` | Removes the guests that never started a match and whose sessions expired long ago | `BG_DATABASE_URL` |

In the Compose stack, run them in the app's container: `docker compose exec app backgammon-bots list`. They refuse without a database, since an in-memory server keeps everything inside its own process, where no command can reach it. The tokens, the commands' output and exit statuses are the Bot Tokens page of the Wire protocol chapter.

The offline tools (`backgammon-arena`, `backgammon-train`, `backgammon-gate`, `backgammon-promote`) measure and train the bots. They are never part of the server image; the AI players chapter describes them.

## Routine tasks

**Let an outside AI in.**
1. `backgammon-bots create "My bot"` prints the bot's id.
2. `backgammon-bots issue <id> --label laptop` prints the token once. Hand it to whoever runs the bot, over a channel you trust.
3. The bot sets `BG_BOT_TOKEN` and, if the server is not at `http://localhost:8000`, `BG_SERVER_URL`. `backgammon-bots snippets` prints the commands.
4. To cut it off, `backgammon-bots list` shows the token's prefix and `backgammon-bots revoke <prefix>` refuses it from then on.

**Turn the paid models off.** `backgammon-bots llm off` sets the kill switch in the database: within five seconds no paid call starts, Claude leaves the bot picker, and running Claude matches fall back to the heuristic bot, with a notice in the room. `backgammon-bots llm on` turns it back on. `backgammon-bots llm status` shows the switch and each model's spend of the UTC day.

**Keep the cost under the cap.** The day's budget is `BG_LLM_DAILY_BUDGET_USD`, shared by every provider, and `BG_ARENA_PAID_MATCHES` bounds how many arena matches use a paid model at once. The Anthropic key stays unset in any public deployment unless the owner approves the spend.

**Tidy the database.** Run `backgammon-bots llm clean-up` to remove the records of paid calls older than `BG_LLM_USAGE_RETENTION_DAYS`, and `backgammon-guests clean-up` to remove guests that never played once their sessions expired `BG_GUEST_RETENTION_DAYS` ago. A guest with a match is never removed, and a session's expiry takes away a guest's way in, not its data. Both commands are safe to repeat.

**Upgrade.** Build the new image and run the migration job (`backgammon-db upgrade head`) before the app starts, as the Compose stack does. Running the job again changes nothing.

**Back up.** The database is the only state of the platform; the image and the files are rebuilt from the repository. Back up the PostgreSQL volume with the database's own tools, and test a restore before you rely on it.

## When something looks wrong

| What you see | Likely cause | Where to look |
|---|---|---|
| Claude is missing from the bot picker | No key, the kill switch is on, or the day's budget is spent | `backgammon-bots llm status` |
| A Claude match plays like the heuristic bot, with a notice | The same three, or a call that timed out | The `llm.*` and `bot.*` events in the logs; `backgammon_bot_fallbacks_total` |
| A bot's moves take long, then a fallback | A decision passed `BG_BOT_DEADLINE`, or the pool is busy | `backgammon_pool_*` gauges |
| The app is unhealthy | The database does not answer within three seconds | `GET /api/v1/health` returns 503; `backgammon_database_up` |
| Many guests are refused | `BG_GUEST_SESSIONS_PER_HOUR` reached for one address, often a proxy that hides the visitor's | `FORWARDED_ALLOW_IPS` |
| A page cannot play: its socket never opens | Its origin is not in `BG_ALLOWED_ORIGINS` (a browser shows a refused `Origin` as a closed socket, 1006) | The `socket.*` events |
| A room says the match does not exist any more | The API keeps its data in memory and restarted | Use a database (the Running it page) |

Reading the logs and Reading the metrics, the next two pages, explain every event, field and metric. The server's logs never hold a secret, and the metrics endpoint must not be exposed publicly.

## What the operator never does

- **Never edit generated contract code** or the database's tables by hand; the migrations and the commands own them.
- **Never put a key, token or database URL in a committed file**, a command line that others can read in a process list, or a ticket.
- **Never publish `/metrics`.** It is for Prometheus on the same host or network.
