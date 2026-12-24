# Spec: Fast search: batched evaluation, transposition table and time budget

**File:** `.knowledge/artifacts/tickets/BG-48/spec.md`
**Task ID:** BG-48
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Make BG-47's search fast enough to play at 2 plies, and ready to carry the M4 network (blueprint Risk 2), without changing a value:
  - **`FastExpectiminimax`**, with the reference search's API and values: one evaluator call per chance node (Q001), a bounded transposition table (Q002), and iterative deepening within a time budget read from an injected clock (Q005);
  - **a cheaper heuristic score**: the side on roll's own terms alone, and a pip count in C, bit for bit BG-47's score at half its cost (Q003);
  - **`SearchPolicy`** searches with it, at a fixed depth (the arena) or within a `budget` (a server seat);
  - **differential checks** against the reference `Expectiminimax` (Q004), **a search benchmark** behind `make bench-search` (Q008), and the 2-ply verdict (Q007).
- **Problem.** BG-47 measured a 1-ply decision at a median of 27 ms on this workload, and 2 plies at a median of 5.8 s and up to 21 s: unusable within the agent's 5 s deadline (ADR-012). Profiling showed BG-32's evaluation, run in full for both sides, taking four fifths of the time.
- **Goals.** The same values and choices as the reference; 2 plies as fast as pure Python allows; an answer within any deadline; numbers measured before and after on one seeded workload.

## Success Criteria

- **S001-BATCHES**: the search asks the evaluator once per chance node, for every unfinished position all 21 rolls' plays lead to, and once at the root; the benchmark reports calls and positions per decision (AC 1, Q001).
- **S002-TABLE**: a transposition table keyed by the position (its side on roll first) and the plies left, bounded at 131,072 entries and evicted by generations, reuses values within a decision and never changes one (AC 2, Q002).
- **S003-DIFFERENTIAL**: on drawn and seeded positions the fast search gives the reference's values within 1e-12 and the same play (AC 3, Q004).
- **S004-BUDGET**: `deepen` searches 0, 1, ... plies and answers with the deepest completed search when the budget runs out; the clock is injected; a `PolicyAgent` with a budgeted bot meets its deadline without the fallback (AC 4, Q005).
- **S005-BENCHMARK**: `make bench-search` times seeded positions at 1 and 2 plies, with decisions per second and the table's hit rate; never in `make check` (AC 5, Q008).
- **S006-ARENA**: a 2-ply against 1-ply arena run is recorded, as a measurement (AC 6, Q007).
- **S007-QUALITY**: `make check` and `make docs` pass; the AI package stays at 100% line and branch coverage; the search page, the bot ladder and `make help` are updated (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-FAST-SEARCH**: `FastExpectiminimax(evaluator, *, top_k=8, variant=STANDARD, clock=time.perf_counter)` with `play_values(position, plays, *, plies, table=None)` and `position_value(position, *, plies, table=None)`: the reference's signatures, plus an optional table.
- **F002-DEEPEN**: `deepen(position, plays, *, plies, budget) -> Deepening(plies, values)`: the deepest search completed within `budget` seconds.
- **F003-TABLE**: `TranspositionTable(capacity=DEFAULT_TABLE_SIZE)` with `get(key)`, `put(key, value)`, `len()`, `lookups`, `hits`, `hit_rate`; `table_key(position, plies) -> bytes`.
- **F004-OWN-TERMS**: `backgammon_ai.policies.heuristic.own_terms_from_counts(mine, theirs) -> float`; `position_score` uses it.
- **F005-POLICY-BUDGET**: `SearchPolicy(evaluator, plies, top_k, *, budget=None, clock=time.perf_counter)` searches with `FastExpectiminimax`: `play_values` at `plies` without a budget, `deepen` with one.
- **F006-CHECKS**: `check_depth(plies)` (0 to 255) and `check_budget(budget)` (positive, finite seconds) raise `InvalidConfigurationError`; so does a variant with more than 255 checkers a side.
- **F007-BENCHMARK**: `backend/ai/benchmarks/search_benchmark.py` and `make bench-search` (Q008).
- **F008-DOCS**: the search page gets the fast search, its benchmark and the 2-ply verdict; the bot ladder follows.

**Non-Functional Requirements**

- **N001-SAME-VALUES**: values within 1e-12 of the reference's and the same choice, to the last bit with the evaluators here (Q004).
- **N002-SPEED**: measured before and after on one seeded workload, the two searches taking turns on each decision so that both met the same load (a load average of 8 to 17; both gave the same values on every decision). On a quieter machine every time is about half as long; the ratios hold:

| Search | Decisions | Median | 90th percentile | 99th percentile | Slowest | Total |
|---|---|---|---|---|---|---|
| 1 ply, top 8, before (BG-47) | 2,442 | 58.7 ms | 180 ms | 312 ms | 523 ms | 195 s |
| 1 ply, top 8, after | 2,442 | 36.3 ms | 110 ms | 203 ms | 316 ms | 120 s |
| 2 plies, top 8, before | 49 | 11.3 s | 31.9 s | 48.9 s | 48.9 s | 686 s |
| 2 plies, top 8, after | 49 | 6.8 s | 20.7 s | 27.7 s | 27.7 s | 371 s |
| 2 plies, top 4, before | 49 | 3.2 s | 8.5 s | 13.3 s | 13.3 s | 191 s |
| 2 plies, top 4, after | 49 | 1.7 s | 4.6 s | 9.1 s | 9.1 s | 100 s |

  Separate runs on a quieter machine: BG-47's search alone (load 3 to 12) at 1 ply, median 27.0 ms, 99th percentile 136 ms, slowest 205 ms; at 2 plies with the top-8 filter, median 5.75 s, slowest 20.9 s. The benchmark (load 11): the fast search at 1 ply, median 16.0 ms, 99th percentile 84 ms, slowest 122 ms, 47 decisions a second; at 2 plies, median 3.8 s (top 8) and 1.6 s (top 4).

- **N003-STATELESS**: the search and the bot keep no state between calls; the table lives for one call; the bot pickles with its clock (ADR-012).
- **N004-NO-NEW-DEPENDENCIES**: the standard library and the engine only (Q006).
- **N005-QUALITY**: mypy `--strict`, ruff, import-linter; reST docstrings (PY400, PY401); 100% coverage of the AI package.
- **N006-QUICK-TESTS**: properties on small positions; at most a few seconds a test (Z305).

**Dependencies**

- **D001-BG-47**: `Expectiminimax` (the reference), `Position`, `Evaluator`, `child`, `points_won`, `ROLLS`, `check_settings`, `SearchPolicy`, `HeuristicEvaluator`, `position_score`.
- **D002-BG-32**: `features_from_counts` and the private helpers of `policies/heuristic.py`, where the own terms live.
- **D003-ADR-012**: `PolicyAgent`, `PolicyPool`, the deadline and the fallback.
- **D004-DOWNSTREAM**: the M4 network implements `Evaluator` and is searched by `FastExpectiminimax`; a server seat (M5) sets a budget.

**Edge Cases**

- **E001-OUT-OF-TIME-AT-ONCE**: a budget spent before the first chance node answers with 0 plies, which always completes.
- **E002-FINISHED-CHILDREN**: finished games score exactly at every depth and never reach the evaluator or the table.
- **E003-DUPLICATES**: the same position twice in a chance node is evaluated once; a position met again later is found in the table.
- **E004-TINY-TABLE**: a table of 2 entries still gives the reference's values.
- **E005-LIMITS**: depths above 255, variants with more than 255 checkers, and budgets that are not positive finite numbers are refused.

**Out of Scope**

- Pruning (Star1/Star2) or narrower inner filters: they change values the reference defines.
- numpy and a vectorised evaluator (Q006); a native move generator (PRD section 6.2: not proven necessary).
- Adding the benchmark to the nightly `e2e.yml`: it awaits the owner's approval (Q008).

## Technical Approach

- **Measure first (PY601).** A profile of 1-ply decisions put 79% of the time in BG-32's evaluation (28% in its pip count's generator expression), 10% in the move generator. A count of the positions a 1-ply decision values found 11% duplicates within a chance node and none across chance nodes; at 2 plies a table saved a fifth of the evaluations.
- **The reference stays.** `Expectiminimax` is unchanged and is the oracle of every check, as the reference move generator is for the fast one (BG-8, BG-9).
- **Test first (Y415):** the own terms and the score bit for bit; the table; the fast search against the reference; deepening on a ticking clock; the bot's budget in the pool; the benchmark's smoke run.

### Related ADRs

- `ADR-002`: the search stays on the evaluator contract (import-linter).
- `ADR-012`: policies are stateless and picklable; the deadline and the fallback. A budgeted bot depends on the machine's speed, so the arena keeps fixed depths.

### Code Quality Considerations

- Y103 (the clock and the table are injected), Y104 (the search knows evaluators by their contract), Y414 (differential properties), Y415, Z300 and Z303 (in-memory evaluators and clocks, a real pool), Z305.
- PY600 and PY601 (profiled before optimising; only the measured hot spots changed), PY604 (dict lookups and C sums in the hot paths), PY611 (the table's memory bounded), PY606 (slots), PY108 (`Final`).

## Detailed Component Design

- **C001-TABLE** (`search/table.py`): `DEFAULT_TABLE_SIZE = 1 << 17`, `table_key`, `TranspositionTable` (two generations of `capacity // 2` entries; a hit in the old one is copied into the current one).
- **C002-FAST-SEARCH** (`search/fast.py`): `FastExpectiminimax`, `Deepening`, `Clock`, `MAX_PLIES`, `check_depth`, `check_budget`, and a private `_Run` holding one call's table and deadline.
  - **L001-CHANCE-NODE**: on a table miss, read the clock if there is a deadline (out of time: abandon the search); build the board; for the 21 rolls in order, the children of every legal play; their 0-ply values in one batch (L002); then, per roll, the best value: the best 0-ply value at 1 ply, else the best of the top-k plays, in id order, searched one ply less; `Σ ways × best / 36`, stored in the table.
  - **L002-BATCH**: finished children score their points; each other child's key `(child, 0)` is looked up, duplicates in the batch wait for the first; the misses go to the evaluator in one call and into the table; each value is negated for the side that played.
  - **L003-DEEPEN**: read the clock; the 0-ply search without a deadline; then depths 1 to `plies` with one, sharing the table; return the last completed.
- **C003-OWN-TERMS** (`policies/heuristic.py`): `own_terms_from_counts`, `_rearmost_shooter`; `_pips` through `math.sumprod`. `evaluators/heuristic.py`: `position_score` = the mover's total − the side on roll's own terms.
- **C004-POLICY** (`search/policy.py`): `budget` and `clock` slots; `choose_play` builds a `FastExpectiminimax` per decision.
- **C005-BENCHMARK** (`backend/ai/benchmarks/search_benchmark.py`; `Makefile`: `bench-search`).

## Testing Strategy

- **U001-TABLE**: the bound, the eviction order, a hit in the old generation surviving a turnover, the counters, the capacity check, keys that tell plies and sides apart.
- **U002-OWN-TERMS-AND-SCORE**: properties on drawn boards: the own terms equal the full evaluation's, and `position_score` equals BG-47's formula, exactly.
- **U003-DIFFERENTIAL**: properties: small positions at 0 to 2 plies, filters 1 to 8, tables of 2, 64 and 131,072 entries, the heuristic and the pip evaluators: the same values (1e-12) and the same choice as the reference, for plays and positions; any position at 1 ply. A seeded game's decisions: equal values at 1 ply, and at 2 plies with a top-2 filter.
- **U004-BATCHES**: a 1-ply decision makes 1 + 8 calls; no position is evaluated twice in a decision; finished games never reach the evaluator; a table given to the search is filled and then answers every lookup.
- **U005-DEEPEN**: on a clock that ticks a second a reading: a generous budget reaches the depth asked; a budget of 8 s completes 1 ply and stops 2 plies at its first chance node; a budget of 0.5 s answers with 0 plies; 0 plies reads the clock once.
- **U006-POLICY**: the defaults; the budget's checks; the choice with a budget; pickling.
- **I001-DEADLINE**: in a real pool, a 2-ply bot with a 0.25 s budget answers a 40-play position within a 2 s deadline, with no fallback.
- **I002-BENCHMARK**: a one-game, 1-ply run of the benchmark exits 0 and prints its table.
- **I003-ARENA** (manual, recorded): `heuristic-2ply` against `heuristic-1ply`, duplicate dice.

## Risk Assessment

- **R001-A-VALUE-CHANGES**: a reordering or a cache changes a value. Mitigation: values are compared with the reference's on every test and in every benchmark run; the table holds exact values only.
- **R002-MEMORY**: a 2-ply decision meets hundreds of thousands of positions. Mitigation: 53-byte keys, a bounded table (about 21 MB at most).
- **R003-TIMING-UNDER-LOAD**: other agents load the machine. Mitigation: the load average is printed with every benchmark; the deadline test leaves an 8× margin.

## Open Questions

Every question is decided; the decisions are recorded for M4 and the server seats.

### Q001-BATCHES
**Decision:** one evaluator call per chance node, for the unfinished children of all 21 rolls, plus one at the root: a 1-ply decision makes 1 + 8 calls instead of BG-47's 1 + 8 × 21. Not a whole level: a chance node already gives batches of a few hundred positions, and a level would hold tens of thousands in memory and delay the budget's checks.
**Impact:** the M4 network gets batches of hundreds; for the heuristic evaluator, which values each position in Python, the batch size changes nothing measurable.

### Q002-TRANSPOSITION-TABLE
**Decision:** keyed by `table_key(position, plies)`, the side on roll's 26 counts, the opponent's 26, then the plies, as 53 bytes (a tuple key costs about 4 times the memory); `DEFAULT_TABLE_SIZE` = 131,072 entries, about 21 MB at most; eviction by two generations of `capacity // 2` entries, an old entry found being copied forward. One table per decision, shared by the depths of a `deepen`.
**Rationale:** measured on the 49 two-ply decisions with a top-4 filter: no table 116,456 positions evaluated a decision; 16,384 entries 104,753; 131,072 entries 93,418 (hit rate 12.9%); 1,048,576 entries 91,197 (15.2%). At 1 ply the table finds nothing a chance node's own deduplication has not.

### Q003-CHEAPER-EVALUATION
**Decision:** `position_score` subtracts the side on roll's own terms, computed alone by `own_terms_from_counts`, instead of its whole evaluation; `_pips` uses `math.sumprod`. Nothing else in BG-32's evaluation changes.
**Rationale:** on 77,550 positions met by 1-ply searches, a score took 10.9 µs before and 5.65 µs after, with no value changed. Rewriting the rest of BG-32's terms saved a further 8%, not worth a second copy of the evaluation.

### Q004-DIFFERENTIAL-CHECKS
**Decision:** the fast search's values must be within 1e-12 (relative or absolute) of the reference's, with the same choice; with evaluators that value a position the same in any batch, as all here do, they are equal to the last bit. The fast search keeps the reference's order wherever it matters: rolls summed from 1-1 to 6-6, the maximum taken in play-id order.
**Impact:** an evaluator whose values move with the batch (a vectorised network) stays within the tolerance; two plays within it of each other may then swap.

### Q005-TIME-BUDGET
**Decision:** iterative deepening (`deepen`): the clock is read at the start and at each chance node searched; 0 plies always completes; a deeper search that runs out is abandoned, and the answer is the deepest completed. `SearchPolicy(..., budget=None)` keeps fixed depths, as the arena needs; a server seat sets `budget` below its deadline. The clock is `time.perf_counter` unless injected.
**Rationale:** the ticket asks for the deepest completed search; mixing depths would compare values the filter's rule says not to compare. The answer comes at most one chance node late: milliseconds at 2 plies.

### Q006-NUMPY
**Decision:** not added. The heuristic evaluation is branchy per-position Python that numpy cannot vectorise without a second implementation of BG-32's evaluation, and PubEval, which a matrix product would serve, is not searched by any bot (BG-47, Q003). The benchmark reports calls and positions per decision, which is what a vectorised evaluator's time depends on; M4's network brings numpy with the first evaluator that needs it.

### Q007-THE-2-PLY-BOT
**Decision:** a 2-ply bot fits the 5 s deadline with a budget, not at a fixed depth. `heuristic-2ply` is registered in the arena as `SearchPolicy(HeuristicEvaluator(), plies=2, top_k=4)`, at a fixed depth so that a seed gives the same games; a server seat plays the same bot with `budget=4.0`, which answers every decision in time, at 2 plies when they complete and at 1 ply otherwise.
**Rationale:** under load (N002), with the top-8 filter the median 2-ply decision takes longer than the deadline; with the top-4 filter nine decisions in ten take less than 4.6 s, the slowest 9 s. A budget of 4 s leaves a second for the pool and the last chance node. The top-4 filter applies at every node, as `top_k` does in BG-47's design.
**Result:** `uv run backgammon-arena heuristic-2ply heuristic-1ply --games 40 --seed 248 --duplicate`: 22 wins to 18, +0.225 points per game for 2 plies, 95% interval −0.148 to +0.598 over 20 pairs, inconclusive; 1,575 s at a load average of 9 to 12. With pairs varying by about 0.85 points, about 130 pairs would clear zero nine times in ten if the measured advantage is the true one, about 670 if it is 0.1.

### Q008-BENCHMARK-AND-MAKE-TARGET
**Decision:** `make bench-search` runs `backend/ai/benchmarks/search_benchmark.py` (options through `ARGS`): decisions with a choice from 10 seeded games of the 0-ply bot (seed 2026); the reference and the fast search at 1 ply, checked against each other before anything is printed; the fast search at 2 plies, top 8 and top 4, on every 20th decision. About two minutes. It is not part of `make bench`, which the nightly `e2e.yml` runs: adding the search benchmark to the nightly run changes CI and awaits the owner's approval.

### Q009-SHARED-FILES
**Decision:** small edits, listed in the hand-off: `policies/heuristic.py` (Q003), `evaluators/heuristic.py`, `search/__init__.py`, `search/policy.py`, `Makefile`, BG-47's `test_search_policy.py` (the list of the search's modules), the search page and the bot ladder; `arena/registry.py` per Q007.
