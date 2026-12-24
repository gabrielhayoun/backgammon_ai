# Spec: MatchSession actor and seat orchestration

**File:** `.knowledge/artifacts/tickets/BG-22/spec.md`
**Task ID:** BG-22
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-22-match-session-actor`, uncommitted; Q004,
Q005, Q008 and Q011 are worth the owner's confirmation)

---

## Overview

- **Summary.** Give every active match one single writer, the `MatchSession` actor of
  ADR-005, and the seat orchestration around it, in the server's `application/` layer:
  - a session takes the match's commands one at a time from an `asyncio.Queue`, whatever
    their source (a browser, a bot's decision, the session itself), runs each through
    BG-21's `HandleTurnCommand`, and hands each submitter its own outcome or error;
  - after each committed command it works out which seat must act, tells a client seat
    through a new application port, and asks an agent seat's `Agent` (ADR-012) without
    blocking the event loop, feeding the decision back through the same queue as the
    bot's principal;
  - a registry, `MatchSessions`, creates sessions lazily and rebuilds them from the
    match's snapshot and log on the first `hello` or command, so a fresh registry over
    the same store resumes a match; sessions retire when idle and stop at shutdown
    without leaving a task behind;
  - the composition root creates one `PolicyPool`, wires the Random bot's user to a
    `PolicyAgent(RandomPolicy)` with a deadline and a fallback, and exposes
    `shutdown_application` for BG-23's lifespan.
- **Problem.** BG-21's use cases make one command safe, but nothing orders the commands
  of one match: two browser tabs, a retry and a bot can reach `HandleTurnCommand` at the
  same moment, and the store then settles the race with conflicts and retries. Nobody
  yet tells a seat that it must act, nobody asks the Random bot for its decisions, and
  nothing starts the next game of a match against a bot. BG-24's WebSocket channel needs
  one entry point that serialises every command of a match and pushes the decisions that
  follow (FR-301, FR-303, FR-110).
- **Goals.**
  - One writer per match, no shared mutable state between matches (PZ203), no blocking
    of the event loop: CPU work stays in BG-20's process pool (PZ113).
  - Every seat kind of the slice: a person, one person holding both seats (hot-seat),
    and an in-process agent.
  - Behaviour proven by tests written first: queue ordering, every seat kind, notices to
    the acting seat only, lazy creation and rebuild after a restart, a complete match
    against the Random agent through a real process pool, and two properties (Y414).

## Success Criteria

- **S001-ONE-WRITER**: each active match has exactly one `MatchSession`, which takes
  commands one at a time from an `asyncio.Queue`; concurrent submitters are serialised,
  each awaits its own outcome, and the store never sees two of the match's units of work
  at once (AC 1).
- **S002-ACTING-SEAT**: after each committed command the session finds the seat that
  must act and tells that seat only, through an application port; BG-24's delivery
  layer turns the notice into `decision_required`, with the graph for a play, without
  the application importing the protocol (AC 2).
- **S003-SEAT-KINDS**: a person's seat, one principal holding both seats (hot-seat), and
  an agent seat that calls `Agent.decide` and feeds the decision back through the same
  queue as the bot's principal (AC 3).
- **S004-LAZY-REBUILD**: sessions are created lazily and rebuilt from the snapshot and
  the log on the first `hello` or command; a fresh registry over the same store resumes
  a match, including a bot's interrupted decision (AC 4).
- **S005-HEADLESS-MATCH**: a headless test plays a complete match between a scripted
  person's seat and the Random agent, with seeded dice, through a real process pool
  (AC 5).
- **S006-SWEEPER-DEFERRED**: the startup sweeper that resumes bot games is left to M3
  (AC 6).
- **S007-LIFECYCLE**: stopping or idling out a session leaves no pending task; a stale
  bot decision is harmless; an agent that misses its deadline gets its fallback.
- **S008-COMPOSITION-ROOT**: `main.py` creates one pool, wires the Random bot's agent,
  the decision bus and the registry, and offers `shutdown_application`.
- **S009-GREEN-AND-DOCUMENTED**: reST docstrings on every public name; the architecture
  page's server section describes the sessions and the seats; `make check`,
  `make test-properties`, `make docs`, `uv run lint-imports` and `pre-commit` on every
  changed file pass; backend coverage at least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-SINGLE-WRITER**: a `MatchSession` owns one match's queue. `submit(principal,
  command)` puts the command on the queue and awaits its answer; the session's own task
  takes the commands one at a time, in the order they were queued, and runs each
  through `HandleTurnCommand.execute` (Q002, Q003).
- **F002-ANSWERS**: each submitter gets its own command's `TurnOutcome`, or the error the
  use case raised, unchanged (`StaleTurnError`, the engine's refusals, the permission and
  not-found errors). A refusal never stops the session (Q003).
- **F003-ACTING-SEATS**: `acting_seats(state, seats)` returns the seats that must act now,
  each with the side it acts for: in a game, the side the phase waits for (the side on
  turn rolls and plays; its opponent answers a double or a resignation); between games,
  the first agent seat when the match has one, otherwise every client seat's holder
  once, for its own side, or White for the holder of both; nobody once the match is over
  (Q004, Q005).
- **F004-PENDING-DECISIONS**: after each command that moved the match, the session keeps
  the decisions its client seats owe as `PendingDecision` values (the match, the holder's
  user id, the side, the turn id, the state) and hands each to the `DecisionNotifier`
  port. No notice goes to a seat that need not act, and none to an agent seat (Q006).
- **F005-AGENT-SEATS**: when an agent seat must decide in a game, the session asks its
  `Agent` with `pending_decision(state)` in a task of its own, checks the answer with
  `check_decision`, maps it to the turn action it stands for, and queues it as a command
  of the bot's principal, with a new command id and the turn id of the decision (Q007,
  Q008, Q009).
- **F006-NEXT-GAME**: between games, in a match with an agent seat, the session starts
  the next game itself: it queues `StartNextGame` as that seat's principal. In a match
  without one (hot-seat, later two people), the client seats are asked to be ready, and
  the first `ready` starts the game (Q005).
- **F007-STALE-OWN-COMMANDS**: a command of the session's own that is stale by the time
  it runs (an agent's decision overtaken by another writer) is refused by the use case
  with `StaleTurnError`, logged, and changes nothing. Any other refusal or failure of an
  own command is logged as an error (Q008).
- **F008-RESYNC**: when a command's outcome reports a newer version than the session's,
  the session adopts it; when a `StaleTurnError` reports a current turn ahead of the
  session's, the session reloads the match from the store. Either way it then tells the
  acting seat, so another writer (a second instance, an admin tool) cannot leave it, or
  its clients, behind (Q010).
- **F009-REGISTRY**: `MatchSessions` maps match ids to live sessions. `submit(principal,
  command)` and `pending_decisions(principal, match_id)` use the match's session,
  building it first if there is none: the match is loaded (`load_match`: the snapshot and
  the newer events) with its seats, the session starts, and it drives any agent seat that
  must act; client seats are not notified at build, since the caller pulls their
  decisions (Q002, Q006, Q011).
- **F010-SEAT-RESOLUTION**: at build, a seat whose holder has an agent in the registry's
  agent map and is a bot is an `AgentSeat` with the principal of that user; every other
  seat is a `ClientSeat`. A missing bot user raises `UserNotFoundError` (Q007).
- **F011-PENDING-FOR-A-PRINCIPAL**: `pending_decisions(principal, match_id)` returns the
  decisions that principal owes now, building the session if needed; a principal that
  holds no seat gets none (Q018).
- **F012-IDLE-RETIREMENT**: a session whose queue stays empty for its idle timeout, while
  no agent of it is deciding, retires: it stops taking commands and the registry forgets
  it; the next `hello` or command rebuilds it (Q011, Q017).
- **F013-STOP**: `MatchSession.stop()` cancels the session's task and every agent task,
  awaits them, and answers every waiting submitter, including the one whose command was
  running, with `MatchSessionClosedError`. `MatchSessions.close()` stops every session; a
  closed registry, or a stopped session, refuses new work with `MatchSessionClosedError`
  (Q011, Q012).
- **F014-ABANDONED-SUBMISSIONS**: a submitter cancelled before its command's turn has its
  command skipped; one cancelled while its command runs lets the command finish and its
  outcome is dropped (Q003).
- **F015-COMMAND-IDS**: `IdSource` gains `new_cmd_id()`, the id of a command the server
  sends itself. `RandomIdSource` returns a UUIDv7, like the clients' ids (Q009).
- **F016-NOTICE-DELIVERY**: `LocalDecisionBus` implements `DecisionNotifier` in M2: it
  hands every pending decision to its listeners, in the order they were added; BG-24
  adds the listener that routes them to sockets (Q006).
- **F017-COMPOSITION-ROOT**: `build_application()` creates one `PolicyPool`, the Random
  bot's `PolicyAgent(RandomPolicy, fallback=RandomPolicy, deadline=5 s)`, the
  `LocalDecisionBus` and `MatchSessions`, sharing `HandleTurnCommand` and the id source
  with the rest; `Application` gains `decisions`, `match_sessions` and `pool`;
  `shutdown_application(application)` closes the sessions, then the pool (Q013).
- **F018-IMPORT-CONTRACT**: a new import-linter contract: the server's application
  imports none of `backgammon_ai.policies`, `.policy`, `.policy_agent`, `.pool` and
  `.resignation`, directly or through the package's root, so it reaches the AI package
  through `backgammon_ai.agent` and `backgammon_ai.decisions` only (Q014).
- **F019-DOCS**: reST docstrings on every public module, class and function; the
  architecture page's server section gains the sessions and the seats; the server's
  README mentions them.

**Non-Functional Requirements**

- **N001-EVENT-LOOP**: nothing a session does blocks the loop: agents run their policies
  in the process pool (ADR-012); the session's own work is the use case's, plus building
  a decision request.
- **N002-ISOLATION**: sessions share no mutable state (PZ203): each owns its queue, its
  view of the match and its tasks; the registry owns only the map of live sessions.
  Matches progress independently: a slow command in one match does not hold another.
- **N003-LAYERING**: ADR-002 and ADR-012 hold: `application/` imports the agent contract
  and the decision vocabulary, never the pool, a policy, a framework or the protocol;
  `lint-imports` (F018) and `deptry` stay green.
- **N004-TYPES**: mypy `--strict`; no `Any`; seats and decisions are frozen, slotted
  values; the session and the registry are plain classes with `__slots__` (PZ115).
- **N005-NO-LEAKS**: after `stop()`, `close()` or an idle retirement no task of the
  session is left; the tests check `asyncio.all_tasks()` (`filterwarnings = ["error"]`
  stays on).
- **N006-DETERMINISM**: with seeded dice and seeded policies, a match played through the
  sessions records the same log every time, through the pool or in-process.
- **N007-TEST-TIME**: the session tests stay fast and timing-free: in-process agents
  everywhere but the integration tests, which share one one-worker pool and use generous
  success deadlines; outcomes never depend on timing (Q015).
- **N008-COVERAGE**: the backend stays at least 90% and the engine at 100% branch
  coverage; the server package aims at 100%.

**Dependencies**

- **D001-BG-21**: `HandleTurnCommand` (every command, bots' included, acting for a bot
  with `Principal.of(bot_user)`), `TurnCommand`, `TurnOutcome` (state, version, turn id,
  duplicate), `load_match`, `Seats`, the unit of work, the `IdSource` port, the errors,
  and the test harness and fakes.
- **D002-BG-20**: `backgammon_ai.agent.Agent`; `backgammon_ai.decisions`
  (`pending_decision`, `check_decision`, `Decision`, `Action`); in `main.py` only,
  `PolicyPool`, `PolicyAgent` and `RandomPolicy`; in the tests, `policy_decision` and the
  AI's test policies (`ai_test_policies.SlowPolicy`, `ScriptedPolicy`).
- **D003-NO-NEW-PACKAGES**: no third-party package. The server gains a runtime
  dependency on the workspace's `backgammon-ai`.
- **D004-SHARED-FILES**: edited in parallel by BG-23 and others, so every edit is small
  and additive: the root `pyproject.toml` (the new contract after the existing ones;
  `mypy_path` gains the AI's tests folder), `backend/server/pyproject.toml`, `uv.lock`,
  `main.py`, `tests/test_package.py`, `tests/server_fakes.py` (`CountingIds`) and the
  architecture page's server section.
- **D005-DOWNSTREAM**: BG-24 submits every command through `MatchSessions.submit`,
  re-sends `pending_decisions` after `hello`, listens on `LocalDecisionBus` and builds
  `decision_message(decision.state, decision.side, turn_id=decision.turn_id)`; BG-23
  calls `shutdown_application` in its lifespan; M3's sweeper builds the sessions of bot
  matches at startup.

**Edge Cases**

- **E001-SAME-DECISION-TWICE**: several submitters answer the same decision at once (two
  tabs, a retry with a new id): the first queued is applied, the others are refused with
  `StaleTurnError`.
- **E002-SUBMITTER-GONE**: a submitter cancelled while its command waits in the queue:
  the command is skipped; cancelled while it runs: the command finishes, its outcome is
  dropped, and a retry with the same command id gets the duplicate.
- **E003-REFUSED-COMMAND**: the engine or the use case refuses a command: its submitter
  gets the error, and the session's view and pending decisions do not change.
- **E004-DUPLICATE**: a repeated command id is answered as a duplicate and tells nobody
  anything new.
- **E005-STALE-BOT-DECISION**: an agent's decision is overtaken (another writer acted
  meanwhile): refused as stale, logged at info level, nothing changes; the session
  resyncs and asks for the decision of the new turn if it is the agent's.
- **E006-AGENT-FAILS**: an agent raises, or answers what its request does not allow:
  logged as an error, nothing is applied, and the bot's seat waits; a rebuilt session
  asks it again.
- **E007-EXTERNAL-WRITER**: another writer moved the match; a person's command with the
  turn id the session had issued is stale; the session reloads the match and tells the
  seat that must act now.
- **E008-NOTIFIER-FAILS**: the notifier raises: logged; the session carries on, and the
  decision can still be pulled with `pending_decisions`.
- **E009-OWN-COMMAND-FAILS**: a command of the session's own fails for another reason (a
  dice source that breaks while the session starts a game): logged; the session carries
  on.
- **E010-NOT-IDLE-WHILE-THINKING**: a session whose agent is still deciding, or whose
  queue holds commands, does not retire, however long it waits.
- **E011-STOP-WITH-WORK**: stopping a session while a command runs, others wait and an
  agent thinks: every submitter gets `MatchSessionClosedError`, the agent is cancelled,
  and no task is left.
- **E012-AFTER-CLOSE**: `submit` to a stopped session, and `submit` or
  `pending_decisions` on a closed registry, raise `MatchSessionClosedError`; closing again
  does nothing.
- **E013-UNKNOWN-MATCH**: a command or `hello` for a match that does not exist raises
  `MatchNotFoundError`, and no session is registered.
- **E014-CONCURRENT-FIRST-USE**: several first calls for one match build one session.
- **E015-CLOSE-DURING-BUILD**: a build that ends after the registry closed starts nothing
  and raises `MatchSessionClosedError`.
- **E016-MATCH-OVER**: once the match is over nobody must act; nothing is pending, and the
  session retires when idle.
- **E017-HOT-SEAT-BETWEEN-GAMES**: the holder of both seats gets one decision between
  games, naming White.
- **E018-AGENT-FOR-A-PERSON**: an agent mapped to a person's user id never decides for
  that person: the seat stays a client seat.
- **E019-MISSING-BOT-USER**: a match seats a user with an agent but the user is missing:
  the build raises `UserNotFoundError`.
- **E020-WRONG-MATCH**: a command for another match handed to a session raises
  `ValueError`; starting a session twice raises `RuntimeError` (programming errors).
- **E021-RESTART-MID-DECISION**: the registry closes while an agent decides; a fresh
  registry over the same store asks the agent again, and the match goes on.
- **E022-STRANGER**: a principal without a seat is refused through the session
  (`NotAParticipantError`) and has no pending decision.

**Out of Scope**

- The startup sweeper that resumes bot games (M3, when matches persist).
- The protocol's `decision_required` message and its graph, presence, sockets, send
  queues and error codes (BG-24); the FastAPI lifespan (BG-23).
- Decision deadlines and clocks for people (M6); spectators (M4); matches between two
  people (M4: the sessions already handle two client seats, but `StartMatch` does not
  create them yet).
- The Heuristic fallback (BG-32): the Random bot falls back to another `RandomPolicy`
  until then. Warming the pool at startup, and the pool's size and the deadline as
  settings (BG-29 or later).
- More than one server instance (ADR-005).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the import contract and the dependency;
  the seat values and `acting_seats` (pure); the ports (`DecisionNotifier`,
  `new_cmd_id`) and their adapters; the session actor (queue, answers, notices, agents,
  resync, retirement, stop); the registry (lazy build, rebuild, close); the composition
  root; the integration tests with a real pool; the properties; the documents.
- **Actor.** One `asyncio.Queue` and one task per session. `submit` creates a future,
  queues it with the command, and awaits it; the task takes one submission, runs the use
  case, updates its view of the match and starts the agent seats' work, settles the
  future, then tells the client seats. Everything before the notices runs without
  awaiting, so a submitter that resumes always sees the new view.
- **Agents.** An agent seat's decision runs in its own task (`agent.decide`, which for a
  `PolicyAgent` waits on the process pool). The task ends by queueing the decision as a
  command of the bot's principal; it holds no lock and never touches the session's view.
- **Notices.** The application owns a `DecisionNotifier` port and a `PendingDecision`
  value carrying the state; the delivery layer (BG-24) builds the protocol's
  `decision_required`, graph included, from it. The application never imports the
  protocol.
- **Technology.** Python 3.13's `asyncio` (`Queue`, tasks, futures, `timeout`), the
  engine, and BG-20's agent contract. Tests run through BG-21's `run_async`, with
  in-memory fakes (Z303) and, for the integration tests, BG-20's real `PolicyPool`.
- **Integration points.**
  - `backend/server/src/backgammon_server/application/`: new `seats.py`,
    `match_session.py`, `match_sessions.py`; `ports.py`, `errors.py`, `__init__.py`
    extended.
  - `backend/server/src/backgammon_server/infrastructure/`: new `decisions.py`; `ids.py`
    extended.
  - `backend/server/src/backgammon_server/main.py`; `backend/server/pyproject.toml`;
    root `pyproject.toml`; `uv.lock`.
  - `.knowledge/artifacts/architecture/architecture.md` (server section); the server's
    README.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (sessions live in `application/`; ports
  owned by the application; the composition root wires the pool and the agents)
- `ADR-004 - Event-sourced match decider` (one command, one unit of work; publish after
  commit)
- `ADR-005 - Real-time protocol` (one single-writer actor per match, fed by a queue from
  every source; `decision_required` to the acting seat only; lazy rebuild on `hello` or
  command; turn ids)
- `ADR-012 - Policy/Agent split and the process pool` (sessions call `Agent.decide` and
  nothing else; one pool per process, closed at shutdown)
- No new ADR: the decisions below are local to the server's application layer and its
  composition root, within ADR-005 and ADR-012, and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y222-COMMAND-PATTERN: every action reaches the session as a `TurnCommand` value,
    queued and executed one at a time; bot decisions become commands too.
  - Y221-OBSERVER-PATTERN: pending decisions fan out to listeners through the
    `DecisionNotifier` port and `LocalDecisionBus`.
  - Y100-SINGLE-RESPONSIBILITY: who acts (`seats.py`), one match's writer
    (`match_session.py`), the live sessions (`match_sessions.py`), delivery
    (`infrastructure/decisions.py`).
  - Y103-DEPENDENCY-INJECTION, Y104-DEPENDENCY-INVERSION: the use case, the notifier, the
    id source and the agents reach the registry through its constructor.
  - Y220-STRATEGY-PATTERN: a seat decides through a client or through an agent.
  - Y414-PROPERTY-TESTING: interleavings of submitters, and sequences of commands from
    several sources, checked against the store.
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS, Y412-TEST-HELPERS, Y413-DOCTEST,
    Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z100-TIGHT-COUPLING: the session knows the `Agent` protocol, never a policy or the
    pool.
  - Z200-LEAKY-ABSTRACTION: no protocol model crosses into `application/`; notices carry
    engine values.
  - Z303-OVER-MOCKING: the real use case and in-memory store; hand-written agents,
    notifiers and unit-of-work wrappers; a real pool where it matters.
  - Z113-SPECULATIVE-GENERALITY: no deadline in notices, no sweeper, no presence.
- **Python:** PY102-USE-PROTOCOLS (the notifier port, the listeners), PY105-NEWTYPE,
  PY111-TYPE-NARROWING, PY129-PREFER-PUBLIC-ATTRIBUTES and PY409-CONTRACT-BASED-PRIVACY
  (the session's observable view), PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS,
  PY400 to PY405, PY500-SPECIFIC-EXCEPTIONS (the actor's one deliberate catch-all is its
  error boundary), PY501-EXCEPTION-HIERARCHY.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC (the session is async
  throughout; CPU work stays in the pool), PZ203-SHARED-MUTABLE-REFS (one owner per
  match's state), PZ115-DATACLASS-WITH-BEHAVIOR, PZ201-GLOBAL-STATE,
  PZ206-MUTABLE-RETURN-INTERNAL (pending decisions are tuples).

## Detailed Component Design

- **C001-SEATS**: `application/seats.py`: the seat kinds, the acting seats and the
  mapping from an agent's decision to a turn action (M001 to M005).
  - **A001-ACTING-SEATS**: `acting_seats(state: MatchState, seats: MatchSeats) ->
    tuple[ActingSeat, ...]` (L001).
  - **A002-AGENT-ACTION**: `agent_action(decision: Decision) -> TurnAction`: `ROLL` →
    `RollDice()`, `DOUBLE` → `Double()`, `PLAY` → `ChoosePlay(play_id)`, `TAKE`/`DROP` →
    `AnswerDouble(take=…)`, `ACCEPT`/`REJECT` → `AnswerResignation(accept=…)`.
  - **A003-MATCH-SEATS-OF**: `MatchSeats.of(side: Side) -> Seat`.
  - **Follows:** PY302 (pure functions), Y220. **Avoids:** Z203 (one rule for who acts).

- **C002-PORTS**: `application/ports.py` gains:
  - **A004-DECISION-NOTIFIER**: `class DecisionNotifier(Protocol)`: `async def
    notify(self, decision: PendingDecision) -> None`. It is called by the match's session
    after the command that led to the decision; it must return quickly and must never
    await a command of the same match, which would wait for itself.
  - **A005-NEW-CMD-ID**: `IdSource.new_cmd_id(self) -> CmdId`.

- **C003-ERRORS**: `application/errors.py` gains `MatchSessionClosedError(ApplicationError)`
  (M006).

- **C004-MATCH-SESSION**: `application/match_session.py`, `class MatchSession`, and
  `SessionPorts`, a frozen parameter object of what every session uses:
  `handle_turn_command: HandleTurnCommand`, `unit_of_work: UnitOfWorkFactory`,
  `notifier: DecisionNotifier`, `ids: IdSource`.
  - Constructor (keyword-only): `loaded: LoadedMatch` (BG-21's row, state and version),
    `seats: MatchSeats`, `ports: SessionPorts`, `idle_timeout: float`, `on_retire:
    Callable[[MatchSession], None]`.
  - Public, read-only by contract (PY409): `match_id`, `seats`, `state`, `version`,
    `pending: tuple[PendingDecision, ...]`, `closed: bool`; `turn_id` (property).
  - **A006-START**: `def start(self) -> None`: starts the task; computes the pending
    decisions and drives the agent seats, without notifying (L002); `RuntimeError` if
    started before.
  - **A007-SUBMIT**: `async def submit(self, principal: Principal, command: TurnCommand)
    -> TurnOutcome`: `ValueError` for another match's command (E020),
    `MatchSessionClosedError` once stopped or retired, otherwise the command's outcome or
    error (L003, L004).
  - **A008-STOP**: `async def stop(self) -> None` (L007); idempotent; a stopped session
    is never started again.
  - Internals: `_Submission` (principal, command, reply future or `None` for the
    session's own commands); `_run` (L002), `_process` (L003), `_adopt` and `_announce`
    (L004), `_drive` and `_ask` (L005), `_resync` (L006).
  - Error handling: refusals go to their submitter; the session's own refusals are
    logged; every other failure after a command is logged by the task's error boundary,
    which carries on (Q012).
  - **Follows:** Y222, PZ113, PZ203 (single owner), PY129. **Avoids:** PZ115, Z102.

- **C005-MATCH-SESSIONS**: `application/match_sessions.py`, `class MatchSessions`, and
  `DEFAULT_IDLE_TIMEOUT: Final = 600.0` (seconds); public `closed: bool`.
  - Constructor (keyword-only): `ports: SessionPorts`, `agents: Mapping[UserId, Agent]`,
    `idle_timeout: float = DEFAULT_IDLE_TIMEOUT` (`ValueError` unless positive).
  - **A009-SUBMIT**: `async def submit(self, principal: Principal, command: TurnCommand)
    -> TurnOutcome`: the match's session's `submit`, after building it if needed.
  - **A010-PENDING-DECISIONS**: `async def pending_decisions(self, principal: Principal,
    match_id: MatchId) -> tuple[PendingDecision, ...]`: what BG-24 re-sends after
    `hello` (F011).
  - **A011-SESSION**: `async def session(self, match_id: MatchId) -> MatchSession`: the
    live session, built if needed (L008, L009); callers should not keep it across
    awaits, since it may retire.
  - **A012-ACTIVE**: `active: frozenset[MatchId]` (property): the matches with a live
    session.
  - **A013-CLOSE**: `async def close(self) -> None`: stops every session; idempotent.
  - **Follows:** Y103, Y100. **Avoids:** PZ201 (no module-level registry), PZ203.

- **C006-DECISION-BUS**: `infrastructure/decisions.py`: `DecisionListener` (a `Protocol`
  with `async def on_decision(self, decision: PendingDecision) -> None`) and
  `LocalDecisionBus` (`add_listener`, `remove_listener`, `notify`), which awaits each
  listener in the order they were added. **Follows:** Y221, mirroring BG-21's
  `LocalEventBus`.

- **C007-COMMAND-IDS**: `infrastructure/ids.py`: `RandomIdSource.new_cmd_id()` returns a
  UUIDv7 string (L010).

- **C008-COMPOSITION-ROOT**: `main.py`: `BOT_DEADLINE: Final = 5.0`;
  **A014-BUILT-IN-AGENTS** `built_in_agents(pool: PolicyPool) -> Mapping[UserId,
  Agent]`; `Application` gains `decisions: LocalDecisionBus`, `match_sessions:
  MatchSessions` and `pool: PolicyPool`; **A015-SHUTDOWN** `async def
  shutdown_application(application: Application) -> None`. `build_application`'s
  signature does not change.

- **C009-APPLICATION-API**: `application/__init__.py` re-exports the new public names in
  its sorted `__all__` (PY201).

- **C010-TEST-SUPPORT**: `backend/server/tests/server_sessions.py` (new helper module):
  `eventually` (polls a condition with a generous timeout), `RecordingNotifier`,
  `FailingNotifier`, the agents `InstantAgent` (a policy in-process), `GatedAgent` (holds
  each request until the test answers it), `FailingAgent` and `WrongAgent`,
  `OverlapMeter` (a unit-of-work wrapper that yields inside each unit of work, counts how
  many are open at once, and can hold commits at a gate), and `SessionRig` (BG-21's
  `Harness` plus a registry over the same store); `server_fakes.CountingIds` gains
  `new_cmd_id` (`command-1`, ...).

**Algorithms**

- **L001-ACTING-SEATS**:
  - `TURN_START`, `AWAITING_PLAY`: the side on turn; `CUBE_OFFERED`, `RESIGN_OFFERED`:
    its opponent; one acting seat, that side's.
  - `GAME_OVER`: if a seat is an agent seat, the first one (White, then Black) alone;
    otherwise each client holder once, in side order, for its own side: the holder of
    both seats appears once, for White.
  - `MATCH_OVER`: none.
- **L002-SESSION-TASK**:
  - `start`: create the task, then adopt the loaded state (L004) without notifying.
  - The task loops: wait for a submission for at most `idle_timeout` seconds
    (`asyncio.timeout`); on timeout, if the queue is empty and no agent task runs,
    retire (mark closed, call `on_retire`, return), else wait again; otherwise process
    the submission (L003). An exception escaping a submission's processing is logged and
    the loop goes on; a cancellation answers the running submission with
    `MatchSessionClosedError` and ends the task.
- **L003-PROCESS**:
  1. a submission whose reply is already done (its submitter gave up) is skipped;
  2. run `HandleTurnCommand.execute(principal, command)`;
  3. on an exception: answer it (the submitter's future, or the log for the session's own
     command: info for `StaleTurnError`, error otherwise); for a `StaleTurnError` whose
     current turn is ahead of the session's version, resync (L006); stop;
  4. on an outcome: if its version is newer than the session's, adopt it (L004); answer
     the submitter (if its future is not done); then, if it was adopted, notify each
     pending decision, in order.
- **L004-ADOPT** `(state, version)`, without awaiting: cancel every running agent task
  (they answer turns that have passed); take the state and version; compute the acting
  seats; set `pending` to the client seats' decisions; drive the agent seats (L005).
- **L005-DRIVE-AGENT-SEAT**: `request = pending_decision(state)`; if `None` (between
  games), queue `StartNextGame` as the seat's principal with a new command id and the
  current turn id; otherwise start a task that awaits `agent.decide(request)`, checks it
  with `check_decision`, maps it with `agent_action` and queues it as a command of the
  seat's principal, with a new command id and the turn id of the request; an exception
  from the agent or the check is logged and nothing is queued; a cancellation ends the
  task quietly.
- **L006-RESYNC**: open a unit of work, `load_match`, adopt what it reads (L004), and
  notify each pending decision. Only a stale turn ahead of the session triggers it, so
  what it reads is always newer.
- **L007-STOP**: mark closed; cancel the session's task and the agent tasks; await them
  all; then answer every submission still queued with `MatchSessionClosedError` (the
  session's own are dropped). A second call finds nothing to do.
- **L008-GET-OR-BUILD**: if the registry is closed, raise `MatchSessionClosedError`; a
  live session is returned at once; otherwise, under the registry's build lock: check
  again (closed, or built meanwhile), build (L009), check that the registry is still
  open, register, start, return.
- **L009-BUILD**: in one unit of work, `load_match` (the snapshot and the newer events;
  `MatchNotFoundError`) and the seats: a holder with an agent in the map is loaded
  (`UserNotFoundError` if missing) and, if it is a bot, becomes an `AgentSeat` with
  `Principal.of(user)`; every other holder is a `ClientSeat`.
- **L010-UUID7**: 48 bits of Unix time in milliseconds, the version nibble 7, 12 random
  bits, the variant bits `10`, 62 random bits (`secrets`), as a canonical lowercase
  string (RFC 9562).

## Data Model

- **M001-CLIENT-SEAT**: `ClientSeat(user_id: UserId)`: a seat whose holder decides from
  outside the server (a person; from M3 an external bot); it receives
  `PendingDecision`s.
- **M002-AGENT-SEAT**: `AgentSeat(principal: Principal, agent: Agent)`: a bot's seat whose
  decisions the session asks of `agent` and sends as `principal`; `user_id` (property)
  is the principal's.
- **M003-SEAT-AND-MATCH-SEATS**: `type Seat = ClientSeat | AgentSeat`;
  `MatchSeats(white: Seat, black: Seat)`; hot-seat is the same `ClientSeat` holder on both
  sides.
- **M004-ACTING-SEAT**: `ActingSeat(side: Side, seat: Seat)`: a seat that must act now,
  and the side it acts for.
- **M005-PENDING-DECISION**: `PendingDecision(match_id: MatchId, user_id: UserId, side:
  Side, turn_id: TurnId, state: MatchState)`: what a client seat must decide; BG-24
  builds `decision_message(state, side, turn_id=turn_id)` from it.
- **M006-SESSION-CLOSED-ERROR**: `MatchSessionClosedError(ApplicationError)`: the match's
  session has stopped (the server is shutting down) or the registry is closed; the
  command may or may not have been applied, so a client sends it again with the same
  command id after reconnecting.
- **Immutability.** M001 to M005 are frozen, slotted, keyword-only dataclasses; `pending`
  is a tuple. **Follows:** PY301, PY319. **Avoids:** PZ206.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ACTING-SEATS**: for every phase, with a client seat, an agent seat on either
  side, two client holders and hot-seat: the acting seats of L001, including White for
  hot-seat between games and the first agent between games (F003, E016, E017).
- **U002-AGENT-ACTION**: each of the seven actions maps to its turn action (F005).
- **U003-SEAT-VALUES**: the new values are frozen and slotted; `MatchSeats.of`;
  `AgentSeat.user_id` (M001 to M005).
- **U004-QUEUE-ORDER**: commands submitted back to back, each carrying the turn id its
  predecessors will lead to, are all applied, in the order submitted (F001).
- **U005-CONCURRENT-SUBMITTERS**: through the session, units of work never overlap (the
  meter sees at most one open), and of several answers to one decision the first is
  applied and the others are stale; straight to the use case, the same submitters do
  overlap, which shows the meter can see it (F001, F002, E001).
- **U006-ANSWERS-AND-REFUSALS**: each submitter gets its own outcome or error; a refusal
  leaves the session's view and pending decisions unchanged; a duplicate tells nobody
  anything (F002, E003, E004).
- **U007-ABANDONED-SUBMISSIONS**: a submitter cancelled while queued: not applied; while
  running: applied, and its retry is the duplicate (F014, E002).
- **U008-CLIENT-SEATS-NOTICES**: in a match between Alice and a bot user that decides as
  a client, every notice goes to the seat that must act, for its own side, and only
  after a command that moved the match; between games both are asked to be ready (F003,
  F004).
- **U009-HOT-SEAT**: every decision goes to the holder of both seats, naming the side to
  act; between games one decision, for White (F003, E017).
- **U010-AGENT-SEAT**: an in-process agent plays the bot's turns: the session starts each
  game itself, the agent is asked only for the bot's decisions, its commands carry the
  bot's principal, new command ids and the right turn ids, and Alice is notified only for
  her own (F005, F006).
- **U011-AGENT-FAILURES**: an agent that raises, or answers what is not allowed: logged,
  nothing applied, nothing pending for Alice (E006).
- **U012-STALE-BOT-DECISION-AND-RESYNC**: another writer plays the bot's turn while the
  agent decides; the agent's decision is refused as stale and logged; the session adopts
  the new state and tells Alice; and a person's command with an old turn id after another
  writer acted makes the session reload and notify (F007, F008, E005, E007).
- **U013-OWN-AND-NOTIFIER-FAILURES**: a dice source that fails while the session starts a
  game, and a notifier that raises: logged; the next command works (E008, E009).
- **U014-IDLE-RETIREMENT**: with a short idle timeout, an idle session retires and the
  registry forgets it, leaving no task; the next command rebuilds it; a session whose
  agent is still deciding does not retire (F012, E010, E016).
- **U015-STOP**: stopping with a running command, queued commands and a thinking agent
  answers every submitter with `MatchSessionClosedError` and leaves no task; `submit`
  after `stop` raises it; `stop` twice is harmless; a command for another match and a
  second `start` are refused (F013, E011, E012, E020).
- **U016-REGISTRY**: no session before the first use; one session for concurrent first
  calls; an unknown match registers nothing; `pending_decisions` gives a principal its
  own decisions only, and a stranger none; a stranger's command is refused; a closed
  registry refuses work; a build that ends after `close` starts nothing; a missing bot
  user; an agent mapped to a person; a non-positive idle timeout (F009 to F011, E012 to
  E015, E018, E019, E022).
- **U017-REBUILD**: a fresh registry over the same store gives the same pending
  decisions and the match goes on; a registry closed while the agent decides, then
  rebuilt, asks the agent again; a snapshot that lags behind the log still rebuilds the
  current state (S004, E021).
- **U018-DECISION-BUS**: listeners receive each decision in order; a removed listener
  receives nothing; removing an unknown listener raises `ValueError` (F016).
- **U019-COMMAND-IDS**: `RandomIdSource.new_cmd_id` gives distinct UUIDv7 strings in
  their canonical form, ordered by time across milliseconds; `CountingIds.new_cmd_id`
  counts (F015).
- **U020-PACKAGE**: the engine and the AI package are the runtime dependencies; the
  application's public names include the new modules'; the new values are frozen and
  slotted (C009).
- **U021-COMPOSITION-ROOT**: `build_application()` wires the registry, the decision bus,
  the pool and the Random bot's `PolicyAgent` (its deadline and fallback);
  `shutdown_application` closes the registry and the pool, twice harmlessly (F017).

**Integration Test Scenarios**

- **I001-MATCH-AGAINST-RANDOM-THROUGH-THE-POOL**: a scripted person (Alice) plays a
  3-point match against the Random agent (`PolicyAgent(RandomPolicy(seeded))`) on a real
  one-worker `PolicyPool`, with seeded dice: Alice doubles once and offers to resign
  once, rolls and plays the first legal play otherwise, and acts only on the decisions
  the session holds for her. The match ends with a winner; the log folds to the stored
  state; every notice went to Alice and named a state in which she had to act; the same
  match played with the same policy in-process records the same log (S005, N006).
- **I002-DEADLINE-FALLBACK**: the bot's agent is a `PolicyAgent` whose policy sleeps far
  past a short deadline: the bot's opening play is the fallback's, a warning is logged,
  and Alice is then asked to roll (S007).
- **I003-WIRED-SERVER**: through `build_application()` with seeded dice and the default
  pool, a guest plays a 1-point match against the Random bot through
  `app.match_sessions`, to its end; `shutdown_application` leaves no task, and later
  work is refused (S008).
- **I004-HOT-SEAT-MATCH**: one principal plays a 1-point hot-seat match through the
  session, acting only on its pending decisions, `ready` included (S003).
- **I005-INTERLEAVINGS-PROPERTY** (Y414): Hypothesis draws several concurrent submitters
  (two devices of Alice, the bot's user acting as a client, a stranger), each sending a
  drawn sequence of sensible commands and noise (stale and early turn ids, repeated
  command ids, any action) with drawn yields between them, over a store that yields
  inside every unit of work. Replaying the same commands one at a time, in the order
  they were queued, straight through the use case on a fresh store with the same dice,
  gives every submitter the same answer and records the same log; the session's view
  and pending decisions match the store (S001, F001, F002).
- **I006-SOURCES-PROPERTY** (Y414): Hypothesis interleaves, on a match between Alice and
  a gated agent: Alice's sensible commands and noise, a stranger, the agent's drawn
  answers, and restarts of the registry. After every step the log folds to the stored
  snapshot, the session's view equals the store's, Alice's pending decision is exactly
  the one she owes, the agent is asked exactly when the bot owes a decision in a game,
  and every notice went to the seat that had to act (S001 to S004, F004 to F009).
- **I007-FULL-VALIDATION**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports`, `uv run pre-commit run --files <changed files>`; the server's
  tests three times in a row (S009).

**Test Data Requirements**

- **T001-PRINCIPALS**: BG-21's users: Alice (guest), the Random bot's user, Bob as a
  stranger.
- **T002-DICE**: scripted dice for exact openings (3-1 for White, 1-3 for Black) and
  rolls; seeded dice for whole matches.
- **T003-AGENTS**: `InstantAgent(RandomPolicy(Random(seed)))`, `GatedAgent`,
  `FailingAgent`, `WrongAgent`; `PolicyAgent` with `RandomPolicy`, and with
  `ai_test_policies.SlowPolicy` and `ScriptedPolicy`.
- **T004-STORES**: BG-21's in-memory database; the `OverlapMeter` wrapper.

## Risk Assessment

- **R001-DEADLOCK-THROUGH-DELIVERY**: a notifier or event listener that awaited a command
  of the same match would wait for the session that is calling it. Impact high (a frozen
  match), probability low. Mitigation: the ports' docstrings say so; BG-24 queues
  messages per connection; the integration tests answer decisions from the test's own
  task.
- **R002-FLAKY-ASYNC-TESTS**: tests that race tasks could flake under load. Impact high
  (CI), probability medium. Mitigation: in-process agents and in-memory stores make the
  unit tests deterministic; waits poll a condition with a generous timeout; the real
  pool runs with generous success deadlines, and the deadline test uses a policy that
  sleeps far longer than its deadline; three back-to-back runs (I007).
- **R003-PARALLEL-SHARED-FILES**: BG-23 edits `main.py`, the server's `pyproject.toml`,
  `tests/test_package.py` and the architecture page in parallel. Impact medium,
  probability high. Mitigation: additive edits only, listed in the plan; `uv.lock` is
  regenerated after the rebase.
- **R004-BOT-SEAT-STALLS**: an agent that fails leaves the bot's seat waiting. Impact
  medium (a stuck match), probability low (`PolicyAgent` always answers, with its
  fallback). Mitigation: logged as an error; a retired and rebuilt session asks again;
  M3's sweeper builds sessions at startup.
- **R005-STARTUP-COST**: the first bot decision pays for a worker's spawn (BG-20 R001).
  Impact low (one slow decision), probability high. Mitigation: a 5-second deadline with
  a fallback; warming the pool can come later.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that
BG-23, BG-24 and M3 can rely on them.

### Q001-MODULE-LAYOUT
**Question:** Where do the session, the registry, the seats and their tests live?

**Decision:** `application/seats.py` (seat kinds, acting seats, `PendingDecision`,
`agent_action`), `application/match_session.py` (`MatchSession`),
`application/match_sessions.py` (`MatchSessions`); the port and the error join
`ports.py` and `errors.py`. `infrastructure/decisions.py` holds `LocalDecisionBus`. The
tests: `test_seats.py`, `test_match_session.py`, `test_match_sessions.py`,
`test_session_matches.py` (integration), `test_session_properties.py`,
`test_decision_bus.py`, with helpers in a new `server_sessions.py`.

**Rationale:** one responsibility per module (Y100), as BG-21 laid out the layer. "Match
session" avoids the browser sessions BG-21 already calls sessions (`Session`,
`SessionId`).

**Impact:** BG-24 imports from `backgammon_server.application`.

### Q002-SESSION-API
**Question:** What do callers use: sessions, or a registry?

**Decision:** callers use the registry: `submit(principal, command)` for every command and
`pending_decisions(principal, match_id)` after `hello`. `session(match_id)` is public for
M3's sweeper and the tests, but nobody should keep a session across awaits, since it may
retire; the registry always hands out a live one.

**Rationale:** a session may retire between two commands of a slow player; routing every
call through the registry rebuilds it transparently, and the registry checks it is
still open before queueing, so no command can land in a retired session.

**Impact:** BG-24 holds `app.match_sessions`, never a session.

### Q003-QUEUE-AND-ANSWERS
**Question:** How are submissions queued and answered?

**Decision:** an unbounded `asyncio.Queue` per session, first in, first out. A submission
carries the principal, the command and a future; the session's own commands carry none.
The submitter awaits its future: an outcome, or the use case's error unchanged. A
submission whose future is already done (its submitter was cancelled) is skipped; one
whose submitter is cancelled while it runs finishes, and the outcome is dropped.

**Rationale:** ADR-005's single writer. Back-pressure comes from each submitter awaiting
its own answer: BG-24 reads a connection's next frame after answering the previous one,
so the queue holds at most one command per connection and agent. A bounded queue would
need the session's own commands to wait on themselves. Skipping abandoned commands
spares work nobody waits for; a client that never got its answer sends the command again
with the same id and gets the outcome or the duplicate.

**Impact:** U004 to U007.

### Q004-ACTING-SEATS
**Question:** Which seats must act in each phase?

**Decision:** L001. In a game, the side the phase waits for, as BG-20's decision kinds
and BG-19's decision table say. Between games, Q005. Once the match is over, nobody.
The holder of both seats gets one decision between games, naming White, the side BG-21
acts for when an action needs none.

**Rationale:** one pure function, tested for every phase and seat kind, is the single
rule the session, the registry and the tests share. Naming a side keeps BG-19's
`decision_required.side` meaningful in hot-seat.

**Impact:** BG-24's `decision_message` gets a side the decider accepts in every phase.

### Q005-WHO-STARTS-THE-NEXT-GAME
**Question:** Who starts each game, the first included: the server, or the people?

**Decision:** in a match with an agent seat, the session starts every game itself: as soon
as the match is between games (right after its creation, when the session is first
built, and after each game), it queues `StartNextGame` as the agent seat's principal.
In a match whose seats are all client seats (hot-seat, later two people), every client
holder is asked to be ready (`next_game`), and the first `ready` starts the game.

**Rationale:** BG-20's `pending_decision` returns no request between games, "when the
next step belongs to the match itself", and BG-21's Q011 left BG-22 to choose between
the people and "the server itself in bot matches". Against a bot nobody else is waiting
to agree, so the game goes on without a click, and the client paces the transition with
its animation queue (BG-28); in hot-seat the person decides when to look at the board
and start again. The alternative, asking the person in bot matches too, adds a click to
every game and a decision kind the bot never answers.

**Impact:** a bot match's first game starts when its session is first built, so the
first `hello` starts it; BG-26 shows the ready button only when a `next_game` decision
arrives, which bot matches never send; BG-30's browser test plays on without `ready`.

### Q006-DECISION-NOTICES
**Question:** How does a seat learn that it must act, without the application importing
the protocol?

**Decision:** an application port, `DecisionNotifier.notify(PendingDecision)`, called by the
session after each command that moved the match, once the command's submitter has its
answer, one call per pending decision. `PendingDecision` carries the match, the
holder's user id, the side, the turn id and the state; BG-24 builds
`decision_message(state, side, turn_id=turn_id)`, graph included. A session that is
being built notifies nobody: the `hello` that built it pulls the decisions with
`pending_decisions`. M2 wires `LocalDecisionBus`, a fan-out like `LocalEventBus`.

**Rationale:** ADR-002 keeps protocol models out of `application/`; the state is an
immutable value, so handing it over shares nothing mutable (PZ203). Pushing at build too
would send the `hello`-ing client its decision twice.

**Impact:** the order a client sees: the command's events (published inside the use case,
after the commit), then the decision; the submitter's `ack` is sent when its task
resumes, which may come after the decision. BG-24 registers one listener on
`app.decisions` and puts messages on each connection's send queue.

### Q007-SEAT-KINDS
**Question:** Which seat kinds exist, and how does a session know a bot's agent?

**Decision:** `ClientSeat(user_id)` and `AgentSeat(principal, agent)`; hot-seat is one
client holder on both sides. The registry gets a `Mapping[UserId, Agent]` from the
composition root; at build, a seat whose holder is in the map and is a bot user becomes
an `AgentSeat` with `Principal.of(user)`. A person never gets an agent, whatever the map
says.

**Rationale:** bots are users (BG-21 Q014) and act with their own principal (BG-21 Q008),
so the same seat checks apply to them. External bots (M3) are client seats: they learn
their decisions like a browser does. A plain mapping is the simplest port the
composition root can fill.

**Impact:** BG-34's Claude opponent joins the map; M3's bot accounts need no change here.

### Q008-AGENT-DECISIONS
**Question:** How is an agent asked, and what happens when its decision cannot be used?

**Decision:** L005: one task per decision, so the session's task never waits on an agent
(PZ113); the request is `pending_decision(state)`; the answer is checked with
`check_decision`, mapped with `agent_action` and queued as the bot's command with a new
command id and the request's turn id. A command that is stale when it runs is refused by
the use case and logged at info level. An agent that raises or answers what is not
allowed is logged as an error and nothing is queued; there is no retry, and the seat is
asked again when its session is rebuilt. When the session moves on (a resync), running
agent tasks are cancelled.

**Rationale:** ADR-005: bot decisions come back through the queue, so they are ordered
with every other command and the turn id makes a late one harmless. Retrying a failing
agent at once would loop on a deterministic bug; `PolicyAgent` already answers every
pool failure with its fallback (ADR-012).

**Impact:** U010 to U012; R004.

### Q009-BOT-COMMAND-IDS
**Question:** Which command id does a command of the server's own carry?

**Decision:** `IdSource.new_cmd_id()`; `RandomIdSource` makes a UUIDv7 by hand (Python 3.13
has no `uuid.uuid7`), so the server's ids have the clients' form and share their time
order in M3's unique index. The test fake counts: `command-1`, `command-2`, ...

**Rationale:** BG-21's hand-off note; ADR-005's reasons for UUIDv7 hold for every command
stored in the log.

**Impact:** any other `IdSource` implementation gains the method.

### Q010-RESYNC
**Question:** How does a session notice that another writer moved its match?

**Decision:** every outcome carries the match's current state and version, duplicates
included, so the session adopts any newer one; a `StaleTurnError` whose current turn is
ahead of the session's version means the store moved without it, and the session reloads
the match. Either way it then notifies and drives the acting seat.

**Rationale:** ADR-005 allows one writer per match, but the expected-version append is
there because a second one can exist (two instances, an admin tool, M3's sweeper racing a
`hello`); without a resync the session and its clients would keep a stale turn id and
every command would be refused.

**Impact:** U012; no extra read in the common case.

### Q011-LIFECYCLE
**Question:** When are sessions built, retired and stopped?

**Decision:** built lazily by the registry under one build lock, on the first
`submit`, `pending_decisions` or `session` for the match; retired after
`DEFAULT_IDLE_TIMEOUT` (600 s) with an empty queue and no agent deciding; stopped by
`MatchSessions.close()`, which cancels each session's task and agents and answers
their waiting submitters with `MatchSessionClosedError`. The registry forgets a session
as it retires.

**Rationale:** ADR-005: sessions are rebuilt lazily from the snapshot and the log. One
build lock is simple and enough for one instance; building is one read. Retiring frees
memory without losing anything, since the store holds the match. Stopping cancels rather
than drains, so shutdown never waits for a bot (ADR-012), and the unit of work keeps the
store consistent whatever is cancelled.

**Impact:** a player who thinks for more than ten minutes costs one rebuild on the next
command; BG-23 calls `shutdown_application` on shutdown.

### Q012-ERRORS
**Question:** Which errors are new, and what can stop a session's task?

**Decision:** `MatchSessionClosedError(ApplicationError)`, outside BG-21's four groups,
for work refused or abandoned because a session stopped or the registry closed. The
session's task stops only by retiring or by being cancelled: refusals go to their
submitters, and every other exception after a command (the notifier, a resync) is
logged by the task's one catch-all, its error boundary (PY500 otherwise).

**Rationale:** a match's writer must outlive any one bad command or listener; the error
tells BG-24 to report a failure the client cannot fix (`INTERNAL_ERROR`) or to close the
socket, and the client retries with the same command id after reconnecting.

**Impact:** BG-24's error table gains one row.

### Q013-COMPOSITION-ROOT
**Question:** What does `main.py` add?

**Decision:** one `PolicyPool()` sized to the machine; `built_in_agents(pool)` maps
`RANDOM_BOT_ID` to `PolicyAgent(RandomPolicy(Random()), pool=pool,
fallback=RandomPolicy(Random()), deadline=BOT_DEADLINE)` with `BOT_DEADLINE = 5.0`
seconds; a `LocalDecisionBus`; `MatchSessions(ports=SessionPorts(...), agents=...)`
sharing the `HandleTurnCommand` instance, the unit-of-work factory and the id source. `Application` gains `decisions`, `match_sessions` and `pool`;
`shutdown_application(application)` closes the sessions, then the pool. The signature
of `build_application` does not change, and building still starts nothing: workers
spawn on the first decision that needs one.

**Rationale:** ADR-012: one pool per process, closed at shutdown; the random bot is the
only bot until BG-32, so its fallback is another random policy, which decides in
microseconds on the loop. Five seconds absorbs a worker's spawn under load (BG-20 R001)
and still bounds the wait. A module function rather than a method keeps `Application` a
plain value (PZ115).

**Impact:** BG-23's lifespan awaits `shutdown_application(app)`; BG-32 swaps the
fallback for the heuristic bot; BG-29 may make the deadline and the pool's size settings.

### Q014-IMPORT-CONTRACT
**Question:** How is "the application imports only the agent contract" enforced?

**Decision:** a forbidden contract after the existing ones: `backgammon_server.application`
may not import `backgammon_ai.policies`, `backgammon_ai.policy`,
`backgammon_ai.policy_agent`, `backgammon_ai.pool` or `backgammon_ai.resignation`,
indirect imports included, which also catches an import of the package's root, since the
root imports the pool.

**Rationale:** ADR-012 item 7; forbidding the root package itself would forbid its
submodules, and `backgammon_ai.errors` cannot be forbidden because the decisions module
imports it.

**Impact:** `uv run lint-imports` keeps it; the composition root stays free to wire the
pool.

### Q015-TESTS-AND-THE-REAL-POOL
**Question:** Where do the tests use real worker processes, and how do they stay fast and
steady?

**Decision:** only the integration tests (I001 to I003) use a real `PolicyPool`: one
one-worker pool for the module, shared across event loops as BG-20's tests do, closed by
its fixture, with a 60-second success deadline; the deadline test uses BG-20's
`SlowPolicy` (a minute) against a quarter-second deadline. Every other test uses
in-process agents. Waits poll a condition every millisecond with a 30-second timeout
that only a failure reaches. The server's tests import the AI's test policies, so
`mypy_path` gains `backend/ai/tests`, as it holds the engine's.

**Rationale:** spawned workers can only unpickle policies from importable modules, which
BG-20's helpers already are (pytest's `pythonpath` has their folder); timing never
decides an outcome (BG-20 Q013).

**Impact:** about a second of spawn time for the module, more under load.

### Q016-PROPERTY-TESTS
**Question:** Which properties, and how big?

**Decision:** I005 and I006, each sized like BG-21's property: a twentieth of the active
profile's examples, at least 25, with no Hypothesis deadline. I005 runs up to four
submitters of up to six commands each; I006 up to 30 steps. Asynchronous interleavings
come only from drawn `asyncio.sleep(0)` yields and the store's own yields, so an example
replays exactly.

**Rationale:** Y414; linearizability (each answer and the log equal those of the serial
order the queue chose) is the property that defines a single writer, and the second
property covers the sources the first leaves out: the agent and restarts.

**Impact:** a few seconds at the `ci` profile; the measured cost is in the plan.

### Q017-IDLE-CLOCK
**Question:** Does an idle timeout read the clock the application may not read?

**Decision:** the idle timeout uses the event loop's monotonic clock through
`asyncio.timeout`; the `Clock` port stays the only source of the time the application
records.

**Rationale:** BG-21's contract keeps wall-clock time, randomness and ids behind ports so
that what the application stores is reproducible; scheduling a retirement stores
nothing. The no-randomness contract counts only the application's own imports.

**Impact:** tests use a short idle timeout instead of a fake clock.

### Q018-PENDING-FOR-A-PRINCIPAL
**Question:** Does `pending_decisions` check that the principal holds a seat?

**Decision:** no: it returns only the decisions whose holder is the principal, so a
principal without a seat gets none and learns only that the match exists. Turn commands
keep BG-21's checks.

**Rationale:** BG-24 authorises the socket before `hello` (it refuses non-participants),
and BG-21's checks take a match row, which the session does not keep; filtering by
holder cannot leak another seat's decision.

**Impact:** U016.
