# Implementation Plan: Arena matches to n points with the cube, and round-robins

**File:** `.knowledge/artifacts/tickets/BG-57/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-57/spec.md`
**Task ID:** BG-57
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted (a single BG-57 commit after review)

---

## Progress Summary

**Status:** Done, validated by K001 and K002 (see section 7).
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions and Risks

- Branch `ft/BG-57-arena-matches` from `main` at `65a45ac` ("feat(server): merge the Bot API, a bot WebSocket and a REST long-poll (BG-50) (#61)"), in its own worktree; `uv sync --frozen` has run.
- Nothing is added to `uv.lock` (spec N004). Another agent works on `backgammon_ai.td` and `search/`: neither is touched; shared files get small edits only (`arena/registry.py`, `arena/__init__.py`, the arena page, the bot ladder, the AI README and the chapter index).
- No commit, push, merge or rebase. Measurement scripts and outputs live in the session's scratch folder.
- Risks: R001 (BG-31's reports change) is checked by golden files made first; R002 (worker start-up) by running one worker in-process; R003 (order leaks) by a test of one worker against two.

## 1. Implementation Strategy

- **Golden first (Y415):** before any change, run BG-31's invocations and keep their reports as golden files.
- **Test first:** each step writes its tests, sees them fail, then writes the code until the tests, mypy and ruff pass.
- **One loop:** the money game and the match share `play_session`; the rest of the arena (seats, registry, statistics) is reused as it is.

## 2. Requirements Traceability

| Spec item | Steps | Tests |
|---|---|---|
| S006, Q011 | P001 | I001 |
| S001, S002, F001, F002, Q003, Q009 | P002 | U001, U002 |
| S003, F003, Q004 | P003 | U002, U003 |
| S003, F004, Q005, Q008, S005 | P004 | U004 |
| S004, F005, Q006, Q007 | P005 | U005 |
| F006, Q002, Q003, Q010 | P006 | I002 |
| S007, Q012 | P007 | I003 |
| S008, F007 | P008, P009 | K001, K002 |

## 3. Implementation Steps (P###)

- [x] **P001-GOLDEN**: run BG-31's invocations before the change and keep their reports (`backend/ai/tests/golden/`).
- [x] **P002-SESSION**: tests U001, then `play_session`, the session cache, `Series.settings`, `play_game(settings=)` in `games.py`.
- [x] **P003-MATCHES**: tests U002 and U003, then `matches.py`.
- [x] **P004-MATCH-REPORT**: tests U004, then `match_report.py`.
- [x] **P005-ROUND-ROBIN**: tests U005, then `roundrobin.py`.
- [x] **P006-COMMANDS**: tests I001 and I002, then `options.py`, `cli.py`, `roundrobin_cli.py`, the reserved name in `registry.py`, and the package's exports.
- [x] **P007-MEASURE**: throughput of matches with the cube and of the workers; the manual runs (spec Q012, I003).
- [x] **P008-DOCS**: the arena page, the bot ladder, the AI README, the chapter index.
- [x] **P009-VALIDATE**: K001 and K002.

## 4. File Change Summary (W###)

- **W001** `backend/ai/src/backgammon_ai/arena/games.py` (the session, `Series.settings`), **W002** `arena/matches.py` (new), **W003** `arena/match_report.py` (new), **W004** `arena/roundrobin.py` (new), **W005** `arena/options.py` (new), **W006** `arena/roundrobin_cli.py` (new), **W007** `arena/cli.py`, **W008** `arena/report.py` (the rules line), **W009** `arena/registry.py` (the reserved name), **W010** `arena/__init__.py`, `arena/errors.py` (if needed).
- **W011** tests: `ai_test_arena.py` (helpers), `test_arena_matches.py`, `test_arena_match_report.py`, `test_arena_roundrobin.py`, `test_arena_matches_properties.py`, `test_arena_session.py`, `test_arena_cli_matches.py`, `test_arena_roundrobin_cli.py` (new); `test_arena_games.py`, `test_arena_cli.py`, `test_arena_package.py`, `test_arena_registry.py`, `test_arena_report.py`; `tests/golden/*.txt` (new).
- **W013** `pyproject.toml`: the arena's import contract split in two (spec R004).
- **W012** `.knowledge/03-ai/04-arena.md`, `03-bot-ladder.md`, `index.md`; `backend/ai/README.md`; this plan and the spec.

## 5. Testing Checkpoints (K###)

- [x] **K001-UNIT**: `uv run pytest backend/ai` green, the AI package at 100% line and branch coverage; `uv run lint-imports`, mypy and ruff clean.
- [x] **K002-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>` (CI runs `make test-properties`).

## 6. Commit Points (X###)

- [ ] **X001-ARENA-MATCHES**: the spec and the plan, the session, matches, the reports, the round-robin, the commands, the docs (a single BG-57 commit after review).

## 7. Validation Results

See the hand-off: the test counts, the coverage, the measurements and the manual runs.
