# Implementation Plan: Playable-slice end-to-end tests

**File:** `.knowledge/artifacts/tickets/BG-30/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-30/spec.md`
**Task ID:** BG-30
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `test/BG-30-playable-slice-e2e` for the owner's
review; the first run of the workflow on GitHub is the owner's to see

---

## Progress Summary

**Status:** Every P### step is done and validated; the commit waits for the review
**Last Updated:** 2026-12-24
**Completed Steps:** 12 / 12 (X001 waits for the review)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `test/BG-30-playable-slice-e2e` from `main` at `0c80b8c` ("feat(frontend): merge
  move-graph input, the game room, animation and sound (BG-27, BG-28) (#54)"); `uv sync`
  and `npm ci --prefix frontend` done.
- Docker with Compose 2.24.4 or later (v5.0.2 here). The shared machine rules held: own
  project names (`bg30dev` for `make docker-up`, `bg30e2e` for the suite), own image tags
  (`backgammon-ai-app:bg30e2e`, `backgammon-ai-e2e:bg30`), no container, image or volume
  that this work did not create was touched, and both stacks were removed at the end,
  volumes included.
- No commit, push, workflow run or repository variable.

**Open questions:** all decided in the spec (Q001 to Q014); Q001, Q005, Q007, Q009 and
Q014 deserve the owner's confirmation.

**Risks:** R001 (flaky games: see the two driver bugs in section 3), R002 (emulation),
R003 (minutes, Q009).

## 1. Implementation Strategy

- Drive the tests from the outside in: the driver and one spec first, against a stack that
  is already up (`make docker-up`), then the relay and the specs that need it, then the
  Compose file, the Makefile and the Linux image, then CI, then the documents.
- The tests are the product, so each was shown able to fail (E003) before it was trusted.
- Constraints: ADR-003 (no rules in the tests), `.claude/rules/frontend.md`.
- No commits: one BG-30 commit after review.

## 2. Requirements Traceability

- S001, F002: P004; S002, S003, F003: P005; S004, F004: P006; S005: P007; S006: P008
- S007, F006, F007: P009; S008, F008: P010; S009: P012; F005: P003; F009: P011
- N001 to N006: the tests and targets named per step; P012 (validation)

## 3. Implementation Steps (P###)

- [x] **P001** Branch from `main`, `uv sync`, `npm ci`; `make docker-up` for a stack to try
  against (project `bg30dev`, ports 3000 and 8000).
- [x] **P002** Spec (`spec.md`): requirements, design, Q001 to Q014.
- [x] **P003** `e2e/support/profiles.ts` (the four profiles, shared),
  `playwright.stack.config.ts`, the playground config ignoring `e2e/stack/`, `npm run
  e2e:stack`, the ignores for `stack-results` (git, ESLint, both `.dockerignore` files),
  `tsconfig.e2e.json`. `playwright test --list`: 249 tests for the playground, 44 for the
  stack.
- [x] **P004** `e2e/support/game-room.ts` (`GameRoom`, `startGame`) and
  `random-bot.spec.ts`.
- [x] **P005** `e2e/support/match-socket.ts` (`MatchSocketRelay`), `reconnect.spec.ts` (a
  dropped connection, a reloaded page) and `duplicate-command.spec.ts` (a lost answer, a
  doubled frame).
- [x] **P006** `e2e/support/keyboard.ts` and `keyboard.spec.ts` (a whole turn; Escape and
  U).
- [x] **P007** `hot-seat.spec.ts`.
- [x] **P008** `accessibility.spec.ts`: no violation in any state, on the first run; no
  rule disabled, nothing excluded.
- [x] **P009** `compose.e2e.yaml`; the Makefile's `e2e-stack`, `e2e-stack-build` and
  `e2e-stack-run`; `e2e-image-tag` also prints `app_tag`; the suite in the Linux image.
- [x] **P010** `e2e.yml`: the app image's build with its cache, the stack step, the paths,
  the timeout, the artefacts; `.pre-commit-config.yaml`'s `check-yaml --unsafe` (Q014).
- [x] **P011** Documents: the daily-workflow page, the setup page, the repository tour,
  `AGENTS.md`, `CONTRIBUTING.md`, `frontend/README.md`, the frontend rule, the
  architecture's CI paragraph, the comments of the Dockerfile of the runner.
- [x] **P012** Validation and the manual acceptance run: section 4.
- [ ] **X001** Commit: after review.

**What the runs taught the driver (R001)**
- A choice of routes can open beside movable checkers (a hit on the way, `6/4*/3` against
  `6/5/3`), so two alternatives of a locator are visible at once: the driver names the
  first (`nextStepOfThePlay`). Found by the first run in the Linux image, on Firefox.
- A roll that allows no move passes the turn on the server (`White cannot move.`), and no
  play decision follows: the driver waits for a play or a pass (spec L003). Found by the
  first manual run of the 5-point match, 54 seconds in.
- After a mouse click, Firefox continues Tab from the click's place, not from the top of
  the page: a keyboard test that follows a click cannot rely on Tab reaching the board.
  The keyboard tests roll with R (`rollForAPlayByKeyboard`).

## 4. Validation (2026-12-24)

- **`make check`**: green; 5,009 backend tests (coverage 100%), 1,908 frontend tests in 88
  files, the contract unchanged. The first attempt failed in Vitest's worker start-up
  ("Timeout waiting for worker to respond") while the manual run and its browsers were
  running beside it; the rerun alone took 8 minutes and passed.
- **`make docs`**: builds with warnings as errors (55 s).
- **`uv run pre-commit run --files <the changed files>`**: passes (after Q014).
- **`make e2e-docker`** (the playground suite, baselines unchanged): 249 passed, 9.0
  minutes of tests, 9 minutes 9 seconds with the image build, on an emulated amd64 image.
- **`make e2e-stack`** (the stack suite, in the Linux image, against the production image
  with PostgreSQL), final run: 44 passed (Chromium, Firefox, WebKit, iPhone 13) in 3.6
  minutes of tests, 4 minutes 8 seconds for the target with the cached builds, exit 0, the
  report copied into `frontend/stack-results/`, the stack gone (no container, volume or
  network left). Earlier runs: 44 passed in 3.7 and 3.3 minutes (one Firefox retry, the
  first driver bug above), and a run with one failure (the third bug above).
- **Against `make docker-up`** (`E2E_BASE_URL=http://localhost:3000 npm run e2e:stack`,
  Chromium, WebKit and iPhone 13; Firefox does not start on this macOS): 132 passed in 4.6
  minutes, four repeats of the whole suite. A later run of the same, while the machine's
  load average was above 100 (other work and the Docker VM), lost 5 tests to Playwright's
  own set-up timeouts ("Test timeout of 120000ms exceeded while setting up page") and
  passed 61: a starved machine, not a test.
- **E003, the tests can fail** (by hand, once, with a temporary change to the relay that
  was reverted): a resent `roll` sent under a new `cmd_id` fails the lost-answer duplicate
  test (the answers are not `ack` `false` then `ack` `true`); a server that does not
  resend the pending decision after the reconnect fails the reconnect test.
- **Manual acceptance run** (S009, Q013), headless Chromium, a script outside the repository
  that reuses `GameRoom`, against `make docker-up`'s Vite at `http://localhost:3000`,
  animations on:
  - the 5-point match against Random: **White (the guest) won 5 to 3**, in **6 games**
    (Black won a gammon, then White, White, Black and White won a game each, and White
    won a gammon: 2, 1, 1, 1, 1, 2 points), **204 turns** of the guest, **423 seconds**
    of play (7 minutes); the room showed "White won the match, 5 to 3." and the score
    `White 5, Black 3, playing to 5`;
  - a hot-seat game to the end, 1 point: **White won 1 to 0** in **66 turns**, **63
    seconds**; an earlier run with the first driver: Black won 1 to 0, 53 turns, 61
    seconds;
  - one earlier run of the match failed at about turn 25: with the page waiting 30
    seconds after Confirm for the next decision, while `make check` and the browsers
    were loading the machine; two other full runs of the match did not stall, and the
    server's log showed no error. It is recorded and not explained: if it returns on an
    idle machine, it is a finding for BG-28 (the animation queue) or BG-26 (the session),
    not for this suite.
  - screenshots: `bg30-match-midgame.png`, `bg30-match-over.png`,
    `bg30-hotseat-midgame.png` and `bg30-hotseat-over.png` in the session's scratchpad.
- **Cleanup**: `docker compose down --volumes --remove-orphans` of both projects;
  the images built here (`backgammon-ai-app:dev`, `backgammon-ai-web:dev`,
  `backgammon-ai-app:bg30e2e`, `backgammon-ai-e2e:bg30`) are left in the Docker cache.

## 5. Hand-off

- **The first run on GitHub.** No workflow was started from here. The first pull request
  run builds the app image cold (about 4 to 6 minutes, cached afterwards) and plays the
  stack suite natively on amd64: expect the job to take about 15 to 35 minutes, of which
  the stack suite and the app image add about 6 to 10 (the playground suite, the rest, was
  10 to 25). A first red run is most likely to be about the build cache, `docker compose
  run` building an image that the build step already loaded (it did once, locally, right
  after a Compose build: harmless there), or a runner slower than 120 seconds a test.
- **Owner's confirmation**: Q001 (the overlay and the runner on the app's network), Q005
  (the relay), Q007 (short games, a full match by hand), Q009 (the paths of `e2e.yml`
  now include the backend, 15 to 35 minutes of the 2,000 monthly minutes per backend pull
  request) and Q014 (`check-yaml --unsafe`).
- **BG-37** (M3): `compose.e2e.yaml` exists with an empty database per start (a tmpfs) and
  the migration job from `compose.yaml`; what is left for it is its own: the database port,
  `.env.example`, `make db-up` on Compose and the restart check.
- **BG-28 / BG-26**: the unexplained stall above, if it returns.
