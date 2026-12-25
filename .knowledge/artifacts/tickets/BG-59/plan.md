# Implementation Plan: FIBS ratings for bots from round-robins

**File:** `.knowledge/artifacts/tickets/BG-59/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-59/spec.md`
**Task ID:** BG-59
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (one BG-59 commit after review)

---

## Progress Summary

**Status:** Done. All 10 steps and the 2 checkpoints passed. The commit point (X001) stays unchecked, for a single BG-59 commit after review.
**Last Updated:** 2026-12-25
**Completed Steps:** 10 / 10

---

## 0. Preconditions and Risks

- Branch `ft/BG-59-bot-ratings` from `origin/main` (BG-58 merged), in its own worktree. No new package or dependency. No commit, push, merge or rebase. `.github/` is untouched and so is `pyproject.toml`.
- Risks: R001 (order) is measured, R002 (a bot that never wins) is documented, R003 (platform digits) is met by the rounding.
- Long arena runs go in the background, at most four processes at a time, with `VECLIB_MAXIMUM_THREADS=1`.

## 1. Implementation Strategy

- **Test first (Y415):** each module's tests are written, and seen to fail or to pin hand-worked numbers, before it.
- **Hand-worked numbers first:** the formula's values (spec, "The formula") become the tests.
- **Measure last:** with the code final, the round-robins and the command run in the background, one after the other.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S001, Q002, Q003, Q004 | P002 | U001 |
| S002, Q005 | P002, P004 | U001, U003 |
| S003, Q011 | P003, P006 | U002, U005 |
| S004 | P003 | U002 |
| S005, Q006 | P004 | U003, U005 |
| S006, Q009, Q010 | P008 | M001 |
| S007, Q012 | P009, P010 | K001, K002 |
| Q007, Q008 | P005, P006 | U004, U005 |

## 3. Implementation Steps (P###)

- [x] **P001-SPEC-PLAN**: the spec and this plan.
- [x] **P002-FORMULA**: tests U001, then `ratings/fibs.py` and `ratings/errors.py`.
- [x] **P003-REPORT**: tests U002, then `ratings/report.py` and `ratings/__init__.py`.
- [x] **P004-MATCH-LOG**: tests U003, then `arena/match_log.py`.
- [x] **P005-PUBEVAL**: tests U004, then `arena/pubeval.py` and `roundrobin.ordered_results`.
- [x] **P006-COMMAND**: tests U005 and the golden report, then `arena/ratings_cli.py`, the dispatch in `arena/cli.py`, the reserved name in `arena/registry.py`, the exports in `arena/__init__.py`.
- [x] **P007-ADR**: ADR-011 and its entry in `architecture.md`.
- [x] **P008-MEASURE**: the round-robins of seeds 1 and 2, the ratings command, the stability measurement (Q003, Q009), the committed `models/ratings.json`.
- [x] **P009-DOCS**: the ratings page, the index, the bot ladder, the arena page, the package README, the spec's results.
- [x] **P010-VALIDATE**: K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/` (`ratings/` new; `arena/match_log.py`, `arena/pubeval.py`, `arena/ratings_cli.py` new; `arena/cli.py`, `arena/registry.py`, `arena/roundrobin.py`, `arena/__init__.py` changed; `models/ratings.json` new).
- **W002** `backend/ai/tests/` (five new test modules, `ai_test_ratings.py` and the golden report; `test_arena_registry.py` and `test_arena_package.py` changed).
- **W003** `.knowledge/artifacts/architecture/` (ADR-011, `architecture.md`), `.knowledge/03-ai/` (`15-ratings.md`, `index.md`, `03-bot-ladder.md`, `04-arena.md`), `backend/ai/README.md`, this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green; `backgammon_ai` at 100% line and branch coverage; mypy, ruff and import-linter clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`. Not run: `make test-properties` (CI's).

## 6. Commit Points (X###)

- [ ] **X001-RATINGS**: the spec and the plan, the `ratings` package, the match-log reader, the PubEval measure, the command and the first report, ADR-011 and the docs (one BG-59 commit, after review).

## 7. Validation Results

The exact commands, seeds, sizes, durations and the stability measurement are in `.knowledge/03-ai/15-ratings.md`, "The first report": a round-robin of 1,500 matches (seed 1, 1,065 s with four workers; a second seed, 995 s, for stability only) and the measure against PubEval (1,000 games a bot, 1,033 s with two workers). The ratings, from the best: `td-1ply` 2067.81, `td-0ply` 1917.29, `heuristic-1ply` 1612.14, `heuristic` 1459.25, `pubeval` 1381.90 and `random` 559.14. The committed report is `backend/ai/src/backgammon_ai/models/ratings.json`.
