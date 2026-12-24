# Implementation Plan: Theme editor with preview, contrast warnings and colour-blind simulation

**File:** `.knowledge/artifacts/tickets/BG-43/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-43/spec.md`
**Task ID:** BG-43
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-42-preset-picker` (after BG-42)

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the owner
**Last Updated:** 2026-12-24
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- BG-42 is implemented on the same branch (the service, `ThemeChoice`, the settings page).
- Docker is shared with other agents: only the image this ticket builds
  (`backgammon-ai-e2e:<playwright version>`) is used; no other container or image is
  stopped or removed.

**Open questions:** all decided in the spec (Q001 to Q010); Q001 to Q005 deserve the
owner's confirmation.

**Risks:** R001 (the colour picker in jsdom, P007), R002 (link length, P003), R003
(simulation, P002), R004 (draft lost on reload).

## 1. Implementation Strategy

- Test first (Y415): the pure domain (simulation, reducer, codecs), then the platform
  helpers, then the editor from its leaves (fields, preview, contrast, exchange) to the
  page, then the route, the browser specs and the documents.
- Constraints: ADR-008, ADR-010, `.claude/rules/frontend.md`. No commits.

## 2. Requirements Traceability

- F001, E013: P002; F002, E001 to E007: P003; F003, F004, E008 to E010: P004
- F005 to F013: P006, P007; F014: P009; F015: P010; N001 to N007: the tests named per
  step; P008 (the route)

## 3. Implementation Steps (P###)

### Work Package: Domain

- [x] **P001-SRGB-AND-PATHS**: `srgb.ts` (the contrast suite stays green),
  `theme-paths.ts` (`formatThemePath` moves out of `theme-schema.ts`, which re-uses it).
- [x] **P002-COLOUR-VISION**: `color-vision.ts` (C003); U002 first, red.
- [x] **P003-DRAFT-REDUCER**: `theme-draft.ts` (C004); U003.
- [x] **P004-EXCHANGE**: `theme-exchange.ts` (C005); U004, with the link's property test
  and the largest-theme bound.

### Work Package: Shared

- [x] **P005-PLATFORM**: `src/shared/platform` (`downloadTextFile`, `copyText`); U005.

### Work Package: Features

- [x] **P006-FIELDS-PREVIEW-CONTRAST**: `token-labels.ts`, `preview-board.ts`,
  `ColorField`, `TokenGroups`, `BackgroundFields`, `PreviewPanel`, `ContrastPanel`;
  I001 to I003, I008.
- [x] **P007-EXCHANGE-AND-PAGE**: `ExchangePanel`, `ThemeEditorPage` (draft, save, start
  from, reset); I004, I005, I007, I009.

### Work Package: App and browser

- [x] **P008-ROUTE**: `/settings/theme`, `ThemeEditorRoute` (the fragment), the link on
  the settings page; I006.
- [x] **P009-BROWSER-SPECS**: `e2e/theme-editor.spec.ts`, `e2e/visual-theme-editor.spec.ts`,
  the visual matrix and its baselines check; `make e2e` for the new specs, then
  `make e2e-update` in the image.

### Work Package: Documents and validation

- [x] **P010-DOCS-AND-GATES**: `frontend/README.md` (editor, link format, simulation,
  browser tests), the root README, the knowledge pages; `make check`, `make docs`,
  pre-commit; the manual run with screenshots.

## 4. File Change Summary (W###)

- [x] **W001**, **W002**: this spec and plan
- [x] **W003**: `frontend/src/domain/theme/` (`srgb.ts`, `theme-paths.ts`,
  `color-vision.ts`, `theme-draft.ts`, `theme-exchange.ts`, tests, `index.ts`;
  `contrast.ts`, `theme-schema.ts`)
- [x] **W004**: `frontend/src/shared/platform/` (new)
- [x] **W005**: `frontend/src/features/settings/` (the editor), `frontend/src/app/`
  (`router.ts`, `ThemeEditorRoute.tsx`)
- [x] **W006**: `frontend/e2e/` (two specs, `support/visual-matrix.ts`, baselines)
- [x] **W007**: `frontend/README.md`, `README.md`

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN**: after P004: `npm --prefix frontend run test -- src/domain`;
  typecheck; lint.
- [x] **K002-EDITOR**: after P008: `make lint-frontend typecheck-frontend test-frontend`.
- [x] **K003-BROWSER**: after P009: `make e2e` (the new specs), then the image run.

## 7. Commit Points (X###)

- [ ] **X001-BG-43**: W001 to W007; `feat(frontend): add the theme editor (BG-43)`. The
  owner commits, after BG-42's.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from the commit after BG-42 (and
  deleting the new ones) undoes it. The baselines are new files. No contract, server,
  data or CI change.

---

## Implementation Log (Populate During /implement)

- P001 to P010 done in order. The domain came first, each module with its tests (the
  colour-vision values were computed apart from the code, with a short script that
  applies the published matrices); the editor's integration test (56 tests with the
  settings page's) was written before its parts, and the route and the app tests
  followed. The plan's order of P006 and P007 held; `ThemeEditorPage` was written last.
- The manual run (headless Chromium against the dev server on 3020 and the API on 8020)
  found one real problem: the picker's stretched label intercepted presses on its own
  radio (fixed with `z-10` on the input, BG-42 plan). It also showed the editor's
  warning on a theme whose text equals its surface, the simulation, the saved theme
  after a reload and a game against Random in the custom theme, with no console error.

## Key Decisions and Deviations From Plan

- **The draft keeps the typed text of valid edits too** (`fields`, not `problems`), so a
  name typed as `My ` keeps its trailing space while the theme holds it trimmed.
- **`setJsonField`** (`theme-paths.ts`) is the one immutable setter; `setThemeField`,
  the draft and the simulation all use it. `isBackgroundKind` guards a select's value.
- **The preview figure is named by its caption** with `aria-labelledby`: the role engines
  do not take a figure's name from `figcaption`.
- **Playwright reads `<input type="color">` as a textbox**, so a role query for `Text`
  also finds `Text, colour picker`: the browser specs use exact names (`support/
  theme-editor.ts`).
- **Firefox does not start on this Mac** (`Could not find profile folder`, a host
  problem that predates this work). The local run covered Chromium, WebKit and the
  iPhone profile; the whole suite, Firefox included, ran in the Linux image.
- **Baselines**: two new PNGs (`chromium/theme-editor/preview-edited.png` and
  `preview-deuteranopia.png`); no existing baseline changed, so the playground, the
  board and the presets are as they were. The image was built as
  `backgammon-ai-e2e:bg42` (the Makefile's `E2E_IMAGE` variable), so the tag another
  agent uses stayed as it was.
- **Link bound**: 4,096 characters of payload holds the largest theme with room to spare
  (a name of 40 control characters, a five-colour gradient); the test checks it.

## Validation Results

Run once, at the end of both tickets, on `ft/BG-42-preset-picker` (uncommitted):

- `make check`: exit 0. Backend 5,009 tests, 100% coverage; frontend 99 files, 2,243 tests;
  ESLint, Prettier, `tsc -b`, the context packs and the contract drift check green.
- Coverage of the touched areas: `src/domain/theme` 100% lines, 97.6% branches (gate
  95%); `src/shared/preferences` 100% lines, 98.8% statements; `src/features/settings`
  99.0% lines, 98.7% functions (gate 80%).
- `make docs`: builds, warnings as errors.
- `uv run pre-commit run --files <the changed files>`: every hook passes.
- Browser suite: `npx playwright test theme-editor.spec.ts` on this Mac passed on
  Chromium, WebKit and the iPhone profile (Firefox does not start here); `make
  e2e-update` and then the whole suite in the Linux image (`backgammon-ai-e2e:bg42`, a
  tag of this run's own) passed on all four profiles: 279 passed, 6 skipped (the editor's
  visual specs on the three profiles that do not take them), no flaky test.
- Manual run (headless Chromium, dev server 3020, API 8020): chose Midnight; edited a
  theme, saw the contrast warning and the deuteranopia preview; saved; reloaded and found
  the theme; started a game against Random in it. No console error.
