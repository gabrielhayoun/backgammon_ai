# Spec: Claude agent with fake-client tests

**File:** `.knowledge/artifacts/tickets/BG-34/spec.md`
**Task ID:** BG-34
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Add the in-app Claude opponent as an `Agent` in a new package, `backgammon_ai.llm`, behind the optional `[llm]` extra of `backgammon-ai`. For each play decision with a real choice it makes one Messages API call, asking Claude to choose among the numbered legal plays and to add a one-line comment, and it falls back to the heuristic bot whenever Claude cannot answer with a legal play. In M2 it is tested only with fakes, through its unit tests and an arena run; it reaches players in M5.
  - **The call.** One structured-output call per decision: the reply is `{play_id, comment}`, the plays are numbered in the prompt, and `play_id` is range-checked in code. No forced `tool_choice`.
  - **The prompt.** A frozen system prompt, cached, and a per-decision message that holds game state only: the score and the cube, both sides' checkers, the dice and the numbered plays. It asks for a one-line comment, never for reasoning.
  - **The settings.** `claude-opus-5-5` by default, changeable; the effort comes from a difficulty and is always sent; adaptive thinking; the server-side refusal fallback on; a 60 s timeout with one retry; the key read from `BG_ANTHROPIC_API_KEY` by whoever builds the client.
  - **The fallbacks.** The heuristic bot decides on a refusal, a `max_tokens` stop, an invalid or out-of-range answer, a timeout after the retry and any API error, and while the agent is unavailable (no key, or the kill switch on).
  - **Cube and resignations** are delegated to the heuristic bot's baseline cube rule and to the resignation rule every policy bot shares; Claude is asked only for plays (ADR-014).
  - **Accounting.** Every call yields a small record, with its token usage and its outcome, that the caller can read: M5's global budget is fed from it.
- **Problem.**
  - FR-306 and INT-01 ask for a Claude opponent whose every failure ends in a legal heuristic move (FR-303), tested without spending money (UAT-14: "every failure branch plays the heuristic move; forced moves make no call").
  - The blueprint leaves an open question for this ticket: does Claude decide cube and resignation questions, or does the heuristic bot?
  - The package's import contract forbids the Anthropic SDK everywhere in `backgammon_ai`; BG-20 planned to narrow it to `backgammon_ai.llm`.
  - **Scope change (2026-12-24, from the owner):** the product has no online play between people and no user accounts: everyone is a guest. The plan's guard "registered users only" therefore cannot exist. Cost is bounded instead by availability (the key and a kill switch), an operator's global budget across all guests, and optionally a per-guest-session rate limit, the last two built in M5 (Q015).
- **Goals.**
  - A legal decision for every request, whatever Claude, the network or the SDK does.
  - No API call where none is needed: forced moves, cube and resignation decisions, an unavailable agent.
  - Spend that is bounded and measurable: a cap on each call's output, a kill switch, and a usage record per call.
  - Tests that never reach the network, and that cover every branch.

## Success Criteria

- **S001-AGENT-IN-THE-EXTRA**: `ClaudeAgent` implements `Agent` in `backgammon_ai.llm`; the Anthropic SDK is installed by the `[llm]` extra only, and only `backgammon_ai.llm` imports it (its SDK adapter, precisely); the agent takes an injected client, and the tests use fakes (AC 1).
- **S002-ONE-STRUCTURED-CALL**: one Messages API call per play decision with a real choice, with the structured output `{play_id, comment}`, the plays numbered in the prompt, `play_id` range-checked in code, and no forced `tool_choice` (AC 2).
- **S003-SETTINGS**: the model is `claude-opus-5-5` by default and changeable; the effort is mapped from the difficulty and always sent; the server-side refusal fallback is on; calls time out after 60 s with one retry; the key comes from `BG_ANTHROPIC_API_KEY`, read by the code that builds the client (AC 3).
- **S004-PROMPT**: forced moves make no call; the system prompt is cached; the prompt asks for a one-line comment, never for reasoning, and contains game state only (AC 4).
- **S005-FALLBACKS**: the heuristic policy decides on a refusal, a `max_tokens` stop, an invalid or out-of-range answer, a timeout after the retry and any API error; each branch has a test with a fake client (AC 5).
- **S006-AVAILABILITY**: without an API key, or with the kill switch on, the agent reports itself unavailable, so the product can hide it (AC 6).
- **S007-ARENA**: `backgammon-arena claude heuristic` runs in the test suite with a fake client, and locally with a real key when the owner chooses (AC 7).
- **S008-CUBE-AND-RESIGNATIONS**: cube and resignation decisions follow ADR-014: the heuristic bot's baseline cube rule and the shared resignation rule, with no call (AC 8).
- **S009-ADR**: ADR-014, Claude opponent and cost controls, is written and accepted, for a guests-only product (AC 9, Q015).
- **S010-ACCOUNTING**: each call's token usage and outcome reach the caller in a small record (implementation note: "record token usage per call").
- **S011-QUALITY-GATES**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass; the backend stays at least 90% covered, the engine at 100%, and the AI package at 100%; no test reaches the network (DoD).
- **S012-DOCUMENTED**: reST docstrings everywhere; a new page of the "AI players" chapter; the bot ladder, the chapter index, the master index, the AI README, `AGENTS.md` and the ADR list follow (DoD, Q016).

## Requirements Analysis

**Functional Requirements**

- **F001-LLM-EXTRA**: `backend/ai/pyproject.toml` declares `[project.optional-dependencies] llm = ["anthropic>=2.19.0,<2.20"]`; the package's required dependencies stay the engine alone. The development environment installs the extra, so the default `uv sync` (and CI's `uv sync --locked`) has the SDK (Q011).
- **F002-SETTINGS**: `ClaudeSettings` (M001) holds the model, the difficulty, the kill switch and the output cap; `Difficulty` maps easy, medium and hard to the efforts `low`, `medium` and `high` (L001). `ClaudeSettings.from_environ(environ)` reads `BG_CLAUDE_MODEL`, `BG_CLAUDE_DIFFICULTY` and `BG_CLAUDE_KILL_SWITCH`; unset and empty variables take the defaults, and an invalid value raises `InvalidConfigurationError` naming the variable (Q004).
- **F003-SYSTEM-PROMPT**: `SYSTEM_PROMPT` is a constant: it explains how positions and plays are written, what to optimise, and the answer: the JSON object, with a one-line comment for the opponent that never explains how the play was chosen. It is long enough to be cached (Q002).
- **F004-DECISION-MESSAGE**: `decision_message(request)` writes a play request as text: the game (money or match, the score, the Crawford rule), the cube, both sides' checkers in the mover's numbering with the bar, the borne-off checkers and the pip counts, the dice, and the legal plays, one per line, as `id: notation`, numbered from 0 in the order of `request.plays` (L002). It holds game state only. Any other request raises `InvalidRequestError`.
- **F005-REPLY-SCHEMA**: `reply_schema()` returns the JSON schema of the answer: an object with an integer `play_id` and a string `comment`, both required, and no other property (Q003).
- **F006-READ-CHOICE**: `read_choice(text)` reads the answer's text as a `Choice` (M005): a JSON object with exactly `play_id`, an integer that is not a boolean, and `comment`, a string. The comment is kept on one line and cut to 200 characters (L003). Anything else raises `InvalidReplyError`.
- **F007-CLIENT-PORT**: `ClaudeClient` is the agent's port: `async ask(request: ClaudeRequest) -> ClaudeReply` (A006, M002 to M004). It raises `ClaudeTimeoutError` when the call timed out after the client's retry, and `ClaudeCallError` for any other failure.
- **F008-ANTHROPIC-CLIENT**: `AnthropicClaudeClient` implements the port on the SDK's `AsyncAnthropic`, with one `client.beta.messages.create` call per request (L004). `anthropic_client(api_key)` builds it with a 60 s timeout and one retry. It caches the system prompt, sends the effort and the schema in `output_config`, asks for adaptive thinking, and turns on the server-side refusal fallback (`fallbacks="default"` under the `server-side-fallback-2026-07-01` beta). It reads the answer by block type, after any fallback switch, and sums the tokens of every attempt (L005).
- **F009-AGENT**: `ClaudeAgent(client, *, settings, fallback, on_call=None)` implements `Agent.decide` by L006:
  - a forced decision is returned at once, with no call;
  - a cube or resignation decision is the fallback policy's, through `policy_decision`, with no call (Q010);
  - an unavailable agent's play is the fallback's, with no call and a warning;
  - otherwise one call; Claude's play stands when the answer is complete, valid and in range, and the fallback's play is returned on every failure (F010).
- **F010-FALLBACKS**: each failure has a reason, `FallbackReason` (M007): `REFUSAL` (`stop_reason` is `refusal`, after the server-side fallback too), `MAX_TOKENS`, `INVALID_REPLY` (another stop reason, or an answer `read_choice` refuses), `OUT_OF_RANGE` (a `play_id` that names none of the plays), `TIMEOUT` and `API_ERROR`. The agent logs a warning that names the reason and nothing of the prompt (Q007).
- **F011-AVAILABILITY**: `ClaudeAgent.availability` is `SWITCHED_OFF` while the kill switch is on, `NO_API_KEY` without a client, and `AVAILABLE` otherwise; `available` says whether it is `AVAILABLE`. It is read at every decision (Q008).
- **F012-USAGE-RECORDS**: after every call, the agent passes a `ClaudeCall` (M006) to `on_call`: the model that answered (the one asked when nothing came back), the effort, the token usage (`None` when nothing came back), and either Claude's play and comment or the fallback's reason (Q009).
- **F013-FROM-THE-ENVIRONMENT**: `client_from_environ(environ)` reads `BG_ANTHROPIC_API_KEY` and returns an `AnthropicClaudeClient`, or `None` when the key is unset or blank. `claude_agent_from_environ(environ, *, on_call=None)` builds a `ClaudeAgent` from it, with `ClaudeSettings.from_environ(environ)` and `HeuristicPolicy()` as the fallback. The agent itself never reads the environment.
- **F014-ARENA-ENTRY**: `REGISTRY` gains `AgentBot(name="claude", ...)` after `pubeval` when the `anthropic` package can be found; its `build` imports `backgammon_ai.llm` when it runs, builds the agent from `os.environ`, and raises `InvalidConfigurationError` when it is unavailable. The command line prints that error and exits with status 2 (Q012).
- **F015-IMPORT-CONTRACTS**: the "no Anthropic SDK" rule of the AI package becomes: only `backgammon_ai.llm` imports `anthropic`, and within it only `backgammon_ai.llm.anthropic_client`; and only the arena's registry imports `backgammon_ai.llm` (Q013).
- **F016-EXPORTS-AND-ERRORS**: `backgammon_ai.llm` exports the public names of its modules; the package root does not re-export them. The errors form a branch of `AiError` rooted in `ClaudeError` (M008).
- **F017-DOCS**: `.knowledge/03-ai/07-claude.md`, ADR-014, and the listed updates (Q016).

**Non-Functional Requirements**

- **N001-ALWAYS-LEGAL**: every decision the agent returns is allowed by its request, whatever the client returns or raises (`ClaudeError`s); a property test checks it with answers in and out of range.
- **N002-NO-NETWORK-IN-TESTS**: no test calls the Anthropic API. Unit tests use an in-memory `ClaudeClient`; the adapter's tests give the real SDK client a fake transport (`httpx2.MockTransport`). A conftest removes `BG_ANTHROPIC_API_KEY` from every AI test's environment and points the SDK at a local port nothing listens on, so a mistake fails fast instead of spending (Q014).
- **N003-NO-SECRETS-OUT**: the key is read once, by `client_from_environ`, and passed to the SDK; it is never stored in settings, logged, printed or written; logs hold the reason of a fallback, the model, the play's number and token counts, never the prompt.
- **N004-BOUNDED-LATENCY**: a call waits at most 60 s per attempt, with one retry, so about two minutes plus the SDK's backoff in the worst case; then the heuristic bot decides in a fraction of a millisecond (BG-32). The agent adds no deadline of its own (Q005).
- **N005-BOUNDED-SPEND**: each call's output is capped (`max_tokens`, 8,000); calls are made only for real play choices; the kill switch and a missing key stop them; the usage records measure the rest (Q015).
- **N006-CACHE-FRIENDLY**: the system prompt is a frozen constant, never interpolated, sent first with a cache breakpoint; the per-decision message follows it; the effort and thinking settings are fixed per agent, so they never invalidate the cache between decisions.
- **N007-TYPES-AND-VALUES**: mypy `--strict` with no `Any` in signatures; value objects are frozen, slotted, keyword-only dataclasses (PY301, PY319); closed sets are enums or `Literal`s (PY107); constants are `Final` (PY108).
- **N008-COVERAGE**: the AI package stays at 100% line and branch coverage; the backend at least 90%; the engine at 100%.
- **N009-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples where they help (Y413).
- **N010-YOUNG-RELEASES**: every package added to `uv.lock` was released at least 14 days before 2026-12-24 (by 2026-12-10, so the rule holds by the hour as well as by the date); younger releases are held back by bounds (Q011).

**Dependencies**

- **D001-AI-CONTRACTS** (BG-20): `Agent`, `DecisionRequest`, `Decision`, `Action`, `DecisionKind`, `forced_decision`, `policy_decision`, `Policy`, `AiError`, `InvalidConfigurationError`, `InvalidRequestError`.
- **D002-HEURISTIC** (BG-32): `HeuristicPolicy`, every fallback and the cube delegate; its cube methods are the baseline rule of `policies/cube_baseline.py`.
- **D003-ARENA** (BG-31): `REGISTRY`, `Registry`, `AgentBot`, `main`; `AgentSeat` runs every decision of a run on one event loop, with no deadline.
- **D004-NOTATION** (BG-31): `play_notation`, which writes the numbered plays.
- **D005-ENGINE**: `Board`, `Side`, `Dice`, `Cube`, `MatchSettings`, `MatchState`, `Score`, `CrawfordStatus`, `PlayId`, `BAR`, `OFF`, `POINTS`, `opposite`, `pip_count`; in tests, the engine tests' `strategies`.
- **D006-ANTHROPIC-SDK**: `anthropic` 2.19.0 from PyPI, released 2026-12-09, through the `[llm]` extra; its bindings were confirmed with the `claude-api` skill and the installed package (Q001, Q011).
- **D007-PARALLEL-TICKETS**: BG-26 works in `frontend/`, BG-35 in `backend/server/infrastructure/` (and adds ADR-009 and `.env.example` in M3), BG-47 in `backend/ai/` (a `search` area and an evaluator contract, probably a new arena bot). Shared files get small, additive edits, each listed in the hand-off (Q017).
- **D008-DOWNSTREAM**: M5's bot picker, commentary panel, global budget and optional per-session rate limit build on `available`, `ClaudeCall` and `claude_agent_from_environ`.

**Edge Cases**

- **E001-FORCED**: a single legal play, an empty play, or a roll when the cube may not be turned: no call.
- **E002-CUBE-AND-RESIGN**: roll-or-double, take-or-drop and accept-or-reject requests: the fallback's decision, no call.
- **E003-REFUSAL-RESCUED**: a refusal that the server-side fallback rescues comes back as a normal answer from another model: its play stands, and the record names that model and sums both attempts' tokens.
- **E004-REFUSAL-OF-THE-CHAIN**: `stop_reason` `refusal` on the final answer: the fallback plays.
- **E005-OTHER-STOP-REASONS**: `pause_turn`, `tool_use`, `stop_sequence` and any reason other than `end_turn`, `refusal` and `max_tokens`: an invalid answer.
- **E006-EMPTY-ANSWER**: no text block, or only thinking blocks: an invalid answer.
- **E007-BOOLEAN-OR-FLOAT-ID**: `true`, `1.0` or `"3"` as `play_id`: an invalid answer.
- **E008-OUT-OF-RANGE**: `play_id` equal to the number of plays, or negative: out of range.
- **E009-LONG-OR-MULTILINE-COMMENT**: whitespace runs, line breaks included, become single spaces; a comment longer than 200 characters is cut, ending with an ellipsis; an empty comment is kept as it is.
- **E010-UNAVAILABLE-BUT-ASKED**: an unavailable agent asked anyway (the product should hide it) plays the fallback's move.
- **E011-BLANK-KEY**: a key made of spaces counts as no key.
- **E012-KILL-SWITCH-WITHOUT-KEY**: both: `SWITCHED_OFF`, the operator's decision, is reported first.
- **E013-MANY-PLAYS**: rolls with hundreds of plays are listed in full: the message grows, the call does not change.
- **E014-VARIANTS**: positions with fewer than 15 checkers a side are written the same way; nothing assumes 15.
- **E015-NO-EXTRA**: without the `anthropic` package, the arena's registry imports, lists no `claude` bot, and the rest of the package works.
- **E016-CANCELLED**: cancelling `decide` cancels the call; nothing falls back (as `PolicyAgent`).

**Out of Scope**

- Product guards and wiring (M5): the bot picker and hiding the bot, the commentary panel that shows comments, the operator's global budget, an optional per-guest-session rate limit, a live kill switch that flips without a restart, and seating Claude in the server's matches. The server is not touched (Q015).
- A live run with a real key: spend needs the owner's OK; the knowledge page says how to run it (S007).
- Asking Claude about the cube or resignations (ADR-014); Claude never offers to resign or double.
- Showing Claude's comments in the arena's terminal mode, and a usage summary in the arena's report.
- `.env.example`: BG-35 creates it in parallel, and this environment cannot write `.env*` files; the hand-off gives the lines to add (Q016).
- Streaming, message threads, batches, prompt-caching TTLs beyond the default 5 minutes, and per-message effort.
- Closing the SDK client: the arena's run ends with its process; M5's composition root closes what it opens.

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves up: settings; the prompt and the schema; reading an answer; the port and the agent with an in-memory client; the SDK adapter with a fake transport; building from the environment; then the arena entry, the import contracts, the docs and ADR-014.
- **A port between the agent and the SDK (Q001).** The agent knows `ClaudeClient`, a `Protocol` with one asynchronous method, and the values it takes and returns. `AnthropicClaudeClient` is the only module that speaks the SDK. The agent's tests use an in-memory client (Z303); the adapter's tests run the real SDK client over a fake transport, so the request that would go on the wire (the cache breakpoint, the effort, the schema, the fallback, the beta header) and the SDK's own retry are checked without a network.
- **SDK bindings**, each confirmed with the `claude-api` skill, then on the installed SDK 2.19.0 (a probe outside the repository, against a fake transport, type-checked with `mypy --strict`):
  - `anthropic.AsyncAnthropic(api_key=..., timeout=60.0, max_retries=1, http_client=...)`, and `anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler))` in tests (skill: `python/claude-api/README.md`, "Client Configuration"; `python/claude-api/sdk-upgrade.md`, Step 3);
  - `await client.beta.messages.create(model=..., max_tokens=..., system=[{"type": "text", "text": ..., "cache_control": {"type": "ephemeral"}}], messages=[{"role": "user", "content": ...}], thinking={"type": "adaptive"}, output_config={"effort": ..., "format": {"type": "json_schema", "schema": ...}}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")` (README: "Prompt Caching", "Manual Cache Control", "Extended Thinking", "Refusal Fallbacks"; `python/claude-api/tool-use.md`, "Structured Outputs", "Raw Schema"; SKILL.md, "Claude Opus 5.5" and "Thinking & Effort");
  - the answer: `message.stop_reason`, `message.stop_details.category`, `message.model`, `message.content` read by type (`anthropic.types.beta.BetaTextBlock`, and `BetaFallbackBlock` as a switch point), `message.usage` and `usage.iterations` (README: "Stop Reasons", "Structured Stop Details", "Refusal Fallbacks"; `shared/model-migration.md`, "`refusal` stop reason");
  - errors: `anthropic.APITimeoutError`, `APIStatusError` (`status_code`, `request_id`) and `APIError` (`shared/error-codes.md`, "Typed Exceptions in SDKs"; README, "Error Handling").
- **No forced `tool_choice`.** It returns a 400 on Claude Opus 5.5; structured outputs (`output_config.format`) are the documented replacement when the call exists only to get JSON back (`python/claude-api/tool-use.md`, "Tool Choice"; `shared/tool-use-concepts.md`).
- **Technology.** The Anthropic SDK through the `[llm]` extra; the standard library (`json`, `logging`, `dataclasses`, `enum`). No Pydantic, no `httpx` in `src`: the SDK's own types are read, not redefined.
- **Integration points.**
  - New: `backend/ai/src/backgammon_ai/llm/` (`__init__`, `errors`, `settings`, `prompt`, `reply`, `client`, `anthropic_client`, `agent`, `environment`), its tests and test helpers, and `backend/ai/tests/conftest.py`.
  - Changed in the AI package: `pyproject.toml`, `README.md`, `arena/registry.py`, `arena/cli.py`, and the test `test_package.py`, whose dependency check named the engine alone.
  - Shared: the root `pyproject.toml`, `uv.lock`, `AGENTS.md`; `.knowledge/03-ai/` (`07-claude.md`, `03-bot-ladder.md`, `index.md`), `.knowledge/index.md`, `.knowledge/artifacts/architecture/architecture.md` and ADR-014.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package's dependencies; the SDK only through the extra)
- `ADR-003 - Server-authoritative legal-move graph` (a bot names its play by its id among `legal_plays()`)
- `ADR-012 - Policy/Agent split and the process pool` (the `Agent` contract, the fallback on the event loop, the resignation rule)
- `ADR-014 - Claude opponent and cost controls` (new: the call, the prompt, the settings, the fallbacks, cube and resignations, and the cost controls of a guests-only product)

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y103-DEPENDENCY-INJECTION: the agent receives its client, settings, fallback and usage callback; the SDK client receives its key and transport; only `environment.py` reads the environment.
  - Y104-DEPENDENCY-INVERSION: the agent depends on the `ClaudeClient` port, not on the SDK.
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: settings, prompt, reply, port, adapter, agent and wiring each have a module.
  - Y314-MAGIC-NUMBERS: the timeout, the retry, the output cap, the comment's length and the beta name are named constants.
  - Y405-MOCKING: only the external dependency is faked, at its boundary: the Messages API, by a fake client and a fake transport; never the agent's own logic.
  - Tests: Y404-PARAMETRIZE (fallback branches, settings, answers), Y414-PROPERTY-TESTING (legal decisions, numbered plays), Y406-INTEGRATION-TESTS (arena run, end-to-end without a network), Y413-DOCTEST, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z303-OVER-MOCKING: in-memory implementations of the port, and a fake transport under the real SDK; no `unittest.mock`.
  - Z300-TESTING-IMPLEMENTATION: tests assert decisions, records, logs and the request that would be sent.
  - Z113-SPECULATIVE-GENERALITY: no budget, quota or live kill switch before M5; one difficulty knob; one output cap.
  - Z101-CIRCULAR-DEPS: `agent` imports `client`, `prompt`, `reply`, `settings` and `errors`; `anthropic_client` imports `client` and `errors`; `environment` imports both sides; nothing imports `environment` but the package's `__init__`.
- **Python:**
  - PY102-USE-PROTOCOLS: `ClaudeClient` is a `Protocol`; `ClaudeAgent` and `AnthropicClaudeClient` subclass their protocols explicitly, with `@override`.
  - PY301-FROZEN-DATACLASSES, PY319, PY606-SLOTS: settings, requests, replies, usage, choices and records.
  - PY107 (`Effort`, enums), PY108 (`Final`), PY400 to PY405.
  - PY500-SPECIFIC-EXCEPTIONS: the adapter catches the SDK's typed errors, most specific first, never a bare `Exception`; the agent catches `ClaudeError`s only.
  - PY501, PY502, PY507-CUSTOM-EXCEPTIONS: `ClaudeError` and its subclasses, raised `from` the SDK's errors.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC (the port and the agent are asynchronous only; settings, prompt and reply are synchronous only), PZ201-GLOBAL-STATE (no module-level client; the schema is built per call); and PY509-DONT-CATCH-ALL is followed: no catch-all.

## Detailed Component Design

- **C001-ERRORS**: `backgammon_ai/llm/errors.py` (M008).
- **C002-SETTINGS**: `backgammon_ai/llm/settings.py`.
  - **A001-DIFFICULTY**: `Difficulty` (`EASY`, `MEDIUM`, `HARD`) with `effort` (L001); `type Effort = Literal["low", "medium", "high"]`.
  - **A002-SETTINGS**: `ClaudeSettings` (M001) and `ClaudeSettings.from_environ(environ: Mapping[str, str]) -> Self`.
  - Constants: `DEFAULT_MODEL = "claude-opus-5-5"`, `MAX_TOKENS = 8_000`; the variables' names `API_KEY_VARIABLE`, `MODEL_VARIABLE`, `DIFFICULTY_VARIABLE`, `KILL_SWITCH_VARIABLE`.
  - **Follows:** PY107, PY301. **Avoids:** Z113 (no setting without a caller).
- **C003-PROMPT**: `backgammon_ai/llm/prompt.py`.
  - **A003-SYSTEM-PROMPT**: `SYSTEM_PROMPT: Final[str]` (F003, Q002).
  - **A004-DECISION-MESSAGE**: `decision_message(request: DecisionRequest) -> str` (L002).
  - **A005-REPLY-SCHEMA**: `reply_schema() -> dict[str, object]`, a new dictionary each time (F005).
  - **Follows:** PY302 (pure functions), Y313. **Avoids:** PZ201.
- **C004-REPLY**: `backgammon_ai/llm/reply.py`: `Choice` (M005), `read_choice(text: str) -> Choice` (L003), `MAX_COMMENT_LENGTH = 200`.
- **C005-CLIENT-PORT**: `backgammon_ai/llm/client.py`.
  - **A006-ASK**: `class ClaudeClient(Protocol): async def ask(self, request: ClaudeRequest) -> ClaudeReply`.
  - `ClaudeRequest` (M002), `ClaudeReply` (M003), `TokenUsage` (M004).
  - **Follows:** PY102, Y104. **Avoids:** PZ113.
- **C006-ANTHROPIC-CLIENT**: `backgammon_ai/llm/anthropic_client.py`.
  - **A007-ADAPTER**: `AnthropicClaudeClient(client: AsyncAnthropic)` implements `ask` (L004, L005).
  - **A008-BUILDER**: `anthropic_client(api_key: str, *, http_client: HttpClient | None = None) -> AnthropicClaudeClient`, with `TIMEOUT = 60.0` seconds and `RETRIES = 1`; `type HttpClient = DefaultAsyncHttpxClient`, so that `environment.py` names the type without importing the SDK.
  - Constants: `REFUSAL_FALLBACK_BETA = "server-side-fallback-2026-07-01"`.
  - Errors: `APITimeoutError` becomes `ClaudeTimeoutError`; `APIStatusError` becomes `ClaudeCallError` naming the status and the request id; any other `APIError` (connection, response validation) becomes `ClaudeCallError`. Each is raised `from` the SDK's error (PY502).
  - **Follows:** PY500, PY502, PY509, Y103. **Avoids:** Z100 (nothing outside this module sees the SDK's types).
- **C007-AGENT**: `backgammon_ai/llm/agent.py`.
  - **A009-DECIDE**: `ClaudeAgent(client: ClaudeClient | None, *, settings: ClaudeSettings, fallback: Policy, on_call: Callable[[ClaudeCall], None] | None = None)`; `async decide(request) -> Decision` (L006).
  - **A010-AVAILABILITY**: `availability -> Availability` (M009) and `available -> bool`.
  - `ClaudeCall` (M006), `FallbackReason` (M007).
  - Logging: `INFO` for each call that stands (model, play number, number of plays, tokens); `WARNING` for each fallback (the reason and its detail: the status, the refusal's category, the reading error).
  - **Follows:** Y103, PY102, PY509, PY606. **Avoids:** PZ113, Z100 (the agent never sees the SDK).
- **C008-ENVIRONMENT**: `backgammon_ai/llm/environment.py`.
  - **A011-CLIENT-FROM-ENVIRON**: `client_from_environ(environ, *, http_client=None) -> AnthropicClaudeClient | None` (F013).
  - **A012-AGENT-FROM-ENVIRON**: `claude_agent_from_environ(environ, *, on_call=None, http_client=None) -> ClaudeAgent` (F013).
- **C009-ARENA-ENTRY**: `arena/registry.py`: `_claude_bots()` returns `(AgentBot(name="claude", ...),)` when `importlib.util.find_spec("anthropic")` finds the package, else `()`; `_build_claude(source)` imports `claude_agent_from_environ` inside the function (Q012). `arena/cli.py`: `main` writes an `InvalidConfigurationError` raised while seating the bots as `backgammon-arena: error: ...` and returns 2.
- **C010-IMPORT-CONTRACTS**: the root `pyproject.toml` (Q013).
- **C011-PACKAGE**: `backgammon_ai/llm/__init__.py` exports every public name of the modules above.

**Module graph** (acyclic, Z101): `errors` and `settings` import the AI package's errors; `client` imports `settings`; `prompt` imports the decisions, the notation and the engine; `reply` imports `errors`; `anthropic_client` imports `client`, `errors` and the SDK; `agent` imports `client`, `errors`, `prompt`, `reply`, `settings`, the decisions and the policy contract; `environment` imports `agent`, `anthropic_client`, `settings` and the heuristic policy.

**Algorithms**

- **L001-DIFFICULTY-TO-EFFORT**: easy → `low`, medium → `medium`, hard → `high`. The effort is sent on every call, the default difficulty's too, because Claude Opus 5.5's own default (`medium`) differs from other models' (`high`) and a changed model must not change the bot's strength silently (Q004).
- **L002-DECISION-MESSAGE**: for a play request of `side` on `game`, with `n = settings.length`:
  1. The game line. Money: `Game: money game, with the Jacoby rule.` or `..., without the Jacoby rule.` Match: `Game: match to {n} points; the score is {you} to {them}, so you need {n - you} and your opponent {n - them}.`, then `This is the Crawford game: nobody may double.` or `The Crawford game has been played.` when the match's status says so.
  2. The cube line: `Cube: {value}, in the middle.`, `Cube: {value}, yours.` or `Cube: {value}, your opponent's.`, then `It cannot be turned in this game.` when the value has reached `settings.max_cube`.
  3. `Your checkers: ` then each of the side's points from 24 down to 1 that holds checkers, as `point:count`, separated by spaces (`none` if no point holds any), then `. Bar: {bar}. Borne off: {off}. Pip count: {pips}.`
  4. `Your opponent's checkers: ` the same, in the side's numbering: the opponent's checkers on its point `p` stand on the side's point `25 - p` (`opposite`).
  5. `Dice: {first}-{second}.`
  6. `Legal plays:`, then one line per play: `{id}: {play_notation(play)}`, ids from 0 in the order of `request.plays`.
- **L003-READ-CHOICE**: `json.loads` the text; the result must be a `dict` whose keys are exactly `play_id` and `comment`; `play_id` an `int` and not a `bool`; `comment` a `str`. The comment becomes `" ".join(comment.split())`; when longer than 200 characters, its first 199 followed by `…`. Every failure raises `InvalidReplyError` with what was wrong, never the text itself.
- **L004-ONE-CALL**: `ask(request)` calls `client.beta.messages.create` with the bindings of the technical approach: the system prompt as one text block with `cache_control` `ephemeral`; one user message, the decision; `thinking` adaptive; `output_config` with the effort and the JSON schema; the server-side fallback in its default mode. It sends no `temperature`, `top_p`, `top_k`, `tool_choice` or tools.
- **L005-READ-THE-ANSWER**:
  1. The text: the `text` blocks after the last `fallback` block, joined; thinking blocks are skipped (their text is empty by default).
  2. The usage: the sum of each attempt's input, output, cache-write and cache-read tokens over `usage.iterations` when the API lists attempts (a declined attempt and the fallback model's), else the top-level `usage` (absent cache fields count 0).
  3. The model that answered (`message.model`), the stop reason (`None` counts as an empty string), and the refusal's category when `stop_details` gives one.
- **L006-DECIDE**:
  1. `forced_decision(request)`, if any, is returned.
  2. Not a play request: `policy_decision(fallback, request)`.
  3. Unavailable (F011): warning, then `policy_decision(fallback, request)`.
  4. Build the `ClaudeRequest`: the settings' model, effort and output cap, `SYSTEM_PROMPT`, `decision_message(request)` and `reply_schema()`; `await client.ask(...)`.
  5. `ClaudeTimeoutError`: reason `TIMEOUT`; another `ClaudeCallError`: `API_ERROR`; no usage.
  6. Stop reason `refusal`: `REFUSAL`; `max_tokens`: `MAX_TOKENS`; anything but `end_turn`: `INVALID_REPLY`.
  7. `read_choice(text)`; `InvalidReplyError`: `INVALID_REPLY`.
  8. A negative `play_id`, or a decision `request.allows` refuses: `OUT_OF_RANGE`.
  9. Otherwise Claude's `Decision(action=PLAY, play_id=...)` stands. On any failure of 5 to 8, the fallback's `policy_decision`. In both cases the `ClaudeCall` goes to `on_call`.

## Data Model

- **M001-CLAUDE-SETTINGS**: `ClaudeSettings(model: str = "claude-opus-5-5", difficulty: Difficulty = MEDIUM, kill_switch: bool = False, max_tokens: int = 8_000)`, frozen, slotted, keyword-only; `effort` property.
  - **V001-MODEL**: a non-empty model id without whitespace.
  - **V002-MAX-TOKENS**: at least 1.
  - **V003-ENVIRONMENT**: `BG_CLAUDE_DIFFICULTY` is `easy`, `medium` or `hard`; `BG_CLAUDE_KILL_SWITCH` is `true`, `false`, `1`, `0`, `yes`, `no`, `on` or `off`, in any case, as the server's booleans; surrounding spaces are ignored.
  - The key is not a setting (N003).
- **M002-CLAUDE-REQUEST**: `ClaudeRequest(model: str, effort: Effort, max_tokens: int, instructions: str, message: str, schema: Mapping[str, object])`: what one call sends; the client caches `instructions`.
- **M003-CLAUDE-REPLY**: `ClaudeReply(stop_reason: str, text: str, model: str, usage: TokenUsage, refusal_category: str | None = None)`.
- **M004-TOKEN-USAGE**: `TokenUsage(input_tokens: int = 0, output_tokens: int = 0, cache_creation_input_tokens: int = 0, cache_read_input_tokens: int = 0)`, summed over the call's attempts (L005).
- **M005-CHOICE**: `Choice(play_id: int, comment: str)`; the id is not yet range-checked.
- **M006-CLAUDE-CALL**: `ClaudeCall(model: str, effort: Effort, usage: TokenUsage | None, play_id: PlayId | None = None, comment: str | None = None, fallback: FallbackReason | None = None)`.
  - **V004-OUTCOME**: built by the agent only: a call that stands has a play id and a comment and no reason; a call that fell back has a reason and neither.
- **M007-FALLBACK-REASON**: `FallbackReason`: `REFUSAL`, `MAX_TOKENS`, `INVALID_REPLY`, `OUT_OF_RANGE`, `TIMEOUT`, `API_ERROR`, with lower-case values.
- **M008-ERRORS**: `ClaudeError(AiError)`; `ClaudeCallError(ClaudeError)`; `ClaudeTimeoutError(ClaudeCallError)`; `InvalidReplyError(ClaudeError, ValueError)`. Settings errors are the package's `InvalidConfigurationError`.
- **M009-AVAILABILITY**: `Availability`: `AVAILABLE`, `NO_API_KEY`, `SWITCHED_OFF`.
- **Immutability.** Every value is frozen and slotted; the agent and the adapter are plain classes with `__slots__` (PZ115). **Follows:** PY301, PY319, PY606.

## Testing Strategy

**Unit Test Scenarios**

- **U001-SETTINGS-DEFAULTS**: `ClaudeSettings()` is `claude-opus-5-5`, medium, effort `medium`, kill switch off, 8,000 tokens (F002).
- **U002-DIFFICULTY-TO-EFFORT**: each difficulty's effort (L001, Y404).
- **U003-SETTINGS-FROM-ENVIRON**: unset and empty variables give the defaults; each variable's values, in any case and with spaces; unrelated variables are ignored; each invalid value raises `InvalidConfigurationError` naming its variable; the key is not read into the settings (F002, V003).
- **U004-SETTINGS-RULES**: an empty or spaced model and a cap below 1 are refused (V001, V002).
- **U005-SYSTEM-PROMPT**: it asks for the JSON object and a one-line comment for the opponent, says how plays are written, says the cube and resignations are not asked, never asks to explain or show reasoning, holds no placeholder, and is at least 2,400 characters, about 600 tokens, above the 512-token minimum Claude Opus 5.5 caches (F003, Q002).
- **U006-DECISION-MESSAGE-GOLDEN**: the full message for White's opening 6-1 in an arena money game, and for a hand-built match position (score, Crawford, an owned cube, the bar and borne-off checkers) (F004, L002).
- **U007-DECISION-MESSAGE-LINES**: each game line (money with and without Jacoby; match before, during and after the Crawford game), each cube line (middle, yours, theirs, cannot be turned), a side with no checker on a point (F004).
- **U008-DECISION-MESSAGE-ONLY-PLAYS**: roll, double and resignation requests raise `InvalidRequestError` (F004).
- **U009-REPLY-SCHEMA**: the schema's shape, and a new dictionary each call (F005).
- **U010-READ-CHOICE**: a valid answer; a comment on several lines; a comment of 201 characters and one of 200; an empty comment; invalid JSON, a list, a missing key, an extra key, a boolean, float or string id, a non-string comment (F006, E007, E009).
- **U011-FORCED-NO-CALL**: a single play and a roll that cannot double: the forced decision, and the fake client is never asked (F009, E001, UAT-14).
- **U012-CUBE-AND-RESIGN-DELEGATED**: roll-or-double, take-or-drop and accept-or-reject requests get the fallback policy's answers, with no call (F009, E002, Q010).
- **U013-ONE-CALL**: a play with a real choice makes exactly one call, whose request holds the settings' model, effort and cap, `SYSTEM_PROMPT`, `decision_message(request)` and `reply_schema()`; Claude's play is returned; the record holds the usage, the play and the comment (F009, F012, S002).
- **U014-EFFORT-ALWAYS-SENT**: each difficulty's effort reaches the request (F002, L001).
- **U015-FALLBACK-BRANCHES**: refusal, `max_tokens`, another stop reason, an empty answer, invalid JSON, an id too large, a negative id, a timeout and an API error: each returns `policy_decision(fallback, request)`, records its reason (with usage when an answer came back), and logs a warning that names the reason and holds no line of the prompt (F010, E004 to E008, UAT-14).
- **U016-AVAILABILITY**: no client, the kill switch, both, neither (F011, E012).
- **U017-UNAVAILABLE-DECIDES-WITH-THE-FALLBACK**: no call, the fallback's play, a warning (E010).
- **U018-NO-RECORDER**: without `on_call` the agent decides the same (F012).
- **U019-ADAPTER-REQUEST**: over a fake transport: one `POST /v1/messages` whose body holds the model, the cap, the system block with its cache breakpoint, one user message, adaptive thinking, the effort and the schema, and `fallbacks: "default"`; the beta header names the fallback's beta; no sampling parameter, tool or `tool_choice` (F008, L004, S003).
- **U020-ADAPTER-ANSWER**: thinking and text blocks; a `fallback` block before the serving model's text; usage from the top level and summed over `iterations`; a refusal with its category; a missing stop reason (F008, L005, E003).
- **U021-ADAPTER-ERRORS**: a timeout on both attempts gives `ClaudeTimeoutError` after two attempts; a 500 twice gives `ClaudeCallError` with the status after two attempts; a 400 gives it after one; a connection failure gives it too (F008, S003).
- **U022-CLIENT-SETTINGS**: `anthropic_client(...)` builds an SDK client with a 60 s timeout and one retry (S003).
- **U023-FROM-THE-ENVIRONMENT**: no key and a blank key give no client; a key gives one; the agent built from the environment is available or not as the key and the switch say, falls back to the heuristic bot, and takes its settings from the variables (F013, E011).
- **U024-ERRORS**: the hierarchy (M008).
- **U025-EXPORTS-AND-EXTRA**: `backgammon_ai.llm` exports exactly its modules' public names; the root's exports do not change; the required dependencies are the engine alone, and the `llm` extra requires the SDK (F001, F016).
- **U026-REGISTRY**: `claude` follows `pubeval`, as an `AgentBot` with a summary; building it without a key, or with the kill switch on, raises `InvalidConfigurationError` naming the variable; with a placeholder key it builds an available `ClaudeAgent`, which is never asked to decide; in a fresh interpreter where `anthropic` cannot be imported, the registry imports and lists no `claude` (F014, E015).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U027-EVERY-PLAY-NUMBERED**: on drawn positions and rolls with at least two plays, the message's play lines are exactly `{id}: {notation}` for every play in order, and the checkers listed for each side, with the bar and the borne-off ones, add up to the variant's checkers (F004, E014).
- **U028-ALWAYS-LEGAL**: on drawn positions and rolls with at least two plays, with a fake client answering any integer, the decision is allowed by the request, and is Claude's play exactly when the integer names one of the plays (N001).

**Integration Test Scenarios**

- **I001-ARENA-FAKE-CLIENT**: `main(["claude", "heuristic", "--games", "2", "--seed", "1"], registry=...)`, with the built-in `claude` replaced by one on an in-memory client, exits 0 with the report; every call's request is a play with a real choice; with a client that times out on every third call, the run still completes (S007).
- **I002-END-TO-END-WITHOUT-NETWORK**: `claude_agent_from_environ` with a placeholder key, `BG_CLAUDE_DIFFICULTY=hard` and a fake transport decides a real request: the wire body holds effort `high` and the cached system prompt, and the play is the transport's answer; when every attempt times out, the heuristic bot's play is returned after two attempts (S003, S005).
- **I003-ARENA-WITHOUT-KEY**: `main(["claude", "heuristic"])` with no key exits 2, says which variable to set, and plays nothing (F014).
- **I004-GATES**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass (S011).
- **I005-MANUAL** (only with the owner's OK and key; not run in this ticket): `BG_ANTHROPIC_API_KEY=... uv run backgammon-arena claude heuristic --games 2 --seed 1`.

**Test Data Requirements**

- **T001-STATES**: `ai_test_matches` (`awaiting_play`, `turn_start`, `cube_offered`, `resign_offered`, `single_play`, `hand_built`, `game_on`, `board`).
- **T002-FAKE-CLIENTS**: `ai_test_claude`: a scripted client (answers and errors in order, recording each request), an answering client (a fixed or computed id), a reply builder, and a fake Messages API transport handler that records requests and answers with JSON bodies, errors or timeouts.
- **T003-DRAWN-POSITIONS**: the engine tests' `strategies.positions` and `strategies.dice_rolls`.
- **T004-PLACEHOLDER-KEY**: a constant placeholder that is not a key, used only with fake transports or never sent.

## Risk Assessment

- **R001-REAL-SPEND-FROM-TESTS**: a test that reached the API would spend money. Impact high; probability low. Mitigation: the port's fakes; fake transports; the conftest removes the key and points the SDK at a dead local port; no test decides with an agent built from the real environment (N002).
- **R002-SDK-DRIFT**: the SDK's shapes may change. Impact medium; probability medium. Mitigation: the extra is bounded below 2.20, for Dependabot to widen; one adapter module speaks the SDK, and its tests run the real SDK over a fake transport.
- **R003-PROMPT-NOT-CACHED**: below the model's minimum cacheable length, the breakpoint silently does nothing. Impact low (cost only); probability low. Mitigation: a prompt of about 3,000 characters and a test that keeps it above 2,400; the owner's live run reads `cache_read_input_tokens` from the records (Q002).
- **R004-LATENCY**: high effort may think longer than the 60 s timeout; the fallback then plays after up to two minutes. Impact medium (M5's experience); probability low to medium. Mitigation: hard maps to `high`, not `xhigh` or `max`; the output cap; M5 sets the seat's deadline, and may lower the timeout, from the live run's timings (Q005).
- **R005-WRONG-ANSWERS**: Claude may choose poor plays, or a malformed answer may slip through. Impact low; probability medium. Mitigation: structured outputs guarantee the shape; the code checks it again and range-checks the id; every failure plays the heuristic move.
- **R006-SHARED-FILE-CONFLICTS**: BG-47 may register a bot in the same `REGISTRY` and edit the AI README and the bot ladder; BG-35 may edit `architecture.md`, the root `pyproject.toml`, `uv.lock` and `AGENTS.md`. Impact low; probability high. Mitigation: additive edits, listed in the hand-off (Q017).
- **R007-SCOPE-CHANGE**: the PRD and the blueprint still say "registered users only" and "per-user quota". Impact low; probability certain. Mitigation: ADR-014 and this spec record the guests-only controls; the architecture overview's cost row follows them; the coordinator updates the PRD and the blueprint.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that M5, the docs and the owner's live run can rely on them. ADR-014 records those that cross the package's boundary.

### Q001-PORT-AND-MODULES
**Question:** Does the agent call the SDK directly, and where does the code live?

**Decision:** Behind a port. `backgammon_ai/llm/` holds nine modules: `errors`, `settings`, `prompt`, `reply`, `client` (the port `ClaudeClient` and its values), `anthropic_client` (the only module that speaks the SDK), `agent`, `environment` (the only code that reads the environment) and `__init__`. The package root does not re-export them, as for the arena.

**Rationale:**
- The agent's logic (forced moves, delegation, availability, fallbacks, records) is tested with an in-memory client, typed and fast, without building SDK objects (Z303, Y104).
- The adapter is tested where the risk is: the real SDK, over a fake transport, so the request that would go on the wire and the SDK's own retry are checked, with no network.
- One module that knows the SDK keeps a future SDK change local (R002).

**Impact:** `from backgammon_ai.llm import ClaudeAgent, ClaudeSettings, claude_agent_from_environ`; importing `backgammon_ai.llm` needs the extra.

### Q002-PROMPT
**Question:** What does the prompt hold, and how is the system prompt cached?

**Decision:**
- `SYSTEM_PROMPT` is a frozen constant of about 3,000 characters: the role; how positions are written (each line of the message); how plays are written (the notation); that the list is complete and every play distinct; what to weigh; that only plays are asked; and the answer: the JSON object, with a comment for the opponent of at most twenty words, in plain text, that may say what the play does and never explains how it was chosen.
- It is sent as one system block with a `cache_control` breakpoint (`ephemeral`, five minutes), first in the request; the per-decision message follows, outside the cached prefix. There is no automatic (top-level) caching: the message is unique to each decision, so a breakpoint after it would pay the write premium on text never read back.
- The message holds game state only (L002): no names, no chat, no colours, no history.

**Rationale:**
- Claude Opus 5.5 caches prefixes of at least 512 tokens; about 3,000 characters is about 750 tokens, with margin, and every line of it helps the model read the message.
- A frozen constant cannot be invalidated by a timestamp or an interpolated value; effort and thinking are fixed per agent, so the cache stays warm across a game's decisions, seconds apart.
- Asking for reasoning in the answer would be declined (`reasoning_extraction`) and would put text in front of the opponent that is not meant for them; the model thinks in its thinking blocks, which the agent does not read.
- Game state only is the PRD's privacy rule (FR-607), and leaves no user text to inject.

**Impact:** U005 to U008 and U027; the page shows the prompt and an example message.

### Q003-ANSWER-AND-CHECKS
**Question:** What does Claude answer, and how is it checked?

**Decision:** Structured output with the schema `{"play_id": integer, "comment": string}`, both required, no other property; `read_choice` reads it again in code (L003) and the agent range-checks the id with `request.allows` (L006). The comment is kept on one line and cut at 200 characters. No numeric bounds in the schema: structured outputs do not support `minimum` and `maximum`, and an `enum` of ids would make a new schema for every number of plays.

**Rationale:** the format guarantees the shape on the API's side, yet a refusal or a cut-off answer may not follow it, so the code never trusts it (FR-306: "range-checked"). A fixed schema compiles once and stays cached. A long comment is the model's fault, not a reason to discard a legal play.

**Impact:** U009, U010, U015, U028.

### Q004-SETTINGS
**Question:** Which settings exist, and where do they come from?

**Decision:**

| Setting | Variable | Default | Values |
|---|---|---|---|
| The API key (not a setting: read by `client_from_environ`) | `BG_ANTHROPIC_API_KEY` | none: the agent is unavailable | a key |
| The model | `BG_CLAUDE_MODEL` | `claude-opus-5-5` | any model id that supports effort and structured outputs |
| The difficulty | `BG_CLAUDE_DIFFICULTY` | `medium` | `easy` (effort `low`), `medium` (`medium`), `hard` (`high`) |
| The kill switch | `BG_CLAUDE_KILL_SWITCH` | off | `true`, `false`, `1`, `0`, `yes`, `no`, `on`, `off` |
| The output cap | none: `ClaudeSettings(max_tokens=...)` | 8,000 tokens | at least 1 |

Adaptive thinking is always requested; the effort is always sent.

**Rationale:**
- "Changeable in settings" (AS-06): a variable, read where the server reads its others, with the `BG_` prefix. The difficulty variable is the arena's and the default for M5, where a guest will pick it per game.
- `hard` stops at `high`: `xhigh` and `max` think much longer, which the 60 s timeout would cut, and are reserved for measured gains.
- 8,000 tokens leave room for the thinking at `high` effort and bound each call's output, about 0.16 USD at Claude Opus 5.5's output price; thinking counts toward `max_tokens`, so a lower cap would cut answers.
- Adaptive thinking is the default on Claude Opus 5.5; sending it keeps the same behaviour on a model whose default differs.

**Impact:** U001 to U004, U014; `AGENTS.md` lists the variables.

### Q005-TIMEOUT-AND-RETRY
**Question:** How are the 60 s timeout and the retry implemented?

**Decision:** By the SDK: `AsyncAnthropic(timeout=60.0, max_retries=1)`. Its retry covers timeouts, connection errors, 408, 409, 429 and server errors, with its own backoff and the API's `retry-after` hints. The agent adds no deadline: the arena has none, and M5's match session will set the seat's.

**Rationale:** the SDK already times out and retries correctly (`claude-api` skill: "don't reimplement SDK functionality"). The timeout applies to each attempt, so a call can take about two minutes before the fallback; M5 can lower the timeout once the live run measures real latencies.

**Impact:** U021, U022, I002; the page states the worst case.

### Q006-REFUSAL-FALLBACK
**Question:** How is the server-side refusal fallback turned on, and what does the agent do with it?

**Decision:** Every call sends `fallbacks="default"` with the `server-side-fallback-2026-07-01` beta on the beta Messages endpoint. A request a classifier declines is run again, inside the same call, on the model Anthropic recommends for that refusal's category. The agent reads `message.model` for the model that answered, and sums every attempt's tokens over `usage.iterations`. A `refusal` stop reason on the final answer (the whole chain declined) is a fallback to the heuristic bot.

**Rationale:** the `claude-api` skill asks for the opt-in by default for Claude Opus 5.5, preferring `"default"` to a pinned model, which would need a migration when that model retires. A model that does not support fallbacks runs alone with the `"default"` form, so a changed model never fails because of it.

**Impact:** U019, U020; the record's `model` may differ from the settings' when a fallback served.

### Q007-FALLBACKS-AND-LOGS
**Question:** What does the agent do on each failure, and what does it log?

**Decision:** The six reasons of F010, each ending in `policy_decision(fallback, request)`. A warning names the reason and a short detail (the HTTP status and request id, the refusal's category, what was wrong with the answer, the out-of-range id and the number of plays). A call that stands is logged at `INFO` with the model, the play's number, the number of plays and the tokens. Nothing logs the prompt, the answer's text or the key. The agent catches `ClaudeError`s only: a bug elsewhere still raises.

**Rationale:** FR-303 (a bot never stalls a match) and FR-306; logs enough to diagnose a spend or a failure; PY509 (no catch-all).

**Impact:** U015, U017; `caplog` checks the warnings.

### Q008-AVAILABILITY-AND-KILL-SWITCH
**Question:** How does the agent report that it cannot play?

**Decision:** `availability`: `SWITCHED_OFF` while `settings.kill_switch` is on, else `NO_API_KEY` without a client, else `AVAILABLE`; `available` is `availability is AVAILABLE`. It is read at every decision: an unavailable agent asked anyway plays the fallback's move, with a warning. The kill switch is the environment variable `BG_CLAUDE_KILL_SWITCH` in M2.

**Rationale:** the product hides the bot when it is unavailable (US-16, US-27), and running games fall back (US-27). Reading it at each decision is the seam M5 needs for a live switch: M5 can give the agent settings it can flip, or rebuild it, without changing the decision path. The operator's switch is reported before a missing key: it is the more deliberate state.

**Impact:** U016, U017; the arena refuses an unavailable bot (Q012).

### Q009-USAGE-RECORDS
**Question:** How does the caller read each call's token usage?

**Decision:** An optional callback, `on_call: Callable[[ClaudeCall], None]`, receives one `ClaudeCall` after every call, whatever its outcome: the model that answered, the effort, the tokens summed over the call's attempts (`None` when nothing came back), and Claude's play and comment, or the fallback's reason. Forced moves, cube and resignation decisions, and unavailable decisions make no call and no record.

**Rationale:**
- A record per call is what a global budget counts, in calls or in tokens; tokens summed over attempts are what is billed, a refused attempt included.
- A callback lets the composition root route each record to the right place (the match's commentary, the budget), and never forces the server's match session to know the agent's type; a `last_call` attribute would race between concurrent matches.
- The comment reaches the caller the same way: `decide` returns a `Decision`, the contract's type.

**Impact:** U013, U015, U018; M5's budget subscribes to the records.

### Q010-CUBE-AND-RESIGNATIONS
**Question:** Does Claude decide cube and resignation questions (blueprint open question)?

**Decision:** No: Claude is asked only for plays. Before rolling and when doubled, the agent answers with its fallback policy, the heuristic bot, whose cube methods are the baseline rule (`policies/cube_baseline.py`); resignation offers are answered by the rule every policy bot shares (ADR-012), through `policy_decision`. Claude never doubles and never resigns. ADR-014 records it.

**Rationale:**
- A double can be offered at the start of almost every turn: asking Claude would double the calls and the latency of a game for a decision rarely taken.
- The baseline rule is consistent, free and never absurd at a match score; Claude's cube judgment is unmeasured, and the arena, which plays without the cube, cannot measure it.
- The resignation rule never accepts less than the bot could still win, and costs nothing.
- Plays are where Claude's comment matters to the person playing it.

**Impact:** U012; M5 may revisit it with a second structured output once a live run measures Claude's cube play.

### Q011-SDK-AND-EXTRA
**Question:** Which SDK version, and how does the development environment install it?

**Decision:**
- `llm = ["anthropic>=2.19.0,<2.20"]`. 2.19.0 was released on 2026-12-09; 2.20.0 (2026-12-10 18:10 UTC) and later are younger than 14 days by the hour, so the bound holds them back for Dependabot to widen.
- Its new transitive dependencies: `docstring-parser` 0.18.0 (2026-04-14), `jiter` 0.19.0 (2026-11-06), `sniffio` 1.3.1 (2024-02-25). `jiter` 0.20.1 and 0.21.0 (2026-12-16 and 17) are too young: the root's `constraint-dependencies` gains `jiter<0.20`. The others were already locked (`anyio`, `httpx2`, `opentelemetry-api`, `pydantic`, `typing-extensions` and theirs).
- The root's `dev` group gains `backgammon-ai[llm]`, with `backgammon-ai = { workspace = true }` in the root's `[tool.uv.sources]`: `uv sync` and CI's `uv sync --locked` install the SDK, and the extra keeps one version bound.

**Rationale:** the repository's rule for young releases (the server's bounds, the root's constraints); the 2.x line sends API version `2026-10-21`, whose changes (no sampling parameters, no documents in assistant turns, no citations in user turns) this code never touches. A dev-group entry on the extra, rather than a second `anthropic` requirement, keeps the bound in one place.

**Impact:** `uv.lock` adds four packages; U025 checks the extra.

### Q012-ARENA-ENTRY
**Question:** How does the arena register `claude`, and stay importable without the extra?

**Decision:**
- `REGISTRY` ends with `*_claude_bots()`: `(AgentBot(name="claude", summary="Asks Claude to choose each play (needs BG_ANTHROPIC_API_KEY).", build=_build_claude),)` when `importlib.util.find_spec("anthropic")` finds the package, else `()`.
- `_build_claude` imports `claude_agent_from_environ` when it runs (`# noqa: PLC0415`, the optional extra), builds the agent from `os.environ`, and raises `InvalidConfigurationError` naming the variable to set when the agent is unavailable. `main` writes that error as `backgammon-arena: error: ...` and returns 2.
- The registry's doctest shows `REGISTRY.names[:3]`, the bots that are always there.
- Tests replace the built-in `claude` with one on a fake client, building a `Registry` from the built-in bots minus `claude`: `REGISTRY.with_bot(...)` refuses a name twice.

**Rationale:**
- Finding the package does not import it: the arena starts as fast as before, and the SDK loads only when `claude` plays. An import guarded by `try`/`except ImportError` at module level would load the SDK for every run.
- A measurement must not silently be the heuristic bot under Claude's name: the arena refuses an unavailable `claude`, with the variable to set, where the product would hide it.

**Impact:** U026, I001, I003; `cli.py` gains four lines.

### Q013-IMPORT-CONTRACTS
**Question:** How do the import contracts change?

**Decision:**
- "The AI package stays off the server" no longer lists `anthropic`.
- A protected contract: `anthropic` may be imported by `backgammon_ai.llm.anthropic_client` only, the SDK adapter, which is narrower than the whole package: the agent knows its port, not the SDK (Q001).
- A protected contract: `backgammon_ai.llm` may be imported by `backgammon_ai.arena.registry` only (its own modules import each other).

**Rationale:** BG-20's planned narrowing, as a split contract: a protected contract allows exactly one importer and keeps checking the rest of the code base, where `ignore_imports` would remove the edges and fail when an expression matches nothing. The second contract keeps the extra's package at the edge: the arena's registry today, M5's composition root later.

**Impact:** `uv run lint-imports` checks two more contracts; the page lists them.

### Q014-TESTS-WITHOUT-NETWORK
**Question:** How do the tests stay off the network and off the owner's bill?

**Decision:**
- The agent's tests use in-memory clients (`ai_test_claude`).
- The adapter's tests give the real SDK a fake transport, `httpx2.MockTransport`, through `anthropic.DefaultAsyncHttpxClient`, with a placeholder key; the timeout test waits for the SDK's backoff, about half a second, and the server-error tests ask for a 1 ms retry with `retry-after-ms`.
- `backend/ai/tests/conftest.py` removes `BG_ANTHROPIC_API_KEY` from every AI test's environment and sets `ANTHROPIC_BASE_URL` to `http://127.0.0.1:9`, where nothing listens.
- The arena's own `claude` is built in tests, never asked to decide.

**Rationale:** UAT-14 runs the fake-client tests; R001.

**Impact:** no test, command or validation of this ticket reaches the API.

### Q015-COST-CONTROLS-FOR-GUESTS
**Question:** How is the Claude opponent's spend bounded now that every player is a guest?

**Decision (from the owner's scope change):**
- **M2, built here:** the agent is unavailable without `BG_ANTHROPIC_API_KEY` or with `BG_CLAUDE_KILL_SWITCH` on; each call's output is capped; calls happen only for real play choices; every call yields a `ClaudeCall` with its tokens.
- **M5, not built here:** the operator's global budget, a daily cap on calls or tokens across all guests, fed by the records, replaces per-user quotas; when it is spent, the product hides the bot and running games fall back (the switch's seam). Optionally, a per-guest-session rate limit. "Registered users only" is dropped.

**Rationale:** with no accounts, a per-user quota has no user to count; a global cap bounds the whole bill whatever the number of guests, and a session limit spreads it. The M2 settings fit: availability is read at each decision, and the records carry what a budget counts.

**Impact:** ADR-014's cost section; the architecture overview's "Cost control" row; nothing in M2's code assumes accounts.

### Q016-DOCS-AND-ENV-EXAMPLE
**Question:** Where is the agent documented, and what about `.env.example`?

**Decision:**
- A new page, `.knowledge/03-ai/07-claude.md`: playing it, a decision, the prompt with an example, the settings, the fallbacks, availability and cost, cube and resignations, accounting, and how it is tested; the chapter's `index.md` lists it; `03-bot-ladder.md` marks Claude done and states its cube rule; the master index's chapter line mentions it.
- ADR-014, accepted; `architecture.md` moves it to the accepted list and updates its cost row.
- `AGENTS.md`: the three new variables, next to the key; the AI `README.md`: the agent and the arena command.
- `.env.example` is not written here: BG-35 creates it in parallel (EPIC-03 asks for it), and this environment cannot write `.env*` files. The hand-off gives the four lines to add at the merge.

**Rationale:** the DoD; the chapter is mirrored into the docs site, which builds with warnings as errors.

**Impact:** `make docs` renders the page, ADR-014 and the API pages of the nine modules.

### Q017-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** small, additive edits, each listed in the hand-off:
- the root `pyproject.toml` (the constraint, the source, the dev-group entry, the contracts) and `uv.lock`;
- `backend/ai/pyproject.toml` (the extra) and `backend/ai/README.md`;
- `arena/registry.py` (the entry, its imports, the doctest and the docstrings) and `arena/cli.py` (the configuration error);
- `backend/ai/tests/test_package.py` (the dependency check) and `backend/ai/tests/test_arena_package.py` (building every registered bot needs a placeholder key for `claude`);
- `AGENTS.md`, `.knowledge/index.md`, `.knowledge/03-ai/index.md`, `.knowledge/03-ai/03-bot-ladder.md`, `.knowledge/03-ai/04-arena.md` (one sentence on how the fake-client run registers `claude`), `.knowledge/artifacts/architecture/architecture.md`.

**Rationale:** BG-26, BG-35 and BG-47 run in parallel; small edits keep their merges mechanical.

**Impact:** the hand-off lists the exact edits.
