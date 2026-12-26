# Implementation Plan: README hero: a demo recorded by Playwright, and a strip of the themes

**File:** `.knowledge/artifacts/tickets/BG-79/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-79/spec.md`
**Task ID:** BG-79
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `doc/BG-79-readme-hero` for the owner's review

---

## Progress Summary

**Status:** Every P### step is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 8 / 8

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `doc/BG-79-readme-hero` from `origin/main` (BG-72, BG-76, BG-77 and BG-78 are merged).
- No commit, push or pull request; no change under `.github/`; no Docker (the owner's request): no
  `make e2e-docker`, `make e2e-update` or `make e2e-stack`; ports 8179 and 3179, never 8000 or 3000;
  nothing installed globally; no LLM call.
- Another ticket (BG-80) changes the ADRs and the operations pages, and decides ADR-016: neither is
  touched here; the README links ADR-016.

**Open questions:** all decided in the spec (Q001 to Q011); Q001, Q002, Q005 and Q006 deviate from the
ticket and are worth the owner's confirmation.

**Risks:** R001 (P007), R002 (P005), R003 (P006).

## 1. Implementation Strategy

- The pictures first, the README last: the README shows the assets, and claims only what the code and
  the pages say.
- Determinism by construction (N002): fix what varies at the source (dice, ids, clock, timers), not by
  retrying.
- Test first (Y415) for the Python that has logic (`serve_demo.py`); the specs and the composer are
  checked by running them twice and comparing the files.

## 2. Requirements Traceability

- F001: P001; F002: P003, P004; F003: P005; F004: P006; F005: P002, P007; F006: P008; F007: P007.
- N001 to N005, E001 to E003: the steps named; S001 to S006: P007 and P008.

## 3. Implementation Steps (P###)

### P001: the demo server (F001, N002, N003)
Tests first: `backend/server/tests/test_serve_demo.py` (the guest's name, the ids, the clock, the
keys). Then `backend/server/scripts/serve_demo.py`, beside `record_landing_match.py` and the
benchmark's `bench_serve.py`, which it follows: the composition root's application, seeded dice,
stops when its standard input closes.

### P002: the runner (F005, N004)
`frontend/scripts/readme-assets.ts`: the app on 8179, the Vite dev server on 3179, the specs, the
composer, both servers stopped (the app by closing its input). `playwright.readme.config.ts`
(the playground's config ignores `e2e/readme/`), `tsconfig.e2e.json`, the ignore files
(`.gitignore`, `.prettierignore`, `eslint.config.js`, `.dockerignore`), `npm run readme-assets`.

### P003: the frame recorder (F002)
`e2e/readme/support.ts`: the window, the app's sound off in every context (`soundOff`, Q013),
`FrameRecorder` (a picture placed by an element, once the transitions are over and two paints have
passed, repeated until two in a row are identical, Q012), the manifest. The first runs were not
always identical (a few pixels of the room's player cards): the cause was found and fixed (Q012).

### P004: the demo spec (F002, E001, E002)
`e2e/readme/demo.spec.ts`: landing (the test's clock), the picker, the match until the bot hits the
guest, the double, the commentary, the theme, the arena at event counts, the replay and its chart.
Seeds tried: 1 to 8; seed 1 chosen (Q003).

### P005: the strip spec (F003)
`e2e/readme/themes.spec.ts`: the playground's `on-the-bar` in each preset, at twice the pixels.

### P006: the composer (F004, E003)
`uv add --dev "pillow==13.0.0"`, then the specifier `>=13.0.0,<14` and a comment with the date; `uv
lock`. `docs/assets/compose.py`; the quality chosen from 62, 70, 75, 80 and 85 (370, 402, 424, 496 and
584 KB): 75 (Q006). `make typecheck` names the file.

### P007: the target and the docs (F005, F007, S001, S003)
`make readme-assets`; `frontend/README.md` ("README assets"), `AGENTS.md`, the daily workflow's
table. Run many times (Q012): the same pictures; the strip's bytes the same every time, the demo's sometimes not. The frames looked at on a contact sheet and
one by one.

### P008: the README (F006, S004, S005)
Rewritten from the M0 skeleton (Q009 to Q011). The quick start run as written (Q008); the tournament,
champion, performance and budget numbers read from their pages; ADR-016's wording (Q010). Then `make
check`, `make docs` and `pre-commit` on the changed files.

## 4. Validation

- `nice -n 10 make check`; `make docs`; `uv run pre-commit run --files <changed files>`.
- `make readme-assets` twice: the same pictures (Q012).
- The quick start: `uvicorn` on 8179 with and without a key in a sourced file; the catalogue lists
  Claude's three bots only with it.
