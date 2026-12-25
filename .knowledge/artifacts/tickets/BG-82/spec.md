# Spec: ChatGPT player, one arena bot per LLM model, recorded games and a spend guard

**File:** `.knowledge/artifacts/tickets/BG-82/spec.md`
**Task ID:** BG-82
**Created:** 2026-12-25
**Status:** Implemented (the GPT live game waits for OpenAI credit)

---

## Overview

- **Summary.** Add a ChatGPT (OpenAI) player beside the Claude player of BG-34, behind the same `[llm]` extra and the same `Agent` seat contract, and register one arena bot per LLM model so that the models can play each other and the TD-Gammon bots. Every game the arena plays can be recorded (`--record DIR`), with each decision, the dice and every LLM call's model, latency, tokens, cost and comment, and a spend guard stops the arena before the owner's daily cap is passed. It prepares BG-83, the recorded tournament and the model comparison report; BG-82 builds the means and runs two smoke games, not the tournament.
  - **The ChatGPT player.** `OpenAIAgent` reuses the BG-34 prompt, reply schema and answer check; its client calls the Responses API with a strict JSON schema, the difficulty as the reasoning effort, and falls back to the heuristic bot on every failure, as Claude does.
  - **One bot per model.** `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`, `gpt-6-3-astra` (flagship) and `gpt-6-luna` (small and cheap); the BG-34 `claude` bot stays, and a `chatgpt` bot reads `BG_OPENAI_MODEL`.
  - **Recording.** JSON Lines, gzipped per series or per pair, rolled before 500 KB, replayable with the engine.
  - **The guard.** A price table per model, a running total of every call's cost, `--max-spend-usd` (default 100, standing for the owner's 100 EUR a day), refusal to run a model whose price is unknown, and a daily ledger shared by runs.
  - **Live result.** Claude Haiku 5.5 won a recorded game against `random` for 0.0128 dollars in 136 s; the GPT live game could not be measured because OpenAI answered every call `credit_balance_exhausted` (an account with no credit), so the heuristic bot played it as the fallback; see Results.
- **Problem.**
  - The owner wants each model as its own opponent, and a recorded comparison of the Claude models, the GPT models and the TD network (BG-83). The arena knows one `claude` bot whose model is a variable, cannot record a game, does not track what a run spends, and refuses agent bots in round-robins.
  - **Owner's decisions (2026-12-25).** Keys sit in a git-ignored `.env` (`BG_ANTHROPIC_API_KEY`, `BG_OPENAI_API_KEY`) that no tool opens; the arena gets `--env-file`. Real API calls are allowed for tests if every game is recorded. One shared spending cap of 100 EUR a day across both providers, read as 100 USD (prices are in USD, and 100 USD stays within 100 EUR).
- **Goals.** One seat contract for both providers; a recorded game that can be replayed and checked; a spend that is measured per call and capped per run and per day; no real call and no key in any test, record, log or error.

## Success Criteria

- **S001-OPENAI-AGENT**: `OpenAIAgent` plays through `OpenAIClient` (Responses API, strict JSON schema), range-checks `play_id`, skips the call for forced decisions, and falls back to the heuristic bot on a refusal, an incomplete or invalid answer, an API error and a timeout.
- **S002-BOT-PER-MODEL**: the registry lists `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`, `gpt-6-3-astra`, `gpt-6-luna` and `chatgpt` after `claude`, each an `AgentBot` that refuses to build without its key or with its price unknown.
- **S003-RECORDING**: `--record DIR` writes every game of the series and round-robin commands; a test replays a record with the engine and reaches the final position.
- **S004-SPEND**: every call has a cost from the dated price table; `--max-spend-usd` and the daily ledger stop new games and abort a game in progress cleanly; the report and the record carry the spend.
- **S005-KEYS**: `--env-file` loads `BG_*` variables from a dotenv file; no key reaches a record, log or error message.
- **S006-LIVE-SMOKE**: one recorded game of `claude-haiku-5-5` and one of `gpt-6-luna` against `random`, under a 2 USD cap.
- **S007-QUALITY-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`; the AI package stays at 100% coverage; no test reaches a network.

## Requirements Analysis

**Functional Requirements**

- **F001-OPENAI-DEPENDENCY**: `openai>=3.66.0,<3.67` in the `[llm]` extra. 3.66.0 was uploaded on 2026-12-07, 18 days before 2026-12-25 (`uv.lock` records the upload time), so it meets the 14-day rule (Q010).
- **F002-NEUTRAL-PORT**: the BG-34 port types are renamed provider-neutral: `LlmClient`, `LlmRequest`, `LlmReply`, `LlmCall`, `LlmError`, `LlmCallError`, `LlmTimeoutError`, and `LlmAgent`, whose `ClaudeAgent` and `OpenAIAgent` subclasses only name their provider for the logs (Q001).
- **F003-OPENAI-CLIENT**: `OpenAIClient(AsyncOpenAI)` implements `LlmClient` with one `responses.create(model, instructions, input, max_output_tokens, reasoning={"effort"}, text={"format": json_schema, strict}, store=False)` call, a 60 s timeout and one retry; it reads the status and `incomplete_details`, a refusal part and the usage into an `LlmReply`, and maps SDK errors to `LlmTimeoutError` and `LlmCallError`, whose messages hold the status and request id, never the key or the prompt (Q002).
- **F004-OPENAI-SETTINGS**: `OpenAISettings` reads `BG_OPENAI_MODEL` (default `gpt-6.3-astra`), `BG_OPENAI_DIFFICULTY` and `BG_OPENAI_KILL_SWITCH`; the key `BG_OPENAI_API_KEY` is read only by `openai_agent_from_environ` (Q003).
- **F005-PRICES**: `llm/pricing.py` holds `ModelPrice(input, output, cache_write, cache_read)` and `PRICES: Mapping[str, ModelPrice]`, USD per million tokens, with the source and date of each provider in comments; `cost_usd(model, usage)` prices a `TokenUsage(input_tokens, output_tokens, cache_write_tokens, cache_read_tokens)`, accepts a dated snapshot of a priced model and raises `UnknownPriceError` for a model with no price; `call_cost(model, usage, served=...)` prices the model that served a call when it has a price. The interface is the one BG-65 builds its budget on; the module imports neither SDK nor numpy, and the `llm` package loads its modules on first use, so it imports without them (Q004, Q011).
- **F006-AGENT-RECORDS**: `LlmCall` gains `latency` (seconds) and `cost_usd`; the agent takes an optional `before_call` gate that runs before every call, and whatever it raises propagates (Q005).
- **F007-ARENA-BOTS**: `arena/llm_bots.py` holds the bots' table and builds their agents with the run's `Instruments`; the registry registers them; the arena refuses a bot without its key, with its kill switch on, or with its price unknown (Q003, Q004).
- **F008-ENV-FILE**: `--env-file PATH` on both commands calls `load_env_file`: the `BG_*` variables of a dotenv file enter the environment unless already set; its errors name the file and the line, never the text (Q006).
- **F009-RECORD-OPTION**: `--record DIR` on the series and round-robin commands writes one file per series (`NAME-vs-NAME-seedN`) or per pair (`NAME-vs-NAME`), `.jsonl.gz`, rolled into numbered parts when a file reaches 400 KB; the format is documented in the LLM players page (Q007).
- **F010-REPLAY**: `read_record` reads a file; `replay_session` rebuilds a session from its step lines with the engine and checks each recorded win (Q007).
- **F011-SPEND-GUARD**: `--max-spend-usd N` (default 100) and `--spend-ledger PATH`: a run may start a game or unit only while its spend plus its largest finished unit stays within the cap; every LLM call checks the cap before it is made, and a run stopped by the cap reports its spend and exits with status 3 (Q005).
- **F012-ROUND-ROBIN-AGENTS**: a round-robin accepts LLM bots; with one in the field, its units run on a pool of threads (default 4, `--workers`), because the work is waiting on the network and one ledger serves them all; the report stays computed from the matches played (Q008).
- **F013-DOCS**: the LLM players page (`16-llm-players.md`), the arena page, the bot ladder, `backend/ai/README.md`, `AGENTS.md`, ADR-014's note on the neutral port, the epic and the ticket overview.

**Non-Functional Requirements**

- **N001-NO-NETWORK-IN-TESTS**: both providers are tested with in-memory clients and fake transports; the conftest removes both keys and points both SDKs at a port nothing listens on.
- **N002-NO-SECRETS-OUT**: a fake key never appears in a record, a log line, an error message or the arena's output, which a test checks across the success and failure paths.
- **N003-BOUNDED-SPEND**: each call's output is capped (8,000 tokens); the run's overshoot of its cap is at most the calls in flight.
- **N004-COVERAGE**: the AI package at 100% line and branch coverage; the backend at least 90%.
- **N005-RECORD-SIZE**: a record file stays under 500 KB unless a single game exceeds the 100 KB margin.

**Dependencies**

- **D001-BG-34** (agent, prompt, reply, settings, client port), **D002-BG-31/57** (arena, matches, round-robin), **D003-BG-59** (the match log and the ratings, which must keep working on a log of LLM bots), **D004-ENGINE** (`MatchDecider`, commands, events), **D005-OPENAI-SDK** (3.66.0).

**Edge Cases**

- **E001-SNAPSHOT-MODEL-ID**: a reply from `gpt-6-luna-2026-...` or `claude-haiku-5-5-2026...` is priced as its base model.
- **E002-UNPRICED-SERVED-MODEL**: a call served by a model with no price (a refusal fallback) is priced as the model asked.
- **E003-CACHED-TOKENS**: OpenAI's cached and cache-write tokens are subsets of its input tokens; they are priced at their own rates and not twice.
- **E004-ABORTED-GAME**: a game stopped by the guard, Ctrl-C or an endless game is written with `complete: false` and is not in the report.
- **E005-HAIKU-NO-FALLBACK**: the Claude adapter sends no `fallbacks` for Haiku models: Anthropic documents no server-side fallback for them.
- **E006-EXISTING-ENV**: a variable already in the environment wins over the dotenv file.
- **E007-NO-OPENAI-EXTRA**: without the `openai` package the GPT bots are not registered, and the Claude bots are.

**Out of Scope**

- The tournament, its report and its charts (BG-83); the product's seat, daily budget in the server and usage (BG-65); Claude and ChatGPT cube and resignation decisions (ADR-014); streaming, batches, the Chat Completions API.
- Claude Opus 5.6 and Sonnet 5.6 are listed by the key's models but are not in the ticket's list; BG-83 adds them with one table row each.
- Reproducing an LLM game from its seed: the dice repeat, the models do not.

## Technical Approach

- **Strategy.** Test-first from the leaves: the dotenv loader, the prices, the settings, the neutral port and agent, the OpenAI client over a fake transport, the ledger, the recording codec, the writer and the replay, the hooks in the games loop, the LLM bots, the commands' options and the round-robin, then the docs and the live smoke.
- **SDK bindings**, each read from the installed `openai` 3.66.0: `AsyncOpenAI(api_key, timeout, max_retries, http_client)`, `DefaultAsyncHttpxClient`, `responses.create` (parameters above), `Response.status`, `.incomplete_details.reason`, `.output` items of type `message` with `output_text` or `refusal` parts, `.usage.input_tokens_details.cached_tokens` and `.cache_write_tokens`, and `APIStatusError`, `APITimeoutError`, `APIError`.
- **Model choice (Q003).** `GET /v1/models` with the owner's key (free) lists `gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6-luna` and older families. OpenAI's models page (read 2026-12-25) names `gpt-6.3-astra` the flagship for complex reasoning and `gpt-6-luna` the small model for high-volume focused tasks, and lists low to max reasoning efforts for all four.
- **Prices (Q004).** Anthropic: the repository's Claude API reference (`claude-api` skill, cached 2026-12-10). OpenAI: `developers.openai.com/api/docs/pricing`, standard tier, up to 272K input tokens, read 2026-12-25.

| Model | Input | Output | Cache write | Cache read | Source |
|---|---|---|---|---|---|
| `claude-opus-5-5` | 4.00 | 20.00 | 5.00 | 0.20 | Claude API reference |
| `claude-sonnet-5-5` | 2.00 | 10.00 | 2.50 | 0.10 | Claude API reference |
| `claude-haiku-5-5` | 0.10 | 0.50 | 0.125 | 0.01 | Claude API reference (up to 100K tokens) |
| `claude-fable-5-2` | 8.00 | 40.00 | 10.00 | 0.20 | Claude API reference |
| `gpt-6.3-astra` | 8.00 | 40.00 | 10.00 | 0.40 | OpenAI pricing page |
| `gpt-6-luna` | 0.10 | 0.50 | 0.125 | 0.01 | OpenAI pricing page |

  Cache writes are 1.25 times the input price (Anthropic's five-minute rule; OpenAI lists its 30-minute write price). The reference does not list Haiku's cache read: 0.1 times its input, an upper bound, is used.
- **Integration points.** New: `llm/pricing.py`, `llm/openai_client.py`, `llm/openai_settings` inside `settings.py`, `arena/envfile.py`, `arena/spend.py`, `arena/recording.py`, `arena/llm_bots.py`, `arena/instruments.py`. Changed: `llm/agent.py`, `client.py`, `errors.py`, `environment.py`, `anthropic_client.py`, `arena/games.py`, `matches.py`, `roundrobin.py`, `registry.py`, `options.py`, `cli.py`, `roundrobin_cli.py`, `backend/ai/pyproject.toml`, the root `pyproject.toml`'s import contracts, `uv.lock`.

### Decisions

- **Q001-NEUTRAL-PORT**: rename the port and the agent's records to `Llm*` and keep `ClaudeAgent` and `ClaudeSettings` as the Claude specialisations; a second provider is one client and one thin subclass, and the prompt, answer check and fallbacks exist once. The names are renamed in the tests; ADR-014 stays as written and gains a note.
- **Q002-RESPONSES-API**: OpenAI's Responses API is its current one; structured output is `text.format` with `strict: true`, and the reply schema of BG-34 already has every property required and `additionalProperties: false`. `store=False`: the arena keeps no conversation server-side.
- **Q003-MODELS-AND-NAMES**: bot names may hold no dot, so `gpt-6.3-astra` is the bot `gpt-6-3-astra`, as `claude-opus-5-5` is Claude Opus 5.5; the model ids are in the table of bots, not guessed. `chatgpt` and `claude` read their model from `BG_OPENAI_MODEL` and `BG_CLAUDE_MODEL`; the others fix it. All read the provider's difficulty and kill switch.
- **Q004-PRICES**: a price is a dated constant in one module; a model without one is refused by the arena at build time, so no run spends unmeasured money.
- **Q005-GUARD**: three layers. (1) Scheduling: before a game, or a round-robin unit, the ledger must have room for the largest unit finished so far. (2) The gate before every call: at or over the cap, the call raises `SpendLimitReachedError`, which the agent does not catch, so the game stops and is written incomplete. (3) The daily ledger: a JSON file of spend by UTC day (default `$XDG_CACHE_HOME/backgammon-ai/llm-spend.json`) is read at the start and added to as units end, so the cap holds across runs. Exit status 3. The cap is in USD and stands for the owner's 100 EUR.
- **Q006-ENV-FILE**: a 30-line parser, no package: the format is a subset every dotenv shares. Only `BG_*` names are loaded; the function returns names, never values.
- **Q007-RECORD-FORMAT**: one line per fact, `header`, `session`, `step`, `won`, `end`; a step holds the engine command as data, which is enough to replay without the bots (matches are event-sourced). Files roll after a game once they pass 400 KB.
- **Q008-THREADS-FOR-LLM**: a policy bot is CPU work and runs in spawned processes (ADR-012); an LLM bot waits on the network and shares a ledger, so a field with one runs its units in threads, each with its own event loop.
- **Q009-NO-TIMESTAMPS**: records hold no wall-clock time, so a record of a policy-only run is reproducible byte for byte from its seed.
- **Q011-LAZY-PACKAGE-AND-PRICE-INTERFACE**: the coordinator's request of 2026-12-25 fixed BG-65's interface (`ModelPrice`, `PRICES`, `cost_usd`, `TokenUsage` with `cache_write_tokens` and `cache_read_tokens`); `TokenUsage`'s fields are renamed to it, and the `llm` package's `__init__` loads names on first use (PEP 562) so that `backgammon_ai.llm.pricing` and `.agent` import without the SDKs.
- **Q012-ERROR-CODE**: an OpenAI error names its machine-readable `code` when it is a short lowercase word (`credit_balance_exhausted`), never the API's message, which can quote a key; the live run needed it to tell a rate limit from an empty account.
- **Q010-SDK-VERSION**: `openai` 3.66.0, the newest release at least 14 days old on 2026-12-25 (`--exclude-newer 2026-12-11` resolved it).

## Detailed Component Design

- **C001-PRICING** `llm/pricing.py`: `Price`, `PRICES`, `PRICES_DATED`, `price_of`, `call_cost`, `UnknownPriceError`.
- **C002-OPENAI-CLIENT** `llm/openai_client.py`: `OpenAIClient`, `openai_client(api_key, http_client=None)`, the only importer of `openai`.
- **C003-AGENT** `llm/agent.py`: `LlmAgent`, `ClaudeAgent`, `OpenAIAgent`, `LlmCall`, `before_call`.
- **C004-ENVIRONMENT** `llm/environment.py`: `openai_agent_from_environ`, `claude_agent_from_environ(..., model=None, before_call=None)`.
- **C005-SPEND** `arena/spend.py`: `SpendLedger`, `DailySpend`, `SpendLimitReachedError`.
- **C006-RECORDING** `arena/recording.py`: `CallRecord`, `CallCollector`, `GameTape`, `RecordWriter`, `read_record`, `replay_session`, command codec.
- **C007-INSTRUMENTS** `arena/instruments.py`: `Instruments` (what an agent bot is built with: the ledger and the call listener).
- **C008-LLM-BOTS** `arena/llm_bots.py`: the table of bots and `build_agent`.
- **C009-HOOKS** `arena/games.py`, `matches.py`: a `Tape` per game or match, and `more()` before each game or unit.
- **C010-COMMANDS** `arena/options.py`, `cli.py`, `roundrobin.py`, `roundrobin_cli.py`: `--record`, `--max-spend-usd`, `--spend-ledger`, `--env-file`; thread units.

## Test Strategy

- **Unit**: loader, prices, settings, answers, the OpenAI client over `httpx2.MockTransport`, the agent's branches for both providers on in-memory clients, the ledger, the daily file, the codec, the writer's rolling, the replay.
- **Integration**: the commands with fake LLM bots: a recorded series and round-robin round trip; the guard stopping a series and a round-robin; the key never in any output; the registry's order.
- **Live smoke** (not in the suite): two real recorded games under a 2 USD cap, reported in the hand-off.

## Risks

- **R001-PRICE-DRIFT**: prices change; the table is dated and the report of BG-83 prints it. **R002-OPENAI-STRICT-SCHEMA**: a model that rejects `strict` fails every call into the fallback; the smoke run shows it at once. **R003-OVERSHOOT**: calls in flight when the cap is reached; bounded by threads times one call (at most about 0.2 USD for the dearest model).

## Results

- **Live smoke, 2026-12-25**, `--env-file .env --record <scratchpad>/bg82-smoke --max-spend-usd 2`, seed 1, `medium` effort:
  - `claude-haiku-5-5` against `random`: won a single game; 24 LLM calls, none fell back; 0.0128 dollars (12,599 input, 1,337 cache-write, 30,751 cache-read and 22,210 output tokens); 136 s, calls at 5.7 s median and 11.6 s at most. The record replays to the final position.
  - `gpt-6-luna` against `random`: every call answered 429 `credit_balance_exhausted` after the SDK's retry, so the game was played by the fallback and nothing was spent; the account needs credit. The request itself (strict schema, effort) is therefore not yet confirmed against a real model.
- **Tests**: the AI package at 100% line and branch coverage over the files this ticket changed; the tests of the whole suite pass.
