# Implementation Plan: Move-graph input and game room UI

**File:** `.knowledge/artifacts/tickets/BG-27/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-27/spec.md`
**Task ID:** BG-27
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-27-move-input-game-room` for the owner's
review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the
review
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-27-move-input-game-room` from `main` at `a2196ea` ("feat(frontend): merge
  the app shell, WsClient and GameSession (BG-26) (#48)"); `npm ci --prefix frontend`,
  `uv sync`.
- BG-28 follows on the same branch; its files are listed in its own plan.
- Other agents work on the backend and Docker (BG-29): this ticket stays in `frontend/`
  and its own ticket folder.

**Open questions:** all decided in the spec (Q001 to Q010); Q002, Q003, Q004 and Q007
deserve the owner's confirmation.

**Risks:** R001 (click after drag, P006), R002 (jsdom pointers, P006), R003 (forced
moves announced, P003, P008), R004 (hot-seat orientation, P009).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the graph fixtures; `MoveGraph`; notation,
  position and targets; the reducer with its properties; the graph check at the
  boundary and the session log; board input; the room's parts; the room as a whole;
  documents and validation.
- Constraints: ADR-003, ADR-007, ADR-008, `.claude/rules/frontend.md`.
- No commits: the commit points below are squashed into one BG-27 commit after review.

## 2. Requirements Traceability

- F001, F002, F003: P002; F004, F005, F007 (reducer side): P004; F011: P003, P008
- F018, C008: P005; F006, F008 (board side), N003: P006
- F012 to F016: P007; F005 to F010, F014, F017 (room side): P008, P009; F019: P010
- N001 to N005, E001 to E012: the tests named per step; P010 (gates, build)

## 3. Implementation Steps (P###)

### Work Package: Domain

- [x] **P001-GRAPH-FIXTURES**: `src/fixtures/play-graph-fixtures.ts` (raw loader) and
  `src/test/play-graphs.ts` (parsed graphs, positions, rolls).
- [x] **P002-MOVE-GRAPH**: `src/domain/move/move-graph.ts` (A001 to A007, L001, L002);
  U001 first, red.
- [x] **P003-NOTATION-POSITION-TARGETS**: `move-notation.ts`, `move-position.ts`,
  `move-targets.ts`; U004 to U006; `src/shared/match/notation.ts` re-exports.
- [x] **P004-REDUCER**: `move-input.ts` (A008, A009, L003); U003, then the U002
  properties.

### Work Package: Shared

- [x] **P005-BOUNDARY-AND-LOG**: `toPlayGraph` checks the graph (F018); `GameSession`
  keeps `log` (C008); U010.
- [x] **P006-BOARD-INPUT**: `BoardInput` in `Board`, `BoardOverlay`, `BoardDrawing`,
  labels and hint; the pointer-capture shim in `src/test/setup.ts`; U009.

### Work Package: Features

- [x] **P007-ROOM-PARTS**: `ScoreBoard`, `PlayerCard`, `MovesTab`, `ShortcutList`,
  `room-view.ts`, `shortcuts.ts`, `move-input-text.ts`; U007, U008.
- [x] **P008-GAME-TABLE**: `useMoveInput`, `useShortcuts`, `GameTable`, `ActionBar`,
  `MoveChoice`, `NotationForm`; remove `LegalPlayList` and `DecisionPanel`; I001 to
  I005.
- [x] **P009-ROOM-AND-HOT-SEAT**: `GameRoom` layout, hot-seat orientation; I006, I007;
  the room's existing tests updated.

### Work Package: Documents and validation

- [x] **P010-DOCS-AND-GATES**: `frontend/README.md`; lint, types, coverage, build; the
  shared validation runs at the end of BG-28 (see its plan).

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan
- [x] **W003**: `frontend/src/fixtures/play-graph-fixtures.ts`, `frontend/src/test/play-graphs.ts`
- [x] **W004**: `frontend/src/domain/move/` (new)
- [x] **W005**: `frontend/src/shared/match/notation.ts`, `match-mapping.ts` (+ tests)
- [x] **W006**: `frontend/src/shared/game-session/game-session.ts` (+ test)
- [x] **W007**: `frontend/src/shared/board/` (input), `frontend/src/test/setup.ts`
- [x] **W008**: `frontend/src/features/game/` (room parts; two files removed)
- [x] **W009**: `frontend/src/test/protocol-frames.ts` (fixture frames)
- [x] **W010**: `frontend/README.md`

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN**: after P004: `npm --prefix frontend run test -- src/domain`;
  typecheck; lint.
- [x] **K002-ROOM**: after P009: `make lint-frontend typecheck-frontend test-frontend`.

## 7. Commit Points (X###)

Squashed into one commit per ticket after review; nothing is committed before.

- [ ] **X001-BG-27**: W001 to W010; `feat(frontend): add move-graph input and the game
  room (BG-27)`

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `main` (and deleting the new
  ones) undoes it. No contract, server or data change.

---

## Implementation Log (Populate During /implement)

- P001 to P010 done in order. Red first and seen failing: P002 (`MoveGraph` missing),
  P005 (the broken graph accepted). The other steps wrote their tests before the code
  and ran them once both existed.
- BG-28 followed on the same branch; this ticket's changes were saved as a patch before
  it, so the two tickets commit apart.

## Key Decisions and Deviations From Plan

- **Board input** lives in `board-input.ts` (no import cycle between `Board` and its
  overlay); the drag in `use-board-drag.ts`, the pure pointer helpers in
  `board-pointer.ts`. A small `CheckerSwatch` was added for the player cards.
- **Notation** moved to `src/domain/move` (formatting and resolving); `src/shared/match`
  re-exports `formatMove` and `formatMoves`.
- **The move input lives in `GameRoom`**, not in the table, so the pip counts follow the
  moves made before the confirm.
- **Shortcuts** use `useEffectEvent` (React 19.2+) for the document listener.
- **Manual run found**: the moves panel scrolls without taking focus (axe
  `scrollable-region-focusable`); the panel now has `tabindex="0"`, as the WAI-ARIA tabs
  pattern asks, with a scoped lint exception.
- **Commits**: none; X001 stays unchecked.

## Validation Results

- See BG-28's plan: the validation ran once, at the end of both tickets, on the branch
  that holds them.
- Room and domain tests at the end of BG-27: 83 files, 1,860 tests green; `src/domain/move`
  99.2% lines, 96.7% branches; `src/features/game` 97.2% lines, 96.4% functions.
- BG-27 alone (its patch applied to `main`'s tree, before BG-28): `tsc -b`, ESLint and
  Vitest (83 files, 1,863 tests) green, so its commit stands on its own.
