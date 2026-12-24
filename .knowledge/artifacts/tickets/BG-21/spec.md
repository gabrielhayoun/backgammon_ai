# Spec: Server application layer with in-memory repositories

**File:** `.knowledge/artifacts/tickets/BG-21/spec.md`
**Task ID:** BG-21
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-21-server-application-core`, uncommitted;
Q005, Q008, Q011 and Q018 are worth the owner's confirmation)

---

## Overview

- **Summary.** Create `backend/server` (`backgammon_server`) with its framework-free
  `application/` layer, its first adapters and its composition root:
  - five use cases, one class each: create a guest, resolve a session to a principal,
    start a match (against a bot or hot-seat), handle a turn command (start the next
    game, roll, play, double, take or drop, resign, accept or reject) and read a match
    snapshot;
  - the ports they need, as `Protocol`s: a unit of work over match, user and session
    repositories; an event publisher; a dice source; a clock; an id source;
  - "one command, one unit of work": load the snapshot and the newer events, decide with
    the engine, append the events with the expected version together with the new
    snapshot, commit, and publish only after the commit;
  - idempotent command ids, turn ids that refuse stale commands with `STALE_TURN`,
    expected-version conflicts, and seat and role checks against a `Principal`;
  - in-memory adapters with real commit and rollback, checked by a repository contract
    suite that a PostgreSQL backend joins in M3 without new tests;
  - `main.py`, which wires everything by hand.
- **Problem.** The engine (BG-12) decides what a command causes, but nothing yet owns a
  match's log, draws its dice, checks who may act, or makes a command safe to retry.
  BG-22's `MatchSession`, BG-23's REST API and BG-24's WebSocket channel all need the
  same use cases behind them, so that a browser, a built-in bot and later an MCP client
  get identical checks (FR-205, FR-301). Dice must be committed before anyone sees them
  (FR-109); retries and late clicks must be harmless (FR-202); failures must never
  corrupt a match (FR-603).
- **Goals.**
  - Use cases that see engine types and application value objects only, never protocol
    models, JSON or a framework (ADR-002).
  - Ports that M3's async SQLAlchemy adapters can implement unchanged, with one contract
    suite as the proof (Z303, blueprint Decision 9).
  - Every acceptance criterion covered by tests written first, plus a scripted complete
    match and a property test through the use cases.

## Success Criteria

- **S001-USE-CASES**: one class per use case for the slice: create a guest; start a match
  against a bot or in hot-seat; handle a turn command (roll, submit a play, double, take
  or drop, resign, accept or reject, and start the next game); read a match snapshot
  (AC 1).
- **S002-PORTS**: `Protocol` ports: a match repository that appends events with an
  expected version, with unique `seq` and `cmd_id` per match; user and session
  repositories; an event publisher; a dice source; a clock and an id source (AC 2).
- **S003-UNIT-OF-WORK**: each command is one unit of work: load the snapshot; decide;
  append the events with the expected version, plus the snapshot (the match row, M2's read
  model); commit; publish only after the commit (AC 3).
- **S004-DICE-BEFORE-PUBLISH**: dice are drawn from the dice source and committed as
  events before anything is published, which a test with a recording publisher proves
  (AC 4).
- **S005-IDEMPOTENCY-STALENESS-CONFLICTS**: a repeated `cmd_id` returns the original
  result marked as a duplicate and changes nothing; a stale `turn_id` is refused with
  `StaleTurnError` (`STALE_TURN`); an expected-version conflict is detected (AC 5).
- **S006-PRINCIPAL-CHECKS**: seat and role checks run inside the use cases against a
  `Principal` (AC 6).
- **S007-CONTRACT-SUITE**: the in-memory adapters pass a repository contract suite that is
  parametrised over store backends, so PostgreSQL can join in M3 (AC 7).
- **S008-COMPOSITION-ROOT**: `main.py` is the composition root, wired by hand;
  import-linter enforces that `application/` imports neither FastAPI nor any adapter, and
  that only the composition root wires both (AC 8).
- **S009-GREEN-AND-DOCUMENTED**: reST docstrings on every public name; the architecture
  page's server section; `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports` and `pre-commit` on every changed file pass; backend coverage at
  least 90% (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-PACKAGE**: `backend/server` is a uv workspace member, distribution
  `backgammon-server`, import package `backgammon_server`, built with `uv_build`, typed
  (`py.typed`), whose only runtime dependency is `backgammon-engine` (Q001).
- **F002-IDS**: `MatchId`, `UserId`, `SessionId` and `CmdId` are `NewType`s over `str`;
  `TurnId` is a `NewType` over `int` (Q017).
- **F003-IDENTITY**: `UserKind` (guest, registered, bot) and `Role` (player, bot owner,
  admin) are enums; `User`, `Session` and `Principal` are frozen value objects; a
  `Principal` is built from a `User` (Q008).
- **F004-CREATE-GUEST**: `CreateGuest` creates a guest user (kind guest, role player, a
  display name from its id) and a session for it that expires after an injected lifetime,
  30 days by default, in one unit of work; it returns the guest's principal and session
  (Q015, Q024).
- **F005-RESOLVE-PRINCIPAL**: `ResolvePrincipal` turns a session id into the principal of
  its user; an unknown session, or one whose user is missing, raises
  `SessionNotFoundError`; a session at or past its expiry raises `SessionExpiredError`
  (Q015).
- **F006-START-MATCH**: `StartMatch` creates a match with the engine's `CreateMatch`,
  seating the principal and either a bot user (`AgainstBot`, on the side the principal
  does not take; the principal takes White unless it asks for Black) or the principal
  again (`HotSeat`). It records `MatchCreated` at `seq` 1, saves the match row with its
  snapshot, commits, publishes, and returns the match snapshot. Only a human principal
  with the player role may start a match; the bot must be a user of kind bot
  (`BotNotFoundError`) (Q014, Q022).
- **F007-TURN-ACTIONS**: a turn command carries a match id, a `cmd_id`, a `turn_id` and
  one of seven actions, which map one to one to the protocol's messages and to the
  engine's commands: `StartNextGame` (`ready`, `StartGame`), `RollDice` (`roll`, `Roll`),
  `ChoosePlay(play_id)` (`submit_play`, `SubmitPlay`), `Double` (`offer_double`,
  `OfferDouble`), `AnswerDouble(take)` (`respond_double`, `TakeDouble` or `DropDouble`),
  `Resign(level)` (`offer_resign`, `OfferResignation`) and `AnswerResignation(accept)`
  (`respond_resign`, `AcceptResignation` or `RejectResignation`) (Q010).
- **F008-HANDLE-TURN-COMMAND**: `HandleTurnCommand` checks, in this order: the player role;
  the match exists; the principal holds a seat; the `cmd_id` is new (else the duplicate
  answer, F010); the `turn_id` is current (else `StaleTurnError`, F011). It then works out
  the side that acts (F012), draws dice when the action needs them (F013), decides with
  the engine, appends the events with the expected version and the `cmd_id`, saves the
  new snapshot, commits, publishes, and returns a `TurnOutcome`: the recorded events, the
  state after them, the version and `duplicate=False`.
- **F009-ENGINE-REFUSALS**: a command the engine refuses (`WrongPhaseError`,
  `WrongSideError`, `UnknownPlayError`, the `CubeUnavailableError` family) raises that
  engine error unchanged, after a rollback: nothing is recorded or published (Q013).
- **F010-IDEMPOTENCY**: a `cmd_id` already recorded in the match returns a `TurnOutcome`
  with the events that command recorded, the match's current state and version, and
  `duplicate=True`. Nothing is written, no dice are drawn and nothing is published; the
  answer is the same whatever the repeat's `turn_id` and action. The same `cmd_id` in
  another match is another command (Q006).
- **F011-TURN-IDS**: a match's turn id is its version, the `seq` of its last event, when a
  decision is issued; a command whose `turn_id` differs raises `StaleTurnError`, which
  carries the current and the received turn ids (Q005).
- **F012-SIDES**: a principal that holds one seat acts for that side, and the engine
  refuses it when that side may not act (`WrongSideError`). A principal that holds both
  seats (hot-seat) acts for the side the action needs: the side on turn rolls, plays,
  doubles and resigns; its opponent answers a double or a resignation (Q009).
- **F013-DICE**: `RollDice` draws one roll from the dice source; `StartNextGame` draws
  opening rolls until one is not a tie, all in the same unit of work, so the ties and the
  decisive roll are recorded together (Q011). Dice are drawn after the application's
  checks; dice drawn for a command the engine then refuses are discarded unseen (Q012).
- **F014-CONFLICTS**: an append whose expected version is not the match's version raises
  `VersionConflictError`, and one whose `cmd_id` the match has already recorded raises
  `DuplicateCommandError`, at the append or at the commit. `HandleTurnCommand` answers
  either by running the unit of work once more, which then gives the duplicate answer or
  `StaleTurnError`: a conflict means the match's version moved, and the rerun checks the
  command id and the turn id before it writes anything (Q007).
- **F015-GET-MATCH-SNAPSHOT**: `GetMatchSnapshot` returns a `MatchSnapshot`: the match
  id, the two players (user id, display name, kind), the state folded from the stored
  snapshot and any newer events, the version and the turn id. Participants and admins may
  read it (`NotAParticipantError` otherwise); an unknown match raises
  `MatchNotFoundError`.
- **F016-UNIT-OF-WORK**: `UnitOfWork` is an async context manager exposing the match, user
  and session repositories, `commit()` and `rollback()`; leaving the block without a
  commit, normally or by an exception, rolls back. A unit of work reads its own writes,
  and no other unit of work sees them before the commit (Q003).
- **F017-MATCH-REPOSITORY**: `add`, `get` and `update` the match row; `append` events
  after an expected version with an optional `cmd_id` and a timestamp, numbering them
  from the next `seq`; `events(match_id, after=…)`; `command_events(match_id, cmd_id)`
  (Q004).
- **F018-USER-AND-SESSION-REPOSITORIES**: `add` and `get` by id; adding an id that exists
  raises `DuplicateIdError` (Q004).
- **F019-PUBLISHER**: `EventPublisher.publish(match_id, events)` receives the events of a
  committed command, numbered; it is called after the commit and never for a duplicate or
  a refused command (Q016).
- **F020-IN-MEMORY-ADAPTERS**: `InMemoryDatabase` holds the committed data; its units of
  work stage their writes, validate them against the committed data at commit (unique ids,
  gap-free `seq` from the expected version, unique `cmd_id` per match) and apply them all
  or none (Q003).
- **F021-PRODUCTION-SOURCES**: `SecureDiceSource` (the `secrets` module), `SystemClock`
  (UTC, timezone-aware), `RandomIdSource` (UUID4 strings for users and matches, 256-bit
  URL-safe tokens for sessions), and `LocalEventBus`, an in-process fan-out to listeners
  (Q012, Q015, Q016).
- **F022-SEEDED-DICE**: `SeededDiceSource(seed)` gives the same rolls for the same seed,
  from `random.Random(seed).random()`, whose sequence Python keeps stable; it serves tests
  and reproducible runs, never live play (Q012).
- **F023-COMPOSITION-ROOT**: `build_application(*, dice=None, clock=None, ids=None)` wires
  the in-memory database (seeded with the built-in Random bot user), the event bus, the
  sources and the five use cases by hand, and returns them as an `Application` (Q021).
- **F024-IMPORT-CONTRACTS**: new import-linter contracts: `application` imports no web,
  database or protocol framework; the server's layers are `main` over `(api) |
  infrastructure` over `application`; only `main` imports `infrastructure`; `application`
  imports neither `random`, `secrets`, `time` nor `uuid` (Q020).
- **F025-DOCS**: reST docstrings on every public module, class and function, with
  runnable examples where they help; a server section in
  `.knowledge/artifacts/architecture/architecture.md`; the package README; `AGENTS.md`'s
  project structure; the API reference built by sphinx-autoapi.

**Non-Functional Requirements**

- **N001-LAYERING**: ADR-002's boundaries hold and are enforced: `lint-imports` (F024) and
  `deptry` (the engine is the only runtime dependency) stay green.
- **N002-TYPES**: mypy `--strict` on the package and its tests; no `Any` in the source
  (PY109); ids are `NewType`s (PY105); kinds, roles and phases are enums (PY107); ports
  are `Protocol`s (PY102).
- **N003-IMMUTABILITY**: value objects and commands are frozen, slotted, keyword-only
  dataclasses (PY301, PY319); services, use cases and adapters are plain classes with
  `__slots__` (PZ115); collections handed out are tuples (PZ206).
- **N004-ASYNC-CONSISTENCY**: every method of the repositories, the unit of work and the
  publisher is async; every method of the dice source, the clock and the id source is
  sync (PZ113, Q002).
- **N005-DETERMINISM**: given the same dice, clock and ids, the use cases record the same
  logs; the application itself draws no random number, makes no id and reads no clock
  (F024).
- **N006-SECURITY**: session ids are unguessable (256 bits from `secrets`); every use case
  that acts on a match checks the principal first; non-participants learn nothing about a
  match but that it exists.
- **N007-COVERAGE**: the backend stays at least 90%, the engine at 100% branch coverage;
  the server package aims at 100%.
- **N008-CI-TIME**: the new tests add a few seconds to `make test-backend`, and the
  property test is bounded by the Hypothesis profile (Q025).
- **N009-DOCSTRINGS**: PY400 to PY405; `make docs` builds with warnings as errors.

**Dependencies**

- **D001-ENGINE**: `MatchDecider` (`decide`, `evolve`, `fold`), the commands and events,
  `MatchState`, `MatchSettings`, `Phase`, `Side`, `Dice`, `DIE_FACES`, `PlayId`,
  `WinLevel` and the error hierarchy (BG-7 to BG-12).
- **D002-NO-NEW-PACKAGES**: no new runtime or dev dependency. FastAPI arrives with BG-23,
  SQLAlchemy and testcontainers with M3; async tests run through `asyncio.run` (Q018).
- **D003-SHARED-FILES**: the root `pyproject.toml` (coverage source, import-linter root
  package and contracts, ruff `src`, pytest `pythonpath`), the `Makefile`
  (`PY_PACKAGES`), `docs/conf.py` (`autoapi_dirs`), `AGENTS.md` and `architecture.md`,
  which BG-19 and BG-20 edit in parallel: every edit is small and additive.
- **D004-DOWNSTREAM**: BG-22 drives turns through `HandleTurnCommand` and computes the
  acting seat from the returned state; BG-23 maps REST bodies onto `CreateGuest`,
  `ResolvePrincipal`, `StartMatch` and `GetMatchSnapshot`; BG-24 maps WebSocket messages
  onto `TurnCommand`s and the errors onto codes, and subscribes to the event bus; M3 adds
  PostgreSQL adapters that pass the same contract suite.

**Edge Cases**

- **E001-REPEATED-CMD-ID**: the same `cmd_id` sent twice, three times, with a now stale
  `turn_id`, or with another action, gets the first answer marked as a duplicate.
- **E002-CMD-ID-IN-ANOTHER-MATCH**: a `cmd_id` used in one match is a new command in
  another.
- **E003-STALE-TURN**: a `turn_id` behind or ahead of the match's version is refused with
  `StaleTurnError` before any dice are drawn.
- **E004-TIED-OPENINGS**: `StartNextGame` records every tied opening roll and the decisive
  one in one command; a dice source that only ties is stopped after 100 rolls.
- **E005-REFUSED-ROLL**: a roll the engine refuses (wrong phase or side) records nothing;
  its dice were drawn but are never stored or published.
- **E006-NON-PARTICIPANT**: a principal without a seat is refused every turn command and
  the snapshot (unless an admin reads it), even with a valid `cmd_id` and `turn_id`.
- **E007-HOT-SEAT-SIDES**: in hot-seat, the same principal plays both sides, and answers
  its own double or resignation for the other side.
- **E008-SINGLE-SEAT-OUT-OF-TURN**: a principal with one seat cannot act for the other
  side: the engine raises `WrongSideError` for its side.
- **E009-BOT-CHECKS**: starting a match against a missing user, or against a guest or
  registered user, raises `BotNotFoundError`; a bot principal cannot start a match.
- **E010-SESSION-EXPIRY**: a session expiring exactly now is expired; one second earlier
  it is valid.
- **E011-LAGGING-SNAPSHOT**: a stored snapshot older than the log still loads the current
  state, by folding the newer events.
- **E012-CONCURRENT-WRITERS**: two units of work that append at the same expected version
  cannot both commit; the loser leaves no trace, whichever of its tables it wrote.
- **E013-COMMIT-FAILURE**: a command whose commit fails is neither published nor visible.
- **E014-MATCH-OVER**: once a match is over, every turn action is refused by the engine
  (`WrongPhaseError`).
- **E015-EMPTY-APPEND**: appending no events is a programming error (`ValueError`).

**Out of Scope**

- The `MatchSession` actor, the acting-seat computation, `decision_required`, the legal
  move graph sent to a seat and bot decisions through the `Agent` protocol (BG-22).
- FastAPI, cookies, settings from the environment and the mapping of errors to HTTP
  statuses and error codes (BG-23, BG-24); protocol models (BG-19).
- Reconnect replay (events after `last_seq`; the port already serves it) and presence
  (BG-24).
- Forfeits and abandoned matches: no protocol message exists yet (BG-12 Q011, M4).
- PostgreSQL, Alembic, hashed session ids, registered accounts, bot management and
  tokens, ratings, match history and other read models (M3, M4).
- Rate limits for guest creation and the clean-up of guest data (PRD OQ-06, M3).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the package skeleton and its import
  contracts; the value objects (ids, identity, matches, actions) and the error hierarchy;
  the ports; the in-memory adapters with the contract suite; the production sources and
  the event bus; then the use cases one by one, each against in-memory adapters and small
  fakes; then the composition root, the scripted matches, the property test and the docs.
- **Async.** The repositories, the unit of work and the publisher are async because M3's
  repositories use async SQLAlchemy and M2's delivery is FastAPI and WebSockets. Tests
  are plain functions that run their scenario with `asyncio.run`, through a small
  decorator in the test helpers, so no plugin and no pytest setting is added (Q018).
- **The unit of work.** A use case opens a unit of work from an injected factory,
  `async with self._unit_of_work() as uow`, reads and writes through its repositories,
  and calls `commit()`; the context manager rolls back whatever was not committed. The
  in-memory unit of work stages writes and validates them at commit, as a database
  transaction with unique constraints would (L001).
- **The match's storage.** A match is a row (`MatchRecord`: seats, the latest snapshot
  and its version, timestamps) plus its log of `RecordedEvent`s (`seq`, the engine event,
  the `cmd_id`, the time). The version is the `seq` of the last event; the turn id is the
  version when a decision is issued (Q004, Q005).
- **Technology.** Python 3.13 standard library (`asyncio`, `dataclasses`, `enum`,
  `typing`, `secrets`, `random`, `uuid`, `datetime`) and the engine. Hypothesis (6.177)
  and pytest (9.2), already locked, in the tests.
- **Integration points.**
  - `backend/server/` (new): `pyproject.toml`, `README.md`, `src/backgammon_server/`
    (`__init__.py`, `py.typed`, `main.py`, `application/`, `infrastructure/`), `tests/`.
  - Root `pyproject.toml`, `Makefile`, `docs/conf.py`, `AGENTS.md`, `uv.lock`.
  - `.knowledge/artifacts/architecture/architecture.md` (server section).

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the layers, the composition root, ports
  owned by the application, the import contracts)
- `ADR-004 - Event-sourced match decider` (one command, one unit of work; dice as events;
  snapshots as mementos; unique `seq` and `cmd_id`)
- `ADR-005 - Real-time protocol` (`cmd_id`, `turn_id`, `STALE_TURN`, duplicates, one
  writer per match, publish after commit)
- No new ADR: the decisions below are local to the server's application layer and are
  recorded as Q### entries. ADR-009 (persistence and contract tests, M3) will build on
  Q003, Q004 and Q019; ADR-010 (auth and sessions, M3) on Q008 and Q015.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY: one class per use case; access rules, value objects,
    ports and errors in their own modules.
  - Y102-SEPARATION-OF-CONCERNS and Y104-DEPENDENCY-INVERSION: the application owns its
    ports; adapters live in `infrastructure/`; only `main.py` knows both.
  - Y103-DEPENDENCY-INJECTION: every port reaches a use case through its constructor.
  - Y233-REPOSITORY-PATTERN: storage only through repository ports and a unit of work.
  - Y222-COMMAND-PATTERN, Y235-EVENT-SOURCING, Y228-MEMENTO-PATTERN (snapshots),
    Y221-OBSERVER-PATTERN (the event bus), Y230-NULL-OBJECT-PATTERN avoided in favour of a
    real in-process bus.
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS, Y412-TEST-HELPERS, Y413-DOCTEST,
    Y414-PROPERTY-TESTING, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z200-LEAKY-ABSTRACTION: no protocol model, JSON, ORM row or framework object crosses
    into `application/`; ports speak engine values and application value objects.
  - Z303-OVER-MOCKING: in-memory adapters and small hand-written fakes, no mocks; the
    contract suite keeps the fakes honest.
  - Z100-TIGHT-COUPLING, Z101-CIRCULAR-DEPS: use cases name no adapter; import-linter
    checks it.
  - Z113-SPECULATIVE-GENERALITY: no forfeit, no reconnect query, no history read model
    until a ticket needs them.
  - Z108-PRIMITIVE-OBSESSION: `NewType` ids, enums for kinds and roles, one dataclass per
    turn action.
- **Python:** PY102-USE-PROTOCOLS, PY105-NEWTYPE, PY107-LITERAL-TYPES (enums),
  PY110-UNION-TYPES, PY111-TYPE-NARROWING, PY117-SELF-TYPE (`__aenter__`),
  PY118-STRICT-MODE, PY201-PUBLIC-API, PY301-FROZEN-DATACLASSES, PY312-DATACLASS-REPLACE,
  PY400 to PY405, PY501-EXCEPTION-HIERARCHY, PY503-CONTEXT-MANAGERS,
  PY507-CUSTOM-EXCEPTIONS, PY508-EXCEPTION-ARGS, PY513-ERROR-MESSAGES.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC, PZ115-DATACLASS-WITH-BEHAVIOR,
  PZ201-GLOBAL-STATE (no module-level mutable state; the decider is stateless),
  PZ203-SHARED-MUTABLE-REFS and PZ206-MUTABLE-RETURN-INTERNAL (the in-memory store hands
  out frozen values and tuples).

## Detailed Component Design

- **C001-PACKAGE**: `backend/server/pyproject.toml` (`backgammon-server` 0.1.0, MIT,
  Python 3.13, `dependencies = ["backgammon-engine"]` from the workspace, `uv_build`),
  `README.md`, `src/backgammon_server/__init__.py` (docstring and `__version__`),
  `py.typed`. **Follows:** ADR-001's package layout, mirrored from the engine.

- **C002-IDS**: `application/ids.py`: the five `NewType`s of F002. **Follows:** PY105.

- **C003-IDENTITY**: `application/identity.py`: `UserKind`, `Role`, `User`, `Session`,
  `Principal` (M001 to M004).
  - **A001-PRINCIPAL-OF**: `Principal.of(user: User) -> Principal` (class method).
  - **A002-HAS-ROLE**: `Principal.has_role(role: Role) -> bool`; `Principal.is_human`
    (property: the kind is not bot).
  - **A003-SESSION-EXPIRED**: `Session.is_expired(now: datetime) -> bool` (at or past
    `expires_at`).
  - **Follows:** PY301, PY107. **Avoids:** PZ115 (accessors only).

- **C004-MATCH-VALUES**: `application/matches.py`: `Seats`, `Player`, `MatchRecord`,
  `RecordedEvent`, `MatchSnapshot` (M005 to M009); and `application/loading.py`, the
  loading helper, in its own module because it needs the repository port, which needs
  the match values (Z101).
  - **A004-SEATS**: `Seats.holder(side: Side) -> UserId`;
    `Seats.sides_of(user_id: UserId) -> frozenset[Side]`.
  - **A005-PLAYER-OF**: `Player.of(user: User) -> Player`.
  - **A006-LOAD-MATCH**: `async def load_match(matches: MatchRepository, match_id:
    MatchId) -> LoadedMatch`: the row, the state folded from its snapshot and the newer
    events, and the version (L002); raises `MatchNotFoundError`.
  - `MatchSnapshot.turn_id`, `TurnOutcome.turn_id` and `LoadedMatch.turn_id` are
    properties equal to `TurnId(version)` (Q005).

- **C005-ACTIONS**: `application/actions.py`: the seven actions (M010), `TurnAction`,
  `TurnCommand` (M011), `TurnOutcome` (M012).
  - **A007-ACTING-SIDE**: `acting_side(state: MatchState, action: TurnAction) -> Side |
    None`: the side on turn for `RollDice`, `ChoosePlay`, `Double` and `Resign`; its
    opponent for `AnswerDouble` and `AnswerResignation`; `None` for `StartNextGame` or
    when no game is in progress.

- **C006-ACCESS**: `application/access.py`: the seat and role rules, as pure functions
  that raise application errors (L003).
  - **A008-REQUIRE-PLAYER**: `require_player(principal: Principal) -> None`.
  - **A009-REQUIRE-HUMAN-PLAYER**: `require_human_player(principal: Principal) -> None`.
  - **A010-REQUIRE-PARTICIPANT**: `require_participant(principal: Principal, seats:
    Seats) -> frozenset[Side]`: the sides it holds, never empty.
  - **A011-REQUIRE-READER**: `require_reader(principal: Principal, seats: Seats) ->
    None`.
  - **A012-SIDE-FOR**: `side_for(sides: frozenset[Side], state: MatchState, action:
    TurnAction) -> Side` (F012).
  - **Follows:** Y100, PY302. **Avoids:** Z203 (one place for every check).

- **C007-ERRORS**: `application/errors.py` (M013).

- **C008-PORTS**: `application/ports.py`.
  - **A013-MATCH-REPOSITORY**:
    - `async def add(self, match: MatchRecord) -> None` (`DuplicateIdError`);
    - `async def get(self, match_id: MatchId) -> MatchRecord | None`;
    - `async def update(self, match: MatchRecord) -> None` (`MatchNotFoundError`);
    - `async def append(self, match_id: MatchId, events: Sequence[Event], *,
      expected_version: int, cmd_id: CmdId | None, recorded_at: datetime) ->
      tuple[RecordedEvent, ...]` (`MatchNotFoundError`, `VersionConflictError`,
      `DuplicateCommandError`, `ValueError` when `events` is empty);
    - `async def events(self, match_id: MatchId, *, after: int = 0) ->
      tuple[RecordedEvent, ...]`;
    - `async def command_events(self, match_id: MatchId, cmd_id: CmdId) ->
      tuple[RecordedEvent, ...]`.
  - **A014-USER-REPOSITORY**: `async def add(self, user: User) -> None`;
    `async def get(self, user_id: UserId) -> User | None`.
  - **A015-SESSION-REPOSITORY**: `async def add(self, session: Session) -> None`;
    `async def get(self, session_id: SessionId) -> Session | None`.
  - **A016-UNIT-OF-WORK**: read-only properties `matches`, `users`, `sessions`;
    `async def commit(self) -> None`; `async def rollback(self) -> None`;
    `async def __aenter__(self) -> Self`; `async def __aexit__(self, exc_type, exc,
    traceback) -> None`. `type UnitOfWorkFactory = Callable[[], UnitOfWork]`.
  - **A017-EVENT-PUBLISHER**: `async def publish(self, match_id: MatchId, events:
    Sequence[RecordedEvent]) -> None`.
  - **A018-DICE-SOURCE**: `def roll(self) -> Dice`.
  - **A019-CLOCK**: `def now(self) -> datetime` (timezone-aware).
  - **A020-ID-SOURCE**: `def new_user_id(self) -> UserId`; `def new_match_id(self) ->
    MatchId`; `def new_session_id(self) -> SessionId`.
  - **Follows:** PY102, Y101 (small interfaces), Y104, Y233. **Avoids:** PZ113.
  - Protocol members have a docstring and no other body, so coverage counts nothing
    that never runs.

- **C009-CREATE-GUEST**: `application/create_guest.py`, `class CreateGuest`.
  - Constructor: `(*, unit_of_work: UnitOfWorkFactory, clock: Clock, ids: IdSource,
    session_lifetime: timedelta = DEFAULT_SESSION_LIFETIME)`.
  - **A021-CREATE-GUEST**: `async def execute(self) -> GuestSession`.

- **C010-RESOLVE-PRINCIPAL**: `application/resolve_principal.py`,
  `class ResolvePrincipal(*, unit_of_work, clock)`.
  - **A022-RESOLVE-PRINCIPAL**: `async def execute(self, session_id: SessionId) ->
    Principal`.

- **C011-START-MATCH**: `application/start_match.py`, `class StartMatch(*, unit_of_work,
  publisher, clock, ids)`, with `AgainstBot`, `HotSeat`, `Opponent` and `NewMatch`
  (M014).
  - **A023-START-MATCH**: `async def execute(self, principal: Principal, request:
    NewMatch) -> MatchSnapshot` (L004).

- **C012-HANDLE-TURN-COMMAND**: `application/handle_turn_command.py`,
  `class HandleTurnCommand(*, unit_of_work, publisher, dice, clock)`.
  - **A024-HANDLE-TURN-COMMAND**: `async def execute(self, principal: Principal,
    command: TurnCommand) -> TurnOutcome` (L005 to L007).

- **C013-GET-MATCH-SNAPSHOT**: `application/get_match_snapshot.py`,
  `class GetMatchSnapshot(*, unit_of_work)`.
  - **A025-GET-MATCH-SNAPSHOT**: `async def execute(self, principal: Principal,
    match_id: MatchId) -> MatchSnapshot`.

- **C014-APPLICATION-API**: `application/__init__.py` re-exports the public names of C002
  to C013 in a sorted `__all__` (PY200, PY201).

- **C015-IN-MEMORY-STORE**: `infrastructure/memory.py`: `InMemoryDatabase` (the committed
  tables; `unit_of_work()`), `InMemoryUnitOfWork` and its three repositories, which read
  their unit of work's staged writes before the committed tables (L001).
  - **A026-IN-MEMORY-DATABASE**: `InMemoryDatabase(*, users: Iterable[User] = ())`;
    `def unit_of_work(self) -> InMemoryUnitOfWork`.

- **C016-DICE-SOURCES**: `infrastructure/dice.py`: `SecureDiceSource()` and
  `SeededDiceSource(seed: int)`.

- **C017-SYSTEM-SOURCES**: `infrastructure/clock.py` (`SystemClock`) and
  `infrastructure/ids.py` (`RandomIdSource`).

- **C018-EVENT-BUS**: `infrastructure/events.py`: `EventListener` (a `Protocol` with
  `async def on_events(self, match_id, events) -> None`) and `LocalEventBus`
  (`add_listener`, `remove_listener`, `publish`), which awaits each listener in the order
  they were added.
  - **Follows:** Y221.

- **C019-COMPOSITION-ROOT**: `main.py`: `RANDOM_BOT_ID`, `built_in_bots(created_at)`,
  `Application` (a frozen dataclass of the five use cases and the bus) and
  **A027-BUILD-APPLICATION** `build_application(*, dice: DiceSource | None = None, clock:
  Clock | None = None, ids: IdSource | None = None) -> Application`. **Follows:** Y103.

- **C020-TEST-SUPPORT**: `backend/server/tests/` helper modules, on pytest's
  `pythonpath`, with names that cannot shadow the engine's: `server_fakes.py` (scripted
  dice, a manual clock, counting ids, a recording publisher, a journal, unit-of-work
  wrappers that journal commits or let a rival commit first), `server_builders.py`
  (users, principals, settings, match states, `run_async`), `server_harness.py` (the use
  cases wired with the fakes, as `main.py` wires them), `server_stores.py` (the store
  backends of the contract suite and the values it round-trips).

**Algorithms**

- **L001-IN-MEMORY-UNIT-OF-WORK**:
  - The database keeps committed tables: users, sessions and match rows by id, each
    match's list of recorded events, and an index of `(match_id, cmd_id)` to the events
    of that command.
  - A unit of work stages added users, sessions and matches, updated matches and appended
    batches. Its reads see its own staged writes first, then the committed tables.
  - `append` checks that the match exists, that `expected_version` equals the last
    `seq` the unit of work sees, and that the `cmd_id` is unused, then stages the events
    numbered `expected_version + 1` onwards.
  - `commit` validates every staged write against the committed tables (ids still free,
    updated matches still there, each batch still starting right after the committed last
    `seq`, its `cmd_id` still unused); on the first failure it drops everything staged and
    raises; otherwise it applies everything and clears the stage. `rollback` and leaving
    the context manager drop whatever is staged.
- **L002-LOAD-MATCH**: get the row (else `MatchNotFoundError`); read the events after its
  snapshot's version; fold them onto the snapshot; the version is the last of their
  `seq`s, or the snapshot's when there are none.
- **L003-ACCESS-RULES**:
  - player: the principal has `Role.PLAYER` (`RoleRequiredError`);
  - human player: also of kind guest or registered (`RoleRequiredError`);
  - participant: the principal's user id holds at least one seat
    (`NotAParticipantError`);
  - reader: a participant, or a principal with `Role.ADMIN` (`NotAParticipantError`);
  - side: the only side held, or, for both, `acting_side(state, action)`, White when that
    is `None` (the engine then refuses by phase).
- **L004-START-MATCH**: require a human player; draw the time and a match id; for a bot
  opponent, load the user and require kind bot; seat the principal on its side (White by
  default) and the bot on the other, or the principal on both; decide `CreateMatch`;
  evolve the one event into the state; add the row with that state at version 1; append
  the event at expected version 0 with no `cmd_id`; commit; publish; return the snapshot.
- **L005-HANDLE-TURN-COMMAND**: require a player; run L006; on `VersionConflictError` or
  `DuplicateCommandError`, run L006 once more.
- **L006-ONE-ATTEMPT**: open a unit of work; load the match (L002); require a participant;
  if `command_events(cmd_id)` is not empty, return the duplicate outcome; if `turn_id` is
  not `TurnId(version)`, raise `StaleTurnError`; resolve the side; decide (L007); fold;
  append with `expected_version=version` and the `cmd_id`; update the row with the new
  state, version and time; commit; then publish the recorded events and return the
  outcome.
- **L007-ACTION-TO-ENGINE**: `RollDice` → `Roll(side, dice.roll())`; `ChoosePlay(p)` →
  `SubmitPlay(side, p)`; `Double` → `OfferDouble(side)`; `AnswerDouble(take)` →
  `TakeDouble(side)` or `DropDouble(side)`; `Resign(level)` →
  `OfferResignation(side, level)`; `AnswerResignation(accept)` →
  `AcceptResignation(side)` or `RejectResignation(side)`; `StartNextGame` → up to 100
  times: `StartGame(opening=dice.roll())`, decide, fold, and stop once the phase has left
  `GAME_OVER`; after 100 tied rolls, raise `RuntimeError` (a broken dice source).

## Data Model

- **M001-USER-KIND-AND-ROLE**: `UserKind`: `GUEST = "guest"`, `REGISTERED =
  "registered"`, `BOT = "bot"`. `Role`: `PLAYER = "player"`, `BOT_OWNER = "bot_owner"`,
  `ADMIN = "admin"`.
- **M002-USER**: `User(id: UserId, kind: UserKind, display_name: str, roles:
  frozenset[Role], created_at: datetime, owner_id: UserId | None = None)`: `owner_id` is a
  bot's owner, `None` for built-in bots and for people.
- **M003-SESSION**: `Session(id: SessionId, user_id: UserId, created_at: datetime,
  expires_at: datetime)`.
  - **V001-SESSION-WINDOW**: `expires_at` is after `created_at` (`ValueError`).
- **M004-PRINCIPAL**: `Principal(user_id: UserId, kind: UserKind, roles: frozenset[Role],
  display_name: str)`: who acts, as the use cases check it.
- **M005-SEATS**: `Seats(white: UserId, black: UserId)`; the same id twice is hot-seat.
- **M006-PLAYER**: `Player(user_id: UserId, display_name: str, kind: UserKind)`: a seat
  as readers see it.
- **M007-MATCH-RECORD**: `MatchRecord(match_id: MatchId, seats: Seats, state: MatchState,
  version: int, created_at: datetime, updated_at: datetime)`: the `matches` row: the seats
  and the latest snapshot, `state` folded up to `version` (the memento).
  - **V002-RECORD-VERSION**: `version` is at least 1 (`ValueError`): a match has at least
    `MatchCreated`.
- **M008-RECORDED-EVENT**: `RecordedEvent(seq: int, event: Event, cmd_id: CmdId | None,
  recorded_at: datetime)`; `seq` counts from 1, gap-free per match; `cmd_id` is `None` for
  `MatchCreated`, which no client command causes.
  - **V003-RECORDED-EVENT-SEQ**: `seq` is at least 1 (`ValueError`).
- **M009-MATCH-SNAPSHOT**: `MatchSnapshot(match_id: MatchId, white: Player, black: Player,
  state: MatchState, version: int)`, with the `turn_id` property.
- **M010-TURN-ACTIONS**: `StartNextGame()`, `RollDice()`, `ChoosePlay(play_id: PlayId)`,
  `Double()`, `AnswerDouble(take: bool)`, `Resign(level: WinLevel)`,
  `AnswerResignation(accept: bool)`; `type TurnAction = StartNextGame | RollDice | …`.
- **M011-TURN-COMMAND**: `TurnCommand(match_id: MatchId, cmd_id: CmdId, turn_id: TurnId,
  action: TurnAction)`.
- **M012-TURN-OUTCOME**: `TurnOutcome(match_id: MatchId, cmd_id: CmdId, events:
  tuple[RecordedEvent, ...], state: MatchState, version: int, duplicate: bool)`, with the
  `turn_id` property; for a duplicate, `events` are those the command recorded first, and
  `state` and `version` are the match's current ones.
- **M013-ERRORS**: `ApplicationError(Exception)` and:
  - `AuthenticationError`: `SessionNotFoundError`, `SessionExpiredError`;
  - `PermissionDeniedError`: `RoleRequiredError`, `NotAParticipantError`;
  - `NotFoundError`: `MatchNotFoundError`, `BotNotFoundError`, `UserNotFoundError`;
  - `StaleTurnError(current: TurnId, received: TurnId)`;
  - `ConflictError`: `VersionConflictError`, `DuplicateCommandError`, `DuplicateIdError`.
- **M014-NEW-MATCH**: `AgainstBot(bot_id: UserId, side: Side = Side.WHITE)` (the side the
  principal plays), `HotSeat()`, `type Opponent = AgainstBot | HotSeat`,
  `NewMatch(settings: MatchSettings, opponent: Opponent)`, `GuestSession(principal:
  Principal, session: Session)`.
- **Immutability.** Every model is frozen, slotted and keyword-only (or an enum); roles
  are frozensets; collections are tuples. **Follows:** PY301, PY319, PY312. **Avoids:**
  PZ213, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-VALUE-OBJECTS**: every value object of M002 to M014 is frozen and slotted;
  `Principal.of`, `has_role` and `is_human`; `Session.is_expired` at the boundary and
  V001; `Seats.holder` and `sides_of` (one side, both, none); `Player.of`; V002;
  `turn_id` properties (F002, F003, E010).
- **U002-ERRORS**: each error's place in M013; `StaleTurnError` carries both turn ids and
  names them in its message (F011).
- **U003-ACCESS**: the rules of L003 over principals of every kind and role, and seats
  held once, twice or not at all; `acting_side` and `side_for` for every action in every
  phase, single seat and hot-seat (F012, E006, E007).
- **U004-CREATE-GUEST**: the user and session are committed together, with the ids and
  times of the sources and the injected lifetime; the principal is a guest player; nothing
  is published (F004).
- **U005-RESOLVE-PRINCIPAL**: a valid session gives its user's principal; unknown,
  dangling and expired sessions raise their errors (F005, E010).
- **U006-START-MATCH**: hot-seat and against the bot, White and Black; the row, the
  snapshot and `MatchCreated` at `seq` 1 are committed and published once; the snapshot
  returned (GAME_OVER, version 1, turn id 1, the players); refusals for a bot or a
  principal without the player role, a missing bot and a user that is not a bot; nothing
  is written when refused (F006, E009).
- **U007-TURN-ACTIONS**: through the use case, each of the seven actions in a state that
  accepts it records the engine's events with consecutive `seq`s and the `cmd_id`,
  returns the new state and version, and publishes once; tied openings are recorded in
  one command (F007, F008, F013, E004).
- **U008-IDEMPOTENCY**: a repeated `cmd_id` gives the original events and
  `duplicate=True`, with no new event, no dice drawn and nothing published, even with a
  stale `turn_id` or another action; the same `cmd_id` in another match is a new command
  (F010, E001, E002).
- **U009-STALE-TURNS**: `turn_id` one behind and one ahead raise `StaleTurnError` before
  any dice are drawn, and change nothing (F011, E003).
- **U010-ENGINE-REFUSALS**: wrong phase, wrong side (one seat, out of turn), unknown play
  id and an unavailable cube raise the engine's errors; nothing is recorded or published;
  a refused roll's dice are discarded; a finished match refuses everything (F009, E005,
  E008, E014).
- **U011-SEATS-AND-ROLES**: non-participants are refused turn commands with valid ids; a
  principal without the player role is refused; hot-seat acts for both sides (F012,
  E006, E007).
- **U012-ORDER-AND-ATOMICITY**: a journal shows the dice drawn, then the commit, then the
  publication; the recording publisher finds the published events already committed; a
  failing commit publishes nothing and leaves no trace (S004, E013).
- **U013-CONFLICT-RETRY**: a rival command committed between the load and the commit makes
  the commit fail; the rerun answers `StaleTurnError`, or the duplicate when the rival
  used the same `cmd_id` (F014, E012).
- **U014-GET-MATCH-SNAPSHOT**: participants and admins read it; others are refused; an
  unknown match; a lagging snapshot folds the newer events (F015, E011).
- **U015-SOURCES**: `SecureDiceSource` rolls every face and only faces; `SeededDiceSource`
  repeats per seed and differs across seeds; `SystemClock` is UTC-aware; `RandomIdSource`
  makes distinct UUID strings and long URL-safe session ids (F021, F022).
- **U016-EVENT-BUS**: listeners receive each publication in order; removed listeners
  receive nothing; publishing without listeners is harmless (F021).
- **U017-COMPOSITION-ROOT**: `build_application()` wires every use case; the Random bot is
  a bot user; a guest starts a match against it and plays the opening through the wired
  use cases; injected sources are used (F023).
- **U018-PACKAGE**: the version, the `py.typed` marker, the engine as the only runtime
  dependency, the public names of `backgammon_server.application` (F001, C014).

**Integration Test Scenarios**

- **I001-REPOSITORY-CONTRACT**: the suite, parametrised over store backends (in-memory
  now): users and sessions (add, get, missing, duplicate ids); match rows (add, get,
  update, missing, duplicate); appends (numbering from 1, continuation, wrong expected
  version, empty batch, unknown match); `events(after=…)`; `cmd_id`s (duplicate in a
  match, free in another, `None` never conflicts, `command_events`); the unit of work
  (own writes visible, others' invisible until commit, rollback by exception and by
  leaving without commit, atomic commit across tables, two writers at one version);
  every event type and states of every phase round-trip unchanged (S007, F016 to F020,
  E012, E015).
- **I002-SCRIPTED-MATCH-AGAINST-THE-BOT**: a guest starts a 3-point match against the
  Random bot user; the test plays the guest's turns with the guest's principal and the
  bot's with the bot's principal, as BG-22 will, with a seeded dice source, a double and
  a take in the first game, and the first legal play otherwise. After every command: the
  snapshot equals the fold of the whole log, the version is the last `seq`, the published
  events are exactly the committed ones, in order. The match ends with a winner at 3
  points or more, and the same seed replays the same log (S001, S003, S004, S006).
- **I003-SCRIPTED-HOT-SEAT-GAME**: a guest plays a 1-point hot-seat match to its end, alone
  (F012, E007).
- **I004-TURN-COMMAND-PROPERTY**: Hypothesis draws sequences of turn commands with fresh,
  repeated and stale ids, any action, from either seat or a stranger; after each, the
  stored log folds to the stored snapshot, refused commands changed nothing, duplicates
  changed nothing, and every committed command was published once, in order (S005,
  F008 to F014).
- **I005-FULL-VALIDATION**: `make check`, `make test-properties`, `make docs`,
  `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass (S008,
  S009).

**Test Data Requirements**

- **T001-PRINCIPALS**: a guest, a registered player, an admin without a seat, a bot owner,
  the Random bot, and a principal without the player role.
- **T002-SETTINGS**: a 1-point match, a 3-point and a 5-point match with the Crawford
  rule, a money game with the Jacoby rule.
- **T003-FAKES**: scripted dice (exact rolls, failing loudly when exhausted), a stepping
  clock, counting ids, a recording publisher, a journal shared by the fakes, and a unit of
  work factory that commits a rival command before the first commit.
- **T004-ROUND-TRIP-VALUES**: one event of each of the 15 types, and states in every
  phase (including a pending resignation after rolling, an owned cube, a Crawford game
  and a finished match), built through the engine.

## Risk Assessment

- **R001-IN-MEMORY-VERSUS-POSTGRESQL**: the fakes could promise more than PostgreSQL will
  give (conflicts at commit rather than at the append, read-your-writes). Impact high
  (M3 rework), probability medium. Mitigation: the contract suite states only the port's
  promises and accepts a conflict raised at the append or at the commit; it opens every
  backend inside the test's event loop, as async SQLAlchemy needs (Q019).
- **R002-PARALLEL-SHARED-FILES**: BG-19 and BG-20 edit the same root files. Impact medium,
  probability high. Mitigation: additive edits only, listed in the plan; `uv.lock` is
  regenerated by `uv lock` after the rebase.
- **R003-TURN-ID-TOO-STRICT**: with the version as turn id, any appended event makes a
  pending command stale, including events no seat caused (later clocks). Impact low: the
  seat receives a new `decision_required` anyway; probability medium. Mitigation: the
  rule is stated in Q005 and in the architecture page.
- **R004-EVENT-AND-STATE-SERIALISATION**: M3 must store every event and state shape.
  Impact medium, probability medium. Mitigation: the contract suite round-trips all 15
  event types and states of every phase (T004).
- **R005-ASYNC-TEST-STYLE**: without a plugin, tests wrap their scenarios. Impact low.
  Mitigation: one decorator, `run_async`; BG-20 or BG-22 may later choose a plugin for
  the whole workspace (Q018).
- **R006-NAME-CLASH**: the engine already exports `MatchId` (the GNU Backgammon Match ID).
  Impact low. Mitigation: the server's `MatchId` lives in
  `backgammon_server.application.ids`; code that needs both imports the engine's under an
  alias (Q017).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that
BG-22, BG-23, BG-24 and M3 can rely on them.

### Q001-PACKAGE-LAYOUT
**Question:** How is `backgammon_server` laid out, and where do its tests' helpers go?

**Decision:** `src/backgammon_server/` holds `main.py`, `application/` (flat modules:
`ids`, `identity`, `matches`, `loading`, `actions`, `access`, `errors`, `ports`, and one
module per use case named after it) and `infrastructure/` (`memory`, `dice`, `clock`,
`ids`, `events`). Tests live in `backend/server/tests/`; their helper modules are named
`server_fakes`, `server_builders`, `server_harness` and `server_stores`, and the folder
is appended to pytest's `pythonpath`. The engine's test helpers are not imported, so
mypy needs no extra search path.

**Rationale:** the ticket names the paths; flat modules keep imports short (Y109) while one
module per use case keeps each reviewable (Y100). Prefixed helper names cannot shadow the
engine's `builders` or `strategies`.

**Impact:** BG-22 adds its session and seats to `application/`; BG-23 adds `api/` and
`infrastructure/settings`.

### Q002-ASYNC-AND-SYNC-PORTS
**Question:** Which ports are async?

**Decision:** the repositories, the unit of work and the publisher are async throughout;
the dice source, the clock and the id source are sync throughout.

**Rationale:** storage and delivery do I/O in M3 (async SQLAlchemy) and M2 (WebSockets);
rolling dice, reading the clock and making ids never do. PZ113 forbids mixing within one
interface, not across interfaces; an async `roll()` would only add `await`s.

**Impact:** M3's adapters implement the same signatures; BG-22 calls the use cases from
its actor's coroutine.

### Q003-UNIT-OF-WORK
**Question:** What is a unit of work, and what does the in-memory one promise?

**Decision:** an async context manager that exposes the three repositories, `commit()` and
`rollback()`. Use cases get a `UnitOfWorkFactory` (`Callable[[], UnitOfWork]`) and open
one unit of work per command. Leaving the block without a commit rolls back. The
in-memory unit of work reads its own staged writes, hides them from others until the
commit, validates them at the commit against the committed data and applies all or none
(L001).

**Rationale:** ADR-004's "one command, one unit of work" maps onto one database
transaction in M3; the in-memory version must have the same semantics, or tests would
pass against a store that cannot fail (Z303).

**Impact:** ADR-009 (M3) implements it over an `AsyncSession`; the contract suite checks
both.

### Q004-MATCH-STORAGE
**Question:** How is a match stored: its row, its log, its snapshot and its commands?

**Decision:** a `MatchRecord` row holds the seats, the latest snapshot (`state`) and the
version it was folded to, and timestamps; it is M2's read model of the match, written in
the same unit of work as the events. The log holds `RecordedEvent`s numbered from 1
without gaps. Each event of a command carries its `cmd_id`; a `cmd_id` labels at most one
append per match. `command_events` returns a command's events for the duplicate answer.
A match's version is the `seq` of its last event; use cases fold the events newer than the
row's snapshot, so a snapshot may lag without changing any answer.

**Rationale:** this mirrors the blueprint's tables (`matches` with settings, players,
version and snapshot; `match_events` unique on `(match_id, seq)` and `(match_id,
cmd_id)`), and keeps the memento honest (ADR-004 item 6). Storing the `cmd_id` with the
events, rather than in a separate table, is enough to answer duplicates; M3 may add a
commands table to back the uniqueness with a plain index.

**Impact:** ADR-009 chooses the columns; the contract suite fixes the behaviour.

### Q005-TURN-ID
**Question:** How is a turn id derived from the match?

**Decision:** the turn id of a decision is the match's version when the decision is
issued: the `seq` of the last event. A command is current exactly when its `turn_id`
equals the version; otherwise `StaleTurnError(current, received)`.

**Rationale:** BG-12 Q003 suggested the log's length. Every accepted command appends at
least one event, so each decision gets a new id, and a late click can never apply to a
decision the seat did not see, including in hot-seat, where one principal holds both
sides and the side check cannot catch it. No counter has to be stored: the version is
already the expected version of the next append.

**Impact:** BG-22 puts `TurnId(version)` in `decision_required` and in the bot's
commands; BG-24 maps `StaleTurnError` to `STALE_TURN`.

### Q006-IDEMPOTENCY
**Question:** What does a repeated `cmd_id` return, and when is it checked?

**Decision:** within one match, a `cmd_id` already recorded returns the events it
recorded, the match's current state and version, and `duplicate=True`; nothing is
written, drawn or published. The check comes after the seat check and before the turn id
check, so a retry whose turn has passed is still a duplicate. The repeat's action and
issuer are not compared.

**Rationale:** ADR-005: "the same `ack` again, marked as a duplicate, and changes
nothing". Checking before the turn id is what makes retries safe: a retry always carries
the old turn id. Comparing payloads would need storing them, and UUIDv7 ids do not collide
between honest clients.

**Impact:** BG-24 answers `ack(duplicate=True)` from the outcome without publishing the
events again.

### Q007-CONFLICTS
**Question:** How are expected-version conflicts detected and answered?

**Decision:** the store raises `VersionConflictError` when an append's expected version is
not the match's version, and `DuplicateCommandError` when its `cmd_id` is taken, at the
append or at the commit. `HandleTurnCommand` runs its unit of work once more on either:
the rerun sees the new version, so it answers with the duplicate or `StaleTurnError`
before it writes anything. A second conflict therefore cannot happen; were a store to
raise one anyway, it would reach the caller.

**Rationale:** the blueprint: "an expected-version conflict or a duplicate `cmd_id` is
caught and answered (retry or duplicate `ack`), never surfaced as a crash". BG-22's single
writer makes conflicts rare; they remain possible with a second writer (another instance,
an admin tool).

**Impact:** callers see `StaleTurnError` or a duplicate, never a raw conflict, unless
writers keep racing.

### Q008-PRINCIPAL-AND-ROLES
**Question:** What is a principal, and which checks do the use cases make?

**Decision:** `Principal(user_id, kind, roles, display_name)`, built from the user. Kinds:
guest, registered, bot. Roles: player, bot owner, admin. Guests and bots get the player
role. Turn commands need the player role and a seat; starting a match needs a human with
the player role; reading a snapshot needs a seat or the admin role. The bot-owner role is
modelled but grants nothing in M2: bot management arrives in M3.

**Rationale:** the blueprint wants the same checks for browser, bot and MCP paths
(FR-205); bots act with their own principal, so they pass the same seat check. Admins
read but never play other people's turns.

**Impact:** BG-22 builds the bot user's principal with `Principal.of(bot_user)`; BG-23
maps `PermissionDeniedError` to 403 and `AuthenticationError` to 401.

### Q009-SIDE-RESOLUTION
**Question:** For which side does a principal act?

**Decision:** a principal holding one seat acts for that side, and the engine refuses it
out of turn. A principal holding both acts for the side the action needs (`acting_side`):
the side on turn for rolls, plays, doubles and resignations, its opponent for answers;
White when no game is in progress, which the engine then refuses by phase.

**Rationale:** hot-seat commands cannot name a side on the wire (ADR-005's messages carry
none), and the engine's side check stays the single authority for single seats.

**Impact:** BG-22's acting-seat computation can reuse `acting_side`.

### Q010-TURN-ACTIONS
**Question:** Which turn actions exist, and how do they map?

**Decision:** seven frozen dataclasses (M010), named to avoid the engine's command names:

| Protocol message (BG-19) | Application action | Engine command |
|---|---|---|
| `ready` | `StartNextGame()` | `StartGame(opening)`, ties drawn again |
| `roll` | `RollDice()` | `Roll(side, dice)` |
| `submit_play` | `ChoosePlay(play_id)` | `SubmitPlay(side, play_id)` |
| `offer_double` | `Double()` | `OfferDouble(side)` |
| `respond_double` | `AnswerDouble(take)` | `TakeDouble(side)` or `DropDouble(side)` |
| `offer_resign` | `Resign(level)` | `OfferResignation(side, level)` |
| `respond_resign` | `AnswerResignation(accept)` | `AcceptResignation(side)` or `RejectResignation(side)` |

`Forfeit` has no action: no message carries it yet.

**Rationale:** the engine's commands need a side and dice that clients never send; the
answers mirror the protocol's boolean fields, which are facts of the answer rather than
flags that change a function (Z205 does not apply).

**Impact:** BG-24 maps messages one to one.

### Q011-OPENING-ROLL
**Question:** Who starts a game, and how are ties handled?

**Decision:** a match is created between games (`GAME_OVER`, no game); `StartNextGame`
starts every game, the first included. It draws opening rolls until one is not a tie and
records them all in one command; after 100 tied rolls it raises `RuntimeError`, since
only a broken dice source can do that. Any participant may send it.

**Rationale:** a tie asks nothing of anyone, so a second round trip would only add latency;
the engine still records every die (BG-12 Q005). Creating the match without rolling keeps
"one command, one unit of work": BG-22 or BG-23 can send `StartNextGame` right after
`StartMatch`.

**Impact:** BG-22 decides who is asked to be ready (both human seats, or the server
itself in bot matches); BG-26 shows a ready button in `GAME_OVER`.

### Q012-DICE-SOURCES
**Question:** Which dice sources exist, and when are dice drawn?

**Decision:** `SecureDiceSource` draws each die with `secrets.randbelow(6)`;
`SeededDiceSource(seed)` derives each die from `random.Random(seed).random()`, the one
sequence Python promises to keep across versions, and carries a `noqa: S311` that says it
is never used for live play. Use cases draw after their own checks (seat, duplicate,
turn id) and before the engine decides; dice of a command the engine refuses are
discarded, never stored or shown.

**Rationale:** ADR-004: unpredictable in production, seeded in tests. Discarded draws
reveal nothing and cost nothing; checking the phase twice to avoid them would duplicate
the engine's table.

**Impact:** BG-22's integration test and BG-30's end-to-end runs can wire
`SeededDiceSource`; production wiring uses `SecureDiceSource`.

### Q013-ERRORS
**Question:** Which errors do the use cases raise, and how do engine errors travel?

**Decision:** application failures raise the `ApplicationError` hierarchy of M013. The
engine's refusals (`IllegalCommandError` and its subclasses, `UnknownPlayError`) pass
through unchanged, after the rollback. Per use case: `CreateGuest` raises nothing of its
own; `ResolvePrincipal` raises `AuthenticationError`s; `StartMatch` raises
`RoleRequiredError` and `BotNotFoundError`; `HandleTurnCommand` raises `RoleRequiredError`,
`MatchNotFoundError`, `NotAParticipantError`, `StaleTurnError` and the engine's errors;
`GetMatchSnapshot` raises `MatchNotFoundError`, `NotAParticipantError` and
`UserNotFoundError` (a seat without a user, which only corrupt data can cause).

**Rationale:** BG-12 Q012 planned for BG-24 to map the engine's precise errors to codes;
wrapping them would hide their types. Grouping application errors under four bases lets
the delivery layer map them coarsely (401, 403, 404, 409) or one by one.

**Impact:** BG-23 and BG-24 own the mapping tables.

### Q014-BOTS-ARE-USERS
**Question:** How is a bot seated?

**Decision:** bots are users of kind bot. The composition root seeds the built-in Random
bot (`RANDOM_BOT_ID = UserId("bot-random")`, display name "Random") into the user
repository; `StartMatch(AgainstBot(bot_id))` checks the user is a bot and seats it. Deciding
for it is BG-22's job, with the bot's own principal.

**Rationale:** the blueprint: guests and bots are users, so seats, history and ratings work
the same for everyone. A fixed id keeps the wiring explicit until M3 stores bots in the
database.

**Impact:** BG-23 maps the request's `random` opponent to `RANDOM_BOT_ID` (passed in by
`main.py`); BG-22 maps bot user ids to agents.

### Q015-SESSIONS
**Question:** What is a session, and how does it end?

**Decision:** a session id is an opaque `secrets.token_urlsafe(32)` string, stored with
its user and a window: created now, expiring after an injected lifetime (30 days by
default). `ResolvePrincipal` treats a session at or past its expiry as expired. Sessions
live in memory in M2; nothing deletes them yet.

**Rationale:** ADR-010's opaque server-side sessions (Decision 10); the clock makes expiry
testable. Hashing stored ids and sign-out are M3 concerns.

**Impact:** BG-23 puts the id in the cookie and sets its `Max-Age` from the same
lifetime.

### Q016-PUBLISHER
**Question:** What does the publisher promise, and what runs in production?

**Decision:** `publish(match_id, events)` is awaited after the commit with the command's
recorded events, never for duplicates or refusals; a failure there does not undo the
command, and a retry with the same `cmd_id` gets the duplicate answer. Production wires
`LocalEventBus`, which awaits its listeners one after the other (an `EventListener` has
`on_events(match_id, events)`).

**Rationale:** ADR-005: events fan out inside the process after the commit. Listeners
receive the match id, so one listener (BG-24's hub) can route to sockets with its own send
queues.

**Impact:** BG-24 registers a listener in `main.py`; listeners must return quickly.

### Q017-ID-TYPES
**Question:** What types do the ids have?

**Decision:** `MatchId`, `UserId`, `SessionId` and `CmdId` are `NewType`s over `str`,
`TurnId` over `int`. User and match ids are UUID4 strings; `cmd_id`s are opaque strings
chosen by clients (UUIDv7, validated by the protocol). The server's `MatchId` is not the
engine's `MatchId`, the GNU Backgammon Match ID; code that needs both imports the engine's
as `GnubgMatchId`.

**Rationale:** strings cross the wire and the database unchanged; `NewType` keeps them
apart for mypy at no runtime cost (PY105). The ticket names `MatchId`.

**Impact:** BG-19 validates formats at the edge.

### Q018-ASYNC-TESTS
**Question:** How are async use cases tested without a plugin?

**Decision:** no new dependency: tests are sync functions whose async body runs with
`asyncio.run`, through `run_async`, a decorator in `server_builders`. Fixtures and
parametrisation work through it, and `filterwarnings = ["error"]` stays green.

**Rationale:** the ticket allows `asyncio.run`; it needs no pytest setting that BG-20 or
BG-22 might set differently, and each test gets a fresh event loop, which async
SQLAlchemy engines also need in M3.

**Impact:** if the workspace later adopts a plugin, the decorator can be removed test by
test.

### Q019-CONTRACT-SUITE
**Question:** How does one suite run against the in-memory store now and PostgreSQL later?

**Decision:** the suite is parametrised over `StoreBackend`s; each has `open()`, an async
context manager that yields a `UnitOfWorkFactory` over a fresh, empty store, created
inside the test's event loop. The tests use the port API only, accept a conflict raised
at the append or at the commit, and round-trip every event type and states of every
phase. M3 adds a PostgreSQL backend (testcontainers) to the list.

**Rationale:** Z303 and blueprint Decision 9: the same tests prove the fakes and the real
adapters.

**Impact:** ADR-009 records the PostgreSQL backend.

### Q020-IMPORT-CONTRACTS
**Question:** Which import contracts enforce the layers?

**Decision:** four contracts after the existing ones:
- forbidden: `backgammon_server.application` may not import `anthropic`,
  `backgammon_protocol`, `fastapi`, `httpx`, `pydantic`, `sqlalchemy`, `starlette` or
  `uvicorn`;
- layers in `backgammon_server`: `main`, then `(api) | infrastructure` (independent; `api`
  optional until BG-23), then `application`;
- protected: only `backgammon_server.main` imports `backgammon_server.infrastructure`;
- forbidden: `backgammon_server.application` may not import `random`, `secrets`, `time` or
  `uuid` itself (`allow_indirect_imports = true`: the AI package whose `Agent` protocol
  BG-22 imports may seed its policies).

**Rationale:** ADR-002 asks for a layers contract and for the composition root to be the
only module that knows every layer; the last contract makes "dice, ids and time come from
ports" structural, as the engine's purity contract does. The framework contract keeps
checking indirect imports: the application must not reach FastAPI or the Anthropic SDK
through another module either.

**Impact:** BG-23 creates `api`, and the optional layer becomes enforced with no edit.

### Q021-COMPOSITION-ROOT
**Question:** What does `main.py` build?

**Decision:** `build_application(*, dice=None, clock=None, ids=None)` creates the
in-memory database seeded with the built-in bots, the event bus and the production
sources (unless others are passed in), then the five use cases, and returns an
`Application`, a frozen dataclass of them and of the bus. Importing `main` has no side
effect.

**Rationale:** wiring by hand (Y103, ADR-002); optional sources let tests and BG-30's
end-to-end stack use seeded dice through the same wiring.

**Impact:** BG-23 builds the FastAPI app from an `Application`; BG-22 adds the agent pool
and sessions.

### Q022-START-MATCH
**Question:** Which seat does the principal take, and what does `StartMatch` return?

**Decision:** against a bot, the principal takes the side it asks for, White by default,
and the bot the other; in hot-seat, the principal takes both. `StartMatch` returns the new
match's `MatchSnapshot` (version 1, `GAME_OVER`, both players).

**Rationale:** colour only labels sides (the board always shows the viewer at the
bottom), and the opening roll decides who moves first. Returning the snapshot gives
BG-23 "the match id and its seats" without a second read.

**Impact:** BG-23's request may add a side later without a change here.

### Q023-READ-MODEL
**Question:** Which read models does a command update?

**Decision:** in M2, the match row (`MatchRecord`): its snapshot, version and update time
change with every command, in the same unit of work as the events. History, ratings and
match lists join that unit of work when their tickets arrive.

**Rationale:** ADR-004 keeps read models in the events' transaction; building ones that
nothing reads yet would be speculative (Z113).

**Impact:** M3's history and M4's ratings extend `HandleTurnCommand`'s unit of work.

### Q024-GUEST-NAMES
**Question:** What is a guest called?

**Decision:** `Guest ` followed by the last four characters of its user id, upper-cased.

**Rationale:** a readable, stable name without another port; the end of a UUID4 is random.

**Impact:** M3 lets players choose a name.

### Q025-PROPERTY-TEST-BUDGET
**Question:** How large is the property test of the turn commands?

**Decision:** a twentieth of the active profile's examples, at least 25 (25 locally, 100
in CI, 5,000 at night), each a sequence of up to 30 commands on a 5-point match between
Alice and the Random bot's user, with a seeded dice source and a stranger who holds no
seat. Three steps in four are what the acting seat would sensibly send; the others are
noise.

**Rationale:** each example runs whole units of work through the engine; scaling with the
profile keeps local runs fast and lets CI and the nightly run push harder, as BG-12's
state machine does.

**Impact:** the measured cost is recorded in the plan.
