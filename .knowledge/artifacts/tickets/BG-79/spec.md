# Spec: README hero: a demo recorded by Playwright, and a strip of the themes

**File:** `.knowledge/artifacts/tickets/BG-79/spec.md`
**Task ID:** BG-79
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `doc/BG-79-readme-hero`, uncommitted; Q001, Q002, Q005 and Q006
deviate from the ticket and are worth the owner's confirmation)

---

## Overview

- **Summary.** Finish the README (FR-507, US-31) with two images that the product itself makes, and
  rewrite it around them:
  - **`docs/assets/readme-demo.webp`**: an animated WebP of 27 seconds, a scripted guest in the real
    app (the landing page, a match against TD-Gammon with a hit and a double, its commentary, a theme,
    a watched arena match, a replay with its chart);
  - **`docs/assets/readme-themes.png`**: one position in the six presets, three by two;
  - **`make readme-assets`**: makes both again, natively, in about a minute, never in `make check`,
    `make e2e` or a workflow;
  - **the README**: the hero, a pitch, a quick start checked as written, a feature tour with the
    strip, "Claude against TD-Gammon", the architecture, the layout, the choices linked to their
    ADRs, the engineering practices, the documentation, running and deploying, and the credits.
- **Problem.** The README was the M0 skeleton with a status line, a "planned" label on every feature
  and badges for workflows that are switched off. A visitor judges the project in its first screen.
- **Goals.** An animation that reruns when the product changes, small enough for the repository, the
  same every time; a README whose every claim is true of the code; nothing installed globally.

## Success Criteria

- **S001-DEMO**: the animation shows the six steps in order, in the real app, in at most 30 seconds,
  under 500 KB (the pre-commit hook's limit), and a second run shows the same pictures (the bytes can
  differ by a few pixels of anti-aliasing, Q012).
- **S002-STRIP**: one position in all six presets, in one image of at most 500 KB.
- **S003-ONE-TARGET**: `make readme-assets` regenerates both; `ARGS` runs one step.
- **S004-README**: no status line, no "planned", no M0 wording; badges that are true today; the
  sections of the ticket; every number taken from the page it comes from.
- **S005-QUICK-START**: the native commands were run as written (with the port changed, Q008); the
  Docker commands are marked as not run (Docker is off).
- **S006-QUALITY**: `make check`, `make docs` and `pre-commit` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-SERVER** (`backend/server/scripts/serve_demo.py`): the real application
  (`build_application`, `create_app`), in memory, with seeded dice (`--seed`), a guest id that is the
  same on every run (`Guest 7F31`), a clock that starts on 26 December 2026 and runs on, and the keys
  of the paid models and the database removed from its settings.
- **F002-DEMO-SPEC** (`frontend/e2e/readme/demo.spec.ts`): plays the guest and takes 15 screenshots
  of a fixed window of the page (`support.ts`: `FrameRecorder`), with a manifest (`frames.json`: file,
  step, caption, duration).
- **F003-STRIP-SPEC** (`frontend/e2e/readme/themes.spec.ts`): draws the playground's `on-the-bar`
  fixture in each preset and writes a screenshot of the board and a manifest.
- **F004-COMPOSE** (`docs/assets/compose.py`, Pillow): scales each screenshot to 720 px, adds a caption
  band with its words and the six steps, writes the animated WebP; composes the strip with each
  preset's name; refuses a demo over 30 seconds and any file over 500 KB.
- **F005-RUNNER** (`frontend/scripts/readme-assets.ts`, `make readme-assets`, `npm run
  readme-assets`): builds, starts the app on 8179 and the Vite dev server on 3179, runs the specs
  (`playwright.readme.config.ts`), stops both, composes. Steps by argument: `demo`, `themes`,
  `compose`. `README_SEED`, `README_PORT`, `README_DEV_PORT`.
- **F006-README** (`README.md`): see S004.
- **F007-DOCS**: `frontend/README.md` ("README assets"), `AGENTS.md`, the daily workflow's command
  table, the Makefile's help.

**Non-Functional Requirements**

- **N001-NO-DOCKER**: nothing here needs Docker, a video encoder or a global tool; one dev dependency,
  Pillow 13.0.0 (uploaded 2026-10-16, over two weeks old).
- **N002-DETERMINISTIC**: same code, same pictures (S001, Q012). What could vary is fixed: the dice, the guest,
  the clock, the bots (the network at 0 plies has no time limit to hit), the guest's moves (the first
  the page offers), the hero's timers (the test's clock), the arena (pictures at event counts).
- **N003-NO-PAID-MODEL**: the demo plays a free built-in bot; Claude is described, never shown live;
  the demo server drops every key from its settings.
- **N004-PORTS**: 8179 and 3179, never 8000 or 3000.
- **N005-LAYERS**: the new scripts and specs sit outside `frontend/src`; the Python script is in
  `backend/server/scripts/` with the others and is typed and linted like them.

**Edge Cases**

- **E001-NO-HIT**: a seed whose bot does not hit the guest in its first eight turns fails the spec
  with a message; a new seed is chosen by running it (Q003).
- **E002-DOUBLE-DROPPED**: the spec waits for "Black takes the double.", so a bot that drops fails it
  instead of captioning a falsehood.
- **E003-SIZE**: a longer demo or a higher quality fails `compose.py` over 500 KB, not the commit hook.

**Out of Scope**

- A real video, a release, the docs site (not published, ADR-015); a live demo link (ADR-016); any
  change under `.github/`, to the ADRs or to the operations pages (BG-80).

## Technical Approach

- **Screenshots, not a recording.** The pictures are taken by Playwright in Chromium at fixed steps
  and composed afterwards, so the animation is a function of the pictures and a second run is the same.
- **A fixed window.** The browser is 1200 by 2600 pixels, taller than any page, and a picture is the
  864 by 700 window of the page that an element places (`from`, `above`): what a visitor sees after
  scrolling to it. The page's column is 848 pixels wide.
- **The hero's clock is the test's.** `page.clock` is installed, paused and run for 20 seconds, so that
  the landing page's second picture is the same position every time; it is then resumed.
- **The arena at event counts.** The server paces each decision at 0.6 s; a picture is taken when the
  moves list holds 4, 14 and 26 events, a margin of a second to the next one.
- **The strip from the playground.** The board playground (`/dev/playground`) of the Vite dev server
  draws any fixture in any preset: the same page the visual baselines use.

### Related ADRs

ADR-003 (the client walks the server's graph: the guest reads what the page offers), ADR-008 (the six
presets), ADR-010 (guests), ADR-015 (the docs are not published), ADR-016 (the deployment wording).

### Code Quality Considerations (Coding Standards IDs)

- **Y304**, **Y313**: the README states what is true and links the page it comes from. **Z301**: no
  mock; the demo plays the real server. **TY740**: the specs find everything by role and name.

## Detailed Component Design

- **C001-SERVE-DEMO** (`serve_demo.py`): `DemoClock`, `DemoIds` (a guest's id `guest-7f31`, a match id
  that counts; sessions, tokens and commands stay random), `main`. It stops when its standard input
  closes. `backend/server/tests/test_serve_demo.py` tests the ids, the clock and the keys.
- **C002-SPECS** (`frontend/e2e/readme/`): `support.ts` (`DEMO_VIEWPORT`, `PICTURE`,
  `FrameRecorder`), `demo.spec.ts`, `themes.spec.ts`; `playwright.readme.config.ts` (one worker, no
  retry); `playwright.config.ts` ignores the folder.
- **C003-COMPOSE** (`docs/assets/compose.py`): `scaled`, `captioned`, `compose_demo`,
  `compose_themes`, `checked`, `main`; typed by `make typecheck`.
- **C004-RUNNER** (`frontend/scripts/readme-assets.ts`): `startDemoServer`, `stopDemoServer` (closes
  the server's input, then a signal), `startPlayground`, `playwright`, `compose`.

## Testing Strategy

- **U001**: `test_serve_demo.py` (5 tests).
- **E001**: the two specs are the tests: they run to completion and write their files.
- **M001**: the two runs compared with `shasum` (S001); the frames looked at by eye; the README's
  commands run (S005); the README read in its rendered form on GitHub, on a phone and with images off
  is the owner's step.

## Risk Assessment

- **R001-DRIFT**: a change of a page changes the pictures; that is what the demo is for, and the
  owner commits the new assets with the change. A changed step that no longer exists fails the spec.
- **R002-FONTS**: the pictures carry this machine's rendering (Q005); they are not baselines.
- **R003-HEAVY**: Q006 keeps the animation under the hook's limit with 76 KB to spare.

## Open Questions

Every question is decided for this ticket.

### Q001-NO-VIDEO
**Decision:** the demo is an animated WebP made of screenshots, composed with Pillow, not a video
recorded by Playwright and encoded in a container. **Rationale:** Docker is off at the owner's request
and there is no encoder (no ffmpeg) on the machine; installing one would be a global tool. Screenshots
at fixed steps are also what makes the file reproducible, which the ticket asks for. **Impact:** the
ticket's "records video at a fixed size and speed" and "the encoder runs inside a container" are not
met as worded; the image is an animation of the real app's pictures, with a caption band that a video
would not have, and no motion between steps.

### Q002-FULL-RECORDING
**Decision:** no full-length recording is kept. **Rationale:** the docs site is not published (ADR-015)
and there are no releases, so there is nowhere to link one from, and a large file does not belong in
git (the hook refuses over 500 KB). **Impact:** the ticket's "full-length recording linked from the
docs site or a release" is not met; `make readme-assets` makes the animation again, and Playwright's
own WebM can be switched on in `playwright.readme.config.ts` (`use.video`) for a local look.

### Q003-SEED
**Decision:** the dice's seed is 1. The bot opens with 6-1, the guest plays 8/3 6/4, and the bot's
3-3 hits the guest and makes a point (`24/21* 24/21 6/3 6/3`), so the guest's checker waits on the bar
when it may double; TD 0-ply takes, and later redoubles (the guest takes, as the stack specs' helpers
do), so the replay's chart shows two diamonds. Seeds 1 to 5, 7 and 8 all give a hit with the guest to
play; 6 gives none in eight turns. **Rationale:** "a hit comes early" is the
brief; seed 1 is the earliest. **Impact:** the guest doubles when it is behind, which a backgammon
player would not; the demo shows the cube, not good cube play.

### Q004-WINDOW
**Decision:** each picture is a window of 864 by 700 CSS pixels placed by an element, scaled by 5/6 to
720 pixels, with a 40-pixel caption band under it (720 by 623). **Rationale:** the game room is 780
pixels from the board to the decision bar, so one fixed window cannot hold both; an element places
each picture on what the step is about. **Impact:** the page seems to scroll between pictures, as it
does for a visitor.

### Q005-STRIP-IMAGE
**Decision:** the strip is drawn by the same playground page as the visual baselines, natively in
Chromium at twice the pixels, not in the Linux image. **Rationale:** Docker is off. **Impact:** the
ticket's "through the same Linux image as the visual baselines" is not met; the strip is not a
baseline and nothing compares it, so a font that differs by a pixel harms nothing. It is three by two,
not one row: six boards in a row are too small to read at the README's width.

### Q006-SIZE
**Decision:** WebP quality 75 and 720 pixels wide give 424 KB for 15 pictures (62 gives 370 KB, 80 gives
496 KB, too near the limit). The strip is a PNG of 188 KB. **Rationale:** the pre-commit hook rejects
files over 500 KB, and widening it changes the repository's tooling, which needs the owner's OK; the
ticket's own note says to stay under it. **Impact:** a few MB would have allowed 1000 px and more
pictures; this keeps the repository as it is.

### Q007-PLACE
**Decision:** the composer is `docs/assets/compose.py`, beside the images; Pillow is a dev dependency
of the root (`pillow>=13.0.0,<14`). **Rationale:** ruff skips `frontend/`, so a script there would be
neither linted nor formatted; here it is, and `make typecheck` checks it with mypy. **Impact:** the
Makefile's `typecheck-backend` names one more file.

### Q008-PORTS
**Decision:** the app is on 8179 and the dev server on 3179 (`README_PORT`, `README_DEV_PORT`).
**Rationale:** 8000 and 3000 are the developer's. **Impact:** the quick start's `make api` and `make
dev` use 8000 and 3000 and could not be run here; the same `uvicorn` command was run on 8179 with and
without a dummy `BG_ANTHROPIC_API_KEY` in a sourced file (Claude's three bots appeared only with it,
and no call was made), and the dev server ran on 3179 for the strip.

### Q009-BADGES
**Decision:** the licence, and three static badges of what the code is: Python 3.13, React 19 and
strict TypeScript. The CI, E2E and Docs badges are gone. **Rationale:** CI and E2E are switched off and
the docs site is not published, so those badges would show "failing" or nothing; the others are true.

### Q010-DEPLOYMENT
**Decision:** the platform stays local, and the README says so: "running and deploying" leads with the
native commands (`make setup`, `make api`, `make dev`), says that there is no public deployment by the
owner's choice (ADR-016, 2026-12-26: Railway Free with Neon Free passed the free-host check; the
owner declined the accounts and the exposure), that there is no demo URL so the animated demo is the
showcase, and that the documentation is a local build (`make docs-serve`) of a private repository.
**Rationale:** that is what the owner decided, and the ADR records it. **Impact:** no CI, E2E or Docs
badge (Q009).

### Q010a-NO-DOCKER
**Decision:** Docker appears once, in a short optional note after the native quick start, marked as not
run. PostgreSQL is the local one that BG-85 added (`make db-local-up`, `make -s db-local-url`, `make
db-migrate`), not `make db-up`, which starts a container. `make docker-up` starts the *development*
stack (Vite on 3000 and the API on 8000); the production image alone is `COMPOSE_FILE=compose.yaml
make docker-up` on 8000 (`compose.yaml`'s own header). **Rationale:** the owner's machine crashes
under Docker, so nothing in the README or in this ticket needs it, and no docker command was run. The
local PostgreSQL path was run as written on this machine (PostgreSQL 16 on the `PATH`, the migrations,
then the server on 8179 with `BG_DATABASE_URL`: it logged `storage=postgresql`), then stopped with
`make db-local-down`.

### Q011-CLAIMS
**Decision:** every number of the README is copied from the page it comes from and linked or named:
the ratings from `models/ratings.json`; the tournament from `.knowledge/03-ai/17-llm-tournament.md`;
the champion from `12-td-champion.md`; the latency and memory from `07-performance.md`; the budgets
from the frontend's README; the coverage gates from the Makefile. The roadmap table is gone: every
milestone is done, and it was M0 wording. **Impact:** a number that changes in a page changes here by
hand.

### Q012-DETERMINISM
**Decision:** what the demo controls is controlled (N002), a picture is taken when the page is still,
and the files are expected to look the same on every run, not to be byte-identical on every run. The
page is made still before a picture: the mouse is moved away, fonts are ready, every finite CSS
transition has finished (`getAnimations`), two paints have passed, and two pictures in a row must be
identical (at most six are taken). The watched arena's pictures are taken once, at a chosen event
count, without waiting, because that page changes by itself. **Rationale:** over about forty runs the
dice, the guest, the positions, the captions and the timing of the pictures never changed. What did
change, in about one run in two before the fixes and one in three after them, was a handful of pixels
(35 at most, one level of one channel) of anti-aliased edges (the players' cards and the title card's
corners in the game room, the landing page) and, in about one run in ten, the watched match's last
picture, taken a moment before or after an event. The causes found were fixed (a badge and a border
that fade over 150 ms are a shade from their colour in two pictures taken a moment apart, which look
the same to the comparison and differ between runs; the arena's picture waited for paints after the
count was reached). The rest is Chromium's raster noise between processes: forcing one raster thread,
no GPU, no LCD text and no font hinting did not remove it, and was dropped. **Impact:** `make
readme-assets` may change the WebP's bytes without changing what it shows; two runs are compared by
their pictures (`shasum` of `frontend/readme-assets/demo/frame-*.png` shows which one differs), and the
owner commits the assets when the demo changes, not on every run.

### Q013-SILENCE
**Decision:** the demo and the strip run in headless Chromium only, which Playwright mutes, with
`--mute-audio` as well (`playwright.readme.config.ts`; never a headed browser, `ignoreDefaultArgs`,
Firefox or WebKit), and every context starts with the app's sound effects off: the config's
`storageState: soundOff(baseURL)` from `e2e/support/sound.ts`, which BG-85 added for every suite (the
strip's spec sets it for the playground's address). **Rationale:** the owner heard sound from browser
test runs and asked for it to stop. An earlier version of this ticket set the preference in an init
script of its own; BG-85's helper replaced it. **Impact:** none on the pictures: the settings page's
picture stops above the sound checkbox.
