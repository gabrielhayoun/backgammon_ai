# Spec: MatchDecider with cube, match rules and stateful tests

**File:** `.knowledge/artifacts/tickets/BG-12/spec.md`
**Task ID:** BG-12
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Add `backgammon_engine.match`, the event-sourced match aggregate of ADR-004. A `MatchDecider` turns commands into events with a pure `decide(state, command)`, and folds events into state with a pure `evolve(state, event)`. Which commands each phase accepts, the events they cause and the phase that follows are one table held as data, `TRANSITIONS`; `decide` checks every command against it, the tests check every decision against it, and the state diagram of the docs is generated from it. The decider plays complete matches: the opening roll, turns that pass when no play is possible, plays chosen by play id among `legal_plays()`, the doubling cube (ownership, a maximum, no cube in the Crawford game), resignations at three levels, scoring with gammons, backgammons and the Jacoby rule, the Crawford and post-Crawford games, the end of a match, money sessions and forfeits. Dice only enter through commands. `MatchState` gains the fields the rules need, and its invariants grow with them. A Hypothesis `RuleBasedStateMachine` plays whole matches through the decider and checks the rules and invariants after every command.
- **Problem.** The server (BG-21, BG-22), the WebSocket channel (BG-24), the bots (BG-20) and the protocol (BG-19) all need one authority on what a seat may do next and what it causes. Without it each would re-implement turn order, the cube and scoring, and nothing would stop impossible transitions such as doubling after rolling or offering the cube in the Crawford game (ADR-004). The log of a match must also be its source of truth: dice recorded before anyone sees them, replays, reconnects and training data all fold the same events.
- **Goals.**
  - A decider that is pure (no I/O, no random generator, no clock), deterministic and exhaustively typed, with precise domain errors the server can map to error codes.
  - One transition table that is the decider's gate, the tests' oracle and the docs' diagram.
  - Every match rule of the PRD (FR-103 to FR-107, FR-109) covered by unit tests, scripted complete matches and a stateful property test, with the engine at 100% branch coverage.
  - The PRD's open question OQ-13 (the default maximum cube) and the ticket's other open points settled and recorded.
  - A bounded, measured increase in CI time.

## Success Criteria

- **S001-PHASES-AND-TABLE**: the six phases `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`, `RESIGN_OFFERED`, `GAME_OVER` and `MATCH_OVER`, with a transition table that lists the commands each phase accepts, the events each causes and the phase that follows (AC 1).
- **S002-DECIDE-AND-EVOLVE**: `decide(state, command)` returns events or raises a domain error; `evolve(state, event)` never checks an event against the rules and never fails on a log that `decide` produced (AC 2, Q013).
- **S003-EVENTS**: the events `MatchCreated`, `GameStarted`, `OpeningRolled`, `DiceRolled`, `PlayMade`, `TurnPassed`, `CubeOffered`, `CubeTaken`, `CubeDropped`, `ResignOffered`, `ResignAccepted`, `ResignRejected`, `GameWon`, `MatchWon` and `MatchForfeited` exist and are the only events (AC 3).
- **S004-INJECTED-DICE**: dice arrive in commands; the decider holds no random generator and no clock, which an import contract enforces (AC 4).
- **S005-LEGAL-PLAYS-ONLY**: `PlayMade` is recorded only for one of `legal_plays()` of the current roll, named by its play id (AC 5).
- **S006-CUBE**: a double is offered before rolling and taken or dropped; ownership passes to the taker; a maximum cube value applies, 64 by default (PRD OQ-13); there is no cube in the Crawford game, and it returns in post-Crawford games; the Jacoby rule applies in money games when enabled (AC 6).
- **S007-RESIGNATIONS**: single, gammon and backgammon resignations are offered on one's own turn and accepted or rejected (AC 7).
- **S008-SCORING**: a game scores the cube value times 1, 2 or 3; a dropped double pays the value before the double; a match ends when a side reaches its length (AC 8).
- **S009-STATEFUL-TEST**: a Hypothesis `RuleBasedStateMachine` drives random valid commands through whole matches, and a property checks that folding the events from the start gives the live state (AC 9).
- **S010-GENERATED-DIAGRAM**: the transition table generates the Mermaid state diagram of the docs, and a test fails when the page and the table disagree (AC 10).
- **S011-COVERAGE-AND-PURITY**: `make test-backend` keeps the engine at 100% branch coverage; the engine still has no runtime dependency and does no I/O (AC 11).
- **S012-DOCUMENTED**: reST docstrings with runnable examples; a game-domain page explains the match flow with the generated diagram and table; the indexes list it; `make docs` passes (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-PHASES-AND-NO-MATCH**: the phases are BG-7's `Phase` enum, unchanged. Before its first event a match does not exist: `decide` and `evolve` take `MatchState | None`, and `None` stands for "no match yet" (Q002).
- **F002-TRANSITION-TABLE**: `TRANSITIONS` is a tuple of `Transition` rows, each a phase (or `None`), a command class, the event classes it causes in order, the phase that follows, and a short case that tells rows of the same phase and command apart. `accepted_commands(phase)` returns the command classes a phase accepts. `decide` refuses every command its phase does not accept, and every result of `decide` matches exactly one row (Q014).
- **F003-COMMANDS**: eleven commands, frozen, slotted, keyword-only dataclasses with a union alias `Command`: `CreateMatch(settings, white, black)`, `StartGame(opening)`, `Roll(side, dice)`, `SubmitPlay(side, play_id)`, `OfferDouble(side)`, `TakeDouble(side)`, `DropDouble(side)`, `OfferResignation(side, level)`, `AcceptResignation(side)`, `RejectResignation(side)` and `Forfeit(side)` (Q003).
- **F004-EVENTS**: the fifteen events of S003, frozen, slotted, keyword-only dataclasses with a union alias `Event` (fields in M003, Q004).
- **F005-DECIDE**: `MatchDecider.decide(state, command)` checks, in this order, the phase against the table (`WrongPhaseError`), the side (`WrongSideError`), then the rules of the command (`UnknownPlayError`, the cube errors), and returns the events the command causes. It reads nothing but its arguments, so the same state and command always give equal events (Q012).
- **F006-EVOLVE**: `MatchDecider.evolve(state, event)` applies one event and returns the next state. It checks no rule: an event is a fact. `MatchCreated` starts a match from any state; every other event needs one. A log that `decide` could not have produced, such as an event before `MatchCreated` or a play that is impossible on the board, fails loudly with an engine error instead of building a wrong state (Q013).
- **F007-FOLD**: `MatchDecider.fold(events, state=None)` folds events onto a state, `None` meaning the start of the match: the whole log from `None`, or the events after a snapshot from that snapshot (ADR-004's memento).
- **F008-CREATE-MATCH**: `CreateMatch` is accepted only before the match exists, and records `MatchCreated` with the settings and the two seats. The match starts in `GAME_OVER`, with no game, no points and no game played yet (Q016).
- **F009-OPENING-ROLL**: `StartGame(opening)` is accepted in `GAME_OVER`; the opening roll's first die is White's and its second Black's. Equal dice are a tie: `OpeningRolled` records them with no opener, nothing else changes, and the next `StartGame` rolls again. Different dice start the next game: `GameStarted` (its number, the score before it and its Crawford status), then `OpeningRolled` with the opener, the side with the higher die, which plays both dice; `TurnPassed` follows if they allow no play (Q005, Q006).
- **F010-TURN-FLOW**: in `TURN_START` the side on turn may roll, double or offer to resign. `Roll(side, dice)` records `DiceRolled`; if the only legal play is the empty play, `TurnPassed` follows and the opponent's turn starts, otherwise the match awaits a play. `SubmitPlay(side, play_id)` in `AWAITING_PLAY` records `PlayMade` with the canonical play, and the turn passes to the opponent unless the game ends. A forced play (a single legal play) is still submitted: only the empty play passes on its own (Q017).
- **F011-PLAY-IDS**: a play id is the index of a play in `legal_plays(board, side, dice)`, which is also its leaf id in the turn's `PlayGraph` (BG-10 Q004). An id outside `0 … n - 1` raises `UnknownPlayError`.
- **F012-DOUBLING**: `OfferDouble(side)` is accepted in `TURN_START` from the side on turn when the cube is available to it: not in the Crawford game (`CrawfordCubeError`), the cube centred or owned by that side (`CubeOwnerError`), and twice its value at most the match's maximum (`CubeLimitError`). It records `CubeOffered`. In `CUBE_OFFERED` the opponent answers: `TakeDouble` records `CubeTaken`, the cube doubles and the taker owns it, and the doubler, still on turn, rolls; `DropDouble` records `CubeDropped`, and the doubler wins the game at the cube's value before the double (Q019).
- **F013-RESIGNATIONS**: `OfferResignation(side, level)` is accepted on one's own turn, in `TURN_START` or `AWAITING_PLAY`, at any level (single, gammon or backgammon). Offered after rolling, the dice stay on the board. In `RESIGN_OFFERED` the opponent answers: `AcceptResignation` records `ResignAccepted` and the resigning side loses the game at the offered level; `RejectResignation` records `ResignRejected` and play resumes where it stopped, in `TURN_START` or, with the same dice, in `AWAITING_PLAY` (Q008).
- **F014-GAME-END**: a game ends when a play bears off the mover's last checker (`PlayMade` then `GameWon` at the level `win_level` finds), when a double is dropped (`CubeDropped` then `GameWon` at single level) or when a resignation is accepted (`ResignAccepted` then `GameWon` at the offered level). `GameWon` adds its points to the winner's score and leads to `GAME_OVER`, or `MatchWon` follows (F017).
- **F015-SCORING**: `win_level(board, winner)` returns `SINGLE` when the loser has borne off a checker, `BACKGAMMON` when it has not and still has a checker on the bar or in the winner's home board, and `GAMMON` otherwise. `game_points(settings, cube, level)` returns the cube's value times the level's multiplier (1, 2 or 3), or times 1 under the Jacoby rule: a money game with the rule enabled, while the cube is centred (Q010).
- **F016-CRAWFORD**: in a match with the Crawford rule and a length of at least 2, the game that starts right after a side first reaches `length - 1` points is the Crawford game, played without the cube; every later game is post-Crawford, with the cube. Money games, matches without the rule and one-point matches have no Crawford game. Each game's status (`CrawfordStatus.NONE`, `CRAWFORD` or `POST_CRAWFORD`) is decided when it starts and recorded in `GameStarted` (Q009).
- **F017-MATCH-END-AND-MONEY**: in a match, `MatchWon` follows `GameWon` when the winner's score reaches the length, and the match is over; points beyond the length are kept. A money session never ends by points: each game settles its points, and the score holds each side's total (Q011).
- **F018-FORFEIT**: `Forfeit(side)` is accepted from either side in every phase but `MATCH_OVER`, and records `MatchForfeited`: the match is over, the opponent is the winner and the score stays as it was (Q011).
- **F019-MATCH-STATE**: `MatchState` gains `game_number`, `crawford`, `resignation` and `winner`, with defaults; its invariants grow (V001 to V007), and the dice invariant allows dice during a resignation offered after rolling (Q008, Q015).
- **F020-DEFAULT-MAX-CUBE**: `DEFAULT_MAX_CUBE = 64`, and `MatchSettings.max_cube` defaults to it (Q007, PRD OQ-13).
- **F021-ERRORS**: `errors.py` gains `IllegalCommandError` (an `EngineError` and a `ValueError`) and its subclasses `WrongPhaseError`, `WrongSideError` and `CubeUnavailableError`, which has `CrawfordCubeError`, `CubeOwnerError` and `CubeLimitError` (Q012).
- **F022-STATE-DIAGRAM**: `state_diagram()` returns the Mermaid `stateDiagram-v2` text of the table: one edge per pair of phases, labelled with the commands (and cases) that lead from one to the other, `[*]` before the first phase and after the phases that accept nothing (Q014).
- **F023-PUBLIC-API**: `backgammon_engine.match` and `backgammon_engine` re-export every public name: the decider, the commands, the events, `SeatId`, the table and its helpers, the scoring functions; the package also re-exports `WinLevel`, `CrawfordStatus`, `DEFAULT_MAX_CUBE` and the new errors (PY201).
- **F024-PURITY-CONTRACT**: an import-linter contract forbids the engine to import `random`, `secrets`, `time`, `datetime` and `uuid`: the rules draw no random number and read no clock (ADR-004, Q018).
- **F025-DOCS-PAGE**: `.knowledge/01-game-domain/05-match-flow.md` explains the match flow. Its state diagram and transition table are generated from `TRANSITIONS` by a test helper that rewrites them, and a test fails when the page drifts. The chapter and master indexes, the vocabulary page and the repository tour point to it (Q020).

**Non-Functional Requirements**

- **N001-PURITY**: the engine imports only the standard library, does no I/O, draws no random number and reads no clock (ADR-002, ADR-004); `lint-imports` (with F024's contract) and `deptry` stay green.
- **N002-IMMUTABILITY-AND-TYPES**: commands, events, rows and states are frozen, slotted dataclasses (PY301, PY319) changed with `dataclasses.replace` (PY312); `SeatId` is a `NewType` (PY105); `WinLevel` and `CrawfordStatus` are enums (PY107); mypy `--strict` passes with no `Any` (PY109, PY118); `decide` and `evolve` dispatch with `match` statements that mypy checks for exhaustiveness.
- **N003-DETERMINISM**: `decide` and `evolve` depend only on their arguments; the same log always folds to an equal state.
- **N004-ACTIONABLE-ERRORS**: every refusal names the command, the phase or the side, and what is allowed instead (PY508, PY513).
- **N005-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples (PY405, Y413).
- **N006-COVERAGE**: the engine stays at 100% branch coverage (Y416).
- **N007-CI-TIME**: the new tests add at most about 10% to the CI backend job (`HYPOTHESIS_PROFILE=ci make test-backend`, 100.5 s on the day before the change), measured back to back with and without them (Q018). Measured with coverage, as CI runs it: pytest took 101.5 s and 102.4 s without the seven new test files, and 110.4 s and 107.5 s with them, about +7 s (+7%); the state machine alone takes 8.1 s (4.0 s without coverage).
- **N008-COST-PER-COMMAND**: a command costs at most one `legal_plays()` call and one `apply_play()` call beyond building small values; `evolve` replays a play with `apply_play` (Q013). No timing is asserted.

**Dependencies**

- **D001-BG-7-VALUE-OBJECTS**: `Phase`, `Score`, `MatchSettings`, `GameState`, `MatchState`, `Cube`, `Dice`, `Side`, `Board`, the variants, the error hierarchy and the Hypothesis profiles (PR #11).
- **D002-BG-8-REFERENCE**: `apply_play` (BG-8 Q007: a corrupt event fails loudly), the builders and strategies (PR #18).
- **D003-BG-9-FAST-GENERATOR**: `legal_plays`, whose order numbers the plays (PR #19).
- **D004-BG-10-PLAY-GRAPH**: `PlayId` and `UnknownPlayError`; play ids equal `legal_plays()` indexes (BG-10 Q004, PR #20, which this branch is stacked on).
- **D005-NO-NEW-TOOLS**: the standard library in the engine (`dataclasses`, `enum`, `typing`, `re`, `collections.abc`); Hypothesis's `RuleBasedStateMachine` and pytest in the tests. Nothing is installed.
- **D006-DOWNSTREAM**: BG-19 maps commands, events and errors to the wire; BG-20's bots answer the same decisions; BG-21's use cases run `decide`, append the events and fold them; BG-22 works out the acting seat from the phase; BG-24 maps the errors to error codes; BG-11's Match ID encodes the state's cube, score, Crawford flag, turn, dice and offers.

**Edge Cases**

- **E001-TIED-OPENING-ROLL**: equal opening dice record `OpeningRolled` with no opener and change nothing; the game starts with the first roll that is not a tie.
- **E002-OPENING-ROLL-WITHOUT-A-PLAY**: in a variant where the opener cannot move, `TurnPassed` follows `OpeningRolled` and the opponent's turn starts.
- **E003-NO-LEGAL-PLAY**: a roll that allows no move (a dance, a blocked position) passes the turn without asking.
- **E004-FORCED-PLAY**: a roll with a single legal play still awaits `SubmitPlay` with play id 0.
- **E005-UNKNOWN-PLAY-ID**: play ids -1 and `n` are refused with `UnknownPlayError`; the state is unchanged.
- **E006-DOUBLE-AFTER-ROLLING**: `OfferDouble` in `AWAITING_PLAY` is a `WrongPhaseError`.
- **E007-CUBE-OWNERSHIP**: with the cube centred either side may double on its turn; once owned, only the owner may redouble; the doubler cannot double again after a take.
- **E008-CUBE-LIMIT**: a cube at the maximum cannot be doubled; `max_cube=1` turns doubling off; a cube may reach the maximum exactly.
- **E009-CRAWFORD-GAMES**: no double in the Crawford game; the cube returns afterwards; a second side reaching `length - 1` later does not make another Crawford game; both sides at `length - 1` play a post-Crawford game.
- **E010-NO-CRAWFORD-GAME**: one-point matches, matches without the rule and money games never have a Crawford game.
- **E011-JACOBY**: in a money game with the rule, a gammon or backgammon counts single while the cube is centred, and fully once it has been turned; without the rule, or in a match, it always counts.
- **E012-DROPPED-DOUBLE**: a drop pays the cube's value before the double, as a single game, whatever the position.
- **E013-RESIGNATION-AFTER-ROLLING**: the dice stay on the board while the offer is pending; a rejection resumes `AWAITING_PLAY` with the same dice; an acceptance clears them.
- **E014-RESIGNATION-LEVELS**: any level may be offered, even one the position could not reach, and re-offered after a rejection.
- **E015-OVERSHOOT**: points beyond the length are kept in the score (a gammon at 4-away in a 5-point match makes 8).
- **E016-MONEY-SESSIONS**: a money session never reaches `MATCH_OVER` by points, however many games are played.
- **E017-FORFEIT-ANYWHERE**: a forfeit before the first game, between games, with dice on the board and during either offer ends the match, clears the dice and the offer, and keeps the score.
- **E018-WRONG-SIDE**: every command with a side is refused from the other side; `Forfeit` is accepted from both.
- **E019-NO-MATCH-YET**: every command but `CreateMatch` is refused before the match exists, and `CreateMatch` is refused once it does.
- **E020-MATCH-OVER**: `MATCH_OVER` accepts no command.
- **E021-CORRUPT-LOG**: `evolve` raises on an event before `MatchCreated`, on an event that needs a game when none is in progress, and on a play the board does not allow.
- **E022-BACKGAMMON-BY-A-HIT**: a play that hits a blot and then bears off the last checker leaves the loser on the bar, which makes a backgammon if the loser has borne off nothing.
- **E023-OTHER-VARIANTS**: test-only variants with 1 to 15 checkers a side follow the same rules, and a game ends when the last checker of the variant is borne off.

**Out of Scope**

- Beavers, raccoons and automatic doubles (ADR-004 item 8, PRD out of scope): new commands, events and rows later.
- Command ids, turn ids and sequence numbers (ADR-005): protocol-level, handled by BG-19, BG-21 and BG-24. The application can take a turn id from the log, for example its length when the decision was issued (Q003).
- Persisting events and snapshots, versioning and upcasting stored events (ADR-009, M3).
- Clocks and timeouts (M6): a timeout is a `Forfeit` the server issues.
- The GNU Backgammon Match ID (BG-11), the wire DTOs and error codes (BG-19, BG-24), seat-to-principal checks (BG-21), the acting seat and `decision_required` (BG-22), bots' cube and resignation answers (BG-20, BG-32).
- Rating changes and abandonment penalties for forfeits (M4).

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves of the import graph upwards: the errors, the state's new vocabulary and invariants, the commands and events, the scoring functions, the transition table and its diagram, then the decider, rule by rule, then the table-driven suites, the scripted matches, the state machine and the docs. Unit tests build real states, mostly by running commands through the decider from `None`, and hand-built states only for positions the opening cannot reach quickly.
- **The decider.** `decide` gates every command with the table, then dispatches on the command with a `match` statement; each handler checks the side, then the rules, and returns a tuple of events. `evolve` dispatches on the event and only applies what the event records. Neither holds state: the class has no attribute, so the same `MatchDecider` serves every match.
- **The opening roll as data.** A tie is recorded and starts nothing; a decisive roll emits `GameStarted` then `OpeningRolled`. `GameStarted` clears the finished game and records the new game's number and Crawford status; `OpeningRolled` sets up the new game. Every prefix of the log therefore folds to a valid state, which replays need (ADR-004 item 7).
- **The table as an oracle.** `decide` uses the table for its phase check, the tests check that every result of `decide` is a row of the table (phase, command, events, next phase), every row has a unit scenario, and the stateful test checks every command it runs against the table.
- **The stateful test.** A `RuleBasedStateMachine` plays match after match with settings drawn from short matches, money sessions and small variants, so that games and matches finish within the step budget. Hypothesis is the dice source: every die is a draw, so a failure replays from its seed and shrinks to simpler dice. A shadow model in the test checks the rules independently: the points of every game, the Crawford sequence, the cube, the end of the match. Invariants run after every command, and the fold property runs whenever a match ends and at teardown.
- **Technology.** Standard library only in the engine. Hypothesis (6.177) and pytest in the tests, already in the lockfile.
- **Integration points.**
  - `backend/engine/src/backgammon_engine/match/` (new): `__init__.py`, `commands.py`, `events.py`, `scoring.py`, `transitions.py`, `decider.py`.
  - `errors.py`, `cube.py`, `state.py`, the package `__init__.py`.
  - `backend/engine/tests/`: `match_builders.py`, `match_flow_page.py` (helpers); `test_match_messages.py`, `test_match_scoring.py`, `test_match_transitions.py`, `test_match_decider.py`, `test_match_scripts.py`, `test_match_machine.py`, `test_match_flow_page.py` (new); `test_errors.py`, `test_state.py`, `test_cube.py`, `test_package.py` (extended).
  - Root `pyproject.toml`: the import-linter contract of F024.
  - `.knowledge/01-game-domain/` and `.knowledge/00-getting-started/02-repository-tour.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the decider lives in the pure engine; the application runs it)
- `ADR-003 - Server-authoritative legal-move graph` (a play is named by its leaf id; the decider records the canonical play)
- `ADR-004 - Event-sourced match decider` (the design this ticket implements: phases, the table, `decide` and `evolve`, dice as events, snapshots as mementos, the events, beavers deferred)
- `ADR-005 - Real-time protocol` (commands carry `cmd_id` and `turn_id` at the protocol level; the engine stays protocol-free)
- No new ADR: the decisions below are local to the engine's match package and are recorded as Q### entries. The extended dice invariant refines BG-7's value object; it does not change ADR-004.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y235-EVENT-SOURCING, Y222-COMMAND-PATTERN, Y225-STATE-PATTERN (the table), Y228-MEMENTO-PATTERN (`fold` from a snapshot), Y103-DEPENDENCY-INJECTION (dice arrive in commands), Y105-OPEN-CLOSED (new rules add rows, commands and events).
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: commands, events, scoring, the table and the decider in their own modules.
  - Y414-PROPERTY-TESTING, Y415-TDD, Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS (scripted matches), Y407-TEST-DATA, Y412-TEST-HELPERS, Y413-DOCTEST, Y416-TEST-COVERAGE, Y315-ASSERTION-MESSAGES.
- **Anti-patterns avoided:**
  - Z108-PRIMITIVE-OBSESSION: levels and Crawford statuses are enums, seats a `NewType`, plays `Play` values.
  - Z113-SPECULATIVE-GENERALITY and Z202-PREMATURE-ABSTRACTION: no turn ids, sequence numbers or serialisation in the engine; no beavers.
  - Z203-MISSING-ABSTRACTION: one table serves the decider, the tests and the docs.
  - Z300-TESTING-IMPLEMENTATION, Z303-OVER-MOCKING, Z306-TESTING-PRIVATE-METHODS: the tests drive the public API with real values.
  - Z305-SLOW-TESTS: the state machine's examples and steps are bounded and measured (Q018).
  - Z308-TEST-CODE-IN-PRODUCTION: the docs updater and the test builders live in the tests folder.
- **Python:**
  - PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS, PY312-DATACLASS-REPLACE, PY105-NEWTYPE, PY107-LITERAL-TYPES (enums), PY108-FINAL, PY127-DEFINE-CONTRACTS-IN-CODE (state invariants), PY302-PURE-FUNCTIONS, PY201-PUBLIC-API, PY400 to PY405.
  - PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS, PY512-VALIDATION-EXCEPTIONS, PY513-ERROR-MESSAGES: the command errors.
  - PY111-TYPE-NARROWING: optional fields are narrowed by one checked helper, never by `cast` (PZ103).
- **Python anti-patterns avoided:** PZ115-DATACLASS-WITH-BEHAVIOR (commands, events and states hold data and invariants; the rules live in the decider), PZ201-GLOBAL-STATE (no random generator; the table is an immutable tuple), PZ103-TYPE-CASTING-WITHOUT-VALIDATION, PZ213-FROZEN-VIOLATION.

## Detailed Component Design

- **C001-ERRORS**: `errors.py`.
  - `IllegalCommandError(EngineError, ValueError)`: a command the match cannot accept in its current state; the command itself is a valid value, as with `IllegalMoveError`.
  - `WrongPhaseError(IllegalCommandError)`: the phase does not accept the command (the table).
  - `WrongSideError(IllegalCommandError)`: the command comes from a side that may not act now.
  - `CubeUnavailableError(IllegalCommandError)`, with `CrawfordCubeError` (the Crawford game), `CubeOwnerError` (the opponent owns the cube) and `CubeLimitError` (the maximum).
  - `UnknownPlayError` (BG-10) is reused for play ids. **Follows:** PY501, PY507. **Avoids:** PY509.

- **C002-STATE-VOCABULARY**: `cube.py` and `state.py`.
  - `DEFAULT_MAX_CUBE: Final = 64` in `cube.py`; `MatchSettings.max_cube` defaults to it.
  - `WinLevel(Enum)`: `SINGLE = "single"`, `GAMMON = "gammon"`, `BACKGAMMON = "backgammon"`, with **A001-WIN-LEVEL-MULTIPLIER**, the `multiplier` property (1, 2, 3).
  - `CrawfordStatus(Enum)`: `NONE = "none"`, `CRAWFORD = "crawford"`, `POST_CRAWFORD = "post_crawford"`.
  - `MatchState` gains `game_number`, `crawford`, `resignation` and `winner` (M004) and checks V001 to V007 in that order, before BG-7's variant and maximum-cube checks.
  - **Follows:** PY107, PY127, PY301. **Avoids:** PZ115.

- **C003-COMMANDS**: `match/commands.py`: `SeatId = NewType("SeatId", str)`, the eleven commands (M001) and `type Command = CreateMatch | StartGame | … | Forfeit`. **Follows:** Y222, PY301, PY105.

- **C004-EVENTS**: `match/events.py`: the fifteen events (M002) and `type Event = MatchCreated | … | MatchForfeited`. **Follows:** Y235, PY301.

- **C005-SCORING**: `match/scoring.py`.
  - **A002-WIN-LEVEL**: `win_level(board: Board, winner: Side) -> WinLevel` (F015).
  - **A003-GAME-POINTS**: `game_points(settings: MatchSettings, cube: Cube, level: WinLevel) -> int` (F015, L006).
  - **Follows:** PY302, Y100.

- **C006-TRANSITIONS**: `match/transitions.py`.
  - `Transition` (M003) and `TRANSITIONS: Final[tuple[Transition, ...]]`, the 24 rows of L001.
  - **A004-ACCEPTED-COMMANDS**: `accepted_commands(phase: Phase | None) -> frozenset[type[Command]]`.
  - **A005-COMMAND-NAME**: `command_name(command: type[Command]) -> str`, the class name in snake case (`OfferDouble` gives `offer_double`).
  - **A006-STATE-DIAGRAM**: `state_diagram() -> str` (L007).
  - **Follows:** Y225, Y203 (one source), PY302. **Avoids:** Z203.

- **C007-DECIDER**: `match/decider.py`, `class MatchDecider` with `__slots__ = ()`.
  - **A007-DECIDE**: `decide(self, state: MatchState | None, command: Command) -> tuple[Event, ...]` (L002 to L005).
  - **A008-EVOLVE**: `evolve(self, state: MatchState | None, event: Event) -> MatchState` (L008).
  - **A009-FOLD**: `fold(self, events: Iterable[Event], state: MatchState | None = None) -> MatchState | None`, overloaded so that folding onto a `MatchState` returns a `MatchState`.
  - Private helpers: the side check, the cube check, the next Crawford status, the game's end, and one narrowing helper that raises `InvalidStateError` when an optional field the phase guarantees is missing (Q013).
  - Errors: those of C001, `UnknownPlayError`, and `InvalidStateError` or `IllegalMoveError` from `evolve` on a corrupt log.
  - **Follows:** Y222, Y235, PY302, PY111. **Avoids:** PZ115, PZ201, PZ103.

- **C008-PUBLIC-API**: `match/__init__.py` re-exports C003 to C007 with a docstring and a doctest; `backgammon_engine/__init__.py` re-exports them, the new state vocabulary and errors in its sorted `__all__`. Module graph, acyclic (Z101): `match.commands` imports `dice`, `side`, `state` and `movegen.graph`; `match.events` imports `dice`, `play`, `side`, `state` and `match.commands`; `match.scoring` imports `board`, `cube`, `points`, `side` and `state`; `match.transitions` imports `state`, `match.commands` and `match.events`; `match.decider` imports all of them plus `board`, `cube`, `errors`, `points` and `movegen`.

- **C009-TEST-SUPPORT**: `backend/engine/tests/match_builders.py`: settings and seats used by the tests, the test-only variants (T002), `run()` (apply commands through the decider), `submit()` (the play id of a play written in notation), `game_on()` and `with_cube()` (hand-built states), a `ScriptedDice` source, `row_of()` (the one row a decision followed), `plausible()` (a command of each kind from the side that would send it), one state per phase and one scenario per row of the table (T003). `backend/engine/tests/match_flow_page.py`: renders the table as Markdown and rewrites the page's generated sections (L009).

- **C010-DOCS**: the new page, its indexes, the vocabulary page (phases, invariants, errors, the decider) and the repository tour.

**Algorithms**

- **L001-TRANSITION-ROWS**: the table, in order (phase: command → events → next phase, case):
  1. no match: `create_match` → `MatchCreated` → `GAME_OVER`.
  2. `GAME_OVER`: `start_game` → `OpeningRolled` → `GAME_OVER` (the opening dice tie).
  3. `GAME_OVER`: `start_game` → `GameStarted`, `OpeningRolled` → `AWAITING_PLAY`.
  4. `GAME_OVER`: `start_game` → `GameStarted`, `OpeningRolled`, `TurnPassed` → `TURN_START` (the opener cannot move).
  5. `GAME_OVER`: `forfeit` → `MatchForfeited` → `MATCH_OVER`.
  6. `TURN_START`: `roll` → `DiceRolled` → `AWAITING_PLAY`.
  7. `TURN_START`: `roll` → `DiceRolled`, `TurnPassed` → `TURN_START` (no legal play).
  8. `TURN_START`: `offer_double` → `CubeOffered` → `CUBE_OFFERED`.
  9. `TURN_START`: `offer_resignation` → `ResignOffered` → `RESIGN_OFFERED`.
  10. `TURN_START`: `forfeit` → `MatchForfeited` → `MATCH_OVER`.
  11. `AWAITING_PLAY`: `submit_play` → `PlayMade` → `TURN_START`.
  12. `AWAITING_PLAY`: `submit_play` → `PlayMade`, `GameWon` → `GAME_OVER` (the last checker is borne off).
  13. `AWAITING_PLAY`: `submit_play` → `PlayMade`, `GameWon`, `MatchWon` → `MATCH_OVER` (the match is won).
  14. `AWAITING_PLAY`: `offer_resignation` → `ResignOffered` → `RESIGN_OFFERED`.
  15. `AWAITING_PLAY`: `forfeit` → `MatchForfeited` → `MATCH_OVER`.
  16. `CUBE_OFFERED`: `take_double` → `CubeTaken` → `TURN_START`.
  17. `CUBE_OFFERED`: `drop_double` → `CubeDropped`, `GameWon` → `GAME_OVER`.
  18. `CUBE_OFFERED`: `drop_double` → `CubeDropped`, `GameWon`, `MatchWon` → `MATCH_OVER` (the match is won).
  19. `CUBE_OFFERED`: `forfeit` → `MatchForfeited` → `MATCH_OVER`.
  20. `RESIGN_OFFERED`: `accept_resignation` → `ResignAccepted`, `GameWon` → `GAME_OVER`.
  21. `RESIGN_OFFERED`: `accept_resignation` → `ResignAccepted`, `GameWon`, `MatchWon` → `MATCH_OVER` (the match is won).
  22. `RESIGN_OFFERED`: `reject_resignation` → `ResignRejected` → `TURN_START` (offered before rolling).
  23. `RESIGN_OFFERED`: `reject_resignation` → `ResignRejected` → `AWAITING_PLAY` (offered after rolling).
  24. `RESIGN_OFFERED`: `forfeit` → `MatchForfeited` → `MATCH_OVER`.
  - `MATCH_OVER` accepts nothing.
- **L002-DECIDE-GATE**: `phase` is `None` without a state; if `type(command)` is not in `accepted_commands(phase)`, raise `WrongPhaseError` naming the command, the phase and the commands it accepts. `CreateMatch` then returns `MatchCreated`; every other command is dispatched to its handler with the state, narrowed to a `MatchState`.
- **L003-OPENING**: `StartGame(opening)`: if the dice are equal, return `OpeningRolled(dice, opener=None)`. Otherwise the opener is White when the first die is higher, else Black; return `GameStarted(number=game_number + 1, score, crawford=L004)`, `OpeningRolled(dice, opener)`, and `TurnPassed(opener)` when `legal_plays(start board, opener, dice)` is only the empty play.
- **L004-NEXT-CRAWFORD-STATUS**: `NONE` when the rule is off, in a money game or in a one-point match; `POST_CRAWFORD` once a game has been the Crawford game or post-Crawford (the previous status is not `NONE`); `CRAWFORD` when a side has `length - 1` points; `NONE` otherwise.
- **L005-HANDLERS**:
  - `Roll`: the side on turn; `DiceRolled`, plus `TurnPassed` when the only legal play is the empty play.
  - `SubmitPlay`: the side on turn; the play id must index `legal_plays(board, side, dice)`; `PlayMade` with that play; when the mover's borne-off count after `apply_play` reaches the variant's checkers, L010.
  - `OfferDouble`: the side on turn; not the Crawford game, then the owner, then the maximum; `CubeOffered`.
  - `TakeDouble` and `DropDouble`: the opponent of the side on turn; `CubeTaken`, or `CubeDropped` and L010 with the doubler, `SINGLE` and the cube before the double.
  - `OfferResignation`: the side on turn; `ResignOffered`.
  - `AcceptResignation` and `RejectResignation`: the opponent of the side on turn; `ResignAccepted` and L010 with the accepting side and the offered level, or `ResignRejected`.
  - `Forfeit`: either side; `MatchForfeited`.
- **L006-POINTS**: `cube.value` if the settings use the Jacoby rule and the cube is centred, else `cube.value * level.multiplier`.
- **L007-STATE-DIAGRAM**: `stateDiagram-v2`; for every pair of source and target in order of first appearance, one line `SOURCE --> TARGET: labels`, where `None` is `[*]` and the labels of the pair's rows (`command` or `command (case)`) are joined with ` or `; then `PHASE --> [*]` for every phase that accepts no command. Lines are indented by four spaces.
- **L008-EVOLVE**: `MatchCreated` gives `MatchState(settings, GAME_OVER)`; every other event needs a state (else `InvalidStateError`), and:
  - `GameStarted`: `GAME_OVER`, no game, the event's number and Crawford status.
  - `OpeningRolled`: nothing on a tie; otherwise a game on the variant's start board, the opener on turn, a centred cube and the opening dice, `AWAITING_PLAY`.
  - `DiceRolled`: the dice, `AWAITING_PLAY`. `TurnPassed`: no dice, the opponent on turn, `TURN_START`.
  - `PlayMade`: the board after `apply_play`, no dice, the opponent on turn, `TURN_START`.
  - `CubeOffered`: `CUBE_OFFERED`. `CubeTaken`: the cube at twice its value, owned by the taker, `TURN_START`. `CubeDropped`: `GAME_OVER`.
  - `ResignOffered`: the level, `RESIGN_OFFERED`. `ResignAccepted`: no level, no dice, `GAME_OVER`. `ResignRejected`: no level; `AWAITING_PLAY` if the game has dice, else `TURN_START`.
  - `GameWon`: the points added to the winner's score, `GAME_OVER`. `MatchWon`: the winner, `MATCH_OVER`. `MatchForfeited`: the forfeiting side's opponent as winner, no level, no dice, `MATCH_OVER`.
- **L009-DOCS-SYNC** (tests): the page holds a ` ```mermaid ` block that starts with `stateDiagram-v2` and a Markdown table whose header is `| Phase | Command | Events | Next phase |`; the helper renders both from `TRANSITIONS` (`state_diagram()` and one table row per transition) and replaces them in the page; the test compares the page with a fresh rendering.
- **L010-GAME-WON**: `points = game_points(settings, cube, level)`; `GameWon(winner, level, points)`; in a match, `MatchWon(winner)` as well when `score.of(winner) + points >= length`.

## Data Model

- **M001-COMMANDS** (frozen, slotted, keyword-only):
  - `CreateMatch(settings: MatchSettings, white: SeatId, black: SeatId)`.
  - `StartGame(opening: Dice)`: the opening roll, White's die first and Black's second.
  - `Roll(side: Side, dice: Dice)`; `SubmitPlay(side: Side, play_id: PlayId)`.
  - `OfferDouble(side: Side)`, `TakeDouble(side: Side)`, `DropDouble(side: Side)`.
  - `OfferResignation(side: Side, level: WinLevel)`, `AcceptResignation(side: Side)`, `RejectResignation(side: Side)`.
  - `Forfeit(side: Side)`.
- **M002-EVENTS** (frozen, slotted, keyword-only):
  - `MatchCreated(settings: MatchSettings, white: SeatId, black: SeatId)`.
  - `GameStarted(number: int, score: Score, crawford: CrawfordStatus)`: the score before the game.
  - `OpeningRolled(dice: Dice, opener: Side | None)`: White's die first; `opener` is `None` on a tie.
  - `DiceRolled(side: Side, dice: Dice)`; `TurnPassed(side: Side)`: the side whose turn ended without a play.
  - `PlayMade(side: Side, play: Play)`: the canonical play.
  - `CubeOffered(side: Side)`, `CubeTaken(side: Side)`, `CubeDropped(side: Side)`: the doubler, the taker, the side that drops.
  - `ResignOffered(side: Side, level: WinLevel)`, `ResignAccepted(side: Side)`, `ResignRejected(side: Side)`: the resigning side, then the side that answers.
  - `GameWon(winner: Side, level: WinLevel, points: int)`; `MatchWon(winner: Side)`; `MatchForfeited(side: Side)`: the side that forfeits.
- **M003-TRANSITION**: `Transition(phase: Phase | None, command: type[Command], events: tuple[type[Event], ...], next_phase: Phase, case: str = "")`, frozen, slotted, keyword-only.
- **M004-MATCH-STATE-FIELDS**: `MatchState(settings, phase, score=Score(), game=None, game_number=0, crawford=CrawfordStatus.NONE, resignation: WinLevel | None = None, winner: Side | None = None)`:
  - `game_number`: the number of the game in progress, or of the last one; 0 before the first game.
  - `crawford`: the Crawford status of that game.
  - `resignation`: the level offered while a resignation is pending.
  - `winner`: the side that won the match, once it is over.
  - `game` is now `None` before the first game and, within one command, between `GameStarted` and the opening roll that sets the new game up.
- **Validation rules** (checked by `MatchState` in this order, then BG-7's variant and maximum-cube rules):
  - **V001-DICE-PHASE**: the game has dice in `AWAITING_PLAY`, and may keep them in `RESIGN_OFFERED`; no other phase has dice (`DicePhaseError`).
  - **V002-GAME-IN-PROGRESS**: `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED` and `RESIGN_OFFERED` have a game (`InvalidStateError`).
  - **V003-PENDING-RESIGNATION**: a resignation level is recorded exactly in `RESIGN_OFFERED` (`InvalidStateError`).
  - **V004-MATCH-WINNER**: a winner is recorded exactly in `MATCH_OVER` (`InvalidStateError`).
  - **V005-GAME-NUMBER**: `game_number` is not negative, and at least 1 when there is a game (`InvalidStateError`).
  - **V006-CRAWFORD-NEEDS-THE-RULE**: a Crawford or post-Crawford status needs a match with the Crawford rule (`InvalidStateError`).
  - **V007-NO-CUBE-IN-THE-CRAWFORD-GAME**: during the Crawford game, the cube stays centred at 1 (`InvalidStateError`).
- **M005-ENUMS**: `WinLevel` and `CrawfordStatus` (C002), lower-case string values like `Side` and `Phase`.
- **Immutability.** Every model is frozen and slotted (or an enum); fields are enums, ints, value objects or tuples; the table is a tuple of frozen rows. **Follows:** PY301, PY319, PY312. **Avoids:** PZ213, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ERRORS**: the new errors' places in the hierarchy: all are `EngineError`s and `ValueError`s, not `InvalidValueError`s; the cube errors are `CubeUnavailableError`s (F021).
- **U002-WIN-LEVEL-AND-MULTIPLIER**: `WinLevel.multiplier` is 1, 2, 3; `CrawfordStatus` and `WinLevel` values; `DEFAULT_MAX_CUBE` and the settings' default (F015, F020).
- **U003-MATCH-STATE-INVARIANTS**: one parametrised case per rule V001 to V007, accepted and refused, including dice during a resignation offered after rolling; BG-7's dice-phase tests updated (F019).
- **U004-WIN-LEVEL-TABLE**: `win_level` for single (one checker off), gammon (none off), backgammon (on the bar; in the winner's home board, each of its six points), not a backgammon from the loser's own home board, for both winners and for a small variant (F015, E022, E023).
- **U005-POINTS-TABLE**: `game_points` over levels × cube values × match, money and money with Jacoby, centred and owned cubes (F015, E011).
- **U006-TABLE-STRUCTURE**: 24 rows; every phase but `MATCH_OVER` accepts `forfeit`; `MATCH_OVER` accepts nothing; rows with the same phase and command differ in their case; every command class and every event class appears in the table; `command_name` (F002, F022).
- **U007-STATE-DIAGRAM**: `state_diagram()` for the table: the start and end edges, merged labels, self-loops, one line per pair (F022).
- **U008-PHASE-COMMAND-MATRIX**: every state of T003 (no match, each phase, including both kinds of resignation offer) against every command class: the commands the table accepts succeed, the others raise `WrongPhaseError` naming the command and the phase (F002, F005, E006, E019, E020).
- **U009-EVERY-ROW**: each of the 24 rows has a scenario (T003) whose `decide` gives exactly the row's events and whose fold gives the row's next phase; the scenarios cover every row (F002).
- **U010-CREATE-AND-OPENING**: a new match; ties (twice in a row), each side winning the opening and playing both dice, game numbers, the score in `GameStarted`, the variant whose opening cannot be played (F008, F009, E001, E002).
- **U011-TURNS-AND-PLAYS**: roll and play; a dance passes the turn; a forced play is awaited; every play id of a roll is accepted and records its canonical play; ids -1 and `n` raise `UnknownPlayError`; the wrong side raises `WrongSideError` for each command (F010, F011, E003, E004, E005, E018).
- **U012-DOUBLING**: either side doubles a centred cube; take (value and owner, the doubler rolls next); drop (the doubler scores the value before the double); redouble by the owner; `CubeOwnerError` for the other side and for the doubler after a take; `CubeLimitError` at the maximum and with `max_cube=1`; a double reaching the maximum exactly; no double after rolling (F012, E006, E007, E008, E012).
- **U013-RESIGNATIONS**: each level accepted, with its points (cube 1 and 2, Jacoby); rejection before and after rolling (same dice); re-offer after a rejection; the resigning side cannot answer its own offer; no offer on the opponent's turn or during a cube offer (F013, E013, E014).
- **U014-GAME-ENDS-AND-SCORING**: bear-off wins at each level, a backgammon made by a hit, the points with the cube, `MatchWon` at the length and beyond it (F014, F015, F017, E015, E022).
- **U015-CRAWFORD**: in a 5-point match, the game after 4 points is the Crawford game (no double: `CrawfordCubeError`), the next one post-Crawford (double accepted); the trailer reaching 4 later starts no second Crawford game; no Crawford game in one-point matches, without the rule, or in money games; the state's invariants (F016, E009, E010).
- **U016-MONEY-AND-FORFEITS**: a money session plays on after any score; forfeits from every phase keep the score, set the winner and clear dice and offers (F017, F018, E016, E017).
- **U017-EVOLVE-AND-FOLD**: folding a log from `None` and from a snapshot give the same state; `evolve` raises on an event before `MatchCreated`, on an event that needs a game before any game, and on a play the board does not allow; `decide` is deterministic and the decider holds no attribute (F006, F007, N003, E021).
- **U018-PUBLIC-API**: the new names are exported from `backgammon_engine.match` and `backgammon_engine`; commands, events and rows are frozen and slotted; the doctests run (F023, N005).

**Property Test Scenarios** (Hypothesis)

- **U019-STATE-MACHINE**: a `RuleBasedStateMachine` (Q018). Each step creates a match when there is none or the last one is over (settings drawn from 1- to 5-point matches with and without the Crawford rule, and money sessions with and without the Jacoby rule; a maximum cube of 1, 2, 4, 8 or 64; standard backgammon or a small variant), or runs one valid command drawn for the current phase, with dice drawn by Hypothesis. After every command it checks:
  - the command's phase, class, event classes and next phase form a row of the table;
  - the shadow model's expectations: opening rolls and openers, game numbers and Crawford statuses, the canonical play of each play id, when a turn passes, the points of every game (from the board for a bear-off, the cube before the double for a drop, the offered level for a resignation, with the Jacoby rule), `MatchWon` exactly when a side reaches the length, forfeits;
  - the invariants: scores never decrease; the cube is a power of two within the maximum and centred at 1 in the Crawford game; dice are present exactly in `AWAITING_PLAY` or in `RESIGN_OFFERED` after rolling; a match is over exactly when a side has reached its length or someone forfeited, and a money session only by forfeit;
  - the refusals: every command the phase does not accept raises `WrongPhaseError`; the wrong side raises `WrongSideError`; play ids -1 and `n` raise `UnknownPlayError`; an unavailable cube raises its `CubeUnavailableError`;
  - when a match ends, and at teardown, folding its whole log from `None`, and from a snapshot halfway through, gives the live state (S009).

**Integration Test Scenarios**

- **I001-SCRIPTED-MATCHES**: complete matches with scripted dice, replayed through the decider and checked event by event and at the end: a 3-point match with the Crawford rule on a small variant (a tie, a gammon, the Crawford game with a refused double, a post-Crawford double and take, a match won beyond its length); a 1-point match on the standard board ending by resignations (one rejected after rolling, one accepted); a money session with the Jacoby rule (a gammon counted single, a turned cube and a gammon counted double, a forfeit). Each log folds from `None` to the final state (S002, S006, S007, S008).
- **I002-DOCS-PAGE**: the page's generated diagram and table equal a fresh rendering of the table (S010).
- **I003-BACKEND-GATES**: `make test-backend` passes with 100% engine branch coverage; `HYPOTHESIS_PROFILE=ci make test-backend` is timed with and without the new test files, back to back (S011, N007).
- **I004-DOCS-BUILD**: `make docs` renders the new page and the API pages of the `match` modules with warnings as errors (S012).
- **I005-FULL-CHECK**: `make check`, `make docs`, `make bench` and `uv run pre-commit run --files <changed files>` pass.

**Test Data Requirements**

- **T001-SETTINGS-AND-SEATS**: a 5-point match with the Crawford rule, a 3-point match, a 1-point match, a match without the rule, money sessions with and without the Jacoby rule, maximum cubes 1, 2 and 64; seats `alice` and `bob`.
- **T002-TEST-VARIANTS**: `SPRINT`, two checkers a side on the 2-point (games of one or two rolls); `RUNNERS`, one checker a side on the 6-point and one on the 1-point; `CLOSED`, two checkers a side on the bar and two on each home point, so that no checker can ever enter (an opening roll without a play). None is registered.
- **T003-STATES-AND-SCENARIOS**: one real state per phase (two for `RESIGN_OFFERED`, before and after rolling), reached by commands from `None`; one scenario (state and command) per row of the table; hand-built positions for dances, bear-off wins at each level and a backgammon by a hit.
- **T004-STRATEGIES**: match settings (T001's kinds, drawn), small variants with 1 to 4 checkers a side on any points, and the valid commands of a state with weights per phase (mostly rolls and plays, sometimes a double or a resignation, rarely a forfeit).

## Risk Assessment

- **R001-RULE-GAPS**: a rule could be implemented wrongly in both the decider and the tests. Impact high (every match), probability medium. Mitigation: the shadow model states the rules differently from the decider (the Crawford game as "the first game that starts with a side at `length - 1`", points from the board); scripted matches are worked out by hand; the PRD's rules are listed in the docs page with their tests.
- **R002-CI-TIME**: whole matches take many steps. Impact medium, probability high. Mitigation: small variants and short matches, examples scaled from the profile, steps bounded, the cost measured with coverage as CI runs it (Q018).
- **R003-STATE-SHAPE-LOCK-IN**: BG-11, BG-19 and BG-21 build on the state and the events; stored events are hard to change (ADR-004's negative consequence). Impact medium, probability medium. Mitigation: minimal events, fields with defaults, decisions recorded (Q002 to Q016); events are not persisted before M3, so their shape can still change with ADR-009.
- **R004-OPENING-ROLL-SEMANTICS**: recording ties before `GameStarted` may surprise readers of the log. Impact low, probability medium. Mitigation: documented (Q005, the docs page); `OpeningRolled.opener` makes ties explicit.
- **R005-DIAGRAM-RENDERING**: the generated Mermaid cannot be rendered in tests. Impact low, probability low. Mitigation: plain `stateDiagram-v2` syntax (states, `[*]`, labelled transitions, no special characters in labels), merged labels so no two edges share endpoints; read the rendered page once (manual).
- **R006-BG-7-TEST-CHANGES**: the stronger invariants change BG-7's edge case E011 ("a match without a game is valid in every phase but `AWAITING_PLAY`") and its dice tests. Impact low. Mitigation: the tests are rewritten to the new rules in the same step, and the vocabulary page is updated (Q015).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-11, BG-19 to BG-24 and the AI tickets can rely on them.

### Q001-MODULE-LAYOUT
**Question:** Where do the decider, its commands, events, table and scoring live, and where do the new value types go?

**Decision:** `backgammon_engine/match/`: `commands.py`, `events.py`, `scoring.py`, `transitions.py` and `decider.py`, re-exported by `match/__init__.py` and the package. `WinLevel` and `CrawfordStatus` go in `state.py`, `DEFAULT_MAX_CUBE` in `cube.py`, and the new errors in `errors.py`.

**Rationale:** the ticket names `match/`; one concept per module keeps each short (Y100, Y107). `MatchState` holds a level and a Crawford status, so their types must sit below it in the import graph, next to `Phase`. The engine has one error hierarchy (BG-7 Q009), which BG-7 reserved for "BG-12's command errors".

**Impact:** BG-19's mappers import everything from `backgammon_engine` or `backgammon_engine.match`.

### Q002-NO-MATCH-YET
**Question:** `decide` needs a state, but before `MatchCreated` there is no match. How is the start represented?

**Decision:** `decide` and `evolve` take `MatchState | None`, and `None` is the state before any event. The table has a row for it (`create_match`); `evolve(None, MatchCreated)` builds the first state; `fold(events)` starts from `None`.

**Rationale:** this keeps creation a command like any other (ADR-004: events come only from `decide`) without a placeholder `MatchState` with invented settings. The decider narrows the state once, after the table's check, through a helper that would raise `InvalidStateError` if the table ever let another command through.

**Impact:** BG-21's "start a match" use case calls `decide(None, CreateMatch(...))`. Callers that fold a log from a snapshot get a `MatchState` back (overloads of `fold`).

### Q003-COMMANDS
**Question:** Which commands, with which fields, and how do they relate to the protocol's messages?

**Decision:** eleven commands (M001). In-game commands carry the acting `side`; `CreateMatch` and `StartGame` carry none, since they act on the match; `Forfeit` names the side that forfeits. Answers are separate commands (`TakeDouble`, `DropDouble`, `AcceptResignation`, `RejectResignation`). Command ids and turn ids stay in the protocol (ADR-005); the application can derive a turn id from the log, for example its length when the decision was issued.

**Rationale:** the side is the engine's notion of a seat, which `decide` checks ("the phase, the seat and the rules", ADR-004); principals belong to the application (BG-21). One command per answer gives the table one row per outcome, as ADR-004's own excerpt does. The protocol maps its messages one to one: `ready` → `StartGame` (the session draws the opening roll), `roll` → `Roll`, `submit_play` → `SubmitPlay`, `offer_double` → `OfferDouble`, `respond_double` → `TakeDouble` or `DropDouble`, `offer_resign` → `OfferResignation`, `respond_resign` → `AcceptResignation` or `RejectResignation`; REST's "start a match" → `CreateMatch`; an abandon or a timeout → `Forfeit`.

**Impact:** BG-19 and BG-22 implement the mapping; the docs page lists it.

### Q004-EVENTS
**Question:** What does each event record?

**Decision:** the fields of M002: the facts each transition needs, and no more. `PlayMade` records the canonical play, not the play id; `GameWon` records the winner, the level and the points; `OpeningRolled` records the opener; `MatchForfeited` records the side that forfeits. Sequence numbers are assigned by the store, not by the engine.

**Rationale:** ADR-004 lists what each event records. The play id only means something within one turn's graph, while the play is the fact replays and training need (BG-10 AC 5). Recording the level and the points lets readers of the log show "a gammon, 1 point under the Jacoby rule" without the rules. Recording the opener means `evolve` applies the opening rule's outcome instead of deciding it again.

**Impact:** BG-19's event DTOs mirror these fields.

### Q005-OPENING-ROLL
**Question:** How is the opening roll modelled, ties included, within the six phases?

**Decision:** `StartGame(opening: Dice)` in `GAME_OVER` carries both opening dice, White's first. A tie records `OpeningRolled(dice, opener=None)` and nothing else: the match stays in `GAME_OVER`, and the next `StartGame` rolls again. A decisive roll records `GameStarted` and `OpeningRolled(dice, opener)`, and the opener plays both dice from `AWAITING_PLAY` (or the turn passes, L003).

**Rationale:** "each side rolls one die, ties re-roll, the higher die moves first using both dice" stays a rule of the engine rather than a loop in the application, and every die drawn is in the log, ties included. Ties come before `GameStarted` because a tie starts nothing: the game starts when a side wins the opening roll, so no phase is needed for "a game whose first player is unknown", and ADR-004's six phases stay as they are. The opening roll needs no seat: the session draws it when the players are ready.

**Impact:** BG-22 sends `StartGame` again while the phase stays `GAME_OVER` after a tie; the docs page shows a log with a tie.

### Q006-GAME-START-STATE
**Question:** Between `GameStarted` and the decisive `OpeningRolled`, what state does a replay see?

**Decision:** `GameStarted` clears the finished game and records the new game's number and Crawford status; `OpeningRolled` sets the new game up. In between, the match is in `GAME_OVER` with no game.

**Rationale:** ADR-004 lets replays fold the log up to any event, so every prefix must fold to a valid state; `GameState` needs a side on turn, which only the opening roll gives. The intermediate state lives only inside one command's events, never as a decision point.

**Impact:** `MatchState.game` is `None` before the first game and in that intermediate state (M004).

### Q007-DEFAULT-MAX-CUBE
**Question:** PRD OQ-13: what is the default maximum cube value?

**Decision:** 64, as `DEFAULT_MAX_CUBE`, the default of `MatchSettings.max_cube`.

**Rationale:** 64 is the highest face of a physical doubling cube, so it is the traditional limit. In a match, a cube worth the length or more already decides the match with any win, so 64 limits nothing in matches up to 64 points; in money sessions it caps the stake. GNU Backgammon's Match ID, which stores the cube's logarithm in four bits, represents it (BG-11). `max_cube=1` keeps turning doubling off.

**Impact:** BG-23's REST body can leave the maximum out. The PRD's OQ-13 is settled.

### Q008-RESIGNATIONS-AND-DICE
**Question:** Can a side resign after rolling, what happens to the dice, and what does a rejection return to?

**Decision:** a side may offer a resignation on its own turn before rolling (`TURN_START`) or after (`AWAITING_PLAY`), at any level, and again after a rejection. Offered after rolling, the dice stay on the board; a rejection returns to `AWAITING_PLAY` with the same dice, and an offer made before rolling returns to `TURN_START`. The dice invariant becomes: dice in `AWAITING_PLAY`, optionally in `RESIGN_OFFERED`, nowhere else.

**Rationale:** the PRD allows resigning on one's own turn, and a roll is often what makes a player resign. The dice are facts: re-rolling them after a rejection would let a player fish for a better roll, which ADR-004 exists to prevent. Keeping them in the state also tells `evolve` where a rejection returns to, with no extra field. Levels the position cannot reach are harmless: the opponent accepts.

**Impact:** BG-7's `DicePhaseError` rule and its tests change (V001); BG-22's acting seat after a rejection is the resigning side again; BG-11 encodes the dice with the offer.

### Q009-CRAWFORD
**Question:** How are the Crawford and post-Crawford games determined and recorded?

**Decision:** each game gets a `CrawfordStatus` when it starts (L004), recorded in `GameStarted` and in `MatchState.crawford`. The Crawford game is the game after a side first reaches `length - 1`; every later game is post-Crawford. The rule never applies to one-point matches, to matches without it, or to money games.

**Rationale:** the status cannot be derived from the score alone between games: after a game that brings a side to `length - 1`, the next game is the Crawford game; after a post-Crawford game with the same score, it is not. Recording the status per game keeps that history in one enum, makes impossible combinations unrepresentable, and gives the UI its Crawford badge (FR-406) and bots the post-Crawford flag. In a one-point match both sides start at `length - 1` without having reached it, and any win decides the match whatever the cube, so it has no Crawford game.

**Impact:** `CrawfordCubeError` refuses doubles in the Crawford game; V006 and V007 guard the state; BG-11's Match ID sets its Crawford flag from the status.

### Q010-SCORING
**Question:** How are game results and points computed?

**Decision:** `win_level` (F015) and `game_points` (L006). A bear-off win is worth its detected level, a dropped double a single game at the cube's value before the double, an accepted resignation its offered level. The Jacoby rule counts a gammon or backgammon as a single game while the cube is centred in a money game that uses it. Points are added as they are; nothing is capped at the match length.

**Rationale:** these are the PRD's definitions (gammon: the loser has borne off no checker; backgammon: also a checker on the bar or in the winner's home board). Applying `game_points` to every way a game ends keeps the Jacoby rule consistent for resignations too. Keeping points beyond the length records what happened; the match still ends at the length.

**Impact:** the shadow model of the stateful test computes points independently; the docs page has the scoring table.

### Q011-MATCH-END-MONEY-AND-FORFEITS
**Question:** When does a match end, how do money sessions settle, and what does a forfeit do?

**Decision:** a match ends with `MatchWon` when a side's score reaches the length. A money session never ends by points; each `GameWon` settles its points, and the score keeps each side's total. Either side may forfeit in any phase but `MATCH_OVER`; `MatchForfeited` ends the match or session, names the opponent as winner, clears the dice and any offer, and keeps the score.

**Rationale:** the PRD's money game is "a session where each game is scored on its own", so it has no target; the only way out is to stop, which the engine records as a forfeit (ADR-004 lists `MatchForfeited` for "a match that ended by forfeit rather than by play"). Leaving the score untouched keeps the record honest; penalties for abandoning belong to ratings (M4).

**Impact:** BG-22 issues `Forfeit` for abandons and BG-21 for a player who leaves a money session; M6's clocks issue it on timeouts.

### Q012-ERRORS-AND-CHECK-ORDER
**Question:** Which errors do illegal commands raise, and in which order are the checks made?

**Decision:** C001's hierarchy under `IllegalCommandError`; play ids reuse `UnknownPlayError`. `decide` checks the phase (the table) first, then the side, then the command's own rules: for a double, the Crawford game, then the owner, then the maximum. Messages name the command, the phase or the side, and what is allowed.

**Rationale:** one class per reason lets BG-24 map each to a stable error code, or map the base classes coarsely. The phase first: a command the phase never accepts is refused the same way whoever sends it, which the table-driven tests rely on. `IllegalCommandError` is a `ValueError`, like `IllegalMoveError`: the command is a valid value that the current state does not allow.

**Impact:** BG-24's error table: `WrongPhaseError`, `WrongSideError`, the three cube errors and `UnknownPlayError`; `STALE_TURN` stays an application error.

### Q013-EVOLVE-TRUSTS-EVENTS
**Question:** What does "evolve never validates and never fails" mean in code?

**Decision:** `evolve` applies an event without checking it against the rules, and raises no command error. It replays a play with `apply_play`, and every state it builds checks its invariants, so a log that `decide` could not have produced fails loudly (`InvalidStateError`, `IllegalMoveError`, `DicePhaseError`) instead of building a wrong state. Optional fields that a phase guarantees (the game, the pending level) are read through one helper that raises `InvalidStateError` when they are missing.

**Rationale:** events are facts, so `evolve` has no decision to make; but a silently wrong state is worse than an error, as BG-8 Q007 anticipated for plays. The helper gives mypy the narrowing without `cast` (PZ103) or `assert` (ruff's S101 in source code), and the corrupt-log tests exercise its error.

**Impact:** the stateful test checks that `evolve` never raises on events `decide` produced; U017 covers the corrupt logs.

### Q014-TRANSITION-TABLE
**Question:** What is the table, and how is it used?

**Decision:** `TRANSITIONS`, the 24 rows of L001, each with its phase, command class, event classes, next phase and case. `decide` refuses whatever `accepted_commands(phase)` does not list. Tests check every result of `decide` against the rows, give every row a scenario, and check every phase against every command. `state_diagram()` renders it as Mermaid (L007), one edge per pair of phases with the commands joined in its label.

**Rationale:** ADR-004 wants the legal transitions in one reviewable place that the tests and the docs share. Listing the events and the next phase, not only the accepted commands, turns the table into an oracle the stateful test can check every command against. Merging edges keeps the diagram readable and avoids parallel edges, which Mermaid draws on top of each other.

**Impact:** a new rule (beavers, clocks) adds rows; the diagram and the docs table change with them, and the page's drift test says so.

### Q015-STATE-FIELDS-AND-INVARIANTS
**Question:** Which fields does `MatchState` gain, and which invariants come with them?

**Decision:** `game_number`, `crawford`, `resignation` and `winner`, keyword-only with defaults (M004), and the rules V001 to V007. BG-7's edge case "a match without a game is valid in every phase but `AWAITING_PLAY`" becomes "valid in `GAME_OVER` and `MATCH_OVER`".

**Rationale:** these are the fields BG-7 Q004 left to this ticket (the resignation level, the Crawford flags, the game number), plus the match's winner, which a forfeit does not leave in the score. Checking them where the data lives (PY127) means a snapshot loaded from storage, or a state built by hand, can never put the decider in an impossible situation; the stateful test checks the same rules from outside. Defaults keep BG-7's constructors working (BG-7 R001).

**Impact:** BG-7's dice-phase tests are rewritten for V001 and V002; the vocabulary page's invariant table is updated.

### Q016-SEATS
**Question:** How are the seats recorded, as ADR-004's `MatchCreated` asks?

**Decision:** `CreateMatch` and `MatchCreated` carry an opaque `SeatId` for White and one for Black. The engine records them and never reads them; `MatchState` does not keep them.

**Rationale:** the log then says who played which side, for history, replays and training exports, without the engine knowing about users. No rule depends on a seat, so the state stays free of it (Z202); the application keeps its seat records (principals, kinds) and checks them (BG-21).

**Impact:** BG-21 passes the principals' ids as seat ids; hot-seat passes the same id twice.

### Q017-FORCED-PLAYS
**Question:** Does the decider play a forced play by itself?

**Decision:** no. Only a roll whose sole legal play is the empty play passes the turn (`TurnPassed`); a single non-empty play is still submitted, with play id 0.

**Rationale:** ADR-003 makes forced moves an interface concern (the board plays them, the player confirms), and ADR-004 lists `TurnPassed` only for rolls with no move. A uniform "every roll with a move awaits a play" keeps the session and the bots simple.

**Impact:** BG-22 may submit play id 0 on a bot's behalf; BG-27's board plays forced moves itself.

### Q018-STATEFUL-TEST-BUDGET
**Question:** How large is the stateful test, and what may it cost in CI?

**Decision:** the state machine runs a twentieth of the active profile's examples (at least 25: 25 locally, 100 in CI, 5,000 at night), 100 steps each, without a deadline. Its settings favour short matches and small variants so that matches finish; standard backgammon is drawn too. The budget is at most about 10% of the CI backend job, measured back to back with coverage as CI runs it, and recorded in the plan's log.

**Rationale:** whole matches need many steps, each a few calls to the move generator, so the profile's 2,000 examples would cost minutes. The shadow model and the refusal checks make each step thorough, so fewer, longer examples still exercise every row, which the `event()` labels show. The import contract (F024) makes "no random generator and no clock" structural rather than a promise.

**Impact:** BG-18's nightly run executes 5,000 examples. Measured: 8.1 s at the `ci` profile with coverage (4.0 s without). Over 100 examples of 100 steps the machine created 497 matches and finished 308 by points, played 229 Crawford and 36 post-Crawford games, won games at all three levels (53 backgammons), passed turns, and reached every row of the table but row 4, which needs a variant where the opener can never move and has its own unit scenario. Rolls are drawn from the 36 ordered rolls: Hypothesis repeats drawn faces, and two independent dice made 56% of the opening rolls ties.

### Q019-DOUBLING-DETAILS
**Question:** Who may double, and are there limits beyond the cube's owner, the Crawford game and the maximum?

**Decision:** the side on turn may double before rolling if the cube is centred or its own, it is not the Crawford game, and twice the value is at most the maximum. Nothing else is checked: a double that cannot change a match's outcome (a dead cube) is legal, and the decider never produces a centred cube above 1. Beavers are deferred.

**Rationale:** these are the PRD's rules (FR-103); refusing dead cubes would be a strategy judgement, which belongs to bots and players.

**Impact:** BG-27's action bar offers the double exactly when `decide` would accept it.

### Q020-DOCS-PAGE
**Question:** Where is the match flow documented, and how does its diagram stay in sync?

**Decision:** a new page, `.knowledge/01-game-domain/05-match-flow.md`: the phases with the generated state diagram and transition table, the commands and the protocol messages they map to, the events, the rules (opening roll, turns, cube, resignations, scoring, Crawford, the end of a match, money sessions, forfeits), the errors, an example and how it is tested. `uv run python backend/engine/tests/match_flow_page.py` rewrites the generated parts; a test fails when they drift. The indexes, the vocabulary page and the repository tour point to it.

**Rationale:** one topic per page (AGENTS.md). Generating the diagram and the table from `TRANSITIONS` and testing the page keeps the docs from drifting, which ADR-004 promises.

**Impact:** the docs site mirrors the page with no configuration change.
