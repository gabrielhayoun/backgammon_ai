# Implementation Plan: Landing page with a hero board that replays an AI match

**File:** `.knowledge/artifacts/tickets/BG-76/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-76/spec.md`
**Task ID:** BG-76
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `ft/BG-76-landing-hero` for the owner's review

---

## Progress Summary

**Status:** Every P### step is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-76-landing-hero` from `origin/main` (BG-71 is merged).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's request):
  no `make e2e-docker`, `make e2e-update` or `make e2e-stack`; the production stack on 8000 and the
  dev server on 3000 stay as they are; the browser runs use 8176 (API) and 3176 (Vite) through the
  stack runner. No LLM call: the recorder seats only free built-in bots.

**Open questions:** all decided in the spec (Q001 to Q012); Q001, Q003, Q004 and Q012 are worth
the owner's confirmation.

**Risks:** R001 (P006), R002 (P001), R003 (P008).

## 1. Implementation Strategy

- Test first (Y415), from the leaves up: the script and the recording; the reader; the reducer
  and the session; the components; the routes; the browser run; the documents.
- Constraints: ADR-003, ADR-008, `.claude/rules/frontend.md`, the generated client untouched.

## 2. Requirements Traceability

- F001: P001; F002: P002; F003, F004: P003; F005: P004, P005; F006: P006, P007; F007: P009.
- N001 to N006, E001 to E005: the tests named per step; P008 (gates, browser runs).

## 3. Implementation Steps (P###)

### P001: the recorder (F001, N005, R002)
Tests first: `backend/server/tests/test_record_landing_match.py` (same bytes twice with quick
policies, a valid `MatchReplay`, one frame per line, `--check`, the bot choice, a refusal). Then
`backend/server/scripts/record_landing_match.py`; the Makefile, `pyproject.toml` (pytest and mypy
paths). Record `frontend/src/features/landing/landing-match.json` (seed 2).

### P002: the reader (F002, N006)
Tests first: `shared/api/recorded-replay.test.ts` (the committed recording reads, a broken one
names its field, a replay of two pages or a wrong `version` is refused, the size bound). Then
`readReplay`.

### P003: the session and the player's pure parts (F003, F004)
Tests first: `hero-session.test.ts`, `hero-player.test.ts`. Then `HeroSession`, the reducer,
`dwellMs`, `stillIndex`.

### P004: the hero (F005, E001, E002, E003)
Tests first: `HeroPlayer.test.tsx`, `HeroFigure.test.tsx` with the manual scheduler. Then
`HeroPlayer`, `HeroControls`, `HeroFigure`, `load-recording.ts`.

### P005: the page (F005, S002, S004)
Tests first: `LandingPage.test.tsx` (text, links, calls to action, axe in six presets). Then
`LandingPage`, `landing-text.ts`, `index.ts`.

### P006: the app (F006, S001, S005, S006)
Tests first: `landing-routes.test.tsx` and the existing `App` tests moved to `/play`. Then
`AppContext`, `LandingRoute`, `PlayRoute`, `router.ts`, `RootLayout`, the links.

### P007: the browser specs (E001)
`e2e/stack/landing.spec.ts`; the older stack specs and `e2e/support/game-room.ts` start at `/play`.

### P008: gates and manual run
`nice -n 10 make check`, `make docs`, `pre-commit`, the stack specs through the runner, the
screenshots (first frame, mid-replay, reduced motion).

### P009: the documents (F007)
`frontend/README.md`, `.knowledge/` frontend page (how to re-record), the daily workflow,
`backend/server/README.md`, the Makefile help.

## 4. Validation

- `nice -n 10 make check`: exit 0 (backend 8,093 passed and 188 skipped for want of Docker, 98%
  coverage; frontend 2,887 tests in 139 files, the gates met; the contract is up to date).
- `make docs` builds; `uv run pre-commit run --files ...` passes on every changed file.
- The stack suite through the runner, Chromium, API on 8176 and Vite on 3176: all 11 specs, 40
  tests, pass, the ten older ones from `/play` and `e2e/stack/landing.spec.ts` (9 tests).
- `make record-landing ARGS="--check"`: the committed recording is up to date.
- Not done: the visual baselines (spec Q012).
