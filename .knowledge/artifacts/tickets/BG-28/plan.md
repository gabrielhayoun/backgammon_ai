# Implementation Plan: Animation queue and sound

**File:** `.knowledge/artifacts/tickets/BG-28/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-28/spec.md`
**Task ID:** BG-28
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-27-move-input-game-room` (after BG-27) for
the owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the
review
**Last Updated:** 2026-12-24
**Completed Steps:** 8 / 8

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- BG-27 done on the same branch; its changes are snapshotted as a patch so the two
  tickets can be committed apart.
- No new packages (spec Q001).

**Open questions:** decided in the spec; Q001, Q003 and Q005 deserve the owner's
confirmation.

**Risks:** R001 (shim, P003), R002 (unlock, P005, P007), R003 (manual run, P008).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: preferences; flights; the queue over a real
  `GameSession` and the manual scheduler; the board's motion; the sound board over a
  fake context; the room; the composition; the documents, the validation of both
  tickets and the manual run.
- No commits: the commit point is squashed into one BG-28 commit after review.

## 2. Requirements Traceability

- F009 (storage), N004: P001; F004 (geometry): P002; F001 to F003, F005, F006, F008
  (queue): P003; F004: P004; F007: P005; F008 (own moves), F009, F010: P006; F007
  (unlock), F009 (composition): P007; F011: P008

## 3. Implementation Steps (P###)

- [x] **P001-PREFERENCES**: `src/shared/preferences/` (`FeelPreferences`,
  `usePrefersReducedMotion`); the reduced-motion query in the `matchMedia` test shim;
  U007.
- [x] **P002-FLIGHTS**: `src/domain/move/move-flights.ts`; U004.
- [x] **P003-QUEUE**: `src/shared/animation/`; U001 to U003.
- [x] **P004-BOARD-MOTION**: `motion` on `Board`, `use-board-motion.ts`; the `animate`
  shim in `src/test/setup.ts`; U005.
- [x] **P005-SOUND-BOARD**: `src/shared/audio/`; U006.
- [x] **P006-ROOM**: `FeelSettings`, `GameRoom` and `GameTable` on the queue; I001 to
  I003.
- [x] **P007-COMPOSITION**: `app-context.ts`, `game-room-loader.ts`, `GameRoomRoute.tsx`.
- [x] **P008-DOCS-AND-VALIDATION**: `frontend/README.md`; `make check`, the build, `make
  docs`, pre-commit, `make e2e`, the manual run with screenshots (both tickets).

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan
- [x] **W003**: `frontend/src/shared/preferences/`, `frontend/src/shared/audio/`,
  `frontend/src/shared/animation/` (new)
- [x] **W004**: `frontend/src/domain/move/move-flights.ts` (+ test), `index.ts`
- [x] **W005**: `frontend/src/shared/board/` (motion)
- [x] **W006**: `frontend/src/features/game/` (settings, the room on the queue)
- [x] **W007**: `frontend/src/app/` (platform, context, loader, route)
- [x] **W008**: `frontend/src/test/` (shims, helpers)
- [x] **W009**: `frontend/README.md`

## 6. Testing Checkpoints (K###)

- [x] **K001-SERVICES**: after P005: the new folders' tests, typecheck, lint.
- [x] **K002-FINAL**: after P008: `make check`, build, docs, e2e, manual run.

## 7. Commit Points (X###)

Squashed into one commit per ticket after review; nothing is committed before.

- [ ] **X001-BG-28**: W001 to W009; `feat(frontend): add the animation queue and sound
  (BG-28)`

## 9. Rollback Plan

- Uncommitted; BG-27's patch restores the state before this ticket.

---

## Implementation Log (Populate During /implement)

- P001 to P008 done in order. Each step's tests were written before its code; they were
  run once both existed, so no step's red phase was seen on its own.
- The manual run (P008) covered both tickets; its one finding (the moves panel's focus)
  belonged to BG-27 and was fixed there.

## Key Decisions and Deviations From Plan

- **One composition point**: `AppContext.animate(session, me)` builds a room's queue,
  and the loader hands the room a `GameFeel` (queue, preferences, sounds); `GameRoom`
  requires it.
- **Sounds with reduced motion**: each event still plays one cue, since sound is not
  motion.
- **The player's own moves** play a checker or hit sound from the table, computed from
  the reducer's next state before dispatching (spec Q003: they do not animate).
- **The board's motion** is a layout effect keyed by the step's id, with
  `useEffectEvent`, so a render never replays it.
- **Test doubles**: `src/test/fake-audio.ts` (an in-memory `AudioContext`),
  `src/test/game-feel.ts` (the room's feel as the loader builds it), an `animate` shim and
  a reduced-motion switch in the `matchMedia` shim.
- **Commits**: none; X001 stays unchecked.

## Validation Results

Run once, at the end of both tickets, on the branch that holds them.

- `make check`: green. Backend 4,754 tests, 100% coverage (engine 100% branch); import
  contracts 21 kept; frontend 88 files, 1,908 tests; context valid; the contract and the
  generated client up to date.
- Frontend coverage (lines / functions): `src/domain/move` 99.2 / 100,
  `src/shared/animation` 95.7 / 100, `src/shared/audio` 100 / 92.9,
  `src/shared/board` 99.4 / 100, `src/features/game` 98.4 / 100, `src/app` 98.0 / 97.0;
  every gate holds.
- `npm --prefix frontend run build`: green; chunks of 129 kB (app), 193 kB (libraries)
  and 218 kB (React). No new package.
- `make docs`: green (warnings are errors).
- Manual run (`make api`, `make dev`, headless Chromium through Playwright): against
  Random, 8 rolls and 8 plays by clicks and 7 real pointer drags, Random's rolls
  tumbling and its checkers hopping (a hit flying to the bar caught mid-flight); on an
  iPhone 13 viewport with reduced motion, three keyboard-only hot-seat turns, the board
  turning to each side; axe: one finding on the desktop room (fixed, see BG-27), none on
  the phone; no console error. Run again on the final code: 8 plays with 5 drags and 2
  route choices, axe clean. Screenshots in the session's scratchpad.
- `make e2e` (BG-17's suite, natively): 50 passed on Chromium, WebKit and the iPhone
  profile; 186 skipped (the screenshot comparisons, Linux image only); 13 failed, every
  one on Firefox, which cannot start on this Mac ("Could not find profile folder"), as
  in BG-26. The board renders as before without `input` or `motion`, and the playground
  passes neither, so the visual baselines were not regenerated.
- `uv run pre-commit run --files` on the 85 changed and new files: every hook passes.
