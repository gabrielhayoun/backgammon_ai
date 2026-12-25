# Spec: M3 end-to-end tests and acceptance runs

**File:** `.knowledge/artifacts/tickets/BG-46/spec.md`
**Task ID:** BG-46
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `test/BG-46-m3-acceptance-e2e`, uncommitted; Q001, Q007
and Q009 are worth the owner's confirmation)

---

## Overview

- **Summary.** Prove M3's journeys in real browsers against the production image with
  PostgreSQL, and put the evidence for the milestone's four done-when criteria in one
  place (the last section of this spec):
  - three new specs in the stack suite (`frontend/e2e/stack/`), on Chromium, Firefox,
    WebKit and the iPhone profile:
    - `persistence.spec.ts`: a guest plays a match, changes the theme, reloads, and still
      has the match in its history and the theme on the board (UAT-17); a second browser
      context starts as a new guest with an empty history and the default theme (ADR-010);
    - `replay.spec.ts`: a finished match is replayed event by event to its final position,
      which is the snapshot (UAT-18), and the keyboard and the address reach any moment;
    - four new tests in `accessibility.spec.ts`: axe on the settings, the theme editor,
      the history and the replay;
  - two support modules for them (`e2e/support/matches.ts`, `e2e/support/replay.ts`);
  - a fix to BG-30's driver that the manual 5-point match found (`confirmThePlay`, Q010);
  - the decision on the restart (UAT-15): a recorded manual run, not a spec (Q001);
  - the manual runs, recorded in the plan: `docker compose restart app` in the middle of a
    5-point match, the theme across reloads, a replay checked against its snapshot.
- **Problem.** BG-30's suite plays the platform up to M2. M3 added what a guest keeps (its
  matches in PostgreSQL, its theme in its browser) and what it can do with it (history,
  replay, settings); each has component and API tests, but nothing yet proves the journey
  through the real server in a real browser, or that the pieces meet: a cookie that
  identifies the guest, a history read from the database, a theme read from `localStorage`,
  a replay drawn by the same board as the room.
- **Goals.**
  - Every acceptance criterion is a test that fails when the behaviour breaks, on the four
    profiles, whatever the dice (BG-30 Q003).
  - The evidence for "a restart resumes", "a replay matches the snapshot", "1-ply beats
    0-ply" and "an SDK bot finishes a match" is findable from one section.

## Success Criteria

- **S001-UAT-17**: after a reload, a guest still has its match in its history and its theme
  on the board (AC 1).
- **S002-NEW-GUEST**: a second browser context is a new guest: an empty history, the
  default theme, and no right to open the first guest's replay (AC 1, ADR-010).
- **S003-UAT-18**: a finished match is replayed from its first event to its last; the last
  shows the position, the score and the winner that the server's snapshot gives (AC 1).
- **S004-UAT-15**: the restart is covered by a recorded run (Q001), BG-36's tests and BG-30's
  reload spec (AC 2).
- **S005-AXE**: axe reports no violation on the settings, the theme editor, the history
  (empty and with a match) and the replay (at the start, at a later event with the shortcut
  list open, and at the end) (AC 3).
- **S006-CI**: the new specs run in `e2e.yml`'s stack step, with no change to the workflow
  (AC 4; the first green run on GitHub is the owner's to see).
- **S007-EVIDENCE**: one section cites, for each of M3's four done-when criteria, the tests
  and the runs that prove it (AC 5).

## Requirements Analysis

### Functional requirements

- **F001-PERSISTENCE-SPEC** (`persistence.spec.ts`)
  - **a guest keeps its match and its theme**: play a match to its end, check the board
    wears the default theme, choose Midnight on the settings page (the header's link, no
    reload), reload, check the choice, open the history (header link), check one row, reload
    it, check the row, open the match's room from its address and check the board's bed
    colour is Midnight's, not the default's.
  - **a second browser starts as a new guest**: the first guest plays a match and chooses
    Midnight; a second context opens `/history` (empty, with the note that the history
    belongs to this browser), `/settings` ("Match my system" checked, the default theme's
    variables) and the first guest's replay (refused, "This match was not played in this
    browser."); the first guest still has its history.
- **F002-REPLAY-SPEC** (`replay.spec.ts`)
  - **a finished match is replayed to its final position**: after three turns and a
    resignation, the viewer opens at event 1 with the set-up, steps with "Next event" to the
    last, and shows what the room showed (board, score), which the server drew from the
    snapshot; then the API says the same (Q004).
  - **the keyboard and the address**: End and Home jump to the ends, Right moves one event,
    the address holds `?frame=N`, and a page opened from it shows the same event.
- **F003-AXE**: the settings page and the theme editor; the history empty and with a match;
  the replay at the first event, at the third with "Keyboard shortcuts" open, and at the
  end; with the rules of BG-17 Q013 (none disabled, nothing excluded), in the default theme.
- **F004-SUPPORT**: `matches.ts` (`playAMatchToItsEnd`, `matchIdOf`, `openFromHeader`,
  `boardAsRead`, `boardBedColour`, `asComputedColour`) and `replay.ts` (`ReplayViewer`,
  `historyRows`, `openTheNewestReplay`), over BG-30's `GameRoom`; role and name only
  (TY740), no rule (ADR-003).
- **F005-DOCS**: the daily-workflow page ("The stack suite"), the frontend README's e2e
  section, the repository tour, and `AGENTS.md`'s testing line say what the suite covers
  and how to run it.
- **F006-DRIVER** (`e2e/support/game-room.ts`): `confirmThePlay` waits for the server to
  take the play, whether or not the Confirm button leaves the page (Q010).

### Non-functional requirements

- **N001-ANY-DICE**: no test assumes a roll. The match always ends by a resignation of the
  game, which the Random bot accepts (BG-30 Q007); how many events it has is read from the
  page.
- **N002-INDEPENDENT**: every test has its own guest in its own context (Z302); the one that
  needs a second guest opens a second context inside itself.
- **N003-NO-WORKFLOW-CHANGE**: `.github/` is untouched; the stack suite already runs in
  `e2e.yml`, and `frontend/` is in its paths.
- **N004-NO-PACKAGE**: nothing is added to `package.json`, `pyproject.toml` or a lockfile.
- **N005-FAST**: reduced motion, 1-point matches, three turns at most; the new tests take
  10 to 30 seconds each natively, and the suite stays a few minutes.

## Technical Approach

- **Where they run.** The same place as BG-30's: `make e2e-stack` (the runner in the Linux
  image against `compose.e2e.yaml`), or `E2E_BASE_URL=http://localhost:3000 npm --prefix
  frontend run e2e:stack` against `make docker-up`.
- **A finished match.** `playAMatchToItsEnd` starts a 1-point match against Random, plays
  the turns it is told to with the driver's `playATurn`, and resigns a single game: the bot
  accepts, and wins the match 1 to 0. The room is then over, the history has one row, and
  the replay has a handful of events (the match, the game, the opening roll, the turns, the
  resignation, the result).
- **The second guest.** `browser.newContext()` inside a Playwright test takes the project's
  `use` options (base URL, device, reduced motion, colour scheme: Q002), so a second
  context is a second browser on the same profile, with its own cookies and storage.

### Related ADRs

- ADR-003 (the page shows the server's views, and so do the tests), ADR-007 (the board's
  overlay is what the tests read), ADR-008 (the theme's variables), ADR-010 (guests only:
  the history is the cookie's, the preferences the browser's), ADR-009 (PostgreSQL).

### Code Quality Considerations (Coding Standards IDs)

- **Y406-INTEGRATION-TESTS**: whole journeys, through the real server and database.
- **Z301-BRITTLE-TESTS**, **Z302-TEST-INTERDEPENDENCE**: what a person sees, never a roll
  or a count of connections; a guest per test.
- **TY603**: names say the behaviour. **TY740**: role and name; the two exceptions are
  named in Q005 (a computed colour) and Q004 (the API's JSON).

## Detailed Component Design

- **C001-MATCHES** (`e2e/support/matches.ts`)
  - `playAMatchToItsEnd(page, { turns? })`: `startGame(page, { points: 1 })`, `turns` times
    `playATurn` (two by default), `untilRollIsOffered`, `resign("single game")`, and waits
    for "Black won the match, 1 to 0."; returns `{ room, matchId }`.
  - `openFromHeader(page, "History" | "Settings")`: the main navigation's link, then the
    page's heading.
  - `boardAsRead(board)`: the board's accessible tree (`ariaSnapshot`) without its first
    line, which holds the board's own name ("Backgammon board" in the room, "Replay board"
    in the viewer): the position as a screen reader reads it.
  - `boardBedColour(page)`, `asComputedColour(hex)`: Q005.
- **C002-REPLAY** (`e2e/support/replay.ts`): `ReplayViewer` (`title`, `board`, `score`,
  `announcement`, `scrubber`, `events`, `button(name)`, `untilShown`, `place`, `step`),
  `historyRows(page)`, `openTheNewestReplay(page)` (the History link, then the first row's
  "Replay the …" link).
- **C003-SPECS**: as F001 to F003.

## Testing Strategy

The product of this ticket is the tests, and the recorded runs. Their own verification:

- **E001**: the new specs and the axe tests, on every profile this machine runs, against
  `make docker-up` (Chromium, WebKit and the iPhone profile; Firefox does not start on this
  macOS).
- **E002**: `make e2e-stack`, the whole stack suite, in the Linux image, the four profiles.
- **E003**: mutation checks, once, by hand (the plan records them): the persistence test
  fails when the stored preferences are cleared before the reload, and when the guest's
  cookies are cleared before the history's reload; the replay test fails when the snapshot
  is compared with the frame before the last.
- **E004**: the manual runs (the plan's section 3).
- **Not tested here:** `e2e.yml` itself; no workflow is started from here.

## Risk Assessment

- **R001-GUEST-LIMIT**: BG-52 limits guest creation to 120 an hour per client address; the
  suite makes about 72 now (44 before). Mitigation: Q007.
- **R002-LONGER-SUITE**: 32 more tests on four profiles. Mitigation: 1-point matches and at
  most three turns; measured in the plan.
- **R003-ARIA-SNAPSHOT-ENGINES**: `ariaSnapshot` text could differ between engines. It is
  only compared between two boards in the same browser, never to a literal.

## Open Questions

### Q001-NO-RESTART-SPEC
**Question:** Can a spec restart the app mid-match reliably (UAT-15)?

**Decision:** no; the recorded manual run covers it, with BG-36's tests and BG-30's reload
spec.

**Rationale:** two reasons, either enough.
- A spec would need the Docker socket in the runner, and none may be mounted (BG-30 N003).
- The runner shares the app container's network (`network_mode: service:app`, BG-30 Q001):
  when that container restarts, Docker gives it a new network namespace, and the runner,
  which joined the old one, is left with a loopback and no route, so the browsers lose the
  app and the test cannot go on (checked here with two throwaway containers: after `docker
  restart`, the joined container showed `lo` and no `eth0`). Any restart from the
  runner's side would end the run it is part of.

What is covered, in pieces:
- BG-36's `backend/server/tests/test_restart.py` stops the wired application over PostgreSQL
  twice, while the guest must play the dice she rolled and while the bot must play its own,
  and shows that a second server over the same database has the same position, dice and log,
  resumes the bot, and draws new dice only for new rolls;
- BG-37's recorded run of `docker compose restart app` (its plan's implementation log):
  the same match, log and dice, and a resent command answered `duplicate: true`;
- BG-30's `reconnect.spec.ts`: in the four browsers, a dropped connection and a reloaded
  page resume with the same dice and the same legal moves;
- the manual run of this ticket puts them together: a real restart, a real browser.

**Impact:** UAT-15's browser-level restart is not part of CI. If the stack ever gets a
runner outside the app's network namespace and a way to restart it that is not the Docker
socket, the manual run becomes a spec.

### Q002-SECOND-CONTEXT
**Question:** How does a test make a second browser?

**Decision:** `browser.newContext()` inside the test; the project's `use` options (base URL,
device, colour scheme, reduced motion) apply to it, as the same fixtures set Playwright's
defaults for every context a test creates. The context is closed in a `finally`.

**Rationale:** it has its own cookies and `localStorage`, which is what "another browser"
means to ADR-010, and it needs no second project. The iPhone profile's second context is an
iPhone too.

**Impact:** the test uses relative addresses in the second context, which would fail
loudly if the options did not apply.

### Q003-ONE-POINT-MATCHES
**Question:** Which matches do the specs finish?

**Decision:** matches of 1 point, ended by resigning a single game after zero to three
turns (BG-30 Q007). The 5-point match, with its games and its Crawford game, is the manual
run's.

**Rationale:** a whole match takes minutes and four browsers at a time; the history, the
theme and the replay need a finished match, not a long one.

**Impact:** the replay has one game, so the game-stepping controls have nothing to jump
between; the manual run's 5-point match has several, and BG-45's component tests cover the
navigation.

### Q004-SNAPSHOT-WITHOUT-RULES
**Question:** How does a test check "the last frame is the snapshot" without working out a
position?

**Decision:** three comparisons, none of which reads a rule:
- the viewer's board at the last event, read as a screen reader reads it (`boardAsRead`),
  equals the game room's board of the same match, which the room drew from the snapshot
  (`GET /api/v1/matches/{id}`); the board at the first event does not equal it;
- the viewer's score line equals the room's;
- the API says it too: the `state` of the replay's last frame (`GET /api/v1/matches/{id}/
  replay?limit=500`) deep-equals the snapshot's `state`, the replay has as many frames as
  the snapshot's `seq`, and one page held them all. This is BG-44's gate, seen from the
  guest's own session through the real server and PostgreSQL.

**Rationale:** the first two prove that the page draws the same thing from two routes
(the replay's frames and the room's snapshot); the third proves that the data under them
agree. Computing the expected board from the snapshot's arrays would copy the board's
naming and the position encoding into the test.

**Impact:** the one raw read of the API in the suite; it uses `page.request`, which shares
the page's cookies.

### Q005-THEME-ON-THE-BOARD
**Question:** How does a test show that the theme is "on the board"?

**Decision:** the board's drawing is decorative (ADR-007), so the test reads the one thing a
person sees of the theme there: the computed `fill` of the board's bed (`svg .fill-board-bed`)
and compares it with the colour of the preset's `board.bed`, taken from the domain's own
data (`THEME_PRESETS`, `defaultThemePreset`), written as `rgb(r, g, b)`. The page's theme
variables are read by BG-43's helper (`pageThemeVariable`).

**Rationale:** it fails if the stored choice is not applied to the board, not only to the
page; and a preset that is retuned does not break it, as no literal colour is in the test.

**Impact:** a class name (`fill-board-bed`) is the test's one hook into the drawing; the
board's component tests own that class too.

### Q006-AXE-IN-THE-STACK
**Question:** BG-43 already scans the settings and the editor on the dev server; why again?

**Decision:** the four pages are scanned in the stack suite too, on the production build
that the server serves, in the four profiles, and the history and the replay in the states
a person meets.

**Rationale:** the ticket asks for axe on these pages in the milestone's acceptance run,
against the stack; a production bundle differs from Vite's dev build (CSS ordering, the
React Compiler), and the scans are cheap.

**Impact:** four more tests; the playground suite is unchanged.

### Q007-GUEST-LIMIT
**Question:** BG-52 limits a client address to 120 new guests an hour. Does the suite stay
under it?

**Decision:** the stack raises it: `compose.e2e.yaml` sets `BG_GUEST_SESSIONS_PER_HOUR` to
1,000 on the app. The setting exists for this (BG-52 Q008).

**Rationale:** every test is a new guest from the runner's one address; BG-46 takes the
count from 44 to about 72, a retry counts again, and later tickets add more. A suite that
fails because it has grown is not testing the platform. The limit itself is BG-52's, and
tested there (`test_api_limits.py`, `test_rate_limiter.py`).

**Impact:** one line and a comment in `compose.e2e.yaml`; the production file is untouched.

### Q008-EVIDENCE-PAGE
**Question:** Where does the evidence live?

**Decision:** in the last section of this spec, "M3 acceptance evidence", which the pull
request links; the manual runs' transcripts are in the plan (section 3).

**Rationale:** a ticket's spec and plan are where BG-30 and BG-37 keep their records; a page
in the knowledge base would be mirrored into the docs site, and a record of one run does
not belong there.

**Impact:** none on the build.

### Q009-MANUAL-RUNS
**Question:** How are the manual runs driven?

**Decision:** as BG-30 Q013: two Playwright scripts outside the repository's tree, importing
the driver and the new support modules, against `make docker-up`'s Vite at
`http://localhost:3000` with animations on, in a project of their own (`bg46dev`). One does
the restart (it calls `docker compose restart app` from the script, on the host); the other
plays a whole 5-point match, changes the theme, reloads, reopens the browser with the same
cookies and storage, and replays the match against the snapshot, by mouse and by keyboard.
Their log and screenshots are in the session's scratchpad.

**Rationale:** the ticket asks for the record, not a test; the driver already plays.

**Impact:** none on the repository.

### Q010-CONFIRM-DRIVER
**Question:** BG-30's plan recorded one stall of its manual 5-point match as unexplained.
Does it matter here?

**Decision:** it is explained and fixed. `GameRoom.confirmThePlay` waited for the Confirm
button to leave the page, but when a game ends (by the confirmed play or by the bot's reply)
and the guest opens the next one, the next decision is a play again and the button, disabled
until a move is made, never leaves. The driver now waits until the play is taken: the button
is gone, or it can no longer be pressed and the play is in the moves tab. Two runs of the
whole match stopped on it before the fix, and the third passed (the plan, section 5).

**Rationale:** a driver that fails on a legal state of the game fails tests for a reason
that is not the product's; the manual run existed to find exactly this. No spec of the suite
plays that far, so none had met it.

**Impact:** every stack spec uses `confirmThePlay`: the whole suite ran with the change, 76
tests on four profiles, green.

## M3 acceptance evidence

The pull request cites this section. M3's done-when (EPIC-03): a restart mid-match
resumes; a replay matches the snapshot; 1-ply beats 0-ply; an SDK bot finishes a match with
a token the operator issued.

| Done-when criterion | Proof | Where |
|---|---|---|
| A restart mid-match resumes, without re-rolling | The application stops over PostgreSQL while the guest, and while the bot, must play: a second server has the same position, dice and log, resumes the bot and rolls only new dice | `backend/server/tests/test_restart.py` (BG-36) |
| | `docker compose restart app` keeps the match byte for byte, and a resent command is answered `duplicate: true` | The recorded run in BG-37's plan (`.knowledge/artifacts/tickets/BG-37/plan.md`, implementation log) |
| | A dropped connection and a reloaded page resume with the same dice and legal moves, in four browsers | `frontend/e2e/stack/reconnect.spec.ts` (BG-30) |
| | A real restart in a real browser: the board resyncs with the same dice, the same legal moves and the same snapshot body, and the match goes on | The manual run, `.knowledge/artifacts/tickets/BG-46/plan.md`, section 3 |
| A replay matches the snapshot | The last frame of a replay is the stored snapshot, on both stores, over drawn matches (a property) and over matches that end in resignations and refusals | `backend/server/tests/test_replay_gate.py` (BG-44) |
| | At the last frame, the viewer's board equals the match's snapshot, in a component test over a recorded full match | `frontend/src/features/replay/ReplayPage.test.tsx` (BG-45, I004) |
| | In four browsers, against the production image with PostgreSQL: the replay stepped to its end shows the room's board and score, and the API's last frame is the snapshot | `frontend/e2e/stack/replay.spec.ts` (BG-46); the manual 5-point match, plan section 3 |
| 1-ply beats 0-ply | `uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate`: 54.1% wins, +0.082 points per game, 95% interval +0.011 to +0.153, so above zero | BG-47's pull request (#50); `.knowledge/03-ai/08-search.md`, "The gate" |
| An SDK bot finishes a match with an operator's token | BG-51's tests against a real server, and its manual run | `sdk/python/tests/test_real_server.py` (BG-51; on `ft/BG-51-python-bot-sdk`, to cite once it is on `main`) and BG-51's pull request |

And what this ticket adds to M3's browser coverage: a guest keeps its match and its theme
across a reload (UAT-17), a second browser is a new guest (ADR-010), axe is clean on the
settings, the theme editor, the history and the replay, all in `frontend/e2e/stack/` on
Chromium, Firefox, WebKit and the iPhone profile.
