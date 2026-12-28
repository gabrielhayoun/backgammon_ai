# Spec: ChatGPT bots in the server's catalogue, beside Claude

**File:** `.knowledge/artifacts/tickets/BG-84/spec.md`
**Task ID:** BG-84
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Implemented on `ft/BG-84-chatgpt-seats`, uncommitted; the one recorded live game (S008) waits for the owner's credit and OK

---

## Overview

- **Summary.** Seat the ChatGPT models on the server the way BG-65 seated Claude (FR-306, FR-307, ADR-014):
  - two catalogue bots, one for each OpenAI model of BG-82's price table, listed after the Claude bots only with the `llm` extra and `BG_OPENAI_API_KEY` (Q001);
  - the same `MeteredSeat` and `LlmGuard`, with the live kill switch and the daily money cap shared by every provider, plus `BG_OPENAI_KILL_SWITCH` for ChatGPT alone (Q002, Q003);
  - a usage record of every call, the deadline and the heuristic fallback with its notice, and GPT's comments in the Commentary panel;
  - Compose passes the new variables to the app; the docs say it all.
- **Problem.** BG-82 made a ChatGPT player for the arena's command line, and BG-65 put Claude in the server with the guards that bound the bill. The owner wants every model in the menu so that they can play each other (decisions of 2026-12-24 and 2026-12-25), but the server seats only Claude.
- **Goals.** GPT in the guests' picker and in the arena, under the same guards and the same money cap as Claude; a feature that is complete and invisible without a key. Out of scope: the real OpenAI call (the account has no credit: every call so far was answered 429 `credit_balance_exhausted`), new price rows, a per-provider budget, `.github/`, Docker runs, and the frontend, which already reads the catalogue's `commentary` and `metered` fields.

## Success Criteria

- **S001-WIRING**: with the extra and `BG_OPENAI_API_KEY`, `GET /api/v1/bots` lists GPT-6 Luna and GPT-6.3 Astra after the Claude bots, each with `easy`, `medium` and `hard`, a default difficulty and `commentary: comment`; without either, nothing about ChatGPT is listed and its ids are unknown (AC 1).
- **S002-SHARED-GUARDS**: one `KillSwitch` and one `DailyBudget` guard both providers: `backgammon-bots llm off` hides Claude and ChatGPT within five seconds; what Claude's calls spent counts against ChatGPT's calls and the other way round; `BG_OPENAI_KILL_SWITCH=true` hides the ChatGPT bots alone (AC 2).
- **S003-USAGE**: every ChatGPT call is recorded with provider `openai`, its model, effort, tokens, latency and cost at the model's own price (AC 2).
- **S004-FALLBACK**: past the deadline, with the switch on or the budget spent, the heuristic bot plays and the Commentary panel gets the seat's notice once, naming the bot (AC 2).
- **S005-COMMENTS**: GPT's one-line comment is stored beside its play and shown by the replay, as Claude's is (AC 3).
- **S006-COMPOSE**: `compose.yaml` passes `BG_OPENAI_API_KEY`, `BG_OPENAI_KILL_SWITCH` and `BG_OPENAI_DIFFICULTY`; the image installs the OpenAI SDK (AC 4).
- **S007-TESTED**: every test uses a fake client or a fake transport; no OpenAI or Anthropic call is made (AC 5); `make check`, the server suite on PostgreSQL, `make docs` and `pre-commit` pass.
- **S008-LIVE** (the owner's step): one recorded live game with `gpt-6-luna`, after the account has credit and the owner approves the spend (AC 5).

## Requirements Analysis

**Functional Requirements**

- **F001-MODELS**: `OPENAI`, `OPENAI_MODELS` and `PAID_MODELS` in `infrastructure/llm.py`: `LlmModel` values for GPT-6 Luna (`gpt-6-luna`) and GPT-6.3 Astra (`gpt-6.3-astra`), weakest first, ids `bot-gpt-6-luna` and `bot-gpt-6-3-astra` (Q001).
- **F002-SETTINGS**: `BG_OPENAI_DIFFICULTY` and `BG_OPENAI_KILL_SWITCH` in the server's `Settings`, read as Claude's are (Q002, Q005).
- **F003-GUARD**: `LlmGuard.for_provider(off=...)`: a guard on the same switch and budget that refuses with `switched_off` while its provider's own switch is on (Q002, Q003).
- **F004-WIRING**: in `main.py`, the only server module that imports `backgammon_ai.llm`: `openai_client_from`, `openai_entries`, the stand-ins of a server that cannot call OpenAI, `build_application(openai_client=...)`, `create_app` (Q004, Q006, Q007).
- **F005-RECORD**: `usage_of` names the provider of the call it records (Q008).
- **F006-COMPOSE**: the three variables, passed as text; the e2e stack pins the key empty (Q009).
- **F007-DOCS**: `AGENTS.md`, the settings page, the LLM players page, the API descriptions and the generated contract (Q010).

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-014's contract holds: only `backgammon_server.main` and the arena's registry import `backgammon_ai.llm`.
- **N002-SECRETS**: the key is read by `openai_client_from_environ` only, never logged, never in a response, a setting or an error.
- **N003-NEVER-STALL**: a seat never stalls its match; a guard, a store or an agent that fails ends in the heuristic bot's decision.
- **N004-CLAUDE-UNCHANGED**: the Claude bots, ids, order, notices, records and settings behave as before.
- **N005-NO-COMMIT**: nothing is committed or pushed; `.github/` is untouched.

**Edge Cases**

- **E001-NO-KEY-OR-EXTRA**: the ChatGPT bots are unknown (422 `NOT_FOUND`); a stored ChatGPT match is played by the heuristic bot with one notice (the stand-in), and the users are seeded all the same.
- **E002-ONE-PROVIDER-ONLY**: a key for one provider offers that provider's bots only.
- **E003-DEARER-BOUND**: GPT-6.3 Astra's call bound (0.84 dollars) is the dearest of any bot, so the ChatGPT bots disappear before Claude's as the day's budget runs low.
- **E004-KEY-WITHOUT-EXTRA**: logged by name (the variable), never the key; ChatGPT is not offered.

**Out of Scope**

- The recorded live game (S008), `BG_OPENAI_MODEL` in the server (one bot for each model, as for Claude), more models (one price row and one entry each), a per-provider budget, the frontend, `.github/`.

## Technical Approach

- **Strategy.** Test first (Y415), outside in: the model table, the settings, the guard, the composition root with a fake client (catalogue, whole matches, comments, switch, budget, restart), the REST catalogue, the operator's command, then the docs and the contract.
- **One engine, two providers.** `claude_entries` and `openai_entries` are two calls of one private builder that takes the provider's agent class, settings class and default difficulty: the seat, the guards, the recording and the entry's flags (`metered`, `hidden_when_unavailable`, `commentary="comment"`) are written once.

### Related ADRs

- `ADR-014` (the Claude opponent and cost controls: the guards are provider-neutral), `ADR-012` (agents and the fallback), `ADR-006` (the generated contract), `ADR-017` (the arena, whose paid-exhibition limit counts `metered` bots of any provider).

### Code Quality Considerations

- PY102, PY301, PY400, Y103, Y415, Z303 (fakes, not mocks), Z304 (E001 to E004), Y404 (no key in a log).

## Detailed Component Design

- **C001-MODELS** (`infrastructure/llm.py`): two `LlmModel` entries and `PAID_MODELS = (*CLAUDE_MODELS, *OPENAI_MODELS)`; the summaries say what each plays like and that its cube decisions are the heuristic bot's.
- **C002-GUARD** (`application/llm_guards.py`): `LlmGuard(switch=, budget=, off=False)`; `refusal` and `permit` answer `switched_off` while `off`; `for_provider(off=)` builds a sibling on the same `KillSwitch` and `DailyBudget` objects, so the cap and the live switch are one.
- **C003-WIRING** (`main.py`): `_llm_entries` (the builder), `claude_entries`, `openai_entries`, `claude_client_from` and `openai_client_from` (one private reader of a key variable), `standby_entries(notices, models=PAID_MODELS)`, `catalogue_bot_ids`, `built_in_bots`; the catalogue is the ladder, the variants, Claude's bots, then ChatGPT's.
- **C004-OPERATOR** (`bots_cli.py`): the `llm` command's texts say "the paid models (Claude and ChatGPT)"; `llm status` says when `BG_OPENAI_KILL_SWITCH` is on in its environment.

## Testing Strategy

- **U001-MODELS**: ids, names, models priced, one bot for each `gpt-` row of the price table, the call bounds.
- **U002-SETTINGS**: defaults and variables, a bad value refused by name.
- **U003-GUARD**: the provider's switch refuses alone; the sibling shares the live switch and the budget.
- **I001-CATALOGUE**: with a fake client, both, one or none of the providers; ids, rungs, difficulties, `comment`, the seeded users.
- **I002-MATCHES**: a whole match against a fake GPT: a record per call with provider `openai`, stored comments and the replay, the live switch, `BG_OPENAI_KILL_SWITCH`, a spent budget shared with Claude, the deadline, a restart, a stand-in.
- **I003-REST**: `GET /api/v1/bots` and `POST /api/v1/matches` with a difficulty, one paid match at a time across providers.
- **I004-CREATE-APP**: the environment's key builds the real SDK client without a call; the key never appears.
- **K001-CHECKS**: `nice -n 10 make check`, the server suite with `BG_TEST_DATABASE_URL`, `make docs`, `pre-commit`.

## Risk Assessment

- **R001-UNTESTED-LIVE**: the real SDK call is covered only by BG-82's fake-transport tests; the live game is the owner's step.
- **R002-PRICE-DRIFT**: a model's price can change: `PRICES_DATED` says when they were read.

## Open Questions

Every question is decided.

### Q001-THE-BOTS

**Decision:** two bots, one for each OpenAI model of BG-82's price table, after the Claude bots, weakest first: `bot-gpt-6-luna`, "GPT-6 Luna", and `bot-gpt-6-3-astra`, "GPT-6.3 Astra". Each has the three difficulties, with the settings' default.
**Rationale:** the arena's names (`gpt-6-luna`, `gpt-6-3-astra`) with `bot-` are the ids the ladder and Claude use; the price table is the list of models whose calls can be costed, and the arena refuses any other.

### Q002-KILL-SWITCHES

**Decision:** the live switch (`backgammon-bots llm off`) stays one switch for every paid model, with `BG_CLAUDE_KILL_SWITCH` as its initial value, as BG-65 fixed it. `BG_OPENAI_KILL_SWITCH=true` is ChatGPT's own, fixed at start-up: it hides the ChatGPT bots and hands a running ChatGPT match to the heuristic bot, with the "switched off by the operator" notice, and leaves Claude alone.
**Rationale:** BG-82's arena reads each provider's switch for that provider only, and the owner may want ChatGPT off (no credit) while Claude plays; changing what `BG_CLAUDE_KILL_SWITCH` means would surprise a running deployment.

### Q003-ONE-BUDGET

**Decision:** one `DailyBudget` and one `KillSwitch`, built once and shared by both providers' guards (`LlmGuard.for_provider`). The cap is `BG_LLM_DAILY_BUDGET_USD` for all paid calls together.
**Rationale:** the owner's cap is a money limit of the day, not a provider's; ADR-014 and BG-65 built the guards provider-neutral for this.

### Q004-STAND-INS

**Decision:** the ChatGPT users are seeded whether or not the server can call OpenAI, and a server without a client stands the heuristic bot in for them (`StandbySeat`, one notice), as for Claude.
**Rationale:** a match stored while the key was set must not wait on a bot that cannot play; ids and display names never change.

### Q005-DIFFICULTY

**Decision:** `BG_OPENAI_DIFFICULTY` (`easy`, `medium`, `hard`, in any case; `medium` by default) is the difficulty of a ChatGPT match that chooses none, sent as the reasoning effort `low`, `medium` or `high`. `BG_OPENAI_MODEL` is not read by the server.
**Rationale:** as for Claude (BG-65 Q007); the server seats one bot for each model, so a generic model variable has nothing to choose.

### Q006-THE-BOUND

**Decision:** a ChatGPT call's bound is Claude's formula at the model's own price: two attempts (the call and the SDK's retry), 10,000 input tokens at the cache-write price and the 8,000-token output cap: 0.0105 dollars for Luna and 0.84 for Astra. The two ChatGPT bots are listed together while the guard lets the dearest of them start.
**Rationale:** BG-82's client retries once, as the formula's second attempt allows for; the group rule is BG-65's.

### Q007-THE-CLIENT

**Decision:** `openai_client_from(environ)` mirrors `claude_client_from`: it returns the SDK client when `BG_OPENAI_API_KEY` holds something and the extra is installed, and logs a key without the extra, by the variable's name.
**Rationale:** the same seam, so that tests pass a fake `LlmClient` to `build_application(openai_client=...)`.

### Q008-THE-RECORD

**Decision:** `usage_of` takes the provider of the call it records (a required keyword); each entry passes its model's.
**Rationale:** a default of `anthropic` would label a ChatGPT call wrongly the day someone forgets.

### Q009-COMPOSE

**Decision:** `compose.yaml` passes `BG_OPENAI_API_KEY`, `BG_OPENAI_KILL_SWITCH` and `BG_OPENAI_DIFFICULTY` as text, empty when unset; `compose.e2e.yaml` pins `BG_OPENAI_API_KEY` empty so that a key on the host never reaches the browser suites. The image already installs the `llm` extra, which holds both SDKs (`uv.lock`), so the Dockerfile changes only its comment.
**Rationale:** the e2e suites expect exactly the bots of the fake Anthropic endpoint.

### Q010-NO-NEW-E2E

**Decision:** BG-72's fake endpoint is not extended to OpenAI. The server-level tests drive whole matches through the real composition root with a fake client, and the Commentary panel reads the catalogue's `commentary` field, not a provider.
**Rationale:** the browser suites need Docker; nothing in the pages knows a provider.

### Q011-API-TEXT

**Decision:** the REST descriptions that said "the Claude bots" or "a match against Claude" now say "the paid bots (Claude and ChatGPT)" and "a match against a paid bot"; `make gen-types` regenerates the contract and the TypeScript client.
**Rationale:** the limit of BG-65 (Q012) counts every `metered` bot, so the text must not name one provider.

## Results

- **Catalogue:** `bot-gpt-6-luna` and `bot-gpt-6-3-astra` after the Claude bots, rungs 15 and 16 with both providers (12 and 13 with ChatGPT alone), `easy`, `medium`, `hard`, `commentary: comment`; users seeded with or without a key (the start-up message counts 16 added bots).
- **Guards:** one `KillSwitch` and one `DailyBudget` behind both providers' guards (`LlmGuard.for_provider`); `BG_OPENAI_KILL_SWITCH` is ChatGPT's own; the tests show Claude's spend hiding ChatGPT and the other way round.
- **Departures from the plan:** the arena path got a test beside the match ones (ChatGPT against Claude, and the paid-exhibition limit); `llm status` says when `BG_OPENAI_KILL_SWITCH` is on; `Settings` gained `BG_OPENAI_DIFFICULTY`, which the ticket did not name, because a ChatGPT match needs its own default level.
- **Open for the owner:** credit on the OpenAI account, then S008. BG-82's system prompt still opens "You are the Claude opponent" for both providers; the models answer to it, but the wording is BG-82's to change, outside this ticket.
- **Numbers:** see the plan's section 7.
