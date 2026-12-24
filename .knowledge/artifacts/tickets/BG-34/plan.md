# Implementation Plan: Claude agent with fake-client tests

**File:** `.knowledge/artifacts/tickets/BG-34/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-34/spec.md`
**Task ID:** BG-34
**Created:** 2026-12-24
**Status:** Completed

---

## Progress Summary

**Status:** Implemented on `ft/BG-34-claude-agent`; not committed: the commit points are squashed into a single BG-34 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 15 / 15

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- `ft/BG-34-claude-agent` branched from `main` at `0b8f208` (BG-32 merged); `uv sync` and `npm ci --prefix frontend` done.
- The `claude-api` skill loaded: its Python README, structured outputs, effort, refusal fallbacks, prompt caching, timeouts and retries, stop reasons and error classes read; the SDK bindings probed outside the repository against a fake transport (spec, Technical Approach).
- No API key in the environment, and no spend approved: no step calls the Anthropic API (spec N002, Q014).

**Open questions (from spec Q###)**
- None blocking: Q001 to Q017 are decided in the spec, including the owner's scope change to a guests-only product (Q015).

**Risks (from spec R###)**
- **R001-REAL-SPEND-FROM-TESTS**: fakes at the port and at the transport; the conftest of P010.
- **R002-SDK-DRIFT**: one adapter module; its tests run the real SDK (P009).
- **R003-PROMPT-NOT-CACHED**: the length test of P005.
- **R004-LATENCY**: documented (P014); M5 tunes.
- **R006-SHARED-FILE-CONFLICTS**: edits listed in P001, P002, P012 and P014, and in the hand-off.
- **R007-SCOPE-CHANGE**: ADR-014 and the architecture overview (P013, P014).

## 1. Implementation Strategy

- **Order.** Dependencies and contracts first, so every later step runs with the SDK installed and the boundaries checked; then the values and the text (errors, settings, prompt, answer), the port and the agent with in-memory clients, the SDK adapter and the wiring from the environment, the arena entry, and the docs with ADR-014.
- **Test-first** (Y415): each step writes its tests, sees them fail, then writes the code; the whole AI suite runs at each checkpoint.
- **Boundaries** (ADR-002, ADR-012, ADR-014): only `backgammon_ai.llm` imports the SDK, and only `anthropic_client.py` within it; only the arena's registry imports `backgammon_ai.llm`.
- **No network**: the agent's tests use `ai_test_claude`'s in-memory clients; the adapter's use `httpx2.MockTransport`.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-34/spec.md`
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-012-policy-agent-split-and-process-pool.md`, and ADR-014 (P013), in `.knowledge/artifacts/architecture/`
- Blueprint: Component 6, Decision 14, Risk 5 and the open question on Claude's cube and resignation decisions; PRD FR-303, FR-306, FR-307, FR-607, INT-01, AS-06, US-16, US-27, UAT-14
- Hand-offs: `.knowledge/artifacts/tickets/BG-20/`, `BG-31/`, `BG-32/`; `.knowledge/03-ai/`
- Similar code: `backend/ai/src/backgammon_ai/policy_agent.py` (an agent with a fallback), `arena/registry.py`, `backend/server/src/backgammon_server/infrastructure/settings.py` (reading `BG_` variables)

## 2. Requirements Traceability

- **F001-LLM-EXTRA**: P001.
- **F002-SETTINGS**: P004.
- **F003-SYSTEM-PROMPT**, **F004-DECISION-MESSAGE**, **F005-REPLY-SCHEMA**: P005.
- **F006-READ-CHOICE**: P006.
- **F007-CLIENT-PORT**: P007.
- **F008-ANTHROPIC-CLIENT**: P009.
- **F009-AGENT**, **F010-FALLBACKS**, **F011-AVAILABILITY**, **F012-USAGE-RECORDS**: P008.
- **F013-FROM-THE-ENVIRONMENT**: P010.
- **F014-ARENA-ENTRY**: P012.
- **F015-IMPORT-CONTRACTS**: P002.
- **F016-EXPORTS-AND-ERRORS**: P003, P011.
- **F017-DOCS**: P013, P014.
- **N001-ALWAYS-LEGAL**: P008 (U028). **N002-NO-NETWORK-IN-TESTS**: P008 to P012. **N003-NO-SECRETS-OUT**: P008 to P010. **N004-BOUNDED-LATENCY**: P009. **N005-BOUNDED-SPEND**: P004, P008. **N006-CACHE-FRIENDLY**: P005, P009. **N007** to **N009**: every step. **N010-YOUNG-RELEASES**: P001.
- **E001** to **E016**: P004 to P012, as listed in each step.
- **Deferred (spec, Out of Scope):** M5's product guards and wiring; a live run with a real key; asking Claude about the cube; comments in the arena; `.env.example` (BG-35).

## 2b. Testing Strategy (High-Level)

- **Unit**: settings, prompt, answer reading, the agent's branches with in-memory clients (Z303), the adapter over a fake transport.
- **Properties**: every play numbered (U027) and every decision legal (U028), on drawn positions.
- **Integration**: the arena's command line with a fake `claude` (I001), the agent built from the environment over a fake transport (I002), the arena refusing an unavailable `claude` (I003).
- **Checkpoints** after the contracts, the text, the agent, the SDK, the arena and the docs.

## 3. Implementation Steps (P###)

### Work Package: Dependencies and contracts

- [x] **P001-LLM-EXTRA**: The `[llm]` extra, the young-release constraint and the development environment.
  - **Purpose**: install the SDK through the extra only, from PyPI, no younger than 14 days (F001, N010, Q011).
  - **What to do**:
    1. `backend/ai/pyproject.toml`: `[project.optional-dependencies] llm = ["anthropic>=2.19.0,<2.20"]`, with a comment.
    2. Root `pyproject.toml`: `jiter<0.20` in `constraint-dependencies`; `backgammon-ai = { workspace = true }` in `[tool.uv.sources]`; `backgammon-ai[llm]` in the `dev` group.
    3. `uv lock`, `uv sync`; check every new package's upload date on PyPI.
    4. Tests: the required dependencies are the engine alone (`test_package.py`), and the extra requires the SDK (U025, in P011's test module).
  - **Implements**: F001, N010.
  - **Files affected**:
    - **W001**: `backend/ai/pyproject.toml` (modify)
    - **W002**: `pyproject.toml` (modify)
    - **W003**: `uv.lock` (modify)
    - **W004**: `backend/ai/tests/test_package.py` (modify)
  - **Code quality**:
    - **Follows**: Y108-COUPLING (the SDK stays optional)
    - **Avoids**: Z113 (no extra beyond `llm`)
  - **Dependencies**: none
  - **Validation**: `uv lock --check`; `uv sync --locked`; `uv run python -c "import anthropic; print(anthropic.__version__)"` prints 2.19.0; `uv run pytest backend/ai/tests/test_package.py`.

- [x] **P002-IMPORT-CONTRACTS**: Narrow the AI package's SDK rule and protect the new package.
  - **Purpose**: only `backgammon_ai.llm` imports `anthropic`; only the arena's registry imports `backgammon_ai.llm` (F015, Q013).
  - **What to do**:
    1. Drop `anthropic` from "The AI package stays off the server", and update its comment.
    2. Add the protected contract on `anthropic` (allowed importer `backgammon_ai.llm`).
    3. Add the protected contract on `backgammon_ai.llm` (allowed importer `backgammon_ai.arena.registry`).
  - **Implements**: F015, C010.
  - **Files affected**:
    - **W002**: `pyproject.toml` (modify)
  - **Code quality**:
    - **Follows**: Y108-COUPLING, ADR-002
    - **Avoids**: Z100-TIGHT-COUPLING
  - **Dependencies**: P001
  - **Validation**: `uv run lint-imports` (every contract kept); after P012, a deliberate check that the contracts would catch a stray import is not needed: the protected contract is import-linter's own.

### Work Package: Values and text

- [x] **P003-ERRORS**: The Claude agent's errors.
  - **Purpose**: one branch of `AiError` for the package (M008, F016).
  - **Interface/contract notes**: `ClaudeError(AiError)`; `ClaudeCallError(ClaudeError)`; `ClaudeTimeoutError(ClaudeCallError)`; `InvalidReplyError(ClaudeError, ValueError)`.
  - **Implements**: M008, C001.
  - **Files affected**:
    - **W005**: `backend/ai/src/backgammon_ai/llm/__init__.py` (create; exports grow with each step)
    - **W006**: `backend/ai/src/backgammon_ai/llm/errors.py` (create)
    - **W007**: `backend/ai/tests/test_llm_errors.py` (create)
  - **Code quality**:
    - **Follows**: PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS
    - **Avoids**: Z113
  - **Dependencies**: P001
  - **Validation**: U024; `uv run pytest backend/ai/tests/test_llm_errors.py`.

- [x] **P004-SETTINGS**: Difficulty, effort and the settings, from the environment.
  - **Purpose**: the agent's settings and their variables (F002, Q004).
  - **Interface/contract notes**: `Difficulty.effort`; `ClaudeSettings(model, difficulty, kill_switch, max_tokens)` with `effort` and `from_environ(environ)`; `InvalidConfigurationError` names the variable (V001 to V003).
  - **Implements**: F002, M001, A001, A002, C002, E011, E012.
  - **Files affected**:
    - **W008**: `backend/ai/src/backgammon_ai/llm/settings.py` (create)
    - **W009**: `backend/ai/tests/test_llm_settings.py` (create)
  - **Code quality**:
    - **Follows**: PY107-LITERAL-TYPES, PY301-FROZEN-DATACLASSES, PY108-FINAL, Y314-MAGIC-NUMBERS, Y404-PARAMETRIZE
    - **Avoids**: Z113, PZ201
  - **Dependencies**: P003
  - **Validation**: U001 to U004; the module's doctest.

- [x] **P005-PROMPT**: The system prompt, the decision message and the answer's schema.
  - **Purpose**: what one call sends (F003 to F005, Q002, Q003).
  - **Interface/contract notes**: `SYSTEM_PROMPT: Final[str]`; `decision_message(request) -> str` (L002), `InvalidRequestError` for any request but a play; `reply_schema() -> dict[str, object]`, new each call.
  - **Implements**: F003, F004, F005, C003, A003 to A005, E013, E014.
  - **Files affected**:
    - **W010**: `backend/ai/src/backgammon_ai/llm/prompt.py` (create)
    - **W011**: `backend/ai/tests/test_llm_prompt.py` (create)
    - **W012**: `backend/ai/tests/test_llm_prompt_properties.py` (create)
  - **Code quality**:
    - **Follows**: PY302-PURE-FUNCTIONS, Y313-SELF-DOCUMENTING, Y413-DOCTEST, Y414-PROPERTY-TESTING
    - **Avoids**: PZ201 (no shared mutable schema), Z301-BRITTLE-TESTS (one golden per shape, lines checked separately)
  - **Dependencies**: P001
  - **Validation**: U005 to U009, U027; `uv run pytest backend/ai/tests/test_llm_prompt.py backend/ai/tests/test_llm_prompt_properties.py`.

- [x] **P006-REPLY**: Reading Claude's answer.
  - **Purpose**: the answer's text becomes a `Choice`, or an `InvalidReplyError` (F006, L003).
  - **Interface/contract notes**: `Choice(play_id: int, comment: str)`; `read_choice(text) -> Choice`; `MAX_COMMENT_LENGTH = 200`.
  - **Implements**: F006, M005, C004, E007, E009.
  - **Files affected**:
    - **W013**: `backend/ai/src/backgammon_ai/llm/reply.py` (create)
    - **W014**: `backend/ai/tests/test_llm_reply.py` (create)
  - **Code quality**:
    - **Follows**: PY500-SPECIFIC-EXCEPTIONS, PY502-RAISE-FROM, Y404-PARAMETRIZE
    - **Avoids**: Z304-MISSING-EDGE-CASES
  - **Dependencies**: P003
  - **Validation**: U010.

### Work Package: The agent

- [x] **P007-PORT**: The client port and its values.
  - **Purpose**: what the agent asks a client, and what comes back (F007, Q001).
  - **Interface/contract notes**: `ClaudeClient.ask(request: ClaudeRequest) -> ClaudeReply`, asynchronous only; `ClaudeRequest(model, effort, max_tokens, instructions, message, schema)`; `ClaudeReply(stop_reason, text, model, usage, refusal_category=None)`; `TokenUsage(input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens)`.
  - **Implements**: F007, C005, A006, M002 to M004.
  - **Files affected**:
    - **W015**: `backend/ai/src/backgammon_ai/llm/client.py` (create)
    - **W016**: `backend/ai/tests/ai_test_claude.py` (create: in-memory clients and reply builders)
  - **Code quality**:
    - **Follows**: PY102-USE-PROTOCOLS, Y104-DEPENDENCY-INVERSION, PY301
    - **Avoids**: PZ113-MIXED-SYNC-ASYNC
  - **Dependencies**: P004
  - **Validation**: mypy on the helpers (the fakes subclass the protocol); exercised by P008's tests.

- [x] **P008-AGENT**: `ClaudeAgent`: one call per real play, delegation, availability, fallbacks and records.
  - **Purpose**: the agent of L006 (F009 to F012, Q007 to Q010).
  - **Interface/contract notes**: `ClaudeAgent(client, *, settings, fallback, on_call=None)`; `availability`, `available`; `ClaudeCall`, `FallbackReason`, `Availability`.
  - **Implements**: F009 to F012, C007, A009, A010, M006, M007, M009, E001 to E008, E010, E012, E016, N001, N003, N005.
  - **Files affected**:
    - **W017**: `backend/ai/src/backgammon_ai/llm/agent.py` (create)
    - **W018**: `backend/ai/tests/test_llm_agent.py` (create)
    - **W019**: `backend/ai/tests/test_llm_agent_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y103-DEPENDENCY-INJECTION, PY102, PY509-DONT-CATCH-ALL, PY606-SLOTS, Y404, Y414
    - **Avoids**: Z303-OVER-MOCKING, Z300-TESTING-IMPLEMENTATION, PZ113
  - **Dependencies**: P005, P006, P007
  - **Validation**: U011 to U018, U028; `uv run pytest backend/ai/tests/test_llm_agent.py backend/ai/tests/test_llm_agent_properties.py`.

### Work Package: The SDK and the environment

- [x] **P009-ANTHROPIC-CLIENT**: The SDK adapter and its builder.
  - **Purpose**: one `client.beta.messages.create` call per request, with the cache breakpoint, the effort, the schema, adaptive thinking and the refusal fallback; the SDK's errors become `ClaudeError`s (F008, L004, L005, Q005, Q006).
  - **Interface/contract notes**: `AnthropicClaudeClient(client: AsyncAnthropic)`; `anthropic_client(api_key, *, http_client=None)` with `TIMEOUT = 60.0`, `RETRIES = 1`; `REFUSAL_FALLBACK_BETA`.
  - **Implements**: F008, C006, A007, A008, E003, E005, E006, N004, N006.
  - **Files affected**:
    - **W020**: `backend/ai/src/backgammon_ai/llm/anthropic_client.py` (create)
    - **W021**: `backend/ai/tests/test_llm_anthropic_client.py` (create)
    - **W016**: `backend/ai/tests/ai_test_claude.py` (modify: the fake Messages API transport)
  - **Code quality**:
    - **Follows**: PY500-SPECIFIC-EXCEPTIONS (most specific first), PY502-RAISE-FROM, Y405-MOCKING (the external API only), Y103
    - **Avoids**: Z303 (no mock of the SDK: the real client over a fake transport)
  - **Dependencies**: P007
  - **Validation**: U019 to U022; `uv run pytest backend/ai/tests/test_llm_anthropic_client.py`.

- [x] **P010-ENVIRONMENT**: Building the client and the agent from the environment, and the tests' safety net.
  - **Purpose**: the only code that reads `BG_ANTHROPIC_API_KEY` (F013, N002, N003, Q014).
  - **Interface/contract notes**: `client_from_environ(environ, *, http_client=None)`; `claude_agent_from_environ(environ, *, on_call=None, http_client=None)`.
  - **Implements**: F013, C008, A011, A012, E011, R001.
  - **Files affected**:
    - **W022**: `backend/ai/src/backgammon_ai/llm/environment.py` (create)
    - **W023**: `backend/ai/tests/test_llm_environment.py` (create)
    - **W024**: `backend/ai/tests/conftest.py` (create: no key, a dead base URL)
  - **Code quality**:
    - **Follows**: Y103 (the agent never reads the environment), Y406-INTEGRATION-TESTS
    - **Avoids**: PZ201
  - **Dependencies**: P008, P009
  - **Validation**: U023, I002.

- [x] **P011-PACKAGE-EXPORTS**: The package's public names and its extra.
  - **Purpose**: `backgammon_ai.llm` exports exactly its modules' public names (F016, U025).
  - **Implements**: F016, C011.
  - **Files affected**:
    - **W005**: `backend/ai/src/backgammon_ai/llm/__init__.py` (modify)
    - **W025**: `backend/ai/tests/test_llm_package.py` (create)
  - **Code quality**:
    - **Follows**: PY201-PUBLIC-API, PY202-EXPLICIT-EXPORTS
    - **Avoids**: Z101-CIRCULAR-DEPS
  - **Dependencies**: P010
  - **Validation**: U025; `uv run lint-imports`.

### Work Package: Arena

- [x] **P012-ARENA-ENTRY**: Register `claude` when the extra is installed; refuse it when unavailable.
  - **Purpose**: `backgammon-arena claude heuristic` with a fake client in the tests, and with a real key when the owner chooses (F014, Q012).
  - **What to do**:
    1. `registry.py`: `_claude_bots()` and `_build_claude`, after `pubeval`; the doctest shows `REGISTRY.names[:3]`; the docstrings mention `claude`.
    2. `cli.py`: an `InvalidConfigurationError` raised while seating becomes `backgammon-arena: error: ...`, status 2.
    3. Tests: U026, I001, I003.
  - **Implements**: F014, C009, E015.
  - **Files affected**:
    - **W026**: `backend/ai/src/backgammon_ai/arena/registry.py` (modify)
    - **W027**: `backend/ai/src/backgammon_ai/arena/cli.py` (modify)
    - **W028**: `backend/ai/tests/test_llm_arena.py` (create)
  - **Code quality**:
    - **Follows**: Y105-OPEN-CLOSED (a new entry, the loop untouched), Y103
    - **Avoids**: Z100, PZ201
  - **Dependencies**: P011
  - **Validation**: U026, I001, I003; `uv run pytest backend/ai/tests/test_llm_arena.py backend/ai/tests/test_arena_registry.py backend/ai/tests/test_arena_cli.py`; `uv run lint-imports`.

### Work Package: Docs

- [x] **P013-ADR-014**: Write and accept ADR-014, Claude opponent and cost controls.
  - **Purpose**: record the decisions that cross the package's boundary, for a guests-only product (S009, Q010, Q015).
  - **Implements**: F017, S009.
  - **Files affected**:
    - **W029**: `.knowledge/artifacts/architecture/ADR-014-claude-opponent-and-cost-controls.md` (create)
    - **W030**: `.knowledge/artifacts/architecture/architecture.md` (modify: the ADR list and the cost row)
  - **Code quality**:
    - **Follows**: the ADR skill and `.claude/rules/knowledge-docs.md` (one H1, links within the folder)
    - **Avoids**: rewriting ADR-012
  - **Dependencies**: P012
  - **Validation**: `make docs`.

- [x] **P014-DOCS**: The AI chapter's page, the indexes, the README and `AGENTS.md`.
  - **Purpose**: S012, Q016.
  - **Implements**: F017.
  - **Files affected**:
    - **W031**: `.knowledge/03-ai/07-claude.md` (create)
    - **W032**: `.knowledge/03-ai/index.md` (modify)
    - **W033**: `.knowledge/03-ai/03-bot-ladder.md` (modify)
    - **W034**: `.knowledge/index.md` (modify)
    - **W035**: `backend/ai/README.md` (modify)
    - **W036**: `AGENTS.md` (modify)
  - **Code quality**:
    - **Follows**: `.claude/rules/knowledge-docs.md`
    - **Avoids**: links outside the folder
  - **Dependencies**: P013
  - **Validation**: `make docs` (warnings are errors).

- [x] **P015-FINAL-VALIDATION**: Every gate, and the plan's log.
  - **Purpose**: S011.
  - **Dependencies**: P014
  - **Validation**: I004: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`; `uv run pre-commit run --files <every created or changed file>`; the AI package at 100% coverage.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/pyproject.toml` — Modify — the `llm` extra — F001 — P001
- [x] **W002**: `pyproject.toml` — Modify — the constraint, the source, the dev group, the contracts — F001, F015 — P001, P002
- [x] **W003**: `uv.lock` — Modify — four packages — F001 — P001
- [x] **W004**: `backend/ai/tests/test_package.py` — Modify — required dependencies — F001 — P001
- [x] **W005**: `backend/ai/src/backgammon_ai/llm/__init__.py` — Create — the package — C011 — P003 to P011
- [x] **W006**: `backend/ai/src/backgammon_ai/llm/errors.py` — Create — M008 — P003
- [x] **W007**: `backend/ai/tests/test_llm_errors.py` — Create — U024 — P003
- [x] **W008**: `backend/ai/src/backgammon_ai/llm/settings.py` — Create — C002 — P004
- [x] **W009**: `backend/ai/tests/test_llm_settings.py` — Create — U001 to U004 — P004
- [x] **W010**: `backend/ai/src/backgammon_ai/llm/prompt.py` — Create — C003 — P005
- [x] **W011**: `backend/ai/tests/test_llm_prompt.py` — Create — U005 to U009 — P005
- [x] **W012**: `backend/ai/tests/test_llm_prompt_properties.py` — Create — U027 — P005
- [x] **W013**: `backend/ai/src/backgammon_ai/llm/reply.py` — Create — C004 — P006
- [x] **W014**: `backend/ai/tests/test_llm_reply.py` — Create — U010 — P006
- [x] **W015**: `backend/ai/src/backgammon_ai/llm/client.py` — Create — C005 — P007
- [x] **W016**: `backend/ai/tests/ai_test_claude.py` — Create — T002 — P007, P009
- [x] **W017**: `backend/ai/src/backgammon_ai/llm/agent.py` — Create — C007 — P008
- [x] **W018**: `backend/ai/tests/test_llm_agent.py` — Create — U011 to U018 — P008
- [x] **W019**: `backend/ai/tests/test_llm_agent_properties.py` — Create — U028 — P008
- [x] **W020**: `backend/ai/src/backgammon_ai/llm/anthropic_client.py` — Create — C006 — P009
- [x] **W021**: `backend/ai/tests/test_llm_anthropic_client.py` — Create — U019 to U022 — P009
- [x] **W022**: `backend/ai/src/backgammon_ai/llm/environment.py` — Create — C008 — P010
- [x] **W023**: `backend/ai/tests/test_llm_environment.py` — Create — U023, I002 — P010
- [x] **W024**: `backend/ai/tests/conftest.py` — Create — N002 — P010
- [x] **W025**: `backend/ai/tests/test_llm_package.py` — Create — U025 — P011
- [x] **W026**: `backend/ai/src/backgammon_ai/arena/registry.py` — Modify — F014 — P012
- [x] **W027**: `backend/ai/src/backgammon_ai/arena/cli.py` — Modify — F014 — P012
- [x] **W028**: `backend/ai/tests/test_llm_arena.py` — Create — U026, I001, I003 — P012
- [x] **W029**: `.knowledge/artifacts/architecture/ADR-014-claude-opponent-and-cost-controls.md` — Create — S009 — P013
- [x] **W030**: `.knowledge/artifacts/architecture/architecture.md` — Modify — the ADR list, the cost row — P013
- [x] **W031**: `.knowledge/03-ai/07-claude.md` — Create — F017 — P014
- [x] **W032**: `.knowledge/03-ai/index.md` — Modify — P014
- [x] **W033**: `.knowledge/03-ai/03-bot-ladder.md` — Modify — P014
- [x] **W034**: `.knowledge/index.md` — Modify — P014
- [x] **W035**: `backend/ai/README.md` — Modify — P014
- [x] **W036**: `AGENTS.md` — Modify — the variables — P014

## 5. Integration Points (G###) (Optional)

- **G001-ARENA**: the arena seats `claude` through `AgentBot` and `AgentSeat`, on one event loop per run (BG-31); implemented in P012.
- **G002-HEURISTIC**: every fallback and every cube decision is `policy_decision(HeuristicPolicy(), request)` (BG-32); P008, P010.
- **G003-M5-PRODUCT**: the bot picker reads `available`; the commentary panel and the global budget subscribe to `ClaudeCall`s through `on_call`; the composition root builds the agent with `claude_agent_from_environ` (ADR-014); not built here.

## 6. Testing Checkpoints (K###)

- [x] **K001-DEPENDENCIES-AND-CONTRACTS**
  - **After step**: P002
  - **Run**: `uv sync --locked`; `uv run lint-imports`; `uv run pytest backend/ai/tests/test_package.py`
  - **Validates**: F001, F015
- [x] **K002-TEXT**
  - **After step**: P006
  - **Run**: `uv run pytest backend/ai`; `uv run mypy backend/ai/src backend/ai/tests`; `uv run ruff check backend/ai`
  - **Validates**: U001 to U010, U024, U027
- [x] **K003-AGENT**
  - **After step**: P008
  - **Run**: as K002
  - **Validates**: U011 to U018, U028
- [x] **K004-SDK**
  - **After step**: P011
  - **Run**: as K002, and `uv run lint-imports`; `cd backend/ai && uv run deptry src`
  - **Validates**: U019 to U025, I002
- [x] **K005-ARENA**
  - **After step**: P012
  - **Run**: `make test-backend`; `uv run lint-imports`
  - **Validates**: U026, I001, I003
- [x] **K006-ALL-GATES**
  - **After step**: P015
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`; `uv run pre-commit run --files <changed files>`
  - **Validates**: S011, I004

## 7. Commit Points (X###)

Squashed into a single BG-34 commit after review; left unchecked here, as nothing is committed before the owner's review.

- [ ] **X001-DEPENDENCIES-AND-CONTRACTS**: squashed into a single BG-34 commit after review
  - **After step**: P002
  - **Includes files**: W001 to W004
  - **Message template**: `build(ai): add the llm extra and its import contracts (BG-34)`
- [ ] **X002-CLAUDE-AGENT**: squashed into a single BG-34 commit after review
  - **After step**: P011
  - **Includes files**: W005 to W025
  - **Message template**: `feat(ai): add ClaudeAgent behind the llm extra, tested with fake clients (BG-34)`
- [ ] **X003-ARENA**: squashed into a single BG-34 commit after review
  - **After step**: P012
  - **Includes files**: W026 to W028
  - **Message template**: `feat(ai): register the claude bot in the arena (BG-34)`
- [ ] **X004-DOCS**: squashed into a single BG-34 commit after review
  - **After step**: P014
  - **Includes files**: W029 to W036, the spec and this plan
  - **Message template**: `docs: add ADR-014 and the Claude opponent's page (BG-34)`

## 8. Final Validation & Acceptance

- Functional validation: F001 to F017.
- Non-functional validation: N001 to N010.
- Edge cases: E001 to E016.
- Manual testing: none in this ticket (I005 needs the owner's key and OK; the page says how).
- Acceptance criteria: S001 to S012.

## 9. Rollback Plan

- Safe stop points: X001 to X004 (not committed: the working tree is the only state).
- Revert procedure: the new package and its tests are self-contained; reverting the shared edits listed in Q017 restores BG-32's state; `uv lock` after reverting the root and AI `pyproject.toml` removes the four packages.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- None open. Two refinements, recorded in the spec: the SDK contract allows `backgammon_ai.llm.anthropic_client` only, narrower than the whole package, with an `HttpClient` alias so that `environment.py` names the HTTP client's type without importing the SDK (F015, A008, Q013); and the shared-file list gained `test_arena_package.py` and `04-arena.md` (Q017).

## Lessons Learned

- A protected import-linter contract on an external package fails ("not present in the graph") until something imports it: validate it once its importer exists.
- `pytest.raises(match=...)` reads a regular expression: escape messages that hold parentheses.
- Coverage cannot see a subprocess. The registry without the SDK is tested in a fresh interpreter, and its line is a conditional expression that the in-process run covers.
- The SDK retries a timeout after its own backoff, about half a second; a fake API error that sends `retry-after-ms: 1` is retried at once, which keeps the error tests fast.
- On this machine Python's TLS store rejects the corporate proxy's certificate; `curl`, which uses the system's certificates, reads PyPI's JSON for the upload dates.

## Key Decisions and Deviations From Plan

- P002's contracts were validated at K004 instead of K001: the SDK contract needs its importer, the adapter of P009.
- The agent records the effort and the output cap of the call itself (its `ClaudeRequest`), not settings read again after the call, so a settings change during a call cannot mislabel its record.
- `test_arena_package.py`: the test that builds every registered bot sets a placeholder key, since `claude` refuses to build without one; nothing there decides.
- `04-arena.md`: one sentence corrected: the fake-client run replaces the built-in `claude`, because `REGISTRY.with_bot(...)` refuses a name twice.
- `.env.example` is not written (spec Q016): the hand-off gives its lines.
- Upload dates, checked on PyPI's JSON: `anthropic` 2.19.0 (2026-12-09), `docstring-parser` 0.18.0 (2026-04-14), `jiter` 0.19.0 (2026-11-06), `sniffio` 1.3.1 (2024-02-25). The rest of the SDK's dependencies were already locked: all predate 2026-12-10 except `idna` 3.22 (2026-12-10 23:00 UTC, 14 calendar days before 2026-12-24), which the server's stack had locked before this ticket.

## Validation Results

- **K001 to K005** passed as recorded in the steps; K001's `uv run lint-imports` ran at K004 (see above).
- **New tests:** 173, doctests included (`pytest --co` over `test_llm_*.py` and `backgammon_ai/llm`), among them two Hypothesis properties.
- **`make check`:** passed. Ruff and its format check; 19 import contracts kept; mypy `--strict` on every package; deptry; backend 4,347 tests passed with 100.00% line and branch coverage (the engine at 100%); frontend 48 files, 1,316 tests; 170 context XML files valid; the contract and the generated client up to date.
- **`make test-properties`:** passed, 4,347 tests at the `ci` profile (2,000 examples per property) in 7 min 16 s.
- **`make docs`:** passed with warnings as errors; ADR-014, `07-claude.md` and the API pages of the nine `backgammon_ai.llm` modules render.
- **`uv run lint-imports`:** 19 contracts kept, 0 broken.
- **`uv run pre-commit run --files`** on the 40 files created or changed: passed.
- **No network:** every SDK call in the tests went to `httpx2.MockTransport`; the agent's and the arena's tests used in-memory clients; the conftest kept `BG_ANTHROPIC_API_KEY` out and pointed the SDK at `http://127.0.0.1:9`. The only network traffic of the ticket was PyPI and npm (installs, and PyPI's JSON for the upload dates).
