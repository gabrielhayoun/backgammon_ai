# Spec: Policy and Agent contracts, RandomPolicy and process-pool agents

**File:** `.knowledge/artifacts/tickets/BG-20/spec.md`
**Task ID:** BG-20
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Create `backend/ai` (`backgammon_ai`), the AI package, with its two contracts:
  - a synchronous `Policy` (`choose_play`, `cube_action`, `respond_double`), for code that computes;
  - an asynchronous `Agent` (`decide(DecisionRequest) -> Decision`), for seats.

  Around them, the package provides:
  - the decision vocabulary both contracts share: `DecisionRequest`, `Decision`, their kinds and actions, `pending_decision` (which builds a request from a match state) and `to_command` (which turns a decision into an engine command);
  - the rule by which policy bots answer resignation offers;
  - `RandomPolicy`, the first bot;
  - `PolicyPool`, a spawn-based process pool that heals itself;
  - `PolicyAgent`, which runs any policy in that pool under a deadline and falls back to an injected policy whenever the pool cannot answer.

  ADR-012 records the decisions, and a new knowledge chapter, `03-ai`, explains them.
- **Problem.** Bots are CPU-bound pure Python, and the server is a single asyncio process (ADR-005). A bot that thinks on the event loop stalls every match, and threads do not help under the GIL. The same bots must also run offline (the arena, the search, training) where asynchronous code is overhead. A slow, crashing or buggy bot must never stall a match (FR-303). The platform lane (BG-22) needs a seat contract for bot seats now, and every other bot (BG-32, BG-33, BG-34) builds on these contracts.
- **Goals.**
  - Two small protocols that never mix synchronous and asynchronous code (PZ113), and one vocabulary of decisions that both use and that maps exactly onto the engine's phases and commands.
  - An agent that keeps the event loop free, answers within its deadline whatever the policy does, and whose pool recovers by itself from crashes and stuck workers.
  - Deterministic, seeded bots whose decisions are the same in-process and in a worker.
  - The blueprint's open question on resignation answers settled (ADR-012).
  - Tests with real spawned workers that stay fast (a few seconds) and do not flake.

## Success Criteria

- **S001-TWO-PROTOCOLS**: a `Policy` protocol (`choose_play`, `cube_action`, `respond_double`) and an `Agent` protocol (`decide(DecisionRequest)` returning a `Decision`) are defined separately; `DecisionRequest` and `Decision` are frozen value objects covering play, cube (double, take, drop) and resignation decisions (AC 1).
- **S002-RANDOM-POLICY**: `RandomPolicy` picks uniformly among `legal_plays()` using an injected, seeded random source; the same seed gives the same choices (AC 2).
- **S003-POOLED-AGENT**: `PolicyAgent` runs its policy in a spawn-based process pool; when the deadline passes or a worker fails, it returns the fallback policy's decision (AC 3).
- **S004-INJECTED-FALLBACK**: the fallback policy is injected; production wiring will use `HeuristicPolicy` once BG-32 lands, and the tests inject `RandomPolicy` or scripted policies (AC 4).
- **S005-RESPONSIVE-LOOP**: a test shows the event loop keeps running while a slow policy thinks (AC 5).
- **S006-ADR-012**: ADR-012 (Policy/Agent split and the process pool) is written and accepted, and settles how policy bots answer resignation offers (AC 6).
- **S007-DECLARED-DEPENDENCIES**: `backgammon_ai` declares only what it imports: the engine, and nothing else yet (numpy arrives with BG-33, the Anthropic SDK through the `[llm]` extra with BG-34); deptry and import-linter agree (AC 7).
- **S008-RECOVERY**: the pool recovers from a crashed worker and from a stuck one; after either, the next decision is answered by the policy, and no stuck worker survives (design guidance).
- **S009-QUALITY-GATES**: `make check`, `make test-properties`, `make docs` and `uv run lint-imports` pass; backend coverage stays at least 90% and the engine at 100% (DoD).
- **S010-DOCUMENTED**: reST docstrings on every public name, with runnable examples; the `03-ai` chapter (the contracts, the process pool, the bot ladder) is mirrored into the docs site; the indexes, the architecture overview and `AGENTS.md` list what changed (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-PACKAGE**: `backend/ai` is a uv workspace member named `backgammon-ai`, importable as `backgammon_ai`, built with `uv_build`, shipping `py.typed`, with a README. It depends on `backgammon-engine` only, as a workspace source. The package root re-exports every public name of its modules and `__version__` (PY200, PY201).
- **F002-KINDS-AND-ACTIONS**: `DecisionKind` has four members, one per phase of the match that awaits a seat: `ROLL` (`TURN_START`), `PLAY` (`AWAITING_PLAY`), `RESPOND_DOUBLE` (`CUBE_OFFERED`) and `RESPOND_RESIGN` (`RESIGN_OFFERED`). `Action` has seven members: `ROLL`, `DOUBLE`, `PLAY`, `TAKE`, `DROP`, `ACCEPT` and `REJECT`. `DecisionKind.actions` gives the actions that can answer each kind (Q002).
- **F003-DECISION-REQUEST**: `DecisionRequest(state, options, plays=())` is a frozen, slotted, keyword-only dataclass.
  - `state` is the match.
  - `options` is the set of actions allowed now.
  - `plays` holds the legal plays of a play request, in `legal_plays()` order, so a play's id is its index (ADR-003).
  - Its `kind`, `side` (the side that owes the decision) and `game` (the game in progress) are derived from the state.
  - `allows(decision)` tells whether a decision answers it.
  - Building one checks V001 to V004 (Q002, Q004).
- **F004-DECISION**: `Decision(action, play_id=None)` is a frozen, slotted, keyword-only dataclass; it checks V005.
- **F005-PENDING-DECISION**: `pending_decision(state)` returns the request the match awaits from a seat, or `None` in `GAME_OVER` and `MATCH_OVER`. It asks the engine, never re-implementing a rule:
  - the legal plays from `legal_plays()`;
  - whether the side on turn may double from the decider, which accepts or refuses an `OfferDouble` (L001, L002).
- **F006-FORCED-DECISION**: `forced_decision(request)` returns the only answer a request allows (a roll when doubling is not allowed, or play id 0 when the roll has a single legal play), or `None` when there is a choice.
- **F007-TO-COMMAND**: `to_command(request, decision, roll=...)` returns the engine command a decision stands for, from the side that owes it:
  - `Roll`, with dice drawn from `roll()` only for a roll;
  - `OfferDouble`, `SubmitPlay`, `TakeDouble`, `DropDouble`, `AcceptResignation` or `RejectResignation` for the other actions.

  It refuses a decision the request does not allow with `InvalidDecisionError`, through `check_decision(request, decision)`, which raises with a message that says what was allowed (Q005).
- **F008-POLICY-PROTOCOL**: `Policy` is a `typing.Protocol` with three synchronous methods, each taking the request:
  - `choose_play(request) -> PlayId`;
  - `cube_action(request) -> CubeAction` (`DOUBLE` or `ROLL`);
  - `respond_double(request) -> DoubleResponse` (`TAKE` or `DROP`).

  It is asked only when there is a real choice (Q003).
- **F009-POLICY-DECISION**: `policy_decision(policy, request)` returns the decision a policy bot makes:
  - the forced decision, or the resignation rule's answer, without asking the policy;
  - otherwise the policy's answer, checked against the request; an answer the request does not allow raises `InvalidDecisionError`.

  It runs in-process for the arena and the fallback, and is what the workers run (L006, Q014).
- **F010-AGENT-PROTOCOL**: `Agent` is a `typing.Protocol` with one asynchronous method, `decide(request) -> Decision`.
- **F011-RESIGNATION-RULE**:
  - `best_reachable_level(board, winner)` returns the most `winner` could still win the game by (L003).
  - `answer_resignation(request)` accepts an offer worth at least that much (with the cube as it stands, and in a match counting only the points the side still needs), and rejects it otherwise (L004).
  - It raises `InvalidRequestError` when no resignation is offered.
  - Policy bots never offer to resign (Q006).
- **F012-RANDOM-POLICY**: `RandomPolicy(rng)` draws a key from the injected `random.Random` once. Each play is then chosen uniformly among the request's plays, by a generator seeded with that key and the match state (L005). It never doubles and always takes. It is stateless and picklable, so the same seed gives the same choices in-process and in a worker (Q007, Q008).
- **F013-POLICY-POOL**: `PolicyPool(workers=None)` owns one `ProcessPoolExecutor` with a spawn context, sized to the cores by default, whose workers start on first use.
  - `await pool.decide(policy, request, deadline=...)` runs `policy_decision` in a worker and returns its decision.
  - Otherwise it raises one of: `DeadlineExceededError` (the deadline passed), `WorkerLostError` (a worker died, or the executor was stopped beneath it), `PolicyFailedError` (the policy raised, answered wrongly or could not be pickled) or `PoolClosedError`.
  - After a crash, or a missed deadline whose decision had started, it replaces its executor and stops the old one (L007, L008, Q011).
  - `close()` stops every worker; the pool is a context manager (Q009).
- **F014-POLICY-AGENT**: `PolicyAgent(policy, *, pool, fallback, deadline)` implements `Agent`.
  - Forced decisions and resignation answers are decided in-process at once.
  - Every other decision goes to the pool under the deadline.
  - On any `PolicyPoolError` it logs a warning and returns `policy_decision(fallback, request)`, computed in-process (L009, Q010, Q012).
- **F015-ERRORS**: `errors.py` holds one hierarchy rooted in `AiError`:
  - `InvalidRequestError`, `InvalidDecisionError` and `InvalidConfigurationError` (each also a `ValueError`);
  - `PolicyPoolError`, with `DeadlineExceededError`, `WorkerLostError`, `PolicyFailedError` and `PoolClosedError` (Q016).
- **F016-IMPORT-CONTRACTS**: two import-linter contracts (Q015):
  - the AI package never imports the protocol, the server, the Anthropic SDK (until BG-34), or a web or database framework;
  - the contract modules (`agent`, `decisions`, `errors`, `policy`, `resignation`, `policies`) never import `pool`, `policy_agent`, `asyncio`, `concurrent` or `multiprocessing`.
- **F017-WORKSPACE-WIRING**: the shared configuration learns the new package (Q017):
  - `Makefile` `PY_PACKAGES`;
  - in the root `pyproject.toml`, coverage `source_pkgs`, import-linter `root_packages`, and pytest `pythonpath` (for the test policies that workers import);
  - `docs/conf.py` `autoapi_dirs` and `MIRRORED_SECTIONS`, and a `docs/index.md` toctree.
- **F018-ADR-012**: ADR-012 is written, accepted, and listed wherever ADRs are listed: the architecture overview and the blueprint's references.
- **F019-DOCS-CHAPTER**: `.knowledge/03-ai/` ("AI players"): an index, then pages on the agent contracts, the process pool and the bot ladder. It is listed in the master index and mirrored into the Sphinx site (Q018).

**Non-Functional Requirements**

- **N001-NON-BLOCKING**: no policy runs on the event loop except the fallback, which must be fast; a ticker coroutine keeps ticking while a slow policy thinks (S005).
- **N002-BOUNDED-LATENCY**: `PolicyAgent.decide` returns within its deadline plus the fallback's time, plus a few milliseconds to stop a failed executor.
- **N003-DETERMINISM**: a seeded policy makes the same decisions for the same requests; a decision made in a worker equals the one made in-process.
- **N004-IMMUTABILITY-AND-TYPES**:
  - value objects are frozen, slotted dataclasses (PY301, PY319);
  - kinds and actions are enums, and policy answers `Literal` subsets of them (PY107);
  - play ids are the engine's `PlayId` (PY105);
  - mypy `--strict` passes with no `Any` (PY109, PY118).
- **N005-DEPENDENCIES**: runtime dependency on the engine only; no new dev tool or plugin; asynchronous tests use `asyncio.run` (D003).
- **N006-TEST-TIME**: the AI tests stay quick: about 12 s of wall time for the whole suite on a lightly loaded machine, most of it spent starting worker processes, with about 4 s of CPU. Pools are reused per test module, success paths use generous deadlines (answered as soon as ready), and failure paths use short deadlines with policies much slower than them.
- **N007-NO-LEAKS**: no worker survives a pool's `close()`; the suite stays green with `filterwarnings = ["error"]`.
- **N008-COVERAGE**: backend coverage at least 90%; the engine stays at 100%; the AI package's code runs in-process in the tests, including what workers run, and is fully covered.
- **N009-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples where they help (PY405, Y413), none of them spawning processes.
- **N010-PORTABILITY**: the spawn start method on every platform (macOS for development, Linux in CI and Docker).

**Dependencies**

- **D001-ENGINE**: from `backgammon_engine`:
  - `MatchState`, `GameState`, `Phase`, `Side`, `Board`, `Dice`, `Play` and `PlayId`;
  - `legal_plays`;
  - `MatchDecider` with `OfferDouble` and `CubeUnavailableError`, for the cube;
  - the commands, for `to_command`;
  - `WinLevel` and `game_points`, for the resignation rule;
  - `OFF`, `BAR` and `POINTS`.
- **D002-STANDARD-LIBRARY**: `asyncio`, `concurrent.futures` (`ProcessPoolExecutor`, `BrokenProcessPool`), `multiprocessing` (the spawn context), `logging`, `random`, `enum`, `dataclasses`, `typing`.
- **D003-TOOLING**: pytest, Hypothesis, coverage, mypy, ruff, import-linter and deptry from `uv.lock`; nothing is added. No asyncio test plugin: tests call `asyncio.run`.
- **D004-PARALLEL-TICKETS**: BG-19 (`backend/protocol`) edits the same shared files in parallel. Every edit here is small and additive, so the later rebase is mechanical.
- **D005-DOWNSTREAM**:
  - BG-22 drives agent seats with `pending_decision` and `Agent.decide`;
  - BG-31's arena runs policies in-process with `policy_decision` and `to_command`;
  - BG-32 and BG-33 implement `Policy`, and Heuristic becomes the production fallback;
  - BG-34's `ClaudeAgent` implements `Agent`, using `forced_decision`, `allows` and a policy fallback.

**Edge Cases**

- **E001-FORCED-PLAY**: a roll with a single legal play is answered with play id 0, without the policy or the pool.
- **E002-NO-DOUBLE-ALLOWED**: in the Crawford game, when the opponent owns the cube, when the cube is at the maximum, or when the maximum is 1, a roll request allows only `ROLL`, which is forced.
- **E003-DOUBLE-ALLOWED**: with a centred cube, or a cube the side owns, below the maximum, the policy decides between `DOUBLE` and `ROLL`.
- **E004-RESIGNATION-OFFERS**: offers before and after rolling, at each level; with the cube centred or turned; under the Jacoby rule; in a match where the offer wins the match.
- **E005-NO-DECISION-PENDING**: a new match (no game yet), between games and after the match: no request.
- **E006-POLICY-RAISES**: the agent falls back; the worker survives.
- **E007-ANSWER-NOT-ALLOWED**: a play id out of range, or a double the request does not allow: `InvalidDecisionError` in-process, a fallback in the agent.
- **E008-UNPICKLABLE-POLICY**: the pool cannot send it; the agent falls back; the pool stays healthy.
- **E009-WORKER-CRASH**: the agent falls back, and the pool replaces its executor; decisions running beside it fall back too.
- **E010-DEADLINE-PASSED**: the agent falls back. If the decision had started, the pool replaces its executor and stops the stuck worker; if it was still queued, it is dropped and nothing else is touched.
- **E011-CONCURRENT-DECISIONS**: more decisions than workers queue up, and all are answered.
- **E012-CLOSED-POOL**: deciding on a closed pool raises `PoolClosedError`, and the agent falls back; closing twice is harmless.
- **E013-CANCELLED-CALLER**: cancelling the task that awaits `decide` cancels the decision (a running one finishes in its worker) and propagates `CancelledError`; nothing falls back, and the pool is not replaced.
- **E014-FIRST-DECISION**: the first decision on a fresh executor pays the spawn time of a worker; deadlines must allow for it.

**Out of Scope**

- `HeuristicPolicy` (BG-32), `PubEvalPolicy` (BG-33), the arena CLI and its registry (BG-31), the Claude agent and the `[llm]` extra (BG-34), the cube strategy and evaluators (M4).
- Wiring agents into match sessions, acting-seat logic, the production deadline and the pool's size (BG-22, BG-29); warming the pool up at startup (BG-22 may add it).
- Agents that offer to resign or forfeit.
- Retrying a failed decision on a fresh executor; a circuit breaker for a policy that keeps failing.

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves of the module graph upwards: the errors; the decision vocabulary and its builder; the resignation rule; the `Policy` protocol with `policy_decision`; `RandomPolicy`; then the pool and the agent with real spawned workers; then the package API, the import contracts, the docs and ADR-012.
- **The contracts.** `Policy` and `Agent` are `typing.Protocol`s with `__slots__ = ()`, as the standard library's protocols have. The package's own implementations subclass them explicitly and mark their methods with `typing.override`, so mypy checks conformance where each class is defined (PZ110), and parameters a method ignores need no suppression (Q003).
- **Asking the engine.** The vocabulary re-implements no rule. A request's plays come from `legal_plays()`, whether a double is allowed comes from the decider, and every decision maps onto exactly one engine command, which the decider checks again (ADR-004).
- **The pool.** `PolicyPool` submits `policy_decision` and its arguments to a spawn-based `ProcessPoolExecutor` and wraps the future, which is what `loop.run_in_executor` does, keeping the future so that it can tell whether a decision had started. It awaits the result with `asyncio.wait_for`, and replaces its executor after a crash or a missed deadline on a started decision (L007, L008).
- **Workers.** Workers run `policy_decision`, a public, module-level function covered in-process, so no logic lives only in a worker. Test policies that must run in workers (slow, crashing, failing) live in a helper module on pytest's `pythonpath`, which spawned workers inherit through `sys.path` (Q013, Q014).
- **Technology.** The standard library only, plus the engine. Hypothesis (6.177) for properties, pytest for the rest, from `uv.lock`.
- **Integration points.**
  - New: `backend/ai/` (`pyproject.toml`, `README.md`, `src/backgammon_ai/`, `tests/`).
  - Shared: root `pyproject.toml`, `Makefile`, `docs/conf.py`, `docs/index.md`, `.knowledge/index.md`, `AGENTS.md`, `uv.lock` (regenerated by `uv sync`).
  - Docs: `.knowledge/03-ai/`, `.knowledge/artifacts/architecture/` (ADR-012, `architecture.md`), the blueprint's ADR references.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package's allowed dependencies; the server's application imports only the agent contract)
- `ADR-003 - Server-authoritative legal-move graph` (a play is named by its id, the index in `legal_plays()`)
- `ADR-004 - Event-sourced match decider` (decisions become commands that the decider checks; randomness is injected)
- `ADR-005 - Real-time protocol` (bot decisions come back through the match's queue; the kinds mirror the client messages)
- `ADR-012 - Policy/Agent split and the process pool` (new, accepted: the decisions of this spec that cross package boundaries)

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y101-INTERFACE-SEGREGATION: two protocols; resignation answers are not part of `Policy`.
  - Y103-DEPENDENCY-INJECTION: the pool, the fallback, the deadline and the random source are injected.
  - Y205-OBJECT-POOL: `PolicyPool`, shared by every agent.
  - Y220-STRATEGY-PATTERN: policies.
  - Y200-FACTORY-METHOD: `pending_decision` builds requests.
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: one concept per module (vocabulary, resignation, policy, agent, pool, policy agent).
  - Tests: Y414-PROPERTY-TESTING, Y415-TDD, Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS (real workers), Y410-ISOLATION, Y411-FAST-TESTS, Y412-TEST-HELPERS, Y413-DOCTEST, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z113-SPECULATIVE-GENERALITY: no evaluator, registry, retry or warm-up yet.
  - Z203-MISSING-ABSTRACTION: one vocabulary serves the session, the arena and every agent.
  - Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING: real workers, real states, no mocks.
  - Z305-SLOW-TESTS: shared pools and short failure deadlines.
  - Z308-TEST-CODE-IN-PRODUCTION: test policies live in the tests folder.
  - Z100-TIGHT-COUPLING: sessions see `Agent`, never the pool.
- **Python:**
  - PY102-USE-PROTOCOLS, PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS, PY105-NEWTYPE (`PlayId`), PY107-LITERAL-TYPES, PY108-FINAL.
  - PY302-PURE-FUNCTIONS (policies and the rule), PY603-DICT-LOOKUPS (actions to commands), PY111-TYPE-NARROWING.
  - PY201-PUBLIC-API, PY400 to PY405.
  - PY501-EXCEPTION-HIERARCHY, PY502-RAISE-FROM, PY507-CUSTOM-EXCEPTIONS, PY510-LOGGING-EXCEPTIONS, PY512-VALIDATION-EXCEPTIONS, PY513-ERROR-MESSAGES.
- **Python anti-patterns avoided:**
  - PZ113-MIXED-SYNC-ASYNC.
  - PZ115-DATACLASS-WITH-BEHAVIOR: requests and decisions hold data and their invariants; the logic lives in functions and plain classes.
  - PZ201-GLOBAL-STATE: no module-level random generator.
  - PZ103-TYPE-CASTING-WITHOUT-VALIDATION: optional fields are narrowed by checks.
  - PZ110-MISSING-PROTOCOL-METHODS: explicit protocol subclasses.

## Detailed Component Design

- **C001-ERRORS**: `errors.py`.
  - `AiError(Exception)`: base of every error the package raises on purpose.
  - `InvalidRequestError(AiError, ValueError)`: a request built from inconsistent data, or asked something it does not hold (no resignation offered).
  - `InvalidDecisionError(AiError, ValueError)`: a decision that breaks its own invariant, or that its request does not allow.
  - `InvalidConfigurationError(AiError, ValueError)`: a deadline that is not positive, or a pool with no worker.
  - `PolicyPoolError(AiError)`: the pool could not bring back the policy's decision. Its subclasses are `DeadlineExceededError`, `WorkerLostError`, `PolicyFailedError` and `PoolClosedError`.
  - **Follows:** PY501, PY507. **Avoids:** PY509.
- **C002-DECISIONS**: `decisions.py`.
  - `DecisionKind`, `Action`, `DecisionRequest` and `Decision` (M001 to M004).
  - **A001-KIND-ACTIONS**: the `DecisionKind.actions` property returns `frozenset[Action]`.
  - **A002-REQUEST-VIEWS**: `DecisionRequest.kind`, `.side` and `.game` (a `GameState`) are properties.
  - **A003-ALLOWS**: `DecisionRequest.allows(decision: Decision) -> bool`.
  - **A004-PENDING-DECISION**: `pending_decision(state: MatchState) -> DecisionRequest | None` (L001).
  - **A005-FORCED-DECISION**: `forced_decision(request: DecisionRequest) -> Decision | None`.
  - **A006-TO-COMMAND**: `to_command(request: DecisionRequest, decision: Decision, *, roll: Callable[[], Dice]) -> Command`. It maps actions to the engine's command classes through a table (PY603).
  - **A015-CHECK-DECISION**: `check_decision(request: DecisionRequest, decision: Decision) -> None`, which raises `InvalidDecisionError` unless the request allows the decision. `to_command` and `policy_decision` use it, and BG-22 and BG-34 can too.
  - **Follows:** Y200, PY301, PY107, PY603. **Avoids:** PZ115, Z108.
- **C003-RESIGNATION**: `resignation.py`.
  - **A007-BEST-REACHABLE-LEVEL**: `best_reachable_level(board: Board, winner: Side) -> WinLevel` (L003).
  - **A008-ANSWER-RESIGNATION**: `answer_resignation(request: DecisionRequest) -> Decision` (L004).
  - **Follows:** PY302. **Avoids:** Z113.
- **C004-POLICY**: `policy.py`.
  - `type CubeAction = Literal[Action.DOUBLE, Action.ROLL]` and `type DoubleResponse = Literal[Action.TAKE, Action.DROP]`.
  - **A009-POLICY**: `class Policy(Protocol)` with `choose_play`, `cube_action` and `respond_double` (F008).
  - **A010-POLICY-DECISION**: `policy_decision(policy: Policy, request: DecisionRequest) -> Decision` (L006).
  - **Follows:** PY102, Y220, PY107. **Avoids:** PZ113.
- **C005-AGENT**: `agent.py`.
  - **A011-AGENT**: `class Agent(Protocol)` with `async def decide(self, request: DecisionRequest) -> Decision`.
  - **Follows:** PY102, Y101.
- **C006-RANDOM-POLICY**: `policies/random_policy.py`, re-exported by `policies/__init__.py`.
  - **A012-RANDOM-POLICY**: `class RandomPolicy(Policy)`, `RandomPolicy(rng: random.Random)`, with `__slots__ = ("_key",)` (L005).
  - **Follows:** Y220, Y103, PY302. **Avoids:** PZ201.
- **C007-POLICY-POOL**: `pool.py`.
  - **A013-POLICY-POOL**: `class PolicyPool`, `PolicyPool(workers: int | None = None)`, with:
    - `async decide(policy, request, *, deadline: float) -> Decision`;
    - `close() -> None`;
    - `__enter__` and `__exit__`.
  - It keeps the current executor, a spawn context and a closed flag.
  - Errors: C001's pool errors, chained to their causes (PY502).
  - **Follows:** Y205, Y103, PY503, PY502. **Avoids:** PZ113, Z102.
- **C008-POLICY-AGENT**: `policy_agent.py`.
  - **A014-POLICY-AGENT**: `class PolicyAgent(Agent)`, `PolicyAgent(policy, *, pool, fallback, deadline)`, with `async decide(request) -> Decision` (L009). Its `policy`, `pool`, `fallback` and `deadline` are public, read-only by contract (PY129, PY409).
  - It logs every fallback at warning level, with the reason (PY510).
  - **Follows:** Y103, Y220, PY510. **Avoids:** PZ113, Z100.
- **C009-PACKAGE**:
  - `backend/ai/pyproject.toml` (uv_build; `dependencies = ["backgammon-engine"]`; `[tool.uv.sources] backgammon-engine = { workspace = true }`);
  - `README.md`, `py.typed`;
  - `src/backgammon_ai/__init__.py`, with a docstring, a doctest, every public name and `__version__`.
  - Module graph, acyclic (Z101):
    - `errors` imports nothing;
    - `decisions` imports `errors` and the engine;
    - `resignation` imports `decisions` and `errors`;
    - `policy` imports `decisions`, `errors` and `resignation`;
    - `agent` imports `decisions`;
    - `policies` imports `policy` and `decisions`;
    - `pool` imports `policy`, `decisions` and `errors`;
    - `policy_agent` imports `agent`, `pool`, `policy`, `decisions`, `resignation` and `errors`.
- **C010-TEST-SUPPORT**: in `backend/ai/tests/`, on pytest's `pythonpath`, with package-prefixed names:
  - `ai_test_policies.py`: `ScriptedPolicy`, `SlowPolicy`, `CrashingPolicy`, `FailingPolicy` and `BadAnswerPolicy` (T003);
  - `ai_test_matches.py`: settings, states for every kind of decision, hand-built positions, a seeded dice source and in-process and pooled match drivers (T001, T002).
- **C011-WORKSPACE-CONFIG**: the shared edits of F017, plus the contracts of F016.
- **C012-DOCS**: ADR-012; `.knowledge/03-ai/` (`index.md`, `01-agent-contracts.md`, `02-process-pool.md`, `03-bot-ladder.md`); the master index; `architecture.md`'s ADR list; the blueprint's references; `AGENTS.md`'s project structure.

**Algorithms**

- **L001-PENDING-DECISION**: with no game in progress, `None`. Otherwise, by phase:
  - `TURN_START`: options `{ROLL, DOUBLE}` if L002 allows a double, else `{ROLL}`;
  - `AWAITING_PLAY`: options `{PLAY}`, and plays `legal_plays(game.board, game.turn, game.dice)`;
  - `CUBE_OFFERED`: `{TAKE, DROP}`;
  - `RESIGN_OFFERED`: `{ACCEPT, REJECT}`;
  - `GAME_OVER` and `MATCH_OVER`: `None`.
- **L002-MAY-DOUBLE**: run the decider on `OfferDouble(side=game.turn)`. If it returns events, the side may double; if it raises `CubeUnavailableError` (the Crawford game, the opponent's cube, the maximum), it may not. The state is not changed.
- **L003-BEST-REACHABLE-LEVEL**: with `loser = winner.opponent`:
  - `SINGLE` if the loser has borne off a checker;
  - otherwise `BACKGAMMON` if the loser has a checker on the bar or in the winner's home board (the loser's points 19 to 24), or if the sides are in contact;
  - `GAMMON` otherwise.

  The sides are in contact when the rearmost checkers of both sides (point numbers in each side's own numbering, the bar counting 25) add up to more than 25, so that one side's rearmost checker still has an opposing checker in front of it.
- **L004-RESIGNATION-RULE**:
  - `offered = game_points(settings, cube, state.resignation)` and `best = game_points(settings, cube, best_reachable_level(board, side))`;
  - in a match, both are capped at `length - score.of(side)`, the points the side still needs;
  - `ACCEPT` if `offered >= best`, else `REJECT`;
  - `InvalidRequestError` if no resignation is offered.
- **L005-RANDOM-CHOICE**: `key = rng.getrandbits(64)` once, at construction. For each play request, seed `random.Random(f"{key}/{state!r}")` (a string seed is hashed with SHA-512, the same in every process) and return `PlayId(randrange(len(plays)))`. Cube answers are constants: `ROLL` and `TAKE`.
- **L006-POLICY-DECISION**:
  1. The forced decision if any.
  2. For `RESPOND_RESIGN`, the rule.
  3. Otherwise ask the policy: `Decision(action=cube_action(request))`, `Decision(action=PLAY, play_id=choose_play(request))` or `Decision(action=respond_double(request))`.
  4. Then require `request.allows(decision)`, else `InvalidDecisionError` naming the answer and what was allowed. A negative play id fails earlier, in `Decision` itself (V005).
- **L007-POOL-DECIDE**:
  1. Refuse if closed (`PoolClosedError`).
  2. Take the current executor; submit `policy_decision(policy, request)`; await the wrapped future with `asyncio.wait_for(…, deadline)`.
  3. On `TimeoutError`: if the concurrent future is done (and not cancelled), the error came from the policy itself, and it propagates as a policy failure (step 5). Otherwise cancel the future; if it could not be cancelled, the decision is running in a worker, so replace the executor (L008). Then raise `DeadlineExceededError`.
  4. On `BrokenProcessPool`, raised at submission or by the future: replace the executor (L008) and raise `WorkerLostError`.
  5. On any other `Exception` (the policy raised, answered wrongly, or could not be pickled): raise `PolicyFailedError`. The worker is fine, so nothing is replaced.
  6. `CancelledError` (a `BaseException`) propagates untouched.
- **L008-REPLACE-AND-STOP**: if the failed executor is still the current one, a new executor (same context and size) becomes current. The old one is then stopped:
  1. read its worker processes;
  2. kill those still alive;
  3. `shutdown(wait=True)`, which returns once its manager thread has failed every pending future with `BrokenProcessPool` and joined the dead workers.

  `close()` marks the pool closed and stops the current executor the same way.
- **L009-AGENT-DECIDE**:
  1. `forced_decision(request)` if any.
  2. `answer_resignation(request)` for `RESPOND_RESIGN`.
  3. Otherwise `await pool.decide(policy, request, deadline=deadline)`.
  4. On `PolicyPoolError`, log a warning (the policy's type, the kind, the reason) and return `policy_decision(fallback, request)`.

## Data Model

- **M001-DECISION-KIND**: `DecisionKind(Enum)`, with lower-case string values like the engine's enums, and its `actions`:
  - `ROLL = "roll"`: `{ROLL, DOUBLE}`;
  - `PLAY = "play"`: `{PLAY}`;
  - `RESPOND_DOUBLE = "respond_double"`: `{TAKE, DROP}`;
  - `RESPOND_RESIGN = "respond_resign"`: `{ACCEPT, REJECT}`.
- **M002-ACTION**: `Action(Enum)`: `ROLL`, `DOUBLE`, `PLAY`, `TAKE`, `DROP`, `ACCEPT`, `REJECT`, valued by their lower-case names.
- **M003-DECISION-REQUEST**: `DecisionRequest(state: MatchState, options: frozenset[Action], plays: tuple[Play, ...] = ())`, frozen, slotted, keyword-only.
  - Properties:
    - `kind`, from the phase;
    - `side`: the side on turn for `ROLL` and `PLAY`, its opponent for `RESPOND_DOUBLE` and `RESPOND_RESIGN`;
    - `game`, the game in progress.
  - Validation rules (checked in this order, each raising `InvalidRequestError`):
    - **V001-GAME-IN-PROGRESS**: the state has a game in progress.
    - **V002-DECISION-PHASE**: the phase awaits a seat's decision (one of the four of M001).
    - **V003-OPTIONS**: the options equal the kind's actions, except that a roll request may leave out `DOUBLE`.
    - **V004-PLAYS**: a play request has at least one play, and other requests have none. Whether the plays are the legal ones is not checked here: `pending_decision` builds them from `legal_plays()`.
- **M004-DECISION**: `Decision(action: Action, play_id: PlayId | None = None)`, frozen, slotted, keyword-only.
  - **V005-PLAY-ID**: a decision has a play id exactly when its action is `PLAY`, and the id is not negative (`InvalidDecisionError`).
- **M005-POLICY-ANSWERS**: `CubeAction` (`Literal[Action.DOUBLE, Action.ROLL]`) and `DoubleResponse` (`Literal[Action.TAKE, Action.DROP]`), PEP 695 aliases.
- **Settings validation:**
  - **V006-DEADLINE**: a `PolicyAgent`'s deadline is a positive number of seconds (`InvalidConfigurationError`).
  - **V007-WORKERS**: a `PolicyPool` has at least one worker, when given (`InvalidConfigurationError`).
- **Immutability.** Requests and decisions are frozen and slotted; their fields are engine values, enums, frozensets and tuples. Policies are plain classes whose configuration never changes after construction. **Follows:** PY301, PY319. **Avoids:** PZ213, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ERRORS**: each error's place in the hierarchy (every one an `AiError`; the three invalid-value errors also `ValueError`s; the four pool errors `PolicyPoolError`s) (F015).
- **U002-KINDS-AND-ACTIONS**: members and values; each kind's actions; every action answers exactly one kind (F002).
- **U003-REQUEST-VALIDATION**: one refused case per rule V001 to V004 (no game, `GAME_OVER` and `MATCH_OVER` with a game, wrong options, a missing or extra `DOUBLE`, plays on a non-play request, a play request without plays) and the accepted shapes (F003).
- **U004-REQUEST-VIEWS-AND-ALLOWS**: `kind`, `side` and `game` for each kind; `allows` for every action and play ids at the boundaries (F003).
- **U005-DECISION-VALIDATION**: V005 for every action, with and without a play id, and a negative id (F004).
- **U006-PENDING-DECISION**: each phase gives its request (or `None`); a play request's plays equal `legal_plays()`; the cube is available when centred and when owned by the side, and unavailable in the Crawford game, when the opponent owns it, at the maximum and with a maximum of 1 (F005, E002, E003, E005).
- **U007-FORCED-DECISION**: a roll without a double, a single legal play (hand-built), and `None` for every request with a choice (F006, E001).
- **U008-TO-COMMAND**: each action gives its command from the right side; `roll()` is called only for a roll; a decision the request does not allow is refused (F007).
- **U009-BEST-REACHABLE-LEVEL**: single after a checker is borne off; backgammon with a checker on the bar, in the winner's home board, or in contact; gammon after contact is broken; for both sides (F011).
- **U010-RESIGNATION-RULE**: every offered level against every reachable level; the cube's value; the Jacoby rule with a centred and a turned cube; an offer that wins the match; offers before and after rolling; `InvalidRequestError` without an offer (F011, E004).
- **U011-POLICY-DECISION**: each kind dispatched to its method; forced decisions and resignation answers never call the policy (a policy that raises if called); an out-of-range play id and a double that is not allowed raise `InvalidDecisionError` (F009, E007).
- **U012-RANDOM-POLICY**: the same seed gives the same choices, and different seeds differ somewhere; over 2,000 seeds each play of a ten-play roll is chosen 200 ± 60 times; it never doubles and always takes; a pickled copy decides the same (F012).
- **U013-PUBLIC-API**: version, `py.typed`, the declared dependency (only `backgammon-engine`), every public name exported; requests and decisions frozen and slotted; the protocols satisfied by the package's classes (F001).
- **U014-SETTINGS**: a non-positive or NaN deadline and zero workers are refused with `InvalidConfigurationError` (V006, V007).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U015-OPTIONS-MATCH-THE-DECIDER**: random walks through matches. Hypothesis draws the dice and, at each step, one of the allowed actions (doubling, taking and dropping included), and now and then offers a resignation. At every step:
  - every allowed action, turned into a command by `to_command`, is accepted by the decider;
  - every action of the kind that is not allowed is refused by it;
  - `forced_decision` is an allowed decision whenever it exists (F003, F005, F006, F007).
- **U016-RANDOM-POLICY-LEGALITY**: in the same walks, `policy_decision(RandomPolicy(...), request)` is always allowed, and a match between two random policies driven through the vocabulary always ends (F009, F012).

**Integration Test Scenarios** (real spawned workers)

- **I001-MATCH-THROUGH-THE-POOL**: a 1-point match between two `PolicyAgent`s with random policies, driven by `pending_decision`, `decide` and `to_command` through the decider with seeded dice, ends in `MATCH_OVER`; every decision equals what `policy_decision` gives in-process (S001, S002, S003, N003).
- **I002-DEADLINE-FALLBACK**: a policy slower than the deadline: the agent returns the fallback's decision and logs a warning; the next decision is answered by a quick policy (S003, S008, E010).
- **I003-CRASH-FALLBACK**: a policy that kills its worker: the agent falls back; the next decision is answered by the policy (S003, S008, E009).
- **I004-POLICY-FAILURES**: a policy that raises, one that answers out of range, and one that cannot be pickled: the agent falls back each time, and the pool's workers are the same processes afterwards (E006, E007, E008).
- **I005-STUCK-WORKER-STOPPED**: on a warm one-worker pool, whose only worker is identified by its process id, a policy that would sleep for a minute misses a two-second deadline; once the pool has answered, that process no longer runs (S008, E010).
- **I006-QUEUED-TIMEOUT**: on a one-worker pool, a decision queued behind slow ones misses its short deadline and falls back, while the decisions ahead of it are answered by their policy (E010, E011).
- **I007-LOOP-RESPONSIVENESS**: while a policy sleeps for a second in a worker, a ticker coroutine ticks at least ten times, and the decision is the slow policy's own; run on the event loop instead, the same policy stops the ticker (S005, N001).
- **I008-CONCURRENT-DECISIONS**: eight decisions at once on a two-worker pool are all answered by the policy (E011).
- **I009-NO-POLICY-NEEDED**: with a policy that would kill its worker, forced decisions and resignation answers come back at once, and the pool stays usable (E001, E004).
- **I010-CLOSE**: after `close()`, no worker of the pool is alive, `decide` raises `PoolClosedError`, the agent falls back, and closing again is harmless (E012, N007).
- **I011-CANCELLED-CALLER**: cancelling the task that awaits a slow decision raises `CancelledError` in it, with no fallback logged (E013).
- **I012-BACKEND-GATES**: all of the following pass:
  - `make check`, `make test-properties` and `make docs`;
  - `uv run lint-imports`;
  - `uv run pre-commit run --files <changed files>`.

  The AI tests then run three times in a row with their wall time recorded (S009, N006).

**Test Data Requirements**

- **T001-STATES-PER-KIND**: real states reached through the decider from no match:
  - a new match and a finished game;
  - `TURN_START` with the cube centred, owned by each side, at the maximum, and in the Crawford game;
  - `AWAITING_PLAY` after the opening roll;
  - `CUBE_OFFERED`;
  - `RESIGN_OFFERED` before and after rolling;
  - `MATCH_OVER`.
- **T002-HAND-BUILT-POSITIONS**: `MatchState`s built by hand:
  - a roll with a single legal play;
  - boards for the resignation rule: a checker borne off, a checker on the bar, a checker in the winner's home board, contact, broken contact;
  - cubes and scores.
- **T003-TEST-POLICIES**: all picklable and stateless:
  - `ScriptedPolicy` (a fixed play index, counted from the end when negative, plus a fixed cube action and response);
  - `SlowPolicy` (sleeps, then delegates);
  - `CrashingPolicy` (`os._exit`);
  - `FailingPolicy` (raises its configured exception, `PolicyBugError` by default, or `TimeoutError` to show it is not taken for the deadline);
  - `BadAnswerPolicy` (an out-of-range play id).
- **T004-SEEDS**: fixed seeds for the dice and the random policies; Hypothesis draws them in the properties.

## Risk Assessment

- **R001-SPAWN-COST**: each worker costs a fresh interpreter (about 0.2 s, more with imports), the first time and after each replacement. Impact medium (the first decision, and recovery); probability high. Mitigation: deadlines of seconds; workers start lazily; the tests warm their pools where timing matters; BG-22 may warm the pool at startup.
- **R002-FLAKY-TIMING**: tests that race deadlines could flake on slow runners. Impact high (CI); probability medium. Mitigation: success paths use generous deadlines; failure paths use policies far slower than their deadline; lower bounds only, never upper bounds on time; three back-to-back runs (I012).
- **R003-PRIVATE-EXECUTOR-ATTRIBUTE**: stopping workers reads `ProcessPoolExecutor._processes`, which typeshed declares but the documentation does not. Impact medium; probability low (unchanged since Python 3.2, and Python 3.14's `terminate_workers()` reads it too). Mitigation: one helper, documented; the recovery tests fail loudly if it changes; switch to the public method with Python 3.14 (Q011).
- **R004-COLLATERAL-FALLBACKS**: replacing the executor stops decisions running beside the failed one. Impact low (they fall back to legal decisions); probability low (failures are rare). Mitigation: documented; queued decisions that miss their deadline do not trigger a replacement (L007).
- **R005-REPEATED-TIMEOUTS**: a policy that always misses its deadline would replace the executor at each decision. Impact medium; probability low. Mitigation: every fallback is logged; BG-32 measures its decision time against the deadline; a circuit breaker is left for later.
- **R006-SHARED-FILE-CONFLICTS**: BG-19 edits the same shared files. Impact low; probability high. Mitigation: small, additive edits, listed in the plan and the report; `uv.lock` is regenerated with `uv lock` after the rebase.
- **R007-CONSERVATIVE-RESIGNATION-RULE**: in contact, a policy bot accepts only a backgammon resignation. Impact low (people play on, or offer more); probability medium. Mitigation: documented in ADR-012 and the docs; M4 can replace it with an evaluation.
- **R008-STATELESS-RANDOMNESS**: a random policy repeats its choice when exactly the same state recurs. Impact low (a random bot); probability low. Mitigation: documented; the state includes the score and the game number, so a recurring state is the same decision point.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-22, BG-31 to BG-34 and the docs can rely on them. ADR-012 records those that cross package boundaries.

### Q001-PACKAGE-LAYOUT
**Question:** How is `backgammon_ai` laid out in this ticket?

**Decision:** Flat modules, one concept each:
- `errors.py`;
- `decisions.py` (the vocabulary, its builder and `to_command`);
- `resignation.py` (the rule);
- `policy.py` (the `Policy` protocol and `policy_decision`);
- `agent.py` (the `Agent` protocol);
- `pool.py` (`PolicyPool`);
- `policy_agent.py` (`PolicyAgent`);
- `policies/` with `random_policy.py`.

The package root re-exports every public name, as the engine does. `arena/`, `llm/`, `search/`, `neural/` and `cube/` arrive with their tickets.

**Rationale:** the ticket names `policies/` and "the agents module"; a module per concept keeps each short and gives import-linter something precise to check (Y100, Y107, Y109). `agent.py` and `decisions.py` stay light, so the server's application can import them without the process machinery.

**Impact:** the server's `application/` imports `backgammon_ai.agent` and `backgammon_ai.decisions`, not the package root, which pulls in the pool.

### Q002-DECISION-VOCABULARY
**Question:** How are `DecisionRequest` and `Decision` modelled: one class each, or a class per kind?

**Decision:** One class each.
- A request holds the match state, the allowed actions (`options`) and, for a play, the legal plays; its kind, side and game are derived from the state.
- A decision is an `Action`, with a play id for `PLAY`.
- Four kinds (`roll`, `play`, `respond_double`, `respond_resign`) and seven actions (`roll`, `double`, `play`, `take`, `drop`, `accept`, `reject`); the names mirror ADR-005's client messages.

**Rationale:**
- The ticket asks for two frozen value objects, and one class each keeps the agent contract and the pool uniform.
- Deriving the kind and the side from the state makes them impossible to contradict.
- The allowed actions are the one thing that varies within a kind (whether the cube may be turned), and naming them lets every agent, and the protocol layer, show or check exactly what is legal.

**Impact:** agents dispatch on `request.kind` with exhaustive `match` statements. BG-19 and BG-22 can map the kinds to `decision_required.kind` one to one.

### Q003-POLICY-SIGNATURES
**Question:** What do the three `Policy` methods take and return, and how do implementations declare that they follow the protocol?

**Decision:**
- Each method takes the `DecisionRequest`. `choose_play` returns a `PlayId`; `cube_action` returns `CubeAction` (`DOUBLE` or `ROLL`); `respond_double` returns `DoubleResponse` (`TAKE` or `DROP`).
- A policy is asked only when there is a choice: never for a forced decision, never for a resignation offer.
- The protocols declare `__slots__ = ()`, and the package's own classes subclass them explicitly with `@typing.override` on each method. Third-party policies may stay purely structural.

**Rationale:**
- The request carries everything a policy needs: the side, the game narrowed to a `GameState`, the score and settings, and the plays already computed. Passing it avoids the "whose side is it?" bug in every policy (Z203).
- `Literal` subsets of `Action` let mypy check the answers without three more enums.
- Explicit subclassing makes mypy report a missing or mistyped method at the class (PZ110), and lets ruff see that an ignored parameter belongs to the protocol's signature.

**Impact:** HeuristicPolicy (BG-32) and PubEvalPolicy (BG-33) follow this shape. The arena calls `policy_decision`, not the methods.

### Q004-REQUEST-BUILDER
**Question:** Who builds requests, and how much does a request check?

**Decision:**
- `pending_decision(state)` is the way to build a request. It returns `None` when no seat owes a decision (`GAME_OVER`, `MATCH_OVER`, before the first game).
- It asks `legal_plays()` for the plays, and the decider whether `OfferDouble` would be accepted.
- `DecisionRequest` itself checks only cheap invariants (V001 to V004); it does not recompute the legal plays.

**Rationale:** the session (BG-22), the arena (BG-31) and the tests must build identical requests. Asking the engine keeps every rule in one place (ADR-003, ADR-004). Recomputing the plays on every request would double the cost of each decision in the arena, for no safety the decider does not already give.

**Impact:** a hand-built request with wrong plays is the builder's bug; the decider still refuses a wrong play id.

### Q005-DECISION-TO-COMMAND
**Question:** Who turns a decision into an engine command?

**Decision:** `to_command(request, decision, roll=...)` in `decisions.py`:
- it maps each action to its command, from the request's side;
- it calls `roll()` for a roll only, so the caller's dice source is drawn exactly when needed;
- it refuses a decision the request does not allow.

**Rationale:** the arena and the tests' match drivers need it now, BG-22 may use it, and the mapping is part of what the vocabulary means. One tested place beats three copies (Z203).

**Impact:** BG-22 may instead map a roll to its roll use case, which draws the dice itself (BG-21); the other actions map one to one either way.

### Q006-RESIGNATION-ANSWERS
**Question:** `Policy` has no `respond_resign`: how does a policy bot answer a resignation offer? (blueprint open question, ADR-012)

**Decision:** By a rule shared by every policy bot (L003, L004):
- accept when the offer is worth at least the most the bot could still win by playing on, with the cube as it stands, and in a match counting only the points the bot needs;
- otherwise reject.

Policy bots never offer to resign.

**Rationale:**
- Accepting then always gives at least the best result the board still allows, so the bot never accepts less than it could win.
- The rule is deterministic and cheap, and needs no evaluator, which no M2 policy has.
- The alternatives are in ADR-012: always reject, always accept, or a `respond_resign` method on every policy.

**Impact:** the rule runs in-process, never in a worker. People can always end a game against a bot by offering the level the bot could still reach. ADR-014 decides whether the Claude opponent reuses it.

### Q007-RANDOM-POLICY
**Question:** How does `RandomPolicy` use its injected random source, and what does it do with the cube?

**Decision:**
- It draws a 64-bit key from the injected `random.Random` once, at construction.
- For each play request it seeds a generator with the key and the state's `repr` (deterministic, and the same in every process) and picks uniformly with `randrange`.
- It never doubles and always takes.

**Rationale:**
- A worker decides with a copy of the policy, so a generator advanced inside the worker would never advance in the parent: every pooled decision would reuse the same state and repeat the same index.
- Deriving each choice from a key and the request makes the policy a pure function: the same seed gives the same choices in-process and in a worker (Q008).
- Without a cube, games against the random bot are decided on the board, which suits a first opponent; a random cube would drop half the doubles and turn games into cube chaos.

**Impact:** a seeded arena run is reproducible. The same state, with the same score and game number, gets the same choice (R008). The `S311` rule is silenced on the one line that seeds a non-cryptographic generator.

### Q008-STATELESS-POLICIES
**Question:** What may a policy keep between decisions?

**Decision:** Only its configuration. A policy must be picklable, and its decisions may depend only on its configuration and the request.

**Rationale:** every pooled decision sends a fresh copy of the policy to some worker, so changes made while deciding are lost, and which worker decides is not deterministic.

**Impact:** a test checks that a pickled copy decides the same. Evaluators with large tables (PubEval's weights, the TD network) are configuration, loaded once per copy, or by the worker on first use.

### Q009-POOL-OWNERSHIP
**Question:** Who owns the process pool, and how big is it?

**Decision:**
- `PolicyPool(workers=None)` wraps one `ProcessPoolExecutor` built with `multiprocessing.get_context("spawn")`. Its size is the executor's default, the cores available to the process, unless given.
- The composition root creates one pool, shares it among every `PolicyAgent`, and closes it at shutdown, directly or as a context manager.
- Workers start on first use.

**Rationale:**
- A wrapper is needed because a broken executor can never be used again, and every agent must see its replacement.
- Spawn is the same on every platform, and safe in a process that runs threads (ADR-012).
- One pool bounds the CPU all bots use together (Y205).

**Impact:** BG-22 or BG-23 creates the pool in `main.py` and closes it in the application's lifespan.

### Q010-DEADLINE-AND-FAILURES
**Question:** How is the deadline enforced, and how are failures reported to the agent?

**Decision:**
- The pool submits `policy_decision` to the executor and awaits the wrapped future with `asyncio.wait_for`. This is what `loop.run_in_executor` does, done by hand so that the pool keeps the concurrent future (L007).
- Failures become `PolicyPoolError` subclasses chained to their cause. The pool is the one place that catches any `Exception` from a policy, because it runs code it does not trust.
- `CancelledError` propagates.

**Rationale:** the agent catches one specific family (PY500), the reason survives in the chain (PY502), and the pool needs the concurrent future to know whether a timed-out decision had started (Q011).

**Impact:** `PolicyAgent.decide` has one `except` clause.

### Q011-POOL-RECOVERY
**Question:** A timed-out task keeps running in its worker. How does capacity come back, after a timeout and after a crash?

**Decision:**
- After a crash (`BrokenProcessPool`), and after a missed deadline whose decision had started, the pool switches to a new executor and stops the old one: it reads the old executor's worker processes, kills those still alive, then calls `shutdown(wait=True)` (L008). The old executor's pending futures fail with `BrokenProcessPool`, never as cancellations.
- A decision that missed its deadline while still queued is cancelled, and nothing else changes.
- `close()` stops the current executor the same way.

**Rationale:**
- A broken executor never works again, and a stuck worker never comes back by itself: replacing the executor is the only way to reclaim it with the standard executor.
- Stopping the old one at once means a stuck policy can never hang shutdown.
- `max_tasks_per_child` recycles a worker after a task completes, never a stuck one.
- Letting timed-out tasks run would lose a worker for each stuck policy, and hang shutdown.
- A hand-written pool could kill only the stuck worker, at the cost of re-implementing the executor.
- Killing before `shutdown` rather than `shutdown(cancel_futures=True)` matters: the latter would cancel other agents' queued futures, which they would see as their own cancellation.
- Python 3.13 has no public way to reach the workers. The pool reads `_processes`, which typeshed declares, as Python 3.14's `terminate_workers()` does.

**Impact:** a failure may make decisions running beside it fall back (R004). Stopping takes a few milliseconds on the event loop (5 ms measured), and only after a failure.

### Q012-FALLBACK
**Question:** Where does the fallback run, and what if it fails?

**Decision:** In-process, synchronously, on the event loop: `policy_decision(fallback, request)`. Its exceptions propagate, because a fallback that fails is a bug to see, not to hide. Every fallback is logged at warning level.

**Rationale:** the fallback is the answer of last resort: it must not depend on the pool that just failed, and it must be quick. The heuristic bot (BG-32) is the production fallback, and its decision time is measured in its spec.

**Impact:** tests inject `RandomPolicy` or scripted policies as fallbacks. A slow fallback would block the loop, which is why it must be a fast policy.

### Q013-TEST-POLICIES-AND-WORKERS
**Question:** How do tests run slow, crashing and failing policies in real spawned workers, quickly and without flakiness?

**Decision:**
- Test policies live in `backend/ai/tests/ai_test_policies.py`, and match helpers in `ai_test_matches.py`; `backend/ai/tests` joins pytest's `pythonpath`. Spawned workers inherit the parent's `sys.path`, so they import the helpers by name.
- Each test module shares one pool, closed by its fixture; tests that watch worker processes build their own.
- Success paths use a 60-second deadline, answered as soon as ready; failure paths use deadlines of a fraction of a second against policies that would take a minute (two seconds where a warm worker must first have started the decision).
- Asynchronous code runs with `asyncio.run`.

**Rationale:**
- Classes defined in test modules cannot be imported by workers.
- The prefix keeps the helpers from shadowing the engine's.
- Shared pools pay the spawn time once.
- Generous success deadlines and lopsided failure deadlines make timing irrelevant to the outcome.
- No new plugin is needed.

**Impact:** a module that breaks its pool leaves a healthy, replaced one behind, which is the property under test.

### Q014-COVERAGE-OF-WORKER-CODE
**Question:** Coverage does not follow spawned workers. How is the code they run covered?

**Decision:** Workers run `policy_decision`, a public module-level function that the unit tests run in-process; the pool's own code runs in the parent. Coverage measures `backgammon_ai` in-process only: its package joins `source_pkgs`, with no subprocess measurement.

**Rationale:** a thin worker entry point leaves nothing uncovered, and the engine's 100% gate and the two reports of `make test-backend` are unchanged.

**Impact:** the AI package reaches 100% in the parent process.

### Q015-IMPORT-CONTRACTS
**Question:** Which import-linter contracts arrive with the package?

**Decision:** Two forbidden contracts, after the engine's:
1. **The AI package stays off the server.** `backgammon_ai` never imports `backgammon_protocol`, `backgammon_server`, `anthropic`, `fastapi`, `httpx`, `pydantic`, `sqlalchemy` or `starlette`.
2. **The AI contracts stay light.** `backgammon_ai.agent`, `.decisions`, `.errors`, `.policy`, `.resignation` and `.policies` never import `backgammon_ai.pool`, `backgammon_ai.policy_agent`, `asyncio`, `concurrent` or `multiprocessing`.

**Rationale:**
- ADR-002 allows the AI package the engine and numpy, with the Anthropic SDK only through the `[llm]` extra.
- The second contract keeps what the server's application imports free of the process machinery, and keeps policies, which run inside workers, from reaching back into the pool.

**Impact:** BG-34 narrows the `anthropic` rule to everything but `backgammon_ai.llm`, for example with `ignore_imports`. BG-21 and BG-22 add the server's own contract, under which `application/` imports only `backgammon_ai.agent` and `backgammon_ai.decisions`.

### Q016-ERRORS
**Question:** Which errors does the package raise?

**Decision:** One hierarchy rooted in `AiError` (C001).
- Invalid requests, decisions and settings are also `ValueError`s, like the engine's invalid values.
- Pool failures share `PolicyPoolError`: `DeadlineExceededError`, `WorkerLostError`, `PolicyFailedError`, `PoolClosedError`.

**Rationale:** callers catch a family or a precise reason (PY501, PY507), as with the engine's errors.

**Impact:** the agent's fallback catches `PolicyPoolError`. A bug in a request or a fallback surfaces as an invalid-value error.

### Q017-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** Small, additive edits only:
- `Makefile`: `PY_PACKAGES` gains `backend/ai`.
- Root `pyproject.toml`:
  - ruff's `src` gains `backend/ai/src`, so that imports of `backgammon_ai` sort as first-party;
  - `pythonpath` gains `backend/ai/tests`, with one comment line;
  - `source_pkgs` and `root_packages` gain `backgammon_ai`;
  - the two contracts of Q015 follow the existing ones.
- `docs/conf.py`: `autoapi_dirs` gains the AI's `src` (two entries no longer fit on one line, so ruff puts one per line), and `MIRRORED_SECTIONS` gains the `03-ai` chapter.
- `docs/index.md`: an "AI players" toctree after "Game domain".
- `.knowledge/index.md`: the `03-ai` entry after `01-game-domain`.
- `AGENTS.md`: the project structure gains `backend/ai`.
- `uv.lock` is regenerated by `uv sync`.

**Rationale:** BG-19 edits the same files in parallel; additive edits keep the rebase mechanical.

**Impact:** a conflict, if any, is a union of both sides' additions.

### Q018-DOCS
**Question:** Where are the contracts and the pool documented?

**Decision:**
- ADR-012, accepted, holds the decisions that cross package boundaries.
- The `.knowledge/03-ai/` chapter ("AI players") explains them for readers:
  - `01-agent-contracts.md`: the two protocols, the vocabulary, the resignation rule and the random bot;
  - `02-process-pool.md`: the pool, the deadline, the fallback, recovery and how it is tested;
  - `03-bot-ladder.md`: the bots to come and where each plugs in.
- `docs/conf.py` mirrors the chapter like the game-domain one.

**Rationale:** ADRs record decisions; chapters explain the system as it is (`.claude/rules/knowledge-docs.md`).

**Impact:** the docs build (`make docs`) renders the chapter and the API reference of `backgammon_ai` with warnings as errors.
