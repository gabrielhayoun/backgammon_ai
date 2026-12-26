# Implementation Plan: M5 end-to-end tests and acceptance runs

**File:** `.knowledge/artifacts/tickets/BG-72/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-72/spec.md`
**Task ID:** BG-72
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `test/BG-72-m5-acceptance-e2e` for the owner's review

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit point waits for the review
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `test/BG-72-m5-acceptance-e2e` from `origin/main` (BG-65 to BG-71, BG-76 are in).
- No commit, push or pull request; nothing under `.github/`; no Docker (the owner's request): no
  `make e2e-docker`, `make e2e-update` or `make e2e-stack`. The specs run natively through a runner that
  starts PostgreSQL's migrated database, the API (8172), Vite (3172), the fake endpoint (8272) and the
  operator's bridge (8372); 8000 and 3000 stay free. No real LLM call and no real key.

**Open questions:** all decided in the spec (Q001 to Q013); Q005 is worth the owner's confirmation.

**Risks:** R001 (P007), R002 (P006), R003 (P009).

## 1. Implementation Strategy

- Leaves first: the fake and the bridge, then the support, then the specs from the simplest to the
  global guards, then the stack's files, then the runs, then the documents.
- Constraints: ADR-003, `.claude/rules/frontend.md`, no server code that names the fake, no package.

## 2. Requirements Traceability

- F001: P001; F002: P002; F003: P003; F004: P004, P005; F005: P006; F006: P006; F007: P009.
- S001 to S012: the specs named per step; P007 and P008 (the runs).

## 3. Implementation Steps (P###)

### Work Package: Test doubles and support

- [x] **P001-FAKE-ENDPOINT**: `e2e/fake-anthropic/server.ts` (F001, Q001).
- [x] **P002-OPERATOR-BRIDGE**: `backend/server/scripts/e2e_operator.py`, linted and typed (F002, Q005).
- [x] **P003-SUPPORT**: `support/operator.ts`, `bots.ts`, `watch-socket.ts` (F003).

### Work Package: Specs

- [x] **P004-PROFILE-SPECS**: `heuristic-match`, `claude`, `leaderboard`; additions to `bot-picker`
  (ladder), `arena` (a hand-sent command is refused) and `replay` (axe with the chart); the commentary
  spec's turn loop (S001, S002, S004, S007 to S009, S011, Q013).
- [x] **P005-OPERATOR-SPECS**: `operator/claude-guards.spec.ts` (S003, S005, S006) and
  `operator/bot-token.spec.ts` (S010).

### Work Package: Stack, runs and documents

- [x] **P006-STACK-FILES**: `playwright.stack.config.ts` (the `operator` project), `compose.e2e.yaml`
  (the fake, the bridge, the app's pinned settings, the runner's variables) (S012, Q004, Q011).
- [x] **P007-NATIVE-RUNS**: the stack specs, old and new, in Chromium, WebKit and the iPhone 13
  profile; each new spec three times in each; the operator project on fresh databases, with and without
  the SDK's example bot.
- [x] **P008-GATES**: `nice -n 10 make check`, `make docs`, `pre-commit run --files ...`.
- [x] **P009-DOCS**: this spec and plan, the daily-workflow page, `frontend/README.md`, the feature tour of
  `README.md`.

## 6. Testing Checkpoints (K###)

- **K001**: after P003, `npx tsc -b` and `npx eslint e2e` clean.
- **K002**: after P005, the operator project passes on a fresh database.
- **K003**: after P007, every stack spec passes in the three runnable profiles.
- **K004**: last, `make check`, `make docs`, `pre-commit`.

## 7. Results (recorded 2026-12-26)

- Chromium, WebKit, iPhone 13: 47 specs each, all passed (141 in one run at four workers; the new
  specs 3 times in each, 108 runs, all passed). Firefox does not start on this machine (Q009).
- Operator project: 4 of 4 passed, on a fresh database, with the SDK's example bot (and again without).
- UAT-24: the issued token read `/bot/me`, started a match and played its first move; the SDK's example bot
  played a match of one point with it; after `revoke`, `GET /bot/me` and `GET /bot/decisions` answered 401
  with `WWW-Authenticate: Bearer`, and the example bot exited with status 1 and "the server refused the
  bot token".
