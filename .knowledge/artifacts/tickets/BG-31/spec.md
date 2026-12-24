# Spec: Arena CLI

**File:** `.knowledge/artifacts/tickets/BG-31/spec.md`
**Task ID:** BG-31
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Add the arena to `backgammon_ai`: an offline command line, `backgammon-arena`, that pits two bots against each other and measures them.
  - `uv run backgammon-arena <bot> <bot> --games N --seed S` plays N single money games without the cube, with seeded dice. It reports each bot's wins with a 95% interval for the win rate, the first bot's points per game with a 95% interval, the gammons and backgammons, and how fast the games went.
  - Bots are looked up by name in a registry: `random` now; `heuristic` (BG-32), `pubeval` (BG-33) and `claude` (BG-34) each register with one entry, without touching the loop.
  - `--duplicate` plays the games in pairs, with the same dice and the sides swapped, which cancels most of the luck.
  - `human` seats a person instead of a bot: the terminal shows the board and the legal plays, and the person types a play.

  It also adds `backgammon_ai.notation`, which writes plays in backgammon notation (`13/7* 8/7`) and finds the legal play a typed text names. The terminal uses it now, and the Claude agent's prompt can (BG-34).
- **Problem.** From now on every bot's strength is measured, and three gates depend on it: Heuristic must win at least 90% against Random (BG-32, SM-07), PubEval must beat Random with 95% confidence (BG-33), and a TD network is promoted only if its points per game beat the champion's with 95% confidence over 10,000 duplicate-dice games (M4, SM-11). Nothing plays bots against each other yet, outside the tests' match driver, and nothing lets a person play a bot without the server (US-24, FR-311).
- **Goals.**
  - One reproducible measurement: the same arguments and seed give the same report, on any machine.
  - Statistics that fit the gates: an interval for the win rate that behaves near 90% and 100%, and an interval for points per game over the right unit (games, or pairs with duplicate dice).
  - An extension point for new bots that never touches the game loop, for policies and for agents alike.
  - A terminal mode that never re-implements a rule: every play the person makes is one of `legal_plays()`, chosen by number or by its notation.
  - A measured, explained speed: where the time goes, before any optimisation.

## Success Criteria

- **S001-ARENA-RUN**: `uv run backgammon-arena <bot> <bot> --games N --seed S` plays N games and reports wins and points per game with their 95% intervals, plus gammons and backgammons (AC 1).
- **S002-REGISTRY**: bots are looked up by name in a registry; `random` is registered; a new policy or agent registers with one entry, and the game loop does not change (AC 2).
- **S003-REPRODUCIBLE**: two runs with the same arguments and seed print identical results; the timing, which cannot be identical, goes to standard error (AC 3).
- **S004-DUPLICATE-DICE**: `--duplicate` plays pairs of games with the same dice and swapped sides, and computes the points-per-game interval over pairs (AC 4, Should).
- **S005-TERMINAL-MODE**: `uv run backgammon-arena human random` lets a person play Random by typing moves; scripted input drives it in tests (AC 5).
- **S006-SMOKE-RUN**: a short arena run through the command line is part of the test suite (AC 6).
- **S007-SPEED**: 1,000 Random-against-Random games are timed and profiled, and the report says where the time goes (design guidance).
- **S008-QUALITY-GATES**: `make check`, `make test-properties`, `make docs` and `uv run lint-imports` pass; backend coverage stays at least 90%, the engine at 100%, and the AI package at 100% (DoD).
- **S009-DOCUMENTED**: the command's `--help` lists the bots; the "AI players" chapter gains an arena page; the AI README and `AGENTS.md`'s quick reference mention the command (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-ARENA-PACKAGE**: `backend/ai/src/backgammon_ai/arena/` is a subpackage of `backgammon_ai`. Its `__init__` re-exports the public names of its modules. The package root does not re-export them: the arena is the outer layer, built on the contracts and the bots (Q002). The console script `backgammon-arena` runs `backgammon_ai.arena.cli:main` (`[project.scripts]` of `backend/ai/pyproject.toml`).
- **F002-GAME-UNIT**: a game is a single money game without the cube (Q001):
  - its settings are `ARENA_SETTINGS = MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)`;
  - each game starts from a new money session and ends at its `GameWon` event;
  - it is worth that event's points: 1 for a single game, 2 for a gammon, 3 for a backgammon.
- **F003-GAME-LOOP**: `play_game(white, black, *, roll, observer=None, most_steps=MOST_STEPS)` plays one game between two seats and returns its `GameWon` event (L001). It asks the engine for everything:
  - `pending_decision` builds each request; a forced decision (`forced_decision`) is taken at once, and any other goes to the seat of the side that owes it, so seats are asked only real choices;
  - `to_command` turns the decision into a command, which the decider checks and turns into events;
  - when no seat owes a decision, the next game's opening roll is drawn (`StartGame`), again after a tie.

  It raises `EndlessGameError` if the game has not ended after `most_steps` steps, each an opening roll or a decision.
- **F004-SEATS**: the arena drives **seats**: a seat answers a request synchronously, with `decide(request) -> Decision` (Q004).
  - `PolicySeat(policy)` answers with `policy_decision(policy, request)`, in-process.
  - `AgentSeat(agent, runner)` answers with the agent's `decide`, run to completion on the event loop of an `asyncio.Runner` that the whole run shares.
  - `TerminalSeat(console)` asks a person (F011).
- **F005-SERIES**: `Series(games, seed, duplicate=False)` says how a run is played. `play_series(first, second, series, *, observer=None)` plays its games one after the other and yields a `GameRecord` for each (L002):
  - the first seat plays White in even games and Black in odd games;
  - each game draws its dice from its own seeded source; with `duplicate`, the two games of a pair share it (L003).
- **F006-REGISTRY**: bots are registered by name (Q003).
  - `PolicyBot(name, summary, build)` builds a `Policy` from a seeded `random.Random`; `AgentBot(name, summary, build)` builds an `Agent` the same way.
  - `Registry(bots)` holds them, in order, and refuses a duplicate name, a malformed name or the reserved name `human`.
  - `Registry.get(name)` raises `UnknownBotError`, which names the known bots.
  - `Registry.with_bot(bot)` returns a new registry with one more bot.
  - `bot_seat(bot, *, source, runner)` builds the bot and wraps it in its seat.
  - `REGISTRY` holds the built-in bots: `random` now.
- **F007-STATISTICS**: `Interval(low, high)`; `wilson_interval(successes, trials, confidence=0.95)`, the Wilson score interval of a proportion; `mean_interval(values, confidence=0.95)`, the normal approximation of a mean's interval (L004, L005, Q007).
- **F008-SUMMARY**: `summarize(records, series)` returns a `Summary` (L006):
  - per bot, a `Tally` of wins, gammons, backgammons and points won;
  - the first bot's win rate and its Wilson interval, over games;
  - the first bot's points per game and their interval, over games, or over pairs with duplicate dice. There is no interval with fewer than two of them.
- **F009-REPORT-TEXT**: `format_report(summary, series, names)` writes the summary as plain text: a header with the bots, the games, the seed and the dice, a table with one row per bot, the points per game with their interval, and how the intervals were computed.
- **F010-NOTATION**: `backgammon_ai.notation` (Q010):
  - `play_notation(play)` writes a play's moves as the engine's tests do: `13/7* 8/7`, `bar/22`, `2/off(6)`;
  - `find_play(text, plays)` returns the id of the one legal play the text names (L007). The moves may come in any order, the hit marks are optional, and one checker's moves may be chained (`24/18/13`) or joined (`24/13`) when that names a single play.
  - Otherwise it raises `NotationError`, which says why: malformed text, no legal play with those moves, or several.
- **F011-TERMINAL**: the terminal mode, in `arena/terminal.py` (Q009):
  - `Console(reader, writer)` writes lines and asks questions. It returns `None` at the end of the input, and echoes the answers it reads from a non-interactive input, so a scripted session reads like a real one.
  - `board_text(board, perspective)` draws the board as ASCII text from one side's point of view: its points numbered 1 to 24, its home board at the bottom right, White's checkers as `X` and Black's as `O`. A line below gives each side's checkers on the bar and borne off, and its pip count (L008).
  - `TerminalSeat(console)` answers forced decisions at once. For a play it shows the board, the dice (high die first) and the numbered legal plays, then reads a number or a play in notation until one matches. Any other choice is answered by typing the action's name (L009). `q`, `quit` or the end of the input raise `PlayerQuitError`.
  - `Narrator(console, names)` is an observer: it introduces each game and tells its events by colour (opening rolls, rolls, plays, passes and the win).
- **F012-CLI**: `main(argv=None, *, registry=REGISTRY, stdin=None, stdout=None, stderr=None) -> int` (L010, Q015).
  - Arguments: two contenders, each a registered bot or `human`; `--games N`; `--seed S`; `--duplicate`.
  - Defaults: 100 games, or 1 when a person plays, rounded up to whole pairs with `--duplicate`; a random seed, printed in the report.
  - The results go to standard output; the timing ("1,000 games in 15.9 s: 63.0 games per second.") goes to standard error, after the report, and is left out when a person plays.
  - A person who quits, the end of the input, or Ctrl-C stop the run: the games completed so far are reported. An unfinished pair is left out of a duplicate run.
  - Exit status: 0 when done, also after a person quits; 2 for a usage error; 130 after Ctrl-C.
- **F013-ERRORS**: `arena/errors.py` adds `ArenaError(AiError)` and its subclasses: `UnknownBotError` (also a `LookupError`), `EndlessGameError`, `PlayerQuitError` and `InvalidSampleError` (also a `ValueError`). `backgammon_ai.errors` gains `NotationError(AiError, ValueError)`. Invalid settings reuse `InvalidConfigurationError` (Q013).
- **F014-IMPORT-CONTRACTS**: two new import-linter contracts, and one module added to an existing one (Q014):
  - the arena plays bots in-process: it never imports the process pool, the policy agent, `concurrent` or `multiprocessing`;
  - nothing outside the arena imports it;
  - `backgammon_ai.notation` joins the light modules, which never import the pool, `asyncio`, `concurrent` or `multiprocessing`.
- **F015-DOCS**: `.knowledge/03-ai/04-arena.md` and the chapter's index; the bot-ladder and agent-contracts pages point to the arena; the master index's chapter line; `backend/ai/README.md`; one quick-reference line in `AGENTS.md` (Q017).

**Non-Functional Requirements**

- **N001-DETERMINISM**: the same arguments and seed print the same results on any machine, in any process. Every source is a `random.Random` seeded with a string, which Python hashes with SHA-512; nothing depends on hash randomisation or on timing.
- **N002-OFFLINE**: the arena runs on the engine, the decider and the AI contracts only: no server, no process pool, no network (an agent's own I/O aside, such as Claude's in BG-34).
- **N003-SPEED**: the arena's own work is a small share of a run's time; the rest is measured and explained (S007). The arena's tests stay quick: a few seconds in all, most of it in one 200-game integration run.
- **N004-TYPES-AND-VALUES**: mypy `--strict` with no `Any`; values are frozen, slotted dataclasses (PY301, PY319); bots, seats and the registry are plain classes or dataclasses that hold no mutable state.
- **N005-NO-NEW-DEPENDENCIES**: the standard library only (`argparse`, `asyncio`, `math`, `random`, `secrets`, `statistics`, `time`, `contextlib`); nothing is added to `uv.lock`'s packages.
- **N006-TESTABLE-IO**: every stream is injected; the terminal mode runs on scripted input in the tests.
- **N007-COVERAGE**: the AI package, the arena included, stays at 100% line and branch coverage; the backend at least 90%; the engine at 100%.
- **N008-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples where they help (PY405, Y413).
- **N009-PLAIN-TEXT**: the output is plain ASCII, readable in any terminal and in a log.

**Dependencies**

- **D001-AI-CONTRACTS** (BG-20): `pending_decision`, `forced_decision`, `policy_decision`, `to_command`, `DecisionRequest`, `Decision`, `Action`, `DecisionKind`, `Policy`, `Agent`, `RandomPolicy`, and the errors `AiError` and `InvalidConfigurationError`.
- **D002-ENGINE**: `MatchDecider` with `CreateMatch`, `StartGame` and the events (`OpeningRolled`, `DiceRolled`, `PlayMade`, `TurnPassed`, `GameWon`); `MatchSettings`, `MatchState`, `Side`, `SeatId`, `Dice`, `DIE_FACES`, `WinLevel`; `Board`, `Play`, `CheckerMove`, `PlayId`, `pip_count`, `opposite`, `BAR`, `OFF`, `POINTS`. The tests also use `flip`, `legal_plays` and the engine's test helpers (`builders`, `strategies`).
- **D003-STANDARD-LIBRARY**: see N005.
- **D004-TOOLING**: pytest, Hypothesis, coverage, mypy, ruff, import-linter and deptry from `uv.lock`; nothing is added.
- **D005-PARALLEL-TICKETS**: BG-17 (`frontend/`), BG-22 and BG-23 (`backend/server/`) run in parallel. This ticket touches none of their folders, nor `backend/protocol/`. Shared files get small, additive edits (Q016).
- **D006-DOWNSTREAM**:
  - BG-32 registers `heuristic` and must win at least 90% in `uv run backgammon-arena heuristic random --games 1000 --seed 1`;
  - BG-33 registers `pubeval` and must beat Random with 95% confidence (the win-rate interval's lower end above 50%);
  - BG-34 registers `claude` as an `AgentBot`, and runs `backgammon-arena claude heuristic` with a fake client in the tests;
  - the M4 gating plays duplicate-dice series with `play_series` and reads the points-per-game interval from `summarize`.

**Edge Cases**

- **E001-OPENING-TIE**: a tied opening roll starts nothing; the loop draws another, from the same dice source.
- **E002-NO-LEGAL-MOVE**: a roll that allows no move passes the turn (`TurnPassed`); no seat is asked to play.
- **E003-FORCED-DECISIONS**: a roll without the cube, and a roll with a single legal play, are forced: no policy, agent or person is asked.
- **E004-WIN-LEVELS**: gammons and backgammons are counted per bot, and score 2 and 3 points.
- **E005-ENDLESS-GAME**: a game that has not ended after `most_steps` steps raises `EndlessGameError`; no pair of legal players comes near the default bound.
- **E006-ONE-GAME**: one game has a win-rate interval, but no points-per-game interval (two units are needed).
- **E007-ALL-WINS**: a bot that wins every game gets a win-rate interval that ends at 100% and starts below it; equal points in every unit give a points-per-game interval of zero width.
- **E008-ODD-DUPLICATE**: `--duplicate` with an odd `--games` is a usage error.
- **E009-UNKNOWN-BOT**: an unknown name is a usage error that lists the choices.
- **E010-SAME-BOT-TWICE**: `random random` builds two bots, each from its own seeded source; the report labels them `random (1)` and `random (2)`.
- **E011-QUIT-OR-END-OF-INPUT**: the person types `q`, or the input ends: the run stops, and the completed games are reported.
- **E012-INTERRUPT**: Ctrl-C stops the run; the completed games are reported, and the exit status is 130.
- **E013-UNFINISHED-PAIR**: a duplicate run stopped after the first game of a pair leaves that game out of the summary, and says so.
- **E014-NO-GAME-COMPLETED**: a run stopped before its first game ended reports that no game was completed, with no statistics.
- **E015-BAD-INPUT**: malformed notation, moves that match no legal play or several, a number out of range, an empty line or an unknown action: the terminal says why and asks again.
- **E016-RESERVED-NAME**: a registry refuses a bot named `human`.

**Out of Scope**

- Matches, the cube and resignations in the arena: the settings are fixed (Q001, Q011). A `--length` or `--cube` option can come with a bot that needs it, such as the M4 cube strategy, without touching the loop.
- The heuristic, PubEval and Claude bots themselves (BG-32, BG-33, BG-34); a cube baseline (BG-32).
- The live, paced arena and the bot leaderboard (M5); FIBS ratings (M4).
- Running games in parallel processes, progress bars, machine-readable output.
- Speeding up the engine: the profile and a proposal go into the report (R001), and the change belongs to an engine ticket.

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves upwards: the arena's errors and the statistics; the notation; the seats and the registry; the game loop and the series; the summary and its text; the terminal (board, console, seat, narrator); the command line; then the package's wiring, the import contracts, the measured run and the docs.
- **One loop.** The arena drives every game through the same loop as the tests' match driver and the server's sessions: `pending_decision`, a seat's decision, `to_command`, the decider (ADR-004, ADR-012). Policies, agents and people are seats; the loop never knows which (Y220, Y114).
- **Asking the engine.** Nothing re-implements a rule. The legal plays come from `pending_decision`; the person's typed play is matched against them, never applied to a board; the decider checks every command; the win level and its points come from its `GameWon` event.
- **Pure parts, thin shell.** The statistics, the notation, the board text, the summary and the report are pure functions of their inputs (PY302); the loop is deterministic given its seats and dice; only the command line touches streams, the clock and the default seed.
- **Technology.** The standard library: `argparse` for the command line, `statistics.NormalDist` for the normal quantile, `statistics.stdev` and `math.sqrt` for the intervals, `asyncio.Runner` for agent seats. No package is added.
- **Integration points.**
  - New: `backend/ai/src/backgammon_ai/arena/` (`__init__.py`, `errors.py`, `stats.py`, `seats.py`, `registry.py`, `games.py`, `report.py`, `terminal.py`, `cli.py`), `backend/ai/src/backgammon_ai/notation.py`, and their tests.
  - Changed in the AI package: `errors.py` (`NotationError`), `__init__.py` (the notation's names, and the docstring's note on the arena), `tests/test_package.py` (the notation module), `pyproject.toml` (the console script), `README.md`.
  - Shared: the root `pyproject.toml` (contracts), `AGENTS.md`, `.knowledge/index.md`, `uv.lock` if the script entry changes it.
  - Docs: `.knowledge/03-ai/` (`04-arena.md`, `index.md`, and small updates to `01-agent-contracts.md` and `03-bot-ladder.md`).

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package depends on the engine; nothing here touches the server or the protocol)
- `ADR-003 - Server-authoritative legal-move graph` (a play is named by its id among `legal_plays()`; the terminal chooses among them)
- `ADR-004 - Event-sourced match decider` (the decider checks every command; dice come from outside the rules)
- `ADR-012 - Policy/Agent split and the process pool` (the arena calls policies in-process; agents keep their own contract)

No new ADR: the arena's choices (the game unit, the statistics, the seeds) are local to the AI package and recorded below.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y231-REGISTRY-PATTERN: bots by name in an immutable registry, one entry per bot.
  - Y103-DEPENDENCY-INJECTION: the registry, the streams, the seats, the dice and the observer are injected; nothing reads a global.
  - Y220-STRATEGY-PATTERN and Y114-ADAPTER-PATTERN: seats adapt policies, agents and people to one interface.
  - Y221-OBSERVER-PATTERN: the narrator watches the loop's events.
  - Y105-OPEN-CLOSED: a new bot is a new registry entry; the loop is closed to change.
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: one concern per module.
  - Y314-MAGIC-NUMBERS: named constants for the defaults, the bound and the board's layout.
  - Tests: Y404-PARAMETRIZE (statistics on known inputs, notation cases, input errors), Y414-PROPERTY-TESTING (notation round trips, the board's mirror symmetry, the interval's bounds), Y406-INTEGRATION-TESTS (whole runs), Y412-TEST-HELPERS, Y413-DOCTEST, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z113-SPECULATIVE-GENERALITY: no matches, cube options, parallelism or output formats before a ticket needs them.
  - Z102-GOD-OBJECTS: the command line only wires the parts.
  - Z208-FLAG-ARGUMENT: the duplicate choice is a field of the `Series` value, not a flag that switches a function.
  - Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING: real games, real seats, scripted streams; no mocks.
  - Z305-SLOW-TESTS: short runs, except one 200-game integration run.
  - Z308-TEST-CODE-IN-PRODUCTION: test bots and agents live in the tests.
- **Python:**
  - PY302-PURE-FUNCTIONS (statistics, notation, board text, summary), PY301-FROZEN-DATACLASSES and PY319-IMMUTABLE-COLLECTIONS (records, tallies, summaries, the registry's mapping), PY102-USE-PROTOCOLS (`Seat`, `Observer`), PY107-LITERAL-TYPES, PY108-FINAL, PY111-TYPE-NARROWING (the bot union), PY305-GENERATORS (`play_series` yields records as games end).
  - PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS, PY513-ERROR-MESSAGES, PY503-CONTEXT-MANAGERS (the runner), PY601-PROFILE-FIRST and PY600-PREMATURE-OPTIMIZATION (S007).
  - PY201-PUBLIC-API, PY400 to PY405.
- **Python anti-patterns avoided:** PZ113-MIXED-SYNC-ASYNC (the arena's interfaces are synchronous; agents keep theirs, behind one adapter), PZ201-GLOBAL-STATE (the registry is immutable, no module-level generator), PZ115-DATACLASS-WITH-BEHAVIOR (logic lives in functions and plain classes).

## Detailed Component Design

- **C001-NOTATION**: `backgammon_ai/notation.py`.
  - **A001-PLAY-NOTATION**: `play_notation(play: Play) -> str`: the moves in order, separated by spaces; `bar` and `off`; `*` after a hit; `(d)` after a bear-off that uses a die higher than its distance. The empty play gives an empty string.
  - **A002-FIND-PLAY**: `find_play(text: str, plays: Sequence[Play]) -> PlayId` (L007); raises `NotationError`.
  - **Follows:** PY302, PY513, Y404. **Avoids:** Z108 (moves are parsed into pairs of points, never compared as strings).
- **C002-ARENA-ERRORS**: `arena/errors.py`: `ArenaError(AiError)`; `UnknownBotError(ArenaError, LookupError)`; `EndlessGameError(ArenaError)`; `PlayerQuitError(ArenaError)`; `InvalidSampleError(ArenaError, ValueError)`. **Follows:** PY501, PY507.
- **C003-STATISTICS**: `arena/stats.py`.
  - **A003-INTERVAL**: `Interval(low: float, high: float)` (M005).
  - **A004-WILSON**: `wilson_interval(successes: int, trials: int, confidence: float = 0.95) -> Interval` (L004).
  - **A005-MEAN-INTERVAL**: `mean_interval(values: Sequence[float], confidence: float = 0.95) -> Interval` (L005); `CONFIDENCE`, 0.95, is the default of both.
  - Both refuse a sample they cannot work with (V006).
  - **Follows:** PY302, Y314. **Avoids:** Z400.
- **C004-SEATS**: `arena/seats.py`.
  - **A006-SEAT**: `class Seat(Protocol)`: `decide(request: DecisionRequest) -> Decision`.
  - **A007-POLICY-SEAT**: `PolicySeat(policy)`; its `policy` is public, read-only by contract.
  - **A008-AGENT-SEAT**: `AgentSeat(agent, runner)`: `runner.run(agent.decide(request))`. The runner belongs to the caller, which closes it.
  - **Follows:** PY102, Y114, Y220. **Avoids:** PZ113 (the adapter is the one place where synchronous code waits on an agent).
- **C005-REGISTRY**: `arena/registry.py`.
  - **A009-BOTS**: `PolicyBot(name, summary, build: Callable[[random.Random], Policy])` and `AgentBot(name, summary, build: Callable[[random.Random], Agent])`, frozen and slotted; `type Bot = PolicyBot | AgentBot` (M006).
  - **A010-REGISTRY**: `Registry(bots: Iterable[Bot])`, a plain class over a read-only mapping, with `bots`, `names`, `get(name)` and `with_bot(bot)` (V003 to V005).
  - **A011-BOT-SEAT**: `bot_seat(bot: Bot, *, source: random.Random, runner: asyncio.Runner) -> Seat`, an exhaustive `match` on the bot's kind.
  - **A012-BUILT-IN**: `HUMAN: Final = "human"` and `REGISTRY: Final`, with `random`.
  - **Follows:** Y231, Y105, PY111. **Avoids:** PZ201, Z113.
- **C006-GAMES**: `arena/games.py`.
  - **A013-SETTINGS**: `ARENA_SETTINGS` and `MOST_STEPS: Final = 10_000`.
  - **A014-OBSERVER**: `class Observer(Protocol)`: `game_started(index: int, first: Side) -> None` and `events_recorded(events: Sequence[Event], state: MatchState) -> None`.
  - **A015-PLAY-GAME**: `play_game(white: Seat, black: Seat, *, roll: Callable[[], Dice], observer: Observer | None = None, most_steps: int = MOST_STEPS) -> GameWon` (L001).
  - **A016-SERIES**: `Series` (M001), `GameRecord` (M002), `play_series(first: Seat, second: Seat, series: Series, *, observer: Observer | None = None) -> Iterator[GameRecord]` (L002).
  - **A017-SOURCES**: `dice_roller(source: random.Random) -> Callable[[], Dice]`, `dice_source(seed: int, unit: int) -> random.Random` and `bot_source(seed: int, position: int) -> random.Random` (L003).
  - **Follows:** Y221, PY305, Y103. **Avoids:** Z206 (the series settings travel as one value).
- **C007-REPORT**: `arena/report.py`.
  - **A018-SUMMARIZE**: `Tally` (M003), `Summary` (M004), `summarize(records: Sequence[GameRecord], series: Series) -> Summary` (L006).
  - **A019-FORMAT-REPORT**: `format_report(summary: Summary, series: Series, names: tuple[str, str]) -> str` and `labels(first: str, second: str) -> tuple[str, str]`, which adds `(1)` and `(2)` when the names are equal.
  - **Follows:** PY302, Y100. **Avoids:** Z107.
- **C008-TERMINAL**: `arena/terminal.py`.
  - **A020-CONSOLE**: `Console(reader: TextIO, writer: TextIO)` with `say(text="")` and `ask(prompt) -> str | None`.
  - **A021-BOARD-TEXT**: `board_text(board: Board, perspective: Side) -> str` (L008), drawing checkers with `SYMBOLS` (`X` for White, `O` for Black).
  - **A022-TERMINAL-SEAT**: `TerminalSeat(console)`, a `Seat` (L009).
  - **A023-NARRATOR**: `Narrator(console, names: tuple[str, str], games: int)`, an `Observer`.
  - **Follows:** Y103, Y221, PY302 (the board text). **Avoids:** re-implementing any rule (ADR-003).
- **C009-CLI**: `arena/cli.py`.
  - **A024-MAIN**: `main(argv: Sequence[str] | None = None, *, registry: Registry = REGISTRY, stdin: TextIO | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None) -> int` (L010).
  - It is the composition root: it parses the arguments, opens the runner, builds the seats and the narrator, runs the series, and writes the report and the timing.
  - **Follows:** Y103, PY503, PY514. **Avoids:** Z102.
- **C010-PACKAGE-WIRING**: the console script; `backgammon_ai/__init__.py` exports `notation`'s names; `arena/__init__.py` exports the arena's; the import contracts (F014).

**Module graph** (acyclic, Z101): `arena.errors` imports `backgammon_ai.errors`; `stats` imports `errors`; `seats` imports the contracts; `registry` imports `seats`, `errors` and the policies; `games` imports `seats`, `errors` and the engine; `report` imports `games`, `stats` and `errors`; `terminal` imports `seats`, `games`, `errors` and `backgammon_ai.notation`; `cli` imports all of them.

**Algorithms**

- **L001-GAME-LOOP**: start from the new money session (`CreateMatch` with `ARENA_SETTINGS`, folded once at import). Then, up to `most_steps` steps:
  1. `request = pending_decision(state)`.
  2. If there is none, the command is `StartGame(opening=roll())`. Otherwise the decision is `forced_decision(request)` if there is one, else the decision of the seat of `request.side`, and the command is `to_command(request, decision, roll=roll)`, which draws dice only for a roll.
  3. `events = decider.decide(state, command)`, `state = decider.fold(events, state)`, and the observer, if any, gets the events and the new state.
  4. If the events hold a `GameWon`, return it.

  Past the bound, raise `EndlessGameError`.
- **L002-SERIES**: for each game index `i` from 0:
  1. `first = WHITE if i is even else BLACK`; the first seat plays `first`, the second the other colour.
  2. `unit = i // 2` with duplicate dice, else `i`; the dice come from `dice_roller(dice_source(seed, unit))`.
  3. Tell the observer the game starts, play it (L001), and yield `GameRecord(index=i, first=first, winner, level, points)`.

  With duplicate dice, the two games of a pair draw the same opening and the same rolls, in the same order, so the colour that opens and every colour's rolls are the same: what the first bot rolled in one game, the second bot rolls in the other.
- **L003-SEEDS**: one integer seed gives every source, each a `random.Random` seeded with a string:
  - the dice of unit `u`: `f"{seed}/dice/{u}"`;
  - the bot in position `p` (1 or 2): `f"{seed}/bot/{p}"`, used once, when the bot is built.

  Bots are built once per run; seats keep no state between games.
- **L004-WILSON**: with `z` the normal quantile at `(1 + confidence) / 2`, `p = successes / trials` and `n = trials`:
  - `centre = (p + z²/2n) / (1 + z²/n)`;
  - `margin = z·√(p(1 − p)/n + z²/4n²) / (1 + z²/n)`;
  - the interval is `[centre − margin, centre + margin]`, clamped to `[0, 1]` against rounding.
- **L005-MEAN-INTERVAL**: `mean ± z·s/√n`, with `s` the sample standard deviation (`statistics.stdev`) and `n ≥ 2` values.
- **L006-SUMMARY**:
  1. Each record gives the first bot's result: a win if `winner is first`; its points, signed (`+points` or `−points`).
  2. Each bot's tally counts its wins, its gammons and backgammons won, and its points won.
  3. The win rate is the first bot's wins over the games, with `wilson_interval`.
  4. Points per game is the mean of the first bot's signed points. Its units are the games, or, with duplicate dice, the pairs: each pair's unit is the mean of its two games. `mean_interval` gives the interval when there are at least two units.

  With duplicate dice the records must come in whole pairs (V006).
- **L007-FIND-PLAY**:
  1. Read the text: moves are separated by spaces or commas; a move is two or more points joined by `/`; a point is `bar`, `off` or a number from 1 to 24, and may carry `*` and `(d)` marks, which are ignored. A chain `a/b/c` is the moves `a/b` and `b/c`. Each move must go forward (its start above its end), `bar` only starts a move and `off` only ends one. Anything else raises `NotationError`, naming the part that is wrong.
  2. Compare the moves' **net movement** (for each point, the checkers that arrive minus those that leave) with each legal play's.
  3. One match: its id. Several: keep those whose moves are exactly the typed ones, as a multiset of start and end points; if one remains, its id, otherwise `NotationError` asking for the point in between. None: `NotationError`.

  Two legal plays never have the same moves: the moves decide the final position (hits included, since a blot is hit by whichever move first lands on it), and `legal_plays()` lists one play per final position.
- **L008-BOARD-TEXT**: from `perspective`'s point of view, point `p` holds `board.counts(perspective)[p]` of its checkers and `board.counts(opponent)[opposite(p)]` of the opponent's. The top half shows points 13 to 24 from left to right, stacked downwards; the bottom half shows points 12 to 1, stacked upwards; a bar column splits each half after six points. A stack shows up to five checkers; a taller stack shows its count in the fifth row. A last line gives, for each side, its checkers on the bar, borne off, and its pip count (`pip_count`).
- **L009-TERMINAL-SEAT**:
  1. A forced decision (`forced_decision`) is returned at once.
  2. A play: show the board from the side to play, the dice, and the plays numbered from 1 in notation; then read until an answer matches: a number from 1 to the number of plays, or a text that `find_play` matches.
  3. Any other choice: read the name of one of the request's options (`roll`, `double`, `take`, `drop`, `accept`, `reject`).
  4. `q`, `quit` or the end of the input raise `PlayerQuitError`.
- **L010-CLI-FLOW**:
  1. Parse the arguments, with `argparse`, its output redirected to the injected streams; a usage error returns 2.
  2. Resolve the seed (drawn with `secrets` when missing) and the number of games.
  3. In an `asyncio.Runner`: build each contender's seat (`human` gives a `TerminalSeat`, a bot gives `bot_seat(bot, source=bot_source(seed, position), runner=runner)`), and a `Narrator` if a person plays.
  4. Iterate `play_series`, keeping the records; a `PlayerQuitError` or a `KeyboardInterrupt` stops it.
  5. Write the report, or that no game was completed, and the timing for bot-only runs; return 0, or 130 after an interrupt.

## Data Model

- **M001-SERIES**: `Series(games: int, seed: int, duplicate: bool = False)`, frozen, slotted, keyword-only.
  - **V001-GAMES**: at least one game (`InvalidConfigurationError`).
  - **V002-WHOLE-PAIRS**: with duplicate dice, an even number of games (`InvalidConfigurationError`).
  - Properties: `units` (the games, or the pairs).
- **M002-GAME-RECORD**: `GameRecord(index: int, first: Side, winner: Side, level: WinLevel, points: int)`, frozen, slotted, keyword-only. Properties: `first_won`, and `first_points` (signed).
- **M003-TALLY**: `Tally(wins: int, gammons: int, backgammons: int, points: int)`, frozen and slotted; `gammons` and `backgammons` count wins at those levels.
- **M004-SUMMARY**: `Summary(games, first: Tally, second: Tally, win_rate: float, win_interval: Interval, points_per_game: float, points_interval: Interval | None, units: int)`, frozen and slotted; `units` is what the points interval is computed over.
- **M005-INTERVAL**: `Interval(low: float, high: float)`, frozen and slotted.
- **M006-BOTS-AND-REGISTRY**: `PolicyBot` and `AgentBot` (`name`, `summary`, `build`), frozen and slotted; `Registry`, a plain class over a `MappingProxyType`.
  - **V003-UNIQUE-NAMES**: no two bots share a name (`InvalidConfigurationError`).
  - **V004-RESERVED-NAME**: no bot is named `human` (`InvalidConfigurationError`).
  - **V005-NAME-FORMAT**: a name is a lower-case word of letters, digits and hyphens, starting with a letter, so that it can be typed on a command line (`InvalidConfigurationError`).
- **V006-SAMPLES** (`InvalidSampleError`): Wilson needs at least one trial and `0 ≤ successes ≤ trials`; a mean interval needs at least two values; a confidence lies strictly between 0 and 1; a summary needs at least one record, and whole pairs with duplicate dice.
- **M007-ARENA-SETTINGS**: `MatchSettings(length=None, crawford=False, jacoby=False, max_cube=1)`: a money session, no Jacoby rule (gammons count), and a cube that can never be turned.
- **Immutability.** Records, tallies, summaries, intervals, series and bots are frozen. Seats and the registry change nothing after they are built; the console and the narrator write to their streams, which is their job. **Follows:** PY301, PY319. **Avoids:** PZ213, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ERRORS**: each new error's place in the hierarchy: every arena error is an `ArenaError` and an `AiError`; `UnknownBotError` is a `LookupError`; `InvalidSampleError` and `NotationError` are `ValueError`s (F013).
- **U002-WILSON-KNOWN-VALUES**: 5/10 gives [0.2366, 0.7634], 0/10 [0, 0.2775], 10/10 [0.7225, 1], 900/1000 [0.8798, 0.9171], 1/1 [0.2065, 1]; a 99% interval is wider than a 95% one (F007, Y404).
- **U003-MEAN-INTERVAL-KNOWN-VALUES**: [1, −1, 1, −1] gives ±1.1316; [3, 1, −2, 2, 1] gives [−0.6398, 2.6398]; equal values give a zero-width interval (F007).
- **U004-SAMPLE-ERRORS**: no trials, successes out of range, fewer than two values, confidences of 0 and 1 (V006).
- **U005-NOTATION-FORMAT**: the opening 6-1 (`13/7 8/7`), an entry that hits (`bar/22*`), a bear-off with a higher die (`2/off(6)`), a double, the empty play (F010).
- **U006-FIND-PLAY**: the exact notation, the moves reordered, without hit marks, in capitals, with commas, chained (`24/18/13`), joined when unique (`24/13`); joined and ambiguous (one way hits, the other does not), the intermediate point then naming each; no match; malformed texts (`13-7`, `25/3`, `off/3`, `3/bar`, `7/13`, `13/`, an empty text) (F010, E015).
- **U007-REGISTRY**: `random` is registered; lookup; an unknown name lists the known ones; duplicate, reserved and malformed names are refused; `with_bot` adds without changing the original (F006, E016).
- **U008-SEATS**: a policy seat answers as `policy_decision`; an agent seat runs the agent on the runner's single loop; `bot_seat` builds the right seat for each kind, drawing from the given source (F004, F006).
- **U009-GAME-LOOP**: a game between policy seats ends with a `GameWon`; scripted dice that open with a tie draw again; forced decisions never reach the seat; the bound raises `EndlessGameError`; the observer sees every event in order, and the last state (F003, E001 to E005).
- **U010-SERIES**: seats alternate colours; the same seed gives the same records, another seed different ones; with duplicate dice, the two games of a pair draw the same dice, in the same order, with the colours swapped; `Series` refuses zero games and odd duplicate runs (F005, V001, V002, E008).
- **U011-SUMMARY**: tallies, win rate, signed points, the units with and without duplicate dice, no points interval with one unit, all wins (E006, E007), and the refused samples (F008, V006).
- **U012-REPORT-TEXT**: the full text of a known summary, with independent and with duplicate dice; labels for equal names; the line without a points interval (F009, E010).
- **U013-BOARD-TEXT**: the starting board from each side; a position with checkers on the bar, borne off, and stacks of six and of eleven (F011).
- **U014-CONSOLE-AND-SEAT**: the console echoes answers from a non-interactive input, and returns `None` at its end; the terminal seat answers forced decisions without reading; plays by number and by notation; the messages for each bad input, then a good one; `q` and the end of the input; the action prompts for a roll that may double, a double to answer and a resignation to answer (F011, E011, E015).
- **U015-NARRATOR**: the lines for a game's start, an opening tie, an opening, a roll, a play, a pass, and wins at each level (F011).
- **U016-CLI**: `--help` lists the bots; unknown bots, zero games and odd duplicate runs exit with status 2; the default seed is printed and reproduces the run; the timing goes to standard error, and not when a person plays (F012, E008, E009).
- **U017-PACKAGE**: the console script is declared; the arena's `__init__` exports exactly its modules' public names; the root exports `notation`'s names; the value objects are frozen and slotted (F001, C010).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U018-NOTATION-ROUND-TRIP**: for drawn positions and rolls, `find_play(play_notation(play), plays)` is the play's own id, also with the moves reversed; and `play_notation` writes exactly what the engine tests' `builders.notation` writes (F010).
- **U019-BOARD-MIRROR**: for drawn boards, the board drawn from Black's side equals the flipped board drawn from White's, with `X` and `O` swapped (F011).
- **U020-WILSON-BOUNDS**: for drawn samples, the interval lies within [0, 1], contains the observed rate, and mirrors: the interval of `n − k` successes is one minus that of `k` (F007).

**Integration Test Scenarios**

- **I001-RANDOM-NEAR-EVEN**: 200 games of Random against Random, seed 1: the win-rate interval contains 50% and the points-per-game interval contains 0 (ticket).
- **I002-SMOKE-RUN**: `main(["random", "random", "--games", "10", "--seed", "1"])` exits 0 and reports 10 games; twice gives identical output; a duplicate smoke run reports pairs (S006, S003, S004).
- **I003-AGENT-THROUGH-THE-CLI**: a registry with a test agent bot plays it against Random through `main`, as BG-34's `claude` will (S002).
- **I004-TERMINAL-SESSION**: `main(["human", "random", "--seed", "3"])` with scripted input plays a whole game to its end and reports it; a session that quits, and one whose input ends, report what was completed (S005, E011, E014).
- **I005-INTERRUPT**: a bot that raises `KeyboardInterrupt` midway: the completed games are reported, the exit status is 130, and an unfinished pair is left out (E012, E013).
- **I006-GATES**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass; `uv run backgammon-arena random random --games 1000 --seed 1` run twice prints identical results, and its time is recorded (S003, S007, S008).

**Test Data Requirements**

- **T001-STATES**: BG-20's `ai_test_matches` states for the action prompts (a turn start that may double, a double offered, a resignation offered).
- **T002-POSITIONS**: hand-built boards through the engine tests' `builders.position`: an entry that hits, a bear-off with a higher die, the ambiguous joined move, the board text's bar, tray and tall stacks.
- **T003-SCRIPTED-DICE**: a roll function that returns a fixed list of dice, for the opening tie and the narrator.
- **T004-TEST-SEATS-AND-BOTS**: an asynchronous test agent wrapping a policy, a seat that raises `KeyboardInterrupt` after some decisions, scripted policies from `ai_test_policies`, and spy observers.
- **T005-SEEDS**: fixed seeds everywhere; Hypothesis draws positions, rolls and samples.

## Risk Assessment

- **R001-ENGINE-BOUND-SPEED**: profiling Random-against-Random games (about 190 decisions each, 100 in a prototype and 200 through the command) shows that move generation takes about 62 to 65% of the time, because each turn generates the legal plays three times: the decider when the dice are rolled (to see whether the turn passes), `pending_decision`, and the decider again when the play is submitted. Applying plays takes about 20 to 22% (twice per play), the random policy about 5 to 6%, and the arena's loop a few percent. Impact medium: 1,000 random games took 16 to 19 s at a load average of 5 to 6, and 23 to 29 s at 6 to 8; probability certain. Mitigation: measured and documented; no optimisation here (PY600, PY601). An engine ticket can memoise `legal_plays` by board, side and dice, or let the decider reuse the plays it has already generated, which would cut a random game's time by about 40%.
- **R002-TEST-TIME**: whole games in the tests cost time. Impact low; probability high. Mitigation: short runs (10 games), one 200-game integration run, scripted dice for the narrator.
- **R003-STATISTICAL-ASSUMPTIONS**: the Wilson interval treats games as independent, which they are without duplicate dice; with duplicate dice the two games of a pair are usually negatively correlated, which makes it conservative. The normal approximation of points per game is poor for a handful of units. Impact low; probability medium. Mitigation: the report names its methods; the gates use hundreds of games or more; the M4 gate reads the points per game over pairs.
- **R004-NOTATION-AMBIGUITY**: joined moves (`24/13`) can name two plays, one that hits on the way and one that does not. Impact low; probability low. Mitigation: `find_play` refuses and asks for the point in between; the plays' numbers always work.
- **R005-AGENT-EVENT-LOOP**: an agent's network client may be bound to the event loop it first ran on. Impact medium for BG-34; probability medium. Mitigation: one `asyncio.Runner` serves the whole run, so every decision of every agent runs on the same loop, which a test checks.
- **R006-SHARED-FILE-CONFLICTS**: BG-22 and BG-23 may edit the root `pyproject.toml`, `AGENTS.md` or the master index. Impact low; probability medium. Mitigation: additive edits, listed in the report.
- **R007-RESULTS-CHANGE-WITH-THE-CODE**: the same seed gives the same results for the same code; a change to the engine's states (whose `repr` seeds the random bot) or to a bot changes them. Impact low; probability certain over time. Mitigation: documented; gates compare bots within one run, never against numbers recorded with older code.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-32 to BG-34, the M4 gating and the docs can rely on them.

### Q001-GAME-UNIT
**Question:** What does the arena play: single games (money-style, with the cube left alone), matches, or both?

**Decision:** Single money games without the cube. Each game is a new money session (`length=None`), without the Jacoby rule, with `max_cube=1`, so nobody can double. It ends at its `GameWon` and is worth its points: 1, 2 or 3.

**Rationale:**
- BG-32's gate, "Heuristic wins at least 90% against Random over 1,000 games", is a per-game win rate. Matches would hide it: a bot that wins 90% of its games wins nearly every 5-point match, and 1,000 matches would take five times as long.
- M4's gate is points per game, a money-play measure. In a match the value of a gammon depends on the score, and the Crawford rule changes the play, so points per game would mean nothing there.
- With a cube, results would mix checker play with cube handling, and the bots of M2 share a baseline cube rule that BG-32 has yet to settle. Cubeless money play is the standard measure of checker play, and the one PubEval is known by.
- A money session tells policies that gammons count; a 1-point match would tell a match-aware bot (M4) that they do not.

**Impact:** the arena's settings are a constant. A later ticket can add `--length` or `--cube` (a settings switch in the command line and the series) without touching the game loop. In terminal mode a person cannot double or resign either.

### Q002-PACKAGE-LAYOUT
**Question:** Where does the arena live, and what does the package export?

**Decision:**
- `backgammon_ai/arena/`, one module per concern: `errors`, `stats`, `seats`, `registry`, `games`, `report`, `terminal` and `cli`, with an `__init__` that re-exports their public names.
- The package root does not re-export the arena: the arena is the outer layer, a command line built on the contracts and the bots. A contract enforces it (Q014).
- The play notation lives at the package level, in `backgammon_ai/notation.py`, and the root exports it.

**Rationale:** the ticket names `backend/ai/src/backgammon_ai/arena/`. One module per concern keeps each short (Y100, Y107). The notation is vocabulary, not arena: BG-34's prompt numbers plays and will write them in notation, and it must not import the arena.

**Impact:** `from backgammon_ai.arena import play_series, summarize` for the M4 gating; `from backgammon_ai import play_notation` for BG-34.

### Q003-REGISTRY
**Question:** How are bots registered, and what does an entry build?

**Decision:**
- An entry is a `PolicyBot` or an `AgentBot`, each with a name, a one-line summary for `--help`, and a `build` function that takes a seeded `random.Random` and returns the policy or the agent.
- `Registry` is immutable: built from a list of bots, it refuses duplicate, malformed and reserved names. `with_bot` returns a new registry.
- `REGISTRY` lists the built-in bots, `random` alone for now. `main` takes the registry as an argument, so tests and BG-34's fake-client run inject theirs.

**Rationale:**
- Two kinds of entry make the difference between a synchronous policy and an asynchronous agent explicit and typed, so `bot_seat` matches on them exhaustively, with no runtime protocol check (PZ112).
- A builder that takes a seeded source serves random bots and deterministic ones alike (`lambda _source: HeuristicPolicy()`), and keeps randomness injected (ADR-012, PZ201).
- An immutable registry is a global by key without global state (Y231, PZ208).

**Impact:** BG-32 adds `PolicyBot(name="heuristic", summary=..., build=lambda _source: HeuristicPolicy())` to `REGISTRY`; BG-33 adds `pubeval` the same way; BG-34 adds `AgentBot(name="claude", ...)`, perhaps only when the `llm` extra is installed, and its tests build a registry with a fake client through `REGISTRY.with_bot(...)`.

### Q004-SEATS
**Question:** How does one loop drive policies, agents and people?

**Decision:** Every player is a `Seat` with one synchronous method, `decide(request) -> Decision`.
- `PolicySeat` calls `policy_decision`, in-process: forced decisions and resignation answers are settled before the policy is asked, as in the pool's workers.
- `AgentSeat` runs the agent's `decide` on an `asyncio.Runner` that the command line opens once per run and closes at its end. There is no deadline: an agent keeps its own (BG-34 times out its calls).
- `TerminalSeat` asks a person.

The loop itself takes forced decisions (`forced_decision`), so policies, agents and people are asked only real choices, as the server's agents skip them.

**Rationale:** ADR-012 has the arena call policies directly, with no event loop or pool. An agent is asynchronous by contract, so one adapter waits on it; one runner per run keeps every decision on the same event loop, which network clients need (R005). People are seats too, so the terminal mode reuses the loop instead of copying it.

**Impact:** the loop knows only `Seat`. `decide` returns a decision that `to_command` checks against the request.

### Q005-SEEDS
**Question:** How does one seed make a run reproducible?

**Decision:**
- Every source is a `random.Random` seeded with a string derived from the run's seed (L003): one per game for the dice (one per pair with duplicate dice), and one per bot, used once when it is built.
- Bots are built once per run, and policies are stateless (ADR-012), so a game depends only on its dice and the bots.
- Without `--seed`, the command line draws one with `secrets` and prints it, so any run can be repeated.

**Rationale:**
- Python hashes a string seed with SHA-512, the same way on every platform and in every process.
- A source per game makes each game independent of the others and of the number of games: game 37 is the same in a run of 100 and in a run of 1,000.
- A random default gives a person new dice every time.

**Impact:** a deterministic bot meets the same dice in the same position with the same play, so a game is a function of its dice. The random bot is a fixed function of the state for the whole run (its key is drawn once), which is how BG-20 defined it.

### Q006-DUPLICATE-DICE
**Question:** What exactly is a duplicate pair?

**Decision:**
- Games `2k` and `2k + 1` draw their dice from the same source, so they get the same opening roll and the same rolls, in the same order.
- The bots swap colours between them; in both modes, the first bot plays White in even games and Black in odd ones.
- With `--duplicate`, `--games` must be even; the default is rounded up to whole pairs.

**Rationale:** the opening roll gives White's die first and Black's second, so the same opening makes the same colour start, and turns then alternate: each colour gets the same rolls in both games, and swapping the colours gives each bot the rolls the other had. That cancels most of the dice's luck: what remains is the difference in play, measured by the points per game over pairs (Q007).

**Impact:** the M4 gating plays 10,000 games as 5,000 pairs. Without `--duplicate`, colours still alternate, which costs nothing and removes any colour bias.

### Q007-STATISTICS
**Question:** Which intervals does the report give?

**Decision:**
- **Win rate**: the first bot's wins over the games, with the Wilson score interval at 95%.
- **Points per game**: the mean of the first bot's signed points, with the normal approximation `mean ± z·s/√n` at 95%. The units are the games, or the pairs with duplicate dice, each pair counting the mean of its two games. With fewer than two units there is no interval.
- The quantile is `statistics.NormalDist().inv_cdf(0.975)`, about 1.96.
- The tallies give each bot's wins, gammons and backgammons won, and points won.

**Rationale:**
- The Wilson interval keeps its coverage near 0% and 100%, where the 90% gate sits, and never leaves [0, 1]; the simpler Wald interval collapses to a point when a bot wins every game.
- Points per game is a mean of bounded values (at most 3 a game without the cube), so with hundreds of units the normal approximation is sound.
- With duplicate dice, the pair is the independent unit; computing the interval over pairs is what shows the variance that the pairing removes.
- The Wilson interval still treats games as independent in duplicate mode, which is usually conservative there (R003); the report says which method each interval uses.

**Impact:** BG-33's "beats Random with 95% confidence" reads the win-rate interval's lower end; M4's gate reads the points-per-game interval over pairs.

### Q008-OUTPUT-STREAMS
**Question:** The same seed must give identical results, but a report of games per second cannot be identical. Where does each go?

**Decision:** The results go to standard output: the header, the table, the points per game and the methods. The timing goes to standard error, after the run: the games, the seconds and the games per second. It is left out when a person plays, since it would measure the person.

**Rationale:** two runs can then be compared with `diff` or a test on standard output alone, and the speed is still reported. Diagnostics on standard error is the usual split for command-line tools.

**Impact:** `uv run backgammon-arena random random --games 1000 --seed 1 > a.txt` twice gives identical files.

### Q009-TERMINAL-MODE
**Question:** How does a person play a bot?

**Decision:**
- `human` is a reserved contender name: `backgammon-arena human random` seats a person as the first contender, `backgammon-arena random human` as the second, and `human human` makes a hot-seat game. The defaults: one game, a random seed.
- A narrator tells the game by colour: the opening roll, each roll and play, a turn that passes, the win and its points.
- Before each choice the person sees the board from their own side, the dice and the legal plays numbered from 1, in notation. They type a number, or a play in notation (Q010). Forced decisions are taken for them.
- `q`, `quit` or the end of the input ends the session; the completed games are reported.
- The console echoes answers read from a non-interactive input, so a piped session reads like a played one.

**Rationale:** the person is a seat (Q004), so the session runs the arena's own loop and the decider checks every command. Choosing among numbered legal plays can never produce an illegal play; typing notation is matched against the same list, never applied to a board (ADR-003).

**Impact:** BG-32's manual test is `uv run backgammon-arena human heuristic`. The terminal seat can also answer cube and resignation requests by name, though the arena's settings never ask for them.

### Q010-NOTATION
**Question:** How are plays written and read?

**Decision:**
- They are written as the engine's tests write them (BG-8's goldens): one move per die, in the order of `legal_plays()`, such as `13/7* 8/7`, `bar/22` and `2/off(6)`.
- Read texts are matched by net movement, then by exact moves (L007), so the order, the hit marks, chained moves (`24/18/13`) and joined moves (`24/13`) are all accepted when they name one play.
- Counts in parentheses are not read as repetitions: in this notation `(6)` after `off` is a die.

**Rationale:** the engine has no public formatter (only its tests' `builders.notation`), so the AI package writes its own, and the tests check that both agree on drawn positions. Matching against the legal plays keeps every rule in the engine.

**Impact:** `backgammon_ai.notation` serves the terminal now and BG-34's prompt later. If the server or the protocol ever needs notation, it can move into the engine.

### Q011-CUBE-AND-RESIGNATIONS
**Question:** What about the cube and resignations?

**Decision:** The cube is off (`max_cube=1`), so roll requests are forced and nobody doubles. Policy bots never offer to resign (ADR-012), and the terminal offers no resignation command.

**Rationale:** Q001. Resignations by people belong to the server's game (BG-22 and later), not to a measuring tool.

**Impact:** gammons and backgammons are always played out, so the tallies show them as they happen.

### Q012-SPEED
**Question:** Is the loop fast enough, and should it be optimised here?

**Decision:** No optimisation in this ticket. 1,000 Random-against-Random games are timed, and the profile is recorded in the plan and on the arena page (R001).

**Rationale:** the profile puts the time in the engine (generating the legal plays three times a turn, applying plays twice), not in the arena: an optimisation belongs to the engine and to the server, which pays the same cost, in their own ticket (PY600, PY601).

**Impact:** the arena reports its speed on every bot-only run. BG-32's 1,000-game run is dominated by the heuristic's own evaluation and the same engine costs.

### Q013-ERRORS
**Question:** Which errors does the arena raise?

**Decision:**
- `ArenaError(AiError)` is the base of the arena's errors, in `arena/errors.py`:
  - `UnknownBotError` (also `LookupError`);
  - `EndlessGameError`;
  - `PlayerQuitError`, raised by the terminal seat when the person quits, and caught by the command line;
  - `InvalidSampleError` (also `ValueError`).
- `NotationError(AiError, ValueError)` joins `backgammon_ai.errors`, next to the notation.
- Settings that cannot work (zero games, odd duplicate runs, duplicate or reserved bot names) raise the existing `InvalidConfigurationError`, whose docstring widens to the arena.

**Rationale:** one hierarchy rooted in `AiError` (PY501, PY507), precise types for precise reasons; quitting is a deliberate stop, carried by an exception from deep in the loop to the command line.

**Impact:** the command line catches `PlayerQuitError` and `KeyboardInterrupt`; usage errors are argparse's.

### Q014-IMPORT-CONTRACTS
**Question:** Which import contracts arrive with the arena?

**Decision:**
1. **The arena plays bots in-process** (forbidden): `backgammon_ai.arena` never imports `backgammon_ai.pool`, `backgammon_ai.policy_agent`, `concurrent` or `multiprocessing`.
2. **Nothing imports the arena** (protected, no allowed importer): it stays the outer layer. The training package will be its first allowed importer when the M4 gating reuses the duplicate-dice runner.
3. `backgammon_ai.notation` joins the sources of "The AI contracts stay light".

The existing contract already keeps the whole AI package off the protocol, the server and the web and database stacks.

**Rationale:** the ticket's "fully offline, on the engine and the decider" and ADR-012's "the arena calls policies directly" become checks; the second contract keeps the dependencies pointing inwards.

**Impact:** the root `pyproject.toml` gains two contract blocks and one list entry.

### Q015-COMMAND-LINE
**Question:** What does the command look like?

**Decision:**

```text
backgammon-arena FIRST SECOND [--games N] [--seed S] [--duplicate]
```

- `FIRST` and `SECOND` are registered bots or `human`; argparse checks them against the choices.
- `--games` is a positive integer: by default 100, or 1 when a person plays, rounded up to whole pairs with `--duplicate`.
- `--seed` is an integer, drawn at random when missing.
- `--duplicate` plays pairs.
- `--help` ends with the registered bots and their summaries.
- Exit status: 0 when done (also when a person quits), 2 for a usage error, 130 after Ctrl-C.

**Rationale:** the ticket's own usage line, with defaults that make `backgammon-arena human random` a one-word session; argparse gives checked choices, usage errors and help for free.

**Impact:** `main` is testable with injected streams and registry, and returns the exit status for the console script.

### Q016-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** small, additive edits only:
- `backend/ai/pyproject.toml`: a `[project.scripts]` table with `backgammon-arena`;
- the root `pyproject.toml`: two contract blocks after the AI's, and `backgammon_ai.notation` appended to a contract's sources;
- `AGENTS.md`: one quick-reference line;
- `.knowledge/index.md`: the AI chapter's description mentions the arena;
- `uv.lock`: whatever `uv sync` writes, if anything.

**Rationale:** BG-22 and BG-23 run in parallel; additive edits keep the rebase mechanical.

**Impact:** each edit is listed in the final report.

### Q017-DOCS
**Question:** Where is the arena documented?

**Decision:**
- `.knowledge/03-ai/04-arena.md`: running it, the game unit, the numbers and their intervals, duplicate dice, seeds, playing a bot yourself, adding a bot, speed, and how it is tested.
- The chapter's `index.md` lists it; `03-bot-ladder.md` and `01-agent-contracts.md` point to it.
- The command's `--help`, the module docstrings (rendered in the API reference) and the AI README cover the rest.

**Rationale:** the ticket's DoD asks for the CLI help and the AI docs page; the chapter is mirrored into the docs site.

**Impact:** `make docs` renders the page and the arena's API reference with warnings as errors.
