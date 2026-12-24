# Spec: Evaluator contract and expectiminimax n-ply search

**File:** `.knowledge/artifacts/tickets/BG-47/spec.md`
**Task ID:** BG-47
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Add the search rung of the bot ladder (FR-302) to `backgammon_ai`:
  - **An evaluator contract.** `Evaluator` scores a batch of positions, each for its side on roll, on one fixed scale: the cubeless equity, in points per game (Q001). A `Position` is the two sides' counts, the side on roll first (Q004).
  - **The search.** `play_values` values each play of a roll by expectiminimax over the opponent's 21 distinct rolls, to any depth, with a top-k filter (Q005, Q006); a finished game scores its exact cubeless result. `SearchPolicy(evaluator, plies, top_k)` plays the best value as a `Policy`, with the baseline cube rule (Q010).
  - **The evaluators.** `HeuristicEvaluator` turns BG-32's evaluation into an equity: a two-sided score, calibrated on self-play games (Q002). `PubEvalEvaluator` adapts BG-33's PubEval, whose scores turn out to rank plays but not positions (Q003).
  - **The arena.** The search bots are registered, and a duplicate-dice run shows the 1-ply bot beating its own 0-ply evaluator with 95% confidence (Q011).
- **Problem.**
  - The ladder's M3 rung, and the milestone's "1-ply beats 0-ply" gate, need a search that looks past the play: what the opponent can roll and reply.
  - Expectiminimax averages and compares values of different positions, reached after different rolls, and of both sides. Neither BG-32's score nor PubEval's is such a value: the ticket's open question. This spec settles it with measurements: the contract's scale and perspective, and how each existing evaluation becomes one.
  - The search must stay a `Policy`: picklable, stateless and fast enough to answer within `PolicyAgent`'s deadline (5 s) in the pool (ADR-012).
- **Goals.**
  - One contract that the heuristic plugs into now and the M4 network later, without changing the search.
  - A plain, obviously right reference search, which BG-48's fast search (batched evaluation, a transposition table, a time budget) is checked against.
  - A gate measured honestly: the command, the seed, the games, the time.
  - The speed of a 1-ply decision measured on fixed positions, to set the default depth of a later server seat.

## Success Criteria

- **S001-EVALUATOR-CONTRACT**: an `Evaluator` protocol scores a sequence of positions, each for its side on roll, and returns their values in order; the scale and the perspective rule are fixed here (Q001); `HeuristicEvaluator` adapts BG-32's evaluation and `PubEvalEvaluator` BG-33's (AC 1).
- **S002-EXPECTIMINIMAX**: `SearchPolicy(evaluator, plies, top_k)` implements `Policy`. At 0 plies it plays the play whose resulting position evaluates best; at n plies it values each play by the average, over the opponent's 21 rolls (a double weighs 1/36, any other roll 2/36), of the opponent's best reply searched at n - 1 plies (AC 2).
- **S003-FILTER-RESULTS-TIES**: a top-k filter (k = 8 by default) searches only the k plays with the best 0-ply values; a finished game scores its exact cubeless result; ties go to the lowest play id (AC 3).
- **S004-PROPERTIES**: the policy always returns a legal play; with k covering every play, its 1-ply values and choice equal a brute-force expectiminimax written for the test; the roll weights sum to one (AC 4).
- **S005-CUBE-AND-RESIGNATIONS**: cube answers follow the baseline rule of BG-32 (Q003 there); resignation offers are answered by ADR-012's shared rule (AC 5).
- **S006-ARENA-AND-GATE**: the arena registers the search bots; a duplicate-dice run shows `heuristic-1ply` beating `heuristic-0ply` with the lower end of the points-per-game interval above zero, recorded with the command, the seed, the games and the time; a short run is part of the suite (AC 6).
- **S007-SPEED**: the time of a 1-ply decision is measured on a fixed set of positions and recorded here (N002); it sets the default depth of a later server seat (AC 7).
- **S008-QUALITY-GATES**: `make check`, `make test-properties`, `make docs` and `uv run lint-imports` pass; the backend coverage stays at least 90%, the engine at 100%, and the AI package at 100% (DoD).
- **S009-DOCUMENTED**: reST docstrings; a page on the evaluator and the search in the "AI players" chapter; the bot ladder, the chapter index, the master index and the AI README follow (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-POSITION**: `Position(on_roll, opponent)`, a named tuple of the two sides' counts, each in its own numbering, the side on roll first (M001, Q004). It has no colour: the same position arises whichever side is White.
- **F002-EVALUATOR**: `Evaluator`, a `typing.Protocol` with one method, `evaluate(positions: Sequence[Position]) -> Sequence[float]`: one value per position, in order, each the cubeless equity of the position's side on roll (Q001). Implementations are picklable and keep no state, like policies.
- **F003-ROLLS**: `ROLLS`, the 21 distinct rolls in a fixed order, each a `Roll(dice, ways)` with `ways` the ordered rolls of two dice that give it: 1 for a double, 2 otherwise, out of `ORDERED_ROLLS` (36) (M002, Q006).
- **F004-CHILD-AND-RESULT** (L001, L002):
  - `child(position, play) -> Position`: the position after the side on roll plays `play`, seen by the next side on roll;
  - `points_won(position) -> int`: the points the side that has just played has won by bearing off its last checker (1, 2 or 3, by the engine's levels), or 0 while the game goes on.
- **F005-SEARCH** (L003, L004, Q005): `Expectiminimax(evaluator, *, top_k=8, variant=STANDARD)` holds a search's settings, and each call names its depth:
  - `play_values(position, plays, *, plies) -> tuple[float | None, ...]`: the value of each play for the side on roll, searched `plies` deep; `None` for a play the filter leaves out;
  - `position_value(position, *, plies) -> float`: the value of a position for its side on roll, searched `plies` deep.
- **F006-SEARCH-POLICY**: `SearchPolicy(evaluator, plies=1, top_k=8)` implements `Policy` (C004, L005):
  - `choose_play` returns the id of the play with the highest value from `play_values`; among equal values, the lowest id;
  - `cube_action` and `respond_double` return `baseline_cube_action` and `baseline_double_response` (Q010);
  - it refuses a negative depth or a filter below one with `InvalidConfigurationError`, and holds only its three settings.
- **F007-HEURISTIC-EVALUATOR**: `HeuristicEvaluator()` values a position for its side on roll from BG-32's evaluation (Q002, L006):
  - `position_score(position) -> float`: the two-sided score of the side that has just played, in pips: its whole evaluation, minus the opponent's own assets;
  - the equity: `tanh((ROLL_VALUE - score) / (2 × SCALE))`, the calibrated chance of winning turned into a cubeless equity for the side on roll.
- **F008-PUBEVAL-EVALUATOR**: `PubEvalEvaluator()` values a position for its side on roll from PubEval's score of the side that has just played, by a decreasing logistic transform; `pubeval_array(position)` builds the reference's `pos[]` from the counts (Q003, L007).
- **F009-HEURISTIC-ON-COUNTS**: `backgammon_ai.policies.heuristic` gains a public `features_from_counts(mine, theirs) -> Features`: `features` on the two sides' counts, which a position holds without a board (Q013).
- **F010-ARENA-ENTRIES**: `REGISTRY` gains `heuristic-0ply` and `heuristic-1ply`, after `pubeval` (Q011).
- **F011-EXPORTS**: `backgammon_ai.search` exports every public name of its modules; `backgammon_ai.evaluators` exports its evaluators and their scoring functions. The package root leaves both to their packages, as it does the arena, and says so in its docstring (Q012).
- **F012-IMPORT-CONTRACTS**: import-linter keeps the search on the evaluator contract: `backgammon_ai.search` imports no concrete evaluator, no concrete policy and not the arena; the search and the evaluators join the "AI contracts stay light" contract (Q012).
- **F013-DOCS**: `.knowledge/03-ai/07-search.md` explains the contract, the scale, the evaluators and their calibration, the search, the filter, the speed and the gate; the chapter's `index.md`, the bot ladder, the master index and `backend/ai/README.md` follow (Q016).

**Non-Functional Requirements**

- **N001-PURE-AND-DETERMINISTIC**: the search, the evaluators and the policy are pure functions of their arguments and settings (PY302): no randomness, no clock, no state between decisions. Sums run in the fixed order of `ROLLS`, so the same request gets the same play in every process.
- **N002-SPEED** (Q009): a 1-ply decision with the default filter, measured on this machine and recorded in the plan and here: on positions from games, the median, the 99th percentile and the slowest; on crafted worst cases, each decision. A 1-ply decision on positions from games stays well inside the 5 s deadline; one generous test bounds a typical decision. Measured: median 64 ms, 99th percentile 310 ms, slowest 674 ms over 2,433 decisions at a load average of 7 to 14 (Q009).
- **N003-ALWAYS-LEGAL**: `choose_play` always returns the id of one of the request's plays, whatever the evaluator returns; `policy_decision` checks it anyway (ADR-012).
- **N004-NO-NEW-DEPENDENCIES**: the standard library and the engine only; numpy is not needed (Q009), and nothing is added to `uv.lock`.
- **N005-TYPES-AND-VALUES**: mypy `--strict` with no `Any`; `Position` and `Roll` are named tuples (PY114); constants are `Final` (PY108); the policy and the evaluators use `__slots__` (PY606).
- **N006-COVERAGE**: the AI package stays at 100% line and branch coverage; the backend at least 90%; the engine at 100%.
- **N007-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples where they help (PY405, Y413).
- **N008-PICKLABLE-AND-STATELESS**: `SearchPolicy` and both evaluators pickle, and a pickled copy, in-process or in a spawned worker, decides exactly as the original (ADR-012).
- **N009-TESTS-STAY-QUICK**: nothing slow is a unit test (Z305): properties run on small positions, the arena smoke run plays two games, and the gate run is recorded, not run by the suite.

**Dependencies**

- **D001-AI-CONTRACTS** (BG-20): `Policy`, `CubeAction`, `DoubleResponse`, `DecisionRequest`, `policy_decision`, `PolicyPool`, `InvalidConfigurationError`.
- **D002-ARENA** (BG-31): `REGISTRY`, `PolicyBot`, `main`, `play_series`, `Series`, `summarize`; its cubeless single money games (Q001 there) and duplicate dice.
- **D003-HEURISTIC** (BG-32): `Features`, `features`, the private `_features` behind the new `features_from_counts`, `baseline_cube_action`, `baseline_double_response`.
- **D004-PUBEVAL** (BG-33): `pubeval_score`, `is_race`, `pubeval_position` (the reference the counts version is checked against), `PubEvalPolicy`.
- **D005-ENGINE**: `Board`, `Counts`, `Dice`, `DIE_FACES`, `Play`, `PlayId`, `Side`, `Variant`, `STANDARD`, `BAR`, `OFF`, `WinLevel`, `legal_plays`; `apply_play`, `win_level` and the engine tests' `strategies` in tests.
- **D006-PARALLEL-TICKETS**: BG-34 adds `backgammon_ai/llm/` and registers `claude` in the arena's registry; BG-26 works in the frontend; BG-35 in the server. Shared files get small, additive edits, each listed in the hand-off (Q015).
- **D007-DOWNSTREAM**:
  - BG-48 makes the search fast (batched evaluation per chance node or level, a transposition table keyed by the position and the plies left, a time budget) and checks it against `play_values` and `position_value`;
  - the M4 TD network implements `Evaluator`: its five outputs give the cubeless equity directly (Q001);
  - a server seat for the search bot (M5) takes its default depth from N002.

**Edge Cases**

- **E001-SINGLE-PLAY**: a request with one play gets id 0 (the arena and the agent never ask; the method stays total).
- **E002-EMPTY-PLAY**: a roll that allows no move gives one empty play: its child is the same counts with the sides swapped, at the root and inside the tree.
- **E003-FINISHED-AT-THE-ROOT**: a play that bears off the side's last checker scores its exact result, +1, +2 or +3, at any depth, and the evaluator never sees it.
- **E004-FINISHED-INSIDE**: an opponent's reply that bears off its last checker scores its exact result inside the expectation.
- **E005-NOTHING-TO-EVALUATE**: when every play of a roll finishes the game, the evaluator is not called.
- **E006-TIES**: plays with equal values: the lowest id; the filter keeps, of equal 0-ply values, the lowest ids.
- **E007-FILTER-BOUNDS**: `top_k` at or above the number of plays searches every play; `top_k = 1` searches the 0-ply best only.
- **E008-ZERO-PLIES**: at 0 plies nothing is filtered: every play has its 0-ply value.
- **E009-VARIANTS**: positions of a variant with fewer than 15 checkers: the search builds its boards with the root's variant, and nothing assumes 15 checkers.
- **E010-UNREACHABLE-POSITIONS**: boards no game reaches, such as an opponent with every checker already off: the search stays total and returns a legal play.
- **E011-HITS-IN-THE-TREE**: hits send checkers to the bar inside the tree, so later rolls must enter first: the engine's move generator applies every rule.
- **E012-INVALID-SETTINGS**: a negative depth, a filter below one, or a value that is not a whole number (`True` included) is refused with `InvalidConfigurationError`, by the policy and by the search functions.
- **E013-MANY-PLAYS**: doubles in spread positions give a thousand plays or more at a node: measured (N002).

**Out of Scope**

- Batched evaluation across a chance node, a transposition table, iterative deepening and a time budget: BG-48. This ticket evaluates each decision node's positions in one call, the contract's natural grain (Q008).
- A 2-ply bot in the arena: the search works at any depth, but 2-ply takes seconds a decision in pure Python (measured, Q009) until BG-48.
- The cube and resignations from the search's values: M4's `CubeStrategy`; the baseline rule until then (Q010).
- Gammon-aware evaluation: the heuristic knows nothing of gammons; the M4 network's outputs bring them (Q001).
- A search bot people can pick in the product: the bot picker is M5 (US-17).
- Changing BG-32's evaluation or its weights: only a counts-level entry point is added (Q013).

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves up: the roll table; positions, children and finished games; the search at 0 plies, then n plies, then the filter; the policy; the heuristic evaluator and its calibration; the PubEval adapter; the arena entries, the exports and the import contracts; the brute-force and pool cross-checks; the timings, the gate and the docs.
- **The contract first, measured.** The open question is settled by measurement before any code (Q001 to Q003): calibration curves of each candidate evaluation against the results of 2,000 self-play games, and duplicate-dice arena runs of each candidate at 1-ply against 0-ply, on seeds other than the gate's.
- **A plain reference search.** The search is written to be obviously right, as the engine's reference move generator is: one recursion, `play_values` and `position_value` calling each other, colour-free positions, the engine's own move generator at every node. BG-48 checks its fast search against it.
- **The engine's rules.** The legal plays at every node come from `legal_plays`, so the search never writes a rule. Children are computed on counts, as BG-32's and BG-33's policies do; properties check them against the engine's `apply_play` and the finished results against its `win_level`.
- **Technology.** Pure Python and the standard library. No package is added.
- **Integration points.**
  - New packages: `backend/ai/src/backgammon_ai/search/` (`evaluator.py`, `rolls.py`, `expectiminimax.py`, `policy.py`) and `backend/ai/src/backgammon_ai/evaluators/` (`heuristic.py`, `pubeval.py`).
  - New tests: `test_search.py`, `test_search_properties.py`, `test_search_policy.py`, `test_evaluators.py`, and the helper module `ai_test_evaluators.py`.
  - Changed in the AI package: `policies/heuristic.py` (one public function), `policies/__init__.py` and `__init__.py` (a docstring sentence each), `arena/registry.py`, `README.md`. The existing tests are left alone: the search bots' registration and `--help` are tested in `test_search_policy.py`.
  - Root `pyproject.toml`: one import contract, and the light-contracts list.
  - Docs: `.knowledge/03-ai/07-search.md`, `index.md`, `03-bot-ladder.md`; `.knowledge/index.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package depends on the engine only; the search depends on the evaluator contract, never on a concrete evaluator)
- `ADR-003 - Server-authoritative legal-move graph` (a bot names its play by its id among `legal_plays()`)
- `ADR-012 - Policy/Agent split and the process pool` (policies are pure, stateless and picklable; the deadline and the fallback; the resignation rule)

No new ADR: the blueprint fixes the search's design (Component 5, Decision 12), and the contract's scale is local to the AI package, settled here (Q001).

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y104-DEPENDENCY-INVERSION and Y103-DEPENDENCY-INJECTION: the search defines the `Evaluator` port and receives an evaluator; it never imports one.
  - Y114-ADAPTER-PATTERN: `HeuristicEvaluator` and `PubEvalEvaluator` adapt the existing evaluations to the contract.
  - Y220-STRATEGY-PATTERN: `SearchPolicy` is one more `Policy`; evaluators are interchangeable strategies inside it.
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: the contract, the rolls, the recursion and the policy each have a module.
  - Y314-MAGIC-NUMBERS: the calibration's constants are named, with their measurement.
  - Tests: Y404-PARAMETRIZE (finished levels, settings, filters), Y414-PROPERTY-TESTING (legal, deterministic, brute force, children, results), Y406-INTEGRATION-TESTS (arena, pool), Y413-DOCTEST, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z113-SPECULATIVE-GENERALITY: no transposition table, no batching across nodes, no time budget (BG-48); no configurable calibration.
  - Z101-CIRCULAR-DEPS and Z100-TIGHT-COUPLING: the search knows evaluators only through the contract, enforced by import-linter.
  - Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING: in-memory test evaluators, real requests, a real pool, a brute force on the engine's boards.
  - Z305-SLOW-TESTS: small positions for the brute force; two games in the arena smoke run.
- **Python:**
  - PY102-USE-PROTOCOLS (`Evaluator`), PY114-NAMEDTUPLE-TYPES (`Position`, `Roll`), PY302-PURE-FUNCTIONS, PY317-RECURSION (the depth is bounded by `plies`), PY108-FINAL, PY606-SLOTS, PY319-IMMUTABLE-COLLECTIONS.
  - PY600-PREMATURE-OPTIMIZATION and PY601-PROFILE-FIRST: timings measured, speed left to BG-48.
  - PY201-PUBLIC-API, PY202-EXPLICIT-EXPORTS, PY400 to PY405, PY507-CUSTOM-EXCEPTIONS (`InvalidConfigurationError`).
- **Python anti-patterns avoided:** PZ201-GLOBAL-STATE (the roll table is a tuple), PZ113-MIXED-SYNC-ASYNC (synchronous only), PZ200-MUTATING-ARGUMENTS (children are new tuples).

## Detailed Component Design

- **C001-EVALUATOR-CONTRACT**: `backgammon_ai/search/evaluator.py`.
  - **A001-POSITION**: `Position(on_roll: Counts, opponent: Counts)` (M001).
  - **A002-EVALUATOR**: `Evaluator.evaluate(positions: Sequence[Position]) -> Sequence[float]` (Q001).
  - **Follows:** PY102, PY114, Y104. **Avoids:** Z113.
- **C002-ROLLS**: `backgammon_ai/search/rolls.py`.
  - **A003-ROLLS**: `Roll(dice: Dice, ways: int)` with `weight` (`ways / 36`); `ROLLS`; `ORDERED_ROLLS = 36` (M002).
  - **Follows:** PY114, PY108, PY319.
- **C003-EXPECTIMINIMAX**: `backgammon_ai/search/expectiminimax.py`.
  - **A004-CHILD**: `child(position, play) -> Position` (L001).
  - **A005-POINTS-WON**: `points_won(position) -> int` (L002).
  - **A006-PLAY-VALUES**: `Expectiminimax(evaluator, *, top_k=DEFAULT_TOP_K, variant=STANDARD).play_values(position, plays, *, plies) -> tuple[float | None, ...]` (L003).
  - **A007-POSITION-VALUE**: `Expectiminimax(...).position_value(position, *, plies) -> float` (L004).
  - `check_settings(plies, top_k)`; the constructor checks the filter, and each method the depth, raising `InvalidConfigurationError` (E012). `DEFAULT_TOP_K = 8`.
  - **Follows:** PY302, PY317, Y104. **Avoids:** Z100, Z113, PZ200.
- **C004-SEARCH-POLICY**: `backgammon_ai/search/policy.py`.
  - **A008-SEARCH-POLICY**: `SearchPolicy(evaluator, plies=DEFAULT_PLIES, top_k=DEFAULT_TOP_K)`, `__slots__ = ("evaluator", "plies", "top_k")`; `choose_play` (L005), `cube_action`, `respond_double`.
  - `DEFAULT_PLIES = 1` (Q009).
  - **Follows:** Y220, PY102 (subclasses `Policy` with `@override`), PY606. **Avoids:** PZ201.
- **C005-HEURISTIC-EVALUATOR**: `backgammon_ai/evaluators/heuristic.py`.
  - **A009-POSITION-SCORE**: `position_score(position) -> float` (L006).
  - **A010-HEURISTIC-EVALUATOR**: `HeuristicEvaluator()`, `__slots__ = ()`.
  - The calibration's constants, `SCALE` and `ROLL_VALUE`, public and documented with their measurement (M003, Q014).
  - **Follows:** Y114, Y314, PY302. **Avoids:** Z113.
- **C006-PUBEVAL-EVALUATOR**: `backgammon_ai/evaluators/pubeval.py`.
  - **A011-PUBEVAL-ARRAY**: `pubeval_array(position) -> PubEvalPosition`: `pubeval_position` on counts, for the side that has just played.
  - **A012-PUBEVAL-EVALUATOR**: `PubEvalEvaluator()`, `__slots__ = ()` (L007).
  - **Follows:** Y114, PY302.
- **C007-WIRING**:
  - `policies/heuristic.py` gains `features_from_counts` (F009);
  - `arena/registry.py` registers the search bots (F010);
  - `search/__init__.py` and `evaluators/__init__.py` export the names; the root's and the policies' docstrings say where they live (F011);
  - the root `pyproject.toml` holds the import contracts (F012).

**Module graph** (acyclic, Z101): `search.evaluator` and `search.rolls` import the engine; `search.expectiminimax` imports them and the engine; `search.policy` imports `search.expectiminimax`, the policy contract and `policies.cube_baseline`; `evaluators.heuristic` imports `search.evaluator` and `policies.heuristic`; `evaluators.pubeval` imports `search.evaluator` and `policies.pubeval`; `arena.registry` imports both packages.

**Algorithms**

- **L001-CHILD**: copy the side on roll's counts (the mover) and its opponent's; for each move of the play, take a checker from `from_point` to `to_point`, and, for a hit, take the opposing checker on `25 - to_point` to its bar; return `Position(on_roll=other, opponent=mover)`. The plays come from `legal_plays`, so nothing is checked again.
- **L002-POINTS-WON**: the side that has just played is `position.opponent`. While it has a checker on the board or the bar (`opponent[OFF] < sum(opponent)`), 0. Otherwise the level of its win, by the engine's rule (`win_level`): a single game (1) if the loser, `position.on_roll`, has borne off a checker; a backgammon (3) if it has not and still has one on its bar or in the winner's home board (its points 19 to 24); a gammon (2) otherwise.
- **L003-PLAY-VALUES**: for the side on roll of `position`, with `plays` legal plays of its roll and `plies ≥ 0`:
  1. the children: `child(position, play)` for each play, in id order;
  2. the 0-ply values, for the side on roll: a finished child scores `+points_won(child)`; the others are evaluated in one call, `evaluator.evaluate(unfinished)`, and each scores minus its value (the child's side on roll is the opponent: zero-sum);
  3. at 0 plies, return the 0-ply values;
  4. otherwise keep the `top_k` plays with the highest 0-ply values, ties to the lowest ids; each kept play scores `+points_won(child)` if finished, else `-position_value(child, plies)`; the others are `None`.
- **L004-POSITION-VALUE**: for the side on roll of `position`, searched `plies` deep:
  - a finished position (the side that has just played has won) scores `-points_won(position)`;
  - at 0 plies, the evaluator's value, `evaluator.evaluate([position])[0]`;
  - otherwise, with a board built from the position (the side on roll as White, the root's variant), for each roll of `ROLLS` in order: its plays `legal_plays(board, WHITE, roll.dice)`, their `play_values(..., plies - 1)`, and the best of them; the value is `Σ ways × best / 36`, summed in the roll order.
- **L005-CHOICE**: `choose_play` builds the root position from the request (`board.counts(side)`, `board.counts(side.opponent)`) and an `Expectiminimax` with the policy's evaluator and filter and the board's variant, calls its `play_values` with the request's plays at the policy's depth, and returns the first id with the highest value among those not `None`.
- **L006-HEURISTIC-EQUITY**: for `position`, with `X` the side that has just played (`position.opponent`) and `Y` the side on roll:
  1. `mover = features_from_counts(X, Y)` and `other = features_from_counts(Y, X)`: BG-32's terms from each side's point of view;
  2. `score = mover.total - (other.points + other.prime + other.back + other.borne_off + other.bear_in)`: X's whole evaluation minus Y's own assets. The race and the bar already count both sides, with opposite signs; the blots count for X only, whose opponent is about to roll;
  3. the chance that X wins, calibrated on self-play games, is `σ((score - ROLL_VALUE) / SCALE)`; the cubeless equity of Y, which knows nothing of gammons, is `1 - 2σ(...)`, computed as `tanh((ROLL_VALUE - score) / (2 × SCALE))`.
- **L007-PUBEVAL-EQUITY**: for `position`, the reference's array of the side that has just played (`pubeval_array`), its score `pubeval_score(array, race=is_race(array))`, and the side on roll's equity `tanh((CENTRE - score) / (2 × SCALE))`, a decreasing function of the score with the constants of Q003.
- **L008-CALIBRATION** (Q014): self-play games of the 0-ply bot; for every position after a play that does not end the game, the score of the side that has just played and whether it went on to win; a logistic regression `P(win) = σ(a × score + b)` fitted by Newton's method; `SCALE = 1 / a` and `ROLL_VALUE = -b / a`. The log loss and a table of observed against predicted win rates by score decile check the fit.

## Data Model

- **M001-POSITION**: `Position(on_roll: Counts, opponent: Counts)`, a `typing.NamedTuple`.
  - Each field is one side's 26 counts in its own numbering, as `Board.counts` returns them.
  - **V001-POSITION-IS-THE-ENGINES-COUNTS**: built by the search from a board, or by `child`; nothing is checked again, since every count comes from the engine.
  - Immutable and hashable, so BG-48's transposition table can key on it with the plies left.
  - **Follows:** PY114, PY319. **Avoids:** Z108 (one named type for "a position seen by the side on roll").
- **M002-ROLL-TABLE**: `Roll(dice: Dice, ways: int)`, a named tuple with a `weight` property; `ROLLS: Final[tuple[Roll, ...]]`, the 21 rolls from 1-1, 1-2, ..., 1-6, 2-2, ..., to 6-6; `ORDERED_ROLLS: Final = 36`.
  - **V002-WEIGHTS**: `sum(roll.ways) == 36`, each double once with 1 way, each other roll once with 2 ways.
- **M003-CALIBRATION**: `SCALE` and `ROLL_VALUE` for the heuristic (pips), and PubEval's centre and scale (score units), `Final` floats with their measurement in their docstrings.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ROLL-TABLE**: 21 rolls, each pair of faces once, doubles with 1 way and others with 2, ways summing to 36, weights summing to exactly one (as fractions), in the documented order (F003, V002).
- **U002-CHILD**: a move, a hit (the opposing checker on its bar), bearing off, the empty play; the sides swap (F004, E002).
- **U003-POINTS-WON**: in progress (0); a single game, a gammon, a backgammon by the bar and by the winner's home board (F004, Y404).
- **U004-ZERO-PLY-IS-GREEDY**: at 0 plies, `play_values` returns minus the evaluator's values of the children, and exact results for finished ones; the policy picks the first highest (F005, F006, E008).
- **U005-ONE-PLY-BY-HAND**: with a constant evaluator, a position whose opponent bears off its last two checkers from its 6-point only with 3-3, 4-4, 5-5 or 6-6: every play is worth exactly `-4/36` (F005, E004).
- **U006-FILTER**: `top_k = 1` values the 0-ply best only; `top_k` above the number of plays values them all; the kept plays are the `top_k` best at 0 plies, ties to the lowest ids (F005, E006, E007).
- **U007-TIES**: a constant evaluator makes every play equal: the policy plays id 0; a single play is id 0 (F006, E001, E006).
- **U008-FINISHED-AT-THE-ROOT**: a play that bears off the last checker scores +1, +2 or +3 exactly, at 0 and 1 ply, and is chosen; the evaluator never sees a finished position (F005, E003, E005).
- **U009-ONE-PLY-AVOIDS-A-BLOT**: on a hand-built position the 0-ply heuristic evaluator leaves two blots in front of an opposing checker, which BG-32's shot model ignores while the opponent is on the bar; 1-ply sees the hits and plays safe (F005, F007).
- **U010-SETTINGS**: negative depths, filters below one and non-integers are refused by the policy and the search functions (F006, E012, Y404).
- **U011-CUBE-AND-RESIGNATIONS**: the policy's cube answers are the baseline's; resignation offers go through the shared rule (F006, S005).
- **U012-STATELESS-AND-PICKLABLE**: the policy and the evaluators have no instance dictionary; pickled copies decide the same (N008).
- **U013-HEURISTIC-EVALUATOR**: `position_score` on hand-built positions (each side's assets, the race, a blot); the equity's range, sign and monotony; the start position's value; an empty batch (F007, F009).
- **U014-PUBEVAL-EVALUATOR**: `pubeval_array` against `pubeval_position`; the equity decreases with the score; the 0-ply search on it plays as `PubEvalPolicy` when no play breaks contact (F008).
- **U015-REGISTRY-AND-EXPORTS**: the search bots are registered after `pubeval`, build `SearchPolicy` with the heuristic evaluator at 0 and 1 ply, and `--help` lists them; `backgammon_ai.search` exports exactly its modules' public names, `backgammon_ai.evaluators` its evaluators and scoring functions, and the package root none of them (F010, F011).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U016-CHILD-AND-RESULT-AGREE-WITH-THE-ENGINE**: on drawn positions and rolls, `child` gives the counts of the engine's `apply_play` board, and on finished boards `points_won` gives `win_level`'s multiplier (F004).
- **U017-LEGAL-AND-DETERMINISTIC**: on drawn small positions, the 1-ply choice names one of the plays, and the same request, asked twice and of a pickled copy, gets the same play (N001, N003, N008).
- **U018-BRUTE-FORCE**: on drawn small positions (few checkers, bear-offs), with `top_k` covering every play, the 1-ply values equal a brute-force expectiminimax over the 36 ordered rolls on the engine's boards (`apply_play`, `legal_plays`, `win_level`), within 1e-12, and the choice is one of its best plays (S004).
- **U019-ZERO-PLY-AND-FILTER**: on drawn positions, 0-ply values are the greedy values, and with any `top_k` the valued plays are exactly the `top_k` best at 0 plies (F005).

**Integration Test Scenarios**

- **I001-ARENA-SMOKE**: `main(["heuristic-1ply", "heuristic-0ply", "--games", "2", "--seed", "47", "--duplicate"])` exits 0 and reports both games (S006); the arena's own tests already check that a seed gives the same report every time.
- **I002-POOL-WORKER**: a spawned worker of a `PolicyPool` decides a few requests at 1 ply exactly as the policy does in-process (N008).
- **I003-TIMING**: a typical 1-ply decision, the best of three runs, stays under a generous bound (N002); the full timings are measured by a script outside the repository and recorded.
- **I004-GATE**: `uv run backgammon-arena heuristic-1ply heuristic-0ply --games N --seed S --duplicate`: the lower end of the points-per-game interval above zero; the output and the time recorded (S006).
- **I005-GATES**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass (S008).
- **I006-MANUAL**: a scripted session of `uv run backgammon-arena human heuristic-1ply` plays a game to its end (the ticket's manual test).

**Test Data Requirements**

- **T001-TEST-EVALUATORS**: `ai_test_evaluators.py`, importable by spawned workers: a constant evaluator and a pip-count evaluator, stateless and picklable.
- **T002-HAND-BUILT**: the bear-off of U005, the finished plays of U008, the blot position of U009, the hand-built positions of U013.
- **T003-DRAWN-POSITIONS**: the engine tests' `strategies` (positions and rolls), and a strategy of small positions (at most four checkers a side) for the brute force.
- **T004-STATES**: BG-20's `ai_test_matches` helpers for requests (`hand_built`, `game_on`, `board`, `resign_offered`).

## Risk Assessment

- **R001-THE-SCALE-IS-WRONG**: averaging a value that is not linear in the outcome biases the search. Impact high; probability medium. Mitigation: the scale is the cubeless equity, linear in the outcome's probabilities by definition; the heuristic's calibration is measured (log loss and deciles), and the gate measures the result (Q001, Q002).
- **R002-ONE-SIDED-SCORES**: an evaluation of one side's assets, negated for the other, loses the searcher's own structure at the leaves. Impact high; probability measured: it happened. Mitigation: the two-sided score (Q002).
- **R003-PUBEVAL-IS-NOT-A-VALUE**: PubEval's scores rank plays, not positions, so searching on them can play worse. Impact low (no PubEval search bot is registered); probability measured: it is so (Q003).
- **R004-SPEED-AND-THE-DEADLINE**: a 1-ply decision in a crafted, spread position, on a loaded machine, can pass the 5 s deadline; the agent then falls back to the heuristic bot (ADR-012). Impact low; probability low. Mitigation: measured (N002); BG-48's time budget.
- **R005-CALIBRATION-OVERFIT**: constants fitted on one set of games. Impact low (two constants, 100,000 positions); probability low. Mitigation: fitted on seeds other than the gate's, checked by deciles, rounded (Q014).
- **R006-SHARED-FILE-CONFLICTS**: BG-34 edits the registry, its doctest and the package root in parallel. Impact low; probability high. Mitigation: additive edits after `pubeval`, listed in the hand-off (Q015).
- **R007-TIMING-TESTS-UNDER-LOAD**: other agents' jobs load the machine. Impact medium; probability high. Mitigation: one timing test, a typical position, a bound far above the measured time, the best of three runs.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-48, the M4 network, the docs and later milestones can rely on them.

### Q001-VALUE-SCALE-AND-PERSPECTIVE
**Question:** Expectiminimax compares values of both sides' positions, but a heuristic score, or PubEval's, is not an equity. What scale and perspective does an evaluator use (the ticket's open question)?

**Decision:**
- **Perspective:** an evaluator values each position for its **side on roll**; the value for the other side is its negation.
- **Scale:** the **cubeless equity**: the points per game the side on roll expects in a single money game without the cube, from -3 to +3, a finite number. An evaluator that knows nothing of gammons stays between -1 and +1.
- **Finished games** are never evaluated: the search scores them exactly, +1, +2 or +3 for the side that bore off its last checker.

**Rationale:**
- The search averages values over the rolls and compares them across positions and across sides. The cubeless equity is linear in the chances of each result, so its average over the rolls is exactly the equity before the roll: the operation the search performs is the right one for this scale, and for no merely monotone score.
- Exact results must sit on the evaluator's scale: on a scale of points per game they do, with no conversion.
- A money game without the cube is zero-sum, so negation is the exact rule for the other side; the arena plays exactly that game (BG-31 Q001), so the gate measures what the search optimises.
- The M4 network's five outputs (the chances of winning, of a gammon and of a backgammon each way) give this equity directly, so it plugs in without a transform.

**Impact:** `Evaluator.evaluate` is documented with the scale; the search negates every child's value for the side that played into it; existing evaluations need an adapter that produces an equity (Q002, Q003).

### Q002-THE-HEURISTIC-AS-AN-EQUITY
**Question:** Does BG-32's score allow the negation rule, and if not, how is it wrapped?

**Decision:** It does not, measured: it is wrapped as a **two-sided score**, calibrated by a logistic fit.
1. `position_score(position)`: the side that has just played's whole evaluation, minus the opponent's own terms (made points, prime, back checkers, borne-off checkers and bear-in). The race and the bar already count both sides; the blots count for the side that has just played only, since its opponent rolls next.
2. `P(win) = 1 / (1 + exp(-(score - ROLL_VALUE) / SCALE))` for the side that has just played, with `SCALE = 22.9` pips and `ROLL_VALUE = 4.3` pips; the side on roll's equity is `1 - 2 P(win)`, computed as `tanh((ROLL_VALUE - score) / (2 × SCALE))`.

**Rationale** (every run in the scratch folder, never on the gate's seed):
- **Negation fails.** With the one-sided score negated (calibrated: scale 25.6, centre 17.8), the search at 1 ply lost to itself at 0 plies, which is the heuristic bot: −0.390 points per game over 100 duplicate-dice games on seed 301 (interval −0.623 to −0.157), and −0.305 over 400 games on seed 302 (−0.415 to −0.195). After the opponent's reply, the side to move is the searcher, and the one-sided score of the opponent at that leaf does not see the searcher's own points, prime and home board.
- **Calibration** on 102,127 positions of 2,000 heuristic self-play games (seed 101), log loss of a logistic fit of the result on the score: 0.527 for the one-sided score, 0.519 for the plain difference of both sides' scores (which doubles the race and counts the opponent's blots as if it were not about to roll), 0.498 for the two-sided score; 0.693 for a coin.
- **Arena**, 400 duplicate-dice games on seed 301, each construction at 1 ply against its own 0-ply play: the two-sided score with one logistic curve, +0.158 (+0.044 to +0.271); fitted instead to expected points with gammons (`2.38 tanh((score - 3.8) / 118)`), +0.083 (−0.032 to +0.197); with separate logistic fits for contact and races, +0.125 (+0.016 to +0.234). The two-sided logistic at 1 ply also beat the heuristic bot, +0.185 (+0.066 to +0.304); at 0 plies it plays about as the heuristic bot, +0.040 over 1,000 games (−0.007 to +0.087).
- **The final fit** is on the evaluator's own 0-ply self-play: 194,331 positions of 4,000 games (seed 101), log loss 0.490, its deciles within a few points of the observed win rates (the table is on the docs page). The scores met reach 264 pips, far from where the transform would round to ±1 (about 870 pips), so it orders every position the games reach.

**Impact:** `HeuristicEvaluator`, `position_score`, `SCALE` and `ROLL_VALUE` in `backgammon_ai.evaluators.heuristic`; at 0 plies the search on it is a new bot, `heuristic-0ply`, which plays the best two-sided score, not BG-32's bot; the gate compares 1 ply with this 0-ply bot, as the ticket asks ("the same evaluator at 0-ply").

### Q003-PUBEVAL-ADAPTER
**Question:** How does PubEval join the contract, and is it usable at 1 ply?

**Decision:** `PubEvalEvaluator` values a position for its side on roll by `tanh((CENTRE - score) / (2 × SCALE))`, a decreasing function of PubEval's score of the side that has just played, with the weights the position itself calls for (`CENTRE = 12.1`, `SCALE = 18.7`, the logistic fit on contact positions). It is **not** usable at 1 ply, and no search bot is built on it.

**Rationale:**
- PubEval's scores rank the plays of one roll, which is what Tesauro fitted them to do, but not positions: on 126,246 positions of 2,000 PubEval self-play games (seed 102), the logistic fit's log loss is 0.691 overall and 0.680 in contact, against 0.693 for a coin, and in races the fitted slope is negative: the race score falls as the chances of winning rise. The plain difference of both sides' scores does no better (0.689).
- In the arena PubEval's adapter at 1 ply lost 1.423 points per game to itself at 0 plies over 400 duplicate-dice games on seed 301 (interval −1.546 to −1.299; 47 wins in 400).
- The adapter still has uses: a second implementation that keeps the contract honest, and the vectorised evaluator BG-48's benchmark asks for. A decreasing transform keeps PubEval's choices at 0 plies, where no play breaks contact (the reference scores every play with the weights of the position before the roll).

**Impact:** `PubEvalEvaluator` and `pubeval_array` in `backgammon_ai.evaluators.pubeval`; a property checks the 0-ply choice against `PubEvalPolicy`; no `pubeval-1ply` in the arena; the docs explain why.

### Q004-POSITIONS
**Question:** What is a position for the evaluator and the search?

**Decision:** `Position(on_roll, opponent)`, a `NamedTuple` of the two sides' counts, each in its own numbering, the side on roll first. It has no colour and no variant.

**Rationale:**
- Counts are the engine's own representation of a side's checkers, and every evaluator here works on them (BG-32's evaluation, PubEval's array, the M4 network's encoding, which is always from the side on roll).
- A `Board` validates on every construction and carries a colour; the search needs boards only to ask the engine for legal plays, which it builds once per node with the side on roll on White (the rules are the same for both colours).
- A named tuple is immutable, hashable (BG-48's transposition table keys on it) and cheap to build (PY114). No count needs the variant: a side's checkers are `sum(counts)`.

**Impact:** `child` returns positions; the search takes the root's variant to build its boards.

### Q005-THE-SEARCH
**Question:** What exactly does the search compute?

**Decision:** The recursion of L003 and L004, with these rules:
- a play is worth minus the value of its position for the opponent; at 0 plies that value is the evaluator's, deeper the average over the 21 rolls of the opponent's best reply searched one ply less;
- a finished game scores its exact result at every depth, and the evaluator never sees one;
- **the top-k filter applies at every node whose plays are searched one ply or more**: the `top_k` plays with the best 0-ply values are searched, the others left out (`None`); at 1 ply this is the root only, as the ticket asks; deeper, every node searched further is filtered the same way;
- the boards for the move generator put the side on roll on White.

**Rationale:**
- A value searched deeper cannot be compared with a 0-ply one, so plays left out are dropped, not given their 0-ply value.
- Filtering every node searched further is what makes 2 plies finite in practice (without it, a 2-ply decision evaluates millions of positions); one rule at every depth keeps the reference simple for BG-48 to reproduce.
- The engine's move generator at every node means the search writes no rule; the colour does not change the rules.

**Impact:** `Expectiminimax.play_values` returns `None` for filtered plays; the policy chooses among the others.

### Q006-ROLLS-AND-SUMS
**Question:** How are the rolls weighted and summed?

**Decision:** `ROLLS` lists the 21 distinct rolls from 1-1 to 6-6, each `Roll(dice, ways)` with 1 way for a double and 2 for any other roll; the search sums `ways × best` in that order and divides by 36 once.

**Rationale:** whole-number ways make the weights sum to exactly 36/36; one fixed order makes the floating-point sum, and so every value, the same in every process (N001).

**Impact:** U001; the brute force, over the 36 ordered rolls each worth 1/36, agrees within 1e-12.

### Q007-TIES-AND-DETERMINISM
**Question:** How are ties broken, and is the search deterministic?

**Decision:** Among plays with equal values, the lowest play id, the first in `legal_plays()` order; the filter ranks by 0-ply value, then by play id. No randomness, no clock, no state between calls; the policy and the evaluators hold only their settings.

**Rationale:** the lowest id is stable in every process, and the policy must be a value that a worker's copy reproduces exactly (ADR-012).

**Impact:** U007, U017; the pool test.

### Q008-BATCHING
**Question:** How does the plain search use the batch-first contract?

**Decision:** One `evaluate` call per decision node, for every unfinished position its plays lead to (at the root, and at each roll of each searched position).

**Rationale:** it is the contract's natural grain in a plain recursion: the 0-ply values of a node's plays are needed together, for the filter or for the best reply. Wider batches (a whole chance node, a level) belong to BG-48's fast search, which reorders the work.

**Impact:** at 1 ply, a decision makes 1 + 8 × 21 evaluator calls; BG-48 can widen them without changing a value.

### Q009-DEFAULT-DEPTH-AND-SPEED
**Question:** Which depth and filter does a search bot use by default, and how fast is it?

**Decision:** `plies = 1` (`DEFAULT_PLIES`) and `top_k = 8` (`DEFAULT_TOP_K`, the ticket's).

**Rationale:** measured on 2,433 decisions with a choice from 60 games of the 0-ply bot (seed 2026), at a load average of 7 to 14 (the plan's P010):
- **1 ply**: median 64 ms, 90th percentile 188 ms, 99th percentile 310 ms, slowest 674 ms; crafted positions with 1,654 and 1,749 plays at the root took 0.17 and 0.19 s, since only 8 plays are searched. The slowest decision met is seven times inside the 5 s deadline, on a loaded machine.
- **0 plies**: median 0.28 ms, slowest 8.3 ms.
- **2 plies**: 0.04 s to 25 s on five of those positions, median 1.2 s: too slow for the deadline until BG-48.

**Impact:** a later server seat for the search bot starts at 1 ply; 2 plies waits for BG-48. The test I003 bounds a typical 1-ply decision at 2.5 s, the best of three.

### Q010-CUBE-AND-RESIGNATIONS
**Question:** How does the search bot answer the cube and resignations?

**Decision:** As the evaluator policies do until M4's `CubeStrategy`: `cube_action` returns `baseline_cube_action(request)` and `respond_double` `baseline_double_response(request)` (BG-32 Q003); resignation offers are answered by ADR-012's shared rule, through `policy_decision`, and the bot never resigns.

**Rationale:** the search's values are cubeless and the heuristic knows nothing of gammons, so they cannot judge a double better than the baseline; one rule for every M2 and M3 policy bot.

**Impact:** U011; the arena stays cubeless, so the rule is tested on hand-built positions.

### Q011-ARENA-NAMES-AND-THE-GATE
**Question:** Which search bots does the arena register, and how is the gate run?

**Decision:**
- `heuristic-0ply` (`SearchPolicy(HeuristicEvaluator(), plies=0)`) and `heuristic-1ply` (`plies=1`, `top_k=8`), right after `pubeval`, so BG-34's `claude` can follow.
- The gate: `uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate`, on seed 47, which no study used.

**Rationale:** the ticket compares the search at 1 ply with the same evaluator at 0 plies, which is `heuristic-0ply`, not BG-32's bot (Q002). Seed 47 is the ticket's number, chosen before any run. 1,000 games give 500 pairs: with the per-pair standard deviation measured on seed 301 (about 0.82 points), the interval's half-width is about 0.07, so an advantage like the one measured there (+0.16) shows clearly.

**Result:** passed. `heuristic-1ply` scored +0.082 points per game, with a 95% interval from +0.011 to +0.153 over 500 pairs, and won 541 of the 1,000 games (51.0% to 57.2%); the run took 1,507 s at a load average of 7 to 15. The full output is in the plan (P011) and on the docs page. The margin is thin: the advantage is half the one seen on seed 301, and a confirming run of the same command on a fresh seed, 48, measured +0.068 with an interval from −0.001 to +0.137, just short of clearing zero on its own. Together the two runs, 1,000 pairs, give +0.075 with an interval from +0.026 to +0.124. With pairs that vary by about 0.80 points, one run of 1,000 games clears zero at this advantage only about half the time; about 2,400 games do so nine times in ten. The 1-ply bot wins more games but fewer gammons (60 against 82 on seed 47): its equity, a chance of winning, knows nothing of gammons.

**Impact:** U015, I001; the gate run is recorded in the plan, on the docs page and in the pull request.

### Q012-MODULES-EXPORTS-AND-IMPORT-CONTRACTS
**Question:** Where does the code live, what is public, and how are the boundaries kept?

**Decision:**
- `backgammon_ai/search/`: `evaluator.py` (the contract), `rolls.py`, `expectiminimax.py` (`child`, `points_won`, `Expectiminimax`, `check_settings`, `DEFAULT_TOP_K`), `policy.py` (`SearchPolicy`, `DEFAULT_PLIES`); the package exports every public name of its modules.
- `backgammon_ai/evaluators/`: `heuristic.py`, `pubeval.py`; the package exports the two evaluators and their scoring functions, while each module keeps its calibration constants.
- **The search is an object**: `Expectiminimax(evaluator, *, top_k, variant)` holds the settings, and each call names its depth. Functions taking six arguments would break the project's limit of five (ruff's PLR0913, never waived here), and an object is what BG-48's fast search can mirror, call for call.
- **The package root leaves both packages to their own names**, as it does the arena: the root re-exports exactly the public names of its listed modules (a test enforces it), and the 16 names of the search and its evaluators would double the edit to a file BG-34 also changes. The root's and the policies' docstrings say where they live.
- **Import contracts**: a new forbidden contract keeps `backgammon_ai.search` off the concrete evaluators, the concrete policies (`heuristic`, `pubeval`, `random_policy`) and the arena; it may import the shared cube rule. Both packages join the "AI contracts stay light" contract (no pool, `asyncio`, `concurrent` or `multiprocessing`), since policies run in workers. A probe import, added and removed, showed the new contract fails when broken.

**Rationale:** the consumer defines the port (Y104): the search owns the evaluator contract, and the evaluators, which depend on the policies, sit beside it; the M4 network will be one more evaluator, never imported by the search.

**Impact:** `from backgammon_ai.search import SearchPolicy`; `from backgammon_ai.evaluators import HeuristicEvaluator`; 18 import contracts.

### Q013-HEURISTIC-ON-COUNTS
**Question:** How does the heuristic evaluator reach BG-32's evaluation from counts?

**Decision:** `backgammon_ai.policies.heuristic` gains one public function, `features_from_counts(mine, theirs) -> Features`, the evaluation on counts, which `features` and `HeuristicPolicy` already compute through the private `_features`. Nothing else in BG-32's module changes.

**Rationale:** positions hold counts without a variant, and a `Board` cannot be built without one; importing the private `_features` across modules would leak BG-32's internals (Z200, PY409). A property checks that it equals `features` on the board.

**Impact:** one additive edit in BG-32's module, listed with the shared files.

### Q014-CALIBRATION-DATA
**Question:** How were the calibrations fitted, without tuning to the gate?

**Decision:** By logistic regression (Newton's method) of the game's result on the score of the side that has just played, over every position after a play that does not end the game, in self-play games of the 0-ply bot of the same evaluator, on seeds 101 (heuristic) and 102 (PubEval); constants rounded to three significant figures. The arena's exploratory runs used seeds 301 and 302; the gate uses 47, which nothing else used. The scripts stay in the session's scratch folder, as BG-32's tuning did.

**Rationale:** self-play positions are the ones the search meets; two constants fitted on about 200,000 positions cannot overfit them, and the deciles check the fit's shape.

**Impact:** the docs page gives the deciles; R005.

### Q015-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** small, additive edits only, each listed in the hand-off:
- `backend/ai/src/backgammon_ai/arena/registry.py`: two `PolicyBot` entries after `pubeval`, two imports, the doctest's list of names and the `REGISTRY` docstring;
- `backend/ai/src/backgammon_ai/__init__.py` and `policies/__init__.py`: a docstring sentence each;
- `backend/ai/src/backgammon_ai/policies/heuristic.py`: `features_from_counts` and its `__all__` entry (Q013);
- the root `pyproject.toml`: one forbidden contract, and two modules added to the light-contracts list;
- `.knowledge/03-ai/index.md`, `03-bot-ladder.md`, `.knowledge/index.md`, `backend/ai/README.md`.

The existing tests are not edited: the search bots' registration and `--help` are tested in the new `test_search_policy.py`.

**Rationale:** BG-34 registers `claude` and edits the package root in parallel; BG-26 and BG-35 work elsewhere. Small edits keep the merges mechanical: the registry's doctest line is the one certain conflict, resolved by listing every name.

**Impact:** the hand-off lists the exact edits.

### Q016-DOCS
**Question:** Where is the search documented?

**Decision:** A new page, `.knowledge/03-ai/07-search.md` (page 07; BG-34 takes 08): playing it, the contract and its scale, the heuristic evaluator with its calibration and the alternatives measured, PubEval's adapter, the search, its speed, the gate, the tests and what the next tickets need. The chapter's `index.md` lists it; `03-bot-ladder.md` marks the search done with its gate; the master index's chapter line and `backend/ai/README.md` mention it.

**Rationale:** the DoD asks for the search on the AI docs pages and the bot ladder; the chapter is mirrored into the docs site, which builds with warnings as errors.

**Impact:** `make docs` renders the page and the API pages of the new modules.
