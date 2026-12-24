# Implementation Plan: Fast search: batched evaluation, transposition table and time budget

**File:** `.knowledge/artifacts/tickets/BG-48/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-48/spec.md`
**Task ID:** BG-48
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (squashed into a single BG-48 commit after review)

---

## Progress Summary

**Status:** Done. All 10 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, to be squashed into a single BG-48 commit after review.
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10

---

## 0. Preconditions and Risks

- Branch `ft/BG-48-fast-search` from `main` at `a2196ea` ("feat(frontend): merge the app shell, WsClient and GameSession (BG-26) (#48)"), in its own worktree; `uv sync` and `npm ci --prefix frontend` have run.
- Nothing is added to `uv.lock` (spec Q006). Frontend, Docker and server tickets run in parallel worktrees: shared files get small edits only (spec Q009).
- No commit, push, merge or rebase. Measurement scripts, prototypes and their outputs live in the session's scratch folder.
- Risks: R001 (a value changes) is checked by every test and benchmark run; R002 (memory) by the table's bound; R003 (load) by printing the load average with every measurement.

## 1. Implementation Strategy

- **Measure, then optimise (PY601):** time BG-47's search on a seeded workload (60 games of the 0-ply bot, seed 2026: 2,442 decisions at 1 ply, every 50th at 2 plies), profile it, prototype in the scratch folder, and only then write the code.
- **Test first (Y415):** each step writes its tests, sees them fail, then writes the code until the tests, mypy and ruff pass.
- **The reference stays the oracle:** `Expectiminimax` is not changed; every value of the fast search is compared with it.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, F001, Q001 | P004 | U004, U003 |
| S002, F003, Q002 | P003, P004 | U001, U003 |
| S003, N001, Q004 | P004 | U003, the benchmark's check |
| S004, F002, F005, Q005 | P005, P006 | U005, U006, I001 |
| F004, Q003 | P002 | U002 |
| S005, F007, Q008 | P007 | I002 |
| S006, Q007 | P008 | I003 |
| S007, F008 | P009, P010 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-MEASURE-BEFORE**: time BG-47's search on the workload (1 ply: median 27.0 ms, 99th percentile 135.8 ms, slowest 204.8 ms; 2 plies: median 5.75 s, slowest 20.9 s, at a load average of 3 to 12); profile 1-ply decisions (evaluation 79%, of which the pip count's generator 28%; move generation 10%); count duplicate positions (11% within a chance node at 1 ply).
- [x] **P002-OWN-TERMS**: tests U002, then `own_terms_from_counts`, `_rearmost_shooter`, `_pips` through `math.sumprod`, and `position_score` on them (spec Q003).
- [x] **P003-TABLE**: tests U001, then `search/table.py` (spec Q002, capacity chosen from the prototype's measurements).
- [x] **P004-FAST-SEARCH**: tests U003 and U004, then `search/fast.py`: chance-node batches, the table, the reference's order (spec Q001, Q004).
- [x] **P005-DEEPEN**: tests U005 on `TickingClock`, then `deepen`, `Deepening`, `check_depth`, `check_budget` (spec Q005).
- [x] **P006-POLICY**: tests U006 and I001, then `SearchPolicy`'s `budget` and `clock`, and the search package's exports (BG-47's exports test lists the two new modules).
- [x] **P007-BENCHMARK**: test I002, then `backend/ai/benchmarks/search_benchmark.py` and `make bench-search` (spec Q008).
- [x] **P008-MEASURE-AFTER-AND-ARENA**: the benchmark on the P001 workload (spec N002); the 2-ply verdict and the arena run (spec Q007).
- [x] **P009-DOCS**: the search page (the fast search, the benchmark and its results, the 2-ply verdict, the tests, M4's notes) and the bot ladder.
- [x] **P010-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/search/table.py` (new), **W002** `search/fast.py` (new), **W003** `search/policy.py`, **W004** `search/__init__.py`.
- **W005** `backend/ai/src/backgammon_ai/policies/heuristic.py` (`own_terms_from_counts`, `_rearmost_shooter`, `_pips`), **W006** `evaluators/heuristic.py` (`position_score`).
- **W007** `backend/ai/tests/ai_test_search.py`, `test_fast_search.py`, `test_fast_search_properties.py` (new); `test_search_policy.py` (the module list).
- **W008** `backend/ai/benchmarks/search_benchmark.py` (new), `Makefile` (`bench-search`).
- **W009** `.knowledge/03-ai/08-search.md`, `03-bot-ladder.md`; this plan and the spec.
- Per spec Q007: `backend/ai/src/backgammon_ai/arena/registry.py` and its tests.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green, the AI package at 100% coverage; `uv run lint-imports`, mypy and ruff clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>` (CI runs `make test-properties`).

## 6. Commit Points (X###)

- [ ] **X001-FAST-SEARCH**: the spec and the plan, the cheaper score, the table, the fast search, the budget, the bot, the benchmark, the docs (squashed into a single BG-48 commit after review).

## 7. Validation Results

See the hand-off: the test counts, the coverage, the benchmark and the arena run.
