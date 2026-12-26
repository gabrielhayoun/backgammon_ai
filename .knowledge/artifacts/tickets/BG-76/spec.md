# Spec: Landing page with a hero board that replays an AI match

**File:** `.knowledge/artifacts/tickets/BG-76/spec.md`
**Task ID:** BG-76
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-76-landing-hero`, uncommitted; Q001, Q003, Q004 and Q012
are worth the owner's confirmation; Q003 and Q012 are deviations)

---

## Overview

- **Summary.** Give the app a front door (FR-411, US-31, PRD OQ-15):
  - a **landing page** at `/`, whose hero is the game's own board, read-only, replaying a
    recorded match between two built-in bots on a loop, in the guest's theme, moved by the
    animation queue of the game room (BG-28);
  - beside it a short statement of what the project is, three calls to action (play a bot,
    watch the arena, see the leaderboard) and links to the documentation and the repository;
  - the **recorded match**: a committed file in the replay endpoint's frame format, produced by a
    documented script from a finished match of the real server, in memory, with a fixed seed;
  - the **new-game page** moves from `/` to `/play`, and stays one click away.
- **Problem.** `/` opens the new-game form: a visitor sees a form, not what the project is. The
  README's video (BG-79), the visual baselines and BG-77's budgets need a stable, server-less
  page to show.
- **Goals.** The hero works with the API down and never delays the first paint or takes focus; a
  person who cannot or will not watch moving content can pause it (WCAG 2.2.2), and with reduced
  motion it waits as a still position; the board is the game room's `Board` and `AnimationQueue`,
  not a second player; no package is added.

## Success Criteria

- **S001-HERO**: `/` shows a board that replays the recorded match, move by move, from its first
  frame to its last, holds the end for a moment and starts again, in the guest's theme (AC 1).
- **S002-TEXT**: beside the hero (below it on a phone) are the project's statement, three calls to
  action, **Play a bot**, **Watch the arena** and **See the leaderboard**, which open `/play`,
  `/arena` and `/leaderboard`, and links to the documentation and the repository (AC 1).
- **S003-RECORDING**: `frontend/src/features/landing/landing-match.json` is the replay endpoint's
  `MatchReplay` of a finished match between two bots, read through the generated Zod schema by a
  test; `backend/server/scripts/record_landing_match.py` makes it (the command and the seed are in
  the docs); it is loaded after the first paint, in a chunk of its own (AC 2).
- **S004-ACCESS**: the hero has a text alternative that says what it is; a visible **Pause** /
  **Play** button, a native button, works by keyboard; nothing takes focus, nothing is announced;
  with reduced motion the hero shows a still position and waits for **Play** (AC 3).
- **S005-ROUTE**: the new-game page is at `/play`; the header, the history, the game room and the
  error pages link to it, and every test and browser spec that started at `/` starts at `/play`
  (AC 4).
- **S006-OFFLINE**: with the API down the page, the hero and its controls work; the calls to action
  are links, and the pages they open say what failed (AC 5).
- **S007-QUALITY**: axe clean in jsdom in the six presets, and in Chromium; coverage gates met;
  `make check`, `make docs` and `pre-commit` green; visual baselines are the deviation of Q012
  (AC 6).

## Requirements Analysis

**Functional Requirements**

- **F001-RECORDER**: `record_landing_match.py` builds the composition root's application over an
  in-memory database with seeded dice, a fixed clock, fixed ids, no analyser and the two bots
  deciding in-process at a fixed depth (no time budget), puts the real app over it
  (`create_app`), starts an exhibition through `POST /api/v1/arena/matches` with FastAPI's test
  client, waits for its end, reads `GET /api/v1/matches/{id}/replay` and writes it, one frame to a
  line. `--check` records again and fails if the file differs.
- **F002-READ**: `shared/api` gains `readReplay(json)`: the generated `zMatchReplay`, then
  `toReplayPage`, then the checks of a whole replay (one page, `version` frames); failures are
  `WireMappingError`s.
- **F003-SESSION**: `HeroSession` (`features/landing`) is a read-only store with the fields an
  animation queue follows (`match`, `lastEvent`, `seats`): `show(i)` applies frame `i` as an event
  when it follows the frame shown and as a jump otherwise.
- **F004-PLAYER**: `hero-player.ts` holds the pure parts (TY715): the reducer (`play`, `pause`,
  `tick`, with the loop and the initial state for reduced motion), `dwellMs(event)` and
  `stillIndex(frames)`.
- **F005-PAGE**: `LandingPage` (statement, calls to action, links), `HeroFigure` (loads the
  recording after the first paint with TanStack Query, shows the opening board meanwhile),
  `HeroPlayer` (session, queue, clock, controls), `HeroControls`.
- **F006-APP**: `LandingRoute` at `/`, `PlayRoute` at `/play`; `AppContext` gains `scheduler` and
  `reducedMotion` for the hero's clock; the links to the new-game page change.
- **F007-DOCS**: `frontend/README.md`, the frontend docs page (how to re-record), the daily
  workflow's "How to play", `backend/server/README.md`.

**Non-Functional Requirements**

- **N001-SERVER-DECIDES**: the hero draws the states the server recorded; it computes no move or
  position (ADR-003). The two bots' names come from the recording, not from the sources.
- **N002-LAYERS**: imports flow `app` → `features` → `shared` → `domain`; the feature knows no
  routes (the app gives it `links`).
- **N003-TOKENS**: colours from the theme (ADR-008); nothing animates under reduced motion.
- **N004-NO-PACKAGE**: no dependency is added.
- **N005-NO-PAID-MODEL**: the recording is of two free built-in bots; the script cannot seat any
  other bot.
- **N006-SMALL**: the recording is at most 64 KiB raw (it gzips to a few KiB); a test asserts it.

**Edge Cases**

- **E001-LOADING**: until the recording arrives, the board shows the opening set-up and the
  button is disabled; the text and the calls to action are already there.
- **E002-FAILED**: a recording that cannot be read (never in a build that passed its tests) leaves
  the opening board and says so in a short note; the page stays usable.
- **E003-HIDDEN-TAB**: timers of a hidden tab slow down; the clock is one timer per frame, so the
  hero resumes where it was, never in a burst (the queue skips to the latest state if it ever has
  a backlog).
- **E004-SPEED**: the guest's animation speed (settings) scales the dwell times as it scales the
  queue's steps; a stored "no animation" speed is the queue's reduced-motion path.
- **E005-NOT-FOUND**: the "Page not found" page links to the new-game page at `/play`.

**Out of Scope**

- The README's video and the strip of the themes (BG-79); the quality budgets (BG-77); commentary
  or a chart on the hero; a choice of match; visual baselines (Q012); `.github/`.

## Technical Approach

- **Reuse.** The hero is the watch view without its socket: the same `Board`, `AnimationQueue`,
  `AnimationQueue`'s sounds and speed; the session it follows is a local store instead of a
  `WatchSession`. A second board player was ruled out by the ticket.
- **The clock.** One timer per frame, through the app's `Scheduler`: after a frame is shown the
  reducer waits `dwellMs(event)` (the animation's length plus a beat), then ticks. A manual
  scheduler drives it in tests, the browser's in the page.
- **Where the file lives.** `src/fixtures` never reaches the bundle (Z308), and the hero is
  production code, so the recording sits in `features/landing/` and is read by a dynamic `import()`
  (a chunk of its own, fetched after the first paint) (Q003).

### Related ADRs

ADR-003, ADR-007, ADR-008, ADR-010, ADR-017.

### Code Quality Considerations (Coding Standards IDs)

- **TY302**, **TY405**: the recording is parsed with the generated schema. **TY715**: the reducer.
  **TY714**: effects only synchronise the session with the reducer and arm the clock. **TY720**,
  **TY722**, **TY724**, **TY725**: native button, no focus trap, no live region, reduced motion.
  **TY733**: lazy loading after the first paint. **Y406**: the recording is a documented script's
  output, not a manual capture.

## Detailed Component Design

- **C001-SCRIPT** (`backend/server/scripts/record_landing_match.py`): `record`, `render`,
  `main`, the in-process agents, `SequentialIds`, `FixedClock`, `NoAnalysis`.
- **C002-READ** (`shared/api/recorded-replay.ts`): `readReplay`.
- **C003-FEATURE** (`features/landing/`): `LandingPage`, `HeroFigure` (loading), `HeroPlayer`
  (reducer, session, queue, clock), `HeroFrame` (figure and caption, around the inert board),
  `HeroControls`, `HeroSession`, `hero-player.ts`, `landing-text.ts`, `landing-match.json`,
  `load-recording.ts`.
- **C004-APP** (`app/`): `LandingRoute`, `PlayRoute` (path `/play`), `router.ts`, `RootLayout`
  (a **Play** link), `app-context.ts`.

## Testing Strategy

- **U001**: the reducer (play, pause, tick, loop at the end, reduced motion), `dwellMs`,
  `stillIndex`; `HeroSession` (event versus jump); `readReplay` and the committed recording (schema,
  numbering, finished, two bots, size).
- **I001**: Testing Library with a manual scheduler: the hero plays frame by frame and loops, the
  button pauses and resumes by keyboard, reduced motion starts still and waits, the text
  alternative, the links, no live region, the loading and failed states; axe in jsdom in the six
  presets; the routes (`/` is the landing, `/play` the form, the header and error links).
- **P001**: a pytest for the script: it records a match with quick policies twice and gets the
  same bytes, the replay is valid for the protocol's `MatchReplay`, `--check` and the bot choice.
- **E001**: `e2e/stack/landing.spec.ts` on Chromium: the hero plays (the board's state changes),
  pause and play by keyboard, the links, axe, reduced motion, the API down; every older stack spec
  that started at `/` runs from `/play`.

## Risk Assessment

- **R001-FIRST-PAINT**: the hero's chunk could delay the page: it is requested from an effect, and
  the page is complete without it (E001).
- **R002-DRIFT**: a change of a bot or of the protocol changes the match: `--check` says so, and
  the schema test says when the file no longer fits the contract.
- **R003-ROUTE**: a bookmarked `/` that opened the form now opens the landing: one click from it.

## Open Questions

Every question is decided for this ticket.

### Q001-PAIR-AND-SEED
**Decision:** TD 2-ply (White) against TD 0-ply (Black), one point, seed 2: 88 frames, 50.7 KB raw,
2.8 KB gzipped, White wins after four hits. **Rationale:** the two strongest free bots show the
best play and need no key; seed 2 is the shortest of the seeds 1 to 7 (88 to 132 frames), which
keeps the file and the loop short. A one-point match has no cube. The bots decide in-process at a
fixed depth with no time budget (`ChampionPolicy(plies, top_k=4)`), so a seed names one match.
**Impact:** changing the pair, the seed or the length is a command-line option.

### Q002-SCRIPT-PLACE
**Decision:** `backend/server/scripts/`, beside `src/` and `tests/` as `benchmarks/` and
`examples/` sit elsewhere; the Makefile's type check and the pytest and mypy paths include it.
**Rationale:** the script drives the server's composition root, so it belongs with the server, and
outside `src/` so that it never ships in the image.

### Q003-FILE-IN-FEATURE
**Question:** The ticket places the recording in `frontend/src/fixtures/`.
**Decision:** `frontend/src/features/landing/landing-match.json`, imported dynamically.
**Rationale:** `src/fixtures` may not reach the bundle (Z308) and the hero is production code;
loading it from `public/` instead would need a path the server's static mount and the dev proxy
agree on. A dynamic `import()` gives a hashed chunk, cached, fetched after the first paint.
**Impact:** a deviation from the ticket's path; the file is still validated by the generated
schema.

### Q004-ROUTE
**Decision:** `/` is the landing page and the new-game page is `/play` (the ticket's example).
The header gains **Play**; the brand link still goes home. **Rationale:** the example route; the
guest's last choice is kept by the form as before.

### Q005-CLOCK
**Decision:** dwell per frame: a dice roll lasts the tumble plus 350 ms; a play lasts its hops plus
600 ms; the match's end holds 4 s; any other event 600 ms; all scaled by the guest's animation
speed; with reduced motion every frame lasts 1.5 s. **Rationale:** the queue's steps always end
before the next frame; a person can read the move before the next roll.

### Q006-STILL
**Decision:** with reduced motion the hero starts paused on the first frame from the 25th on that
ends a play (the position after a few moves), and **Play** continues from there. **Rationale:** a
still position that shows a game under way, not the opening set-up.

### Q007-ALTERNATIVE
**Decision:** the board sits in an `inert` wrapper inside a `figure` whose caption names the
match from the recording ("A recorded game of backgammon between TD 2-ply (White) and TD 0-ply
(Black)...") and is its accessible name. **Rationale:** the board's 27 buttons are for play; a
decorative replay should not add a tab stop or 27 names to a page's reading order. The caption is
static, so there is nothing to announce (no live region).

### Q008-LINKS
**Decision:** the repository link is `https://github.com/gabrielhayoun/backgammon_ai`; the
documentation link goes to the knowledge base in the repository
(`.../tree/main/.knowledge`) until the published site exists (BG-78), when it is one constant.
**Rationale:** the docs site is not published yet; the sources are.

### Q009-LOAD
**Decision:** TanStack Query loads the recording (`staleTime: Infinity`, no retry) from an
injected loader, `() => import("./landing-match.json")` by default. **Rationale:** it starts from
an effect, after the first paint, and tests inject a loader.

### Q010-CONTEXT
**Decision:** `AppContext` carries `scheduler` and `reducedMotion` (already built from the
platform) beside `animate`. **Rationale:** the hero's clock must be the one the queue's steps use.

### Q011-MOTION-SETTING
**Decision:** the pause button is the only control; the speed and the sound stay in the settings,
read at each frame. **Rationale:** the hero is a showcase, not a viewer (BG-45 is the viewer).

### Q012-NO-BASELINES
**Question:** The ticket asks for visual baselines of the landing (first frame, reduced motion).
**Decision:** none are made: Docker is off at the owner's request, so `make e2e-update` and
`make e2e-docker` were not run, and a baseline made on another machine is never committed. Made up
with component tests, axe in jsdom in the six presets, the stack spec (Chromium, axe, reduced
motion, offline) and screenshots. To do when Docker is back: add the landing to the visual
matrix (`e2e/visual-*.spec.ts`) and run `make e2e-update`.

### Q013-MAKE-TARGET
**Decision:** `make record-landing` runs the script with the committed pair and seed, and
`ARGS="--check"` only compares. **Rationale:** the ticket asks for a documented command, and the
daily workflow already speaks in `make` targets (`bench`, `bench-search`).

### Q014-PRETTIER
**Decision:** the recording is in `frontend/.prettierignore`. **Rationale:** it is generated, one
frame to a line (50 KB; Prettier would make it 94 KB), and a formatter that rewrote it would make
`--check` fail for a reason that is no change of the match, as for the generated client.

### Q015-SILENT
**Decision:** the hero's animation queue is built without sounds
(`animate(session, null, { silent: true })`), and the hero never unlocks the audio. **Rationale:**
it is not a game: a visitor who played earlier and came back home must not hear checkers.
