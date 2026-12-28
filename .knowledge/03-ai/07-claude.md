# Claude Opponent

The Claude opponent is an `Agent` that asks Claude, through the Anthropic Messages API, which play to make, and adds a one-line comment to each of its moves (FR-306). It lives in `backgammon_ai.llm`, behind the optional `llm` extra of `backgammon-ai`, plays in the [arena](04-arena.md), and since BG-65 sits in the server as three catalogue bots, one per Claude model, that guests play in the browser (see [In the product](#in-the-product)). Since BG-82 the agent is shared with a ChatGPT player (`LlmAgent`, with `ClaudeAgent` and `OpenAIAgent` as its two providers), and the arena has a bot for each model, records every game and guards what a run spends: see [LLM Players](16-llm-players.md). Every decision it makes is legal: whenever Claude cannot answer with a legal play, the [heuristic bot](05-heuristic.md) plays instead. The decisions behind it are recorded in ADR-014, in `.knowledge/artifacts/architecture/`.

## Playing it

The arena registers `claude` when the extra is installed, which the development environment always is. It needs an API key, and every call costs money, so it runs only when the owner sets one:

```bash
BG_ANTHROPIC_API_KEY=... uv run backgammon-arena claude heuristic --games 2 --seed 1
BG_ANTHROPIC_API_KEY=... BG_CLAUDE_DIFFICULTY=hard uv run backgammon-arena human claude
```

Without a key, or with the kill switch on, the arena refuses it, with exit status 2 and the variable to set: a measurement must measure Claude, never the heuristic bot under its name. The tests run the same command with a fake client (see [How it is tested](#how-it-is-tested)). A two-game run makes about 30 to 45 calls, one for each of Claude's plays with a real choice (31 to 44 with the tests' fake client, over seeds 1 to 5); the Anthropic Console shows what they cost. Fallbacks are logged as warnings on standard error. The agent also logs each call's tokens at the `INFO` level, which the command does not show; to see them, and that the second call onwards reads the system prompt from the cache:

```bash
BG_ANTHROPIC_API_KEY=... uv run python -c "import logging, sys; logging.basicConfig(level=logging.INFO); from backgammon_ai.arena.cli import main; sys.exit(main(sys.argv[1:]))" claude heuristic --games 2 --seed 1
```

| Variable | Default | What it sets |
|---|---|---|
| `BG_ANTHROPIC_API_KEY` | unset: the bot is unavailable | the API key, read only by the code that builds the client |
| `BG_CLAUDE_MODEL` | `claude-opus-5-5` | the model; it must support effort and structured outputs, as current models do |
| `BG_CLAUDE_DIFFICULTY` | `medium` | the effort of every call: `easy` is `low`, `medium` is `medium`, `hard` is `high` |
| `BG_CLAUDE_KILL_SWITCH` | `false` | `true` turns the bot off, even with a key |

## A decision

`ClaudeAgent.decide(request)` takes one of four paths:

1. **A forced decision** (a single legal play, or a roll when the cube may not be turned) is returned at once. No call.
2. **A cube or resignation decision** is the fallback's: the heuristic bot's baseline cube rule before rolling and when doubled, and the rule every policy bot shares for resignation offers (see the [agent contracts](01-agent-contracts.md)). No call: Claude is asked only for plays, never doubles and never resigns.
3. **An unavailable agent** (no key, or the kill switch on) plays the fallback's move and logs a warning. No call. The product is meant to hide it before that happens.
4. **A play with a real choice** makes exactly one call. Claude's play stands when the answer is complete, valid and names one of the plays; otherwise the fallback plays.

```mermaid
sequenceDiagram
    participant S as Seat
    participant A as ClaudeAgent
    participant C as AnthropicClaudeClient
    participant M as Messages API
    participant H as Heuristic bot

    S->>A: decide(request)
    alt forced, cube, resignation or unavailable
        A-->>S: forced decision, or the heuristic bot's
    else a play with a real choice
        A->>C: ask(request)
        C->>M: one call: cached instructions, the decision, effort, schema
        M-->>C: answer (after one retry at most)
        C-->>A: stop reason, text, model, tokens
        A-->>S: Claude's play, or the heuristic bot's
    end
```

## The prompt

Each call sends two things:

- **The system prompt**, `SYSTEM_PROMPT`: the same 3,441 characters (about 860 tokens) on every call. It explains how a position and its plays are written, what to weigh, and what to answer. It is sent with a cache breakpoint, so every call after the first, within five minutes, reads it from the cache. It is frozen text: nothing is ever interpolated into it.
- **The decision**, `decision_message(request)`: game state only, in the numbering of the side to play, its opponent's checkers included. White's opening 6-1 in an arena game reads:

```text
Game: money game, without the Jacoby rule.
Cube: 1, in the middle. It cannot be turned in this game.
Your checkers: 24:2 13:5 8:3 6:5. Bar: 0. Borne off: 0. Pip count: 167.
Your opponent's checkers: 19:5 17:3 12:5 1:2. Bar: 0. Borne off: 0. Pip count: 167.
Dice: 6-1.
Legal plays:
0: 24/18 24/23
1: 24/18 8/7
2: 24/18 6/5
3: 24/23 13/7
4: 24/23 8/2
5: 13/7 8/7
6: 13/7 7/6
7: 13/7 6/5
8: 8/2 8/7
9: 8/2 6/5
```

In a match the game line gives the score and what each side needs, and says when a game is the Crawford game; the cube line says who owns the cube. The plays are numbered from 0 in the order of the request's plays, so a number is a play id (ADR-003), and they are written with `play_notation`.

Claude answers with a structured output, the JSON object of `reply_schema()`: `play_id`, the number of its play, and `comment`, one line for its opponent. The prompt asks for a comment of at most twenty words that says what the play does, and never for how Claude chose it: its thinking stays in thinking blocks, which the agent does not read.

## The call

`AnthropicClaudeClient`, the only module that speaks the SDK, makes one `client.beta.messages.create` call per decision:

| Part | Value |
|---|---|
| `system` | the system prompt, one text block with `cache_control: {"type": "ephemeral"}` |
| `messages` | one user message: the decision |
| `thinking` | `{"type": "adaptive"}` |
| `output_config` | the effort, and `{"type": "json_schema", "schema": ...}` |
| `fallbacks` | `"default"`, with the `server-side-fallback-2026-07-01` beta: a request a safety classifier declines runs again, in the same call, on the model Anthropic recommends for that category |
| `max_tokens` | 8,000, thinking included |
| Timeout and retry | 60 s per attempt and one retry, the SDK's own |

No tool and no forced `tool_choice`: Claude Opus 5.5 rejects a forced one, and structured outputs return the JSON directly. The answer is read by block type: the text after any fallback switch, the model that answered, and the tokens of every attempt.

## When the heuristic bot plays

| What happens | Reason recorded |
|---|---|
| The call is declined, after the server-side fallback too | `refusal` |
| The answer stops at the output cap | `max_tokens` |
| The answer stops for another reason, or is not the JSON object | `invalid_reply` |
| `play_id` names none of the plays, or is negative | `out_of_range` |
| The call times out, after its retry | `timeout` |
| The call fails in any other way: an error status, no connection | `api_error` |

Each case logs a warning with its reason and a short detail (the status and request id, the refusal's category, what was wrong with the answer), never the prompt, the answer or the key. The heuristic bot decides in a fraction of a millisecond, so the match goes on at once. In the worst case, a call that times out twice, the fallback plays after about two minutes.

## Availability and cost

Everyone is a guest: there are no accounts, so there is no per-user quota. The cost controls are:

- **In the agent (BG-34):** the agent is unavailable without a key or with its own kill switch on (`ClaudeAgent.availability`, read at every decision); each call's output is capped at 8,000 tokens; forced moves, cube decisions and resignation answers cost nothing; and every call is recorded with its tokens.
- **In the product (BG-65):** the server hides Claude while it cannot play; the operator's live kill switch and a daily budget in US dollars, shared by every paid model, guard every call; each call's usage and cost is stored; and a guest has one Claude match in progress at most. There is no per-session daily limit: a guest makes a new session for free (BG-52), so it would bound nothing the budget does not.

## Accounting

Every call passes an `LlmCall` (BG-34 named it `ClaudeCall`) to the agent's `on_call` callback, whatever its outcome:

| Field | What it holds |
|---|---|
| `model` | the model that answered (a fallback model when the server-side fallback served), or the one asked when nothing came back |
| `effort` | the effort of the call |
| `usage` | the input, output, cache-write and cache-read tokens of every attempt; `None` when nothing came back |
| `play_id`, `comment` | Claude's play and comment, when they stand |
| `fallback` | the reason the heuristic bot played, otherwise |
| `latency` | the seconds the client took, retries included (BG-82) |
| `cost_usd` | what the tokens cost, from the [price table](16-llm-players.md#what-a-run-may-spend); `None` when nothing came back or no price is set (BG-82) |
| `asked` | the model asked, when another one answered (BG-82) |

M5's commentary panel reads the comments from it, and its budget the tokens and the cost. The agent also takes a `before_call` gate, which runs before every call and stops it by raising: the arena's spend guard.

## Building it

The agent never reads the environment. `claude_agent_from_environ(os.environ)` does: it builds the SDK client from `BG_ANTHROPIC_API_KEY` (no key, no client), reads the settings, and gives the agent the heuristic bot as its fallback. The arena's LLM bots (`backgammon_ai.arena.llm_bots`) call it when they build `claude` and the bot of each Claude model. The server's composition root (`backgammon_server.main`) builds the client with `client_from_environ` and seats the agent itself (see [In the product](#in-the-product)). Import contracts keep the SDK in `backgammon_ai.llm.anthropic_client` (and OpenAI's in `openai_client`) and the package behind the arena's LLM bots and the server's composition root, and the package root never imports it, so the AI package, the arena and the server run without the extra. The Anthropic adapter sends no `fallbacks` for a Haiku model, since Anthropic documents no server-side fallback for it.

## In the product

BG-65 seats Claude on the server. The spec is `.knowledge/artifacts/tickets/BG-65/spec.md`.

### Three bots, one per model

The catalogue (`GET /api/v1/bots`) lists, after the ladder, **Claude Haiku 5.5** (`bot-claude-haiku-5-5`), **Claude Sonnet 5.5** (`bot-claude-sonnet-5-5`) and **Claude Opus 5.5** (`bot-claude-opus-5-5`), presumed weakest first: Claude is not on the measured ladder and has no rating. Each offers three difficulties, `easy`, `medium` and `hard`, which set the effort of its calls (`low`, `medium`, `high`); `BG_CLAUDE_DIFFICULTY` is the default. A guest picks one with `POST /api/v1/matches` and its `difficulty` (see the REST page, `.knowledge/02-protocol/04-rest-api.md`), and the match keeps it with its seats, across restarts. Because each seat is built per match and model, two Claude bots can later play each other (BG-67). `BG_CLAUDE_MODEL` only sets the arena's `claude` bot. In the browser, the bot picker of the play page (BG-68) builds its list from this catalogue, so Claude's models appear, each with a Difficulty choice preselected to its default, only while the server lists them; the page names no model itself, and a refusal with `BOT_UNAVAILABLE` makes it ask for the list again.

ChatGPT is seated the same way, beside these (BG-84): see [LLM Players](16-llm-players.md). The guards below are shared by both providers.

The three bots are listed only while the server can call Claude: the `llm` extra is installed, `BG_ANTHROPIC_API_KEY` is set, the operator's kill switch is off, and the day's budget allows the dearest model's call. They appear and disappear together. A Claude bot that is configured but switched off or out of budget is refused with 409 `BOT_UNAVAILABLE`; without the extra or the key it does not exist, and is refused as unknown (422 `NOT_FOUND`). Its users are seeded all the same, so a stored Claude match never waits on a bot that cannot play: a stand-in seat lets the heuristic bot finish it.

### The guards

| Guard | How it works |
|---|---|
| Kill switch | `backgammon-bots llm off` turns every paid model off, `llm on` turns them on again (see the bot tokens page, `.knowledge/02-protocol/05-bot-tokens.md`). The server reads the switch from the database's `operator_settings` within five seconds; `BG_CLAUDE_KILL_SWITCH` is its value until the operator sets it. With the in-memory store the operator's command cannot reach the server, so the environment is the only source. |
| Daily budget | `BG_LLM_DAILY_BUDGET_USD`, 100 by default (the owner's €100 a day: $100 stays within it), is a cap in US dollars on what the paid calls of a UTC day cost, shared by every provider. A call starts only if the day's spend, the bounds of the calls in flight and its own bound stay within the cap, so the cap is never passed. A call's bound is two attempts, each reading 10,000 input tokens at the cache-write price and writing the 8,000-token output cap: $0.42 for Opus, $0.21 for Sonnet, about $0.01 for Haiku. `0` turns the paid models off. |
| Deadline | `BG_LLM_DEADLINE`, 45 seconds by default: past it the call is dropped and the heuristic bot plays. Measured: one decision per model at `medium` took 1.9 to 2.9 s (the smoke run below), so the deadline leaves room for `hard` and long positions while cutting a stuck call well before the SDK's two-minute worst case. |
| One match at a time | a guest, or an outside bot, has at most one Claude match in progress (unfinished and written within the hour), across the three models: 409 `LIMIT_REACHED`. Exhibitions have their own limit, below. |

When the switch or the budget stops a running match's Claude, its next play is the heuristic bot's, and the seat emits one notice (`FallbackNotice`), which the server logs and says in the match (see [What Claude says](#what-claude-says)); it plays Claude again once the guard lets it. A single call that fails stays quiet, as before.

### What Claude says

BG-66 carries what Claude says from the agent to the screen. The agent's comment on a play is the `comment` of its decision (`Decision.comment`, a `Comment` of kind `comment`), the match session sends it with the bot's command, and `HandleTurnCommand` stores it, cleaned, beside the play's event in the `match_commentary` table, in the unit of work that appends the event. From there it travels with the event: on the match socket (to the players, and to the watchers of an exhibition), in the replay's frames, in the events a reconnect replays and in the tail of a snapshot (see the commentary section of the message reference, `.knowledge/02-protocol/03-message-reference.md`). It is plain text of at most 200 characters, never markup and never an engine event: a match replays the same without it.

The seat's notice is said the same way. The first time a Claude seat falls back for the switch or the budget, the heuristic bot's play comes with a `notice` line, stored beside that play, and the seat says it again only after Claude has played in between:

| Reason | Line |
|---|---|
| Kill switch | `Claude Opus 5.5 is switched off by the operator: the heuristic bot plays for now.` |
| Budget spent | `Claude Opus 5.5 is resting: the day's budget is spent. The heuristic bot plays until it recovers.` |
| No key or no `llm` extra (a stored Claude match) | `Claude Opus 5.5 cannot be called on this server: the heuristic bot plays.` |

A call that fails for another reason (a timeout, a refusal) falls back quietly, with no notice, as before. The network bots say their own chances in a fixed template and the other built-in bots say nothing: see the [TD champion](12-td-champion.md) page.

### Claude against other bots: exhibitions

Claude does not need a person to play. `POST /api/v1/arena/matches` (BG-67, ADR-017) starts an **exhibition**: a match between any two bots of the catalogue, such as Claude Opus 5.5 against Claude Haiku 5.5, or Claude against a TD bot, each Claude seat at the difficulty its side chose. It plays itself, each decision taking at least `BG_ARENA_PACE` seconds, in the arena's own process pool (Claude's seats do not use the pool, and are paced the same), and anyone with a session watches it live and replays it afterwards; the spec is `.knowledge/artifacts/tickets/BG-67/spec.md`.

An exhibition with a Claude seat spends under the same guards as a match against Claude, and no others: the catalogue offers the bot only while the kill switch is off and the day's budget allows a call (409 `BOT_UNAVAILABLE` otherwise), a running one falls back to the heuristic bot at its next decision when the switch or the budget says so, every call is recorded in `llm_usage` with the exhibition's match id, and the day's cap is shared with every other paid match and is never passed. On top, at most `BG_ARENA_PAID_MATCHES` exhibitions with a paid seat play at once (1 by default), and a guest has one exhibition in progress. Two Claude seats make two paid calls for each play of the match, in turn, so a 3-point match between them costs about two matches' worth of calls; the arena's recorded games are the data for comparing the models.

### Usage records

Every call is stored in the `llm_usage` table, written off the decision's path by a task of its own: when it ended, the match, the provider, the model that answered, the effort, the input, output, cache-write and cache-read tokens, the cost in US dollars at the list price of `backgammon_ai.llm.pricing`, the outcome (`played`, a fallback reason, `deadline` or `cancelled`) and the latency. A call whose tokens are unknown is recorded at its bound when it may have been billed (a deadline, a timeout, a cancellation at shutdown) and at nothing when the API answered an error. `backgammon-bots llm status` sums the day per model, and `backgammon-bots llm clean-up` removes the records older than `BG_LLM_USAGE_RETENTION_DAYS` (90 by default). The server's budget counts its own calls as it records them, and reads what the day's calls cost before it started once a day.

### Running it with the key

The key lives in the git-ignored `.env` at the repository's root, as `BG_ANTHROPIC_API_KEY`; the server reads only its environment. To play Claude in the browser on this machine, export the file's variables for `make api`, beside `make dev`:

```bash
set -a; . ./.env; set +a; make api   # Claude bots in GET /api/v1/bots
make dev                             # http://localhost:3000
```

With `make db-up`, `make db-migrate` and `BG_DATABASE_URL`, the switch is live and the records survive restarts (revision `0006` creates the tables). The Compose stack passes the key and the settings from the same `.env`, and its image installs the server's `llm` extra.

The smoke run of BG-65 made one real decision per model through the seat, White's opening 3-1 at `medium`; all three chose play 11 (8/5 6/5):

| Model | Latency | Input | Output | Cache write | Cache read | Cost |
|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 2.3 s | 326 | 234 | 0 | 1,337 | $0.0002 |
| Claude Sonnet 5.5 | 2.9 s | 326 | 171 | 1,337 | 0 | $0.0057 |
| Claude Opus 5.5 | 1.9 s | 326 | 33 | 1,337 | 0 | $0.0086 |

## How it is tested

No test reaches the network, and none needs a key:

- **The agent** is tested with in-memory clients: forced moves and cube and resignation decisions make no call, a real choice makes exactly one with the cached instructions, the decision, the schema and the difficulty's effort, and each fallback branch plays the fallback's move, records its reason and logs no part of the prompt. A property checks, on drawn positions, that any number Claude answers gives a legal decision: Claude's play exactly when the number names one.
- **The SDK adapter** runs the real SDK over a fake transport (`httpx2.MockTransport`): the body of the request that would go on the wire, the beta header, the answer read by block type after a fallback switch, the tokens summed over attempts, and the SDK's own retry: twice on a timeout or a server error, once on a bad request.
- **The prompt**: the opening's message word for word, each game and cube line, and a property that every play is listed with its number and every checker in the mover's numbering.
- **Commentary** (BG-66): whole matches against Claude over a fake client store one `comment` line for each of Claude's plays, and the replay and an exhibition's socket carry them; the switch flipped mid-match and a spent budget each store one `notice`, at the play where the heuristic bot took over; the same lines are refused to a stranger.
- **The arena**: `backgammon-arena claude heuristic --games 2 --seed 1` runs with a fake client, once answering every call and once timing out every third; without a key the command exits with status 2; and in an interpreter without the SDK, the registry imports and lists no `claude`.
- **The safety net**: every AI test runs without `BG_ANTHROPIC_API_KEY`, even on a machine that sets it, and with the SDK pointed at a local port where nothing listens.
- **The product** (BG-65), in the server's tests with fake clients and a manual clock: the switch read live and cached, the budget's UTC day, reservations and refusals, the record written off the decision's path; the seat's gate, deadline, cancellation and notices; whole matches against Claude through the match sessions with a record per call, the switch flipped and the budget spent mid-match, a restart that keeps the difficulty, and a stored match finished by the stand-in without a client; the stores' contract in memory and in PostgreSQL; the REST routes and the operator's command.
