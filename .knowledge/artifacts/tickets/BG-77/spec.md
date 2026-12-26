# Spec: Frontend quality budgets: Lighthouse, bundle size, accessibility and keyboard play

**File:** `.knowledge/artifacts/tickets/BG-77/spec.md`
**Task ID:** BG-77
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-77-quality-budgets`, uncommitted; Q001, Q002, Q003 and
Q009 are worth the owner's confirmation; one page is on the line, see Q002)

---

## Overview

- **Summary.** Hold the finished frontend to the PRD's budgets (FR-412, UAT-26, UAT-11) and
  leave the checks behind:
  - **`make lighthouse`**: builds, serves the build from the app, seeds a guest, and runs
    Lighthouse, mobile and desktop, on the ten main pages, the median of three runs, failing
    under 90 for performance or 95 for accessibility;
  - **a size budget** (`frontend/budgets.json`) that `make size-frontend` checks after
    `vite build`, in `make check`;
  - **an accessibility sweep** (`e2e/stack/accessibility-sweep.spec.ts`): axe on every page in the
    six presets, and the checks axe cannot make;
  - **the keyboard spec extended** to the bot picker and the watch page;
  - **fixes** that the measurements asked for: route-level code splitting, no layout shift where
    the pickers load, a favicon, a file input that shrinks.
- **Problem.** The pages were built one ticket at a time and never measured as a whole. A budget
  nobody checks is a wish (the ticket's own words): FR-412 needs a number from a baseline and a
  check that runs again.
- **Goals.** Measure first; fix what misses; fix the budget from the measurement; keep the checks
  running without Docker (it is off at the owner's request) and without changing `.github/`.

## Success Criteria

- **S001-LIGHTHOUSE**: `make lighthouse` runs the ten pages (landing, play, game room mid-match,
  history, replay with its chart, arena, watch, leaderboard, settings, theme editor) in both form
  factors, three runs each, takes the median and exits 1 under 90 or 95; the reports are
  git-ignored.
- **S002-PAGES**: every page meets the budget on the production build, or is listed with the audit
  it misses and why (Q002).
- **S003-SIZE**: `budgets.json` fixes the gzipped initial JavaScript, the largest route chunk and
  the CSS from the measured build with a margin; a script fails over budget; the numbers are in
  `frontend/README.md`.
- **S004-SWEEP**: axe, the six presets, every page, no violation; focus visible, headings and
  landmarks in order, no sideways scroll at 200% zoom, no cut-off text with WCAG 1.4.12's spacing,
  targets of at least 24 px (axe's `target-size`), reduced motion respected; all natively in
  Chromium.
- **S005-KEYBOARD**: a whole turn, the bot picker and the arena's picker with the watch page, by
  keyboard alone on the production build, in Chromium, WebKit and the iPhone profile; Firefox
  could not be launched on this machine (Q007).
- **S006-CI**: the Lighthouse run and the size budget are proposed as a CI job in the docs;
  `.github/` is untouched.
- **S007-QUALITY**: `make check`, `make docs` and `pre-commit` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-RUNNER** (`scripts/lighthouse.ts`): starts the app over `frontend/dist` (`app-server.ts`:
  `BG_STATIC_DIR`, in memory, development settings, no key, `BG_ARENA_PACE=2`), seeds a guest with a
  Playwright spec (`e2e/lighthouse/seed.spec.ts`, config `playwright.lighthouse.config.ts`), runs the
  pinned Lighthouse CLI for every page, form factor and run with the guest's cookie, reduces the
  runs (`lighthouse-scores.ts`: the median of each score, the metrics and the failed audits of the
  median run), writes `lighthouse-reports/` (the runs' JSON and HTML, `summary.md`, `summary.json`)
  and stops the server. Settings: `LH_PAGES`, `LH_FORM_FACTORS`, `LH_RUNS`, `LH_PORT`, `LH_NO_FAIL`.
- **F002-BUDGET** (`scripts/budgets.ts`, `check-budgets.ts`, `budgets.json`): reads `dist/index.html`
  for the entry script, the preloaded modules and the stylesheets (the initial load), weighs every
  file gzipped at level 9, and compares three figures with the file.
- **F003-SWEEP** (`e2e/stack/accessibility-sweep.spec.ts`, `e2e/support/sweep.ts`): a seeding test
  (a finished match, a match in progress, a live exhibition), one test for each preset that scans
  the eleven pages with axe (and checks that the preset is the one worn), and four tests for the
  checks axe cannot make.
- **F004-KEYBOARD** (`e2e/stack/keyboard.spec.ts`): the bot picker (arrow keys, Tab to the points
  and Start), and the arena (two pickers, Start, the watch page's tabs and settings, back to the
  arena, and to the same match from its list).
- **F005-E2E-PROD** (`scripts/e2e-prod.ts`, `make e2e-prod`): the stack suite's specs against the
  production build that the app serves, with no Docker.
- **F006-SPLIT** (`src/app/router.ts`): every page but the landing, with its loader, is a chunk the
  router fetches on intent; the loaders of the pages that read the server start the request at
  once.
- **F007-DOCS**: `frontend/README.md` (budgets, how to run, the CI proposal, the VoiceOver
  checklist), the daily workflow's command table, `AGENTS.md`, the Makefile's help.

**Non-Functional Requirements**

- **N001-NO-DOCKER**: nothing here needs Docker, and none of it was run in Docker.
- **N002-ONE-PACKAGE**: one dev dependency is added, `lighthouse` 13.8.0, exact, the newest release
  at least 14 days old (npm's `--min-release-age=14`); Playwright, axe and the rest are the
  project's own.
- **N003-DETERMINISTIC**: the size budget gives the same figures on every run of one build and
  tool-chain, so it is in `make check`; Lighthouse varies with the machine, so it is not.
- **N004-NO-PAID-MODEL**: the seeded exhibition is between two free built-in bots; the runner
  removes every key from the server's environment.
- **N005-LAYERS**: imports still flow `app` -> `features` -> `shared` -> `domain`; the new scripts
  and specs sit outside `src/`.

**Edge Cases**

- **E001-LOAD**: a Lighthouse run on a busy machine scores lower; the summary prints the load
  average and the median of three absorbs a slow run.
- **E002-EXHIBITION**: the watch page needs a live match; the seeded one is to 64 points at the
  server's slow pace, so it outlasts the run.
- **E003-CATALOGUE-LOADS-LATE**: the pickers show a skeleton of the size of the list, so that
  nothing below them moves when the list arrives (a slow network is the case the lab's fast one
  hides).

**Out of Scope**

- A change of the server (text compression, Q002), of `.github/` (S006), of the visual baselines;
  the VoiceOver pass itself, which is the owner's; Firefox's run here (Q007).

## Technical Approach

- **Measure, fix, measure.** The baseline (page by form factor, median of three) is in Q001; the
  fixes follow it; the numbers after are in the README and the pull request.
- **Simulated throttling, as Lighthouse ships it** (slow 4G, 4x CPU on a phone): the runner passes
  no throttling flag.
- **The seed is a person's.** The guest plays through the browser with the e2e helpers
  (`playAMatchToItsEnd`, `startGame`, `playATurn`), so the pages show what a guest's pages show.
  Lighthouse then loads each page as that guest through the `Cookie` header.
- **The sweep is a stack spec** so that `make e2e-stack` runs it too; it asks Chromium only.

### Related ADRs

ADR-003, ADR-007, ADR-008, ADR-010, ADR-017.

### Code Quality Considerations (Coding Standards IDs)

- **TY720**, **TY721**, **TY723**, **TY725**: the sweep's checks (focus, headings, spacing,
  reduced motion). **TY730**, **TY733**: code splitting, an effect-free prefetch in the loaders.
  **TY731**: no memoisation was added (the React Compiler is on). **TZ201**: no default export.
  **Y406**: the budget is a measured number, in a file, checked by a script.

## Detailed Component Design

- **C001-SCRIPTS** (`frontend/scripts/`): `app-server.ts` (`startServer`, `stopServer`,
  `untilAnswers`), `lighthouse.ts`, `lighthouse-scores.ts` (`median`, `summarise`, `misses`,
  `renderTable`), `budgets.ts` (`initialAssets`, `measure`, `overBudget`, `readBuild`),
  `check-budgets.ts`, `e2e-prod.ts`.
- **C002-SPECS** (`frontend/e2e/`): `lighthouse/seed.spec.ts`, `stack/accessibility-sweep.spec.ts`,
  `stack/keyboard.spec.ts`, `support/sweep.ts`.
- **C003-APP** (`src/app/router.ts`, `src/shared/api`): `lazyRouteComponent` for nine routes, two
  lazy loaders (the room's and the watch view's), `startEarly` and the loaders that ask for the
  catalogue and the replay, `PREFETCH_GRACE_MS`.
- **C004-FIXES**: `BotPicker`'s skeleton, `ExchangePanel`'s file input, `public/favicon.svg`.

## Testing Strategy

- **U001**: `lighthouse-scores.test.ts` (median, summary, misses, table), `budgets.test.ts` (the
  initial assets of a Vite 8 `index.html`, the weights, the limits, `readBuild` on a folder).
- **I001**: the app tests: the play page asks for the catalogue once, and the room takes the cached
  catalogue (`App.test.tsx`).
- **E001**: `accessibility-sweep.spec.ts` (Chromium, the production build), `keyboard.spec.ts`
  (Chromium, WebKit, iPhone), run by `make e2e-prod`.
- **M001**: `make lighthouse` (the table in the README), and the owner's VoiceOver pass.

## Risk Assessment

- **R001-DRIFT**: a feature that adds a library grows the initial script; `make check` fails over
  `budgets.json`, and the number is raised only with a reason in the pull request.
- **R002-LAB-NOISE**: Lighthouse's numbers move with the machine; the budget is on the median of
  three, and the summary says the load.
- **R003-FIREFOX**: the sweep and the keyboard spec were not run in Firefox here (Q007); the
  stack suite runs them there when `make e2e-stack` does.

## Open Questions

Every question is decided for this ticket.

### Q001-BASELINE
**Decision:** the baseline, from the committed code with only the runner added, and the result after
the fixes; median of three runs, Lighthouse's simulated throttling, 14 cores at a load average of 8
to 11 (performance / accessibility; the layout shift of a miss in brackets):

| page | mobile before | mobile after | desktop before | desktop after |
|---|---|---|---|---|
| landing | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |
| play | 91 / 100 (CLS 0.185) | 100 / 100 | 100 / 100 (CLS 0.051) | 100 / 100 |
| game room | 99 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |
| history | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |
| replay | **82** / 100 (LCP 4.9 s) | 100 / 100, with runs of 82 (Q002) | 99 / 100 | 99 / 100 |
| arena | 94 / 100 (CLS 0.158) | 100 / 100 | 100 / 100 (CLS 0.046) | 100 / 100 |
| watch | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |
| leaderboard | 100 / 100 | 100 / 100 | 99 / 100 | 100 / 100 |
| settings | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |
| theme editor | 100 / 100 | 100 / 100 | 100 / 100 | 100 / 100 |

The build: 216.3 kB of gzipped initial JavaScript (one 89 kB chunk held every page), 5.6 kB of CSS;
after: 180.5 kB. **Rationale:** the ticket asks to measure first. **Impact:** one page missed
(replay, phone); two more were near the line because of layout shift.

### Q002-COMPRESSION
**Resolution (at the merge):** the server compresses the app's files: `mount_single_page_app` wraps the static app in Starlette's `GZipMiddleware` (files of 500 bytes or more), and the API's own answers stay uncompressed, so that no secret in a body can be guessed from its compressed size (BREACH). Five runs of the replay on a phone then scored 97, 97, 100, 100 and 97 (LCP 2.7 s). The analysis that led to it follows.

**Question:** The replay on a phone is a coin that lands on the budget's side most times, not
always. **Decision:** the page is listed, not hidden: replay, mobile, performance **81 to 82 in about
a third of runs** (3 of 9 in one series, 1 of 3 and 3 of 3 in others; the median of three is 100 or
82), 100 in the rest. The audit is **Largest Contentful Paint** (5.1 s, score 0.25 against 0.9 s
in a good run). The title of the replay is drawn when its data has been read: when the data is
read before the page's chunk is drawn, the shell and the title are painted together and Lighthouse
scores 100; when the chunk is drawn first, the shell paints (13 ms before the title) and
Lighthouse's slow-4G model charges the title with everything the page needs first: 640 kB of
scripts, because **the app sends its files uncompressed** (`backend/server/.../api/spa.py` mounts
Starlette's `StaticFiles`, and nothing in the app compresses). Behind a gzip proxy, as a CDN or a
reverse proxy serves it, the same build scores 96 to 100 on a phone in every run (LCP 2.6 s in the
slow mode). **Owner's decision:** compress text in the server (Starlette's `GZipMiddleware` on the
app, two lines) or promise a compressing proxy in the deployment (BG-80); either makes this page
steady, and a real visitor on a slow phone gets a third of the bytes. **Rationale:** the fix is in
the server, which this ticket does not touch (BG-74 is changing it); no change in the frontend can
bring 640 kB under the ~300 kB the model allows (the initial script is already 181 kB gzipped,
566 kB raw). **Impact:** `make lighthouse` can exit 1 on that page, about one run in four,
until one of the two is done; `LH_NO_FAIL=1` reports without failing.

### Q003-SPLIT
**Decision:** the landing page, the frame and the error pages stay in the first script; the nine
other routes and the two loaders that open sessions are chunks (`lazyRouteComponent`, dynamic
`import()`), and the router preloads on intent (`defaultPreload: "intent"`), except the game room
and the watch view (`preload: false`), whose loaders open a session. **Rationale:** the landing is
the entry; every other visitor pays for the page they open. The initial JavaScript went from 216.3
to 180.5 kB gzipped; React (67 kB) and the libraries (61 kB) are most of what is left. **Impact:**
a page's chunk is fetched after the first script runs; the loaders below start the data at once, so
the chunk and the data arrive together.

### Q004-LOADERS
**Decision:** the routes of the play page, the arena, the leaderboard and the replay have a loader
that starts the request their page will read (`queryClient.query`, its failure ignored) and does not
wait for it; the catalogue's and the replay's Query options are fresh for 5 s
(`PREFETCH_GRACE_MS`). **Rationale:** the data request no longer waits for the page's chunk; the
5 s is what lets the page take the loader's answer instead of asking again (a test showed the
second request). A later visit asks again, as before. **Impact:** the room no longer asks for the
catalogue a second time right after the play page (`App.test.tsx` says so). History and the
exhibitions list have no loader: their pages passed their budgets, and a few seconds of freshness
could show a history without the match just played.

### Q005-SKELETON
**Decision:** the picker's loading state is seven rows, 10 rem tall on a phone and 8 rem from the
`sm` breakpoint, where it was three of 4 rem. **Rationale:** the layout shift of 0.185 on the play
page and 0.158 on the arena came from the form under the picker jumping down when the list
arrived. **Impact:** a layout shift of 0 on both pages; the skeleton approximates the real rows
(about 150 to 200 px), so a slow network shows a small adjustment, not a jump.

### Q006-BUDGET
**Decision:** `budgets.json` fixes 195,000 bytes of gzipped initial JavaScript (the build: 180,522),
14,000 for the largest route chunk (11,233) and 6,500 for the CSS (5,615): 8%, 25% and 16% of
margin. `make size-frontend` builds and checks, and is part of `make check` (it takes about five
seconds and gives the same figures every time). **Rationale:** the initial script is the figure that
matters and moves slowly, so its margin is small; the route chunks are small and move with a
feature. **Impact:** a pull request that grows the build past a limit fails `make check`.

### Q007-FIREFOX
**Decision:** the sweep and the keyboard specs were run in Chromium (and the keyboard specs in
WebKit and the iPhone profile); Firefox is installed (`firefox-1572`) but exits at launch on this
machine, with "Could not find profile folder", whatever the profile folder or `TMPDIR`. **Rationale:**
it is the machine, not the code: no spec ran. **Impact:** the keyboard spec's radio helper handles
the engines' difference at the end of a list (Chromium wraps, WebKit stops) so that it holds in
Firefox too; `make e2e-stack` runs both specs there.

### Q008-SWEEP-SCOPE
**Decision:** the sweep scans eleven pages (the ten of Lighthouse and "Page not found") in each of
the six presets, each of which is light or dark itself (Classic Tournament, Walnut and Brass, Nordic
Minimal and Colour-blind Safe are light, Midnight and High Contrast dark); the system's light and
dark are Classic Tournament and Midnight. The other checks run once, in the default theme.
**Rationale:** colour changes with the preset; structure, focus, spacing and motion do not.
Reduced motion is the suite's default, so the motion check runs with it on.

### Q009-PLACE
**Decision:** the Lighthouse runner and the budget script are TypeScript in `frontend/scripts/`
(Node's type stripping, the project's `erasableSyntaxOnly`), type-checked by `tsconfig.e2e.json`,
with unit tests under Vitest; the seeding is a Playwright spec, because the helpers it reuses are
Playwright's. **Rationale:** the tool is a dev dependency of `frontend/`, and the seeding reuses the
suite's helpers instead of a second driver. **Impact:** `package.json` gains `lighthouse`, `size`,
`e2e:prod`; `.dockerignore` leaves out `frontend/lighthouse-reports`.

### Q010-E2E-PROD
**Decision:** `make e2e-prod ARGS="..."` runs stack specs against the production build, served by
the app, with no Docker (`BG_ARENA_MATCHES=6`, `BG_ARENA_PACE=0.5`). **Rationale:** the sweep and
the keyboard run need it, the owner's `make e2e-stack` needs Docker, and a native run on the
production build is what the ticket asks for. **Impact:** a spec reads no setting of the server
that the Compose stack does not give it.

### Q011-NO-WAIT
**Decision:** a loader does not wait for the data of its page. **Rationale:** it was tried for the
replay: with the loader waiting, every run scored 100 (9 of 9), because the router paints nothing
on a first load until its loader is done, so the header, the title and the replay appear in one
paint. That is a better score and a worse page: a visitor on a slow phone sees a blank screen for
the whole request instead of the header and "Loading the replay…". It would have been the lab's
number bought with the visitor's wait, so it was dropped, and the cause (Q002) is left to the
owner. **Impact:** none in the code.
