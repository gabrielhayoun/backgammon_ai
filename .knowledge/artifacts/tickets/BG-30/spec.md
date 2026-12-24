# Spec: Playable-slice end-to-end tests

**File:** `.knowledge/artifacts/tickets/BG-30/spec.md`
**Task ID:** BG-30
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `test/BG-30-playable-slice-e2e`, uncommitted; Q001, Q005,
Q007 and Q009 are worth the owner's confirmation)

---

## Overview

- **Summary.** Prove the playable slice in real browsers:
  - the **stack suite**, `frontend/e2e/stack/`: a guest plays the Random bot, a connection
    drops in the middle of a turn, a command arrives twice, a turn is played with the
    keyboard alone, two people play hot-seat on one device, and axe scans the game room;
    on Chromium, Firefox, WebKit and the iPhone profile;
  - `compose.e2e.yaml`: the production image with PostgreSQL, and a runner (the browser
    suite's Linux image) that plays against it; `make e2e-stack`;
  - `e2e.yml` runs it on pull requests, after the playground suite, in the same job;
  - the manual acceptance run that closes M2: `make docker-up`, a full 5-point match
    against Random and a hot-seat game, recorded in the pull request.
- **Problem.** BG-17's suite checks the board in isolation, on a dev-only page. Nothing yet
  plays through the real server: the REST calls, the match socket, the bots in their
  process pool, the database, the single-page app that the server itself serves. A
  regression in any of them, or in how they meet, would reach the owner first.
- **Goals.**
  - Every acceptance criterion of the ticket is a test that fails when the behaviour
    breaks, on the four profiles.
  - Whatever the dice, the tests pass: none assumes a roll (Q003).
  - The suite runs where the product runs: the production image, PostgreSQL, one origin.

## Success Criteria

- **S001-GUEST-VS-RANDOM**: on every profile, a guest starts the default match, plays turns
  against the Random bot, resigns a game the bot accepts, and the next game starts (AC 1).
- **S002-RECONNECT**: a connection dropped after the roll and before the confirmation
  resumes with the pending decision: same dice, same legal moves, the turn can be finished
  (AC 1). A reloaded page does the same.
- **S003-DUPLICATE**: a command that reaches the server twice with one `cmd_id` is answered
  with `ack` `duplicate: false`, then `ack` `duplicate: true`, and applied once, by a lost
  answer and by a doubled frame (AC 1, Q005).
- **S004-KEYBOARD**: a turn is played from the play page to the bot's reply with the
  keyboard alone (AC 1).
- **S005-HOT-SEAT**: one device plays both sides, turn after turn, to the end of a 1-point
  match (AC 1).
- **S006-AXE**: the game room has no axe violation in the states a person meets, and nor
  has the play page (AC 3).
- **S007-STACK**: `make e2e-stack` runs the suite against `compose.e2e.yaml` in the Linux
  image, keeps traces on failure, and leaves nothing running (AC 2).
- **S008-CI**: `e2e.yml` builds each image once, with its layers cached, and runs both
  suites on pull requests (AC 2; the first green run is the owner's to see, since no
  workflow is started from here).
- **S009-MANUAL**: the 5-point match against Random and the hot-seat game, played at
  `http://localhost:3000` after `make docker-up`, are recorded in the pull request (AC 4,
  the plan's section 3).

## Requirements Analysis

### Functional requirements

- **F001-SPECS**: one spec file per behaviour in `frontend/e2e/stack/`, each test starting
  its own guest in its own browser context, so tests share nothing and may run in any
  order and in parallel (Z302).
- **F002-DRIVER** (`e2e/support/game-room.ts`): a `GameRoom` that finds things by role and
  accessible name (TY740) and plays what the page offers: roll, pick up the first checker
  the board says `can move`, put it on the first place it says `highlighted`, choose the
  first route when asked, confirm, resign, accept. It never reads a position and never
  knows a rule (ADR-003).
- **F003-RELAY** (`e2e/support/match-socket.ts`): `MatchSocketRelay`, built on
  `page.routeWebSocket`, forwards every frame between the page and the real server, records
  it, and can drop the connection, lose the answer to the next command of a type, or send
  that command twice (Q005).
- **F004-KEYBOARD** (`e2e/support/keyboard.ts`): Tab to a control, the arrow keys over the
  board, Enter, and the room's shortcuts; the focus is read from its accessible name.
- **F005-CONFIG**: `playwright.stack.config.ts` with the four profiles of BG-17
  (`e2e/support/profiles.ts`, shared with `playwright.config.ts`), reduced motion, a
  trace kept for every failed test, no dev server, and `E2E_BASE_URL` for the origin.
- **F006-COMPOSE**: `compose.e2e.yaml`, laid over `compose.yaml`: an empty database per
  start, the app image tagged `:e2e`, no port on the host, and the runner `e2e`, which
  shares the app's network (Q001).
- **F007-MAKE**: `e2e-stack-build`, `e2e-stack` and `e2e-stack-run`, with the same
  conventions as `e2e-docker`; the report and traces leave the container as a tar stream;
  the stack is removed, volumes included, whatever the result.
- **F008-CI**: `e2e.yml` builds the app image with its layer cache, loads it beside the
  runner image, and runs `make e2e-stack-run` after the playground suite, even when that
  one failed; its report is uploaded with the other one on failure (Q009).
- **F009-DOCS**: the daily-workflow page, the setup page, the repository tour,
  `AGENTS.md`, `frontend/README.md` and the README say how to run the suite.

### Non-functional requirements

- **N001-ANY-DICE**: no test fails for a roll: each reads the legal moves the page offers
  (Q003, Q004). The dice are the server's secure random dice, as in production.
- **N002-PLAYGROUND-UNCHANGED**: the playground suite and its baselines run as before: its
  config ignores `e2e/stack/`, and `make e2e-docker` is green with the same baselines.
- **N003-NO-HOST-ACCESS**: nothing is mounted from this machine, nothing is privileged,
  the Docker socket is never used by a container. The runner is the only container with
  `ipc: host`, as the playground suite's `docker run --ipc=host` is.
- **N004-NO-EXTRA-PACKAGES**: no package is added.
- **N005-FAST**: reduced motion, and short games (Q006, Q007): a test takes seconds, the
  whole suite a few minutes.
- **N006-SHARED-MACHINE**: the Compose project, the app image and the runner image have
  names that a developer can change (`E2E_STACK_PROJECT`, `E2E_APP_IMAGE`, `E2E_IMAGE`),
  so two checkouts never share containers or tags.

## Technical Approach

- **Where it runs.** `docker compose -p <project> -f compose.yaml -f compose.e2e.yaml run
  --rm e2e`: Compose starts `db`, runs `migrate`, starts `app` and waits for its health
  check, then runs the browsers in `e2e`, whose network is the app's. The browsers open
  `http://localhost:8000`.
- **What plays.** `frontend/e2e/stack/*.spec.ts` over `e2e/support/{game-room,match-socket,
  keyboard}.ts`.
- **Reuse.** The runner is BG-17's image, the same tag and the same layers as `make
  e2e-image`; its Playwright version comes from `package.json` through the Makefile. The
  app image is BG-29's `server` stage.

### Related ADRs

- ADR-003 (the client walks the server's graph: the driver follows `can move` and
  `highlighted`), ADR-005 (`cmd_id`, duplicates, reconnect, one instance), ADR-007 (the
  board's overlay is the accessible layer the tests use), ADR-009 (PostgreSQL).

### Code Quality Considerations (Coding Standards IDs)

- **Y406-INTEGRATION-TESTS**: whole workflows, through the real server.
- **Z301-BRITTLE-TESTS**, **Z302-TEST-INTERDEPENDENCE**: tests assert what a person sees
  and what the protocol promises, never a position, a roll or the count of connections
  (React's strict mode opens one more in development); each test has its own guest.
- **TY603**: test names state the behaviour. **TY740**: role and name, not test ids.

## Detailed Component Design

- **C001-GAME-ROOM** (`game-room.ts`)
  - `startGame(page, { opponent?, points? })`: the play page's form, then the room.
  - Locators: `title`, `board`, `score`, `connection`, `lastMove`, `moves`, `rolls`,
    `passes`, `decision`, `dice`, `roll`, `confirm`, `movable`, `destinations`,
    `routeChoice`, `startNextGame`, `takeTheDouble`, `matchResult`, `playerCard(side)`,
    and `somethingToDo` / `nextStepOfThePlay` (whichever of roll, confirm, a movable
    checker, a choice, the start button or a double the page offers).
  - Actions: `untilPlayable`, `rollTheDice`, `makeThePlay` (**L001**), `confirmThePlay`,
    `playWhatWasRolled` (**L003**), `playATurn`, `rollForAPlay`, `untilRollIsOffered`,
    `startTheGame`, `resign(level)`, `acceptTheResignation`, `whoseTurn`.
  - **L001-MAKE-THE-PLAY**: until Confirm is enabled: if a choice of routes is open, press
    its first button; otherwise press the first checker named `, can move` and then the
    first place named `, highlighted`. A turn has at most 4 moves, so the loop stops after
    12 steps. Every step waits for what it needs, so no sleep and no timing assumption.
  - **L003-NO-MOVE-ROLLS**: a roll that allows no move (a checker on the bar against a
    closed board) passes the turn on the server: the log says `<side> cannot move.` and
    no play decision follows. After a roll the driver therefore waits for either a play
    to make or one more pass in the moves tab, and plays only in the first case; a test
    that needs a pending play (`rollForAPlay`) rolls again after the bot's reply.
- **C002-RELAY** (`match-socket.ts`)
  - `MatchSocketRelay.attach(page)` before the room opens; `frames`, `connections`,
    `framesOf(from, type)`, `answersTo(cmdId)`, `eventsOf(type)`.
  - `drop()`: closes the page's side with 1006 and the server's side, as a network failure
    would.
  - `loseTheAckOfTheNext(type)`: forwards the next command of that type, swallows the
    `ack` that carries its `cmd_id`, then drops the connection (**L002**).
  - `sendTheNextTwice(type)`: forwards the next command of that type twice in a row.
  - **L002-LOST-ACK**: the server has applied the command and sent its events, and the page
    never learns it: its client keeps the command pending, reconnects, says `hello`, and
    sends the pending command again, with the same `cmd_id` (BG-24).
- **C003-KEYBOARD** (`keyboard.ts`): `tabTo(page, locator)`, `focusBoardTarget(page,
  name)`, `moveACheckerByKeyboard(page)`, `playATurnByKeyboard(room)`; Alt+Tab on
  macOS WebKit (Q012).
- **C004-STACK-CONFIG** (`playwright.stack.config.ts`): `testDir: e2e/stack`, four
  workers and one retry in CI (the image sets `CI`), 120 s per test, `reducedMotion:
  "reduce"`, `trace: "retain-on-failure"`, reports in `stack-results/report` and traces in
  `stack-results/traces`.

## Testing Strategy

The product of this ticket is the tests. Their own verification:

- **E001**: `npm run e2e:stack` against `make docker-up`'s Vite (`E2E_BASE_URL=http://
  localhost:3000`), on every profile this machine runs.
- **E002**: `make e2e-stack` in the Linux image, the four profiles, against the production
  image with PostgreSQL.
- **E003**: mutation checks, once, by hand: the duplicate test fails when the server's
  answer is not `duplicate: true`; the reconnect test fails when the dice differ. (The
  plan records them.)
- **E004**: `make e2e-docker` is green with the unchanged baselines (N002).
- **Not tested here:** `e2e.yml` itself; no workflow is started from here.

## Risk Assessment

- **R001-FLAKY-GAMES**: a game has timing and chance. Mitigation: every wait is for a
  visible state, never a delay; no test depends on a roll; one retry in CI; traces are kept.
- **R002-EMULATION**: the runner is amd64, emulated on an Apple Silicon Mac, as the
  playground suite is. Mitigation: the same four workers; a test has 120 s.
- **R003-MINUTES**: the suite adds to a private repository's 2,000 monthly minutes.
  Mitigation: the app image is cached; the job's paths are the server's, the protocol's and the stack's files only (Q009).
- **R004-SHARED-TAGS**: another checkout building `backgammon-ai-app:e2e`. Mitigation:
  N006.

## Open Questions

### Q001-STACK-SHAPE
**Question:** How do the browsers reach the app, and how is the stack built?

**Decision:** `compose.e2e.yaml` is laid over `compose.yaml` (BG-29's hand-off, `-f
compose.yaml -f compose.e2e.yaml`, never the development override). It adds the runner
`e2e`, a one-off service (`profiles: [e2e]`, started by `run`) from BG-17's image with
`network_mode: service:app`: it shares the app's network, so the browsers open
`http://localhost:8000`.

**Rationale:** `localhost` is a secure context in every engine (a host such as `app` is
not: Web Crypto's `randomUUID`, service workers and `Secure` cookies behave differently),
`compose.yaml` already admits that origin in `BG_ALLOWED_ORIGINS`, and the session cookie
works over plain HTTP in WebKit too. No port opens on the host, so nothing collides with
`make docker-up` or another checkout. Laying a file over `compose.yaml` keeps the
hardening and the migration job in one place.

**Impact:** needs Docker Compose 2.24.4 or later (the `!reset` tag, which drops the app's
published port); the file says so. The runner and the app run together only while `run`
lasts. `check-yaml` needed `--unsafe` to read the tag (Q014).

### Q002-IMAGES
**Question:** Which images, and how many builds?

**Decision:** two builds, each once: the app, `Dockerfile`'s `server` stage, tagged
`backgammon-ai-app:e2e` (`E2E_APP_IMAGE`); the runner, `frontend/e2e/Dockerfile`, tagged as
`make e2e-image` does (`E2E_IMAGE`), so the playground suite and this one share it.
Locally, `make e2e-stack` builds both through Compose (cached by the daemon); in CI,
`docker/build-push-action` builds them with the GitHub cache and loads them, and
`make e2e-stack-run` finds them.

**Rationale:** the `:e2e` tag never replaces `:local` (`COMPOSE_FILE=compose.yaml make
docker-up`) or `:dev`; the runner needs no second image.

**Impact:** `make e2e-image-tag` prints `app_tag` beside `version` and `tag`, so the
workflow has no copy of a tag.

### Q003-DICE
**Question:** Seeded dice, or any dice?

**Decision:** any dice, the server's secure random dice. Nothing in the stack seeds
them; `compose.e2e.yaml` sets no dice variable.

**Rationale:** the specs read what the page offers (`can move`, `highlighted`), as the
ticket asks, and the product's own dice are what ships. A seeded source would need a
setting that must never reach production, for no behaviour the specs need.

**Impact:** a spec may meet a roll with no legal move, a double, a hit, a bear-off or a
choice of routes: the driver handles each by reading the page (L001, L003). The first
manual run of the 5-point match, 54 seconds in, met a roll that allowed no move and a
driver that waited for a play; the first run of the Linux image met a choice of routes
beside movable checkers. Both are in the driver now.

### Q004-DRIVER
**Question:** How does a test play a turn without knowing the roll?

**Decision:** L001: the first movable checker, the first highlighted place, the first
route; confirm when it is enabled. Names come from the board's overlay (`, can move`,
`, highlighted`), which BG-27 made part of the accessible interface.

**Rationale:** the graph guarantees that every offered step leads to a complete play, so
the first offer always works; the tests exercise the real input, not a shortcut.

**Impact:** the names are the contract: renaming them in the overlay fails these tests,
as it would fail a screen-reader user.

### Q005-DUPLICATE
**Question:** How does the duplicate-command spec resend a frame with the same `cmd_id`?

**Decision:** through `page.routeWebSocket` (`MatchSocketRelay`), which puts a relay
between the page's own socket and the real server and changes nothing but two things, in
two tests:
- **a lost answer**: the relay forwards `roll`, swallows its `ack` and drops the
  connection. The page's client, which keeps a command until it is answered, reconnects
  and sends the same frame again, as BG-24 specifies. The server answers `duplicate: true`;
- **a doubled frame**: the relay sends the page's `roll` to the server twice in a row on one
  connection.

Both assert the same three things: the second answer is `ack` with `duplicate: true`, the
first `duplicate: false`; the match's log holds one `dice_rolled` per command id; the
moves tab lists as many rolls. The command is `roll`, which needs no knowledge of the
position.

**Rationale:** the lost answer is the real reason a duplicate exists (a retry after a
reconnect) and goes through the product's own client; the doubled frame is the plain
protocol case and does not depend on reconnection timing. A second WebSocket opened from
the test would bypass the page's client and prove less. No server hook or test-only
endpoint is needed.

**Impact:** the relay needs `routeWebSocket` (Playwright 1.48 and later, on every engine).
The page's close code is 1006, a network failure; the client's policy for it is a retry
after a backoff (BG-26), about half a second.

### Q006-REDUCED-MOTION
**Question:** Animations and sound?

**Decision:** the config sets `reducedMotion: "reduce"`, which the animation queue
reads (BG-28), so events play at once; sound needs no setting (the audio context stays
locked until a gesture, and the specs never listen). Traces are kept for failures only.

**Rationale:** the ticket's note: speed and stability.

**Impact:** the animated path is BG-28's own tests', not this suite's.

### Q007-SHORT-GAMES
**Question:** Do the specs play a game to its end?

**Decision:** no. They play a few turns, then resign, which ends a game on both sides of
the board: against Random the bot accepts a resignation worth as much as it could still win
(ADR-012: a backgammon, with the sides in contact, is that much; any level in a
1-point match), and in hot-seat the other side accepts. The whole 5-point match is the
manual acceptance run (S009).

**Rationale:** a game takes 60 turns or more; four browsers at a time, in an emulated
image, would make the suite long and flaky, for no protocol case that a few turns and a
resignation do not reach (rolls, plays, bot replies, scoring, the next game, the match
result).

**Impact:** bear-off and gammon scoring are the engine's tests' and the manual run's.

### Q008-EMPTY-DATABASE
**Question:** How does each run start from an empty database?

**Decision:** `db` keeps its data on a `tmpfs` (Compose merges `volumes` by mount path, so
it replaces `compose.yaml`'s named volume), and `down --volumes` runs whatever the
result.

**Rationale:** BG-29 Q001: BG-37 needs it, and it makes the suite faster.

**Impact:** nothing survives a stack restart, which no test needs.

### Q009-CI
**Question:** How does `e2e.yml` run the stack suite?

**Decision:** the `browser-suite` job gains two steps and nothing else:
- a `docker/build-push-action` step for the app image (`Dockerfile`, target `server`, `load:
  true`, the GitHub cache `scope=app-image`, `ignore-error`), after the runner image's;
- `make e2e-stack-run`, after the playground suite, with `!cancelled()` so that it runs
  even when the playground suite failed, and not for the `baselines` task.

The report uploads gain `frontend/stack-results`. The `paths` filter gains the code
browsers talk to and the stack's files: `backend/server/src/**`, `backend/protocol/src/**`,
`Dockerfile`, `.dockerignore`, `compose.yaml` and `compose.e2e.yaml`; the job's timeout
goes from 45 to 60 minutes. Expected duration: about 15 to 35 minutes
(10 to 25 before).

**Rationale:** the ticket asks for it on pull requests, and a change to the server
alone is as likely to break a game as one to the frontend. The playground suite runs
there too then, though it cannot be affected; splitting it by path would need a second
job, which the owner asked to avoid.

**Impact:** a pull request that changes the server's or the protocol's code now costs
the whole job, 15 to 35 minutes of the 2,000 a month. The first draft also listed the
engine, the AI packages, `pyproject.toml` and `uv.lock`; review narrowed it (2026-12-24)
to save minutes, leaving those to their unit and property tests and to the nightly run.

### Q010-OWN-CONFIG
**Question:** One Playwright config or two?

**Decision:** two. `playwright.stack.config.ts` (no dev server, the production origin, long
timeouts, its own output folder) and the playground's, which now ignores `e2e/stack/`.
The projects are shared in `e2e/support/profiles.ts`. `E2E_BASE_URL` points the stack
suite at any running app: `npm --prefix frontend run e2e:stack`.

**Rationale:** the two suites have different servers, outputs and timeouts; a project
cannot own a different `webServer`. Sharing the profiles keeps "iPhone 13" one definition.

**Impact:** `frontend/stack-results/` is git-ignored, linted and docker-ignored like
`playwright-report`.

### Q011-AXE-STATES
**Question:** Which states does axe scan?

**Decision:** with the playground suite's rules (BG-17 Q013, none disabled, nothing
excluded): the room at the start, with a play pending, with a checker picked up, with the
resign levels open, with the shortcut list open, and after the match ended; and the play
page. The default light theme; BG-17 scans the presets.

**Rationale:** each state shows elements the others do not (live regions, a disclosure,
the destinations, the result).

**Impact:** none.

### Q012-MACOS-WEBKIT-TAB
**Question:** WebKit on macOS does not Tab to buttons.

**Decision:** the keyboard helper presses Alt+Tab there, as Safari users do; on Linux,
where CI and the image run, Tab.

**Rationale:** the suite must also run on a developer's Mac against `make docker-up`.

**Impact:** none for CI.

### Q013-MANUAL-RUN
**Question:** How is the manual acceptance run driven?

**Decision:** a Playwright script in headless Chromium, run once from outside the
repository's tree, that reuses the driver (`GameRoom`): `make docker-up`, a 5-point match
against Random played turn by turn to the end at `http://localhost:3000`, and a hot-seat
game to the end. It records the final score, the number of games and the time. The
transcript is in the plan.

**Rationale:** the ticket asks for the record, not for a test; the driver already plays.

**Impact:** none on the repository.

### Q014-PRE-COMMIT
**Question:** `pre-commit`'s `check-yaml` cannot read Compose's `!reset` tag.

**Decision:** the hook runs `check-yaml --unsafe`, which parses the syntax without building
objects, so custom tags are accepted. Nothing else about the hook changes; CI does not run
`pre-commit`.

**Rationale:** the overlay (Q001) must drop the app's published port, and Compose has no
other way to remove an entry of a list that it appends to. The alternative, a standalone
`compose.e2e.yaml`, would copy the hardening of `compose.yaml` and could drift from it.

**Impact:** a one-line change to `.pre-commit-config.yaml`, for the owner to confirm.
