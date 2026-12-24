# Implementation Plan: Match history page and replay viewer

**File:** `.knowledge/artifacts/tickets/BG-45/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-45/spec.md`
**Task ID:** BG-45
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-45-history-replay-viewer` for the owner's
review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the
review
**Last Updated:** 2026-12-24
**Completed Steps:** 11 / 11

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-45-history-replay-viewer` from `origin/main` at `0c80b8c` ("feat(frontend):
  merge move-graph input, the game room, animation and sound (BG-27, BG-28) (#54)"), which
  holds BG-44's API and its generated client; `uv sync`, `npm ci --prefix frontend`.
- No commit, push or pull request; no change under `.github/`; other agents use Docker and
  ports 3000, 8000, 3020 and 8020 (the manual run uses 3030 and 8030).

**Open questions:** all decided in the spec (Q001 to Q014); Q001, Q003, Q005 and Q010 are
worth the owner's confirmation.

**Risks:** R001 (focus, P007, P008), R002 (keys, P007), R003 (long replays, P003),
R004 (shared files), R005 (moved game code, P004).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the recorded match; the navigation domain; the
  wire types and the loaders; the shared words and panels (a move, with the room's tests
  as the safety net); the history page; the viewer; the routes; the documents.
- Constraints: ADR-003, ADR-007, ADR-008, ADR-010, `.claude/rules/frontend.md` and
  `contracts.md`.
- No commits: the commit points below are squashed after review.

## 2. Requirements Traceability

- F001 to F004: P006; F005, F017: P003; F006, F007, F009 to F015: P007; F008: P002;
  F016: P008; F018: P004; F019: P009.
- N001 to N007, E001 to E012: the tests named per step; P010 (gates, manual run).

## 3. Implementation Steps (P###)

### Work Package: Data and domain

- [x] **P001-RECORDED-MATCH**: the three golden fixtures in the protocol's generator and
  their contract tests (Python and Vitest, red first: the schemas are named before the
  file has them); `src/test/replay-fixtures.ts`; the MSW handlers in `mock-api.ts`.
- [x] **P002-NAVIGATION**: `src/domain/replay` (A001 to A005, L001); U001, then the U002
  properties.

### Work Package: Shared

- [x] **P003-WIRE-AND-LOADERS**: domain types, `history-mapping.ts`, `shared/api/history.ts`
  (F005, F017, M001 to M006); U003, U004.
- [x] **P004-MATCH-UI**: move the words, `ScoreBoard`, `PlayerCards` and the styles to
  `src/shared/match-ui`; `OPENING_VIEW` to `src/shared/board`; `features/game` and
  `features/play` import them; the moved tests (F018, R005).

### Work Package: Features

- [x] **P005-HISTORY-WORDS**: `history-text.ts`, `replay-view.ts`, `replay-keys.ts`
  (U005), pure and tested first.
- [x] **P006-HISTORY-PAGE**: `src/features/history` (F001 to F004, I001).
- [x] **P007-REPLAY-PAGE**: `src/features/replay`: `ReplayPage`, `ReplayViewer`,
  `ReplayControls`, `ReplayMoveList`, `use-replay-keys.ts` (F006, F007, F009 to F015;
  I002, I004, I005).

### Work Package: App

- [x] **P008-ROUTES**: `HistoryRoute`, `ReplayRoute`, the search schema, the header's and
  the room's links (F014, F016; U006, I003, I006).

### Work Package: Documents and validation

- [x] **P009-DOCS**: `frontend/README.md`, the REST page, the repository tour,
  `contracts/README.md`, the indexes.
- [x] **P010-GATES-AND-MANUAL-RUN**: `make check`, `make docs`, `pre-commit`; coverage of
  the touched areas; the browser run with screenshots; axe in Chromium.
- [x] **P011-CLOSE**: this plan's log, the ticket line in the blueprint left as it is.

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan.
- [x] **W003**: `backend/protocol/tests/protocol_fixtures.py`,
  `backend/protocol/tests/test_protocol_fixtures.py`,
  `contracts/fixtures/protocol-messages.json` (generated), `contracts/README.md`.
- [x] **W004**: `frontend/src/domain/replay/` (new).
- [x] **W005**: `frontend/src/shared/match/` (types, mapping), `frontend/src/shared/api/`
  (`history.ts`, index).
- [x] **W006**: `frontend/src/shared/match-ui/` (new), `frontend/src/shared/board/`
  (`opening-view.ts`), `frontend/src/features/game/` and `features/play/` (imports; the
  moved files removed with `git rm`).
- [x] **W007**: `frontend/src/features/history/`, `frontend/src/features/replay/` (new).
- [x] **W008**: `frontend/src/app/` (routes, links).
- [x] **W009**: `frontend/src/test/` (replay fixtures, handlers),
  `frontend/src/shared/api/protocol-fixtures.test.ts`.
- [x] **W010**: `frontend/package.json`, `frontend/package-lock.json` (`axe-core`),
  `frontend/README.md`, `.knowledge/` pages and indexes.

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN**: after P002: `npm --prefix frontend run test -- src/domain/replay`.
- [x] **K002-SHARED**: after P004: `make lint-frontend typecheck-frontend test-frontend`.
- [x] **K003-PAGES**: after P008: the same, with coverage by area.
- [x] **K004-END**: `make check`, `make docs`, `pre-commit` on the changed files.

## 7. Commit Points (X###)

Squashed into one commit after review; nothing is committed before.

- [ ] **X001-BG-45**: W001 to W010; `feat(frontend): add the match history page and the
  replay viewer (BG-45)`.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `origin/main` (and removing the
  new ones) undoes it. The only generated file touched is the golden fixture file, which
  the protocol's generator rewrites. No wire, server or data change.

---

## Implementation Log (Populate During /implement)

- P001 to P011 done in order. Red first and seen failing: P001 (the protocol's
  fixture-coverage test and the Vitest "names a schema the contract defines" test, before
  the three fixtures existed), P002 (the navigation module missing), P003 (the mappers and
  loaders missing). The page tests were written with their components and run once both
  existed.
- Validation: `make check` exit 0 (backend 5,015 tests at 100% coverage, frontend 101
  files and 2,105 tests, the contract and the generated client up to date, 170 context
  files valid); `make docs` builds; `uv run pre-commit run --files` on the 71 changed files
  passes; `make lint-frontend typecheck-frontend` rerun after the last edits.
- Coverage of the touched areas (statements, branches, functions, lines): `domain/replay`
  100, 100, 100, 100; `shared/api` 99.2, 96.6, 100, 100; `shared/match` 98.2, 95, 100,
  98.1; `shared/match-ui` 96.1, 95.8, 100, 100; `features/history` 88.7, 76.1, 100, 98.5;
  `features/replay` 85.8, 69.6, 100, 99.3 (the gates count lines and functions of
  `features`, the React Compiler's cache branches aside).
- Manual run against `make api`-like servers on 3030 and 8030, headless Chromium: a
  1-point match against Random (three turns, then a resignation Random accepted), a
  hot-seat match left in progress, the history, the replay of the finished match stepped by
  keys and scrubbed, the link to a moment opened in a second tab, the in-progress replay
  with its room link, a second browser with an empty history, and that browser's refused
  replay of the first guest's match. axe (with contrast and target size) found nothing on
  the history, the replay at three moments, at 390 px wide and with reduced motion.

## Key Decisions and Deviations From Plan

- **The ticket's "React Aria slider" is a native range input** (Q001): the one deviation
  from the acceptance text; behaviour (labelled slider, arrow, Home, End, Page keys, value
  text) is the same.
- **The route test found a router subtlety** (Q002's impact): `validateSearch` results are
  merged over the raw search the root route parsed, so an invalid `?frame=twelve` came
  through as the string until the parser returned the key as `undefined`.
- **Moving the room's words and panels** (Q006) was needed because a feature cannot import
  another; `git mv` kept their history, and the room's own tests changed only in imports
  (the words' tests moved with them, plus one for `formatName`).
- **The recorded match** (Q010) is Alice's existing 23-event scenario, so no new scenario
  was scripted; its three fixtures are checked by pytest (the replay's last frame equals
  the snapshot's state, ids and frames number without a gap) and by Vitest (every fixture
  parses with its generated schema, the last frame draws the board of the snapshot).
- **No animation, no autoplay, no flip control** (Q005, out of scope): the viewer jumps.
- **A found-and-fixed layout detail**: the list of events had no boundary against its
  panel; it now has a border, and the viewer was checked at 390 px.
- Nothing is staged: the three moved files were staged by `git mv` and the index was reset
  after, so the working tree holds every change unstaged and uncommitted.
