# Implementation Plan: TD-Gammon on the ladder: 0-, 1- and 2-ply bots

**File:** `.knowledge/artifacts/tickets/BG-56/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-56/spec.md`
**Task ID:** BG-56
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-56 commit after review)

---

## Progress Summary

**Status:** Done. All 9 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-56 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions and Risks

- Branch `ft/BG-56-td-ladder-bots` from `origin/ft/BG-55-gating-champion` (the committed champion, in review), in its own worktree. The ticket names `ft/BG-56-td-bots-ladder`; the coordinator chose the branch name used here.
- No new package or dependency. No commit, push, merge or rebase. `.github/` is untouched. Scratch files and the arena runs' outputs live in the session's scratch folder.
- Risks: R001 (noisy benchmark) is met by comparing rows of one run and by leaving a margin in the server defaults; R002 (Linux BLAS threads) is not measurable here and goes to BG-63; R003 (a shared machine) means the strength runs' durations are not a measure.

## 1. Implementation Strategy

- **Test first (Y415):** `test_td_bots.py` and the registry's tests were written, and seen to fail, before `td/bots.py` and the entries; the benchmark's test before its rows.
- **Measure, then decide:** the pickling cost (Q003) and the decision times (Q005) were measured before the design was settled; neither called for more than a per-process cache and a registered name.
- **The long runs last, in parallel:** with the code final, the strength runs started together, one arena process each, with seeds of their own.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, Q001, Q002, Q004 | P002, P003 | U001, U004 |
| S002, Q008 | P002 | U002 |
| S003, S004, Q005, Q007 | P004, P007 | U005, M001 |
| S005, S006, Q006 | P006, P007 | M001 |
| S007, S008 | P002 | U001, U003 |
| S009, Q010 | P008, P009 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan (the results are filled in when the runs end).
- [x] **P002-TD-BOTS**: tests U001 to U003, then `backgammon_ai.td.bots` (`champion_evaluator`, `td_policy`, `DEADLINE_BUDGET`) and its exports (Q002, Q004, Q005, Q008).
- [x] **P003-REGISTRY**: tests U004, then the three entries and `_build_td` in `arena/registry.py`; the registry-order tests (`test_arena_registry.py`, `test_llm_arena.py`) and the package test's module list changed (Q001, Q002).
- [x] **P004-BENCHMARK**: test U005, then `Contender`, the champion's rows, the 0-ply rows, `td-single` and the batching gain in `search_benchmark.py` (Q007).
- [x] **P005-MEASURE-COST**: the pickling cost through a real pool and the champion's load time (Q003), the benchmark twice and the five fixed positions (Q005).
- [x] **P006-STRENGTH-RUNS**: the reproduction of the gate's report (S006), then the other runs of Q006 in parallel, in the background, from the final code.
- [x] **P007-RESULTS**: the results into the bot ladder page and the spec, with every command line, interval and duration.
- [x] **P008-DOCS**: the bot ladder, search, network, champion and arena pages, the AI chapter's index, the package README.
- [x] **P009-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/` (`td/bots.py` new; `td/__init__.py`, `arena/registry.py` changed).
- **W002** `backend/ai/tests/` (`test_td_bots.py` new; `test_arena_registry.py`, `test_llm_arena.py`, `test_td_package.py`, `test_fast_search.py` changed).
- **W003** `backend/ai/benchmarks/search_benchmark.py`.
- **W004** `.knowledge/03-ai/` (`03-bot-ladder.md`, `04-arena.md`, `08-search.md`, `09-td-network.md`, `12-td-champion.md`, `index.md`), `backend/ai/README.md`, this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green; `backgammon_ai` at 100% line and branch coverage; mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-TD-LADDER-BOTS**: the spec and the plan, `td/bots.py` and the registry entries with their tests, the benchmark, the docs (one BG-56 commit, after review).

## 7. Validation Results

The exact commands, seeds, intervals and durations are in `.knowledge/03-ai/03-bot-ladder.md`, "TD-Gammon on the ladder".
