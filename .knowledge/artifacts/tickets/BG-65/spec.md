# Spec: Claude in the product: seat, live kill switch, daily budget and usage

**File:** `.knowledge/artifacts/tickets/BG-65/spec.md`
**Task ID:** BG-65
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-65-claude-in-product`, uncommitted, rebased on
BG-82's merge f3f9968; Q001 and Q002 carry the owner's decisions of 2026-12-25)

---

## Overview

- **Summary.** Seat Claude on the server, as three catalogue bots, one per model, and guard
  what they cost (FR-306, FR-307, US-16, US-27, ADR-014):
  - the composition root builds the Claude agents only with the `[llm]` extra and an API key;
  - a live kill switch, flipped from the command line, and a daily spend cap in US dollars,
    fed by a usage record of every call, hide Claude and make running matches fall back;
  - a seat deadline, a difficulty per match, and one Claude match in progress per player.
- **Problem.** BG-34 built the agent and its seams (`available`, `ClaudeCall`, the kill switch
  read at every decision) and BG-63 the catalogue, but nothing seats Claude in the server,
  nothing counts what its calls cost, and the switch needs a restart.
- **Goals.** Guards that bound the bill whatever the number of guests; a feature that is
  complete and hidden without a key; seats per match and model, so that Claude models can
  later play each other (BG-67); one budget for every paid model (the ChatGPT player follows).

## Success Criteria

- **S001-WIRING**: with the extra and `BG_ANTHROPIC_API_KEY`, `GET /api/v1/bots` lists
  Claude Haiku 5.5, Claude Sonnet 5.5 and Claude Opus 5.5 after the ladder; without either,
  nothing about Claude appears and its ids are unknown (AC 1, 2).
- **S002-SWITCH**: `backgammon-bots llm off` hides Claude within five seconds and the next
  decision of a running Claude match is the heuristic bot's; `llm on` brings it back;
  `BG_CLAUDE_KILL_SWITCH` is the initial value (AC 3).
- **S003-USAGE**: every call's record is stored in `llm_usage` off the decision's path, with
  its cost; `backgammon-bots llm clean-up` applies the retention (AC 4).
- **S004-BUDGET**: once a call would take the UTC day's spend past `BG_LLM_DAILY_BUDGET_USD`
  (100 by default), Claude is hidden, no Claude match starts, and running matches fall back
  at their next decision, until the next UTC day (AC 5).
- **S005-DIFFICULTY**: a match's difficulty is stored with its seats and survives a restart
  (AC 6).
- **S006-DEADLINE**: past `BG_LLM_DEADLINE` seconds the heuristic bot plays and the call is
  dropped (AC 7).
- **S007-LIMIT**: one Claude match in progress per guest or outside bot (AC 8).
- **S008-NOTICE**: a seat that falls back for the switch or the budget emits one notice
  (AC 9).
- **S009-VALIDATED**: tests with fake clients and a manual clock only; `make check` (the
  PostgreSQL tests skip without Docker), `make docs`, `pre-commit` on the changed files; one
  recorded smoke call per model, under $1 in all (AC 10).

## Requirements Analysis

**Functional Requirements**

- **F001-PRICING**: BG-82's `backgammon_ai.llm.pricing` prices every call (`ModelPrice`,
  `PRICES`, `cost_usd`, `call_cost`); the agent's `LlmCall.cost_usd` carries the cost (Q006).
- **F002-CATALOGUE**: a catalogue bot says which difficulties it offers, its default one,
  whether its calls are metered, and whether it is hidden while unavailable; the catalogue
  lists a hidden bot only while it is available, and still finds it (Q004).
- **F003-SEATING**: `MatchSessions` asks a `BotSeating` port for each seat's agent, with
  the match's id and the seat's difficulty; a fixed map of agents is one seating (Q005).
- **F004-DIFFICULTY**: `CreateMatchRequest.difficulty` (optional); `Seats` and the
  `matches` row hold a difficulty per side; `StartMatch` stores the chosen one, or the bot's
  default, for a bot with levels (Q007).
- **F005-GUARDS**: the application's `KillSwitch` (live, cached five seconds),
  `DailyBudget` (spend per UTC day, reservations for calls in flight), `LlmGuard` and
  `UsageRecorder` (the day's spend at once, the store off the decision's path) (Q002, Q003).
- **F006-SEAT**: `MeteredSeat`, the provider-neutral seat of a paid model: it refreshes the
  guard, builds the agent of each decision with a gate that BG-82's `before_call` runs just
  before the call, and handles the deadline, the fallback, the notice and a record for a
  dropped call (Q008, Q009).
- **F007-STORES**: `LlmUsageStore` and `OperatorSettingsStore` ports, in memory and in
  PostgreSQL; migration 0006 (`operator_settings`, `llm_usage`, the difficulty columns).
- **F008-OPERATOR**: `backgammon-bots llm on|off|status|clean-up` over the use cases
  `SetLlmSwitch`, `ReadLlmStatus` and `CleanUpLlmUsage` (Q010, Q011).
- **F009-WIRING**: `main.py` builds the Claude entries (the only server module that imports
  `backgammon_ai.llm`), seeds their users always, and stands them in for the heuristic bot
  when Claude is not configured (Q004); the settings; `compose.yaml` passes them; the image
  installs the server's `llm` extra (Q013).

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-014's contract: only `backgammon_server.main` and the arena's
  registry import `backgammon_ai.llm`; the application imports no policy (import-linter).
- **N002-SECRETS**: the key is read by `client_from_environ` only, never logged, never in a
  response, a setting or an error; the smoke run reads it from `.env` in code.
- **N003-NEVER-STALL**: no guard, store or record failure can stall a seat: each ends in the
  heuristic bot's decision, and the budget fails closed.
- **N004-COVERAGE**: every new module at 100% line and branch coverage, except the
  PostgreSQL adapter's statements, which need Docker.

**Edge Cases**

- **E001-NO-EXTRA**, **E002-NO-KEY**: Claude is unknown (422 `NOT_FOUND`); a stored Claude
  match is played by the heuristic bot, with one notice.
- **E003-SWITCH-UNREADABLE**: the switch keeps its last value (the environment's at first).
- **E004-SPEND-UNREADABLE**: the budget refuses calls until the spend can be read.
- **E005-UNKNOWN-SERVED-MODEL**: a server-side fallback answered with a model without a price:
  the call is priced as the model asked, and logged.
- **E006-NO-USAGE**: a call that timed out is priced at its bound; an API error at nothing.
- **E007-CANCELLED**: a call cancelled in flight (shutdown) is recorded at its bound.
- **E008-DAY-BOUNDARY**: a call recorded after midnight UTC counts for the new day.
- **E009-RESTART**: the day's spend before the restart is read from the store, once a day.
- **E010-DIFFICULTY-FOR-A-LADDER-BOT**: ignored and not stored.

**Out of Scope**

- The picker (BG-68), the commentary that shows comments and notices (BG-66), the arena
  (BG-67), end-to-end tests against a fake endpoint (BG-72); a difficulty on the Bot API's
  request; per-session daily limits (Q012); `.github/`; Docker runs.

## Technical Approach

- **Strategy.** Test first (Y415), inside out: pricing, the application's guards and values,
  the seating and the difficulty, the stores and the migration, the seat, the wiring, the
  operator's command, the contract, the docs.
- **Provider-neutral by construction.** Everything but `main.py`'s Claude wiring names no
  provider: the guard, the budget, the usage record, the seat and the command serve the
  ChatGPT player unchanged (`provider` is a column).

### Related ADRs

- `ADR-002` (layers), `ADR-005` (one instance), `ADR-006` (generated contract), `ADR-009`
  (stores), `ADR-010` (guests only), `ADR-012` (agents and the fallback), `ADR-014` (the
  Claude opponent; §6 leaves the budget, the live switch and the per-session limit to M5).

### Code Quality Considerations (Coding Standards IDs)

- Y103, Y104 (ports and injection), PY102 (ports are protocols), PY107 (`CallOutcome`),
  PY301 (frozen values), PY500, PY507, PY510, PZ113 (the stores' methods are all async; the
  seating's all sync), Z200, Z304 (E001 to E010).

## Detailed Component Design

- **C001-PRICING** (`backend/ai/.../llm/pricing.py`, BG-82's): list prices in USD per
  million tokens, read on 2026-12-25 from the repository's Claude API reference: Opus 5.5 4
  and 20, Sonnet 5.5 2 and 10, Haiku 5.5 0.10 and 0.50; cache reads 0.05 of the input (Opus,
  Sonnet) and 0.1 (Haiku); five-minute cache writes 1.25 times the input.
- **C002-APPLICATION**:
  - `catalogue.py`: `DIFFICULTIES`; `CatalogueBot.difficulties`, `.default_difficulty`,
    `.metered`; `SeatOptions.match_id`; `BotSeating`, `FixedSeating`;
  - `llm_usage.py`: `TokenCounts`, `LlmUsage`, `UsageTotal`, `OperatorSetting`,
    `CallOutcome`; `llm_guards.py`: `KillSwitch`, `DailyBudget`, `Reservation`, `LlmGuard`
    (an async `refresh`, a sync `permit`), `UsageRecorder`, `FallbackNotice`;
    `operator_llm.py`: `SetLlmSwitch`, `ReadLlmStatus`, `LlmStatus`, `CleanUpLlmUsage`;
  - `matches.py`: `Seats.white_difficulty`, `.black_difficulty`, `difficulty(side)`;
  - `start_match.py`, `start_bot_match.py`: the difficulty, the metered limit;
  - `ports.py`: `LlmUsageStore`, `OperatorSettingsStore`.
- **C003-INFRASTRUCTURE**: `catalogue.py` (`CatalogueEntry` fields, hidden entries,
  `CatalogueSeating`); `llm.py` (`LlmModel`, `CLAUDE_MODELS`, `MeteredSeat`,
  `StandbySeat`); `memory.py` and `postgres/operator_stores.py` (the stores); `tables.py`,
  `rows.py`, migration `0006_llm_guards.py`; `settings.py`.
- **C004-WIRING** (`main.py`): `claude_client_from(environ)`, `claude_entries(...)`,
  `standby_entries(...)`, `usage_of` (an `LlmCall` to an `LlmUsage`), `call_bound`;
  `Application` gains the guard and the recorder; `build_operator` gains the three use cases;
  `shutdown_application` waits for the records.
- **C005-CLI** (`bots_cli.py`): the `llm` command.

**Public interfaces**

| Change | Where |
|---|---|
| `CreateMatchRequest.difficulty`: `easy`, `medium`, `hard` or absent | `POST /api/v1/matches` |
| `CatalogueBot.difficulties` (empty for the ladder), `CatalogueBot.default_difficulty` (null for the ladder) | `GET /api/v1/bots` |
| `409 LIMIT_REACHED` also when the player has a Claude match in progress | `POST /api/v1/matches`, `POST /api/v1/bot/matches` |

```json
{"id": "bot-claude-opus-5-5", "display_name": "Claude Opus 5.5",
 "summary": "...", "rung": 10, "available": true, "rating": null,
 "difficulties": ["easy", "medium", "hard"], "default_difficulty": "medium"}
```

## Data Model

- **M001-OPERATOR-SETTINGS**: `operator_settings(key text primary key, value text, updated_at
  timestamptz)`; the switch is the key `llm_kill_switch`, `true` or `false`.
- **M002-LLM-USAGE**: `llm_usage(id bigint identity, recorded_at timestamptz, match_id text
  null, provider text, model text, effort text null, input_tokens, output_tokens,
  cache_write_tokens, cache_read_tokens integer null, cost_usd numeric(12,6), outcome text,
  latency_ms integer null)`;
  index `ix_llm_usage_recorded_at`, for the day's sum and the clean-up. No foreign key: a
  record outlives a deleted match (BG-67's retention).
- **M003-DIFFICULTY**: `matches.white_difficulty`, `matches.black_difficulty`, text, null for
  a seat without levels; a check keeps them to the three values.

## Testing Strategy

- **U001-PRICING**: each price, the cost of every kind of token, an unknown model.
- **U002-GUARDS**: the switch (initial value, the store's value, the cache, a failing store);
  the budget (the day boundary with a manual clock, the spend before the start, reservations,
  "would exceed", a failing store); the guard in every combination of switch and budget; the
  recorder (the day's spend at once, the store later, a failing write, `close`).
- **U003-SEATING**: `FixedSeating`, `CatalogueSeating`; `MatchSessions` builds a seat per
  match with its difficulty and id.
- **U004-DIFFICULTY**: the start stores it (chosen, default, ignored), a restart restores it;
  the metered limit for guests and outside bots.
- **U005-STORES**: the contract of both stores, on both backends; migration 0006 as SQL.
- **U006-SEAT**: `MeteredSeat`: no guard for a forced or non-play decision, the call, the
  switch, the budget, the deadline, a cancelled call, a failing guard, a failing agent, one
  notice, the standby seat.
- **I001-WIRING**: with a fake client: the three entries, their users, availability; a match
  against Claude through the sessions with a usage row per call; the switch flipped mid-match;
  the budget spent mid-match; a restart that keeps the difficulty; without a client, nothing
  listed and a stored match played by the heuristic bot.
- **I002-REST**: `GET /bots` with and without Claude; `POST /matches` with a difficulty; the
  limit; the switch and the budget refusing a start with `BOT_UNAVAILABLE`.
- **I003-CLI**: `llm on`, `off`, `status`, `clean-up` on an in-memory operator; refusal
  without a database.
- **M001-SMOKE**: one real decision per model through the seat, the key read from `.env` by
  code; model, latency, tokens and cost recorded in the session's scratchpad.

## Risk Assessment

- **R001-ONE-VISITOR**: one visitor can spend a day's budget (ADR-010's price); the budget and
  the one-match limit bound it.
- **R002-PRICES**: list prices change; one module holds them, dated, and the usage table keeps
  the tokens, so a cost can be recomputed.
- **R003-SLOW-HARD**: Opus at `hard` may pass the deadline on long positions; the deadline is a
  setting, and the usage table records each call's outcome.

## Open Questions

Every question is decided for this ticket.

### Q001-THREE-BOTS
**Decision (owner, 2026-12-25):** one catalogue bot per model: `bot-claude-haiku-5-5`,
`bot-claude-sonnet-5-5`, `bot-claude-opus-5-5` (Claude Haiku 5.5, Sonnet 5.5, Opus 5.5),
after the ladder, in that order (presumed weakest first; Claude is not on the measured
ladder and has no rating). Each offers easy, medium and hard (effort low, medium, high);
`BG_CLAUDE_DIFFICULTY` is the default. `BG_CLAUDE_MODEL` stays the arena's `claude` bot's.

### Q002-BUDGET-IN-DOLLARS
**Decision (owner):** the cap is money, "€100 a day max", shared by every paid model:
`BG_LLM_DAILY_BUDGET_USD`, 100 by default (US dollars, the unit of the price lists; $100
stays within €100), per UTC day. A call may start only if the day's spend, plus the bounds
of the calls in flight, plus its own bound stays within the cap; so the cap is never passed.
`0` turns Claude off. Claude is listed while the largest model's bound fits, so the three
appear and disappear together. The ticket's token count becomes a cost (tokens times list
price), which refines ADR-014 §6 ("calls or tokens"); the usage table keeps the tokens.
**Rationale:** the owner budgets money, and models differ forty-fold in price.

### Q003-SPEND-TALLY
**Decision:** one server process (ADR-005) keeps the tally: the rows written before it
started are summed from the store once per UTC day, and every call it makes is added in
memory when it is recorded, before its row is written. A bound is reserved for each call in
flight: the output cap of 8,000 tokens and 10,000 input tokens priced at the dearer of input
and cache write, times two attempts (the refusal fallback). Opus: $0.40.

### Q004-HIDDEN-AND-UNKNOWN
**Decision:** configured but unavailable (switch, budget): left out of the list, found by
`find`, refused with 409 `BOT_UNAVAILABLE`, which BG-68 maps to "no longer available".
Not configured (no extra, or no key): not in the catalogue, so 422 `NOT_FOUND`, as the
ticket's "the bot does not exist" asks. Its users are seeded all the same, and its seats
stand in with the heuristic bot (and one notice), so that a stored Claude match never waits
on a bot that cannot play.

### Q005-SEATING
**Decision:** `MatchSessions` takes a `BotSeating` (a mapping of agents still works, as
`FixedSeating`). The catalogue's seating builds a new agent for every seat of every session,
with `SeatOptions(difficulty, match_id)`: the ladder's factories ignore both; Claude's
records name the match. The seat factory keeps BG-63's signature.

### Q006-PRICING-MODULE
**Decision:** BG-82's `backgammon_ai.llm.pricing`, merged before this ticket, is the one
price table; the agent prices each call (`LlmCall.cost_usd`, as the model that answered,
or as the model asked when the other has no price), and the server records that cost. The
server's own bound of a call uses `cost_usd` too.

### Q007-DIFFICULTY-STORAGE
**Decision:** two nullable columns on `matches`, one per side, so that two Claude seats of
one match (BG-67) each keep theirs. The start stores the chosen difficulty, or the bot's
default, for a bot with levels; a match's difficulty never changes afterwards. A seat whose
row has none (a match set up by the operator) plays at the default of the moment.

### Q008-DEADLINE
**Decision:** `BG_LLM_DEADLINE`, 45 seconds by default. The smoke run (M001) measured one
decision per model at `medium`: 1.9 s (Opus), 2.3 s (Haiku), 2.9 s (Sonnet). 45 s leaves
room for `hard` and long positions, and cuts a stuck call well before BG-34's worst case of
about two minutes. Past it, the call is cancelled, the heuristic bot plays, and the call is
recorded with outcome `deadline` at its bound, since a cancelled request may still be
billed.

### Q009-NOTICE
**Decision:** the seat emits a `FallbackNotice` (match, bot, `switched_off`,
`budget_spent` or `not_configured`) the first time the guard refuses it, and again only
after Claude has played since. The composition root logs it; BG-66 shows it.

### Q010-COMMAND
**Decision:** `backgammon-bots llm off` (the kill switch on: no paid model plays), `llm on`,
`llm status` (the switch and when it was set, today's spend by model, the cap of this
environment) and `llm clean-up`. One switch for every paid model: it is an emergency brake,
like the budget it shares. The key is `llm_kill_switch` in `operator_settings`.
**Impact:** the ChatGPT ticket reuses the command; `BG_CLAUDE_KILL_SWITCH` stays the initial
value, for all paid models.

### Q011-RETENTION
**Decision (PRD DATA-09, OQ-06):** 90 days, `BG_LLM_USAGE_RETENTION_DAYS`: the current and the
previous billing month, with a margin. `backgammon-bots llm clean-up` removes older rows.

### Q012-LIMITS
**Decision:** a guest, or an outside bot, has at most one Claude match in progress (unfinished
and written within the hour, as BG-63's limit counts), across the three models; no
per-session daily limit: a guest makes a new session for free (BG-52), so it would bound
nothing that the budget does not.

### Q013-IMAGE
**Decision:** the server gains an `llm` extra (`backgammon-ai[llm]`), which the image
installs, so that the key Compose passes can be used; without a key nothing changes. No
version changes in `uv.lock`: the SDK is BG-34's.

### Q014-EVERY-KEY-SENT
**Decision:** the protocol's rule holds (BG-19 Q002: every key is present, with no default,
so FastAPI's schemas and the protocol's agree): `CreateMatchRequest.difficulty` is sent
always, `null` for the bot's default, and `CatalogueBot.difficulties` and
`default_difficulty` are always written (`[]` and `null` for the ladder). The frontend
sends `difficulty: null` until BG-68 lets the guest choose.

### Q015-GATE
**Decision (coordinator, after BG-82's merge):** the money cap uses the agent's
`before_call` gate. The gate is synchronous, so the seat first refreshes the guard
asynchronously (the switch if stale, the day's spend once a day), then the gate reserves
the call's bound, or raises a refusal that the seat turns into the heuristic bot's play and
a notice. The agent is built per decision, so each gate's reservation is the decision's own.
