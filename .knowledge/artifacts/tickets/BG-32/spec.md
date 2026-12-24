# Spec: HeuristicPolicy

**File:** `.knowledge/artifacts/tickets/BG-32/spec.md`
**Task ID:** BG-32
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Add the first real bot to `backgammon_ai`: `HeuristicPolicy`, which scores the position after each legal play with a documented, hand-written evaluation and makes the best one. It also settles the baseline cube rule that the M2 policy bots share until the TD-based `CubeStrategy` arrives in M4, and becomes the fallback of every built-in agent.
  - **The evaluation** estimates, in pips, how well a position stands for the side that has just played. In contact it adds up the race, the blots' risk of being hit, the made points, the longest prime, the back checkers, the checkers on the bar and the checkers borne off. In a race it adds up the race, the checkers borne off and the bear-in's wastage.
  - **The choice** is the play with the highest evaluation; ties go to the lowest play id.
  - **The cube** follows a baseline rule: in a match, never double when a win already gives the match and always double when the opponent's does; otherwise double only in a pure race that the Keith count says is won enough, and take unless a pure race is lost beyond the Keith count's take point.
  - **Resignations** are answered by the rule every policy bot shares (ADR-012); the bot never resigns.
  - **The arena** registers it as `heuristic`, and **the server** makes it the Random bot's fallback.
- **Problem.**
  - SM-07 and UAT-13 ask for a first real bot that wins at least 90% of its games against Random (`uv run backgammon-arena heuristic random --games 1000 --seed 1`).
  - FR-303 and ADR-012 ask for a fallback for every agent: a policy that runs on the event loop when the pool cannot decide in time, so it must be fast and always legal. Today the Random bot falls back to another random policy.
  - The blueprint left the cube behaviour of Heuristic and PubEval before `CubeStrategy` open, to be settled in this spec. BG-33 reuses the rule, and BG-34's Claude agent falls back to this bot.
- **Goals.**
  - An evaluation whose every term and weight can be explained in a sentence, in pips.
  - Pure, stateless and picklable, so it decides the same in-process and in a worker.
  - Fast enough to run on the event loop as a fallback: measured, with a target well inside the agent deadline.
  - A cube rule that never does something absurd in a match, and that PubEval can call as it is.

## Success Criteria

- **S001-EVALUATION**: `HeuristicPolicy` scores each legal play with the documented evaluation and picks the best, with ties going to the lowest play id (AC 1).
- **S002-STRENGTH**: `uv run backgammon-arena heuristic random --games 1000 --seed 1` gives at least 90% wins (AC 2, SM-07, UAT-13).
- **S003-CUBE-AND-RESIGNATIONS**: cube decisions follow the documented baseline rule, which settles the blueprint's open question; resignations follow ADR-012's shared rule (AC 3).
- **S004-PRODUCTION-FALLBACK**: the server's composition root wires `HeuristicPolicy` as the Random bot's `PolicyAgent` fallback (AC 4).
- **S005-SPEED**: a decision's time is measured on positions from games and on crafted worst cases, and stays within the targets of N002, well inside the 5 s agent deadline (AC 5).
- **S006-ARENA**: the bot is registered as `heuristic`; a short arena run is part of the test suite, and `uv run backgammon-arena human heuristic` plays it from the terminal (ticket's testing requirements).
- **S007-QUALITY-GATES**: `make check`, `make test-properties`, `make docs` and `uv run lint-imports` pass; backend coverage stays at least 90%, the engine at 100%, and the AI package at 100% (DoD).
- **S008-DOCUMENTED**: the evaluation, the cube rule and the timings are explained on a new page of the "AI players" chapter, and the bot ladder, the chapter index and the AI README follow (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-RACE-MEASURES**: `backgammon_ai/policies/race.py` measures a race on one side's counts (Q006):
  - `in_contact(mine, theirs)` tells whether some checker of one side still has opposing checkers ahead of it;
  - `wastage(counts)` is the Keith count's adjustment for a home board that bears off badly (L005);
  - `keith_count(counts)` is the pip count plus the wastage.
- **F002-SHOTS**: `shots(board, side, point)` is the number of rolls, out of 36, with which the opponent of `side` can hit the blot of `side` on `point` before `side` moves again, by the shot model of L002 and Q002. It is 0 for a point that does not hold exactly one checker of `side`.
- **F003-FEATURES**: `features(board, side)` returns the `Features` of the position for `side`, the side that has just played, its opponent to roll (L003, L004, Q001). Each field is a term of the evaluation, in pips, and `Features.total` is their sum.
- **F004-CHOOSE-PLAY**: `HeuristicPolicy.choose_play(request)` evaluates the position after each of `request.plays` and returns the id of the play with the highest total; among equal totals, the lowest id (L001, Q005). The positions after the plays are worked out on the counts, without building boards (Q007).
- **F005-CUBE-BASELINE**: `backgammon_ai/policies/cube_baseline.py` holds the shared baseline cube rule (L006, L007, Q003):
  - `baseline_cube_action(request)` returns `DOUBLE` or `ROLL` for a roll request in which the side may double;
  - `baseline_double_response(request)` returns `TAKE` or `DROP` for a double to answer.

  `HeuristicPolicy.cube_action` and `respond_double` return them.
- **F006-RESIGNATIONS**: resignation offers are answered by `answer_resignation`, through `policy_decision` and `PolicyAgent`, as for every policy bot (ADR-012); the heuristic bot never offers to resign (Q004).
- **F007-STATELESS-AND-PICKLABLE**: `HeuristicPolicy()` takes no configuration and holds no state (`__slots__ = ()`); a pickled copy decides the same as the original, in-process or in a spawned worker.
- **F008-ARENA-ENTRY**: `REGISTRY` gains `PolicyBot(name="heuristic", summary=..., build=lambda _source: HeuristicPolicy())`, right after `random`, so that BG-33's `pubeval` follows it (Q009).
- **F009-SERVER-FALLBACK**: `built_in_agents` in `backend/server/src/backgammon_server/main.py` gives the Random bot `fallback=HeuristicPolicy()`. No Heuristic bot user is added to the server (Q010).
- **F010-EXPORTS**: `backgammon_ai.policies` and the package root export the new public names: `HeuristicPolicy`, `Features`, `features`, `shots`, `in_contact`, `wastage`, `keith_count`, `baseline_cube_action` and `baseline_double_response` (Q006).
- **F011-DOCS**: `.knowledge/03-ai/05-heuristic.md` explains the evaluation, the shot model, the race terms, the cube rule, the speed and the tests; the chapter's `index.md`, the bot-ladder page, the master index's chapter line and `backend/ai/README.md` follow (Q011).

**Non-Functional Requirements**

- **N001-PURE-AND-DETERMINISTIC**: every function and the policy are pure functions of their arguments (PY302): no randomness, no clock, no state. The same request gives the same play in every process; the evaluation's floating-point sums run in a fixed order.
- **N002-SPEED** (Q008): measured on this machine and recorded in the plan:
  - positions from games: median decision under 1 ms, 99th percentile under 10 ms;
  - crafted worst cases (doubles with 1,650 to 1,850 legal plays and 15 blots facing 9 shooters): under 250 ms, 20 times inside the 5 s deadline; this is also the longest the fallback can hold the event loop;
  - a test checks the worst case against a bound of 2.5 s, half the deadline, with the best of three runs, so the machine's load cannot make it flaky.
- **N003-ALWAYS-LEGAL**: `choose_play` always returns the id of one of the request's plays; `policy_decision` checks it anyway (ADR-012).
- **N004-NO-NEW-DEPENDENCIES**: the standard library and the engine only; nothing is added to `uv.lock`. The import contract "The AI contracts stay light" already covers `backgammon_ai.policies`.
- **N005-TYPES-AND-VALUES**: mypy `--strict` with no `Any`; `Features` is a frozen, slotted, keyword-only dataclass (PY301, PY319); constants are `Final` (PY108).
- **N006-COVERAGE**: the AI package stays at 100% line and branch coverage; the backend at least 90%; the engine at 100%.
- **N007-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with runnable examples where they help (PY405, Y413).
- **N008-EXPLAINABLE**: every weight is a named constant whose docstring says, in pips, what it stands for and why (Y314); the docs page gives them in one table.

**Dependencies**

- **D001-AI-CONTRACTS** (BG-20): `Policy`, `CubeAction`, `DoubleResponse`, `DecisionRequest`, `Action`, `policy_decision`, `answer_resignation`, `PolicyPool`, `PolicyAgent`.
- **D002-ARENA** (BG-31): `REGISTRY`, `PolicyBot`, `main`; the cubeless single money games of its Q001.
- **D003-ENGINE**: `Board`, `Counts`, `Side`, `Play`, `PlayId`, `BAR`, `OFF`, `POINTS`, `Cube`, `MatchSettings`, `MatchState`, `Score`; `legal_plays` and `apply_play` in tests; the engine tests' `strategies` for drawn positions.
- **D004-COMPOSITION-ROOT** (BG-22): `built_in_agents` and `BOT_DEADLINE` in `backend/server/src/backgammon_server/main.py`.
- **D005-PARALLEL-TICKETS**: BG-33 (PubEval) works in `backgammon_ai/policies/`, registers `pubeval` and is merged first. It adds `cube_baseline.py` with the same two functions, holding a placeholder rule (never double, always take) and stating that this spec owns the rule; the merge keeps this ticket's version (Q013). BG-24 edits `backend/server/` and its `main.py`; BG-25 edits the frontend, `contracts/` and `ci.yml`. Shared files get small, additive edits, each listed in the hand-off (Q012).
- **D006-DOWNSTREAM**:
  - BG-33's `PubEvalPolicy` returns `baseline_cube_action` and `baseline_double_response` from its cube methods, and records its arena results against `heuristic`;
  - BG-34's Claude agent falls back to `policy_decision(HeuristicPolicy(), request)` on every failure;
  - M3's search may reuse `features` as a cheap evaluator, and M4's `CubeStrategy` replaces the baseline cube rule.

**Edge Cases**

- **E001-SINGLE-PLAY**: a request with one play gets id 0 (the agent and the arena never ask, but the method stays total).
- **E002-EMPTY-PLAY**: a roll that allows no move gives one empty play: forced, never asked, and id 0 if asked.
- **E003-TIES**: two plays with the same total: the lower id wins.
- **E004-HITS**: a play that hits moves the opposing checker to the bar: its pips and its entry cost count in the evaluation.
- **E005-BEARING-OFF**: plays that bear off checkers, in a race and in contact.
- **E006-OPPONENT-ON-THE-BAR**: while the opponent has checkers on the bar, only they shoot (Q002); against a closed board they cannot enter, so a blot is safe.
- **E007-CLOSED-OUT**: the side to evaluate on the bar against a closed board: entering costs a closed board's cost.
- **E008-CONTACT-ENDS**: a play that breaks contact is evaluated as a race; the race terms and the contact terms never mix.
- **E009-VARIANTS**: positions of a variant with fewer than 15 checkers are evaluated the same way; nothing assumes 15 checkers.
- **E010-NO-DOUBLE-OPTION**: when the cube may not be turned, the roll is forced and `cube_action` is never asked; `baseline_cube_action` is only called with `DOUBLE` allowed.
- **E011-MATCH-SCORES**: a side that needs no more points than the cube's value never doubles; when its opponent needs no more than that, it doubles at once; a double whose drop would lose the match is always taken.
- **E012-MONEY-AND-JACOBY**: in money sessions the match rules do not apply; under the Jacoby rule a dropped centred cube is still worth its value.
- **E013-POOL-AND-PICKLE**: the policy pickles to a few bytes, and a worker's copy decides the same.

**Out of Scope**

- A Heuristic bot users can pick: the bot picker is M5 (US-17); the server keeps offering Random and hot-seat (Q010).
- Lookahead (n-ply search, M3), learned weights (M4), gammon-aware play and match-equity-aware cube decisions (M4's `CubeStrategy`).
- Resigning: policy bots never offer to resign (ADR-012).
- Speeding up the engine (BG-31's R001) or memoising evaluations: the measured times meet N002 without it (PY600).
- A cube option in the arena: the arena stays cubeless (BG-31 Q001); the cube rule is tested on hand-built positions.

## Technical Approach

- **Strategy.** Test-first (Y415), from the leaves up: the race measures; the shot model; the features and their total; the policy's choice; the cube baseline; then the arena entry, the package's exports, the server's fallback, the measured runs and the docs.
- **One-ply evaluation.** For each legal play, work out the position after it on the counts (L001), evaluate it, keep the best. The evaluation sees the position the opponent is about to roll in, so it weighs what the opponent can do next (shots) but not what the side itself will roll.
- **Everything in pips.** Each term of the evaluation is an estimate in pips of race, so that the weights compare: a made 5-point is worth 7 pips of race; a blot that 11 rolls hit on the 20-point costs 11/36 of its 5 travelled pips plus the cost of entering. The race itself is the unit (Q001).
- **Weights from principles, checked in the arena.** The weights come from backgammon principles and simple probabilities (the shot table, the chance to dance), and were then checked in duplicate-dice arena runs between variants of the evaluation, never against Random and never on the gate's seed (Q005).
- **Asking the engine.** The plays come from the request (`legal_plays`); the policy only applies their moves to copies of the counts, as the engine's fast generator does, and a property checks that the result matches the engine's `apply_play` (Q007).
- **Technology.** Pure Python and the standard library. No package is added.
- **Integration points.**
  - New: `backend/ai/src/backgammon_ai/policies/race.py`, `cube_baseline.py` and `heuristic.py`, and their tests.
  - Changed in the AI package: `policies/__init__.py`, `__init__.py`, `arena/registry.py`, `README.md`; the tests `test_arena_registry.py` and `test_arena_cli.py`, whose expectations name the registered bots.
  - Changed in the server: `main.py` and `tests/test_composition_root.py`.
  - Docs: `.knowledge/03-ai/` (`05-heuristic.md`, `index.md`, `03-bot-ladder.md`) and `.knowledge/index.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package depends on the engine only; the composition root wires the policies)
- `ADR-003 - Server-authoritative legal-move graph` (a bot names its play by its id among `legal_plays()`)
- `ADR-012 - Policy/Agent split and the process pool` (policies are pure, stateless and picklable; the fallback runs on the event loop; the resignation rule)

No new ADR: the blueprint asks this spec to settle the cube baseline (Q003), and the rest is local to the AI package.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y220-STRATEGY-PATTERN: `HeuristicPolicy` is one more interchangeable `Policy`.
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: race measures, the cube rule and the evaluation each have a module.
  - Y314-MAGIC-NUMBERS: every weight is a named, documented constant.
  - Y313-SELF-DOCUMENTING: feature names say what they measure; the docs give the table.
  - Tests: Y404-PARAMETRIZE (shot table, wastage cases, cube cases), Y414-PROPERTY-TESTING (legal ids, determinism, agreement with `apply_play`, finished matches), Y406-INTEGRATION-TESTS (the arena run, the pool), Y413-DOCTEST, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z113-SPECULATIVE-GENERALITY: no configurable weights, no evaluator protocol, no cache before a ticket needs them.
  - Z101-CIRCULAR-DEPS: `heuristic` imports `cube_baseline` and `race`; `cube_baseline` imports `race`; `race` imports only the engine.
  - Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING: hand-built positions, real requests, a real pool.
  - Z305-SLOW-TESTS: short runs; one generous timing test.
- **Python:**
  - PY302-PURE-FUNCTIONS (the measures, the features, the choice and the cube rule), PY301-FROZEN-DATACLASSES and PY319-IMMUTABLE-COLLECTIONS (`Features`, the tables as tuples), PY108-FINAL, PY606-SLOTS (`HeuristicPolicy`, `Features`).
  - PY600-PREMATURE-OPTIMIZATION and PY601-PROFILE-FIRST (the timings decide whether to optimise), PY607-LOCAL-LOOKUPS where the measured loop needs them.
  - PY201-PUBLIC-API, PY202-EXPLICIT-EXPORTS, PY400 to PY405.
- **Python anti-patterns avoided:** PZ201-GLOBAL-STATE (no module-level mutable state; the tables are tuples), PZ113-MIXED-SYNC-ASYNC (the policy is synchronous), PZ200-MUTATING-ARGUMENTS (the counts are copied before a play is applied).

## Detailed Component Design

- **C001-RACE-MEASURES**: `backgammon_ai/policies/race.py`.
  - **A001-IN-CONTACT**: `in_contact(mine: Counts, theirs: Counts) -> bool` (L004). Symmetric in its arguments.
  - **A002-WASTAGE**: `wastage(counts: Counts) -> int` (L005).
  - **A003-KEITH-COUNT**: `keith_count(counts: Counts) -> int`: the pip count (the bar counts 25) plus `wastage(counts)`.
  - **Follows:** PY302, Y314. **Avoids:** Z108 (the counts are the engine's own type, read by slot constants).
- **C002-CUBE-BASELINE**: `backgammon_ai/policies/cube_baseline.py`.
  - **A004-CUBE-ACTION**: `baseline_cube_action(request: DecisionRequest) -> CubeAction` (L006).
  - **A005-RESPOND-DOUBLE**: `baseline_double_response(request: DecisionRequest) -> DoubleResponse` (L007).
  - Constants: the Keith count's margins, 4 pips to double, 3 to redouble, 2 to take, and the roller's one-seventh.
  - **Follows:** PY302, Y314, Y220 (any policy can delegate its cube methods to it). **Avoids:** Z113 (no match-equity table before M4).
- **C003-EVALUATION**: `backgammon_ai/policies/heuristic.py`, the evaluation.
  - **A006-SHOTS**: `shots(board: Board, side: Side, point: Point) -> int` (L002).
  - **A007-FEATURES**: `Features` (M001) and `features(board: Board, side: Side) -> Features` (L003).
  - The weights, private `Final` constants documented in the module docstring and on the docs page (Q001).
  - **Follows:** PY302, Y314, PY607. **Avoids:** PZ201.
- **C004-HEURISTIC-POLICY**: `HeuristicPolicy(Policy)` in the same module.
  - **A008-CHOOSE-PLAY**: `choose_play(request) -> PlayId` (L001).
  - **A009-CUBE-METHODS**: `cube_action(request) -> CubeAction` and `respond_double(request) -> DoubleResponse`, which return the baseline's answers.
  - `__slots__ = ()`: no state, no configuration (F007).
  - **Follows:** Y220, PY102 (subclasses the `Policy` protocol explicitly, with `@override`), PY606. **Avoids:** Z113.
- **C005-WIRING**:
  - `policies/__init__.py` and `backgammon_ai/__init__.py` export the new names (F010);
  - `arena/registry.py` registers `heuristic` (F008);
  - `backgammon_server/main.py` uses `HeuristicPolicy()` as the Random bot's fallback (F009).

**Module graph** (acyclic, Z101): `race` imports the engine; `cube_baseline` imports `race`, the decisions and the policy contract; `heuristic` imports `race`, `cube_baseline`, the decisions, the policy contract and the engine.

**Algorithms**

- **L001-CHOOSE-PLAY**:
  1. `mine = board.counts(side)` and `theirs = board.counts(side.opponent)`, where `side` is the side to play.
  2. For each play, in id order: copy both counts, apply the play's moves (each move takes a checker from `from_point` to `to_point`; a hit takes the opposing checker on `25 - to_point` to its bar), and compute the total of the features of the result.
  3. Keep the first play whose total is strictly higher than every earlier one; return its id.
- **L002-SHOT-MODEL**: in the numbering of the side that owns the blot, an opposing checker on that side's point `q` (the opposing bar counting as point 0) moves up the numbers, so it reaches a blot on point `b > q` at distance `d = b - q`. A roll hits the blot if, for some shooter:
  - one die equals `d` (a direct shot);
  - or the two dice of a non-double add up to `d`, and the checker can land on the point after either die first: that point does not hold two or more of the blot owner's checkers;
  - or a double `x` reaches `d` in two, three or four steps (`d = 2x, 3x, 4x`), every point it lands on before the blot being open.

  While the opponent has a checker on the bar, only checkers on the bar shoot, from point 0: the others must wait until it has entered. The count is the number of the 36 rolls (ordered, so a non-double counts twice) that hit the blot. Precomputed per distance, each way to hit is a set of rolls and the points that must be open, as bit masks.
- **L003-FEATURES**: for the position of `side`, the side that has just played:
  - `race` = the opponent's pip count minus the side's (checkers on the bar count 25);
  - in contact (L004):
    - `blots` = minus, for each blot of the side on point `b`, `shots(b) / 36 × (25 - b + entry(k))`, where `k` is the number of points the opponent has made in its home board and `entry(k)` the cost of entering against it (Q001);
    - `points` = the sum of the values of the side's made points (two checkers or more);
    - `prime` = the value of the length of the side's longest run of consecutive made points that has an opposing checker behind it;
    - `back` = minus 3 pips for each checker of the side in the opponent's home board (its points 19 to 24);
    - `bar` = `entry(the side's home points) ×` the opponent's checkers on the bar, minus `entry(k) ×` the side's own;
    - `bear_in` = 0;
  - in a race: `blots`, `points`, `prime`, `back` and `bar` are 0, and `bear_in` = minus `wastage(mine)`, minus 1 pip for each checker outside the home board;
  - in both: `borne_off` = 2 pips for each checker borne off;
  - `total` = the sum of the terms.
- **L004-CONTACT**: each side's rearmost checker, in its own numbering (the bar is 25, none is 0): the sides are in contact while the two numbers add up to more than 25, that is, while one side's rearmost checker still has an opposing checker ahead of it. It is the rule of `best_reachable_level` (ADR-012), on counts.
- **L005-WASTAGE** (the Keith count's adjustment): 2 pips for each checker beyond the first on the 1-point, 1 for each beyond the first on the 2-point, 1 for each beyond the third on the 3-point, and 1 for each of the 4-, 5- and 6-points that is empty.
- **L006-CUBE-ACTION**: for the side `s` on roll, with the cube at value `v`:
  1. In a match, if `s` needs no more than `v` points, roll: a win already gives it the match, so a double could only help the opponent.
  2. In a match, if the opponent needs no more than `v` points, double: the opponent wins the match with any win, so the double costs nothing.
  3. In contact, roll.
  4. In a pure race, with `R` the roller's Keith count and `O` the opponent's, double if `R × 8/7 − O` is at most 4 pips with a centred cube, or at most 3 pips when `s` owns the cube; otherwise roll. The test is computed in whole numbers: `8R − 7O ≤ 7 × margin`.
- **L007-RESPOND-DOUBLE**: for the side `s` answering a double from the side on turn, with the cube at value `v` before the double:
  1. In a match, if the doubler needs no more than what a drop gives it (`game_points` of a single game at `v`), take: dropping would lose the match.
  2. In contact, take.
  3. In a pure race, with `R` the doubler's Keith count and `O` the answering side's, take if `R × 8/7 − O` is at least 2 pips (`8R − 7O ≥ 14`); otherwise drop.

## Data Model

- **M001-FEATURES**: `Features(contact: bool, race: int, blots: float, points: float, prime: float, back: float, bar: float, borne_off: float, bear_in: float)`, frozen, slotted, keyword-only.
  - Each numeric field is a signed term of the evaluation, in pips: `blots`, `back` and `bear_in` are never positive; `points`, `prime` and `borne_off` never negative; `race` and `bar` either.
  - Property `total`: the sum of the numeric fields.
  - **V001-TERMS-BY-MODE**: built only by `features`, which leaves the contact terms at 0 in a race and `bear_in` at 0 in contact.
  - **Follows:** PY301, PY319, PY606. **Avoids:** PZ115 (the only behaviour is a derived sum).
- **M002-WEIGHT-TABLES** (private `Final` tuples and numbers, Q001):
  - `_POINT_VALUES`: one value per point, 1 to 24;
  - `_PRIME_VALUES`: one value per prime length, 0 to 6;
  - `_ENTRY_COSTS`: one cost per number of closed home points, 0 to 6;
  - `_BACK_CHECKER_COST = 3`, `_BORNE_OFF_VALUE = 2`, `_OUTSIDE_COST = 1`.
- **M003-SHOT-WAYS**: the private precomputed ways to hit, per distance 1 to 24: pairs of a 36-bit mask of rolls and a bit mask of the points, counted from the shooter, that must be open.
- **Immutability.** `Features` is frozen; the tables are tuples; `HeuristicPolicy` has no fields. **Follows:** PY301, PY319. **Avoids:** PZ202, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-CONTACT**: the starting position is in contact; two sides that have passed each other are not; a checker on the bar is in contact; the relation is symmetric (F001).
- **U002-WASTAGE-AND-KEITH**: each adjustment alone (stacks on the 1-, 2- and 3-points, each empty point among 4 to 6), their sum, and the Keith count of known home boards (F001, Y404).
- **U003-SHOT-TABLE**: one shooter at each distance from 1 to 24, with every point between open, gives the standard table: 11, 12, 14, 15, 15, 17, 6, 6, 5, 3, 2, 3, then 1 at 15, 16, 18, 20 and 24, and 0 elsewhere (F002, Y404).
- **U004-SHOT-BLOCKS-AND-UNIONS**: made points block indirect shots (8 away behind a made point: fewer than 6); two shooters count each roll once; a point that is not a blot gives 0; a checker on the opponent's bar shoots from the edge; while the opponent is on the bar only its bar checkers shoot; against a closed board, no shot (F002, E006).
- **U005-FEATURES**: on hand-built positions, each term: `race` with hits and the bar; `blots` for a known blot; `points` for known made points; `prime` with and without a checker behind it; `back`; `bar` both ways, a closed board included; `borne_off`; a race's `bear_in`; contact terms at 0 in a race and `bear_in` at 0 in contact; `total` is the sum (F003, E004, E007, E008).
- **U006-CHOICES**: opening rolls (3-1 makes the 5-point, 6-1 the bar point, 4-2 the 4-point, 6-5 runs to the midpoint); a safe hit is taken; a play that leaves no blot is preferred to one that leaves a direct shot; in a race the bot bears off rather than moving inside, and brings checkers home in the bear-in (F004, E005).
- **U007-TIE-BREAK**: a request whose best total is shared by two plays gets the lower id; a single play gets 0 (F004, E001, E002, E003).
- **U008-CUBE-RULE**: in a race, double at and inside the Keith margin, not outside it; redouble with the narrower margin; never in contact; take and drop around the take point; take in contact; the three match rules; money sessions with and without the Jacoby rule; the policy's cube methods return the baseline's (F005, E010 to E012).
- **U009-RESIGNATION**: `policy_decision(HeuristicPolicy(), request)` answers a resignation offer as `answer_resignation` does (F006).
- **U010-VALUE-AND-PICKLE**: `HeuristicPolicy` has no instance dictionary and pickles to a copy that decides the same; `Features` is frozen and slotted (F007, E013).
- **U011-SPEED**: the crafted worst case decides within 2.5 s, the best of three runs (N002).
- **U012-REGISTRY-AND-EXPORTS**: `heuristic` is registered right after `random`, builds a `HeuristicPolicy`, and `--help` lists it; the package root and `backgammon_ai.policies` export the new names (F008, F010).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U013-LEGAL-AND-DETERMINISTIC**: for drawn positions and rolls with at least two plays, the chosen id names one of the plays, and asking twice gives the same id (N001, N003).
- **U014-AGREES-WITH-THE-ENGINE**: for drawn positions and rolls, the chosen id is the first play whose total, computed by `features` on the engine's `apply_play` board, is the highest: the counts the policy works on are the engine's, and the tie-break holds (F004, Q007).
- **U015-FEATURES-AND-SHOTS**: on drawn boards, `total` is the sum of the terms, the signs hold, contact terms are 0 in a race, and every blot's shots lie between 0 and 36 (F002, F003).
- **U016-MATCHES-END**: 1-point matches between the heuristic bot and Random, and between two heuristic bots, always end (`play_match`).

**Integration Test Scenarios**

- **I001-ARENA-SMOKE**: `main(["heuristic", "random", "--games", "50", "--seed", "3"])` exits 0 and the heuristic bot wins at least 45 of the 50 games; the same run twice prints the same report (S002, S006).
- **I002-POOL-WORKER**: the same requests decided in-process and through a real `PolicyPool` worker get the same decisions, plays and cube answers alike (F007).
- **I003-COMPOSITION-ROOT**: the server's Random bot is a `PolicyAgent` whose fallback is a `HeuristicPolicy` (S004).
- **I004-GATES**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass; `uv run backgammon-arena heuristic random --games 1000 --seed 1` gives at least 90% wins, and its output is recorded (S002, S007).
- **I005-MANUAL**: a scripted session of `uv run backgammon-arena human heuristic` plays a game to its end (the ticket's manual test).

**Test Data Requirements**

- **T001-STATES**: BG-20's `ai_test_matches` (`awaiting_play`, `turn_start`, `cube_offered`, `resign_offered`, `hand_built`, `game_on`, `board`) for real and hand-built requests.
- **T002-POSITIONS**: hand-built boards for each feature, each cube case and each choice; the crafted worst case of N002.
- **T003-DRAWN-POSITIONS**: the engine tests' `strategies.positions` and `strategies.dice_rolls`.
- **T004-POOL**: one `PolicyPool(workers=1)` for the pool test, closed by its fixture.

## Risk Assessment

- **R001-FALLBACK-ON-THE-EVENT-LOOP**: the fallback runs on the server's event loop, so a slow decision stalls every match. Impact medium; probability low. Mitigation: measured (N002): 0.15 to 0.20 ms at the median on the final code, and 23 to 51 ms for the crafted contact positions of 1,654 to 1,842 plays; a test bounds the worst case.
- **R002-SHOT-MODEL-APPROXIMATION**: while the opponent has a checker on the bar the model counts only bar checkers, which misses the other die's hits after an entry when a single checker is on the bar, and counts combinations from the bar when two are. Impact low; probability medium. Mitigation: documented; duplicate-dice runs showed the bar-only model plays better than counting every checker (Q002).
- **R003-WEIGHTS-OVERFIT**: weights tuned on arena runs could fit noise. Impact low; probability medium. Mitigation: only changes with a 95% interval clear of zero over 2,000 duplicate-dice games were kept, on seeds other than the gate's, and every kept weight has a reason in backgammon terms (Q005).
- **R004-BASELINE-CUBE-IN-MATCHES**: Keith's margins are money-play rules; at some match scores they double or take wrongly. Impact low (no bot doubles against people before M5); probability medium. Mitigation: the three match rules remove the absurd decisions; M4's `CubeStrategy` replaces the rule.
- **R005-SHARED-FILE-CONFLICTS**: BG-33 edits the same `__init__` files, the registry and its tests; BG-24 edits `main.py`. Impact low; probability high. Mitigation: additive edits, listed in the hand-off (Q012).
- **R006-TIMING-TESTS-UNDER-LOAD**: the machine runs other agents' jobs (load averages up to 25). Impact medium; probability high. Mitigation: one timing test, with a bound 20 times the measured worst case and the best of three runs.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-33, BG-34, the docs and later milestones can rely on them.

### Q001-EVALUATION
**Question:** Which features does the evaluation use, and with which weights?

**Decision:** The evaluation adds up terms that are all measured in pips of race, for the side that has just played, its opponent to roll:

| Term | Applies | What it counts | Weight |
|---|---|---|---|
| `race` | always | the opponent's pip count minus the side's | 1 per pip |
| `blots` | contact | each blot's chance to be hit, `shots / 36`, times what a hit costs: the `25 - point` pips the checker has travelled, plus `entry(k)` against the opponent's `k` home points | minus that expected loss |
| `points` | contact | each made point (two checkers or more) | by point, below |
| `prime` | contact | the longest run of made points with an opposing checker behind it | by length: 0, 0, 1, 3, 6, 10, 16 pips for 0 to 6 points |
| `back` | contact | checkers in the opponent's home board (points 19 to 24) | minus 3 each |
| `bar` | contact | the opponent's checkers on the bar, and the side's own | plus `entry(side's home points)` each, minus `entry(k)` each |
| `borne_off` | always | checkers borne off | plus 2 each |
| `bear_in` | race | the Keith count's wastage, and checkers outside the home board | minus 1 per pip of wastage, minus 1 per checker outside |

- **Point values**, by point: 1, 2, 3, 5, 7, 6 for the home board's 1- to 6-points; 5 for the bar point; 3, 2, 1, 1 for the 8- to 11-points; 0 from the 12-point to the 17-point; 2, 2, 4, 3, 1, 1, 1 for the 18- to 24-points.
- **Entry costs**: with `k` home points closed, a checker on the bar dances with probability `p = (k/6)²` and expects to lose `p / (1 - p)` turns, each worth an average roll of 49/6 ≈ 8.17 pips: 0, 0.2, 1.0, 2.7, 6.5 and 18.6 pips for 0 to 5 points. A closed board counts as three average rolls, 24.5 pips: it holds a checker until a point opens.

**Rationale:**
- Pips make every weight readable as "worth so many pips of race", and the race itself is what every play changes when it hits or bears off.
- The blot cost is what a hit actually takes: the checker's travelled pips, and the turns it may lose entering. No separate "tempo" constant: a run with a tempo of 4 pips lost 0.12 points per game to one without (Q005).
- Home-board points block entry and contain hit checkers; the 5-point is the most valuable, then the 6 and the bar point, which with the 4- and 8-points build primes. Outfield points block less. Anchors (points in the opponent's home board) give back checkers a landing spot, the advanced ones most.
- A prime traps only what is behind it, so it counts only with an opposing checker behind it.
- Back checkers are the hardest to bring home: the penalty makes the bot escape them before they are trapped. It was the largest single gain in the arena runs.
- In a race, nothing can be hit or blocked: what counts is how fast the side bears off, so the contact terms switch off and the Keith count's wastage and the crossovers switch on. Borne-off checkers count in both modes: of two plays that move as many pips, the one that takes a checker off finishes sooner.

**Impact:** each term is a field of `Features`, tested on hand-built positions; the table above is on the docs page and in the module docstring.

### Q002-SHOT-MODEL
**Question:** How are a blot's shots counted?

**Decision:** By L002: the rolls out of 36 that let an opposing checker reach the blot, directly or with both dice through open points (a double through each of its steps); several shooters count a roll once. While the opponent has a checker on the bar, only checkers on the bar shoot, entering from the edge of the board.

**Rationale:**
- The standard shot count, which players compute at the table, and cheap with precomputed bit masks.
- The bar rule follows the rules of entering: the others cannot move until the bar is empty. Against a closed board, nothing enters, so nothing is hit: the bot can bear in and leave blots safely.
- It is an approximation with one checker on the bar (the other die can hit after the entry) and with two (they cannot combine both dice); 2,000 duplicate-dice games between the two models gave the bar-only model +0.05 points per game (interval +0.02 to +0.09) over counting every checker.

**Impact:** `shots` is public and tested against the standard table, blocks and the bar rule; the docs explain the approximation.

### Q003-CUBE-BASELINE
**Question:** How do Heuristic and PubEval handle the cube before the TD-based `CubeStrategy` (blueprint open question)?

**Decision:** The baseline rule of L006 and L007, in `cube_baseline.py`, shared by every M2 policy bot that can judge the cube no better:
- **Doubling**: in a match, never when a win already gives the side the match (it needs no more than the cube's value), and at once when the opponent's would (the opponent needs no more than the cube's value); otherwise only in a pure race, by the Keith count: double when the roller's count plus one-seventh exceeds the opponent's by at most 4 pips, redouble by at most 3.
- **Answering**: in a match, take when a drop would give the doubler the match; take in contact; in a pure race, take when the doubler's count plus one-seventh exceeds the taker's by at least 2 pips, and drop otherwise.

**Rationale:**
- "Offer a double only in a clearly won race; take unless the race is hopeless": the Keith count is the best-known race rule that fits in a few lines, and it adjusts the pip count for wastage, which the raw 8-9-12 percentages do not.
- In contact the evaluation cannot estimate winning chances, so the bot neither doubles nor drops there: it never gives up a game it could still win, and never hands over the cube without a reason.
- The match rules remove the absurd: doubling when a single win already wins the match, not doubling when the cube is free (the trailer after the Crawford game), and dropping a double that ends the match.

**Impact:** BG-33's `PubEvalPolicy` returns `baseline_cube_action(request)` and `baseline_double_response(request)`; M4's `CubeStrategy` replaces both. The arena is cubeless, so unit tests on hand-built positions cover the rule.

### Q004-RESIGNATIONS
**Question:** How does the heuristic bot handle resignations?

**Decision:** As every policy bot: offers are answered by `answer_resignation` (ADR-012), which `policy_decision` and `PolicyAgent` call before any policy method; the bot never offers to resign.

**Rationale:** ADR-012 settled it for all policy bots; the heuristic's evaluation cannot estimate gammon chances any better than the board's best reachable level does.

**Impact:** no code in the policy; a test shows the answer goes through the shared rule.

### Q005-HOW-THE-WEIGHTS-WERE-CHECKED
**Question:** How were the weights chosen, without tuning to the gate?

**Decision:** The weights were set from the principles of Q001, then each was checked by playing the evaluation as it stood against a copy with one weight changed, over 2,000 duplicate-dice games (the arena's `--duplicate`), on seeds 11 to 16, never against Random and never on seed 1. The evaluation as it stood had a hit tempo of 4 pips at first, then none, then the back-checker penalty. A change was kept only when the points-per-game interval was clear of zero, and only when it made sense in backgammon terms:

| Change | Points per game for the change | Kept |
|---|---|---|
| no hit tempo (4 pips) in the blot cost | +0.12 | yes |
| a back-checker penalty of 2 pips, then 3 | +0.06, then +0.04 | yes, 3 |
| a back-checker penalty of 4, 6 or 8 pips instead of 3 or 4 | within ±0.02, not significant | no |
| point values halved / times 1.5 | −0.05 / −0.05 | no |
| prime values doubled / halved | −0.03 / not significant | no |
| blot risk times 1.25 / 0.75 | −0.06 / not significant | no |
| no borne-off value | −0.04 | no |
| counting every checker as a shooter while one is on the bar | −0.05 | no |
| no point values / no prime values | −0.09 / −0.05 | no |
| a stack penalty, a closed-board cost of 12 or 36, no crossover cost | not significant | no |

**Rationale:** duplicate dice cancel most of the luck, so 2,000 games resolve differences of about 0.04 points per game; Random is a poor sparring partner (every variant beats it), and the gate's seed must stay a fresh test.

**Impact:** the plan records the runs; the docs give the reasons, not the tuning history.

### Q006-MODULES-AND-API
**Question:** Where does the code live, and what is public?

**Decision:** Three modules in `backgammon_ai/policies/`:
- `race.py`: `in_contact`, `wastage`, `keith_count`, on counts;
- `cube_baseline.py`: `baseline_cube_action`, `baseline_double_response`;
- `heuristic.py`: `Features`, `features`, `shots` and `HeuristicPolicy`.

All are exported by `backgammon_ai.policies` and the package root. The weights are private, documented constants.

**Rationale:**
- The race measures serve both the evaluation's race terms and the cube rule; a module of their own keeps the import graph acyclic (the policy imports the cube rule, which must not import the policy).
- PubEval imports the cube rule without importing the heuristic.
- Counts are the engine's own representation for "one side's checkers"; the evaluation runs on counts after each play, where building a `Board` would cost more than the evaluation itself.
- Configurable weights would serve no caller today (Z113); constants keep the policy free of configuration, and the docs explain them.

**Impact:** `from backgammon_ai import HeuristicPolicy`; `from backgammon_ai.policies import baseline_cube_action, baseline_double_response`.

### Q007-APPLYING-PLAYS-AND-TIES
**Question:** How does the policy find the position after a play, and which play wins a tie?

**Decision:**
- It copies the two counts and applies the play's moves (a checker from `from_point` to `to_point`, a hit sending the checker on `25 - to_point` to its bar), as the engine's fast generator does. The plays come from `legal_plays`, so no rule is checked again; a property compares the result with `apply_play`.
- The first play with the highest total wins: the lowest play id among equal totals.

**Rationale:** `apply_play` checks each move against the rules and builds a validated board, about ten times the cost of the evaluation; the policy needs only the counts. The lowest id is the order of `legal_plays()`, stable in every process.

**Impact:** U007 and U014.

### Q008-SPEED-TARGET
**Question:** How fast must a decision be, and how is it tested?

**Decision:**
- Targets (N002): positions from games, median under 1 ms and 99th percentile under 10 ms; crafted worst cases under 250 ms.
- One test: the crafted worst case (1-1 with 1,654 plays and 15 blots facing 9 shooters) decides within 2.5 s, the best of three runs.

**Rationale:**
- In the pool, the deadline is 5 s (`BOT_DEADLINE`); as a fallback, the decision runs on the event loop, where every millisecond delays every match. The prototype measured a median of 0.4 to 0.5 ms and a 99th percentile of 5 ms over 2,762 to 8,436 decisions from random games, a maximum of 15 ms there, and 90 to 130 ms on the crafted worst cases, at load averages of 5 to 9.
- The machine's load can slow a CPU-bound test sevenfold (BG-31's lessons); 2.5 s is about 20 times the measured worst case and still half the deadline.

**Impact:** the plan records the measurements on the final code; the docs give them.

### Q009-ARENA-ENTRY
**Question:** How does the heuristic bot join the arena?

**Decision:** `PolicyBot(name="heuristic", summary="Plays the play a hand-written evaluation scores best; doubles only in races.", build=lambda _source: HeuristicPolicy())`, right after `random` in `REGISTRY`, so that the merged list reads `random`, `heuristic`, `pubeval`; the registry's doctest reads `('random', 'heuristic')` until the merge. The registry's tests name the built-in bots without fixing their full list, and the `--help` test allows any padding, so PubEval's entry does not break them again.

**Rationale:** BG-31's hand-off; the bot ignores randomness, so it ignores its source.

**Impact:** `uv run backgammon-arena heuristic random --games 1000 --seed 1` and `uv run backgammon-arena human heuristic` work.

### Q010-SERVER
**Question:** What changes in the server: the fallback only, or also a Heuristic bot people can play?

**Decision:** The fallback only. `built_in_agents` gives the Random bot `fallback=HeuristicPolicy()`; no Heuristic bot user is added.

**Rationale:**
- The ticket asks for the fallback; the bot picker with the difficulty ladder is M5 (US-17), and M2's playable slice plays Random and hot-seat.
- A second bot people can choose would change the wire protocol's `Opponent` (`"random" | "hot_seat"`), the OpenAPI contract BG-25 generates in parallel, and the frontend; BG-24 is editing `main.py` at the same time.
- As a fallback, the heuristic answers what the Random bot's policy could not, including cube decisions: a Random bot that falls back may double in a won race. That is the ticket's intent: the fallback plays well.

**Impact:** a one-line change in `main.py`, its docstring, and one assertion in `test_composition_root.py`. M5 adds the bot users and the picker.

### Q011-DOCS
**Question:** Where is the bot documented?

**Decision:**
- A new page, `.knowledge/03-ai/05-heuristic.md`: the evaluation and its table, the shot model, the race, the choice, the cube rule, resignations, speed, and how it is tested.
- The chapter's `index.md` lists it; `03-bot-ladder.md` marks Heuristic done and states the cube rule for Heuristic and PubEval; the master index's chapter line mentions it; `backend/ai/README.md` lists the bot and the cube rule.
- `AGENTS.md` states nothing that changes, so it is left alone.

**Rationale:** the DoD asks for the evaluation on the AI docs page; the chapter is mirrored into the docs site.

**Impact:** `make docs` renders the page and the API pages of the three modules with warnings as errors.

### Q012-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** small edits only, each listed in the hand-off:
- `backend/ai/src/backgammon_ai/policies/__init__.py` and `backend/ai/src/backgammon_ai/__init__.py`: the new names;
- `backend/ai/src/backgammon_ai/arena/registry.py`: one `PolicyBot`, the import, and the docstrings that list the bots;
- `backend/ai/tests/test_arena_registry.py` and `test_arena_cli.py`: expectations that named only `random`;
- `backend/server/src/backgammon_server/main.py` and `backend/server/tests/test_composition_root.py`: the fallback;
- `.knowledge/03-ai/` and `.knowledge/index.md`; `backend/ai/README.md`.

**Rationale:** BG-33, BG-24 and BG-25 run in parallel; small edits keep their merges mechanical.

**Impact:** the hand-off lists the exact edits.

### Q013-SHARED-CUBE-MODULE
**Question:** BG-33, merged before this ticket, adds `backgammon_ai/policies/cube_baseline.py` with `baseline_cube_action` and `baseline_double_response`, which always roll and always take, and states that this spec owns the rule. How do the two meet?

**Decision:** This ticket writes its rule in a module at the same path, with the same names and signatures (`baseline_cube_action(request: DecisionRequest) -> CubeAction`, `baseline_double_response(request: DecisionRequest) -> DoubleResponse`). `HeuristicPolicy`'s cube methods call them, with no private copy of the rule. The merge keeps this ticket's version, so PubEval follows the rule too; the coordinator updates PubEval's one cube test. The docs page is named `05-heuristic.md`, and PubEval's page becomes `06-pubeval.md` at the merge.

**Rationale:** one documented rule for both M2 policy bots until M4's `CubeStrategy`, which is what the blueprint's open question asks.

**Impact:** an add/add conflict on `cube_baseline.py` and its exports, resolved by keeping this version; this version also brings `race.py`, which it imports.
