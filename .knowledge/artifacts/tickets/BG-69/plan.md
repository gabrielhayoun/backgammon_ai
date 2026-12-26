# Implementation Plan: Commentary panel in the game room, the arena's watch view and the replay

**File:** `.knowledge/artifacts/tickets/BG-69/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-69/spec.md`
**Task ID:** BG-69
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-69-commentary-panel` for the owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-69-commentary-panel` from `origin/main` (BG-66's wire, BG-71's watch view and the
  generated client's `commentary` arrays are in).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's request): no
  `make e2e-docker`, `make e2e-update` or `make e2e-stack`; the stack specs run natively through the
  runner on 8169 (API) and 3169 (Vite); 8000 and 3000 stay free. No real Claude call: Claude's case
  is tested with fake frames.

**Open questions:** all decided in the spec (Q001 to Q013); Q001, Q003, Q006 and Q012 are worth the
owner's confirmation.

**Risks:** R001 (P004), R002 (P004), R003 (P004).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the catalogue field on the server and the contract; the
  domain types, the mappers and the merge; the sessions; the preference; the shared UI; the rooms and
  the replay; the routes; the stack spec; the documents.
- Constraints: ADR-003, ADR-006, ADR-008, `.claude/rules/frontend.md`, the generated client untouched
  by hand, no new package.

## 2. Requirements Traceability

- F010: P001; F001, F002, F003: P002; F002: P003; F006: P004; F004, F005, F007: P005; F008, F009:
  P006; F008 (routes): P007; F011: P009.
- N001 to N005, E001 to E006: the tests named per step; P008 (the browser runs).

## 3. Implementation Steps (P###)

### Work Package: Server and contract

- [x] **P001-CATALOGUE-FIELD**: `BotCommentary`, `CatalogueBot.commentary` (protocol, application,
  entries, view, `main.py`), the golden fixture, `make gen-types`, the REST page (S001).

### Work Package: Shared

- [x] **P002-DOMAIN**: `CommentaryLine`, the mappers of the `event`, `snapshot` and replay frame
  lines and of the catalogue field, `mergeCommentary`, `speakersOf`, `noticesOf`, `linesAt` (U001).
- [x] **P003-SESSIONS**: `commentary` in `GameSession` and `WatchSession`, merged on snapshots and
  events (U001).
- [x] **P004-PREFERENCE-AND-UI**: `announceCommentary` and its checkbox; `pendingLines`, `waitBefore`,
  `useThrottledAnnouncement`, `CommentaryAnnouncer`, `CommentaryLineItem`, `CommentaryPanel`,
  `BotNotices`, `MatchTabs` replacing `MovesTab` (U001, I001).

### Work Package: Features and app

- [x] **P005-ROOMS**: the tabs and notices in `GameRoom` and `WatchRoom` (I001).
- [x] **P006-REPLAY**: `ReplayCommentary`, its live region, the marks of `ReplayMoveList` (I001).
- [x] **P007-ROUTES**: the routes read the catalogue and hand it down.

### Work Package: Validation and documents

- [x] **P008-STACK-SPEC**: `e2e/stack/commentary.spec.ts`, and the four existing specs, run natively
  with the runner.
- [x] **P009-DOCS-AND-GATES**: `frontend/README.md`, the daily-workflow page; `make check`,
  `make docs`, `pre-commit`; coverage; the screenshots.

## 6. Testing Checkpoints (K###)

- **K001**: after P001, `uv run pytest` of the protocol and the server's catalogue tests, and
  `make check-types`.
- **K002**: after P004, the shared units (`npx vitest run src/shared`).
- **K003**: after P007, `make lint-frontend typecheck-frontend test-frontend`.
- **K004**: after P008, the stack specs.
- **K005**: last, `nice -n 10 make check`, `make docs`, `pre-commit run --files ...`.
