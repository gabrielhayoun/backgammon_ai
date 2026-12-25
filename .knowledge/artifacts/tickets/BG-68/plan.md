# Implementation Plan: Bot picker and new-match setup

**File:** `.knowledge/artifacts/tickets/BG-68/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-68/spec.md`
**Task ID:** BG-68
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-68-bot-picker` for the owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the review
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-68-bot-picker` from `origin/main` at `5acec6e` (BG-63 and BG-65 merged: the
  catalogue lists Claude's models with `difficulties` and `default_difficulty`, and
  `CreateMatchRequest.difficulty` is always sent).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's
  request): no `make e2e-docker`, `make e2e-update` or `make e2e-stack`; the production stack
  on port 8000 and the dev server on 3000 stay as they are; the manual run uses 8140 (API)
  and 3140 (Vite). No real Claude call: Claude's entries are tested with a mocked catalogue.

**Open questions:** all decided in the spec (Q001 to Q012); Q001, Q007, Q009 and Q011 are
worth the owner's confirmation.

**Risks:** R001 (P005), R002 (P009), R003 (P005).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the wire mapping and the query; the preferences; the
  form's reducer and words; the components; the page and the app; the documents and the
  browser runs.
- Constraints: ADR-003, ADR-008, `.claude/rules/frontend.md`, the generated client untouched.

## 2. Requirements Traceability

- F001: P001; F002: P002; F003, F006: P003; F004, F005: P004, P005; F007: P006; F008: P008.
- N001 to N006, E001 to E009: the tests named per step; P009 (gates, browser runs).

## 3. Implementation Steps (P###)

### Work Package: Shared

- [x] **P001-CATALOGUE-WIRE**: `shared/match/bot-types.ts`, `bot-mapping.ts` (`toBotCatalogue`),
  `shared/api/bots.ts` (`loadBotCatalogue`, `botCatalogueOptions`); `src/test/bot-catalogue.ts`
  and `catalogueHandler` (U001), red first.
- [x] **P002-PREFERENCES**: `shared/preferences/new-game.ts`, `newGame` in `PreferencesState`,
  `setNewGame` (U004).
- [x] **P006-MESSAGES**: the two sentences in `error-messages.ts` (U005).

### Work Package: Feature

- [x] **P003-CHOICE-AND-WORDS**: `features/play/new-game.ts` (reducer, `chosenOpponent`,
  request, `toPreferences`), `bot-text.ts` (U002, U003).
- [x] **P004-COMPONENTS**: `DifficultyChoice`, `BotOption`, `ChoiceRow`, `BotPicker`, `ScoringFields`,
  `styles.ts` (I001, I002, I005, I006).
- [x] **P005-FORM-AND-PAGE**: `use-bot-catalogue.ts`, `NewGameForm`, `PlayPage` and
  `PlayRoute` (the preferences), page and app tests (I001 to I007).

### Work Package: Documents and validation

- [x] **P007-STACK-SPEC**: `e2e/stack/bot-picker.spec.ts`; `startGame` waits for the list.
- [x] **P008-DOCS**: `frontend/README.md`, `.knowledge/00-getting-started`, the BG-63 and
  BG-65 mentions, the ticket indexes if any.
- [x] **P009-GATES-AND-MANUAL-RUN**: `make check`, `make docs`, `pre-commit`; coverage; the
  stack specs natively on Chromium with the runner (8140, 3140); a screenshot.

## 6. Testing Checkpoints (K###)

- [x] **K001-SHARED**: after P002: `npm --prefix frontend run test -- src/shared`.
- [x] **K002-FEATURE**: after P005: `make lint-frontend typecheck-frontend test-frontend`.
- [x] **K003-END**: `make check`, `make docs`, `pre-commit` on the changed files, the stack
  specs.

## 7. Commit Points (X###)

- [ ] **X001-BG-68**: the spec and plan, the shared and feature changes, the stack spec and
  the documents; `feat(frontend): add the bot picker and the new-match setup (BG-68)`. The
  owner commits.

## 9. Rollback Plan

- The work is uncommitted; restoring the listed files from `origin/main` and removing the new
  ones undoes it. No wire, server or generated-code change.

---

## Implementation Log (Populate During /implement)

- P001 to P006 in order, mostly test beside code; the red runs were the missing modules and
  the old assertions of the play page (`Random bot` labels, `difficulty: null` for every
  opponent). `npm ci` was needed first in the fresh worktree.
- Validation (all native, no Docker): `make lint-frontend typecheck-frontend test-frontend`
  (119 files, 2,635 tests), `make validate-context`, `make check-types`, `make docs` and
  `pre-commit run --files` on every changed and new file pass; `make test-backend` passed
  7,952 tests (182 skipped: PostgreSQL needs Docker) with one Hypothesis deadline flake in
  the engine (`test_movegen_properties.py`, a timing deadline on a loaded machine; it passes
  alone and nothing in the backend changed), and `make check` was re-run to exit 0 (see the
  report).
- Coverage of the touched areas (statements, branches, functions, lines): `features/play`
  87.6, 77.7, 100, 98.3; `shared/api` 99.3, 96.8, 100, 100; `shared/match` 98.5, 95.8, 100,
  98.5 (the gates count lines and functions of `features`, the React Compiler's cache
  branches aside); the whole frontend 94.0, 84.8, 99.7, 99.1.
- Stack suite, natively on Chromium against the worktree's own API (8140) and Vite (3140)
  with `run_stack_spec.py`: `bot-picker.spec.ts` (5 tests), `accessibility.spec.ts`,
  `random-bot.spec.ts`, `hot-seat.spec.ts`, `keyboard.spec.ts` and `persistence.spec.ts`: 18
  passed. The play page and the failure state pass axe in Chromium, contrast and target size
  included. The servers were stopped.
- Screenshots of the new-game page (real catalogue: seven rungs, ratings and caption; a mocked
  catalogue with Claude's three entries and the difficulty; a phone in the dark theme) in the
  session's scratch folder (`bg68-picker*.png`).

## Key Decisions and Deviations From Plan

- **No visual baselines** (Q011): Docker is off at the owner's request, so `make e2e-update`
  and `make e2e-docker` were not run, and a baseline made on another machine is never
  committed. Made up with component tests, axe in jsdom and in Chromium, the stack spec and
  the screenshots; to be generated in the image when Docker is back.
- **Native radios** instead of React Aria Components (Q001), and a native `fieldset` (Q013).
- **`BotOption`** is the component's name, because `BotEntry` is the domain type of a catalogue
  entry.
- **`LIMIT_REACHED` has one sentence for both of its meanings** (Q008): the client cannot tell
  a 429 from a 409.
- **Start is off without an opponent** (Q007): the stack specs' first click waits for the
  catalogue, so none of them changed.
- Nothing is staged or committed.
