# Spec: Dev playground with visual baselines and accessibility scans

**File:** `.knowledge/artifacts/tickets/BG-17/spec.md`
**Task ID:** BG-17
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `test/BG-17-playground-visual-baselines`, uncommitted;
Q002, Q006, Q008, Q011, Q012 and Q016 need the owner's confirmation)

---

## Overview

- **Summary.** Give the board a place to be looked at, and a browser suite that watches
  it:
  - a dev-only page, `/dev/playground`, that shows any board fixture (the 5 drawing cases
    of BG-14 and the 61 engine goldens of BG-8) in any of the six presets (BG-16), every
    fixture and every preset at once if asked, with the choice kept in the URL;
  - proof that production builds leave it out: the page is not a build input, production
    code cannot import it (lint), and the build fails if a dev-only module ever reaches
    the bundle;
  - Playwright on Chromium, Firefox, WebKit and an iPhone profile, with visual baselines
    of the board element and axe scans of every preset;
  - a Linux image, the official Playwright image at the exact test-runner version, in
    which the baselines are made and compared, and `make e2e`, `make e2e-docker` and
    `make e2e-update` to run the suite here, run it in the image, and regenerate the
    baselines;
  - the documents: how to run the suite and update the baselines, and `AGENTS.md`.
- **Problem.** Unit tests see positions and token classes, not looks (ADR-007): a drawing
  regression, a preset that paints a part wrongly or an engine that draws SVG text
  differently passes every Vitest test. FR-412 asks every preset to pass axe, and
  nothing scans the real page yet. Screenshots differ between operating systems (fonts,
  anti-aliasing), so baselines made on a Mac would fail in CI (blueprint Risk 10).
- **Goals.** A small, readable playground that BG-27 and BG-28 can keep using; a browser
  suite that BG-18 runs on pull requests and nightly and BG-30 extends; committed
  baselines that are deterministic, small (about 5 MB at most) and cover every fixture
  and every preset; zero axe violations with every rule on. PRD: FR-412, SM-04, UAT-03.

## Success Criteria

- **S001-PLAYGROUND**: in the dev server, `/dev/playground` shows every fixture in every
  preset, chosen through its URL (ticket AC 1).
- **S002-NOT-IN-PRODUCTION**: `vite build` produces one page, `index.html`, and no module
  of the playground or of the fixtures; the build fails if one ever gets in (AC 1).
- **S003-FOUR-PROFILES**: the suite runs on Chromium, Firefox, WebKit and the
  `mobile-safari` profile (iPhone 13, 390 × 664, WebKit) (AC 2, Q007).
- **S004-BASELINES**: the visual baselines of Q008 are committed: every fixture and every
  preset has at least one, all six presets on every profile, about 5 MB at most in all
  (AC 3).
- **S005-AXE**: axe reports no violation for any preset, with no rule disabled (AC 4).
- **S006-MAKE-E2E**: `make e2e` runs the browser suite on this machine; `make e2e-docker`
  runs it in the Linux image, visual comparisons included; `make e2e-update` regenerates
  the baselines there; `make check` runs no browser (AC 5).
- **S007-DOCUMENTED**: `AGENTS.md` says Playwright arrives in M1 and lists `make e2e`; the
  frontend README and the getting-started pages say how to run the suite and update the
  baselines; `make help` lists the targets (AC 6, DoD).
- **S008-GREEN-VALIDATION**: `npm --prefix frontend run lint`, `format:check`, `typecheck`,
  `test:coverage` and `build`, `make check`, `make docs`, `make e2e` on all four
  profiles, the full suite in the image twice in a row against the committed baselines,
  and `pre-commit` on every changed file all pass.

## Requirements Analysis

**Functional Requirements**

- **F001-DEV-ONLY-PAGE**: `frontend/dev/playground.html` is a second HTML page that only
  the dev server serves, at `/dev/playground`; it mounts `src/dev/playground/main.tsx`.
  `vite build` builds `index.html` only, so the page and its code never enter a
  production build (Q001).
- **F002-URL-SELECTION**: the URL's query chooses what the page shows (M003): `fixture`
  (a fixture id, a group of fixtures, `drawing-cases` or `goldens`, or `all`; default
  `opening`), `preset` (a preset id or `all`, default `all`), `viewer` (`white` or
  `black`, default `white`) and `home` (`right` or `left`, default `right`). A value the page does not know falls back to the default and is
  named in a notice; an empty or missing value takes the default silently (Q004).
- **F003-EVERY-FIXTURE-IN-EVERY-PRESET**: the page draws one board per selected fixture
  and selected preset, fixtures in catalogue order and presets in display order, each in
  its own `ThemeProvider` wearing its preset (ADR-008), named `<fixture id> in <preset
  name>` (for example `bear-off in Midnight`), with a caption that repeats the name and
  gives the fixture's description. `fixture=all&preset=all` draws the whole product,
  396 boards.
- **F004-SELECTION-FORM**: a native `GET` form with four labelled selects (Fixture, with
  `All fixtures`, `All drawing cases` and `All engine goldens`, then each fixture under
  its group, `Drawing cases` or `Engine goldens`; Preset,
  with `All presets` and the six presets by name; Viewer; Home side) and a `Show` submit
  button. The selects start on the current selection; submitting loads the new URL, so
  the browser's history works and no client-side routing exists. Nothing submits on
  change (WCAG 3.2.2).
- **F005-PAGE-THEME**: the page around the boards wears the selected preset when one is
  selected, and otherwise the preset that follows the system's light or dark setting, as
  the home page does (BG-16 Q009). All text sits on `ui.surface` panels.
- **F006-BOARD-SIZE**: each board is 405 px wide (25 px per checker diameter, so its
  points are 25 px wide and its height is a whole 300 px) where the screen allows, and the
  whole screen width below that: on a 390 px phone the board is 390 px wide with points
  24.07 px wide (FR-401), and the page has no side padding around the boards.
- **F007-FIXTURES-FOR-TESTS-AND-DEV**: the fixture loaders and the drawing-case file move
  from `src/test/fixtures/` to `src/fixtures/` (C005). eslint-plugin-boundaries lets test
  files, test utilities and dev pages import them, and forbids it to `app`, `features`,
  `shared` and `domain` (Q002).
- **F008-BUILD-GUARD**: a Vite plugin fails `vite build` when any module of `src/dev/`,
  `src/fixtures/` or `contracts/fixtures/` is in an output chunk, or when the output holds
  an HTML page other than `index.html`; the error names each module or file (L004, Q003).
- **F009-PLAYWRIGHT-CONFIG**: `frontend/playwright.config.ts`: the four projects of Q007,
  the dev server on its own port through `webServer` (Q006), the baseline path without a
  platform suffix, and the determinism settings of Q009.
- **F010-VISUAL-SPECS**: screenshots of the board element (never the page) for the matrix
  of Q008 (L002), compared with the committed baselines only in the Linux image; on any
  other machine the visual tests are skipped with a message that says how to run them
  (Q010).
- **F011-AXE-SPEC**: on every profile, one axe scan per preset of the page showing the
  drawing cases in that preset, and one of the default page; on Chromium, one scan per
  preset of the page showing every fixture. Any violation fails with its rule id, its
  help text and how many elements it hits (Q013).
- **F012-FUNCTIONAL-SPECS**: in every browser: the default page shows the opening in all
  six presets; `fixture=drawing-cases` shows the five drawing cases; the URL selects the
  boards and the form changes the URL; unknown values fall back with a notice; boards
  keep points at least 24 px wide at the profile's width; the arrow keys move the focus
  over a board. On Chromium, `fixture=all` lists every fixture in catalogue order.
- **F013-BASELINE-INVENTORY**: a test checks that each profile's baseline folder holds
  exactly the files of the matrix: none missing, none left over (Q014).
- **F014-LINUX-IMAGE**: `frontend/e2e/Dockerfile` builds, from the repository root and a
  Dockerfile-specific allowlist, an image on `mcr.microsoft.com/playwright:v<version>-noble`
  with the frontend, its dependencies (`npm ci`, cached until the lockfile changes) and
  `contracts/fixtures/`; `<version>` is the exact `@playwright/test` pin (Q011).
- **F015-MAKE-TARGETS**: `make e2e`, `make e2e-image`, `make e2e-docker` and
  `make e2e-update`, with help texts (L005, Q012); `make check` is unchanged.
- **F016-TOOLING**: `tsconfig.e2e.json` type-checks `e2e/` and `playwright.config.ts`;
  ESLint and Prettier cover them and ignore Playwright's outputs; Vitest collects
  `src/**/*.test.*` and `vite-plugins/**/*.test.ts` only, never the specs; `npm run e2e`
  runs Playwright; Vite's dev server may read `contracts/fixtures/` and pre-bundles the
  dependencies of both pages up front.
- **F017-DOCUMENTATION**: `frontend/README.md` (the playground, the browser suite, the
  baselines, the new folders and the layering table), the daily-workflow and setup pages,
  `AGENTS.md` (the Playwright row, Docker from M1, the e2e port, `make e2e` in the Quick
  Reference), `.claude/rules/frontend.md` (the dev and fixtures folders), `make help`.

**Non-Functional Requirements**

- **N001-NO-PRODUCTION-FOOTPRINT**: nothing of the playground or the fixtures reaches the
  production bundle (F001, F007, F008); the production page and `src/main.tsx` do not
  change.
- **N002-DETERMINISTIC-SHOTS**: two runs of the suite in the image give the same pixels:
  fixed viewport, device scale factor and colour scheme, reduced motion, animations and
  the caret off, fonts settled, a stable screenshot before comparison (Q009).
- **N003-SMALL-BASELINES**: about 5 MB at most in all, every PNG well under the 500 KB
  pre-commit limit; the real total is recorded in the plan.
- **N004-ACCESSIBLE-PLAYGROUND**: the page itself passes axe in every preset: landmarks, an
  `h1`, native labelled controls, text only on `ui.surface`, no change of context on
  input, and board targets at least 24 px (WCAG 2.5.8) (TY720, TY722).
- **N005-BROWSER-FREE-CHECK**: `make check` and the Vitest suite start no browser and stay
  within seconds (Y411, Z305).
- **N006-TYPED-AND-LINTED**: the specs, their support modules and the configuration are
  strict TypeScript, linted with `--max-warnings=0` and formatted at 88 columns (TY100,
  TY603).
- **N007-SAFE-DOCKER**: no host bind mounts or volumes, no `--privileged`, no deletion of
  images or containers; files leave the container as a tar stream on standard output.
- **N008-ISOLATED-TESTS**: every browser test opens its own page and can run alone, in any
  order, in parallel (Y410, Z302).

**Dependencies**

- **D001-BG-15-BOARD**: `Board` and its `label` prop for several boards on a page (BG-15
  E011); its names for the functional checks.
- **D002-BG-16-THEMES**: `THEME_PRESETS`, `THEME_PRESET_IDS`, `isThemePresetId`,
  `defaultThemePreset`, `ThemeProvider` and `usePreferredColorScheme`; the contrast
  checks that keep text on `ui.surface` readable.
- **D003-FIXTURES**: the 5 drawing cases of `board-positions.json` (BG-14) and the 61
  goldens of `contracts/fixtures/golden-positions.json` (BG-8), parsed by
  `parseBoardFixtures`.
- **D004-NEW-PACKAGES**: `@playwright/test` 1.65.2 (released 2026-12-01, with
  `playwright` and `playwright-core` 1.65.2 of the same day) and `@axe-core/playwright`
  4.14.1 (released 2026-11-24; its `axe-core` 4.14.1, of 2026-11-16, was already in the
  lockfile through `eslint-plugin-jsx-a11y`). Both exact, dev-only, from the public
  registry, at least 14 days old (`npm install --min-release-age=14` chose them).
- **D005-PLAYWRIGHT-IMAGE**: `mcr.microsoft.com/playwright:v1.65.2-noble` (Ubuntu 24.04,
  Node 26, the browsers of 1.65.2), run as `linux/amd64` (Q011).
- **D006-BG-18-WORKFLOW**: runs `make e2e-docker` on pull requests and nightly, and uploads
  `frontend/playwright-report` and `frontend/test-results` on failure.
- **D007-BG-30-GAME-E2E**: adds specs to `frontend/e2e/` on the same configuration and
  projects; its server-backed tests can live beside the playground's.
- **D008-BG-26-ROUTER**: TanStack Router may turn the playground into a dev-only route
  later; the page and its URL parameters stay the same.

**Edge Cases**

- **E001-UNKNOWN-FIXTURE**: `fixture=nope` shows the default fixture and the notice
  `Unknown fixture "nope": showing opening.`
- **E002-UNKNOWN-PRESET**: `preset=nope` shows all presets and
  `Unknown preset "nope": showing all presets.`
- **E003-UNKNOWN-ORIENTATION**: `viewer=red` or `home=up` fall back to White and the
  right, each with its notice.
- **E004-EMPTY-OR-REPEATED**: an empty value is the default, without notice; a repeated
  parameter uses its first value (`URLSearchParams.get`).
- **E005-WHOLE-PRODUCT**: `fixture=all&preset=all` draws 396 boards; slow in development
  mode but allowed, and never the default.
- **E006-NOT-IN-THE-IMAGE**: on macOS, or on Linux without `E2E_VISUAL=1`, every visual test
  is skipped with the message of Q010; the functional, axe and inventory tests run.
- **E007-MISSING-BASELINE**: in the image (`CI=1`), a missing baseline fails its test and is
  not written (`updateSnapshots: "none"`); the inventory test names it everywhere.
- **E008-LEFTOVER-BASELINE**: a baseline whose case left the matrix (a renamed fixture)
  fails the inventory test, which names it.
- **E009-PORT-IN-USE**: the e2e port is taken by something else: Vite's `strictPort` stops
  the server and Playwright reports it; a running e2e server is reused outside CI.
- **E010-NO-DOCKER**: without a Docker daemon, the image targets fail with Docker's own
  message; `make e2e` does not need Docker.
- **E011-PHONE-WIDTH**: at 390 px the board fills the screen, its points stay at least
  24 px wide, and axe's target-size rule passes.
- **E012-BLACK-AT-THE-BOTTOM**: `viewer=black&home=left` draws every board from Black's
  side with its home on the left; names follow Black's numbering (BG-15 E008, E009).

**Out of Scope**

- The CI workflow that runs the suite on pull requests and nightly (BG-18).
- Games against the server, reconnects and keyboard-only turns in browsers (BG-30).
- A router and a dev route inside the app (BG-26); a preset picker in the app (M3).
- Lighthouse budgets (M6); visual baselines of whole pages or of the home page.
- New fonts in the image: the baselines record the image's own fonts (Q009).
- Highlights in the playground: BG-27 gives them a meaning; BG-15's tests draw them.

## Technical Approach

- **A second page, not a route.** There is no router in M1, so the playground is its own
  HTML page under `frontend/dev/`, which the dev server serves at `/dev/playground` and
  `vite build` ignores. Its entry reads the URL once and renders a pure page component
  (Q001, Q004).
- **Two new folders beside the layers.** `src/dev/` holds dev-only pages and
  `src/fixtures/` the board fixtures; production layers may import neither, which the
  boundaries lint enforces, and a build plugin checks the output (Q002, Q003).
- **A thin page.** URL parsing is a pure function tested on its own; the page derives
  everything during render, keeps no state and uses the board and the theme provider as
  they are (TY702, TY713).
- **Playwright against the dev server.** The page exists only in development, so the suite
  starts `vite` on its own port. Specs are small and isolated: one page per test, found
  by role and name; a support folder holds the matrix, the fixture ids and the screenshot
  procedure (Y412).
- **Baselines from one Linux image.** Visual comparisons run only in the official
  Playwright image at the runner's exact version; elsewhere they are skipped. Make
  targets build the image from the repository root, run the suite inside, and bring the
  report or the baselines back as tar streams (Q010 to Q012).
- **Libraries.** `@playwright/test` and `@axe-core/playwright` only (D004).

### Related ADRs

- `ADR-007-svg-board-html-overlay.md`: the board under test; its visual baselines and axe
  scans were planned here.
- `ADR-008-theme-system.md`: one provider per board, scoped variables, the presets.
- `ADR-002-layering-and-package-boundaries.md`: the production layers are unchanged;
  `src/dev` and `src/fixtures` sit beside them, as `src/test` does, outside production.
- `ADR-001-toolchain-and-workspace.md`: the toolchain the new tools join.
- No new ADR: the decisions below concern the test suite of the frontend only.

### Code Quality Considerations (Coding Standards IDs)

- **Playground** (`src/dev/playground`): TY700, TY702, TY705, TY706, TY713, TY720,
  TY722; avoid TZ400, TZ410, TZ420. Parsing: TY105, TY106, TY300, TY302, TY405; avoid
  TZ102, TZ103.
- **Layering**: TY204 and Z308 (fixtures and dev pages never in production code), Y102.
- **Browser suite**: Y406, Y410, Y411, Y412, Z301, Z302, Z305, TY603 (names that state the
  behaviour), TY740 (role and name queries; the board drawing has no role, so screenshots
  target the named board group).
- **Build guard and tooling**: TY100, TY101, TY302, Y300; avoid Z109 (no magic strings
  spread around: the dev-only folders are listed once).

## Detailed Component Design

- **C001-PLAYGROUND-PAGE** (`frontend/dev/playground.html`): the dev-only HTML page: `lang`,
  `viewport`, `color-scheme`, a title (`Board playground · Backgammon AI`), `#root`, and the
  module script `/src/dev/playground/main.tsx`.
- **C002-PLAYGROUND-ENTRY** (`src/dev/playground/main.tsx`): loads the global styles, parses
  `window.location.search` with A001 and renders `<StrictMode><Playground selection /></StrictMode>`
  into `#root`, throwing if the page has none (as `src/main.tsx` does).
- **C003-PLAYGROUND-SELECTION** (`src/dev/playground/playground-selection.ts`): the catalogue
  and the URL.
  - **A001-SELECTION**: `PLAYGROUND_FIXTURE_GROUPS` (`drawing-cases`, `Drawing cases`,
    then `goldens`, `Engine goldens`), `FixtureGroupKey`, `FixtureChoice` (a fixture id,
    a group key or `all`), `PLAYGROUND_FIXTURES` (both groups, in that order);
    `parsePlaygroundSelection(search: string): PlaygroundSelection` (M001, L001);
    `selectedFixtures(selection)`, `selectedPresets(selection)`; `boardLabel(fixture,
    preset)` (`<id> in <name>`); the parameter names and the `all` value as constants.
  - **Follows:** TY105, TY106, TY302, TY405. **Avoids:** TZ103.
- **C004-PLAYGROUND** (`src/dev/playground/Playground.tsx`): the page.
  - **A002-PLAYGROUND**: `Playground({ selection }: PlaygroundProps)`. It renders a
    `ThemeProvider` for the page (F005) holding a `header` (the `h1` `Board playground`
    and one line on what the page is), and a `main` with the form (C013), the notices
    (a list, when any), a count line (`6 boards`) and a list of boards (F003, F006).
  - State: none; the system colour scheme through `usePreferredColorScheme`.
  - **Follows:** TY700, TY702, TY705, TY706, TY713, TY720, TY722. **Avoids:** TZ400,
    TZ410.
- **C005-FIXTURES** (`src/fixtures/`): moved from `src/test/fixtures/` with their history:
  `board-positions.json`, `board-fixtures.ts` (`BOARD_FIXTURES`, `boardFixture`),
  `golden-fixtures.ts` (`GOLDEN_FIXTURES`, its glob path one level shorter) and its test.
  - **A003-FIXTURES**: unchanged exports; the importers' paths change.
- **C006-DEV-ONLY-GUARD** (`frontend/vite-plugins/dev-only-guard.ts`): the build check.
  - **A004-GUARD**: `devOnlyGuard(): Plugin` (build only; the root from Vite's resolved
    config, the check in `generateBundle`);
    `findDevOnlyOutput(outputs, devOnlyRoots): readonly string[]`, pure, one message per
    leaked module or extra page (L004); `DEV_ONLY_PATHS`, the three folders, relative
    to the frontend.
  - **Follows:** TY101, TY302, Y300.
- **C007-PLAYWRIGHT-CONFIG** (`frontend/playwright.config.ts`): projects (Q007), the dev
  server (Q006), `snapshotPathTemplate` `{testDir}/__screenshots__/{projectName}/{arg}{ext}`,
  `expect.toHaveScreenshot` and `use` settings (Q009), `updateSnapshots` `none` in CI and
  `missing` elsewhere, `forbidOnly` in CI, one retry and four workers when `CI` is set
  (Q017, Q019), list and HTML reporters, traces kept on failure; the specs that walk every fixture (`*-fixtures.spec.ts`) run on
  Chromium only (`testIgnore` elsewhere).
- **C008-E2E-SUPPORT** (`frontend/e2e/support/`):
  - **A005-SUPPORT**: `fixtures.ts`: `DRAWING_CASE_IDS`, `GOLDEN_IDS` and `FIXTURE_IDS`,
    read from the two fixture files and parsed with `parseBoardFixtures` (Q015);
    `playground.ts`: `playgroundUrl(query)`, `boardName(fixtureId, presetName)` (the
    page's format; the page's own `boardLabel` cannot be imported, since its module
    loads the Vite-only fixture loaders), `boardByName(page, name)` (exact match) and
    `boardsOnPage(page, count)`; `visual-matrix.ts`: `BASELINE_FOLDER`, `VisualCase`
    (M002), `PRESET_CASES`, `FIXTURE_CASES`, `FIXTURE_CASES_PROJECT`, `isMirrored`,
    `baselineSegments(case)`, `expectedBaselines(project)` (L002); `visual.ts`:
    `VISUAL_COMPARISONS`, `VISUAL_SKIP_MESSAGE`, `skipOutsideTheImage()`,
    `expectBoardToMatchItsBaseline(page, case)` (L003); `axe.ts`: `axeViolations(page)`,
    which runs axe as Q013 says and attaches its full results to the report.
- **C009-E2E-SPECS** (`frontend/e2e/`): on every profile, `playground.spec.ts` (I004 to
  I006), `accessibility.spec.ts` (I003), `visual-presets.spec.ts` (I001) and
  `baselines.spec.ts` (I007); on Chromium only, `playground-fixtures.spec.ts` (I004),
  `accessibility-fixtures.spec.ts` (I003) and `visual-fixtures.spec.ts` (I002).
- **C010-E2E-IMAGE** (`frontend/e2e/Dockerfile`, `frontend/e2e/Dockerfile.dockerignore`): the
  image of F014; `ENV CI=1 E2E_VISUAL=1`; the default command runs the whole suite.
- **C011-MAKE-TARGETS** (`Makefile`): L005; the image tag is
  `backgammon-ai-e2e:<@playwright/test version>`.
- **C012-TOOLING**: `eslint.config.js` (the `dev` and `fixtures` elements and their
  policies; Playwright's outputs ignored), `tsconfig.e2e.json` and its reference in
  `tsconfig.json`, `tsconfig.node.json` (the plugin folder), `vite.config.ts` (the guard,
  `server.fs.allow`, `optimizeDeps.entries`, the Vitest include), `package.json`
  (`e2e` script).
- **C013-PLAYGROUND-FORM** (`src/dev/playground/PlaygroundForm.tsx`): the controls of F004.
  - **A006-PLAYGROUND-FORM**: `PlaygroundForm({ selection, className })`: the native `GET`
    form and its four labelled selects, starting on the selection; its own component so
    that its tests render no board.
  - **Follows:** TY700, TY702, TY720, TY722.

**L001-SELECTION-PARSING**: read each parameter with `URLSearchParams.get`. Missing or
empty: the default. `all` (for `fixture` and `preset`): every item. A known value: that
item (`isThemePresetId` for presets; a catalogue lookup for fixtures; `isSide`; `right`
or `left`). Anything else: the default, and one notice that quotes the value and says
what is shown instead. The parser never throws.

**L002-VISUAL-MATRIX** (Q008): a case is a fixture, a preset and an orientation.

| Set | Fixtures | Presets | Orientation | Profiles | Baselines |
|---|---|---|---|---|---|
| Presets | the 5 drawing cases | all 6 | White at the bottom, home right | all 4 | 5 × 6 × 4 = 120 |
| Goldens | the 61 engine goldens | Classic Tournament | White at the bottom, home right | Chromium | 61 |
| Mirrored | the 5 drawing cases | Colour-blind Safe | Black at the bottom, home left | Chromium | 5 |

186 baselines. Every fixture has at least one (the goldens one, the drawing cases 26
each), every preset has at least one on every profile, and the full fixture × preset
product is taken where colours meet every part of the drawing: the drawing cases.

**L003-SCREENSHOT-PROCEDURE**: open the case's single-board URL; wait until the board
group (found by role and name) is visible and `document.fonts.ready` resolves; then
`expect(board).toHaveScreenshot(segments)`, which waits for two identical consecutive
shots before comparing. Only the board's box is captured.

**L004-BUILD-GUARD**: for every output of the bundle: a chunk fails when one of its
module ids, with any query or virtual prefix removed, lies under one of the dev-only
folders; an asset fails when it is an HTML file other than `index.html`. All failures
are reported together in one build error.

**L005-DOCKER-ROUND-TRIP**:

| Target | Does |
|---|---|
| `make e2e` | `npm --prefix frontend run e2e`: every project on this machine; visual tests skip outside the image |
| `make e2e-image` | `docker build --platform linux/amd64 -f frontend/e2e/Dockerfile --build-arg PLAYWRIGHT_VERSION=<pin> -t backgammon-ai-e2e:<pin> .` |
| `make e2e-docker` | builds the image, runs `npx playwright test` in it (`docker run --rm --ipc=host`), and streams `playwright-report/` and `test-results/` back into `frontend/` as a tar archive; fails when the suite fails |
| `make e2e-update` | builds the image, runs the visual specs with `--update-snapshots` (changed and missing baselines), and streams `e2e/__screenshots__/` back into `frontend/e2e/` |

Playwright's own output goes to standard error, the archive to standard output, and
`pipefail` keeps the suite's status.

## Data Model

- **M001-PLAYGROUND-SELECTION**: read-only: `fixture` (`FixtureChoice`: a `FixtureId`, a
  group key or `all`), `preset` (`ThemePresetId` or `all`), `viewer` (`Side`), `homeSide`
  (`HomeSide`) and `notices` (one sentence per unknown value). **V001-KNOWN-VALUES**:
  `fixture` is in the catalogue or a group key, `preset` in `THEME_PRESET_IDS`, or
  either is `all`; `all` and the group keys are never fixture ids.
- **M002-VISUAL-CASE**: `{ fixtureId, presetId, viewer, homeSide }`, all read-only, and its
  baseline: `<preset>/<fixture>.png`, or `<preset>/<fixture>--black-left.png` when mirrored.
  **V002-UNIQUE-BASELINES**: no two cases of one profile share a baseline.
- **M003-URL-PARAMETERS**:

  | Parameter | Values | Default | Example |
  |---|---|---|---|
  | `fixture` | a fixture id, `drawing-cases`, `goldens`, or `all` | `opening` | `fixture=bear-off` |
  | `preset` | a preset id, or `all` | `all` | `preset=midnight` |
  | `viewer` | `white`, `black` | `white` | `viewer=black` |
  | `home` | `right`, `left` | `right` | `home=left` |

- **M004-BASELINE-LAYOUT**: `frontend/e2e/__screenshots__/<project>/<preset>/<fixture>[--black-left].png`,
  one folder per profile, no platform suffix (Q010).

## Testing Strategy

**Unit Test Scenarios** (Vitest, jsdom)

- **U001-SELECTION-DEFAULTS**: an empty query gives `opening`, all presets, White, right,
  no notice (F002).
- **U002-SELECTION-VALUES**: each parameter with a known value, the two group keys, and
  `all` (F002, M003).
- **U003-SELECTION-FALLBACKS**: unknown values fall back with their notices; empty and
  repeated values (E001 to E004).
- **U004-CATALOGUE**: 66 fixtures in two keyed groups, drawing cases first, ids unique,
  none equal to `all` or a group key; `selectedFixtures` and `selectedPresets` for one,
  for a group and for all (F003, V001).
- **U005-PLAYGROUND-BOARDS**: the default page draws the opening in six presets, named
  `opening in <preset>`; one fixture in one preset draws one board; captions (F003).
- **U006-PLAYGROUND-FORM** (the form alone): a `GET` form with four labelled selects that start on the
  selection; `All fixtures`, `All drawing cases`, `All engine goldens`, then every
  fixture in its option group; every preset; the `Show` button (F004).
- **U007-PLAYGROUND-THEME**: the page wears the selected preset; with all presets, Classic
  Tournament when the system is light and Midnight when dark (F005).
- **U008-PLAYGROUND-ORIENTATION**: Black at the bottom changes the boards' names to Black's
  numbering (E012).
- **U009-PLAYGROUND-NOTICES**: notices are listed when the URL had unknown values (E001).
- **U010-BUILD-GUARD**: `findDevOnlyOutput`: a clean bundle passes; a chunk with a module
  of each dev-only folder, with a query suffix or a virtual prefix, and an extra HTML page
  are each reported; a module whose path only resembles a dev-only folder passes (F008).
- **U011-FIXTURE-LOADERS**: the moved golden test (61 goldens) and every existing importer
  pass from the new location (F007).

**Integration Test Scenarios** (Playwright, every profile unless stated)

- **I001-VISUAL-PRESETS**: the 5 drawing cases in the 6 presets match their baselines
  (S004, L002).
- **I002-VISUAL-FIXTURES** (Chromium): the 61 goldens in Classic Tournament and the 5
  mirrored drawing cases in Colour-blind Safe match their baselines (S004).
- **I003-AXE**: no violations on `?fixture=drawing-cases&preset=<id>` for each preset,
  nor on the default page; on Chromium, none on `?fixture=all&preset=<id>` for each
  preset either (S005).
- **I004-PLAYGROUND-IN-BROWSERS**: the default page; `fixture=drawing-cases` with one
  preset shows the five drawing cases in order (on Chromium, `fixture=all` shows the 66
  fixtures in order); the URL's selection reaches the boards and the selects; choosing
  another preset and pressing `Show` changes the URL and the board; an unknown value
  shows its notice (S001, F002 to F004).
- **I005-POINT-WIDTH**: on each profile, the board is `min(405, screen width)` wide and
  every point button at least 24 px wide (F006, E011).
- **I006-KEYBOARD**: focusing a board's first point and pressing ArrowUp moves the focus to
  point 24, in every engine (BG-15 L002, real focus).
- **I007-BASELINE-INVENTORY**: each profile's baseline folder holds exactly its cases'
  files (F013, E007, E008).
- **I008-PRODUCTION-BUILD**: `npm run build` passes with the guard and emits one HTML page
  and no playground code; importing the playground from `src/main.tsx` makes it fail,
  naming the module (demonstrated once, recorded in the plan) (S002).

**Test Data Requirements**

- **T001-DRAWING-CASES**: `src/fixtures/board-positions.json`: opening, bear-off, on-the-bar,
  tall-stack, all-borne-off (every cube owner, both dice rollers, both sides on the bar,
  tall stacks, a full tray).
- **T002-GOLDENS**: `contracts/fixtures/golden-positions.json`, 61 positions.
- **T003-PRESETS**: the six presets of BG-16.
- **T004-BASELINES**: `frontend/e2e/__screenshots__/`, produced by `make e2e-update`.

## Risk Assessment

- **R001-ARCHITECTURE-DRIFT**: the baselines are rendered on `linux/amd64` under emulation
  on an Apple Silicon Mac, while CI runs on real x86-64. Impact: medium (anti-aliasing
  could differ by a few levels). Probability: low. Mitigation: the same image and
  platform; a small colour threshold; BG-18's first run confirms; if it fails, BG-18
  regenerates the baselines in CI with `make e2e-update` (Q011).
- **R002-DEV-SERVER-RELOADS**: Vite can reload a page when it discovers a dependency late.
  Impact: flaky tests. Mitigation: `optimizeDeps.entries` lists both pages, so the
  dependencies are pre-bundled before the first test.
- **R003-PLAYWRIGHT-UPGRADES**: a new `@playwright/test` (Dependabot) changes the image and
  the browsers, so the baselines change. Impact: a failing suite on the upgrade PR.
  Mitigation: the tag follows the pin; the upgrade PR runs `make e2e-update` and commits
  the new baselines.
- **R004-TARGET-SIZE**: a board narrower than 390 px has points under 24 px, which fails
  WCAG 2.5.8 in axe. Mitigation: F006 and I005.
- **R005-REPOSITORY-GROWTH**: every baseline change adds PNGs to the history. Mitigation:
  element screenshots at CSS scale, the matrix of Q008, the size recorded in the plan.
- **R006-AXE-INCOMPLETE**: axe cannot judge text over images or gradients and reports it as
  "incomplete", not as a violation. Mitigation: all text on `ui.surface` (F005);
  BG-16's contrast checks cover the drawing.
- **R007-EMULATION-SPEED**: the suite is slower under amd64 emulation. Mitigation: element
  screenshots of single-board pages, parallel workers.
- **R008-NATIVE-BROWSER-BUILDS**: a Playwright browser build may not start on a given
  machine (found while implementing: Firefox 159 does not start on macOS 27.2.1, even by
  hand, "Could not find profile folder"). Impact: `make e2e` cannot cover that browser
  there. Mitigation: the image runs every browser; the image is the reference.

## Open Questions

All questions were decided while writing this spec (non-interactive run), except Q016 to
Q019, decided while implementing. Q002, Q006, Q008, Q011, Q012 and Q016 need the owner's
confirmation.

### Q001-DEV-ONLY-ENTRY

**Question:** How does `/dev/playground` exist in development and not in production, with
no router in M1?

**Decision:** a second HTML page, `frontend/dev/playground.html`, whose module script is
`src/dev/playground/main.tsx`. Vite's dev server serves it at `/dev/playground`; `vite
build` builds only `index.html`, its default input.

**Rationale:** the exclusion is structural: nothing depends on `import.meta.env.DEV`
being replaced and the dead branch dropped, and `src/main.tsx` and `App` stay as they
are. The guard of Q003 proves the result.

**Impact:** the page reloads to change its selection (Q004). BG-26 can keep the page or
turn it into a dev-only route.

### Q002-DEV-AND-FIXTURES-FOLDERS

**Question:** Where do the playground and the fixture loaders live, now that a non-test
module needs the fixtures (`src/test` may only be imported by test files)? The ticket
proposed `src/app/`.

**Decision:** two new boundaries elements beside the layers: `src/dev/` (dev-only pages;
may import `shared`, `domain`, `styles` and `fixtures`) and `src/fixtures/` (the board
fixtures and their loaders, moved from `src/test/fixtures/`; may import `domain`). Test
files and test utilities may import `fixtures`. `app`, `features`, `shared` and
`domain` may import neither.

**Rationale:** the lint now says what Z308 asks: fixtures and dev pages never reach
production code. Inside `src/app`, the playground could import fixtures only if the app
could too. The production layering of ADR-002 is unchanged.

**Impact:** five test files change an import path; BG-14 Q008's "fixtures never reach
production code" now holds through the lint and the build guard instead of `src/test`.

### Q003-PROOF-OF-EXCLUSION

**Question:** How is "excluded from production builds" proved?

**Decision:** `devOnlyGuard`, a build-only Vite plugin that fails `vite build` when an
output chunk holds a module of `src/dev/`, `src/fixtures/` or `contracts/fixtures/`, or
when the output has an HTML page other than `index.html`. Its check is a pure function
with unit tests; one deliberate leak is demonstrated and recorded.

**Rationale:** it checks the output itself, by module, on every build (CI's frontend job
builds), without a separate script or string markers.

**Impact:** `npm run build` fails loudly on a leak, naming the module. Tailwind scans every
source file, so the playground's utility classes do reach the production CSS (13.32 kB
before, 14.89 kB after; 0.39 kB more gzipped): generic utilities, not playground code.

### Q004-SELECTION-IN-THE-URL

**Question:** How do the fixture and preset selection live in the URL?

**Decision:** the query parameters of M003, read once when the page loads (L001); the
page changes them only through a native `GET` form with a `Show` button. `all` is a
value of `fixture` and `preset`, and `fixture` also takes a group: `drawing-cases` or
`goldens`. Unknown values fall back to the default with a notice. Default page: the
opening in all six presets.

**Rationale:** no router, no history code and no state: the URL is the state, back and
forward work, and every view has a link. An explicit button avoids a change of context
on input (WCAG 3.2.2). The default shows the presets side by side (BG-16's manual test)
without drawing all 396 boards.

**Impact:** tests open URLs directly; changing the selection reloads the page.

### Q005-BOARD-SIZE-ON-THE-PAGE

**Question:** How large is each board?

**Decision:** 405 px wide where it fits (25 px per diameter: 405 × 300, points 25 px), the
full screen width below that, with no side padding on phones.

**Rationale:** whole-pixel geometry on desktops; a phone shows the 390 px case of FR-401;
no board ever has points under 24 px, which axe's target-size rule (WCAG 2.5.8) checks.

**Impact:** desktop baselines are 405 × 300; the iPhone's are 390 × 289.

### Q006-E2E-SERVER

**Question:** What does the suite run against, and where?

**Decision:** the Vite dev server, started by Playwright's `webServer` with
`npm run dev -- --port 3100` and checked at `/dev/playground`; reused when already running,
except in CI.

**Rationale:** the playground exists only in development. Its own port keeps the suite from
reusing a `make dev` server of another checkout or worktree on port 3000, and leaves
`make dev` free while the suite runs.

**Impact:** `AGENTS.md` lists port 3100. BG-30 adds a server-backed `webServer` entry
when the API exists.

### Q007-PROFILES

**Question:** Which browsers and which mobile profile?

**Decision:** `chromium` (Desktop Chrome), `firefox` (Desktop Firefox) and `webkit`
(Desktop Safari), each at 1280 × 720 with a device scale factor of 1 (Desktop Safari's
default of 2 is pinned to 1); and `mobile-safari`: Playwright's iPhone 13 (390 × 664,
scale 3, touch, mobile viewport, WebKit).

**Rationale:** the iPhone 13 is exactly the 390 px phone of FR-401, and iOS browsers all
run WebKit, so it adds a touch, mobile-viewport engine to the three desktop ones. A
Pixel profile would add Chromium a second time, at 412 px.

**Impact:** baselines are captured at CSS scale (`scale: "css"`), so the iPhone's are
390 px wide, not 1,170.

### Q008-VISUAL-MATRIX

**Question:** The acceptance criterion says "Visual baselines for every fixture in all six
presets are committed". Taken as the full product on every profile, that is 66 fixtures ×
6 presets × 4 profiles = 1,584 PNGs (396 on each profile). Which baselines are
committed?

**Decision:** the 186 baselines of L002: the five drawing cases in all six presets on all
four profiles (120); the 61 goldens in Classic Tournament on Chromium (61); the five
drawing cases mirrored (Black at the bottom, home on the left) in Colour-blind Safe on
Chromium (5).

**Rationale:** the product adds signal where the presets' colours meet every part of the
drawing, and that is what the drawing cases are for: every cube owner, the dice of both
sides, both sides on the bar, tall stacks with their counts and a full tray. The goldens
add positions, which test the geometry; one preset shows a misplaced checker as well as
six do. Every fixture has a baseline, every preset appears on every profile, the mirrored
layout and the markers are covered, and the total stays about 5 MB at most. Reviewers
should know that "every fixture in all six presets" holds for the drawing cases only;
the goldens have one preset each.

**Impact:** `e2e/support/visual-matrix.ts` defines the three sets; adding a preset adds 25
baselines, a drawing case 25, a golden 1.

### Q009-DETERMINISM

**Question:** What keeps the screenshots identical from run to run?

**Decision:** in `use`: `colorScheme: "light"`, `reducedMotion: "reduce"`, fixed viewports
and scale factors (Q007); in `toHaveScreenshot`: `animations: "disabled"`,
`caret: "hide"`, `scale: "css"`; before each shot the board is visible and
`document.fonts.ready` has resolved, and Playwright waits for two identical consecutive
shots. The image's fonts are used as they are (its `system-ui` is WenQuanYi Zen Hei).

**Rationale:** the board has no animation yet, but BG-28 adds some; the rest removes every
source of variation the browser offers.

**Impact:** see Q012 for the comparison threshold.

### Q010-LINUX-BASELINES-ONLY

**Question:** How do visual comparisons run only against the Linux baselines, and what
happens on a Mac?

**Decision:** baselines have no platform suffix (`{testDir}/__screenshots__/{projectName}/{arg}{ext}`).
Visual tests run only when `E2E_VISUAL=1`, which the image sets; anywhere else they are
skipped with "Visual baselines come from the Linux image: run make e2e-docker to compare
them, make e2e-update to regenerate them."

**Rationale:** a Mac renders fonts and anti-aliasing differently, so comparing there would
always fail, and writing Mac baselines would make CI fail. A Linux runner outside the
image has other fonts too, so the switch is explicit rather than `process.platform`.

**Impact:** `make e2e` runs the functional, axe and inventory tests on every profile and
reports the visual ones as skipped. BG-18 runs `make e2e-docker`, or runs the suite in the
image as a job container with `E2E_VISUAL=1`.

### Q011-LINUX-IMAGE

**Question:** Which image, built how, and for which platform?

**Decision:** `mcr.microsoft.com/playwright:v<version>-noble`, where `<version>` is read from
`frontend/package.json` by the Makefile, so the image's browsers always match the test
runner. The build context is the repository root, filtered by
`frontend/e2e/Dockerfile.dockerignore` (an allowlist: `frontend/` without its outputs and
`node_modules`, and `contracts/fixtures/`); `package.json` and the lockfile are copied
and installed before the sources, so `npm ci` is cached. The platform is pinned to
`linux/amd64`. The local tag is `backgammon-ai-e2e:<version>`.

**Rationale:** the ticket asks for baselines made in the image CI uses; GitHub's runners
are x86-64, and Chromium's rasteriser can differ between ARM and x86, so the baselines
are made on amd64 even on an Apple Silicon Mac (under emulation, slower but consistent).

**Impact:** Docker is needed from M1 for the visual baselines (not for `make e2e`).
R001 covers the remaining difference between emulated and real x86-64.

### Q012-THRESHOLD

**Question:** How strict is the comparison?

**Decision:** `threshold: 0.05` (per-pixel colour distance in YIQ, Playwright's default is
0.2) and `maxDiffPixels: 0`.

**Rationale:** two runs in the image are pixel-identical (measured, see the plan), so a
loose tolerance would only hide real changes: at 0.2 a pixel may change its brightness by
about a fifth and still pass. 0.05 still absorbs off-by-a-few anti-aliasing differences
between machines (R001), and any geometry or colour change moves whole edges or regions.

**Impact:** a changed token or a moved part fails; BG-18 revisits the value only with
evidence from CI.

### Q013-AXE-SCOPE

**Question:** What do the axe scans cover?

**Decision:** on every profile, for each preset, the page with the five drawing cases in
that preset (`?fixture=drawing-cases&preset=<id>`: the page around the boards, the form
and five boards that hold, between them, every kind of element a board has), and the
default page. On Chromium, for each preset, the page with every fixture
(`?fixture=all&preset=<id>`, 66 boards). axe runs with its default rules (WCAG 2.0 to 2.2
A and AA, and best practices) plus `target-size` (WCAG 2.5.8), which axe's defaults
leave off; nothing is disabled or excluded.

**Rationale:** the preset is what changes colours, and the engine what changes rendering
and layout (the 24 px targets on the iPhone); the fixtures change only the boards' names
and images, so every fixture is scanned once per preset, on one engine. One scan per
preset reports each preset on its own. `target-size` checks FR-401's 24 px points the way
WCAG 2.2 does (found off by default while implementing: axe listed it neither as passed
nor as inapplicable). A first design scanned the 66-board page on every profile: in the
image, under amd64 emulation, those pages timed out or crashed the browsers.

**Impact:** 7 scans per profile and 6 more on Chromium, each attaching axe's full results
to the report. A failure lists `<rule id>: <help> (<n> elements)`. axe reports the
contrast of the numbers drawn in the SVG as "incomplete" (the overlay covers them, so it
cannot see their background); BG-16's contrast tests cover those pairs (R006). The
playground gained the group values `drawing-cases` and `goldens` for these scans, which
the form offers too.

### Q014-BASELINE-INVENTORY

**Question:** How do leftover baselines (a renamed fixture) get noticed, since
`--update-snapshots` writes files but never deletes them?

**Decision:** `baselines.spec.ts` compares each profile's folder with the matrix and fails
on missing and on unexpected files, naming them. It runs everywhere, since it reads
files only. `make e2e-update` never deletes files on the host; you delete what the test
names.

**Rationale:** keeps the repository free of dead PNGs without a destructive make target.

**Impact:** one test per profile.

### Q015-FIXTURE-IDS-IN-THE-SPECS

**Question:** The specs need the fixture ids when Playwright collects them, but the
loaders use Vite's `import.meta.glob`, which Playwright's Node runtime does not have.

**Decision:** `e2e/support/fixtures.ts` reads the two fixture files with Node and parses
them with the domain's `parseBoardFixtures`; preset ids and names come from
`src/domain/theme`. The loaders stay the only `src` code that knows the files' paths.

**Rationale:** one parser and one preset list for the app, the tests and the specs; a
second reader of two paths is the smallest cost.

**Impact:** moving a fixture file means updating both readers (the README says so).

### Q016-INTERCEPTED-TLS

**Question:** (Found while building the image.) On a network whose proxy intercepts TLS,
`npm ci` in the image fails (`UNABLE_TO_GET_ISSUER_CERT_LOCALLY`): the host trusts the
proxy's root certificate through `NODE_EXTRA_CA_CERTS`, the image does not. How does the
image install its packages without weakening TLS or mounting host files?

**Decision:** `make e2e-image` reads the file `NODE_EXTRA_CA_CERTS` names (nothing when it
is unset) into an environment variable and passes its content as the optional BuildKit
secret `npm-ca`; the `npm ci` step points `NODE_EXTRA_CA_CERTS` at it when it is not
empty.

**Rationale:** TLS stays verified; Docker gets the certificate's content, never a host
path; a secret is visible to that one step and is not stored in the image or its
history. On GitHub's runners the secret is empty and nothing changes.

**Impact:** a few lines in the Dockerfile and the Makefile; checked: the image has no
`/run/secrets` and its history holds no certificate.

### Q017-WORKERS-IN-THE-IMAGE

**Question:** (Found while running the suite in the image.) How many browsers run at once?

**Decision:** four workers when `CI` is set (the image, and CI runners); Playwright's
default (half the processor cores) elsewhere.

**Rationale:** the default gave seven workers in the image on this Mac (14 cores), and the
Docker VM (8 GB, amd64 emulation) ran short: pages crashed and tests timed out. With four,
the container peaked at 6.2 GB and nothing crashed for lack of resources. GitHub's
runners have four cores, so the cap costs CI nothing.

**Impact:** a full run in the image takes about nine minutes here under emulation.

### Q018-NO-EVALUATEALL-ON-ROLE-LOCATORS

**Question:** (Found while running the suite in the image.) A Firefox test crashed its page
on every run. Why, and what do the specs do instead?

**Decision:** in Playwright's Firefox (1.65.2, Firefox 159), `locator.evaluateAll` on a
locator found by role crashes the page, whatever the page and the function (bisected in a
throwaway container: the same elements found by CSS, `toHaveCount`, per-element
assertions and `page.evaluate` all work). The specs never call `evaluateAll` on such a
locator: `expectBoards` checks the boards' names one by one with `toHaveAccessibleName`,
and the point widths are read one `boundingBox()` at a time.

**Rationale:** queries by role and name are the suite's rule (TY740); per-element
assertions keep it and retry on their own.

**Impact:** a comment in `e2e/support/playground.ts` explains it; a Playwright upgrade can
bring `evaluateAll` back once Firefox no longer crashes.

### Q019-ONE-RETRY-IN-CI

**Question:** (Found in the final runs in the image.) Once in a few full runs, the iPhone
profile's WebKit started but never opened a browser context, and the test timed out
before taking its screenshot. Retry, or not?

**Decision:** one retry when `CI` is set (the image, CI runners); none elsewhere.

**Rationale:** the hang is in the infrastructure (WebKit under amd64 emulation), not in
what the suite checks: rendering in the image is byte-identical from run to run, and the
axe, functional and inventory checks are deterministic, so a real failure fails its retry
too. Playwright reports a test that passed on its retry as flaky, so hangs stay visible.

**Impact:** `retries: IN_CI ? 1 : 0` in `playwright.config.ts`; BG-18 can watch the flaky
count in its reports.
