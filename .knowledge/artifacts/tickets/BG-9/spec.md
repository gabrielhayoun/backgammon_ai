# Spec: Fast move generator, differential tests and benchmark

**File:** `.knowledge/artifacts/tickets/BG-9/spec.md`
**Task ID:** BG-9
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Add the production move generator of `backgammon_engine`: `legal_plays(board, side, dice)`, a depth-first search that plays moves on a mutable scratch copy of the counts (make) and takes them back (unmake). It returns exactly what the reference generator returns: the same plays, each written with the same canonical moves, in the same order. A differential Hypothesis property and the golden suite prove it, and every movegen property of BG-8 now checks both generators. A standard-library benchmark, run with `make bench`, times both generators on a seeded workload of random games, and its baseline is recorded.
- **Problem.** The reference generator was written for clarity (PY600). On positions from real games it takes about 0.4 ms a roll, and 0.8 ms for a double. The AI calls move generation for every position of self-play and for the 21 rolls of each node of its search, and the server builds a legal-move graph on every roll: pure-Python speed is the build plan's second risk. Speed must not cost correctness: the legal-move graph's leaves (BG-10) and the plays the decider records (BG-12) rely on the canonical plays, so the fast generator must agree with the oracle exactly, not only on which plays are legal.
- **Goals.**
  - About ten times the oracle's speed in pure Python, in one module that still reads top to bottom.
  - Exactly the oracle's output, proven by a differential property at the CI profile, the goldens and the rule properties.
  - A benchmark anyone can run with one command, on a fixed and seeded workload, whose baseline feeds the performance targets still open in PRD OQ-04.
  - A small, measured increase in CI time; the benchmark itself never runs in `make check`.

## Success Criteria

- **S001-FAST-GENERATOR**: `backgammon_engine.movegen` provides `legal_plays(board, side, dice)`, a depth-first search with make and unmake over a mutable scratch copy of the counts; nothing mutable escapes it (ticket description, PZ206).
- **S002-EQUALS-THE-ORACLE**: for every generated position and roll, `legal_plays` returns exactly the tuple `reference_plays` returns (the same plays, the same canonical moves, the same order); a differential property checks it at the active Hypothesis profile, 2,000 examples in CI (AC 1).
- **S003-GOLDENS-PASS**: the golden suite passes against `legal_plays` (AC 2).
- **S004-BENCHMARK**: `make bench` times both generators over a fixed, seeded workload of positions and rolls and prints a short table; the baseline result is recorded in the repository (AC 3).
- **S005-PROPERTIES-PASS**: maximal dice, the higher-die rule, bar first and mirror symmetry pass for the fast generator, and so does every other movegen property of BG-8 (AC 4).
- **S006-COVERAGE-AND-PURITY**: `make test-backend` keeps the engine at 100% branch coverage; the engine still has no runtime dependency and does no I/O (AC 5).
- **S007-DOCUMENTED**: reST docstrings with runnable examples; a knowledge page explains how the fast generator works and how to run and read the benchmark, with the baseline; `make docs` passes (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-LEGAL-PLAYS**: `legal_plays(board, side, dice) -> tuple[Play, ...]` takes the arguments of `reference_plays` and returns the same type (BG-8 Q002); the result is never empty (a roll with no move gives the empty play).
- **F002-SAME-PLAYS-SAME-ORDER**: for every valid board, side and roll, in any variant, `legal_plays` equals `reference_plays`: one play per final position, each written as the greatest move sequence under BG-8's L002, sorted greatest first.
- **F003-MAKE-UNMAKE**: the search plays a move on its scratch counts in place (make: the checker leaves its point for its target, slot 0 when it bears off, and a hit blot goes to the opponent's bar) and takes it back exactly (unmake: the inverse, last move first).
- **F004-CANONICAL-ORDER**: the search builds move sequences in canonical order only: each move ranks no higher than the move before it, ranking moves by starting point, then die (L002). With doubles, the starting points never increase.
- **F005-DICE-RULES**: the maximum-dice rule (a branch that bears off the side's last checker counts as using every die, BG-8 Q005) and the higher-die rule, with the oracle's results.
- **F006-PUBLIC-API**: `backgammon_engine.movegen` and `backgammon_engine` re-export `legal_plays` (PY201).
- **F007-DIFFERENTIAL-PROPERTY**: a Hypothesis property asserts `legal_plays(...) == reference_plays(...)` over generated positions with any roll, with doubles, and over one-die positions (Q010).
- **F008-GOLDEN-SUITE**: `legal_plays` joins the generator list of `test_goldens.py` (BG-8 Q002).
- **F009-PROPERTIES-FOR-EVERY-GENERATOR**: each movegen property of BG-8 checks both generators on each example (Q009).
- **F010-MAKE-UNMAKE-TESTS**: tests show that making a play's moves gives the board `apply_play` gives, and that unmaking them restores the start (ticket, unit tests).
- **F011-BENCHMARK-SCRIPT**: `backend/engine/benchmarks/movegen_benchmark.py` plays a seeded number of random games, times both generators on every position and roll of those games (best of several runs), and prints one row per generator; `--games`, `--seed` and `--repeat` change the workload; it refuses to time generators that disagree.
- **F012-MAKE-BENCH**: `make bench` runs the benchmark with its defaults; `make check` and CI never run it (BG-18 runs it nightly).
- **F013-BASELINE-RECORDED**: the baseline table, with the machine, the Python version, the date and the command, is recorded on the knowledge page (F014) and in this spec (Q013).
- **F014-DOCS-PAGE**: `.knowledge/01-game-domain/03-fast-move-generation.md` explains the fast generator, how it is checked, and how to run and read the benchmark; the chapter index, the master index, the move-rules page, the daily-workflow page and the repository tour point to it or to `make bench`.

**Non-Functional Requirements**

- **N001-PURITY**: the engine still imports only the standard library (`functools` is new) and does no I/O (ADR-002); the benchmark, which prints, lives outside the package, in `backend/engine/benchmarks/`. `lint-imports` and `deptry` stay green.
- **N002-SPEED**: about ten times faster than the oracle on the benchmark's workload; the benchmark records the figure. No timing is asserted in tests or CI, where shared runners are noisy; OQ-04 sets budgets later.
- **N003-READABILITY**: one module, `movegen/fast.py`, that reads top to bottom: the public function, the search with its make and unmake, move generation, and what happens at a leaf. Optimisations only where a profile showed they matter (PY600, PY601, PY607, PY608), each recorded with its measurement (Q007).
- **N004-IMMUTABILITY-AND-TYPES**: mypy `--strict` with no `Any` (PY109, PY118); the mutable scratch state lives inside one private object for one call (PZ206); results are tuples of frozen plays (PY301, PY319); the shared checker moves are frozen values (Q006).
- **N005-DOCSTRINGS**: reST docstrings on every public module and function (PY400, PY401), with a runnable example (PY405, Y413).
- **N006-COVERAGE**: the engine stays at 100% branch coverage (Y416).
- **N007-CI-TIME**: the new tests add less than 10% to the CI backend job, measured and recorded at the checkpoints (Q009, Q010); the benchmark is not part of any test run. Measured on one machine: `HYPOTHESIS_PROFILE=ci make test-backend` takes 104 s, against 96 s for BG-8 (94 s for its test files alone, timed the same day).
- **N008-REPRODUCIBLE-BENCHMARK**: the same seed gives the same workload; timings are the best of several runs with the garbage collector paused (`timeit`); two runs in a row agree within a few percent (ticket, manual testing).

**Dependencies**

- **D001-BG-8-REFERENCE**: `reference_plays`, `legal_moves`, `apply_move`, `apply_play`, the canonical order (L002), the goldens and their loader, the strategies and the movegen properties (PR #18, which this branch is stacked on).
- **D002-BG-7-VALUE-OBJECTS**: `Board`, `Side`, `Dice`, `CheckerMove`, `Play`, `Variant`, point numbering and the Hypothesis profiles (PR #11).
- **D003-NO-NEW-TOOLS**: the standard library only: `timeit`, `random` and `argparse` for the benchmark; no pytest-benchmark. Nothing is installed.
- **D004-DOWNSTREAM**: BG-10 checks that the graph's leaves equal `legal_plays()`; BG-12 accepts `PlayMade` only for a legal play; BG-18 runs `make bench` nightly and keeps its output; BG-20 and the other AI tickets call `legal_plays()`.

**Edge Cases**

- **E001-NO-MOVE**: a roll with no legal move gives exactly the empty play, including a dance from the bar.
- **E002-EVERY-CHECKER-OFF**: a side with every checker already off gets only the empty play.
- **E003-TRANSPOSED-DOUBLES**: four moves of a double, by several checkers in any order, are one play, written in canonical order.
- **E004-PARTIAL-DOUBLES**: a double that can be played only one, two or three times gives plays of that many moves.
- **E005-SHORTER-BRANCH-FIRST**: a branch that uses fewer dice can be found before one that uses more; what was recorded for the shorter one must then be dropped.
- **E006-HIGHER-DIE**: when only one die of a non-double can be played, the higher one if it can move, otherwise the lower.
- **E007-LAST-CHECKER-WITH-DICE-LEFT**: bearing off the last checker counts as using every die; with the 6 and the 1 and a lone checker on the 5-point, the play is `5/off(6)`, not `5/4 4/off(6)`.
- **E008-HIGHEST-POINT-CHANGES**: bearing off from the highest point changes which point is highest for the next die.
- **E009-COMING-HOME-THEN-BEARING-OFF**: the first move brings the last outside checker home, and the second bears off.
- **E010-HIT-THEN-UNMAKE**: a hit sends a blot to the bar, and unmaking the move puts it back on its point, also when a second checker lands on the same point later in the play.
- **E011-BAR-ENTRIES**: entering with either die first, two checkers on the bar, and a bar that empties in the middle of the play.
- **E012-DICE-ORDER**: `Dice(a, b)` and `Dice(b, a)` give the same plays.
- **E013-OTHER-VARIANTS**: test-only variants with 1 to 15 checkers a side follow the same rules.
- **E014-BLACK-TO-MOVE**: plays are written in the mover's own numbering, so Black's plays on a board equal White's on the flipped board.
- **E015-SAME-POINTS-DIFFERENT-HITS**: plays that leave the mover's checkers on the same points but hit different blots stay different plays.

**Out of Scope**

- The legal-move graph and its fixtures (BG-10), the match decider (BG-12), the nightly workflow (BG-18).
- A Rust/PyO3 generator behind the same interface: a contingency of Risk 2, not part of this ticket.
- Returning each play's final position along with the play, which the AI's evaluation may want (Q015, BG-20).
- Numeric performance budgets (PRD OQ-04, M6): the baseline only feeds them.
- Any change to the reference generator, the goldens or the CI workflows.

## Technical Approach

- **Strategy.** Test-first (Y415). Before this spec, a scratch prototype of the search was checked against the oracle on 33,000 generated examples and profiled; the measurements behind each decision are recorded below (Q007). The steps: the module and its first tests, make and unmake, the search with its canonical order and leaf rule, the public API, the differential and rule properties, the golden suite, the benchmark and `make bench`, then the docs.
- **The search.** `legal_plays` copies the mover's and the opponent's counts into two lists, owned by a private `_Search` object. A recursive depth-first search plays the dice one at a time: at each node it lists the legal moves greatest first (L003), plays each one that keeps the sequence in canonical order (make), searches the dice left, and takes the move back (unmake). A node with no dice left or no legal move is a leaf (L004).
- **Why canonical order loses nothing.** If a legal sequence plays a move and then a higher-ranked move of another checker, the two can be swapped: the result is legal, uses the same dice and reaches the same position (L002). So the greatest sequence that reaches any position is in canonical order, and the search only needs those. For doubles this replaces up to 24 orders of four moves by one.
- **Why the first leaf wins.** Moves are tried greatest first, so the search meets its leaves in decreasing order of their move sequences. The first leaf to reach a position therefore carries the greatest sequence, its canonical play, and the plays come out already sorted. No sort, no comparison of sequences.
- **Technology.** Standard library only: `functools.cache` in the engine; `argparse`, `random`, `timeit` and `platform` in the benchmark.
- **Integration points.**
  - `movegen/fast.py` (new), `movegen/__init__.py` and the package `__init__.py`.
  - `backend/engine/tests/`: a new test module; `test_goldens.py`, `test_movegen_properties.py`, `test_package.py` and `strategies.py` extended.
  - `backend/engine/benchmarks/` (new) and the `Makefile` (`bench`, and the benchmark joins `typecheck-backend`).
  - `.knowledge/01-game-domain/` and `.knowledge/00-getting-started/`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (a pure engine: no dependency, no I/O; the benchmark stays outside the package)
- `ADR-003 - Server-authoritative legal-move graph` (`legal_plays()` serves the AI; leaves deduplicated by final position, one canonical play each; "move generation must be fast; a benchmark is recorded from M1")
- `ADR-006 - Contract code generation` (the shared golden fixtures the fast generator must pass)
- No new ADR: the decisions below are local to move generation and its benchmark, and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: the search and its make and unmake in one module; the benchmark in its own folder.
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS (goldens), Y407-TEST-DATA, Y412-TEST-HELPERS, Y413-DOCTEST, Y414-PROPERTY-TESTING (the differential property), Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z202-PREMATURE-ABSTRACTION and Z113-SPECULATIVE-GENERALITY: no generator protocol, no public search class, no final positions in the result until a ticket needs them.
  - Z203-MISSING-ABSTRACTION: the properties loop over one list of generators instead of being copied for the fast one.
  - Z305-SLOW-TESTS: properties share their drawn example between generators (Q009); the benchmark is not a test.
  - Z306-TESTING-PRIVATE-METHODS: one deliberate, documented exception: the make and unmake round trips the ticket asks for (Q008).
  - Z308-TEST-CODE-IN-PRODUCTION: helpers and fixtures stay in the tests folder; the benchmark lives outside the package.
- **Python:**
  - PY600-PREMATURE-OPTIMIZATION, PY601-PROFILE-FIRST, PY604-CACHING, PY606-SLOTS, PY607-LOCAL-LOOKUPS, PY608-EARLY-RETURN: Q007 lists what was measured, adopted and rejected.
  - PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS: the returned plays and the shared moves.
  - PY201-PUBLIC-API, PY400 to PY405 (docstrings), PY109, PY118.
- **Python anti-patterns avoided:** PZ206-MUTABLE-RETURN-INTERNAL (the scratch lists never leave the search), PZ115-DATACLASS-WITH-BEHAVIOR (the search is a plain class), PZ200-MUTATING-ARGUMENTS (the search changes only its own copy, never the board it was given), PZ209-CACHING-MUTABLE (only frozen moves are cached).

## Detailed Component Design

- **C001-FAST-GENERATOR**: `movegen/fast.py`, the fast generator.
  - Public interface: **A001-LEGAL-PLAYS**, `legal_plays(board: Board, side: Side, dice: Dice) -> tuple[Play, ...]`.
  - Internal data: M001 (`_Search`), M002 (the shared checker moves).
  - Algorithms: L001 (the search), L002 (canonical order), L003 (moves greatest first), L004 (leaves).
  - Errors: none of its own; every input is a validated value object, and the search never builds an invalid one.
  - **Follows:** PY600, PY601, PY302 (the public function is pure), PY606, Y107. **Avoids:** PZ206, PZ200, Z113.

- **C002-MOVEGEN-PACKAGE**: `movegen/__init__.py` re-exports `legal_plays` next to the reference functions, and its docstring introduces both generators.

- **C003-PUBLIC-API**: `backgammon_engine/__init__.py` re-exports `legal_plays` in its sorted `__all__`. Module graph, still acyclic (Z101): `movegen.fast` imports `board`, `dice`, `play`, `points` and `side`, not the reference generator.

- **C004-TEST-SUITES**:
  - `backend/engine/tests/test_fast_plays.py` (new): unit tests of `legal_plays` (U001 to U007), make and unmake round trips (U008, U009), the differential property (U011).
  - `test_goldens.py`: `legal_plays` joins `GENERATORS` (I001).
  - `test_movegen_properties.py`: each property checks every generator in its `GENERATORS` (U012).
  - `strategies.py`: `double_rolls`. `test_package.py`: `legal_plays` among the exported names (U010).

- **C005-BENCHMARK**: `backend/engine/benchmarks/movegen_benchmark.py` and the `Makefile`.
  - **A002-BENCHMARK-CLI**: `uv run python backend/engine/benchmarks/movegen_benchmark.py [--games N] [--seed S] [--repeat R]`, defaults 20 games, seed 2026, best of 5; `make bench` runs it with the defaults. Exit status 0, or 1 when the generators disagree.
  - Algorithms: L005 (workload), L006 (timing and table).
  - `make typecheck-backend` also type-checks a package's `benchmarks/` folder when it has one (Q012).

- **C006-DOCS**: `.knowledge/01-game-domain/03-fast-move-generation.md` (new), the chapter and master indexes, a pointer from `02-move-rules.md`, `make bench` in the daily-workflow page's table and in the repository tour.

**Algorithms**

- **L001-FAST-PLAYS**:
  1. Copy the mover's and the opponent's counts into two lists, each in its own numbering.
  2. The dice to play: the higher die then the lower for a non-double; four times the number for a double.
  3. Search depth first from the start (L002 to L004): at each node, list the legal moves of the dice left; a node with no dice left or no legal move is a leaf. Otherwise, for each move that ranks no higher than the previous move, make it, search the dice left, unmake it. A double uses one copy of its number per move; a non-double leaves the other die.
  4. After the search, if a non-double could be played with one die at most, keep the plays of the higher die, if there are any.
  5. Return the recorded plays, in the order they were recorded.
- **L002-CANONICAL-ORDER**: a move's rank is `(from_point, die)`, as in BG-8's L002; the first move may be any legal move, and each later move must rank no higher than the one before it. Nothing is lost. Suppose a legal sequence plays move `a` and then a higher-ranked move `b`. Then `b` moves another checker, one that stood on its point before `a` (the checker `a` moved lands lower than `a`'s start), and `b` then `a` is also legal and reaches the same position:
  - blocked points never change during a play, since only blots can be hit, and whichever of the two lands first on a blot hits it;
  - a checker on the bar before `a` forces `a` to enter, so `b`, ranked at least as high, enters too, and the bar held both checkers;
  - if `b` bears off, every checker was home after `a`, so also before it (`a`'s checker starts no higher than `b`'s), and the highest occupied point is the same before and after `a`;
  - if `a` bears off from the highest point with a larger die, `b` starts on that same point (a higher start would contradict it), which `a`'s checker still occupies after `b`.

  Swapping gives a greater sequence of the same length and the same final position, so the greatest sequence reaching a position, the canonical play, has no such pair, and the search finds it. A node whose legal moves all rank higher than its last move is not a leaf: those sequences are found, in canonical order, through another branch.
- **L003-MOVES-GREATEST-FIRST**: with a checker on the bar, only entering moves, the higher die first: point `25 - die`, unless the opponent holds it with two or more checkers (a hit on one). Otherwise one scan of the points from 24 down; the first occupied point is the highest. For each occupied point, the higher die first: a move to `point - die` unless the opponent holds that point (a hit on one); when the die reaches the tray or beyond, a bear-off if the highest point is in the home board, with the exact die or from the highest point.
- **L004-LEAVES**: a leaf uses as many dice as it has moves, or every die of the roll when the side has borne off every checker (BG-8 Q005). A leaf that uses fewer dice than the most found so far is ignored; one that uses more drops everything recorded so far. Otherwise its final position, the tuple of the mover's 26 counts followed by the opponent's 26, is looked up, and the first leaf to reach a position records its moves (Q004, Q005).
- **L005-BENCHMARK-WORKLOAD**: a `random.Random(seed)`; for each game, the starting position with White to move; each turn rolls two dice, records the board, the side and the roll, picks one of `reference_plays` at random and applies it with `apply_play`, until the mover has borne off every checker; then the other side moves.
- **L006-BENCHMARK-TIMING**: one untimed pass of each generator warms it up and checks that both return the same plays for every scenario (V001); then the non-doubles and the doubles are timed separately, each with `timeit.Timer.repeat(number=1, repeat=R)`, and the best of each is kept (`timeit` pauses the garbage collector). A generator's time for all rolls is the sum of its two best times. The table shows, for each generator, the microseconds per position for all rolls and for doubles, positions per second, plays per second, and the speed-up over the reference.

## Data Model

- **M001-SEARCH** (private): `_Search`, a plain class with `__slots__` (PZ115, PY606), alive for one call.
  - `mine`, `theirs`: `list[int]`, the scratch counts of the side to move and of its opponent, each in its own numbering.
  - `_path`: `list[CheckerMove]`, the moves made so far; `_checkers`: the variant's checkers per side; `_dice_count`: 2, or 4 for a double.
  - `_most`: the most dice a leaf has used so far; `_found`: `dict[tuple[int, ...], tuple[CheckerMove, ...]]`, the canonical moves of each final position reached with that many dice, in the order found.
- **M002-SHARED-CHECKER-MOVES** (private): `_checker_move(source, die, hit)`, cached with `functools.cache`: one frozen `CheckerMove` per starting point, die and hit flag, at most 300 of them, shared by every search (Q006).
- **M003-PLAY-RESULT**: `tuple[Play, ...]`, equal to `reference_plays`'s result: never empty, one play per final position, greatest first.
- **M004-BENCHMARK-SCENARIO** (benchmark): a board, the side to move and its roll.
- **M005-BENCHMARK-TABLE** (benchmark): one row per generator: `all us/pos`, `doubles us/pos`, `positions/s`, `plays/s`, `speed-up`; above it, the versions, the machine and the workload.
  - **V001-GENERATORS-AGREE**: the benchmark times nothing unless both generators return the same plays for every scenario of the workload; otherwise it names how many disagree and exits with status 1.
- **Immutability.** Only the search's own lists and dictionary change, and only during one call; everything returned or cached is frozen. **Follows:** PY301, PY319. **Avoids:** PZ206, PZ209.

## Testing Strategy

**Unit Test Scenarios**

- **U001-OPENING**: from the starting position, 6-5 gives the seven plays of BG-8's U017 in the same order; 6-1 matches the reference generator (the module's doctest) (F001, F002).
- **U002-DOUBLES**: 5-5 from the start; four checkers that can reach the same points in many orders give each final position once, in canonical order; partial doubles of one, two and three moves; a double that enters from the bar and then moves on (E003, E004, E011).
- **U003-BEAR-OFF-EDGES**: the highest point changes during the play; a checker comes home with the first die and another bears off with the second; the last checker with dice left (`5/off(6)`); a higher die refused from a lower point (E007, E008, E009).
- **U004-SHORTER-BRANCH-FIRST**: a position whose first branches in search order use one die while a later one uses two: only two-dice plays come out (E005).
- **U005-HIGHER-DIE**: either die but not both gives the higher; only the lower can move (E006).
- **U006-NO-MOVE**: a dance, a blocked checker, and every checker already off give `(Play(),)` (E001, E002).
- **U007-HITS**: two plays on the same points with different hits; a hit belongs to the first checker that lands on the blot (E010, E015).
- **U008-MAKE-UNMAKE-ROUND-TRIPS**: for every golden position and every reference play of its roll, making the play's moves on a fresh search gives the counts of `apply_play`'s board, and unmaking them, last first, restores the starting counts (F003, F010, E010).
- **U009-MAKE-UNMAKE-SINGLE-MOVES**: a hit puts the blot back on its point when unmade; a bear-off and a bar entry are restored (F003, E010, E011).
- **U010-PUBLIC-API**: `legal_plays` is exported from `backgammon_engine` and `backgammon_engine.movegen`; the doctests run (F006, N005).

**Property Test Scenarios** (Hypothesis, at the active profile)

- **U011-PROP-DIFFERENTIAL**: `legal_plays(board, side, dice) == reference_plays(board, side, dice)`, drawing from `positions()` with any roll, `positions()` with a double, and `one_die_positions()` (S002, F002, F007, Q010).
- **U012-PROP-RULES-FOR-EVERY-GENERATOR**: BG-8's ten movegen properties (soundness, completeness, maximal dice, the higher die, bar first, conservation, pip arithmetic, distinct positions, mirror symmetry, dice order) check both generators on each example (S005, F009, Q009).

**Integration Test Scenarios**

- **I001-GOLDENS**: the 61 goldens pass against `reference_plays` and `legal_plays` (S003, F008).
- **I002-BACKEND-GATES**: `make test-backend` passes with 100% engine branch coverage; `HYPOTHESIS_PROFILE=ci make test-backend`, the command CI runs, is timed before and after (S006, N007).
- **I003-BENCHMARK-RUNS**: `make bench` runs, prints the table, and two runs agree within a few percent (S004, N008).
- **I004-DOCS-BUILD**: `make docs` renders the new page and the API page of `movegen.fast` with warnings as errors (S007).
- **I005-FULL-CHECK**: `make check` and `uv run pre-commit run --files <changed files>` pass.

**Test Data Requirements**

- **T001-GOLDENS**: `contracts/fixtures/golden-positions.json` and its loader, unchanged (BG-8).
- **T002-STRATEGIES**: `positions()`, `one_die_positions()`, `with_rolls()`, `dice_rolls`, `non_double_rolls`, and the new `double_rolls`.
- **T003-BUILDERS**: `position()` and `notation()` from `builders.py`, unchanged.
- **T004-BENCHMARK-WORKLOAD**: 20 random games from the starting position with seed 2026, built by the benchmark itself (L005).

## Risk Assessment

- **R001-SUBTLE-DIVERGENCE**: the fast generator could differ from the oracle on rare positions, in the canonical form or the order rather than in the set of plays. Impact high (BG-10's leaf ids, BG-12's records), probability medium. Mitigation: the differential compares whole tuples, at 2,000 examples in CI and 100,000 nightly, with nearly half of its examples drawn from doubles; the prototype agreed on 33,000 examples; unit tests pin canonical forms on purpose-built positions (U001 to U007).
- **R002-CI-TIME**: every new property costs about 2.5 s at the `ci` profile, mostly to draw its examples, and the CI backend job already takes about 96 s. Impact medium, probability high. Mitigation: one new property, and the existing ones share each drawn example between the generators (Q009); timings recorded before and after.
- **R003-BENCHMARK-NOISE**: timings depend on the machine and its load. Impact low. Mitigation: best of five runs with the garbage collector paused, a fixed workload, two runs compared; the speed-up, a ratio, is the figure that travels between machines (Q013).
- **R004-PRIVATE-TEST-SEAM**: the round-trip tests know the private search. Impact low (they change with it), probability low. Mitigation: they use only its constructor, `make`, `unmake` and the two count lists (Q008).
- **R005-NIGHTLY-COST**: at 100,000 examples, the differential property runs the slow oracle 100,000 times. Impact low, probability high. Mitigation: about two minutes without coverage, within the nightly budget BG-8 estimated (BG-18).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so BG-10, BG-12, BG-18 and the AI tickets can rely on them.

### Q001-MODULE-AND-NAME
**Question:** Where does the fast generator live, and what is it called?

**Decision:** `movegen/fast.py`, next to `movegen/reference.py`, with one public function, `legal_plays(board, side, dice) -> tuple[Play, ...]`, re-exported from `backgammon_engine.movegen` and `backgammon_engine`.

**Rationale:** the build plan and ADR-003 name `legal_plays()`; BG-8's Q002 fixed its arguments and result to match `reference_plays`, so the two are interchangeable in the golden suite, the properties and the benchmark. "Reference" and "fast" say what each module is for.

**Impact:** BG-10 adds the graph as another module of `movegen/`; callers import `legal_plays` from the package.

### Q002-SEARCH-DESIGN
**Question:** How is the search organised, and where does its mutable state live?

**Decision:** a private, plain class, `_Search`, holds the scratch counts (two `list[int]`), the moves made and the leaves found, for one call. Its `make` and `unmake` change the counts in place; a recursive method plays the dice depth first. `legal_plays` builds one search and returns its plays.

**Rationale:** make and unmake avoid building a position for every node, which is what the oracle spends its time on; a depth of at most four keeps recursion simple and cheap. Keeping the state in one object for one call means nothing mutable is shared or escapes (PZ206), and the public API stays a pure function. The class is private because no caller needs a search object (Z113).

**Impact:** BG-10 may reuse the search's ideas but not its object; a public search class can come later if the AI needs make and unmake across plays.

### Q003-CANONICAL-ORDER-PRUNING
**Question:** How does the search avoid enumerating every order of the same moves, doubles above all?

**Decision:** a move may follow another only if it ranks no higher, by starting point and then die (L002). For doubles the starting points never increase; for a non-double, the second move starts lower than the first, or on the same point with the lower die.

**Rationale:** the exchange argument in L002 shows that every final position keeps its greatest sequence, so the oracle's canonical play is always found. Measured with the prototype on the benchmark's workload (2,342 positions from 20 random games): for doubles the search meets exactly one leaf per play (16,748 leaves for 16,748 plays), against 9.6 without the rule (161,200 leaves, and 4,694 instead of 371 for the worst position); for non-doubles, 1.08 leaves per play against 1.84. It is also the "doubles in a canonical order" of the build plan.

**Impact:** the unit tests pin transposed doubles (U002); the differential property checks the argument on generated positions.

### Q004-FIRST-LEAF-WINS
**Question:** How does the search pick each position's canonical play and sort the plays, without comparing sequences?

**Decision:** moves are listed greatest first (L003), so leaves are met in decreasing order of their sequences; the first leaf to reach a position records its moves, and the recorded order is the result's order.

**Rationale:** depth first with children in decreasing order visits sequences in decreasing lexicographic order, and no leaf is a prefix of another. The canonical play is the greatest sequence reaching a position (BG-8 Q004), so it is the first one met, and the plays come out greatest first. This removes the oracle's rank comparisons and its final sort.

**Impact:** the order of moves in L003 is part of the algorithm, and a comment says so.

### Q005-DEDUPLICATION-KEY
**Question:** ADR-003 deduplicates leaves by the GNU Backgammon position key. Does the fast generator compute that key for every leaf?

**Decision:** no. It deduplicates by the final counts themselves: a tuple of the mover's 26 counts followed by the opponent's 26.

**Rationale:** two positions of one variant have equal position keys exactly when their counts are equal, so both group the leaves into the same plays; the key's bit packing would cost more than the rest of the leaf's work. The differential property checks that the plays are the same as the oracle's, which deduplicates by the key itself.

**Impact:** the key stays the identity of a position outside the search (BG-10's leaves, BG-11's Position IDs).

### Q006-SHARED-CHECKER-MOVES
**Question:** Does the search build a new `CheckerMove` for every move it considers?

**Decision:** no. `_checker_move(source, die, hit)` is cached with `functools.cache`: one frozen move per starting point, die and hit flag, at most 300, shared by every search and every returned play.

**Rationale:** checker moves are immutable values, so sharing them is safe (PY604; PZ209 concerns mutable values). Measured with the prototype on positions from ten seeded random games: about 34 µs per position with the cache, 56 µs without it, since every `CheckerMove` validates itself when built.

**Impact:** plays from different calls may share move objects, which equality and hashing make invisible.

### Q007-MEASURED-OPTIMISATIONS
**Question:** Which other optimisations does the hot loop get?

**Decision:** none beyond Q003, Q004 and Q006. Profiled with `cProfile` on positions from ten seeded random games, the prototype's time splits between the recursion (about 21%), listing moves (20%), building the returned plays (17%), make and unmake (16%) and leaves (12%). Two candidates were measured and rejected: recording the last die's leaves without recursing (3% faster) and a precomputed table of moves instead of the cache (no gain).

**Rationale:** PY601: profile first; PY600: an optimisation that buys a few percent does not pay for a less regular search. Local-variable lookups (PY607) and early returns (PY608) are used where they are also the clearest code: the counts are read through locals in the move scan, and a leaf that uses too few dice returns at once.

**Impact:** a later optimisation must show its measurement on the benchmark, and the differential property guards it.

### Q008-TESTING-MAKE-AND-UNMAKE
**Question:** The ticket asks for make and unmake round-trip tests, but make and unmake are private. How are they tested?

**Decision:** `test_fast_plays.py` imports the private `_Search` on purpose, and uses only its constructor, `make`, `unmake` and its two count lists: for every golden position and every reference play, making the play's moves gives the counts of `apply_play`'s board, and unmaking them restores the start (U008, U009).

**Rationale:** the differential property would show a bookkeeping error as a wrong play, far from its cause; the round trips point at it directly, and comparing with `apply_play` checks make against the oracle. It is a narrow, documented exception to Z306; the goldens give 61 varied positions with hits, entries and bear-offs, without the cost of another Hypothesis property.

**Impact:** renaming the search's make, unmake or count lists means updating these tests.

### Q009-PROPERTIES-FOR-EVERY-GENERATOR
**Question:** How do BG-8's properties (maximal dice, higher die, bar first, mirror symmetry and the others) check the fast generator without doubling their cost?

**Decision:** `test_movegen_properties.py` lists both generators in `GENERATORS`, and each property checks every generator on the example it draws, naming the generator in its assertion messages.

**Rationale:** measured at the `ci` profile (2,000 examples), drawing the examples alone takes about 2.6 s, while a whole property takes 2.4 to 3.8 s, so running the fast generator on the same example costs little. Parametrising the ten properties over both generators would run ten more properties, about 25 to 30 s more in the CI backend job; checking both generators on each example adds a few seconds: measured, the ten properties went from 30.0 s to 33.0 s at the `ci` profile without coverage. All ten, not only the four the ticket names, because the cost is small and the module stays uniform.

**Impact:** a third generator joins one list; a failure message names the generator.

### Q010-DIFFERENTIAL-PROPERTY
**Question:** What does the differential property draw, and how many examples does it run?

**Decision:** `st.one_of(with_rolls(dice_rolls), with_rolls(double_rolls), one_die_positions())`, at the active profile's size: 100 examples locally, 2,000 in CI, 100,000 nightly; no `max_examples` override. It compares the whole tuples.

**Rationale:** the ticket asks for the CI profile. Doubles are where canonical order prunes the most, so a dedicated strategy draws them: nearly half of the examples are doubles (47% at the `ci` profile) instead of a sixth; the one-die positions reach the higher-die rule and the case where only the lower die moves. Comparing tuples checks the set, the canonical moves and the order at once. Measured at the `ci` profile: 2.6 s without coverage, close to the cost of drawing the examples.

**Impact:** BG-18's nightly profile runs it at 100,000 examples, about two minutes.

### Q011-BENCHMARK-WORKLOAD
**Question:** Which positions and rolls does the benchmark time?

**Decision:** every position and roll of 20 random games, played from the starting position with a `random.Random(2026)`: each turn rolls two dice and plays one of the legal plays at random, until a side has borne off every checker. `--games`, `--seed` and `--repeat` change the defaults.

**Rationale:** the AI calls move generation on positions from games, so game positions are the workload that matters: contact, hits and entries, races and bear-offs, doubles one roll in six. Random play from a fixed seed is reproducible without storing a file of positions. The reference generator picks the plays, so the workload does not depend on the code being measured.

**Impact:** changing the defaults changes the numbers; the page records the defaults with the baseline.

### Q012-BENCHMARK-LOCATION-AND-COMMAND
**Question:** Where does the benchmark live, how is it run, and how is it kept from rotting?

**Decision:** `backend/engine/benchmarks/movegen_benchmark.py`, a standard-library script run by `make bench` (`uv run python backend/engine/benchmarks/movegen_benchmark.py`). `make check` never runs it. ruff lints it like any Python file; `make typecheck-backend` also passes a package's `benchmarks/` folder to mypy when it exists; pytest's doctest collection imports it without running it.

**Rationale:** outside the package, the engine stays free of I/O and the benchmark is not shipped; a script needs no test framework (no pytest-benchmark, D003). Type checking and the import keep it working as the engine changes, while timing stays out of the checks: shared runners are too noisy to assert on, and the nightly run (BG-18) is where it belongs.

**Impact:** two small `Makefile` edits: the `bench` target and the type-check line. BG-18 runs `make bench` and keeps its output.

### Q013-BASELINE-RECORD
**Question:** Where is the baseline recorded, and what does it say?

**Decision:** the baseline table is recorded, with the date, the machine, the Python version and the command, on the knowledge page `.knowledge/01-game-domain/03-fast-move-generation.md`, mirrored into the docs site, and in this spec and the plan's log. Measured on 2026-12-23, Apple M4 Max, macOS 27.2.1, CPython 3.13.15, `make bench` (20 games, seed 2026, best of 5), on 2,342 positions and rolls (363 doubles) with 45,373 plays; a second run agreed within 1%:

| Generator | all us/pos | doubles us/pos | positions/s | plays/s | speed-up |
|---|---|---|---|---|---|
| reference | 394.6 | 819.1 | 2,534 | 49,092 | 1.0x |
| fast | 33.5 | 90.8 | 29,839 | 578,098 | 11.8x |

**Rationale:** the docs site is where readers look for how fast the engine is, and the table needs its context to mean anything. Absolute numbers depend on the machine; the speed-up over the reference, measured in the same run, is the portable figure.

**Impact:** the page is updated when a change moves the numbers noticeably; BG-18 keeps each night's output as an artefact.

### Q014-DOCS-PAGE
**Question:** Where are the fast generator and the benchmark documented?

**Decision:** a new page, `.knowledge/01-game-domain/03-fast-move-generation.md`: how the search works and why it matches the oracle, how it is checked, and how to run and read the benchmark, with the baseline. The move-rules page points to it, and `make bench` joins the daily-workflow page's table of targets and the repository tour.

**Rationale:** one topic per page (AGENTS.md); the rules page states the rules, this page explains a performance-minded implementation of them.

**Impact:** the chapter index and the master index gain a line.

### Q015-PLAYS-ONLY
**Question:** Should `legal_plays` also return each play's final position, which the AI will evaluate?

**Decision:** not now: it returns plays only, like `reference_plays`.

**Rationale:** the ticket and ADR-003 define `legal_plays()` as the plays; the AI's needs are not specified yet (Z113). The search has each final position at hand, so a later function can return them without another search.

**Impact:** BG-20 decides whether to add one, measured with this benchmark.
