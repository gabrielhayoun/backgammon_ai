# Implementation Plan: Policy and Agent contracts, RandomPolicy and process-pool agents

**File:** `.knowledge/artifacts/tickets/BG-20/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-20/spec.md`
**Task ID:** BG-20
**Created:** 2026-12-24
**Status:** Completed, uncommitted (the commit points are squashed into a single BG-20 commit after review)

---

## Progress Summary

**Status:** Done. All 15 steps and the 4 checkpoints passed; the 5 commit points (X001 to X005) stay unchecked, to be squashed into a single BG-20 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 15 / 15

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-20-policy-agent-pool` is checked out from `main` at `d5c89f1` ("test: merge the shared Hypothesis profiles for every backend package (#28)"), in its own worktree.
- `uv sync` and `npm ci --prefix frontend` have run. The baseline is green: `make test-backend` passes 1,493 tests in 9.5 s (14.9 s for the target), with 100% engine branch coverage.
- Nothing is installed beyond `uv.lock`: the package uses the engine and the standard library; the tests use pytest and Hypothesis, with `asyncio.run` and no plugin.
- BG-17 (`frontend/`) and BG-19 (`backend/protocol/`) run in parallel worktrees; this plan touches neither folder. Shared files get small, additive edits only (spec Q017).
- No commit, push, merge or rebase: the work stays uncommitted on the branch for review.

**Open questions (from spec Q###)**
- None blocking: Q001 to Q018 are decided in the spec, including the blueprint's open question on resignation answers (Q006, ADR-012).

**Risks (from spec R###)**
- **R001-SPAWN-COST**: success paths use generous deadlines; tests that watch timing warm their pool first (P011, P012).
- **R002-FLAKY-TIMING**: lower bounds only; failure-path policies take far longer than their deadline; three back-to-back runs at K004.
- **R003-PRIVATE-EXECUTOR-ATTRIBUTE**: one helper in `pool.py` (P011); the recovery tests would fail loudly.
- **R004-COLLATERAL-FALLBACKS** and **R005-REPEATED-TIMEOUTS**: queued timeouts do not replace the executor (P011); every fallback is logged (P012).
- **R006-SHARED-FILE-CONFLICTS**: edits listed in P001, P013 and P014, and in the final report.
- **R007-CONSERVATIVE-RESIGNATION-RULE**: documented in ADR-012 and the chapter (P007, P014).
- **R008-STATELESS-RANDOMNESS**: documented (P009).

## 1. Implementation Strategy

- **Sequencing.** The package skeleton and its wiring into the workspace first, so every later step runs under the real gates. Then the leaves of the module graph: the errors, the decision vocabulary (kinds, actions, decisions, requests, the builder, forced decisions, commands), the resignation rule, the `Policy` and `Agent` protocols with `policy_decision`, `RandomPolicy`, and the random-walk properties that tie the vocabulary to the decider. Then the pool and the agent, with real spawned workers. Last, the package API and import contracts, the docs and ADR-012, and the full validation.
- **Test first.** Each step writes its tests first, runs them and sees them fail (an import error or an assertion), then writes the code until the tests, mypy and ruff pass (Y415).
- **Constraints.** ADR-002 (the AI package depends on the engine only, and never on the protocol, the server or frameworks), ADR-003 (play ids), ADR-004 (the decider checks every command), ADR-012 (this ticket's decisions). The engine is not changed.
- **Parallel work.** None inside the ticket: each step builds on the previous one.

## 1b. Related Documentation

- Spec: `.knowledge/artifacts/tickets/BG-20/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-20; and BG-22, BG-31 to BG-34, which build on it)
- Blueprint: Component 5 (Built-in AI), Decision 12, the open question on resignation answers
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`, `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`, `ADR-012-policy-agent-split-and-process-pool.md` (new)
- Existing code:
  - `backend/engine/` (the layout to mirror: `pyproject.toml`, `README.md`, `py.typed`, `tests/test_package.py`);
  - `backend/engine/src/backgammon_engine/` (`movegen/fast.py`, `match/`, `state.py`, `cube.py`, `play.py`, `dice.py`);
  - `backend/conftest.py` (the Hypothesis profiles).

## 2. Requirements Traceability

- **F001-PACKAGE**: P001 (skeleton), P013 (the full API).
- **F002-KINDS-AND-ACTIONS**, **F004-DECISION**: P003.
- **F003-DECISION-REQUEST**: P004.
- **F005-PENDING-DECISION**, **F006-FORCED-DECISION**: P005.
- **F007-TO-COMMAND**: P006.
- **F008-POLICY-PROTOCOL**, **F009-POLICY-DECISION**, **F010-AGENT-PROTOCOL**: P008.
- **F011-RESIGNATION-RULE**: P007.
- **F012-RANDOM-POLICY**: P009, P010.
- **F013-POLICY-POOL**: P011.
- **F014-POLICY-AGENT**: P012.
- **F015-ERRORS**: P002.
- **F016-IMPORT-CONTRACTS**: P013.
- **F017-WORKSPACE-WIRING**: P001 (`Makefile`, `pyproject.toml`), P014 (`docs/`).
- **F018-ADR-012**, **F019-DOCS-CHAPTER**: P014.
- **N001-NON-BLOCKING**: I007 (P012).
- **N002-BOUNDED-LATENCY**: I002, I005 (P011, P012).
- **N003-DETERMINISM**: U012 (P009), I001 (P012).
- **N004-IMMUTABILITY-AND-TYPES**: `make typecheck-backend` at every step; U013 (P013).
- **N005-DEPENDENCIES**: deptry and `lint-imports` at every checkpoint.
- **N006-TEST-TIME**: timings at K003 and K004.
- **N007-NO-LEAKS**: I010 (P011, P012); `filterwarnings = ["error"]` throughout.
- **N008-COVERAGE**: the coverage report at every checkpoint.
- **N009-DOCSTRINGS**: every source step; the doctests run with the tests.
- **N010-PORTABILITY**: the spawn context (P011).
- **E001 to E014**:
  - P004 to P007: E001, E002, E003, E004, E005;
  - P008: E007;
  - P011: E006 to E012, E014;
  - P012: E001, E004, E009, E010, E012, E013.
- **Deferred:** the heuristic and PubEval bots (BG-32, BG-33), the arena and its registry (BG-31), the Claude agent (BG-34), the production deadline, pool size and warm-up (BG-22, BG-29).

## 2b. Testing Strategy (High-Level)

- **TDD.** Every step starts with its tests (Y415). Unit tests build real states by running commands through the decider from no match, and hand-built `MatchState`s for positions an opening cannot reach quickly (Y404, Y407).
- **Properties.** Random walks through matches check that a request's options are exactly the actions the decider accepts, and that the random policy's decisions are always allowed (P010, Y414). They are sized by the active Hypothesis profile.
- **Integration.** Real spawned workers: the deadline, crashes, policy failures, stuck and queued decisions, loop responsiveness, concurrency, closing, cancellation, and a whole match through the pool (P011, P012, Y406).
- **Checkpoints.** K001 after the vocabulary; K002 after the policies and their properties; K003 after the pool and the agent, with their timings; K004 after the docs (everything).

## 3. Implementation Steps (P###)

### Work Package: Package skeleton

- [x] **P001-PACKAGE-SKELETON**: The `backgammon_ai` workspace member, wired into the shared configuration.
  - **Purpose**: A package that installs, type-checks, lints and is measured by the backend gates (F001, F017, C009, C011, spec Q001, Q017).
  - **What to do**:
    1. Write `backend/ai/tests/test_package.py`: the version matches the installed distribution; `py.typed` ships; the only declared runtime dependency is `backgammon-engine` (U013, first part).
    2. Run it and see it fail (no such package).
    3. Add `backend/ai/pyproject.toml`, mirroring the engine's: `uv_build`, `dependencies = ["backgammon-engine"]`, and `[tool.uv.sources] backgammon-engine = { workspace = true }`. Add `README.md`, `src/backgammon_ai/py.typed`, and `src/backgammon_ai/__init__.py` with a docstring and `__version__`.
    4. Make the shared edits, each additive:
       - `Makefile` `PY_PACKAGES`;
       - in the root `pyproject.toml`, `pythonpath` (with one comment line), `[tool.coverage.run] source_pkgs` and `[tool.importlinter] root_packages`.
    5. Run `uv sync`, which updates `uv.lock`.
  - **Implements**: F001, F017, C009, C011
  - **Files affected**:
    - **W001**: `backend/ai/pyproject.toml` (create)
    - **W002**: `backend/ai/README.md` (create)
    - **W003**: `backend/ai/src/backgammon_ai/__init__.py` (create)
    - **W004**: `backend/ai/src/backgammon_ai/py.typed` (create)
    - **W016**: `backend/ai/tests/test_package.py` (create)
    - **W025**: `pyproject.toml` (modify)
    - **W026**: `Makefile` (modify)
    - **W027**: `uv.lock` (modify, by `uv sync`)
  - **Code quality**:
    - **Follows**: PY200, PY201, PY214, Y106
    - **Avoids**: Z113
  - **Dependencies**: none
  - **Validation**: U013 (first part); `uv run pytest backend/ai`; `make typecheck-backend`; `cd backend/ai && uv run deptry src`; `uv run lint-imports`.

- [x] **P002-ERRORS**: The package's error hierarchy.
  - **Purpose**: `AiError` and its subclasses (F015, C001, spec Q016).
  - **What to do**:
    1. Write `test_errors.py`: every error is an `AiError`; the invalid-request, invalid-decision and invalid-configuration errors are also `ValueError`s; the four pool errors are `PolicyPoolError`s and not `ValueError`s (U001).
    2. Run it and see it fail.
    3. Write `errors.py`: a module docstring describing the hierarchy, `__all__` and the classes, each with a docstring.
  - **Implements**: F015, C001
  - **Files affected**:
    - **W005**: `backend/ai/src/backgammon_ai/errors.py` (create)
    - **W017**: `backend/ai/tests/test_errors.py` (create)
  - **Code quality**:
    - **Follows**: PY501, PY507
    - **Avoids**: PY509
  - **Dependencies**: P001
  - **Validation**: U001; `uv run pytest backend/ai/tests/test_errors.py`; `make typecheck-backend`.

### Work Package: The decision vocabulary

- [x] **P003-KINDS-ACTIONS-AND-DECISIONS**: `DecisionKind`, `Action` and `Decision`.
  - **Purpose**: What can be asked, and what can be answered (F002, F004, M001, M002, M004, V005, spec Q002).
  - **What to do**:
    1. Write `test_decisions.py` (first part):
       - the members and values of both enums;
       - each kind's actions, with every action answering exactly one kind (U002);
       - `Decision` accepts a play id exactly for `PLAY`, and refuses one that is negative, missing or extra, naming the action (U005).
    2. Run it and see it fail.
    3. Write `decisions.py` with the enums, the `actions` property, and the `Decision` dataclass and its check.
  - **Interface/contract notes**: `DecisionKind.actions -> frozenset[Action]` (A001); `Decision(action: Action, play_id: PlayId | None = None)`, frozen, slotted, keyword-only.
  - **Implements**: F002, F004, M001, M002, M004, V005
  - **Files affected**:
    - **W006**: `backend/ai/src/backgammon_ai/decisions.py` (create)
    - **W018**: `backend/ai/tests/test_decisions.py` (create)
  - **Code quality**:
    - **Follows**: PY107, PY301, PY127, PY513
    - **Avoids**: PZ115, Z108
  - **Dependencies**: P002
  - **Validation**: U002, U005; `uv run pytest backend/ai/tests/test_decisions.py`; `make typecheck-backend`.

- [x] **P004-DECISION-REQUEST**: `DecisionRequest`, its derived views and `allows`.
  - **Purpose**: A self-contained, validated question for a seat (F003, M003, V001 to V004, spec Q002, Q004).
  - **What to do**:
    1. Write `backend/ai/tests/ai_test_matches.py` with the states of T001 and T002. States come from the decider (a new match; `AWAITING_PLAY` after an opening; `TURN_START`; `CUBE_OFFERED`; `RESIGN_OFFERED` before and after rolling; a finished game; `MATCH_OVER`) and from hand-built `MatchState`s (Crawford, cube owners, maximum cubes, a single legal play).
    2. Extend `test_decisions.py`:
       - one refused case per rule V001 to V004, each raising `InvalidRequestError` with a precise message, and the accepted shapes (U003);
       - `kind`, `side` and `game` for every kind, and `allows` for every action and the play-id boundaries (U004).
    3. Run them and see them fail.
    4. Add `DecisionRequest`, with its checks as private functions called from `__post_init__` in the spec's order, and the properties.
  - **Interface/contract notes**: `DecisionRequest(state: MatchState, options: frozenset[Action], plays: tuple[Play, ...] = ())`; the properties `kind`, `side` and `game`; `allows(decision) -> bool` (A002, A003).
  - **Implements**: F003, M003, V001 to V004, C010 (states)
  - **Files affected**:
    - **W006**: `backend/ai/src/backgammon_ai/decisions.py` (modify)
    - **W015**: `backend/ai/tests/ai_test_matches.py` (create)
    - **W018**: `backend/ai/tests/test_decisions.py` (modify)
  - **Code quality**:
    - **Follows**: PY127, PY301, PY111, Y412
    - **Avoids**: PZ103, PZ115
  - **Dependencies**: P003
  - **Validation**: U003, U004; `uv run pytest backend/ai/tests/test_decisions.py`; `make typecheck-backend`.

- [x] **P005-PENDING-AND-FORCED-DECISIONS**: `pending_decision` and `forced_decision`.
  - **Purpose**: Build the request a match awaits by asking the engine, and spot the answers that need no thought (F005, F006, L001, L002, spec Q004).
  - **What to do**:
    1. Extend `test_decisions.py`:
       - each phase gives its request, or `None` (a new match, a finished game, a finished match);
       - a play request's plays equal `legal_plays()`;
       - the cube is available when centred and when owned by the side, and unavailable in the Crawford game, when the opponent owns it, at the maximum and with a maximum of 1 (U006);
       - `forced_decision` for a roll without a double and for a single legal play, and `None` everywhere else (U007).
    2. Run them and see them fail.
    3. Add the two functions; whether the side may double comes from the decider's answer to `OfferDouble`, which raises `CubeUnavailableError` when it may not.
  - **Interface/contract notes**: `pending_decision(state: MatchState) -> DecisionRequest | None` (A004); `forced_decision(request: DecisionRequest) -> Decision | None` (A005).
  - **Implements**: F005, F006, L001, L002, E001, E002, E003, E005
  - **Files affected**:
    - **W006**: `backend/ai/src/backgammon_ai/decisions.py` (modify)
    - **W018**: `backend/ai/tests/test_decisions.py` (modify)
  - **Code quality**:
    - **Follows**: Y200, Y103, PY302, Y404
    - **Avoids**: Z203 (no rule re-implemented), PZ201
  - **Dependencies**: P004
  - **Validation**: U006, U007; `uv run pytest backend/ai/tests/test_decisions.py`; `make typecheck-backend`.

- [x] **P006-TO-COMMAND**: Decisions as engine commands.
  - **Purpose**: The one place where a decision becomes the command the decider checks (F007, spec Q005).
  - **What to do**:
    1. Extend `test_decisions.py`:
       - every action gives its command from the request's side;
       - `roll()` is called exactly once for a roll and never otherwise (a counting dice source);
       - a decision the request does not allow (an action outside the options, a play id out of range) raises `InvalidDecisionError` naming it (U008).
    2. Run them and see them fail.
    3. Add `to_command`, with a table from the five answer actions to their command classes (PY603).
  - **Interface/contract notes**: `to_command(request, decision, *, roll: Callable[[], Dice]) -> Command` (A006).
  - **Implements**: F007
  - **Files affected**:
    - **W006**: `backend/ai/src/backgammon_ai/decisions.py` (modify)
    - **W018**: `backend/ai/tests/test_decisions.py` (modify)
  - **Code quality**:
    - **Follows**: PY603, Y222, PY513
    - **Avoids**: Z203
  - **Dependencies**: P005
  - **Validation**: U008; `uv run pytest backend/ai/tests/test_decisions.py`; then checkpoint K001.

### Work Package: Policies

- [x] **P007-RESIGNATION-RULE**: How policy bots answer resignation offers.
  - **Purpose**: Settle the blueprint's open question in code (F011, L003, L004, spec Q006).
  - **What to do**:
    1. Write `test_resignation.py`:
       - `best_reachable_level` on hand-built boards: a checker borne off; a checker on the bar; a checker in each of the winner's home points; contact (including a winner on the bar); broken contact; both sides (U009);
       - `answer_resignation` over offered × reachable levels, cube values 1, 2 and 4, the Jacoby rule with a centred and a turned cube, match play where the offer wins the match, offers before and after rolling, and a request with no offer (`InvalidRequestError`) (U010).
    2. Run it and see it fail.
    3. Write `resignation.py`, using the engine's `game_points` and `WinLevel`.
  - **Interface/contract notes**: `best_reachable_level(board: Board, winner: Side) -> WinLevel` (A007); `answer_resignation(request: DecisionRequest) -> Decision` (A008).
  - **Implements**: F011, L003, L004, E004
  - **Files affected**:
    - **W007**: `backend/ai/src/backgammon_ai/resignation.py` (create)
    - **W019**: `backend/ai/tests/test_resignation.py` (create)
    - **W015**: `backend/ai/tests/ai_test_matches.py` (modify)
  - **Code quality**:
    - **Follows**: PY302, Y404, Y407, PY405
    - **Avoids**: Z113, Z400
  - **Dependencies**: P006
  - **Validation**: U009, U010; `uv run pytest backend/ai/tests/test_resignation.py`; `make typecheck-backend`.

- [x] **P008-POLICY-AND-AGENT-PROTOCOLS**: `Policy`, `policy_decision` and `Agent`.
  - **Purpose**: The two contracts, and how a policy answers any request (F008, F009, F010, L006, spec Q003).
  - **What to do**:
    1. Write `backend/ai/tests/ai_test_policies.py` (T003): `ScriptedPolicy`, `SlowPolicy`, `CrashingPolicy`, `FailingPolicy` and `BadAnswerPolicy`, each subclassing `Policy` with `@override`.
    2. Write `test_policy.py`:
       - each kind reaches its method, and the answer becomes the decision;
       - forced decisions and resignation answers never call the policy (`FailingPolicy` would raise);
       - an out-of-range play id and a double the request does not allow raise `InvalidDecisionError`;
       - a negative play id is refused by `Decision` (U011).
    3. Run it and see it fail.
    4. Write `policy.py` (the answer aliases, the protocol with `__slots__ = ()`, `policy_decision`) and `agent.py` (the protocol).
  - **Interface/contract notes**: `Policy.choose_play(request) -> PlayId`, `.cube_action(request) -> CubeAction`, `.respond_double(request) -> DoubleResponse` (A009); `policy_decision(policy, request) -> Decision` (A010); `Agent.decide(request) -> Decision`, asynchronous (A011).
  - **Implements**: F008, F009, F010, L006, M005, C010 (policies), E007
  - **Files affected**:
    - **W008**: `backend/ai/src/backgammon_ai/policy.py` (create)
    - **W009**: `backend/ai/src/backgammon_ai/agent.py` (create)
    - **W014**: `backend/ai/tests/ai_test_policies.py` (create)
    - **W020**: `backend/ai/tests/test_policy.py` (create)
  - **Code quality**:
    - **Follows**: PY102, Y101, Y220, PY107
    - **Avoids**: PZ113, PZ110
  - **Dependencies**: P007
  - **Validation**: U011; `uv run pytest backend/ai/tests/test_policy.py`; `make typecheck-backend`.

- [x] **P009-RANDOM-POLICY**: The first bot.
  - **Purpose**: Uniform, seeded, stateless random play; no cube (F012, L005, spec Q007, Q008).
  - **What to do**:
    1. Write `test_random_policy.py`:
       - two policies from the same seed choose the same plays over a sequence of requests;
       - different seeds differ somewhere;
       - over 2,000 seeds, each of the ten plays of 6-1 at the start is chosen 200 ± 60 times;
       - the policy never doubles and always takes;
       - a pickled copy decides the same, and the policy has no instance dictionary (U012).
    2. Run it and see it fail.
    3. Write `policies/random_policy.py` and `policies/__init__.py`.
  - **Interface/contract notes**: `RandomPolicy(rng: random.Random)`, `__slots__ = ("_key",)` (A012).
  - **Implements**: F012, L005
  - **Files affected**:
    - **W010**: `backend/ai/src/backgammon_ai/policies/__init__.py` (create)
    - **W011**: `backend/ai/src/backgammon_ai/policies/random_policy.py` (create)
    - **W021**: `backend/ai/tests/test_random_policy.py` (create)
  - **Code quality**:
    - **Follows**: Y220, Y103, PY302, PY606
    - **Avoids**: PZ201, PZ209
  - **Dependencies**: P008
  - **Validation**: U012; `uv run pytest backend/ai/tests/test_random_policy.py`; `make typecheck-backend`.

- [x] **P010-VOCABULARY-PROPERTIES**: Random walks tie the vocabulary to the decider.
  - **Purpose**: Prove that requests allow exactly what the rules allow, and that the random bot is always legal (U015, U016).
  - **What to do**:
    1. Add an in-process match driver to `ai_test_matches.py`: it loops `pending_decision`, `policy_decision` and `to_command`, and starts the next game with `StartGame` when no request is pending.
    2. Write `test_decision_properties.py`. In random walks (Hypothesis draws the dice, an allowed action each step, and now and then a resignation offer), every allowed action's command is accepted by the decider, every other action of the kind is refused, and `forced_decision` is allowed whenever it exists (U015). In the same walks, `policy_decision(RandomPolicy(...))` is always allowed; and a 1-point match between two random policies always ends (U016).
    3. Run them; fix whatever they find.
  - **Implements**: U015, U016; checks F003, F005, F006, F007, F009, F012
  - **Files affected**:
    - **W015**: `backend/ai/tests/ai_test_matches.py` (modify)
    - **W022**: `backend/ai/tests/test_decision_properties.py` (create)
  - **Code quality**:
    - **Follows**: Y414, Y412, Y406
    - **Avoids**: Z305 (examples scaled from the profile, walks bounded)
  - **Dependencies**: P009
  - **Validation**: U015, U016; `uv run pytest backend/ai/tests/test_decision_properties.py`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/ai/tests/test_decision_properties.py --durations=5`; then checkpoint K002.

### Work Package: The process pool and the agent

- [x] **P011-POLICY-POOL**: `PolicyPool`, its deadline and its recovery.
  - **Purpose**: Run policies in spawned workers under a deadline, and heal after crashes and stuck workers (F013, L007, L008, spec Q009 to Q011, Q013, Q014).
  - **What to do**:
    1. Write `test_pool.py`, with one pool per module and dedicated pools where processes are watched:
       - a decision comes back equal to `policy_decision` in-process;
       - `DeadlineExceededError` for a slow policy, after which the next decision is answered;
       - `WorkerLostError` for a crash, after which the next decision is answered;
       - `PolicyFailedError` for a raise, an out-of-range answer and an unpicklable policy, with the same worker processes before and after (I004);
       - the stuck worker no longer runs once the pool has answered (I005);
       - a queued decision that times out spares the running ones (I006);
       - eight concurrent decisions on two workers (I008);
       - after `close()` no worker is alive, `decide` raises `PoolClosedError`, and closing twice is harmless (I010);
       - zero workers is refused (U014).
    2. Run it and see it fail.
    3. Write `pool.py`: the spawn context, `decide` with `asyncio.wait_for` on the wrapped future, the error mapping, the replacement and the stop helper (documented, including its use of `_processes`), `close()` and the context manager.
  - **Interface/contract notes**: `PolicyPool(workers: int | None = None)`; `async decide(policy, request, *, deadline: float) -> Decision`; `close() -> None`; `__enter__` and `__exit__` (A013).
  - **Implements**: F013, L007, L008, E006 to E012, E014, N007, N010
  - **Files affected**:
    - **W012**: `backend/ai/src/backgammon_ai/pool.py` (create)
    - **W023**: `backend/ai/tests/test_pool.py` (create)
    - **W014**: `backend/ai/tests/ai_test_policies.py` (modify)
  - **Code quality**:
    - **Follows**: Y205, Y103, PY502, PY503, PY505, PY513
    - **Avoids**: PZ113, PY509 (one documented fault barrier), Z102
  - **Dependencies**: P010
  - **Validation**: I004, I005, I006, I008, I010, U014; `uv run pytest backend/ai/tests/test_pool.py --durations=10`; `make typecheck-backend`.

- [x] **P012-POLICY-AGENT**: `PolicyAgent`.
  - **Purpose**: The `Agent` that keeps every decision within its deadline, with an injected fallback (F014, L009, spec Q010, Q012).
  - **What to do**:
    1. Write `test_policy_agent.py`, with one pool per module:
       - the policy's own decision when it answers in time;
       - the fallback's decision, and a logged warning, for a slow policy (deadline), a crashing one, a failing one and a closed pool, with the pool answering again afterwards (I002, I003, I010);
       - `RandomPolicy` as the injected fallback gives exactly its in-process decision;
       - forced decisions and resignation answers come back at once with a crashing policy, and the pool stays usable (I009);
       - a ticker keeps ticking while a slow policy thinks (I007);
       - a cancelled caller sees `CancelledError` and nothing is logged (I011);
       - a 1-point match between two agents through the pool ends, every decision equal to the in-process one (I001);
       - a non-positive or NaN deadline is refused (U014).
    2. Run it and see it fail.
    3. Write `policy_agent.py`.
  - **Interface/contract notes**: `PolicyAgent(policy: Policy, *, pool: PolicyPool, fallback: Policy, deadline: float)`; `async decide(request) -> Decision` (A014).
  - **Implements**: F014, L009, E001, E004, E009, E010, E012, E013, N001, N002
  - **Files affected**:
    - **W013**: `backend/ai/src/backgammon_ai/policy_agent.py` (create)
    - **W024**: `backend/ai/tests/test_policy_agent.py` (create)
    - **W015**: `backend/ai/tests/ai_test_matches.py` (modify: the pooled match driver)
  - **Code quality**:
    - **Follows**: Y103, Y220, PY510, PY500
    - **Avoids**: PZ113, Z100, Z303
  - **Dependencies**: P011
  - **Validation**: I001, I002, I003, I007, I009 to I011, U014; `uv run pytest backend/ai/tests/test_policy_agent.py --durations=10`; then checkpoint K003.

### Work Package: API, contracts, docs and final validation

- [x] **P013-PUBLIC-API-AND-CONTRACTS**: The package root and the import contracts.
  - **Purpose**: Every public name importable from `backgammon_ai`, and the boundaries of ADR-012 enforced (F001, F016, spec Q015).
  - **What to do**:
    1. Extend `test_package.py`:
       - the package exports exactly the public names of its modules, plus `__version__`;
       - requests and decisions are frozen and slotted;
       - the package's policies and agent satisfy their protocols (typed assignments that mypy checks) (U013).
    2. Run it and see it fail.
    3. Fill `__init__.py`: the imports, a sorted `__all__` and a doctest.
    4. Add the two forbidden contracts of Q015 after the existing contracts in the root `pyproject.toml`, and check that each catches a scratch violation (in a scratch copy, outside the repository).
  - **Implements**: F001, F016, C011
  - **Files affected**:
    - **W003**: `backend/ai/src/backgammon_ai/__init__.py` (modify)
    - **W016**: `backend/ai/tests/test_package.py` (modify)
    - **W025**: `pyproject.toml` (modify)
  - **Code quality**:
    - **Follows**: PY200, PY201, Y102
    - **Avoids**: Z101, Z100
  - **Dependencies**: P012
  - **Validation**: U013; `uv run pytest backend/ai/tests/test_package.py`; `uv run lint-imports`; `make lint-backend`.

- [x] **P014-DOCS**: ADR-012, the `03-ai` chapter and the indexes.
  - **Purpose**: Record the decisions and explain the package (F018, F019, F017's docs half, spec Q018).
  - **What to do**:
    1. Review ADR-012 against the code; list it as accepted in `architecture.md`; point the blueprint's Decision 12 and its reference list at the file.
    2. Write `.knowledge/03-ai/`:
       - `index.md`;
       - `01-agent-contracts.md`, with the decision table and a Mermaid diagram;
       - `02-process-pool.md`, with the flow of a decision, recovery and testing;
       - `03-bot-ladder.md`.
    3. Make the shared docs edits:
       - add the chapter to `.knowledge/index.md`;
       - add the AI's `src` to `autoapi_dirs`, and the chapter to `MIRRORED_SECTIONS`, in `docs/conf.py`;
       - add an "AI players" toctree to `docs/index.md`;
       - add `backend/ai` to `AGENTS.md`'s project structure.
    4. Run `make docs`.
  - **Implements**: F018, F019, F017, C012, S006, S010
  - **Files affected**:
    - **W028**: `docs/conf.py` (modify)
    - **W029**: `docs/index.md` (modify)
    - **W030**: `.knowledge/index.md` (modify)
    - **W031**: `.knowledge/03-ai/index.md` (create)
    - **W032**: `.knowledge/03-ai/01-agent-contracts.md` (create)
    - **W033**: `.knowledge/03-ai/02-process-pool.md` (create)
    - **W034**: `.knowledge/03-ai/03-bot-ladder.md` (create)
    - **W035**: `.knowledge/artifacts/architecture/ADR-012-policy-agent-split-and-process-pool.md` (create)
    - **W036**: `.knowledge/artifacts/architecture/architecture.md` (modify)
    - **W037**: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (modify)
    - **W038**: `AGENTS.md` (modify)
  - **Code quality**:
    - **Follows**: Y304, PY400 (the docstrings the API pages render)
    - **Avoids**: Z113
  - **Dependencies**: P013
  - **Validation**: `make docs` (warnings are errors); the rules of `.claude/rules/knowledge-docs.md` (one H1, no skipped level, links within the folder only, Mermaid fences).

- [x] **P015-FINAL-VALIDATION**: Every gate, and the timings.
  - **Purpose**: Show the ticket is done (S001 to S010, I012).
  - **What to do**:
    1. Run the gates: `make check`, `make test-properties`, `make docs`, `uv run lint-imports`, and `uv run pre-commit run --files <every created or changed file>`.
    2. Run the AI tests three times in a row and record their wall time.
    3. Record the results; mark the plan and the spec done.
  - **Implements**: I012, S009
  - **Files affected**:
    - **W039**: `.knowledge/artifacts/tickets/BG-20/spec.md` (modify: status)
    - **W040**: `.knowledge/artifacts/tickets/BG-20/plan.md` (modify: progress and log)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P014
  - **Validation**: K004.

## 4. File Change Summary (W###)

- [x] **W001**: `backend/ai/pyproject.toml`
  - **Action**: Create
  - **Purpose**: the `backgammon-ai` distribution, built with `uv_build`, depending on the workspace's engine
  - **Related specs**: F001, C009
  - **Modified in steps**: P001
- [x] **W002**: `backend/ai/README.md`
  - **Action**: Create
  - **Purpose**: what the package holds and what arrives later
  - **Related specs**: F001, C009
  - **Modified in steps**: P001
- [x] **W003**: `backend/ai/src/backgammon_ai/__init__.py`
  - **Action**: Create
  - **Purpose**: the package docstring, every public name, `__version__`
  - **Related specs**: F001, C009
  - **Modified in steps**: P001, P013
- [x] **W004**: `backend/ai/src/backgammon_ai/py.typed`
  - **Action**: Create
  - **Purpose**: tells type checkers the package is typed
  - **Related specs**: F001
  - **Modified in steps**: P001
- [x] **W005**: `backend/ai/src/backgammon_ai/errors.py`
  - **Action**: Create
  - **Purpose**: the error hierarchy
  - **Related specs**: F015, C001
  - **Modified in steps**: P002
- [x] **W006**: `backend/ai/src/backgammon_ai/decisions.py`
  - **Action**: Create
  - **Purpose**: kinds, actions, requests, decisions, `pending_decision`, `forced_decision`, `to_command`
  - **Related specs**: F002 to F007, C002, M001 to M004
  - **Modified in steps**: P003 to P006
- [x] **W007**: `backend/ai/src/backgammon_ai/resignation.py`
  - **Action**: Create
  - **Purpose**: the resignation rule
  - **Related specs**: F011, C003
  - **Modified in steps**: P007
- [x] **W008**: `backend/ai/src/backgammon_ai/policy.py`
  - **Action**: Create
  - **Purpose**: the `Policy` protocol, its answer types and `policy_decision`
  - **Related specs**: F008, F009, C004, M005
  - **Modified in steps**: P008
- [x] **W009**: `backend/ai/src/backgammon_ai/agent.py`
  - **Action**: Create
  - **Purpose**: the `Agent` protocol
  - **Related specs**: F010, C005
  - **Modified in steps**: P008
- [x] **W010**: `backend/ai/src/backgammon_ai/policies/__init__.py`
  - **Action**: Create
  - **Purpose**: the built-in policies
  - **Related specs**: F012, C006
  - **Modified in steps**: P009
- [x] **W011**: `backend/ai/src/backgammon_ai/policies/random_policy.py`
  - **Action**: Create
  - **Purpose**: `RandomPolicy`
  - **Related specs**: F012, C006
  - **Modified in steps**: P009
- [x] **W012**: `backend/ai/src/backgammon_ai/pool.py`
  - **Action**: Create
  - **Purpose**: `PolicyPool`
  - **Related specs**: F013, C007
  - **Modified in steps**: P011
- [x] **W013**: `backend/ai/src/backgammon_ai/policy_agent.py`
  - **Action**: Create
  - **Purpose**: `PolicyAgent`
  - **Related specs**: F014, C008
  - **Modified in steps**: P012
- [x] **W014**: `backend/ai/tests/ai_test_policies.py`
  - **Action**: Create
  - **Purpose**: the test policies that workers import
  - **Related specs**: C010, T003
  - **Modified in steps**: P008, P011
- [x] **W015**: `backend/ai/tests/ai_test_matches.py`
  - **Action**: Create
  - **Purpose**: states, positions, dice and match drivers for the tests
  - **Related specs**: C010, T001, T002
  - **Modified in steps**: P004, P007, P010, P012
- [x] **W016**: `backend/ai/tests/test_package.py`
  - **Action**: Create
  - **Purpose**: packaging and public API
  - **Related specs**: U013
  - **Modified in steps**: P001, P013
- [x] **W017**: `backend/ai/tests/test_errors.py`
  - **Action**: Create
  - **Purpose**: the error hierarchy
  - **Related specs**: U001
  - **Modified in steps**: P002
- [x] **W018**: `backend/ai/tests/test_decisions.py`
  - **Action**: Create
  - **Purpose**: the vocabulary
  - **Related specs**: U002 to U008
  - **Modified in steps**: P003 to P006
- [x] **W019**: `backend/ai/tests/test_resignation.py`
  - **Action**: Create
  - **Purpose**: the resignation rule
  - **Related specs**: U009, U010
  - **Modified in steps**: P007
- [x] **W020**: `backend/ai/tests/test_policy.py`
  - **Action**: Create
  - **Purpose**: `policy_decision`
  - **Related specs**: U011
  - **Modified in steps**: P008
- [x] **W021**: `backend/ai/tests/test_random_policy.py`
  - **Action**: Create
  - **Purpose**: `RandomPolicy`
  - **Related specs**: U012
  - **Modified in steps**: P009
- [x] **W022**: `backend/ai/tests/test_decision_properties.py`
  - **Action**: Create
  - **Purpose**: the random-walk properties
  - **Related specs**: U015, U016
  - **Modified in steps**: P010
- [x] **W023**: `backend/ai/tests/test_pool.py`
  - **Action**: Create
  - **Purpose**: the pool with real workers
  - **Related specs**: I004 to I006, I008, I010, U014
  - **Modified in steps**: P011
- [x] **W024**: `backend/ai/tests/test_policy_agent.py`
  - **Action**: Create
  - **Purpose**: the agent with real workers
  - **Related specs**: I001 to I003, I007, I009 to I011, U014
  - **Modified in steps**: P012
- [x] **W025**: `pyproject.toml`
  - **Action**: Modify (shared, additive)
  - **Purpose**: pytest `pythonpath`, coverage `source_pkgs`, import-linter `root_packages`, two contracts
  - **Related specs**: F016, F017
  - **Modified in steps**: P001, P013
- [x] **W026**: `Makefile`
  - **Action**: Modify (shared, additive)
  - **Purpose**: `PY_PACKAGES` gains `backend/ai`
  - **Related specs**: F017
  - **Modified in steps**: P001
- [x] **W027**: `uv.lock`
  - **Action**: Modify (by `uv sync`)
  - **Purpose**: the new workspace member
  - **Related specs**: F001
  - **Modified in steps**: P001
- [x] **W028**: `docs/conf.py`
  - **Action**: Modify (shared, additive)
  - **Purpose**: `autoapi_dirs` and `MIRRORED_SECTIONS`
  - **Related specs**: F017, F019
  - **Modified in steps**: P014
- [x] **W029**: `docs/index.md`
  - **Action**: Modify (shared, additive)
  - **Purpose**: the "AI players" toctree
  - **Related specs**: F019
  - **Modified in steps**: P014
- [x] **W030**: `.knowledge/index.md`
  - **Action**: Modify (shared, additive)
  - **Purpose**: the `03-ai` chapter entry
  - **Related specs**: F019
  - **Modified in steps**: P014
- [x] **W031** to **W034**: `.knowledge/03-ai/index.md`, `01-agent-contracts.md`, `02-process-pool.md`, `03-bot-ladder.md`
  - **Action**: Create
  - **Purpose**: the chapter
  - **Related specs**: F019, C012
  - **Modified in steps**: P014
- [x] **W035**: `.knowledge/artifacts/architecture/ADR-012-policy-agent-split-and-process-pool.md`
  - **Action**: Create
  - **Purpose**: the decision record
  - **Related specs**: F018, S006
  - **Modified in steps**: written with the spec; reviewed in P014
- [x] **W036**: `.knowledge/artifacts/architecture/architecture.md`
  - **Action**: Modify
  - **Purpose**: ADR-012 moves from planned to accepted
  - **Related specs**: F018
  - **Modified in steps**: P014
- [x] **W037**: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`
  - **Action**: Modify
  - **Purpose**: Decision 12's reference and the ADR list point at ADR-012's file
  - **Related specs**: F018
  - **Modified in steps**: P014
- [x] **W038**: `AGENTS.md`
  - **Action**: Modify (shared, additive)
  - **Purpose**: the project structure lists `backend/ai`
  - **Related specs**: F017
  - **Modified in steps**: P014
- [x] **W039**: `.knowledge/artifacts/tickets/BG-20/spec.md`
  - **Action**: Create
  - **Purpose**: the spec
  - **Related specs**: all
  - **Modified in steps**: before P001; status in P015
- [x] **W040**: `.knowledge/artifacts/tickets/BG-20/plan.md`
  - **Action**: Create
  - **Purpose**: this plan
  - **Related specs**: all
  - **Modified in steps**: every step

## 5. Integration Points (G###)

- **G001-MATCH-SESSIONS** (BG-22): a session builds requests with `pending_decision(state)`, awaits `agent.decide(request)` for an agent seat, and turns the decision into its command.
  - **Connects**: `backgammon_server.application` with `backgammon_ai.agent` and `backgammon_ai.decisions`.
  - **Contract**: A004, A006, A011.
  - **Implemented in**: P005, P006, P008 (the contract); BG-22 (the use).
- **G002-COMPOSITION-ROOT** (BG-22, BG-23): `main.py` creates one `PolicyPool`, the policies and the `PolicyAgent`s, and closes the pool at shutdown.
  - **Connects**: `backgammon_server.main` with `backgammon_ai.pool`, `backgammon_ai.policy_agent` and `backgammon_ai.policies`.
  - **Contract**: A012 to A014.
  - **Implemented in**: P009, P011, P012.
- **G003-ARENA** (BG-31): the arena drives policies in-process with `policy_decision` and `to_command`, as the tests' match driver does.
  - **Connects**: `backgammon_ai.arena` with `backgammon_ai.policy` and `backgammon_ai.decisions`.
  - **Contract**: A004, A006, A010.
  - **Implemented in**: P006, P008, P010.
- **G004-OTHER-AGENTS** (BG-34): `ClaudeAgent` implements `Agent`, skipping forced decisions with `forced_decision`, checking its answers with `allows`, and falling back through `policy_decision`.
  - **Connects**: `backgammon_ai.llm` with `backgammon_ai.agent`, `backgammon_ai.decisions` and `backgammon_ai.policy`.
  - **Contract**: A003, A005, A010, A011.
  - **Implemented in**: P005, P008.

## 6. Testing Checkpoints (K###)

- [x] **K001-VOCABULARY**: The package, its errors and the decision vocabulary pass.
  - **After step**: P006
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`
  - **Validates**: U001 to U008, F001 to F007, F015
- [x] **K002-POLICIES**: The resignation rule, the protocols, the random policy and the properties pass.
  - **After step**: P010
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/ai -q --durations=5`
  - **Validates**: U009 to U012, U015, U016, F008 to F012
- [x] **K003-POOL-AND-AGENT**: The pool and the agent pass with real workers, quickly.
  - **After step**: P012
  - **Run**: `make lint-backend`; `make typecheck-backend`; `make test-backend`; `uv run pytest backend/ai -q --durations=15`
  - **Validates**: I001 to I011, U014, F013, F014, N001, N002, N006, N007
- [x] **K004-EVERYTHING**: Every gate, the docs, the hooks and three timed runs.
  - **After step**: P015
  - **Run**:
    - `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    - `uv run pre-commit run --files <every created or changed file>`;
    - `uv run pytest backend/ai -q`, three times, timed.
  - **Validates**: I012, S001 to S010

## 7. Commit Points (X###)

The user commits one commit per ticket after review, so every commit point below is squashed into a single BG-20 commit after review, and stays unchecked here.

- [ ] **X001-SPEC-PLAN-ADR**: The spec, the plan and ADR-012 (squashed into a single BG-20 commit after review).
  - **After step**: before P001
  - **Includes files**: W035, W039, W040
  - **Message template**: `docs: add the BG-20 spec, plan and ADR-012 (BG-20)`
- [ ] **X002-PACKAGE-AND-VOCABULARY**: The package, its errors and the decision vocabulary (squashed into a single BG-20 commit after review).
  - **After step**: P006
  - **Includes files**: W001 to W006, W015 to W018, W025 to W027
  - **Message template**: `feat(ai): add the decision vocabulary of the AI package (BG-20)`
- [ ] **X003-POLICIES**: The resignation rule, the protocols, the random policy and the properties (squashed into a single BG-20 commit after review).
  - **After step**: P010
  - **Includes files**: W007 to W011, W014, W019 to W022
  - **Message template**: `feat(ai): add the Policy and Agent contracts and RandomPolicy (BG-20)`
- [ ] **X004-POOL-AND-AGENT**: The process pool and the policy agent (squashed into a single BG-20 commit after review).
  - **After step**: P012
  - **Includes files**: W012, W013, W023, W024
  - **Message template**: `feat(ai): run policies in a spawn-based process pool with a fallback (BG-20)`
- [ ] **X005-API-CONTRACTS-DOCS**: The package API, the import contracts and the docs (squashed into a single BG-20 commit after review).
  - **After step**: P014
  - **Includes files**: W003, W016, W025, W028 to W034, W036 to W038
  - **Message template**: `docs: document the AI contracts and the process pool (BG-20)`

## 8. Final Validation & Acceptance

- **Functional validation:** F001 to F019, through U001 to U016 and I001 to I012.
- **Non-functional validation:**
  - N001 (I007), N002 (I002, I005), N003 (U012, I001);
  - N004 (`make typecheck-backend`, U013), N005 (deptry, `lint-imports`);
  - N006 (K003 and K004 timings), N007 (I010, `filterwarnings`);
  - N008 (the coverage reports), N009 (doctests, ruff's docstring rules), N010 (the spawn context).
- **Edge cases:** E001 to E014, as listed per step.
- **Manual testing:** none required by the ticket; read the rendered chapter and ADR-012 once.
- **Acceptance criteria:**
  - S001 to S010, mapped to the ticket's acceptance criteria and Definition of Done;
  - the pull request and `ci-ok` follow the user's commit.

## 9. Rollback Plan

- **Safe stop points:** the checkpoints K001 to K003 each leave a green tree; once committed, the single BG-20 commit.
- **Revert procedure:** the change is additive.
  - Delete `backend/ai/`, `.knowledge/03-ai/`, ADR-012 and this ticket's folder.
  - Restore from git: `pyproject.toml`, `Makefile`, `uv.lock`, `docs/conf.py`, `docs/index.md`, `.knowledge/index.md`, `architecture.md`, the blueprint and `AGENTS.md`.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **A015, `check_decision`.** `to_command` and `policy_decision` needed the same check, with a message that says what was allowed, so it became a public function of `decisions.py` rather than a private helper shared across modules. The spec lists it (A015, F007).
- **Q017, shared files.** Ruff's `src` also gained `backend/ai/src`, so that imports of `backgammon_ai` sort as first-party in the tests as the engine's do. `docs/conf.py`'s `autoapi_dirs` became one entry per line, because ruff formats the file and two entries no longer fit on one line.
- **I005, I007, T003.** The stuck-worker test identifies the worker by its process id after warm-up instead of a file the slow policy writes, and the responsiveness test waits a second instead of half a second (see the deviations below). The spec follows.
- No other gap: every F###, S###, E###, U### and I### item is implemented and tested.

## Lessons Learned

- A process pool sends a fresh copy of the policy with every task. A random policy that advanced its own generator would advance only the copy, so every pooled decision would repeat the same choice: policies must be pure functions of their configuration and the request, which is also what makes a seeded run reproducible.
- Process tests must never let timing decide an outcome. Under a load average of about 150 (other agents' jobs on the same machine), one run failed: a margin of half a second to a second was not enough for a worker to be scheduled. Lopsided margins fixed it: generous deadlines on success paths, policies that would sleep for a minute on failure paths, and warmed pools wherever a worker must have started.
- Killing an executor's workers before `shutdown(wait=True)` fails every pending future with `BrokenProcessPool` and returns in about 5 ms; `shutdown(cancel_futures=True)` would cancel other agents' futures, which they would take for their own cancellation.
- `--include='*/backgammon_ai/*'` matches every file of this repository, whose folder is itself named `backgammon_ai`; `--include='*/src/backgammon_ai/*'` selects the package.
- Hypothesis leans toward the first element of `sampled_from`: with the double 1-1 first, a fifth of the random walks stalled on tied opening rolls. Putting doubles last made every walk play.
- `caplog` captures every logger's records, so a test that counts an agent's warnings filters them by logger name.
- A protocol without `@runtime_checkable` refuses `isinstance` and `issubclass`; explicit subclassing shows in the class's MRO, and `@typing.override` also tells ruff that an ignored parameter belongs to the protocol's signature.

## Key Decisions and Deviations From Plan

- **P005.** `_required()` narrows the optional fields a decision phase guarantees (the game, the dice) and raises `InvalidRequestError` when one is missing; the no-game test covers its error, so the module needs neither `cast` nor `assert` (as the engine's `_present()` does).
- **P010.** The walks run a fortieth of the profile's examples (50 in CI), not a twentieth: at a twentieth they took 7.1 s in CI, 3.8 s at a fortieth. Each walk runs up to 200 commands, about one random 1-point match, and the statistics show every kind of request in the walks.
- **P011.** The pool submits to the executor and wraps the future itself (what `loop.run_in_executor` does) and awaits it with `asyncio.wait_for`, so that after a missed deadline it can tell whether the decision had started. A policy's own `TimeoutError` is told apart from the deadline because its future is done.
- **P011, more tests.** Coverage showed one branch untested: a failure on an executor already replaced. Two tests now cover it and document the behaviour: a crash also fails the decision running beside it (both fall back, and the executor is replaced once), and closing a pool fails the decision in flight.
- **P011, P012, robustness.** After the run that failed under load: the stuck-worker test identifies the worker by its process id after warm-up, with a two-second deadline; the decision ahead of a queued one sleeps two seconds; the decision beside a crash sleeps "forever"; the responsiveness test waits a second. The warm-up's own decisions sleep 0.1 s instead of 0.3 s.
- **P012.** A control test runs the same slow policy on the event loop and shows it stops the ticker, so the responsiveness test is known to be able to fail.
- **P013.** Each new import contract was checked on a scratch copy of the package, outside the repository, with injected violations (`fastapi` in a module, the pool imported by `decisions`, `asyncio` imported by a policy): both broke, naming each chain, while the real tree keeps all four contracts.
- **P014.** The blueprint's Decision 12 and its ADR list point at ADR-012's file, and `architecture.md` lists it as accepted; earlier tickets had left their own blueprint references as planned, which this ticket does not change.
- **Cleanup.** The prototypes, probes, stress-run logs and the scratch copy for the contracts live in the session's scratch folder, outside the repository.

## Validation Results

The machine was shared with other agents, and its load average swung between about 8 and 150 during the work; timings are given with the load where it mattered.

- **K001 (vocabulary):** `make lint-backend`, `make typecheck-backend` and `make test-backend` pass: 1,593 tests, 100% coverage, the engine at 100%.
- **K002 (policies):** the same gates pass: 1,659 tests, 100% coverage. At the `ci` profile the walks took 7.1 s at a twentieth of the examples, then 3.8 s at a fortieth; the whole-match property about 1 s.
- **K003 (pool and agent):** the same gates pass: 1,699 tests, 100% coverage; the AI package alone reaches 100% (346 statements, 72 branches) from its own tests. One run of the AI suite failed under a load average of about 150; the timing fixes followed (see the deviations). Stress runs after the fixes: three copies of the AI suite at once, twice, then six copies at once: all nine runs passed (about 14 s each with three copies, 58 to 76 s each with six).
- **K004 (everything, on the final code):**
  - `make check` passes (exit 0, 2 min 11 s):
    - the backend's lint, types and import contracts;
    - its tests: 1,718 tests, 100% coverage (1,988 statements, 522 branches), the engine at 100% (1,600 statements, 444 branches);
    - the frontend's 1,131 tests in 41 files;
    - the 170 context XML files.
  - `make test-properties` passes: 1,718 tests at the `ci` profile, 2 min 28 s.
  - `make docs` passes with warnings as errors (16 s): the `03-ai` chapter, ADR-012 and the API pages of the eight `backgammon_ai` modules render, with the Mermaid diagrams and the table of `decisions.py`.
  - `uv run lint-imports`: 4 contracts kept. Each new contract broke on a scratch copy with injected violations.
  - `uv run pre-commit run --files` on the 40 created or changed files: every hook that applies passed, and none changed a file.
  - The AI tests three times in a row, at load average 8 to 10: 225 passed each time, in 13.4 s, 21.1 s (during a load spike) and 12.7 s of wall time. At the `ci` profile: 225 passed in 45.9 s at load average 22, of which the walks took 7.7 s.
- **Test counts:** 225 AI tests:
  - 217 tests: 78 in `test_decisions.py`, 34 in `test_resignation.py`, 21 in `test_package.py`, 20 in `test_pool.py`, 20 in `test_policy_agent.py`, 16 in `test_errors.py`, 13 in `test_policy.py`, 13 in `test_random_policy.py`, 2 properties in `test_decision_properties.py`;
  - 8 doctests.

  The backend total went from 1,493 to 1,718.
- **Time:** most of the AI suite's time is spent starting worker processes (each spawned worker re-imports the test runner's entry point, then the package), about 20 of them over the suite, and in the sleeps of the slow policies. CPU time is about 4 s.

## Plan Authoring Rules (Do Not Skip)

- **ID format:** LETTER + 3 DIGITS + DASH + SHORT-NAME (e.g., P001-CREATE-PARSER)
- **Numbering:** increment sequentially within each plan category (P/W/K/X/G), starting at 001
- Every P### step must reference spec IDs (F/C/M/E/U/I) and cite Y/Z IDs for code quality expectations
- Work Packages are headings only; do not introduce a second task ID scheme (e.g., `T01`)
