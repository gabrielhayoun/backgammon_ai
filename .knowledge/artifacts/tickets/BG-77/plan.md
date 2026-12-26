# Implementation Plan: Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play

**File:** `.knowledge/artifacts/tickets/BG-77/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-77/spec.md`
**Task ID:** BG-77
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-77-quality-budgets` for the owner's review

---

## Progress Summary

**Status:** Every P### step is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-77-quality-budgets` from `origin/main` (BG-76 is merged).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's request):
  no `make e2e-docker`, `make e2e-update` or `make e2e-stack`; the runs use port 8177 for the app,
  never 8000 or 3000. No LLM call: the seeded exhibition is between two free built-in bots and the
  runner removes every key from the server's environment.
- Another ticket (BG-72) adds stack specs and docs, and BG-74 changes the server: the changes here
  stay in `frontend/`, its docs, the Makefile and `.dockerignore`.

**Open questions:** all decided in the spec (Q001 to Q010); Q002 (the page that misses), Q003, Q006
and Q009 are worth the owner's confirmation.

**Risks:** R001 (P004), R002 (P003), R003 (P006).

## 1. Implementation Strategy

- Measure first (the ticket's note, PY601's lesson): the runner and the budget script come first,
  the baseline is taken with them, and only then the fixes.
- Test first (Y415) for the pure parts; the browser parts are specs.
- Constraints: ADR-003, ADR-008, `.claude/rules/frontend.md`; no memoisation (TY731); the generated
  client untouched.

## 2. Requirements Traceability

- F001: P001, P003; F002: P002, P004; F003: P006; F004: P007; F005: P001; F006: P005; F007: P009.
- N001 to N005, E001 to E003: the steps named; S001 to S007: P008.

## 3. Implementation Steps (P###)

### P001: the runner and the seed (F001, F005, N001, N004)
`npm --prefix frontend install --save-dev --save-exact --min-release-age=14 lighthouse` (13.8.0).
`scripts/app-server.ts`, `scripts/lighthouse.ts`, `scripts/e2e-prod.ts`,
`e2e/lighthouse/seed.spec.ts`, `playwright.lighthouse.config.ts` (the playground's config ignores
`e2e/lighthouse/`), `lighthouse-reports` in the ignore files, the scripts in `package.json`,
`tsconfig.e2e.json` and the Vitest `include`.

### P002: the budget script (F002)
Tests first: `scripts/budgets.test.ts` (a Vite 8 `index.html`, the weights, the limits, a build
folder). Then `scripts/budgets.ts` and `scripts/check-budgets.ts`.

### P003: the scores (F001, E001)
Tests first: `scripts/lighthouse-scores.test.ts` (median, summary, misses, table). Then
`scripts/lighthouse-scores.ts`.

### P004: the baseline and the budget (S003, Q001, Q006)
`make lighthouse` on the committed code: the table of Q001. `npm run size` with generous limits for
the first figures, then `budgets.json` from the measured build and the Makefile's `size-frontend`,
in `make check`.

### P005: the fixes (F006, Q003, Q004, Q005)
- `src/app/router.ts`: `lazyRouteComponent` for nine routes, lazy loaders for the room and the watch
  view, `defaultPreload: "intent"`, `startEarly` and the loaders of four routes; `PREFETCH_GRACE_MS`
  in the catalogue's and the replay's options; `App.test.tsx` follows.
- `BotPicker`'s skeleton; `ExchangePanel`'s file input; `public/favicon.svg` and its link (the page
  asked for `/favicon.ico` and got a 404).
- Measured again: the table in the README.

### P006: the sweep (F003, S004)
`e2e/support/sweep.ts` and `e2e/stack/accessibility-sweep.spec.ts`; run with
`make e2e-prod ARGS="accessibility-sweep --project=chromium"`. The first run found the theme
editor's file input (28 px of sideways scroll with the spacing of WCAG 1.4.12, fixed in P005) and a
screen-reader-only caption that the clipping check had to skip; every axe scan passed in the six
presets. The checks were tried on a page broken on purpose (no outline, a skipped heading, an
animation, a wide box, a clipped text) to show that they can fail.

### P007: the keyboard (F004, S005)
`e2e/stack/keyboard.spec.ts`: the bot picker, and the arena with the watch page. The first run in
WebKit showed that an arrow key does not wrap at the end of a radio group there: the helper goes
down, then up.

### P008: gates and the last measurement
`nice -n 10 make check`, `make docs`, `uv run pre-commit run --files ...`, `make lighthouse`, the
sweep and the keyboard specs through `make e2e-prod`.

### P009: the documents (F007)
`frontend/README.md` ("Quality budgets"; the scripts, the routes, the stack suite's table),
`.knowledge/00-getting-started/03-daily-workflow.md`, `AGENTS.md`, the Makefile's help, this spec
and plan.

## 4. Validation

See the pull request's table: `make check`, `make docs`, `pre-commit`, `make lighthouse` (one page
misses, Q002), the sweep (11 tests, Chromium) and the keyboard specs (Chromium, WebKit and the iPhone
profile). Not done: Firefox (Q007), the VoiceOver pass (the owner's, with its checklist in the
README), the CI job (proposed in the README only).
