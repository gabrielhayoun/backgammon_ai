# Implementation Plan: Arena and leaderboard pages

**File:** `.knowledge/artifacts/tickets/BG-71/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-71/spec.md`
**Task ID:** BG-71
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-71-arena-leaderboard-pages` for the owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-71-arena-leaderboard-pages` from `origin/ft/BG-67-live-ai-arena` (the generated
  client has `startExhibition`, `listExhibitions`, `WatcherMessage`, `ExhibitionSummary`).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's request): no
  `make e2e-docker`, `make e2e-update` or `make e2e-stack`; the production stack on 8000 and the
  dev server on 3000 stay as they are; the manual run uses 8160 (API) and 3160 (Vite). No real
  Claude call: Claude's entries are tested with a mocked catalogue.

**Open questions:** all decided in the spec (Q001 to Q013); Q001, Q002, Q008 and Q012 are worth
the owner's confirmation.

**Risks:** R001 (P006), R002 (P004), R003 (P010).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the socket's link and the watcher's client; the frames and
  mappers; the session; the REST calls; the shared setup; the arena and leaderboard features; the
  app; the browser run; the documents.
- Constraints: ADR-003, ADR-008, `.claude/rules/frontend.md`, the generated client untouched.

## 2. Requirements Traceability

- F001: P002, P003; F002: P001; F003: P003; F004: P004; F005, F006, F007: P005, P006;
  F008: P007; F009: P008; F010: P010.
- N001 to N005, E001 to E006: the tests named per step; P009 (gates, browser runs).

## 3. Implementation Steps (P###)

### Work Package: Shared

- [x] **P001-MATCH-LINK**: cut `MatchLink` out of `WsClient` (its tests unchanged), add 4429 to the
  close policy, write `WatchClient` and its tests (U001).
- [x] **P002-WATCHER-FRAMES**: `WatcherMessage`, `toWatcherMessage` (sharing `toStreamMessage`),
  `parseWatcherFrame`, `Exhibition`, `arena-mapping.ts` (U001).
- [x] **P003-WATCH-SESSION**: `WatchSession`, `session-notice.ts`, `useWatchState`, the animation
  queue's narrower input, `PlayerCards` with `me: null`; the type-level and run-time proof (U001).
- [x] **P004-ARENA-API**: `shared/api/arena.ts` (list, query options, start), the test handlers and
  fixtures (`arena-fixtures.ts`, `watch-sessions.ts`) (U001).
- [x] **P005-SHARED-SETUP**: move the picker, scoring fields and words to `shared/match-setup`
  (`ScoringFields` with callbacks, `scoring.ts`), `MovesTab` to `shared/match-ui`; the play page's
  tests stay green (Q002).

### Work Package: Features

- [x] **P006-ARENA**: `exhibition-choice.ts`, `arena-text.ts`, `ExhibitionForm`, `ExhibitionList`,
  `ArenaPage`, `WatchConnection`, `WatchRoom` (I001).
- [x] **P007-APP**: `app-context` (`watch`, `animate` for a watcher), `watch-loader.ts`, the three
  routes, `WatchError`, the header's links (I001).
- [x] **P008-LEADERBOARD**: `leaderboard.ts`, `leaderboard-text.ts`, `IntervalBar`,
  `LeaderboardTable`, `LeaderboardPage` (U001, I001).

### Work Package: Documents and validation

- [x] **P009-STACK-SPEC**: `e2e/stack/arena.spec.ts`, run natively with the runner (8160, 3160).
- [x] **P010-DOCS-AND-GATES**: `frontend/README.md`, the daily-workflow page; `make check`,
  `make docs`, `pre-commit`; coverage; the screenshots.

## 6. Testing Checkpoints (K###)

- [x] **K001-SHARED**: after P005: `npm --prefix frontend run test -- src/shared`.
- [x] **K002-FEATURES**: after P008: `make lint-frontend typecheck-frontend test-frontend`.
- [x] **K003-END**: `make check`, `make docs`, `pre-commit` on the changed files, the stack spec.

## 7. Commit Points (X###)

- [ ] **X001-BG-71**: the spec and plan, the shared, feature and app changes, the stack spec and
  the documents; `feat(frontend): add the arena and leaderboard pages (BG-71)`. The owner commits.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `origin/ft/BG-67-live-ai-arena` and
  removing the new ones undoes it. No wire, server or generated-code change.

---

## Implementation Log (Populate During /implement)

- Order as planned; the refactors (P001, P005) went first and left every existing test green before
  anything new was added. `npm ci` and `uv sync` were needed first in the fresh worktree.
- The stack run found two real things the jsdom tests could not: axe's `label-content-name-mismatch`
  on "Watch live" (Q008), and a leaderboard cut off on a 390 px phone (Q013). Both fixed, and the
  phone check is in the spec.
- Validation, coverage and the stack run are in the final report.

## Key Decisions and Deviations From Plan

- **No visual baselines, no six-preset axe matrix** (Q012): Docker is off.
- **Native table** instead of React Aria Components (Q001).
- **The picker and `MovesTab` moved to `shared`** (Q002), and `WsClient`'s socket life to
  `MatchLink` (Q003).
- **No link to BG-83's report** (Q011).
- Nothing is staged or committed except the renames `git mv` staged.
