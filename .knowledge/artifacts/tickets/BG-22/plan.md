# Implementation Plan: MatchSession actor and seat orchestration

**File:** `.knowledge/artifacts/tickets/BG-22/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-22/spec.md`
**Task ID:** BG-22
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-22-match-session-actor` for the
owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points wait for the
review, and will be squashed into a single BG-22 commit
**Last Updated:** 2026-12-24
**Completed Steps:** 18 / 18

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-22-match-session-actor`, created from `main` at `c595908` ("feat(ai): merge
  the Policy and Agent contracts, RandomPolicy and the policy pool (BG-20) (#31)").
- `uv sync` and `npm ci --prefix frontend` (`make check` runs the frontend checks too).
- No third-party package: the server gains the workspace's `backgammon-ai` (spec D003).
- BG-17 (frontend), BG-23 (`api/`, settings, `main.py`'s web wiring, `make api`) and BG-31
  (`backend/ai/`) run in parallel: no file of `frontend/`, `backend/ai/` or the server's
  `api/` is touched, and every shared edit is small and additive (spec D004).

**Open questions (from spec Q###)**
- All decided in the spec. Q004 (acting seats), Q005 (the session starts every game of a
  bot match itself), Q008 (no retry for a failing agent) and Q011 (a ten-minute idle
  timeout, cancel at shutdown) deserve the owner's confirmation.

**Risks (from spec R###)**
- **R001-DEADLOCK-THROUGH-DELIVERY**: documented on the port (P005) and the bus (P006).
- **R002-FLAKY-ASYNC-TESTS**: in-process agents, polled waits, generous deadlines (P007,
  P015); three back-to-back runs (P018).
- **R003-PARALLEL-SHARED-FILES**: additive edits, listed in P003, P005, P013, P014, P017.
- **R004-BOT-SEAT-STALLS**: logged, re-asked on rebuild (P010, P012).

## 1. Implementation Strategy

- **Inside out, test first (Y415).** The dependency and the import contract; the seat
  values and the pure acting-seat rule; the ports, the error and their adapters; the
  test support; the session actor in four slices (the queue, the seats, the failures
  and the resync, the lifecycle); the registry; the application's API; the composition
  root; the integration tests with a real pool; the two properties; the documents; the
  full validation.
- **Constraints.** ADR-002 (sessions in `application/`, the composition root wires the
  pool), ADR-004 (one command, one unit of work), ADR-005 (one single writer per match,
  decisions to the acting seat only, lazy rebuild), ADR-012 (sessions call
  `Agent.decide` and nothing else; one pool, closed at shutdown).
- **No commits.** Everything stays uncommitted for the owner's review; the commit points
  below are squashed into a single BG-22 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-22/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-02-PLAYABLE-SLICE.md` (BG-22; BG-24 for the consumer)
- ADRs: `ADR-002-layering-and-package-boundaries.md`,
  `ADR-004-event-sourced-match-decider.md`, `ADR-005-real-time-protocol.md`,
  `ADR-012-policy-agent-split-and-process-pool.md`
- Upstream specs: `.knowledge/artifacts/tickets/BG-21/spec.md` (the use cases, the
  harness), `.knowledge/artifacts/tickets/BG-20/spec.md` (agents, the pool, test
  policies), `.knowledge/artifacts/tickets/BG-19/spec.md` (`decision_message`, M008)
- Similar code: `backend/server/src/backgammon_server/infrastructure/events.py` (the bus),
  `backend/server/tests/test_turn_command_properties.py` (a property through the use
  case), `backend/ai/tests/test_policy_agent.py` (a module pool shared across loops)

## 2. Requirements Traceability

- **F001-SINGLE-WRITER**, **F002-ANSWERS**, **F014-ABANDONED-SUBMISSIONS**: P008
- **F003-ACTING-SEATS**: P004
- **F004-PENDING-DECISIONS**, **F005-AGENT-SEATS**, **F006-NEXT-GAME**: P009
- **F007-STALE-OWN-COMMANDS**, **F008-RESYNC**: P010
- **F009-REGISTRY**, **F010-SEAT-RESOLUTION**, **F011-PENDING-FOR-A-PRINCIPAL**: P012
- **F012-IDLE-RETIREMENT**, **F013-STOP**: P011, P012
- **F015-COMMAND-IDS**: P005, P006
- **F016-NOTICE-DELIVERY**: P006
- **F017-COMPOSITION-ROOT**: P014
- **F018-IMPORT-CONTRACT**: P003
- **F019-DOCS**: every step (docstrings), P017
- **N001** to **N008**: P003 (layering), P008 to P012 (isolation, no leaks), P015
  (determinism), P016 (test time), P018 (coverage and the full check)
- **E001** to **E022**: the U-tests named in each step
- **Deferred** (spec Out of Scope): the startup sweeper (M3); `decision_required`, presence
  and sockets (BG-24); the FastAPI lifespan (BG-23); decision deadlines (M6); the
  heuristic fallback (BG-32)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415). Async scenarios run through BG-21's
  `run_async`; tests use the real use case over the in-memory store and hand-written
  agents, notifiers and unit-of-work wrappers (Z303).
- Waits poll a condition every millisecond with a generous timeout, so no outcome depends
  on timing (spec Q015); tests that stop sessions check that no task is left.
- Integration: complete matches through the sessions (against the Random agent through a
  real one-worker pool, and in hot-seat), the deadline fallback, the wired server.
- Properties (Y414): interleavings of concurrent submitters equal a serial order; commands
  from several sources keep the session true to the store.
- Checkpoints: K001 after the ports and adapters, K002 after the session and the
  registry, K003 after the integration tests and properties, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install the workspace
  - **Purpose**: a clean branch from `main` with every tool installed
  - **What to do**: `git switch -c ft/BG-22-match-session-actor`; `git log --oneline -2`;
    `uv sync`; `npm ci --prefix frontend`
  - **Implements**: D003
  - **Files affected**: none
  - **Code quality**: **Follows**: AGENTS.md (public registries only)
  - **Dependencies**: none
  - **Validation**: the top commit is `c595908`; both installs succeed

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Dependency and contract

- [x] **P003-AI-DEPENDENCY-AND-CONTRACT**: the server depends on the AI package, through
  its agent contract only
  - **Purpose**: make `backgammon_ai` importable by the server, and fence what the
    application may import from it
  - **What to do**:
    - change `test_the_engine_is_the_only_runtime_dependency` to expect the engine and the
      AI package, and see it fail;
    - `backend/server/pyproject.toml`: `dependencies` gains `backgammon-ai`, with its
      workspace source; `uv sync` (updates `uv.lock`);
    - root `pyproject.toml` (additive): the forbidden contract of Q014 after the existing
      ones; `mypy_path` gains `backend/ai/tests` (Q015);
  - **Interface/contract notes**: the contract forbids `backgammon_ai.policies`,
    `.policy`, `.policy_agent`, `.pool`, `.resignation`, indirect imports included
  - **Implements**: F018, D002, D003, N003
  - **Files affected**: **W003**, **W004**, **W005**, **W006**
  - **Code quality**: **Follows**: Y102, Y104 (ADR-002, ADR-012). **Avoids**: Z100
  - **Dependencies**: P002
  - **Validation**: `uv run pytest backend/server/tests/test_package.py -q`;
    `uv run lint-imports` (7 contracts kept, then the new one too); a temporary probe
    importing the package root from `application/` breaks the new contract, then is
    reverted

### Work Package: Seats

- [x] **P004-SEATS**: the seat kinds, the acting seats and the agent's action
  - **Purpose**: one pure rule for who must act, tested for every phase and seat kind
  - **What to do**: write `test_seats.py` (U001 to U003) and see it fail; write
    `application/seats.py`: `ClientSeat`, `AgentSeat`, `Seat`, `MatchSeats`,
    `ActingSeat`, `PendingDecision`, `acting_seats`, `agent_action`
  - **Interface/contract notes**: A001 to A003; M001 to M005; L001
  - **Implements**: F003, C001, M001 to M005, E016, E017
  - **Files affected**: **W007**, **W008**
  - **Code quality**: **Follows**: PY301, PY302, PY319, Y220. **Avoids**: PZ115, Z203
  - **Dependencies**: P003
  - **Validation**: U001 to U003; `uv run pytest backend/server/tests/test_seats.py -q`;
    `uv run mypy backend/server/src backend/server/tests`

### Work Package: Ports and adapters

- [x] **P005-PORTS-AND-ERROR**: the notifier port, command ids and the closed-session error
  - **Purpose**: what the sessions need from the world, as ports owned by the application
  - **What to do**: tests first: `MatchSessionClosedError` is an `ApplicationError` outside
    the four groups (`test_errors.py`), `CountingIds.new_cmd_id` counts; then
    `DecisionNotifier` and `IdSource.new_cmd_id` in `ports.py`, the error in `errors.py`,
    `CountingIds.new_cmd_id` in `server_fakes.py` (additive)
  - **Interface/contract notes**: A004, A005; M006; the port's docstring states R001
  - **Implements**: F015 (port), C002, C003, M006
  - **Files affected**: **W009**, **W010**, **W011**, **W012**
  - **Code quality**: **Follows**: PY102, PY501, PY507. **Avoids**: PZ113
  - **Dependencies**: P004
  - **Validation**: `uv run pytest backend/server -q`; mypy on the server

- [x] **P006-ADAPTERS**: the decision bus and UUIDv7 command ids
  - **Purpose**: the M2 implementations of the new ports
  - **What to do**: tests first (`test_decision_bus.py`, U018; `test_sources.py`, U019);
    then `infrastructure/decisions.py` (`DecisionListener`, `LocalDecisionBus`) and
    `RandomIdSource.new_cmd_id` (L010); the infrastructure package's docstring names the
    bus
  - **Implements**: F015, F016, C006, C007
  - **Files affected**: **W013**, **W014**, **W015**, **W016**, **W030**
  - **Code quality**: **Follows**: Y221, PY102. **Avoids**: PZ201
  - **Dependencies**: P005
  - **Validation**: U018, U019; `uv run pytest backend/server -q`; `uv run lint-imports`

### Work Package: The session

- [x] **P007-SESSION-TEST-SUPPORT**: the helpers every session test shares
  - **Purpose**: small, honest fakes and a rig, written once (Y412, Z303)
  - **What to do**: `server_sessions.py`: `eventually`, `assert_no_tasks_left`,
    `RecordingNotifier`, `FailingNotifier`, `InstantAgent`, `GatedAgent`, `FailingAgent`,
    `WrongAgent`, `OverlapMeter`, `SessionRig`
  - **Implements**: C010, T001 to T004
  - **Files affected**: **W017**
  - **Code quality**: **Follows**: Y412, PY102. **Avoids**: Z303
  - **Dependencies**: P006
  - **Validation**: mypy on the server; the helpers are exercised by P008 onwards

- [x] **P008-SESSION-QUEUE**: one writer: the queue, the answers, abandoned submissions
  - **Purpose**: the actor's core: FIFO, one command at a time, one answer per submitter
  - **What to do**: tests first (U004 to U007, through a started session); then
    `MatchSession.__init__`, `start`, `submit`, the task loop (without idling yet),
    `_process`, `_adopt` with the client seats only
  - **Interface/contract notes**: A006, A007; L002, L003, L004
  - **Implements**: F001, F002, F014, C004, E001 to E004
  - **Files affected**: **W018**, **W019**
  - **Code quality**: **Follows**: Y222, PZ113, PZ203, PY129. **Avoids**: PZ115, Z102
  - **Dependencies**: P007
  - **Validation**: U004 to U007; `uv run pytest backend/server/tests/test_match_session.py -q`

- [x] **P009-SESSION-SEATS**: notices to the acting seat, agents, the next game
  - **Purpose**: tell client seats, drive agent seats, start the games of bot matches
  - **What to do**: tests first (U008 to U010); then the notices after each moving
    command, `_drive` and `_ask` (L005)
  - **Implements**: F004, F005, F006
  - **Files affected**: **W018**, **W019**
  - **Code quality**: **Follows**: Y221, Y222, Y220. **Avoids**: Z100 (only `Agent`)
  - **Dependencies**: P008
  - **Validation**: U008 to U010

- [x] **P010-SESSION-FAILURES-AND-RESYNC**: stale and failing decisions, another writer
  - **Purpose**: a bad agent, a bad listener or another writer never stops a match's
    writer, and never leaves it behind
  - **What to do**: tests first (U011 to U013); then the logging of the session's own
    refusals, the task's error boundary, the adoption of newer outcomes and `_resync`
    (L006)
  - **Implements**: F007, F008, E005 to E009
  - **Files affected**: **W018**, **W019**
  - **Code quality**: **Follows**: PY500 (one documented boundary), PY513.
    **Avoids**: Z203
  - **Dependencies**: P009
  - **Validation**: U011 to U013

- [x] **P011-SESSION-LIFECYCLE**: idle retirement and stop
  - **Purpose**: sessions that end cleanly, leaving no task
  - **What to do**: tests first (U014, U015 for the session); then the idle timeout in
    the task loop, retirement, `stop` (L007)
  - **Implements**: F012, F013, E010, E011, E012 (session), E020, N005
  - **Files affected**: **W018**, **W019**
  - **Code quality**: **Follows**: PY503 (`asyncio.timeout`). **Avoids**: PZ113
  - **Dependencies**: P010
  - **Validation**: U014, U015; `assert_no_tasks_left` in each

### Work Package: The registry

- [x] **P012-REGISTRY**: `MatchSessions`: lazy build, rebuild, close
  - **Purpose**: one live session per active match, rebuilt from the store
  - **What to do**: tests first (`test_match_sessions.py`: U016, U017); then
    `MatchSessions` (L008, L009) and `DEFAULT_IDLE_TIMEOUT`
  - **Interface/contract notes**: A009 to A013
  - **Implements**: F009 to F013, C005, E012 to E015, E018, E019, E021, E022
  - **Files affected**: **W020**, **W021**
  - **Code quality**: **Follows**: Y103, Y100. **Avoids**: PZ201, PZ203
  - **Dependencies**: P011
  - **Validation**: U016, U017; `uv run pytest backend/server -q`

- [x] **P013-APPLICATION-API**: the new public names
  - **Purpose**: one import path for BG-24
  - **What to do**: `test_package.py` (additive): `MODULES` gains `match_session`,
    `match_sessions`, `seats`; `VALUE_OBJECTS` gains the new values; see it fail; then
    re-export them in `application/__init__.py` and mention the sessions in its docstring
  - **Implements**: C009, U020
  - **Files affected**: **W006**, **W022**
  - **Code quality**: **Follows**: PY200, PY201
  - **Dependencies**: P012
  - **Validation**: U020

### Work Package: Composition root and integration

- [x] **P014-COMPOSITION-ROOT**: one pool, the Random bot's agent, the sessions, shutdown
  - **Purpose**: the wired server plays bot seats
  - **What to do**: tests first (`test_composition_root.py`, additive: U021, I003); then
    `main.py` (additive): `BOT_DEADLINE`, `built_in_agents`, the new `Application`
    fields, the wiring in `build_application`, `shutdown_application`
  - **Implements**: F017, C008, S008
  - **Files affected**: **W023**, **W024**
  - **Code quality**: **Follows**: Y103, Y205 (one pool). **Avoids**: PZ115, PZ201
  - **Dependencies**: P013
  - **Validation**: U021, I003; `uv run lint-imports`

- [x] **P015-INTEGRATION-MATCHES**: complete matches through the sessions
  - **Purpose**: the acceptance test of the ticket and its neighbours
  - **What to do**: `test_session_matches.py`: a module-scoped one-worker pool; I001 (a
    3-point match against the Random agent through the pool, equal to the in-process
    replay), I002 (the deadline fallback), I004 (a hot-seat match)
  - **Implements**: S005, S007, N006
  - **Files affected**: **W025**
  - **Code quality**: **Follows**: Y406, Y413. **Avoids**: Z305 (one pool per module)
  - **Dependencies**: P014
  - **Validation**: I001, I002, I004; their wall time recorded below

- [x] **P016-PROPERTIES**: interleavings and sources (Y414)
  - **Purpose**: the single writer's defining property, and the sources the first one
    leaves out
  - **What to do**: `test_session_properties.py`: I005 and I006, sized as Q016
  - **Implements**: S001 to S004, F001 to F009
  - **Files affected**: **W026**
  - **Code quality**: **Follows**: Y414, Y404
  - **Dependencies**: P015
  - **Validation**: I005, I006 at the `dev` and `ci` profiles; cost recorded below

### Work Package: Documentation and validation

- [x] **P017-DOCS**: the architecture page and the README
  - **Purpose**: readers find the sessions and the seats where the server is described
  - **What to do**: `architecture.md`: a "Match sessions and seats" subsection at the end
    of the server section (additive, with its own diagram, one H1, no skipped levels);
    the server's README: the sessions
  - **Implements**: F019
  - **Files affected**: **W027**, **W028**
  - **Code quality**: **Follows**: `.claude/rules/knowledge-docs.md`
  - **Dependencies**: P016
  - **Validation**: `make docs`

- [x] **P018-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **Purpose**: a green, reviewable branch
  - **What to do**: `make check`; `make test-properties`; `make docs`;
    `uv run lint-imports`; `uv run pre-commit run --files <W001 to W030>`; the server's
    tests three times in a row, with their wall time; update this plan's log
  - **Implements**: S009, I007, N007, N008
  - **Files affected**: **W002**
  - **Dependencies**: P017
  - **Validation**: every command passes

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-22/spec.md` (create; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-22/plan.md` (create; P002, P018)
- [x] **W003**: `backend/server/pyproject.toml` (modify, shared: the AI dependency; P003)
- [x] **W004**: `pyproject.toml` (modify, shared: the contract, `mypy_path`; P003)
- [x] **W005**: `uv.lock` (modify: the server's new dependency; P003)
- [x] **W006**: `backend/server/tests/test_package.py` (modify, shared; P003, P013)
- [x] **W007**: `backend/server/src/backgammon_server/application/seats.py` (create; C001;
  P004)
- [x] **W008**: `backend/server/tests/test_seats.py` (create; U001 to U003; P004)
- [x] **W009**: `.../application/ports.py` (modify; C002; P005)
- [x] **W010**: `.../application/errors.py` (modify; C003; P005)
- [x] **W011**: `backend/server/tests/test_errors.py` (modify; P005)
- [x] **W012**: `backend/server/tests/server_fakes.py` (modify, shared: `CountingIds`; P005)
- [x] **W013**: `.../infrastructure/decisions.py` (create; C006; P006)
- [x] **W014**: `backend/server/tests/test_decision_bus.py` (create; U018; P006)
- [x] **W015**: `.../infrastructure/ids.py` (modify; C007; P006)
- [x] **W016**: `backend/server/tests/test_sources.py` (modify; U019; P006)
- [x] **W017**: `backend/server/tests/server_sessions.py` (create; C010; P007)
- [x] **W018**: `.../application/match_session.py` (create; C004; P008 to P011)
- [x] **W019**: `backend/server/tests/test_match_session.py` (create; U004 to U015; P008
  to P011)
- [x] **W020**: `.../application/match_sessions.py` (create; C005; P012)
- [x] **W021**: `backend/server/tests/test_match_sessions.py` (create; U016, U017; P012)
- [x] **W022**: `.../application/__init__.py` (modify; C009; P013)
- [x] **W023**: `backend/server/src/backgammon_server/main.py` (modify, shared; C008; P014)
- [x] **W024**: `backend/server/tests/test_composition_root.py` (modify; U021, I003; P014)
- [x] **W025**: `backend/server/tests/test_session_matches.py` (create; I001, I002, I004;
  P015)
- [x] **W026**: `backend/server/tests/test_session_properties.py` (create; I005, I006;
  P016)
- [x] **W027**: `.knowledge/artifacts/architecture/architecture.md` (modify, shared: the
  server section; P017)
- [x] **W028**: `backend/server/README.md` (modify; P017)
- [x] **W029**: `backend/server/src/backgammon_server/__init__.py` (modify if its
  docstring needs the sessions; P017)
- [x] **W030**: `.../infrastructure/__init__.py` (modify: the docstring names the bus;
  P006)

## 5. Integration Points (G###) (Optional)

- **G001-WEBSOCKET**: BG-24 submits every command through `MatchSessions.submit`, re-sends
  `pending_decisions` after `hello`, listens on `LocalDecisionBus` and builds
  `decision_message` from each `PendingDecision`. **Contract**: A004, A009, A010, M005,
  M006. **Implemented in**: P005, P006, P012.
- **G002-LIFESPAN**: BG-23's FastAPI lifespan awaits `shutdown_application(app)`.
  **Contract**: A015. **Implemented in**: P014.
- **G003-AGENTS**: BG-32 and BG-34 add agents to `built_in_agents`. **Contract**: A014,
  M002. **Implemented in**: P014.
- **G004-SWEEPER**: M3's startup sweeper calls `MatchSessions.session(match_id)` for the
  bot matches that wait on a bot. **Contract**: A011. **Implemented in**: P012.

## 6. Testing Checkpoints (K###)

- [x] **K001-PORTS-GREEN**: the dependency, the seats, the ports and the adapters
  - **After step**: P006
  - **Run**: `uv run pytest backend/server -q`; `uv run mypy backend/server/src
    backend/server/tests`; `uv run lint-imports`
  - **Validates**: U001 to U003, U018, U019
- [x] **K002-SESSIONS-GREEN**: the session and the registry
  - **After step**: P013
  - **Run**: as K001, plus `uv run ruff check backend/server` and
    `uv run ruff format --check backend/server`
  - **Validates**: U004 to U017, U020
- [x] **K003-INTEGRATION-GREEN**: the composition root, the matches and the properties
  - **After step**: P016
  - **Run**: `make test-backend`; `HYPOTHESIS_PROFILE=ci uv run pytest backend/server -q`
  - **Validates**: U021, I001 to I006
- [x] **K004-FULL-VALIDATION**: everything CI runs, and the ticket's extras
  - **After step**: P018
  - **Run**: `make check`; `make test-properties`; `make docs`; `uv run lint-imports`;
    `uv run pre-commit run --files <W001 to W030>`; the server's tests three times
  - **Validates**: I007; S009

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-22-match-session-actor`, and the owner commits one commit per ticket after review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-22 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-22 spec and plan (BG-22)`
- [ ] **X002-SEATS-PORTS-AND-ADAPTERS**: the dependency, the contract, the seats, the ports
  and the adapters (squashed into a single BG-22 commit after review)
  - **After step**: P006
  - **Includes files**: W003 to W016, W030
  - **Message template**: `feat(server): add the seats, the decision port and bot command ids (BG-22)`
- [ ] **X003-SESSIONS**: the session actor, the registry and the API (squashed into a
  single BG-22 commit after review)
  - **After step**: P013
  - **Includes files**: W017 to W022
  - **Message template**: `feat(server): add the MatchSession actor and its registry (BG-22)`
- [ ] **X004-WIRING-TESTS-AND-DOCS**: the composition root, the integration tests, the
  properties and the documents (squashed into a single BG-22 commit after review)
  - **After step**: P017
  - **Includes files**: W023 to W029
  - **Message template**: `feat(server): wire the Random agent and the match sessions (BG-22)`

Suggested message for the single commit:
`feat(server): add the MatchSession actor and seat orchestration (BG-22)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F019 (K001 to K003)
- Non-functional validation: N001 to N008 (K004, review)
- Edge cases: E001 to E022 (the U-tests listed in each step)
- Manual testing: none (no delivery layer yet)
- Acceptance criteria: S001 to S009

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-22 changes on the branch
  and run `uv sync`; after the squash commit, revert that single commit and run `uv sync`
  to drop the server's AI dependency from the environment

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **The constructors (C004, C005).** ruff's `PLR0913` refused a session constructor of
  ten keyword parameters. `SessionPorts`, a frozen parameter object, now carries what
  every session of a registry shares (the use case, the unit-of-work factory, the
  notifier, the id source), and a session starts from BG-21's `LoadedMatch`. The
  spec's C004, C005 and Q013 say so.
- **`on_retire` is required**, not optional: every session belongs to a registry, and an
  optional callback left a branch nothing could reach.
- **The resync (L006)** runs only when a stale turn's current turn is ahead of the
  session's, the only way another writer can move it, so it adopts what it reads
  without comparing again.

## Lessons Learned

- With the in-memory store nothing in a command ever suspends, so concurrent calls
  would not overlap even without a session. `OverlapMeter` yields inside every unit of
  work and counts how many are open; a second test shows it does see the overlap when
  the same submitters go straight to the use case, which makes "never more than one"
  meaningful.
- A Hypothesis property can drive asyncio deterministically: interleavings come only
  from drawn `asyncio.sleep(0)` yields and the store's own, and the clock, the ids and
  the dice are fakes, so every example replays.
- Spawned workers import the main module again: a script that builds a pool needs the
  `if __name__ == "__main__"` guard (pytest's entry point has one).
- `make docs` runs `uv run --group docs`, which syncs the shared environment: run at the
  same time as the tests, it made one line of the server's `__init__.py` look
  uncovered. The validation commands run one after the other.
- Whether the pool logs its new executor after a missed deadline depends on whether the
  decision had started, so the deadline test counts only the agent's warning.

## Key Decisions and Deviations From Plan

- **The registry's build path arrived with P008**, since every session test builds its
  session through it; its own tests followed in P012, as planned.
- **`SessionPorts`** and **`LoadedMatch`** in the constructors (see above).
- **`server_sessions.py`** also holds `ScriptedPerson` and `play_client_seat`, which the
  integration tests and the composition-root test share.
- **W029**: the server package's docstring and README now say that the application knows
  the AI package's agent contract, and that the server depends on `backgammon-ai`.
- **`eventually`** takes no timeout parameter (ruff's `ASYNC109`) and carries one
  justified `noqa: ASYNC110`: nothing signals the session states it polls.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on `ft/BG-22-match-session-actor`, one
after the other, on a machine shared with other agents (load average 8 to 18).

| Command | Result |
|---|---|
| `make check` | Pass: ruff, formatting, 11 import contracts kept, deptry (engine, AI, protocol, server), mypy strict (engine 59 files, AI 21, protocol 31, server 56, the shared conftest), 2,643 backend tests at 100.00% coverage (the engine 100% branch), 1,131 frontend tests in 41 files, 170 context files |
| `make test-properties` | Pass: 2,643 tests at 2,000 examples per property, 183 s |
| `make docs` | Pass with warnings as errors: the API reference of the new modules and the architecture page's new subsection build |
| `uv run lint-imports` | 11 kept, 0 broken; a probe showed the new contract breaks on an application import of the package root (`import backgammon_ai`), then was reverted |
| `uv run pre-commit run --files <W001 to W030>` | Every hook passes |
| `uv run pytest backend/server -q`, three times in a row | 457 passed each time, in 3.80 s, 3.59 s and 3.56 s (4 to 5 s of wall time with `uv run`) |
| `HYPOTHESIS_PROFILE=ci uv run pytest backend/server/tests/test_session_properties.py -q` | 2 passed in 7.2 s (100 examples each) |

- **The server package**: 457 tests, 113 of them new (45 for the seats, 26 for the
  session, 12 for the registry, 4 integration matches, 2 properties, 4 for the bus, and
  additions to the package, composition-root, error and source tests); every module of
  the package at 100% line and branch coverage.
- **The match against Random through the pool (I001, seed 2026)**: two games won 3-0 by
  Alice, 218 events; Alice sent 106 commands, all in answer to decisions pushed to her;
  the bot was asked 99 times, 70 of them through the pool; one double taken and one
  resignation rejected. With seed 11, the match through the pool and the match with the
  same policy in-process record the same log. The whole integration module (four tests,
  one worker spawned) takes about 1.1 s.
- **The deadline test (I002)**: the slow policy misses its quarter-second deadline, the
  fallback's play is applied, one warning is logged, and Alice is asked to roll.
- **The properties at the `dev` profile** (25 examples each, about 2.2 s together):
  interleavings apply commands in 81% of the examples, meet a stale turn in 78%, refuse a
  stranger in 56%, a wrong phase in 48% and a wrong side in 33%; the sources property
  takes a step from the person in 92% of the examples, and from the noise, a restart, the
  bot and a stranger in 81 to 85%.
