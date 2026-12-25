# Implementation Plan: M3 end-to-end tests and acceptance runs

**File:** `.knowledge/artifacts/tickets/BG-46/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-46/spec.md`
**Task ID:** BG-46
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed, uncommitted on `test/BG-46-m3-acceptance-e2e` for the owner's
review; the first run of the workflow on GitHub is the owner's to see

---

## Progress Summary

**Status:** Every P### step is done and validated; the commit waits for the review
**Last Updated:** 2026-12-25
**Completed Steps:** 9 / 9 (X001 waits for the review)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `test/BG-46-m3-acceptance-e2e` from `origin/main` at `ee862f1` ("feat(server):
  merge guest-session hardening (BG-52) (#63)"); `uv sync` and `npm ci --prefix frontend`
  done in the worktree.
- Docker with Compose 2.24.4 or later (v5.0.2 here). The shared machine rules held: own
  project names (`bg46dev` for `make docker-up`, `bg46e2e` for the suite), own image tags
  for the suite (`backgammon-ai-app:bg46e2e`, `backgammon-ai-e2e:bg46`), nothing that this
  work did not create was stopped or removed, and both stacks were removed at the end.
- No commit, push, workflow run or repository variable; `.github/` untouched.

**Open questions:** all decided in the spec (Q001 to Q009); Q001, Q007 and Q009 deserve the
owner's confirmation.

**Risks:** R001 (the guest limit, Q007), R002 (the suite's length), R003 (`ariaSnapshot`
across engines).

## 1. Implementation Strategy

- Support first (`matches.ts`, `replay.ts`), then the specs one at a time on Chromium
  against `make docker-up`, then the other engines, then the Linux image; the manual runs
  while the suite is quiet; the documents last.
- Each new test is shown able to fail (E003) before it is trusted.
- Constraints: ADR-003 (no rule in a test), `.claude/rules/frontend.md`, no package.

## 2. Requirements Traceability

- S001, S002, F001: P003; S003, F002: P004; S005, F003: P005
- S004, Q001: P006, P007; S006: P009; S007: P008 and the spec's last section
- F004: P002; F005: P008; Q007: P005 (the stack's limit)
- N001 to N005: the tests, and the validation in section 4

## 3. Implementation Steps (P###)

- [x] **P001** Branch from `origin/main`, `uv sync`, `npm ci`; `make docker-up` under
  `COMPOSE_PROJECT_NAME=bg46dev` for a stack to try against (ports 3000 and 8000).
- [x] **P002** `e2e/support/matches.ts` and `e2e/support/replay.ts`.
- [x] **P003** `e2e/stack/persistence.spec.ts`: a guest keeps its match and its theme; a
  second browser starts as a new guest.
- [x] **P004** `e2e/stack/replay.spec.ts`: a finished match replayed to its final position;
  the keyboard and the address.
- [x] **P005** Four axe tests in `e2e/stack/accessibility.spec.ts`; `compose.e2e.yaml`
  raises the guest limit (Q007); the driver's `confirmThePlay` made robust (section 5,
  finding 1).
- [x] **P006** The restart decision (Q001): checked that a container joined to another's
  network loses it when that one restarts.
- [x] **P007** The manual runs (section 5).
- [x] **P008** Spec and plan; documents (the daily-workflow page, the frontend README, the
  repository tour, `AGENTS.md`, the root README).
- [x] **P009** Validation (section 4).
- [ ] **X001** Commit: after review.

## 4. Validation (2026-12-25)

- **`make check`**: exit 0 in 355 s: 5,708 backend tests, 2,453 frontend tests in 112 files,
  the contract and the generated client up to date. A first attempt stopped at
  `prettier --check` on `frontend/README.md` (the new table rows); formatted, then green.
- **`make docs`**: builds with warnings as errors.
- **`uv run pre-commit run --files <the changed files>`**: passes (eslint, prettier, tsc,
  check-yaml and the rest).
- **`make e2e-stack`** (`E2E_STACK_PROJECT=bg46e2e E2E_APP_IMAGE=backgammon-ai-app:bg46e2e
  E2E_IMAGE=backgammon-ai-e2e:bg46`), the whole stack suite in the Linux image against the
  production image with PostgreSQL, final run: **76 passed** (BG-30's 44 and this ticket's
  32: Chromium, Firefox, WebKit and iPhone 13, 19 tests each), no test retried, **5.8
  minutes** of tests, **6 minutes 16 seconds** for the target with the images cached, exit
  0, the stack gone (no container, volume or network left). The new tests take 8 to 50
  seconds each in the image (the slowest is the replay's axe test on the iPhone profile). The run before it passed 75 and failed 1: the settings axe
  test on Firefox, twice (finding 2).
- **Against `make docker-up`** (`E2E_BASE_URL=http://localhost:3000`), while writing: the new
  specs and the axe tests on Chromium (11 passed in 33 s), WebKit and iPhone 13 (22 passed in
  1.0 minute); Firefox does not start on this macOS.
- **E003, the tests can fail** (by hand, once, with a temporary change that was reverted):
  clearing `localStorage` before the settings reload fails the persistence test at "Midnight
  is checked"; clearing the cookies before the history's reload fails it at "one row"; the
  replay test compared with the frame before the last fails on `phase` (`game_over`, not
  `match_over`).
- **Not run:** `make test-properties` (told not to), `make e2e-docker` (the playground
  suite was not touched: `game-room.ts` belongs to the stack suite).

## 5. Manual runs (2026-12-25)

The log is `bg46-manual.txt`, in a scratch folder outside the repository; the screenshots
are `bg46-restart-before.png`, `bg46-restart-after.png`, `bg46-theme-after-reload.png` and
`bg46-replay-final.png` in the same folder. Both runs are Playwright scripts outside the
repository (spec Q009) in headless Chromium, animations on, against `COMPOSE_PROJECT_NAME=
bg46dev make docker-up` (PostgreSQL, the migration job, the app with `--reload` and Vite)
at `http://localhost:3000`.

**Restart in the middle of a match (UAT-15)**
- A 5-point match against Random, two turns played, then a roll left a play pending:
  `White's dice: 5 and 4`, 6 checkers that can move, 12 events in the moves tab, and the
  decision "White to play: move the checkers, then confirm the play. To play: 5 and 4."
- `docker compose restart app` (the app container only; `db` untouched): the command took
  0.6 s; the server's log shows the shutdown and a second start of uvicorn. The page's
  client went through "Connection lost. Reconnecting (attempt 2)…" and "(attempt 3)…" and
  was "Connected." **3.4 s** after the restart began.
- After it: the same dice (`5 and 4`), the same 6 legal checkers, the same 12 events, the
  same decision text, and `GET /api/v1/matches/<id>` **byte for byte** the body from before.
  The two screenshots are within one byte of each other in size (553,183 and 553,182 bytes).
- The match went on: the pending play was made and confirmed, the bot answered, three more
  turns were played; 27 events, no error.

**The theme across reloads, and a second browser (UAT-17, ADR-010)**
- After a whole 5-point match against Random (below), the guest chose Midnight on the
  settings page: `localStorage` `bg.preferences.v1` held `{"version":1,"theme":{"kind":
  "preset","id":"midnight"},"customTheme":null,"speed":"normal","sound":true}`. Two reloads
  of the settings page kept the radio checked; the history, after the reloads, listed the
  match ("5-point match against Random, Lost 0 to 5"); the game room of the match, loaded
  from its address, painted the board's bed `rgb(26, 34, 64)` (Midnight) where it had been
  `rgb(58, 125, 82)` (the default).
- A new browser context with the same cookies and storage (a closed and reopened browser):
  the history still had the match and the board the same bed colour.
- A new browser context with nothing: an empty history ("You have not played a match yet")
  and "Match my system" checked.

**A replay checked against its snapshot (UAT-18)**
- The match: Random won **5 to 0** in **3 games**, **92 turns** of the guest, **186 s** of
  play, 380 events (the API pages by 250, so the viewer read two pages).
- The viewer opened at "Event 1 of 380: The match was created." By mouse, End went to
  "Event 380 of 380: Black wins the match." with `?frame=380` in the address; the board
  (29 lines of the accessible tree) and the score line ("Score: White 0, Black 5, playing
  to 5") **equal the game room's**; and through the API, the replay has 380 frames over its
  two pages, the snapshot's `seq` is 380, and **the last frame's `state` equals the
  snapshot's `state`**.
- By keyboard: Home, then Page Down landed on "Game 1 started." (event 2), "Game 2
  started." (event 94) and "Game 3 started." (event 272); a fourth Page Down went to the end;
  Shift+Left from the end moved one turn back, to "Event 378 of 380: Black played 1/off
  1/off." with `?frame=378` in the address.

**What the runs found**
1. **The stall that BG-30's plan recorded as unexplained.** Two runs of the long match
   stopped in `GameRoom.confirmThePlay`, which waited for the Confirm button to leave the
   page. In both, a game had just ended (by the guest's own last play in one, by the bot's
   reply in the other) and the guest opened the next one, so the next decision was a play
   again and the (disabled) Confirm button never left;
   PostgreSQL showed `GameWon`, `GameStarted` and `OpeningRolled` with the guest as
   opener as the last events, and the server's log held no error. It is the driver's, not
   the page's or the server's. `confirmThePlay` now waits for the play to be taken: the
   button gone, or no longer pressable with the play in the moves tab. The third run passed
   the whole match, and the full suite is green with the change.
2. **Firefox's content process crashes under axe on the settings page**, in the Linux image,
   against the production build: `frame.evaluate: Page crashed`, a segmentation fault in
   Firefox's log, twice in a row and in four repeats; the same page passes in the
   playground suite against the dev server. A probe in the image showed the scan passes when it
   starts after the picker's seven radios are all there (as BG-43's test waits for), with
   or without the fonts loaded, and with every rule on. The test waits for them now, and 6
   repeats and the full run passed. It looks like a Firefox fault under emulation, not the
   page's: it is recorded here in case it returns.

## 6. Hand-off

- **The first run on GitHub.** No workflow was started from here and `.github/` is
  untouched. The stack suite has 32 more tests than BG-30's 44: 5.8 minutes of tests here
  against the 3.6 minutes BG-30 recorded, so expect `e2e.yml`'s job to grow by about two
  minutes, within its 60-minute timeout.
- **Owner's confirmation**: Q001 (no restart spec: the manual run, BG-36's tests and BG-37's
  record cover it), Q007 (`compose.e2e.yaml` lifts the guest limit to 1,000 an hour; the
  suite makes about 72 guests and BG-52 admits 120) and Q009 (the manual runs are scripts
  outside the repository).
- **The evidence table** is the last section of the spec; the pull request cites it and adds
  BG-51's pull request and `sdk/python/tests/test_real_server.py` once the SDK is on
  `main` (it was not when this was written: `origin/main` was at `7dfa79c`).
- **The driver change** (`confirmThePlay`) touches BG-30's specs: all 44 pass with it, in
  the four profiles.
- **Left behind**: the images built here (`backgammon-ai-app:bg46e2e`,
  `backgammon-ai-e2e:bg46`, and `backgammon-ai-app:dev` and `backgammon-ai-web:dev`, which
  `make docker-up` re-tagged) are in the Docker cache; both Compose projects were removed,
  volumes included, and nothing that this work did not create was touched.
