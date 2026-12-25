# Claude Opponent

The Claude opponent is an `Agent` that asks Claude, through the Anthropic Messages API, which play to make, and adds a one-line comment to each of its moves (FR-306). It lives in `backgammon_ai.llm`, behind the optional `llm` extra of `backgammon-ai`, and plays in the [arena](04-arena.md) today; players meet it in M5. Since BG-82 the agent is shared with a ChatGPT player (`LlmAgent`, with `ClaudeAgent` and `OpenAIAgent` as its two providers), and the arena has a bot for each model, records every game and guards what a run spends: see [LLM Players](16-llm-players.md). Every decision it makes is legal: whenever Claude cannot answer with a legal play, the [heuristic bot](05-heuristic.md) plays instead. The decisions behind it are recorded in ADR-014, in `.knowledge/artifacts/architecture/`.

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

- **Now:** the agent is unavailable without a key or with the kill switch on (`ClaudeAgent.availability`, read at every decision); each call's output is capped at 8,000 tokens; forced moves, cube decisions and resignation answers cost nothing; and every call is recorded with its tokens.
- **In M5:** the product hides the bot while it is unavailable; the operator's global budget, a daily cap on calls or tokens across all guests, is fed by the records and turns the bot off when spent; an optional per-guest-session rate limit spreads it; and the kill switch becomes a live setting.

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

The agent never reads the environment. `claude_agent_from_environ(os.environ)` does: it builds the SDK client from `BG_ANTHROPIC_API_KEY` (no key, no client), reads the settings, and gives the agent the heuristic bot as its fallback. The arena's LLM bots (`backgammon_ai.arena.llm_bots`) call it when they build `claude` and the bot of each Claude model; the server's composition root will in M5. Import contracts keep the SDK in `backgammon_ai.llm.anthropic_client` (and OpenAI's in `openai_client`) and the package behind the arena's LLM bots, and the package root never imports it, so the AI package, the arena and the server run without the extra. The Anthropic adapter sends no `fallbacks` for a Haiku model, since Anthropic documents no server-side fallback for it.

## How it is tested

No test reaches the network, and none needs a key:

- **The agent** is tested with in-memory clients: forced moves and cube and resignation decisions make no call, a real choice makes exactly one with the cached instructions, the decision, the schema and the difficulty's effort, and each fallback branch plays the fallback's move, records its reason and logs no part of the prompt. A property checks, on drawn positions, that any number Claude answers gives a legal decision: Claude's play exactly when the number names one.
- **The SDK adapter** runs the real SDK over a fake transport (`httpx2.MockTransport`): the body of the request that would go on the wire, the beta header, the answer read by block type after a fallback switch, the tokens summed over attempts, and the SDK's own retry: twice on a timeout or a server error, once on a bad request.
- **The prompt**: the opening's message word for word, each game and cube line, and a property that every play is listed with its number and every checker in the mover's numbering.
- **The arena**: `backgammon-arena claude heuristic --games 2 --seed 1` runs with a fake client, once answering every call and once timing out every third; without a key the command exits with status 2; and in an interpreter without the SDK, the registry imports and lists no `claude`.
- **The safety net**: every AI test runs without `BG_ANTHROPIC_API_KEY`, even on a machine that sets it, and with the SDK pointed at a local port where nothing listens.
