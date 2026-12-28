# LLM Players

Claude and ChatGPT play backgammon in the [arena](04-arena.md) as opponents of their own: one bot for each model, so that the models can play each other, the [TD-Gammon bots](12-td-champion.md) and the [other rungs](03-bot-ladder.md) (BG-82). Both are the same agent, `LlmAgent`, whose `ClaudeAgent` and `OpenAIAgent` differ only in the client they hold and in what their logs call them: the prompt, the answer check, the heuristic [fallback](05-heuristic.md) and the records are shared, and are described on [the Claude page](07-claude.md). This page covers what BG-82 added: the ChatGPT player, the bot of each model, the price table, the recording of every game, and the guard on what a run spends. The tournament that uses them, and its report, is BG-83: see [the tournament](17-llm-tournament.md).

## The bots

| Bot | Asks | Needs | Price (USD per million tokens: input, output) |
|---|---|---|---|
| `claude` | the model of `BG_CLAUDE_MODEL`, Opus 5.5 by default | `BG_ANTHROPIC_API_KEY` | that model's |
| `claude-opus-5-5` | `claude-opus-5-5` | `BG_ANTHROPIC_API_KEY` | 4.00, 20.00 |
| `claude-sonnet-5-5` | `claude-sonnet-5-5` | `BG_ANTHROPIC_API_KEY` | 2.00, 10.00 |
| `claude-haiku-5-5` | `claude-haiku-5-5` | `BG_ANTHROPIC_API_KEY` | 0.10, 0.50 |
| `claude-fable-5-2` | `claude-fable-5-2`, the dearest | `BG_ANTHROPIC_API_KEY` | 8.00, 40.00 |
| `chatgpt` | the model of `BG_OPENAI_MODEL`, `gpt-6.3-astra` by default | `BG_OPENAI_API_KEY` | that model's |
| `gpt-6-3-astra` | `gpt-6.3-astra`, OpenAI's flagship | `BG_OPENAI_API_KEY` | 8.00, 40.00 |
| `gpt-6-luna` | `gpt-6-luna`, OpenAI's small model | `BG_OPENAI_API_KEY` | 0.10, 0.50 |

A bot's name holds no dot, so `gpt-6.3-astra` is the bot `gpt-6-3-astra`. All of them take their effort from the provider's difficulty variable (`BG_CLAUDE_DIFFICULTY` or `BG_OPENAI_DIFFICULTY`: `easy`, `medium` or `hard`, which send `low`, `medium` or `high`) and are turned off by its kill switch. They are registered when the provider's SDK is installed, and the arena refuses a bot, with status 2 and the variable to set, when its key is unset, its kill switch is on, or its model has no price.

**Why these GPT models.** Listing the models the owner's key can use (`models.list()`, free) shows `gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-6.1-terra` and `gpt-6-luna`, with older families. OpenAI's models page names `gpt-6.3-astra` its flagship for complex reasoning and `gpt-6-luna` its small model for high-volume focused tasks, and lists the reasoning efforts `low` to `max` for all four, so the three difficulties are sent as they are. The mid-tier `gpt-6.2-sol` and `gpt-6.1-terra` are one table row and one bot away. The Anthropic ids are those of the repository's model settings; its models list also offers Opus 5.6 and Sonnet 5.6, which BG-83 left out (each is one price row and one bot).

## ChatGPT's call

`OpenAIResponsesClient` makes one call to the Responses API for each play with a real choice: the instructions as the system prompt (OpenAI caches a long enough prefix by itself), the decision as the input, the reasoning effort, `max_output_tokens` of 8,000, `store=False`, and the answer's schema as a strict `json_schema` format. The answer is read by its status: a text message is a complete answer; a refusal item or a response stopped by the content filter is a `refusal`; the output cap is `max_tokens`; any other status is an invalid answer; a failed response is an API error. The 60 s timeout and the one retry are the SDK's. An error names its status, its machine-readable `code` when it has one (`credit_balance_exhausted`, say) and the request id, never the API's message. OpenAI counts cached and cache-write tokens inside its input tokens, so they are taken out of it before pricing.

## In the product (BG-84)

The server seats ChatGPT as BG-65 seated Claude, so that a guest can play GPT and the [arena](04-arena.md) can match GPT against Claude or TD-Gammon. With `BG_OPENAI_API_KEY` set and the `llm` extra installed, the catalogue (`GET /api/v1/bots`) lists, after the Claude bots, one bot for each OpenAI model of the price table, weakest first:

| Bot id | Name | Model | Call bound |
|---|---|---|---|
| `bot-gpt-6-luna` | GPT-6 Luna | `gpt-6-luna` | $0.0105 |
| `bot-gpt-6-3-astra` | GPT-6.3 Astra | `gpt-6.3-astra` | $0.84 |

Each offers `easy`, `medium` and `hard` (`BG_OPENAI_DIFFICULTY` is the default, `medium`), which are sent as the reasoning effort `low`, `medium` and `high`, and its `commentary` field says `comment`, so the Commentary panel shows GPT's one-line comment on each play exactly as it shows Claude's (BG-66, BG-69). The server ignores `BG_OPENAI_MODEL`: it seats one bot for each model. Without the key or the extra the bots do not exist (a match against one is refused as unknown), a key without the extra is logged by the variable's name, and their users are seeded all the same, so a stored ChatGPT match is finished by the heuristic bot with one notice.

**One set of guards.** A ChatGPT seat is the same `MeteredSeat` as Claude's, and its guard is built on the same switch and the same budget:

- the **daily cap**, `BG_LLM_DAILY_BUDGET_USD`, counts the calls of both providers together: what Claude spends leaves less for GPT and the other way round, and the day's spend is read from the one `llm_usage` table;
- the **live kill switch**, `backgammon-bots llm off`, stops every paid model within five seconds, ChatGPT's too; `BG_OPENAI_KILL_SWITCH=true` is ChatGPT's own, fixed at start-up: it hides the ChatGPT bots and hands a running ChatGPT match to the heuristic bot, and leaves Claude playing (`llm status` says when it is on);
- a **usage record** of every call, with provider `openai`, the model, effort, tokens, latency and cost at the model's own price; a call that timed out is recorded at its bound, and one the API answered with an error at nothing;
- the **deadline**, `BG_LLM_DEADLINE`, past which the call is dropped and the heuristic bot plays, and the **fallback notice**: when the switch or the budget makes a seat fall back, it says so once in the Commentary panel, naming the bot ("GPT-6.3 Astra is switched off by the operator: the heuristic bot plays for now.");
- one **paid match at a time** for a guest or an outside bot, across both providers, and the arena's paid-exhibition limit counts ChatGPT bots too.

The bound of a call is Claude's formula at the model's own price: two attempts (the call and the SDK's retry), 10,000 input tokens at the cache-write price and the 8,000-token output cap. The two ChatGPT bots are listed together while the guard would let the dearest one's call start, so Astra's bound makes them leave before Claude's do as the day's budget runs low. Compose passes `BG_OPENAI_API_KEY`, `BG_OPENAI_KILL_SWITCH` and `BG_OPENAI_DIFFICULTY` to the app, and the image's `llm` extra already holds the OpenAI SDK.

**Tested without a call.** Every server test uses a fake client behind the agent's port, and the real SDK client is built only to check that a key builds it. The owner's account has no credit (every live call was answered 429 `credit_balance_exhausted`), so one recorded live game, `gpt-6-luna` against the Random bot with the arena command under Running it, waits for the owner to add credit and approve the spend; its figures will join the table below.

## Recording a run

`--record DIR` on `backgammon-arena` and `backgammon-arena roundrobin` writes every game or match as JSON Lines, gzipped: `FIRST-vs-SECOND-seedN-001.jsonl.gz` for a series, `FIRST-vs-SECOND-001.jsonl.gz` for each pair of a round-robin. A file is closed after the game that makes it 400 KB, and the next part is numbered, so every file stays under 500 KB. A record holds no prompt, no answer text, no key and no wall-clock time, so a record of two policy bots is the same bytes on every run of a seed, whatever the number of workers.

Each line is a JSON object with a `type`:

| `type` | Holds |
|---|---|
| `header` | the first line of each file: `format` (1), `part`, `kind` (`series` or `roundrobin`), `bots`, `seed`, `duplicate` and `settings` (`length`, `crawford`, `jacoby`, `max_cube`) |
| `session` | one for each game or match: `index`, `white`, `black`, `seed`, and in a round-robin `pair` |
| `step` | one for each decision or opening roll: `n`, `side`, `kind` (`opening`, `roll`, `play`, `respond_double`, `respond_resign`), `forced` (no seat was asked), `command` (the engine command with its dice), `notation` (a play's moves) and `calls` |
| `won` | after the step that ended a game: `game`, `winner`, `level`, `points` |
| `end` | the session's last line: `complete` (`false` if the run stopped in it) and `spent_usd`, the run's spend so far |

A call is `{model, effort, latency, input_tokens, output_tokens, cache_write_tokens, cache_read_tokens, cost_usd, spent_usd, play_id, comment, fallback}`, with `requested` when another model answered than the one asked. The cube action and the answer to a double or a resignation are the step's `command` (`OfferDouble`, `TakeDouble`, `DropDouble`, `AcceptResignation`, `RejectResignation`).

The steps hold the engine's commands, so a game can be replayed and checked without the bots (matches are event-sourced):

```python
from pathlib import Path
from backgammon_ai.arena import check_session, read_record

record = read_record(Path("runs/claude-haiku-5-5-vs-random-seed1-001.jsonl.gz"))
for session, lines in record.sessions():
    # raises InvalidRecordError if the engine disagrees with the record
    replay = check_session(record.settings, lines)
    print(session["white"], replay.state.phase, [game.points for game in replay.won])
```

## What a run may spend

`llm/pricing.py` holds `PRICES`, the price in US dollars per million tokens of each model's input, output, cache writes and cache reads, with the day they were read (2026-12-25) and their sources: the repository's Claude API reference for Anthropic, OpenAI's pricing page for OpenAI. `cost_usd(model, usage)` prices a call's tokens; a dated snapshot of a priced model is priced as the model; a model with no price raises `UnknownPriceError`, and the arena refuses to run it. The module imports neither SDK, and the `llm` package loads its modules on first use, so the server's budget (BG-65) can use it without them.

The cap is `--max-spend-usd`, 100 US dollars by default: the owner's cap of 100 euros a day, read as 100 dollars since prices are in dollars and that stays within it. It counts every run of the same UTC day, through a small file, `--spend-ledger PATH` (by default `backgammon-ai/llm-spend.json` in the cache folder), which a run reads when it starts and adds to as units finish; run one at a time. It guards in three ways:

- **Before a game or unit starts**, the ledger must have room for the largest unit finished so far; otherwise the run stops scheduling, reports what it played and exits with status 3.
- **Before every call**, the ledger checks that the cap is not reached; at or over it, the game in progress stops, is written with `complete: false` and is left out of the report.
- **After every call**, its cost is added, and written to the record with the running total.

A run can therefore pass its cap by the calls in flight, at most a few cents on a dear model, never by a game. Standard error ends with the spend: `Spent 0.0128 dollars on 24 LLM calls; with the earlier runs of the day 0.0128 of the 2 dollar cap.`

## Strategy notes (BG-86)

An LLM agent takes a `strategy`: `none` (the default everywhere, and what the server's Claude seats use), `rag` or `primer`. With `rag` a retriever describes the position on roll and puts the three best-matching notes of a small corpus between the dice and the legal plays; with `primer` the whole corpus is appended to the cached system prompt. `none` sends the request exactly as before. The corpus, the retriever, the experiment that tests whether the notes help and its result are in [LLM Strategy](18-llm-strategy.md); the arena option is `--strategy` (see [Arena](04-arena.md)). With `rag` an agent can look in a folder of sections of your own instead (`strategy_corpus=PATH`, `--strategy-corpus PATH`), such as a book the owner keeps on their machine: see [Book RAG](22-book-rag.md).

## Running it

The keys sit in a git-ignored `.env` that no tool needs to open: `--env-file .env` loads its `BG_*` variables into the run's environment (a variable already set wins; the others are ignored; an error names the line, never its text):

```bash
uv run backgammon-arena claude-haiku-5-5 random --games 1 --seed 1 \
  --env-file .env --record runs/smoke --max-spend-usd 2
uv run backgammon-arena roundrobin claude-haiku-5-5 gpt-6-luna td-1ply heuristic \
  --length 3 --matches 10 --duplicate --seed 7 --env-file .env --record runs/rr --json runs/rr/log.json
uv run backgammon-arena ratings runs/rr/log.json --pubeval-games 0 --out runs/rr/ratings.json
```

In a round-robin an LLM bot plays too, though a model cannot repeat from a seed: the dice and the schedule repeat, the models' plays do not. A field with an LLM bot runs its units on a pool of threads, four by default (`--workers`), since the work is waiting on the network; one without runs on worker processes as before. `ratings` needs `--pubeval-games 0` on such a log, because it would otherwise play the LLM bots against PubEval, which it refuses.

## What it cost, measured (BG-82's live runs, 2026-12-25)

One recorded game, seed 1, against the random bot, at the default `medium` effort:

| Bot | Result | LLM calls | Cost | Wall time | Latency per call (median, max) |
|---|---|---|---|---|---|
| `claude-haiku-5-5` | won, a single game | 24, none fell back | 0.0128 dollars (12,599 input, 1,337 cache-write, 30,751 cache-read and 22,210 output tokens) | 136 s | 5.7 s, 11.6 s |
| `gpt-6-luna` | not measured: OpenAI answered every call 429 `credit_balance_exhausted`, the account having no credit; the heuristic bot played the whole game as the fallback | | | | |

Thinking dominates a call's output at this effort (about 920 output tokens a play), so cost and latency follow the effort and the model, not the prompt. A game is about 25 calls for a bot that plays one side: forced plays, rolls and the opponent's moves make none.

## How it is tested

No test reaches a network or holds a real key: the OpenAI client runs the real SDK over a fake Responses API (`httpx2.MockTransport`), as the Claude client does; every LLM bot of the recorded-run tests is the real arena bot on an in-memory client, built from a dotenv file of placeholders. The tests cover each fallback of the ChatGPT agent, the prices (every model, snapshots, unknown models, the cached-token rule), the dotenv loader, the ledger and the daily file, the record's round trip and its replay to the final position, rolling files, the guard stopping a series and a round-robin before a game and inside one, the daily cap, and that no placeholder key reaches an output, a record or a log. Every AI test runs without either key and with both SDKs pointed at a port where nothing listens.
