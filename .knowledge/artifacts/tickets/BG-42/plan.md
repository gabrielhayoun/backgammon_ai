# Implementation Plan: Preset picker and preferences in the browser

**File:** `.knowledge/artifacts/tickets/BG-42/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-42/spec.md`
**Task ID:** BG-42
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-42-preset-picker` (BG-43 follows on the
same branch)

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the owner
**Last Updated:** 2026-12-24
**Completed Steps:** 7 / 7

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-42-preset-picker` from `main` at `0c80b8c` ("feat(frontend): merge
  move-graph input, the game room, animation and sound (BG-27, BG-28) (#54)");
  `npm --prefix frontend ci`, `uv sync`.
- Other agents work in parallel (ports 3000, 8000, 3030, 8030 and Docker are theirs): this
  ticket stays in `frontend/`, the knowledge base and its own ticket folder; the manual
  run uses ports 3020 and 8020.

**Open questions:** all decided in the spec (Q001 to Q008); Q001, Q003 and Q004 deserve
the owner's confirmation.

**Risks:** R001 (a saved theme must survive choosing a preset, P002, P004), R003 (the
word "Settings", P005, P006).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the pure theme choice and the frozen V1 test;
  the service; the shared controls; the picker and the page; the app wiring; documents.
- Constraints: ADR-008, ADR-010, `.claude/rules/frontend.md`. No commits: the owner
  commits.

## 2. Requirements Traceability

- F005, F004: P001; F010, S004: P001; F001 to F003, E001 to E009: P002
- F009: P003; F007, F008, E010: P004; F006, F007 (route and link): P005
- F012: P007; F011, N001 to N005: the tests named per step; P006 (the room and the gates)

## 3. Implementation Steps (P###)

### Work Package: Domain

- [x] **P001-THEME-CHOICE-AND-FREEZE**: `theme-choice.ts` (A001 to A004), U001; the frozen
  V1 test (U003, Q007).

### Work Package: Shared

- [x] **P002-PREFERENCES**: `preferences.ts` replaces `feel-preferences.ts` (C002, L001),
  `use-preferences.ts`; the old tests move over and grow (U002); `app-context.ts` and
  the test helpers follow the rename.
- [x] **P003-FEEL-CONTROLS**: `FeelControls.tsx` (C004), used by the room's
  `FeelSettings`; the room's tests stay green (I004).

### Work Package: Features

- [x] **P004-PICKER-AND-PAGE**: `PresetPicker`, `SettingsPage`, the preset descriptions
  (C005, C006); I001, I002.

### Work Package: App

- [x] **P005-APP-WIRING**: `App` resolves the theme (C007), the `/settings` route, the
  header link; I003.

### Work Package: Documents and validation

- [x] **P006-GATES**: lint, types, coverage; the manual run.
- [x] **P007-DOCS**: `frontend/README.md` (themes, preferences, settings, storage).

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan
- [x] **W003**: `frontend/src/domain/theme/theme-choice.ts`, `theme-v1-frozen.test.ts`
  (+ tests, `index.ts`)
- [x] **W004**: `frontend/src/shared/preferences/` (service, hook, controls, tests)
- [x] **W005**: `frontend/src/features/settings/` (new), `features/game/FeelSettings.tsx`
- [x] **W006**: `frontend/src/app/` (`App.tsx`, `app-context.ts`, `router.ts`,
  `RootLayout.tsx`, `SettingsRoute.tsx`, tests), `frontend/src/test/game-feel.ts`
- [x] **W007**: `frontend/README.md`

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN-AND-SERVICE**: after P002: `npm --prefix frontend run test -- src/domain
  src/shared/preferences`; typecheck; lint.
- [x] **K002-APP**: after P005: `make lint-frontend typecheck-frontend test-frontend`.

## 7. Commit Points (X###)

- [ ] **X001-BG-42**: W001 to W007; `feat(frontend): add the preferences service and the
  preset picker (BG-42)`. The owner commits; BG-43 commits apart.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `main` (and deleting the new
  ones) undoes it. No contract, server, data or CI change.

---

## Implementation Log (Populate During /implement)

- P001 to P007 done in order, tests first: the theme choice and the frozen V1 test, then
  the service (its old tests moved with `git mv` and grew), `FeelControls`, the picker and
  the page, then the app wiring. The saved-theme and storage cases of U002 were written
  before the reader.
- BG-43 followed on the same branch; the link to the editor on the settings page and the
  `/settings/theme` route belong to it (the router is typed, so a link to a route that
  does not exist does not compile).

## Key Decisions and Deviations From Plan

- **Q001**: native radios, no React Aria Components (a deviation from the ticket's wording,
  not from its intent).
- **Q003**: the saved custom theme is kept beside the choice, so a preset click never
  deletes it.
- **The picker's card** is a `div` whose label stretches over it (`after:absolute
  after:inset-0`), because a `ThemeProvider` renders a `div`, which a `label` may not
  hold; the radio sits above the overlay (`z-10`) so that Playwright, and a pointer, hit
  the input itself. The radio is named by its option's name (`aria-labelledby`) and
  described by the line under it.
- **The envelope fields are `z.unknown().optional()`**: Zod 4 refuses an object whose
  `unknown` key is missing, and a stored value that lacks a field must fall back for that
  field only.
- **Shared test helper**: `src/test/memory-storage.ts` (`MemoryStorage`, failing reads and
  writes) replaces the copies in the room's and the service's tests.

## Validation Results

- See BG-43's plan: the validation ran once, at the end of both tickets, on the branch
  that holds them.
