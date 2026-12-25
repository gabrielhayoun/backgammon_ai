# Implementation Plan: CubeStrategy: Janowski for money games, match-equity take points for matches

**File:** `.knowledge/artifacts/tickets/BG-58/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-58/spec.md`
**Task ID:** BG-58
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-58 commit after review)

---

## Progress Summary

**Status:** Done. All 9 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-58 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions and Risks

- Branch `ft/BG-58-cube-strategy` from `origin/ft/BG-56-td-ladder-bots` (in review), in its own worktree. No new package or dependency. No commit, push, merge or rebase. `.github/` is untouched: the only config change is one import contract in `pyproject.toml`.
- Risks: R001 (network gammons) is met by the bounds; R002 (table licence) by keeping the table in one file; R003 (long matches) by the documented shift.
- Long arena runs go in the background, at most four processes at a time, with `VECLIB_MAXIMUM_THREADS=1`.

## 1. Implementation Strategy

- **Test first (Y415):** each module's tests are written, and seen to fail, before it.
- **Hand-worked numbers first:** the closed forms of the money model (take points of 25%, 20%, 21.4% and a third; double points of 69.2%, 71.8%, 78.6%) and the match cases are worked on paper (spec, "The model") and become the tests.
- **Measure last:** with the code final, the arena runs start together.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, Q001, Q002 | P002, P003 | U001, U002 |
| S002, Q003 | P003 | U002 |
| S003, Q004, Q005 | P004, P005 | U003, U004 |
| S004 | P003, P005, P006 | U002, U004, U005 |
| S005, Q007, Q008 | P007, P008 | M001 |
| S006, Q006, Q009 | P006 | U005, U006 |
| S007, Q010 | P009 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan.
- [x] **P002-CHANCES-SITUATION-PORT**: tests U001, then `cube/chances.py`, `situation.py`, `strategy.py`.
- [x] **P003-JANOWSKI**: tests U002, then `cube/janowski.py`.
- [x] **P004-TABLE**: tests U003, then `cube/equity_table.py` and `kazaross_xg2.py`.
- [x] **P005-MATCH**: tests U004, then `cube/match.py` and `standard.py`, `cube/__init__.py`.
- [x] **P006-PLAYER-AND-TD-BOTS**: tests U005 and U006, then `search/cube_play.py`, `SearchPolicy(cube=)`, `td_policy(cube_strategy=)`, the baseline entries in the registry, the import contract.
- [x] **P007-MEASURE**: the arena runs (Q008), in the background.
- [x] **P008-DOCS**: the cube page, the bot ladder, the arena, search and network pages, the index, the README, the spec's results.
- [x] **P009-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/` (`cube/` new; `search/cube_play.py` new; `search/policy.py`, `search/__init__.py`, `td/bots.py`, `arena/registry.py` changed).
- **W002** `backend/ai/tests/` (`test_td_bots.py`, `test_arena_registry.py`, `test_llm_arena.py`, `test_search_policy.py`, `test_td_package.py` changed; six new test modules).
- **W003** `pyproject.toml` (one import contract), `.knowledge/03-ai/`, `backend/ai/README.md`, this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green; `backgammon_ai` at 100% line and branch coverage; mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-CUBE-STRATEGY**: the spec and the plan, the `cube` package with its tests, the delegation and the baseline bots, the docs (one BG-58 commit, after review).

## 7. Validation Results

The exact commands, seeds, intervals and durations are in `.knowledge/03-ai/14-cube-strategy.md`, "Measured against the baseline".
