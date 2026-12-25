# Implementation Plan: The live AI arena: exhibition matches between bots, paced, with watch-only connections

**File:** `.knowledge/artifacts/tickets/BG-67/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-67/spec.md`
**Task ID:** BG-67
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-67-live-ai-arena` from `main` at ce565d3 (BG-68 merged): BG-63's
  catalogue and `seat_of`, BG-65's `MeteredSeat` and `LlmGuard`; `uv sync` and
  `npm ci --prefix frontend` done.
- No Docker (the owner's request): the PostgreSQL tests skip themselves. No commit, push or
  pull request; no change under `.github/`; ports 8000 and 3000 untouched; no real LLM call.

**Open questions (from spec Q###)**
- None blocking. Q001 (no scheduler, Claude allowed), Q005 (limits) and Q009 (no
  retention) are worth review.

**Risks (from spec R###)**
- **R001-SPEND**, **R002-CPU**, **R003-WATCHER-FLOOD**: documented in ADR-017.

## 1. Implementation Strategy

- Test first (Y415), inside out; each step keeps the package's tests green.
- Existing tests keep their meaning: a record without `exhibition_by` is a guest's match, a
  mapping of agents is still a seating, and the participants' socket is unchanged.

## 2. Requirements Traceability

- **F001**, **F008**: P001. **F005**, **F006** (use case): P002. **F002**, **F007**: P003.
  **F003**, **F004**: P004. **F006** (socket): P005. REST: P006. **F009**, wiring: P007.
  Contract: P008. Docs and **S008**: P009.

## 3. Implementation Steps (P###)

Validation: `make check` (the PostgreSQL tests skip without Docker), `make docs`,
`pre-commit` on the changed files. Every new module is at 100% line and branch coverage but
the PostgreSQL adapter's new statements, which need Docker (their contract tests run in memory
here and in PostgreSQL where Docker runs).

- [x] **P001**: the record and the stores: `MatchRecord.exhibition_by`, `exhibitions()` in
  memory and in PostgreSQL, the column, the rows, migration 0007; tests (the repository
  contract suite, `test_postgres_migrations.py`, `test_postgres_rows.py`, U001).
- [x] **P002**: access: `require_viewer`, `GetWatching`, `Participation.is_watcher`; the
  readers use it; tests (`test_arena_access.py`, U002).
- [x] **P003**: application: `StartExhibition`, `ListExhibitions`, the limits; tests
  (`test_start_exhibition.py`, U003).
- [x] **P004**: the pace and the routing: `SeatOptions.exhibition`, `MatchSessions` passes
  it, `PacedAgent`, `PacedSeating`, `ArenaSeating`; whole exhibitions (`test_arena_seating.py`,
  `test_exhibition_matches.py`, U004, I001).
- [x] **P005**: protocol and socket: `WelcomeMessage`, `WatcherMessage`; the `Connection`'s
  watcher role, the channels' admission and limits (`test_watch_socket.py`, I002).
- [x] **P006**: REST: `api/arena.py`, the views, the refusals (`test_api_arena.py`, I003).
- [x] **P007**: wiring: the settings, `main.py`, the shutdown; the cost tests with a fake
  client (`test_arena_wiring.py`, `test_settings.py`, I004).
- [x] **P008**: the contract: the protocol fixtures from their generator, `make gen-types`.
- [x] **P009**: docs: ADR-017, `architecture.md`, the protocol and REST pages, the Claude
  page, `AGENTS.md`; validate (`make check`, `make docs`, `pre-commit`).
