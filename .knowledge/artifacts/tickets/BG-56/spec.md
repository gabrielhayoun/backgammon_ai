# Spec: TD-Gammon on the ladder: 0-, 1- and 2-ply bots

**File:** `.knowledge/artifacts/tickets/BG-56/spec.md`
**Task ID:** BG-56
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Put the committed champion on the ladder (FR-302, UAT-23):
  - **three bots** in the arena, `td-0ply`, `td-1ply` and `td-2ply`, each the n-ply search over `TDEvaluator` on the champion (Q001, Q002);
  - **one loader per process**, `champion_evaluator()`, so that the arena's per-unit builds and every bot share one network (Q004);
  - **the benchmark** `make bench-search`, which times the search on the champion beside the heuristic's and states the batching gain (Q007);
  - **the server defaults** for a TD seat that meets the 5 s deadline without the fallback (Q005);
  - **the strength measurements**, in seeded duplicate-dice runs, recorded in the bot ladder page (Q006).
- **Problem.** BG-55 shipped a network that beats PubEval; nothing plays it yet. The ladder ends at the heuristic search, a server seat (BG-63) has nothing to seat, and BG-58 (the cube strategy) and BG-59 (the ratings) need the bots to exist.
- **Goals.** TD bots that play as the gate measured them, repeat from a seed, run in the process pool like any `Policy` (ADR-012), refuse a bad model when built, and have their speed and strength on record. No new package, no new dependency.

## Success Criteria

- **S001-REGISTERED**: `td-0ply`, `td-1ply` and `td-2ply` are in the arena's registry after `heuristic-2ply` and before `claude`; each is `SearchPolicy` over `TDEvaluator` on the committed champion; each is picklable and the champion is loaded once per process (AC 1).
- **S002-DIFFERENTIAL**: BG-48's differential property runs on the champion's evaluator: the fast search gives the reference's values within the tolerance of BG-48 Q004, and the same play unless two plays are within it (AC 2).
- **S003-BENCH**: `make bench-search` prints the champion's search beside the heuristic's: decisions a second at 0, 1 and 2 plies, positions per decision, calls per decision and the table's hit rate, and states the batching gain (AC 3).
- **S004-SERVER-DEFAULTS**: the depth and budget of a TD seat that meets a 5 s deadline without the fallback are recorded (Q005) (AC 4).
- **S005-STRENGTH**: the strengths are measured in duplicate-dice games, with their intervals, and the ladder's order is stated in the bot ladder page (Q006) (AC 5).
- **S006-REPRODUCTION**: `td-0ply` against `pubeval`, 10,000 duplicate-dice games from seed 0, gives the gate's report to the last digit (AC 6): 6,237 wins, 1,932 gammons, 200 backgammons, +0.3866 points a game, in 107.9 s.
- **S007-POOL**: a test plays `td-1ply` through a real `PolicyAgent` pool, with the 5 s deadline, over fixed positions, and sees no fallback (AC 7).
- **S008-CUBE-BASELINE**: the cube and resignation answers follow the baseline, as they do for every search bot, until BG-58 (AC 8).
- **S009-QUALITY**: `make check` and `make docs` pass; `backgammon_ai` stays at 100% line and branch coverage; the ladder, search, network, champion and arena pages and the package README follow.

## Requirements Analysis

**Functional Requirements**

- **F001-TD-BOTS** (`backgammon_ai.td.bots`): `champion_evaluator(folder=None)`, `td_policy(plies, *, top_k=8, budget=None, folder=None)` and `DEADLINE_BUDGET` (Q002, Q004, Q005).
- **F002-REGISTRY** (`backgammon_ai.arena.registry`): three `PolicyBot` entries built by `_build_td`, which imports `backgammon_ai.td` only when a TD bot is built and turns an unreadable champion into an `InvalidConfigurationError` (Q001, Q002).
- **F003-BENCHMARK** (`backend/ai/benchmarks/search_benchmark.py`): the champion's rows, the 0-ply rows, `td-single` and the batching gain (Q007).

**Non-Functional Requirements**

- **N001-DETERMINISM**: the arena's TD bots search a fixed depth, so a seed gives the same games; only a server seat uses `budget` (BG-48 Q005).
- **N002-NO-NUMPY-FOR-OTHERS**: importing the arena or its registry still does not import numpy (PY614): the TD bots import it when built.
- **N003-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings; 100% coverage of `backgammon_ai`; no test plays more than a few games, and the longest, a 2-ply game against Random, takes 9 s.

**Dependencies**

- **D001-BG-53-BG-55**: `TDEvaluator`, the model files, `load_champion()` and the committed champion.
- **D002-BG-47-BG-48**: `SearchPolicy`, the fast search and its time budget.
- **D003-BG-57**: the arena builds each unit's bots again, from `unit_bot_source`; a builder that loads weights caches them per process.
- **D004-DOWNSTREAM**: BG-58 reads the bots' probabilities through `champion_evaluator()`; BG-59 rates them; BG-63 seats them (the server defaults, Q005, and the pickling note, Q003).

**Edge Cases**

- **E001-CHAMPION-MISSING-OR-CORRUPT**: the arena says "the td bots need the committed champion, which cannot be loaded" and the file, with status 2, before a game; a library caller gets the `ModelFileError` of the loader.
- **E002-FAILED-LOAD-NOT-REMEMBERED**: a folder that failed is tried again by the next call.
- **E003-NO-NUMPY**: `--help` and every other bot work without importing numpy.
- **E004-TIES-IN-THE-BATCH**: a network's value moves with the batch by about 1e-16, so two plays within 1e-12 of each other may swap in the fast search; the differential property allows it (Q008).

**Out of Scope**

- The cube strategy (BG-58), the ratings (BG-59) and the server seats (BG-63); changing `.github/` (the nightly run does not time the TD search); a `heuristic-2ply` against PubEval run (35 s a game).

## Technical Approach

- **The bot is a search policy.** Nothing new is a `Policy`: `td_policy` is `SearchPolicy(champion_evaluator(), ...)`, so the arena, the pool and the server treat it as they treat the heuristic bots.
- **One network per process.** `champion_evaluator()` loads through `load_champion()` (every check of the loader, a gating summary required) and keeps the evaluator per folder with `functools.cache`.
- **Measured before designed.** The pickling cost and the decision times were measured first (Q003, Q005); neither needed a new mechanism.
- **Test first (Y415).** `test_td_bots.py` and the registry tests were written before `td/bots.py` and the entries, and the benchmark's test before its rows.

### Related ADRs

- `ADR-012`: policies are stateless, picklable and run in the pool with a deadline; the TD bots keep only their settings and the (read-only) network.
- `ADR-013`: decision 5's open note, "whether pool workers should rather keep the network from their start-up is BG-56's measurement", is answered by Q003. No new ADR: nothing cross-cutting changed.

### Code Quality Considerations

- PY102 (the `Evaluator` protocol is unchanged), PY301 (the benchmark's `Contender` is a frozen dataclass), PY501 and PY507 (the registry raises the package's `InvalidConfigurationError`), PY614 (numpy is imported lazily), Y413 (a doctest on `td_policy`), Z304 (the edge cases above), Z309.

## Detailed Component Design

- **C001-CHAMPION-EVALUATOR**: `champion_evaluator(folder=None)` returns `_evaluator(CHAMPION_FOLDER if folder is None else folder)`, where `_evaluator` is `functools.cache` over `TDEvaluator(load_champion(folder).network)`. The committed folder is read when called, not when the module is imported, so a test can stand in another.
- **C002-TD-POLICY**: `td_policy(plies, top_k=DEFAULT_TOP_K, budget=None, folder=None)` is `SearchPolicy(champion_evaluator(folder), plies=plies, top_k=top_k, budget=budget)`: the settings are checked by `SearchPolicy`, the model by the loader, both when the bot is built.
- **C003-ENTRIES**: `td-0ply` (0 plies, top 8, which a 0-ply bot ignores), `td-1ply` (1 ply, top 8) and `td-2ply` (2 plies, top 4, as `heuristic-2ply`), each `build=lambda _source: _build_td(plies, top_k)`.
- **C004-BENCHMARK**: `Contender(name, evaluator, unbatched)` names an evaluator and builds a fresh `CountingEvaluator` for each row; `time_searches` gives the fast search at 0 plies, both searches at 1 ply (checked against each other before anything prints, for each evaluator) and the fast one at 2 plies, top 8 and top 4, on the sample; `time_single` times the champion valued one position a call (`td-single`); `print_batching_gain` divides the single search's time by the batched one's.

## Testing Strategy

- **U001-BOTS** (`test_td_bots.py`): the evaluator is the committed champion's and is shared; another folder gets its own, loaded once; a missing folder, an ungated model and a corrupt one are refused when the bot is built, a failed load is not remembered, the committed folder is read at call time; the policy's settings; the budget leaves a second; a pickled bot decides as the original; the cube and resignation answers are the baseline's; the classic opening points.
- **U002-DIFFERENTIAL**: the fast search on the champion against the reference, on Hypothesis's small positions at 0 to 2 plies and filters of 1 to 8: values within 1e-12, the same play unless two are that close.
- **U003-POOL**: `td-1ply` through a one-worker `PolicyPool` and a `PolicyAgent` with the 5 s deadline, on five fixed positions (three openings, a middle game, the heaviest), with no warning from the agent and the pool's decisions equal to the in-process ones; `td-2ply` with `DEADLINE_BUDGET` the same.
- **U004-ARENA**: the three names, in order, after `heuristic-2ply` and before `claude`; each the search over the champion; `--help` lists them; an unreadable champion is a usage error that names the file; each bot wins nearly every game of a short seeded duplicate run against Random (20, 10 and 2 games).
- **U005-BENCHMARK** (`test_fast_search.py`): a one-game run prints every row of both evaluators, the 0-ply rows, `td-single`, and the batching gain; the earlier smoke test still passes.
- **M001-MANUAL**: the benchmark and the strength runs below.

## Risk Assessment

- **R001-NOISE**: two runs of the benchmark a few minutes apart differ by up to 2 times (Q005): the defaults leave a margin, and the tables are compared within a run.
- **R002-LINUX-BLAS**: on Linux, numpy's OpenBLAS may use several threads for a batch, and a pool of one process per core would oversubscribe the machine. The benchmark ran on macOS only, so this is not measured (Q009).
- **R003-SHARED-MACHINE**: the strength runs shared a 14-processor laptop with other jobs, so their durations say little; their results, which depend only on the seed, are exact.

## Open Questions

Every question is decided.

### Q001-NAMES-AND-DEPTHS

`td-0ply`, `td-1ply` and `td-2ply`, after the heuristic bots and before `claude`, which stays last. The depths and filters follow the heuristic search's: 0 plies, 1 ply with the top-8 filter, 2 plies with the top-4 filter. The top-8 filter at 2 plies takes 3.7 to 7.5 s on five fixed positions (Q005), so it cannot be the 2-ply rung; and the filter at 2 plies is the same one `heuristic-2ply` uses, so the two 2-ply rungs differ in the evaluator alone. The arena plays fixed depths, so a seed repeats (BG-48 Q005).

### Q002-WHERE-THEY-LIVE

`backgammon_ai.td.bots`, in the package that imports numpy, with `td_policy` and `champion_evaluator` exported from `backgammon_ai.td`; the server's seats (BG-63) build the same bots with a budget. The registry imports `backgammon_ai.td` when a TD bot is built, as it does the Anthropic SDK for `claude`, so the arena's other bots never pay for numpy (a test imports the registry in a fresh interpreter). The registry turns a `ModelFileError` into an `InvalidConfigurationError` that says what is wrong and which file, so the command exits with status 2 instead of a traceback.

### Q003-PICKLING

**Decision:** no change: a TD bot pickles as a search policy over its network, 129,823 bytes, and the pool sends it with every decision as ADR-012 says.
**Rationale (measured):** pickling the bot takes 31 µs and unpickling it 24 µs. Through a real one-worker pool, a 0-ply decision's round trip had a median of 0.291 ms with the champion, against 0.267 ms for the same decision with the heuristic evaluator (a few hundred bytes): the arrays cost 24 µs, 9% of a round trip at 0 plies, and nothing at 1 ply (a median of 8 ms) or 2 plies (hundreds of milliseconds). A worker that kept the network from its start-up would save that, at the price of a second way to build a bot, a policy that is no longer a value, and a champion read from disk in the server. The first decision in a fresh pool took 160 to 180 ms, which a worker's start-up and imports account for. This answers ADR-013's note.

### Q004-ONE-NETWORK-PER-PROCESS

**Decision:** `champion_evaluator()` loads the champion once per process (and once per folder), and every TD bot built in the process shares that evaluator; a failed load is not cached.
**Rationale:** BG-57's arena builds a bot for every match unit, in a worker process for a round-robin; loading takes 1.7 ms warm and 3.7 ms cold, nothing against a match, but a champion read for every unit is waste, and the evaluator keeps no state and a read-only network, so sharing it is safe (ADR-012).

### Q005-SERVER-DEFAULTS

**Decision:** a TD seat on the server plays `td_policy(2, top_k=4, budget=DEADLINE_BUDGET)`, with `DEADLINE_BUDGET` = 4.0 s, under the 5 s deadline of a built-in bot (ADR-012); a cheaper seat plays `td_policy(1)`, which needs no budget; 0 plies needs none either. A budgeted search answers at 2 plies when it completes, else at the deepest depth that did.
**Rationale (measured, `make bench-search ARGS="--games 60 --every 50"`, 2,442 decisions and 49 at 2 plies):** the tables are in the search page. At a load average of 4.6 a 1-ply decision took a median of 8.2 ms and at most 59 ms; a 2-ply decision with the top-4 filter a median of 0.65 s and at most 1.9 s (a quieter run a few minutes before: 0.38 s and 1.5 s); with the top-8 filter a median of 1.9 s and at most 14.3 s (quiet run: 1.4 s and 3.9 s). On the five fixed test positions the top-4 filter took 0.7 to 1.4 s and the top-8 filter 3.7 to 7.5 s. So the top-8 filter at 2 plies does not fit a 5 s deadline reliably and the top-4 filter does, with a budget of 4 s as a guard for a loaded machine, a second ahead of the deadline for the pool and for the chance node the search stops at (BG-48 Q007). The sample's 99th percentile is its slowest decision, 49 being under 100.

### Q006-STRENGTH-PROTOCOL

**Decision:** every measurement is the arena's `backgammon-arena FIRST SECOND --games N --duplicate --seed S`: single money games without the cube, in pairs with the same dice, the first-named bot's points per game with its 95% interval over the pairs. Each comparison has a seed no other run used, except the reproduction, which is the gate's (seed 0). Sizes: 10,000 games for the gate's reproduction; 1,000 for `td-0ply` against `heuristic-1ply`; 3,000 for 1 ply against 0 plies; for 2 plies against 1 ply, 480 games in three runs of 160 with seeds 560 to 562, pooled from their reports (the pooled mean weights each pair equally, and its standard error is the square root of the sum of the squared standard errors of the runs, each weighted by its share of the pairs); the ladder against PubEval in runs of 1,000 to 5,000 games from seed 59, and 300 games of `td-2ply` in two runs, seeds 59 and 590. The results and the commands are in the bot ladder page.
**Rationale:** the pairs of this comparison vary by about 0.8 points, so the 3,000 games of 1 ply against 0 plies, 1,500 pairs, give an interval about 0.04 wide on each side, enough for the +0.17 they found. A game of `td-2ply` against `td-1ply` takes 10 to 20 s of one processor, so the 480 games took about an hour in three processes; their interval is 0.10 wide on each side, so the comparison can rule out a 2-ply advantage above about 0.11 points a game and no smaller one. The sizes were set by what the laptop could run in a few hours, in at most four processes at a time: a first launch of ten starved it and was stopped, and a second was lost to the background-task time limit; the runs reported are the ones that finished.

### Q007-BENCHMARK

**Decision:** `make bench-search` times each search with the heuristic evaluator and with the champion; the 1-ply fast search is checked against the reference for both before anything prints; 0-ply rows are added; `td-single` is the champion valued one position a call, and the line "Batching gain of the champion's search" is the ratio of its time to the batched search's, at 1 ply on every decision and at 2 plies on the sample. The workload is still the heuristic's 0-ply games (seed 2026), the same positions for every row.
**Result:** 10.0 times at 1 ply and 5.0 times at 2 plies in the recorded run, 5.9 and 5.4 in the quieter one; a decision at 1 ply makes 7.5 evaluator calls for 2,250 positions, 300 a call, where one position a call makes 2,250.

### Q008-DIFFERENTIAL-WITH-THE-NETWORK

**Decision:** BG-48's property is run on the champion: values within 1e-12 (relative or absolute) of the reference's; the choice is the same unless the reference's best play is within 1e-12 of another, since a batched network's values move with the batch by rounding (BG-48 Q004). BG-53's seeded test, on real decisions at 1 ply, stays.

### Q009-NOT-MEASURED

On Linux, numpy's OpenBLAS may use several threads for one batch; a pool with a worker for each core, as the server may run, would then oversubscribe it. This machine uses Accelerate and cannot show it. BG-63, which builds the seats and runs on Linux in the image, should measure the TD seat's decisions in the image and set `OPENBLAS_NUM_THREADS=1` in the workers if they are slower than here.

### Q010-SHARED-FILES

`backend/ai/src/backgammon_ai/arena/registry.py`, `td/__init__.py` and `td/bots.py`; `backend/ai/tests/` (`test_td_bots.py` new; `test_arena_registry.py`, `test_llm_arena.py`, `test_td_package.py`, `test_fast_search.py` changed); `backend/ai/benchmarks/search_benchmark.py`; `.knowledge/03-ai/` (`03-bot-ladder.md`, `04-arena.md`, `08-search.md`, `09-td-network.md`, `12-td-champion.md`, `index.md`); `backend/ai/README.md`. The Makefile is unchanged: `bench-search` already runs the benchmark. `.github/` is untouched.

## Results

The recorded results are in the bot ladder page, "TD-Gammon on the ladder"; this table repeats them. Points are per game for the first bot, with the 95% interval over the pairs; every run is `uv run backgammon-arena FIRST SECOND --games N --duplicate --seed S`.

| Run | Games | Seed | Points per game | 95% interval |
|---|---|---|---|---|
| `td-0ply` against `pubeval` (S006: the gate's report, to the last digit) | 10,000 | 0 | +0.387 | +0.361 to +0.412 |
| `td-0ply` against `heuristic-1ply` (AC 5) | 1,000 | 58 | +0.132 | +0.054 to +0.210 |
| `td-1ply` against `td-0ply` (AC 5) | 3,000 | 56 | +0.172 | +0.128 to +0.216 |
| `td-2ply` against `td-1ply` (AC 5; not conclusive) | 480 | 560, 561, 562 | +0.009 | −0.095 to +0.112 |
| `random` against `pubeval` | 2,000 | 59 | −2.506 | −2.534 to −2.478 |
| `heuristic` against `pubeval` | 5,000 | 59 | +0.008 | −0.028 to +0.044 |
| `heuristic-0ply` against `pubeval` | 5,000 | 59 | +0.037 | +0.002 to +0.072 |
| `heuristic-1ply` against `pubeval` | 1,000 | 59 | +0.185 | +0.103 to +0.267 |
| `td-1ply` against `pubeval` | 5,000 | 59 | +0.519 | +0.484 to +0.555 |
| `td-2ply` against `pubeval` | 300 | 59, 590 | +0.597 | +0.435 to +0.758 |

The ladder's order of strength is Random, then `heuristic` level with PubEval, `heuristic-0ply`, `heuristic-1ply`, `td-0ply`, `td-1ply`, and `td-2ply` level with `td-1ply` or above it.
**Deviations from the acceptance criteria:** none in substance. The ticket says to record the strength runs as "measurements rather than gates"; the 2-ply one is inconclusive, as the criteria allow, and says what a conclusive one would cost (about 2,800 pairs for +0.05).
