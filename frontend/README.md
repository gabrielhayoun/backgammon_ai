# Backgammon AI: frontend

The browser client of the backgammon platform. A guest starts a game against the
bot of the server's catalogue or in hot-seat on the play page, plays it in the game room, and reviews
finished games on the history page and in the replay viewer (see
[App shell and routes](#app-shell-and-routes), [Playing locally](#playing-locally) and
[History and replay](#history-and-replay)), over the session layer that talks to the server (see
[Talking to the server](#talking-to-the-server)). Under it sit the board (see
[Board](#board)), its domain model (see [Board domain](#board-domain)), the themes (see
[Themes](#themes)) and the generated API client (see [API client](#api-client)). A
guest chooses a theme, designs their own and sets the game's feel on the settings pages
(see [Preferences and settings](#preferences-and-settings) and
[Theme editor](#theme-editor)). A
dev-only playground shows every board fixture in every preset (see
[Dev playground](#dev-playground)), and a Playwright suite watches it in four browsers
(see [Browser tests](#browser-tests)).

## Stack

- React 19 with React Compiler (Babel plugin, run through `@rolldown/plugin-babel`)
- TypeScript 6, strict (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `erasableSyntaxOnly`, …)
- Vite 8: dev server and preview on <http://localhost:3000>
- Vitest 5 with jsdom, Testing Library and `@vitest/coverage-v8`; fast-check for
  property tests
- Playwright 1.65 (Chromium, Firefox, WebKit and an iPhone profile) with
  `@axe-core/playwright` for the browser suite
- ESLint 9 (typescript-eslint `strictTypeChecked`, react-hooks, react-refresh,
  jsx-a11y `strict`, boundaries) and Prettier (88 columns)
- Tailwind CSS 4 through `@tailwindcss/vite`, with the theme tokens as its only colours
  (see [Themes](#themes))
- Zod 4 for runtime validation, starting with the theme schema
- `axe-core` in component tests (jsdom), for the pages' accessibility (see
  [History and replay](#history-and-replay))
- `@hey-api/openapi-ts` (pinned exactly) for the API client generated from
  `contracts/openapi.json`: SDK, Zod schemas and TanStack Query 5 options (see
  [API client](#api-client))
- TanStack Router 1 (code-based routes) and TanStack Query 5; Zustand 5 vanilla stores
  for the live match (see [Talking to the server](#talking-to-the-server))
- MSW 2 for the REST API in component and app tests (see
  [Testing the network edge](#testing-the-network-edge))
- npm, Node 24 (see `.node-version` at the repository root)

## Scripts

Run them from `frontend/`, after `npm ci`.

| Script                  | What it does                                                                                             |
| ----------------------- | -------------------------------------------------------------------------------------------------------- |
| `npm run dev`           | Start the dev server on port 3000                                                                        |
| `npm run build`         | Type-check, then build to `dist/`                                                                        |
| `npm run preview`       | Serve `dist/` on port 3000                                                                               |
| `npm run lint`          | ESLint, failing on any warning                                                                           |
| `npm run format`        | Format every file with Prettier                                                                          |
| `npm run format:check`  | Check formatting without writing                                                                         |
| `npm run typecheck`     | `tsc -b`, no emit                                                                                        |
| `npm run test`          | Run the unit tests once                                                                                  |
| `npm run test:watch`    | Run the unit tests in watch mode                                                                         |
| `npm run test:coverage` | Run the unit tests with V8 coverage                                                                      |
| `npm run e2e`           | Run the browser suite (see [Browser tests](#browser-tests))                                              |
| `npm run e2e:stack`     | Play games against a running app (see [Stack suite](#stack-suite))                                       |
| `npm run e2e:native`    | Start the app and play the stack suite in Chromium, with no Docker (see [Stack suite](#stack-suite))     |
| `npm run gen:api`       | Regenerate the API client (see [API client](#api-client))                                                |
| `npm run size`          | Check `dist/` against `budgets.json` (see [Quality budgets](#quality-budgets))                           |
| `npm run lighthouse`    | Lighthouse on the main pages of `dist/` (see [Quality budgets](#quality-budgets))                        |
| `npm run e2e:prod`      | Stack specs against `dist/`, served by the app, with no Docker (see [Quality budgets](#quality-budgets)) |
| `npm run readme-assets` | The README's animated demo and strip of themes (see [README assets](#readme-assets))                     |
| `npm run clip`          | A shareable clip of a recorded game (see [Shareable clips](#shareable-clips))                            |

## Layering

Imports flow one way: `app` → `features` → `shared` → `domain`.
`eslint-plugin-boundaries` enforces it (TY204):

| Folder           | May import                                                          |
| ---------------- | ------------------------------------------------------------------- |
| `src/app`        | `features` (through their `index.ts`), `shared`, `domain`, `styles` |
| `src/features/*` | `shared`, `domain`, `styles` (never another feature)                |
| `src/shared`     | `domain`                                                            |
| `src/domain`     | nothing: pure TypeScript                                            |
| `src/styles`     | nothing                                                             |
| `src/test`       | any layer; only test files may import it                            |
| `src/fixtures`   | `domain`; only tests, test utilities and dev pages may import it    |
| `src/dev`        | `shared`, `domain`, `styles`, `fixtures`; nothing imports it        |

Inside `src/shared`, a module imports the files of a sibling folder (`../api/wire-ids`),
not its `index.ts`: the barrels are for `features` and `app`, and importing files keeps
`api`, `match`, `ws` and `game-session` free of import cycles (TZ200).

`src/main.tsx` builds the app's services and router, mounts the app and loads the
global styles. Default exports are not allowed in `src/`. `src/fixtures` (the board fixtures) and `src/dev` (dev-only
pages, each with its own HTML page) sit beside the layers: production code may import
neither, and the production build fails if either reaches it (see
[Dev playground](#dev-playground)).

## Board domain

`src/domain/board/` holds the board's pure model (BG-14); `index.ts` is its public API.

- **`BoardGeometry`** lays the board out in checker diameters (D) and returns pixels for
  one size: `BoardGeometry.forWidth(width, orientation)`,
  `BoardGeometry.fitInto(box, orientation)` or `new BoardGeometry(unit, orientation)`.
  It gives the rectangles of the points, the bar, the trays, the cube rail and the
  fields, where every checker goes, `hitTest` for pointer input, and the dice and cube
  anchors. One instance drives both the SVG drawing and the input overlay.
- **Orientation** is `{ viewer, homeSide }`. The viewer's side is always at the bottom,
  and the home side is mirrored in the geometry, never with a CSS transform.
- **Positions** use GNU Backgammon-style counts: 26 per side, indexed by that side's pip
  numbers (0 = borne off, 25 = bar). `countPips` gives display pip counts; there are no
  rules here.
- **Fixtures** cross the boundary through `parseBoardFixtures`, which checks the board
  fixture format (version 1) and names the faulty field when it fails.
- **Checker ids** (`PlacedChecker.id`) name a checker after its side, its pip number and
  its rank from the base of its stack, such as `white-6-0`: the same position always
  gives the same ids, and a checker keeps its id while it stays on its place.
- **Targets** are what the board's overlay covers: `BOARD_TARGETS` lists the 24 points,
  the bar and each side's tray; `targetRect` places them, `targetCounts` counts each
  side's checkers on them, and `targetOfPlace` maps a place from `hitTest` to its target.
- **Keyboard movement** over the targets is `moveFocus(geometry, cursor, move)`: left,
  right, up, down and the ends of a row, as the board is laid out.

| Part          | Size (D)                         |
| ------------- | -------------------------------- |
| Frame         | 0.3 on each side                 |
| Cube rail     | 1.2 wide, opposite the home side |
| Quadrant      | 6 wide: six points of 1 D each   |
| Bar           | 1.2 wide                         |
| Bear-off tray | 1.2 wide, on the home side       |
| Point         | 1 wide, 5 long                   |
| Centre gap    | 1.4 high                         |
| Whole board   | 16.2 × 12                        |

A 390 px wide board therefore has points 24.07 px wide; FR-401 asks for at least 24 px.

### Board fixtures

Tests and the dev playground render two sets of positions, each through its own loader
in `src/fixtures/`, the only code in `src` that knows where the files live:

- `golden-fixtures.ts` loads the engine's 61 golden positions (BG-8) from
  `contracts/fixtures/golden-positions.json`, with Vite's glob import, since
  `eslint-plugin-boundaries` refuses imports from outside `src`.
- `board-fixtures.ts` loads `board-positions.json`, a hand-written set kept for the
  drawing cases the goldens do not cover: every cube owner, checkers of both sides on
  the bar at once, and a full tray.

The browser suite runs in Node, where Vite's glob import does not exist, so
`e2e/support/fixtures.ts` reads the same two files and parses them with the same
`parseBoardFixtures`. If you move a fixture file, update both readers.

### Coverage gates

`npm run test:coverage` enforces the thresholds in `vite.config.ts`: `src/domain` at
least 95% for lines, branches, functions and statements, `src/shared` at least 90% and
`src/features` at least 80% for lines and functions. The React Compiler adds
memo-cache statements and branches to components that no behaviour can reach, so they
are reported for `src/shared` and `src/features` but not gated. The generated API
client is left out. `npm run test` skips coverage to stay fast.

## Board

`src/shared/board/` draws the board (BG-15, ADR-007); `index.ts` exports `Board` and
`BoardProps`. Render it inside a `ThemeProvider`:

```tsx
<ThemeProvider theme={getThemePreset("classic-tournament").theme}>
  <Board view={fixture} viewer="white" />
</ThemeProvider>
```

| Prop         | Type                     | Default              | What it does                                                    |
| ------------ | ------------------------ | -------------------- | --------------------------------------------------------------- |
| `view`       | `BoardView`              | required             | The position, the dice and the cube; a `BoardFixture` is one    |
| `viewer`     | `Side`                   | required             | Whose side is at the bottom; points are numbered from that side |
| `homeSide`   | `HomeSide`               | `"right"`            | Where the viewer's home board and tray are                      |
| `highlights` | `readonly BoardTarget[]` | none                 | Targets to outline and name as highlighted (legal destinations) |
| `label`      | `string`                 | `"Backgammon board"` | The board's accessible name, for pages that show several boards |

- **Two layers, one geometry.** An `aria-hidden` SVG draws the board; an HTML overlay
  puts 27 native buttons (the 24 points, the bar and the two trays) and named images of
  the dice and the cube exactly over the drawing. `new BoardGeometry(1, orientation)` is
  the SVG's `viewBox` and the overlay's percentages, so the board fills its container's
  width, keeps its 16.2 × 12 proportions and measures nothing. Give it the whole width of
  a phone: at 390 px its points are 24.07 px wide.
- **Names.** Each button says what its target holds, in the viewer's numbering:
  `Point 13: 5 White checkers`, `Bar: 2 White checkers and 1 Black checker`,
  `White's tray: 6 checkers borne off`; a highlighted target's name ends with
  `, highlighted`. The images are named `White's dice: 6 and 4` and
  `Doubling cube: 2, owned by Black`.
- **Keyboard.** The board is one tab stop. Arrow keys move to the neighbouring target as
  the board is laid out (the bar stands in both rows and remembers the row you came
  from), Home and End go to the ends of a row, and the last focused button stays the tab
  stop. The focus indicator is two-tone, `ui.focus` over `ui.surface`, so it shows on
  the bar and the trays as well as on the bed.
- **Drawing.** Discs with the theme's marker shape on points and on the bar; slabs in the
  trays; a count on stacks taller than 5 (15 in a tray); the roller's dice over its half
  of the board; the cube on its rail, showing 64 at 1. Checkers are keyed by their ids.
- **Colours.** Every colour is a token class, gathered in `board-colors.ts`; a test fails
  on a class that is not a token, and on any literal colour in the board's sources.
- **No rules.** The board draws what it is given. With `input` (BG-27), the overlay's
  buttons report presses and drags of one side's checkers, name the movable and selected
  points (`…, can move`, `…, selected`), and the drawing outlines the selection with
  dashes and draws a dragged checker under the pointer; the legal destinations from the
  server's graph come as `highlights`. Without `input` the board is read-only, as in the
  playground.
- **Tests.** Component tests find the overlay by role and name. The drawing has no role,
  so its tests find it by its test id and check its shapes against the geometry;
  `board.integration.test.tsx` renders every stand-in and golden fixture. How the board
  looks in real browsers is the job of the visual baselines (see
  [Browser tests](#browser-tests)).

## Dev playground

Run `make dev` and open <http://localhost:3000/dev/playground>. The page (BG-17) shows
any board fixture in any theme preset, each board wearing its own preset, and the URL
holds the choice:

| Parameter | Values                                                                | Default   |
| --------- | --------------------------------------------------------------------- | --------- |
| `fixture` | a fixture id; `drawing-cases` (the 5) or `goldens` (the 61); or `all` | `opening` |
| `preset`  | a preset id, such as `midnight`, or `all`                             | `all`     |
| `viewer`  | `white` or `black`                                                    | `white`   |
| `home`    | `right` or `left`                                                     | `right`   |

For example, `/dev/playground?fixture=all&preset=high-contrast` shows the 66 fixtures in
High Contrast, `/dev/playground?fixture=drawing-cases&preset=midnight` the five drawing
cases in Midnight, and `/dev/playground?fixture=bear-off&viewer=black&home=left` the
bear-off in the six presets from Black's side. The form at the top builds these URLs
(choose, then press **Show**); a value the page does not know falls back to its default,
with a notice. `fixture=all&preset=all` draws all 396 boards, slowly.

- **Dev only.** `dev/playground.html` is a second page that only the dev server serves:
  `vite build` builds `index.html` alone. Its code lives in `src/dev/playground/`, which
  production code may not import, and `vite-plugins/dev-only-guard.ts` fails the build
  if a module of `src/dev`, `src/fixtures` or `contracts/fixtures` ever reaches the
  bundle, naming each one. Tailwind scans every source file, so the playground's utility
  classes do reach the production CSS (about 1.5 kB, 0.4 kB gzipped).
- **Sizes.** A board is 405 px wide (25 px per checker diameter) where it fits, and as
  wide as the screen on a phone, with no side padding: points are never under 24 px.
- **Code.** `playground-selection.ts` reads the URL (a pure function, unit-tested);
  `Playground.tsx` renders it with no state of its own; `main.tsx` mounts it.

## Browser tests

`e2e/` holds the Playwright suite (BG-17). `playwright.config.ts` starts the dev server
on port 3100, so it never reuses a `make dev` server. When `CI` is set (as in the image),
it runs four browsers at a time and retries a failed test once; a test that passes on its
retry is reported as flaky. The specs run on four profiles:

| Profile         | Device                    | Viewport, scale     |
| --------------- | ------------------------- | ------------------- |
| `chromium`      | Desktop Chrome            | 1280 × 720, scale 1 |
| `firefox`       | Desktop Firefox           | 1280 × 720, scale 1 |
| `webkit`        | Desktop Safari            | 1280 × 720, scale 1 |
| `mobile-safari` | iPhone 13 (WebKit, touch) | 390 × 664, scale 3  |

| Spec                             | What it checks                                                                                                                                                                                                    |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `playground.spec.ts`             | The playground: what the URL selects, the form, the fallbacks, points at least 24 px wide, the arrow keys on a board                                                                                              |
| `accessibility.spec.ts`          | axe on every preset (with the drawing cases) and on the default page: no violations, with axe's default rules plus `target-size`                                                                                  |
| `visual-presets.spec.ts`         | Screenshots of the 5 drawing cases in the 6 presets                                                                                                                                                               |
| `theme-editor.spec.ts`           | The settings page and the theme editor: axe, the arrow keys on the picker, a theme edited, saved and kept with the keyboard alone, contrast warnings and the simulation, a link opened in a fresh browser context |
| `visual-theme-editor.spec.ts`    | Chromium only: the editor's preview in a theme edited by hand, and through deuteranopia                                                                                                                           |
| `baselines.spec.ts`              | Each profile's baseline folder holds exactly the files of the matrix                                                                                                                                              |
| `playground-fixtures.spec.ts`    | Chromium only: the page with all 66 fixtures lists them in catalogue order                                                                                                                                        |
| `accessibility-fixtures.spec.ts` | Chromium only: axe on every preset with all 66 fixtures                                                                                                                                                           |
| `visual-fixtures.spec.ts`        | Chromium only: screenshots of the 61 goldens in Classic Tournament, and of the drawing cases from Black's side in Colour-blind Safe                                                                               |

The specs that walk every fixture are named `*-fixtures.spec.ts` and run on Chromium
only: they add fixtures, not engines, and a page of 66 boards is heavy.

The first time, install the browsers (into your user cache, not the repository):
`npx --prefix frontend playwright install chromium firefox webkit`.

- `make e2e` (or `npm run e2e`) runs the suite on this machine. The visual tests are
  skipped there, with a message: screenshots are compared only in the Linux image.
- `make e2e-docker` builds the image and runs the whole suite in it, screenshots
  included, then copies `playwright-report/` and `test-results/` back into `frontend/`;
  `npx playwright show-report` opens the report.
- In CI, `.github/workflows/e2e.yml` builds the image once per run, with a layer cache,
  and runs `make e2e-docker-run` (the same suite, without the build) on pull requests
  that touch `frontend/` (Markdown aside), the shared fixtures or the Makefile, and in
  the nightly run. A failed run keeps `playwright-report/` and `test-results/` for 7
  days; `CONTRIBUTING.md` says how to read them.
- Part of the suite: `npx playwright test --project chromium -g bear-off`; Playwright's
  UI mode: `npx playwright test --ui`.

### Visual baselines

The baselines are `e2e/__screenshots__/<profile>/<preset>/<fixture>.png`, with
`--black-left` for the mirrored cases. They come from one Linux image:
`mcr.microsoft.com/playwright:v<version>-noble`, the official image at the exact
`@playwright/test` version (`e2e/Dockerfile`), run as `linux/amd64` like GitHub's
runners. Only the image targets need Docker.

- **The matrix**: the 5 drawing cases in all 6 presets on all 4 profiles (120), the 61
  goldens in Classic Tournament on Chromium, the 5 drawing cases from Black's side,
  home left, in Colour-blind Safe on Chromium, and the theme editor's two previews
  (`theme-editor/preview-edited.png` and `theme-editor/preview-deuteranopia.png`, the
  box of the preview in an edited theme, BG-43 Q008) on Chromium: 188 PNGs. The BG-17
  spec (Q008) explains why the goldens are not shot in every preset.
- **Determinism**: the board's box only, at CSS scale, in light mode with reduced motion,
  animations and the caret off, once the fonts have settled. A pixel may differ by 0.05
  in colour (YIQ distance); none may differ more.
- **Updating them** after a deliberate change to the board, a preset or a fixture:
  `make e2e-update` writes the changed and missing baselines into
  `e2e/__screenshots__/`; look at the changed PNGs before committing them. It never
  deletes a file: when `baselines.spec.ts` lists unexpected files (a renamed fixture),
  delete those.
- **Upgrading Playwright** changes the image and its browsers: run `make e2e-update` in
  the same pull request. Dependabot proposes `@playwright/test` in a pull request of its
  own (the `playwright` group): check out its branch, run `make e2e-update`, commit the
  changed baselines there, and let the E2E job confirm.
- **Behind a proxy that intercepts TLS**, `make e2e-image` hands `npm ci` the root
  certificate that `NODE_EXTRA_CA_CERTS` names, as a build secret: only that step sees
  it, and the image does not keep it.

## Stack suite

`e2e/stack/` plays the platform (BG-30): real games, in the four profiles above, against
a running server that serves the app, its API and its match sockets from one origin.
`playwright.stack.config.ts` starts no dev server, runs with reduced motion and keeps a
trace of every failed test; the playground's config ignores the folder.

| Spec                             | What it checks                                                                                                                                                                                                                                                                                                                                                                                                         |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `random-bot.spec.ts`             | A guest plays three turns against the Random bot, resigns a backgammon, the bot accepts, the score changes and the next game starts                                                                                                                                                                                                                                                                                    |
| `full-match.spec.ts`             | Opt in with `E2E_FULL_MATCH=1` (`make e2e-native ARGS="full-match"`): a guest plays a whole 5-point match against the Random bot to its end, and the winner has at least 5 points, the loser fewer, and the score line agrees (BG-81, UAT-04)                                                                                                                                                                          |
| `reconnect.spec.ts`              | A connection dropped after the roll, and a page reloaded, resume with the pending decision: the same dice and moves, the turn finishes                                                                                                                                                                                                                                                                                 |
| `duplicate-command.spec.ts`      | A `roll` that arrives twice (its answer lost, then resent after the reconnect; or a frame doubled) is acknowledged once as a duplicate and applied once                                                                                                                                                                                                                                                                |
| `keyboard.spec.ts`               | A turn from the play page to the bot's reply with the keyboard alone; Escape and U take a move back; (BG-77) the bot picker with the arrow keys, Tab and Enter, and the arena's two pickers, the watch page's tabs and settings, and the way back to the match from the arena's list                                                                                                                                   |
| `hot-seat.spec.ts`               | Two players take turns on one device, and a resignation the other side accepts ends a 1-point match                                                                                                                                                                                                                                                                                                                    |
| `accessibility.spec.ts`          | axe on the game room in six states, the play page with its bots listed, and (BG-46) the settings, the theme editor, the history and the replay: no violations                                                                                                                                                                                                                                                          |
| `accessibility-sweep.spec.ts`    | (BG-77, Chromium only) axe on eleven pages in each of the six presets, and the checks axe cannot make: focus, headings and landmarks, 200% zoom, text spacing and reduced motion (see [Quality budgets](#quality-budgets))                                                                                                                                                                                             |
| `bot-picker.spec.ts`             | The play page lists the server's bots in its order, then hot-seat; a guest picks TD 0-ply by name, plays it and finds it chosen after a reload; the arrow keys move the choice; hot-seat starts when the list cannot load, and "Try again" brings the list back (BG-68); the ladder's order by rung and each rated bot's rating as text (BG-72)                                                                        |
| `arena.spec.ts`                  | A guest starts TD 0-ply against Random in the arena and watches them play with nothing to press, finds the match on the arena's list, and a second guest watches it too; a game someone plays cannot be watched, and the guest's own opens its room; the leaderboard sorts by keyboard; both pages fit a 390 px phone; axe (BG-71); a command sent by hand over a watcher's socket is refused with `FORBIDDEN` (BG-72) |
| `landing.spec.ts`                | The landing page's hero plays the recorded match by itself, pauses and plays again from the keyboard, takes no focus and announces nothing, and plays with the API down and no call to it; with reduced motion it waits as a still position for Play; the three ways in and the two links; axe, and a 390 px phone (BG-76)                                                                                             |
| `commentary.spec.ts`             | A guest plays TD 0-ply and reads its analysis in the Commentary tab (and the live region), the page fits 390 px, the replay marks the events with commentary and shows them with the scrubber; against Random the tab says it does not comment; hot-seat has no tab; axe on each (BG-69)                                                                                                                               |
| `heuristic-match.spec.ts`        | A guest picks the Heuristic bot in the picker, plays three turns with the bot's replies and resigns a single game, which the bot accepts: the match of one point is over, replayable and in the history; axe (BG-72)                                                                                                                                                                                                   |
| `claude.spec.ts`                 | With the fake Anthropic API: Claude is in the picker after the ladder; a match against it opens on the Commentary tab and shows its comments (and the live region); every call left a usage row (`backgammon-bots llm status`); the replay shows the chart and the comments; axe (BG-72)                                                                                                                               |
| `leaderboard.spec.ts`            | Each bot's rating, its points per game against PubEval and its 95% interval, as the committed ratings report says them through `GET /api/v1/bots`, and the report's date; axe (BG-72)                                                                                                                                                                                                                                  |
| `operator/claude-guards.spec.ts` | The operator project (below): `backgammon-bots llm off` hides Claude from a fresh picker and the running match falls back to the heuristic bot with the notice shown; a picker opened before it gets a refusal on Start, the list updates and a retry with another bot starts; a spent budget does the same (BG-72)                                                                                                    |
| `operator/bot-token.spec.ts`     | UAT-24: the operator issues a bot token on the command line, the bot plays its first move over the Bot API (and the SDK's example bot plays a match, in the native run), the operator revokes it, and the next request is refused at once (BG-72)                                                                                                                                                                      |
| `persistence.spec.ts`            | A guest keeps its match in the history and its theme on the board after a reload; a second browser starts as a new guest with an empty history and the default theme, and cannot open the first guest's replay                                                                                                                                                                                                         |
| `replay.spec.ts`                 | A finished match is replayed event by event to its final position, which is the room's board and the API's snapshot; End, Home and the arrow keys reach any event, and the address holds the moment; its win-probability chart (BG-70) is drawn, a click on it moves the replay, and axe finds nothing on the replay with its chart (BG-72)                                                                            |

- **Any dice.** The server's dice are random, so no spec assumes a roll. `GameRoom`
  (`e2e/support/game-room.ts`) plays what the page offers: the first checker the board
  names `, can move`, the first place it names `, highlighted`, the first route when
  asked, then Confirm. A spec finds things by role and accessible name, like a person.
- **A finished match** (BG-46). `playAMatchToItsEnd` (`e2e/support/matches.ts`) plays a
  1-point match against Random for a few turns and resigns a single game, which the bot
  accepts; the history and the replay specs start from it. `ReplayViewer`
  (`e2e/support/replay.ts`) is the viewer by role and name. A spec that needs a second
  guest opens a second browser context (`browser.newContext()`, which takes the
  profile's options): its own cookies and `localStorage`, as another browser has.
- **The relay** (`e2e/support/match-socket.ts`) sits between the page's own socket and
  the real server with `page.routeWebSocket`. It forwards and records every frame, and
  can drop the connection, lose the answer to the next command of a type, or send the
  command twice. It is how the reconnect and duplicate specs make the network misbehave
  without touching the server.
- **Running it.** `make e2e-stack` builds the production image and runs the suite in the
  Linux image against it and PostgreSQL (`compose.e2e.yaml`), then removes the stack; the
  report is in `stack-results/report`. For a quick loop against a stack that is already
  up, such as `make docker-up`'s Vite on port 3000:
  `E2E_BASE_URL=http://localhost:3000 npm run e2e:stack -- --project=chromium`.
- **Running it with no Docker** (BG-85). `make e2e-native` builds, starts the app over `dist/`
  (in memory, or on a scratch database of the PostgreSQL that `E2E_DATABASE_URL` names, with the
  fake Anthropic API and the operator's bridge), runs this suite in **Chromium alone** and stops
  everything it started. Chromium is the one browser that Playwright launches muted; headless
  WebKit and Firefox play the game's Web Audio sounds aloud, so `E2E_PROJECTS=chromium,webkit`
  (or `all`) opts in. Every context of both configs also starts with the stored sound preference
  off (`e2e/support/sound.ts`: `use.storageState` is `soundOff(baseURL)`); a spec that tests the
  sound opts back in with `test.use({ storageState: soundOn(baseURL) })`.
- **Claude and the operator, without a cent** (BG-72). The stack has a **fake Anthropic API**
  (`e2e/fake-anthropic/server.ts`, plain Node with no dependency) and an **operator's
  bridge** (`backend/server/scripts/e2e_operator.py`). The app has a dummy API key and the
  Anthropic SDK's own base-URL variable (`ANTHROPIC_BASE_URL`) points at the fake, which
  answers every Messages call with the first legal play and the comment "Fake Claude plays
  ..., as scripted."; no server code knows about it. The bridge runs the operator's real
  command, `backgammon-bots` (`llm off|on|status`, `create`, `issue`, `revoke`, `list`),
  on the stack's database, because the runner has no Python. `compose.e2e.yaml` starts
  both on the app's own network (no port on your machine) and names them to the runner in
  `E2E_FAKE_ANTHROPIC_URL` and `E2E_OPERATOR_URL`; a run against a stack without them
  (`make docker-up`) skips the specs that need them. `e2e/support/operator.ts` is the
  specs' side. The stack also sets a daily budget of 2 dollars and the arena's short pace
  (`BG_ARENA_PACE=0.3`, `BG_ARENA_MATCHES=8`).
- **The operator project.** The kill switch and the day's budget hide Claude from every
  guest, and a spent budget stays spent until the next UTC day, so the specs of
  `e2e/stack/operator/` cannot share a stack with games that play Claude. They are one
  project, `operator`, in Chromium, which `playwright.stack.config.ts` makes depend on the
  four profiles: it starts when they have finished, and its budget test is the last of
  all. `--no-deps` runs it alone (`npx playwright test -c playwright.stack.config.ts
--project=operator --no-deps`).
- **Running it natively**, without Docker (BG-72's own runs). Start PostgreSQL, migrate a
  database, then four processes from the repository's root, each with its own port:
  `node frontend/e2e/fake-anthropic/server.ts` (`FAKE_ANTHROPIC_PORT`, 8272 by default);
  `uv run python backend/server/scripts/e2e_operator.py` (`E2E_OPERATOR_PORT`, 8300) with
  `BG_DATABASE_URL`; the API (`uv run uvicorn backgammon_server.main:create_app
--factory`) with `BG_ENV=development`, `BG_COOKIE_SECURE=false`, `BG_ALLOWED_ORIGINS`,
  `BG_DATABASE_URL`, `BG_ANTHROPIC_API_KEY=any-dummy-value`,
  `ANTHROPIC_BASE_URL=http://127.0.0.1:8272`, `BG_LLM_DAILY_BUDGET_USD=2`,
  `BG_ARENA_MATCHES=8`, `BG_ARENA_PACE=0.3` and `BG_GUEST_SESSIONS_PER_HOUR=1000`; and
  Vite with `BG_DEV_API_URL`. Then run `npm run e2e:stack` with `E2E_BASE_URL` (Vite's
  origin), `E2E_FAKE_ANTHROPIC_URL=http://127.0.0.1:8272` and
  `E2E_OPERATOR_URL=http://127.0.0.1:8300`; add `E2E_SDK_BOT="uv run python
sdk/python/examples/random_bot.py"` and `E2E_REPO_ROOT=<the repository>` and UAT-24 also
  runs the SDK's example bot. Never put a real key in any of it.
- **Seeded dice are not needed** (BG-72, Q002): no spec assumes a roll, so the server
  keeps its secure dice and has no setting for a seed.
- **Restarting the app is not a spec.** The runner shares the app container's network,
  which a restart replaces, and no Docker socket is ever mounted: the restart mid-match
  (UAT-15) is a recorded manual run, with the server's restart tests (BG-46 spec, Q001).
- **In CI**, `e2e.yml` runs it after the playground suite, and keeps `stack-results/` on
  failure.

## Quality budgets

The PRD holds the finished frontend to numbers (FR-412, UAT-26, UAT-11): Lighthouse at least 90 for
performance and 95 for accessibility on the main pages, a bundle that does not grow unnoticed,
every page accessible in every preset, and a whole turn playable by keyboard alone. BG-77
measured the production build, fixed what missed and left four checks behind. None of them needs
Docker. The decisions are in `.knowledge/artifacts/tickets/BG-77/spec.md`.

### Size budget

`budgets.json` fixes three limits, in gzipped bytes, from a measured build with a margin.
`make size-frontend` (`npm run size` after `npm run build`) weighs `dist/` and fails over a limit;
it is part of `make check`, since it takes about five seconds and gives the same figures every
time.

| Figure              |   Limit |   Build |   Before | What it is                                                                                                                      |
| ------------------- | ------: | ------: | -------: | ------------------------------------------------------------------------------------------------------------------------------- |
| Initial JavaScript  | 195,000 | 180,522 | ≈216,300 | The entry script and the chunks `index.html` preloads: what every page needs                                                    |
| Largest route chunk |  14,000 |  11,233 |    2,735 | The largest script that is not in the initial load (`settings`; before, only the landing's recording was left out of the entry) |
| CSS                 |   6,500 |   5,615 |   ≈5,600 | Every stylesheet of the build                                                                                                   |

"Before" is the build at the start of BG-77, when one 89 kB chunk held every page. React (67 kB)
and the libraries (TanStack Router and Query, Zod, Zustand: 61 kB) are most of what is left in
the initial load; the pages are chunks (see [App shell and routes](#app-shell-and-routes)).
To raise a limit, change `budgets.json` in the pull request that needs it and say why there;
`scripts/budgets.ts` is the logic and `scripts/budgets.test.ts` its tests.

### Lighthouse

`make lighthouse` (about 25 minutes) builds the frontend, starts the app over `dist/`
(`BG_STATIC_DIR`, in memory, development settings, no paid model, port 8177), seeds a guest with
`e2e/lighthouse/seed.spec.ts` (a finished match, a match in progress, and an exhibition between
two free bots that outlasts the run), and runs the pinned Lighthouse CLI (`lighthouse` 13.8.0, the
newest release at least 14 days old) on the ten main pages as that guest: the landing, the play
page, a game room mid-match, the history, a finished replay with its chart, the arena, a watch
page, the leaderboard, the settings and the theme editor. Each runs in Lighthouse's phone and
desktop profiles, three times, one run at a time (Lighthouse is CPU-bound), with its simulated
throttling as it ships. The median of the three scores is the page's score; **the command exits 1
under 90 for performance or 95 for accessibility**. `lighthouse-reports/` (git-ignored) keeps
every run's JSON and HTML report and `summary.md`. The numbers move with the machine: the summary
prints the load average, and the table below was made on 14 cores at a load average of 8 to 11.

| Setting           | Default | What it does                                                                                                                                                     |
| ----------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `LH_PAGES`        | all ten | Names to run, such as `LH_PAGES=replay,watch` (`landing`, `play`, `game-room`, `history`, `replay`, `arena`, `watch`, `leaderboard`, `settings`, `theme-editor`) |
| `LH_FORM_FACTORS` | both    | `mobile`, `desktop` or `mobile,desktop`                                                                                                                          |
| `LH_RUNS`         | 3       | Runs for each page and form factor                                                                                                                               |
| `LH_PORT`         | 8177    | The app's port                                                                                                                                                   |
| `LH_NO_FAIL`      | unset   | `1` reports the table and exits 0 whatever the scores                                                                                                            |

Results (performance / accessibility, median of three runs, after BG-77; the first figure of a
pair is the phone, the second the desktop; BEFORE is the same run on the code of the start of the
ticket):

| Page         | Phone before | Phone after           | Desktop before | Desktop after |
| ------------ | ------------ | --------------------- | -------------- | ------------- |
| Landing      | 100 / 100    | 100 / 100             | 100 / 100      | 100 / 100     |
| Play         | 91 / 100     | 100 / 100             | 100 / 100      | 100 / 100     |
| Game room    | 99 / 100     | 100 / 100             | 100 / 100      | 100 / 100     |
| History      | 100 / 100    | 100 / 100             | 100 / 100      | 100 / 100     |
| Replay       | 82 / 100     | 100 / 100 (see below) | 99 / 100       | 99 / 100      |
| Arena        | 94 / 100     | 100 / 100             | 100 / 100      | 100 / 100     |
| Watch        | 100 / 100    | 100 / 100             | 100 / 100      | 100 / 100     |
| Leaderboard  | 100 / 100    | 100 / 100             | 99 / 100       | 100 / 100     |
| Settings     | 100 / 100    | 100 / 100             | 100 / 100      | 100 / 100     |
| Theme editor | 100 / 100    | 100 / 100             | 100 / 100      | 100 / 100     |

What the measurement found, and what was done:

- **Layout shift on the pickers** (play 0.185 and arena 0.158 on a phone): the form under the bot
  picker jumped down when the list replaced a skeleton of three short rows. The skeleton is now
  seven rows of the height of a real one, and the routes start the catalogue's request early;
  the shift is 0 on both.
- **One script for every page** (216 kB gzipped): the pages and two loaders are chunks now, and
  the initial load is 181 kB.
- **Fonts**: the app uses the system's fonts (`system-ui`), so none is downloaded. **Assets**: the
  two background textures are SVG of under 1 kB each, inlined in the script, and the app asked for `/favicon.ico` and
  got a 404, so it has a `public/favicon.svg` now.
- **The replay on a phone is on the line, and the cause is not in the frontend.** In about a third
  of runs it scores 81 to 82 (Largest Contentful Paint, 5.1 s), in the others 100. Its title is
  drawn when the replay is read; when the page's chunk is drawn before that, Lighthouse's slow-4G
  model charges the title with the 640 kB of scripts the page needs first, **because the app sends
  its files uncompressed** (`StaticFiles` in `backend/server/.../api/spa.py`, and nothing in the
  app compresses). Through a gzip proxy the same build scores 96 to 100 on a phone in every run.
  **Decided at the merge:** the server now compresses the app's files with gzip
  (`GZipMiddleware` around the static app in `spa.py`, for files of 500 bytes or more; the API's
  own answers stay uncompressed, against BREACH). With it, the replay on a phone scored 97, 97,
  100, 100 and 97 in five runs (LCP 2.7 s). A loader that waits for the replay made every run
  100 too, but left a visitor a blank screen until the data arrived, so it was not kept.

### Accessibility sweep

`e2e/stack/accessibility-sweep.spec.ts` (Chromium only; the colours and the structure do not
depend on the engine) scans eleven pages: the ten above and "Page not found". For each of the
six presets, which are light or dark themselves (Classic Tournament, Walnut and Brass, Nordic
Minimal and Colour-blind Safe are light; Midnight and High Contrast are dark; the system's light
and dark are Classic Tournament and Midnight), it opens every page as a guest who chose that
preset and runs axe with the suite's rules (WCAG 2.0 to 2.2 A and AA, best practices and the 24 px
target size, none disabled). Four more tests run once, in the default theme, the checks axe cannot
make (`e2e/support/sweep.ts`):

| Test                    | What it asks of every page                                                                                                                                                                                     |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Headings and landmarks  | One `h1`, no heading level skipped, one `main`, a banner, every navigation named, no text outside a landmark                                                                                                   |
| Focus                   | Walking the page with Tab, every control that takes the focus shows an outline or a shadow (WCAG 2.4.7)                                                                                                        |
| 200% zoom, text spacing | No sideways scroll in a 640 px window (a 1280 px one at 200%), and with the line, letter, word and paragraph spacing of WCAG 1.4.12 on a 390 px phone no text is cut off and the page does not scroll sideways |
| Reduced motion          | With `prefers-reduced-motion: reduce`, no CSS animation or transition is running                                                                                                                               |

Result: every axe scan passes in the six presets. The only finding was the theme editor's file
input, which kept its width and made the page scroll 28 px sideways with the increased spacing; it
shrinks now. Run it with the production build, with no Docker:

```bash
make e2e-prod ARGS="accessibility-sweep --project=chromium"
```

`make e2e-prod` builds the frontend, starts the app over it and runs the stack suite's specs
against it; `ARGS` goes to Playwright. The sweep is also part of `make e2e-stack`.

### Keyboard play

`e2e/stack/keyboard.spec.ts` plays a whole turn without the pointer (BG-30) and, since BG-77, also
chooses a bot on the play page with the arrow keys, Tab and Enter, and in the arena chooses two
bots and the points, starts the match, reaches the watch page's tabs (the arrow keys switch them)
and settings, goes back to the arena by its link and to the same match from the arena's list.
Result on the production build: all four specs pass in Chromium, in WebKit and in the iPhone
profile. **Firefox is installed on the development machine but exits at launch there ("Could not
find profile folder", whatever the profile folder), so no spec ran in it**; `make e2e-stack` runs
them there. The helper that moves a radio choice goes down, then up, because an arrow key wraps
round the end of a group in Chromium and stops in WebKit.

### VoiceOver pass (waiting for the owner)

The pass is a person's with a screen reader, so it is the owner's step; nothing is recorded yet.
Turn VoiceOver on (Command-F5) in Safari, open the production build (`make docker-up`, or the app
with `BG_STATIC_DIR` on `frontend/dist`), and note what it says for each line. A pass is one where
every control is reached, named and operable, nothing is announced twice and nothing moving is
announced without being asked:

- **Picker (the play page, then the arena)**: the group is named "Opponent" (or "White" and
  "Black"); each radio is read with the bot's name, its summary and its rating; the arrow keys
  change the choice and VoiceOver reads the new one; "Points to win" is a number field; Start the
  game is a button, disabled while the list loads.
- **Game room**: the title is the first heading; "Your decision" says whose turn it is and what
  to do; R rolls and the dice are named; the board is a group called "Backgammon board" whose
  points are read as `Point 6: 5 White checkers, can move`; Enter on a checker names its
  destinations (`, highlighted`), Enter again puts it down; C confirms; "Last move" and the
  connection status are read when they change, and only then; the commentary is announced only
  when its setting is on.
- **Replay**: "Current event" is read as the arrow keys move through the match; the event list is
  reachable; the win-probability chart is read through its text alternative, and its table opens
  and reads cell by cell.
- **Also**: the landing's hero is announced once as a recorded game, with a Pause button, and
  nothing is read as the board moves.

Record the result, with the macOS, Safari and VoiceOver versions, in the pull request, and file
what is unclear as a ticket.

### Proposed CI job

`.github/` is not changed by BG-77; this is what to add, with the owner's approval, as a new
workflow `quality.yml` (pin the actions as the others are). The size budget is already part of
`make check`, which the CI job runs, so only Lighthouse is new. It takes 25 minutes of a runner,
so run it nightly and by hand, not on every pull request, like the nightly run of `e2e.yml`:

```yaml
name: Quality

on:
  schedule:
    - cron: "17 3 * * *" # away from the top of the hour; gated like e2e.yml's nightly run
  workflow_dispatch:

permissions:
  contents: read

jobs:
  lighthouse:
    if: github.event_name != 'schedule' || vars.NIGHTLY_ENABLED == 'true'
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@<pinned>
      - uses: astral-sh/setup-uv@<pinned>
      - uses: actions/setup-node@<pinned>
        with:
          node-version: 24
          cache: npm
          cache-dependency-path: frontend/package-lock.json
      - run: uv sync
      - run: npm --prefix frontend ci
      - run: npx --prefix frontend playwright install --with-deps chromium
      - run: make lighthouse
      - uses: actions/upload-artifact@<pinned>
        if: always()
        with:
          name: lighthouse-reports
          path: frontend/lighthouse-reports/
```

Runners are slower and noisier than a developer's machine: expect to set the first run's table
beside this one before trusting a failure, and note that the replay's phone row depends on the
server compressing its files, which it does since BG-77 (see above). A pull-request job for the size budget alone needs no
new workflow: `make size-frontend` already runs in `make check`.

## README assets

The README's hero is an animated demo, and its feature tour a strip of the six themes (BG-79,
FR-507). Both are made by the product itself, and `make readme-assets` makes them again in about
a minute, natively: no Docker, no video encoder, no key and no paid model. It is never part of
`make check`, `make e2e` or a workflow.

| File                            | What it is                                                           |
| ------------------------------- | -------------------------------------------------------------------- |
| `docs/assets/readme-demo.webp`  | the demo: 15 pictures, 27 seconds, 720 pixels wide, an animated WebP |
| `docs/assets/readme-themes.png` | one position in the six presets, three by two, each with its name    |

What happens, in order (`scripts/readme-assets.ts`):

1. `backend/server/scripts/serve_demo.py` serves the production build (`dist/`) from the real
   app, in memory, on port 8179, with **seeded dice** (`README_SEED`, 1 by default), the
   guest's id fixed (`Guest 7F31`), the clock starting on 26 December 2026 and the arena at 0.6 s
   a decision. It removes any key from its settings, so that no paid model can be called.
2. `e2e/readme/demo.spec.ts` plays a scripted guest in Chromium and takes a screenshot of a fixed
   window of the page at each step: the landing page (the hero's clock is the test's), a match
   against TD 0-ply picked from the ladder, played until the bot hits the guest, a double that the
   network takes, the Commentary tab, the Midnight theme, an arena match between TD 0-ply and
   PubEval watched at fixed event counts, and the replay of the guest's match with its chart.
   The bots are deterministic (the network at 0 plies has no time limit to hit) and the guest
   plays the first move the page offers, so a seed names one demo.
3. The Vite dev server starts on port 3179 and `e2e/readme/themes.spec.ts` draws the board
   playground's `on-the-bar` position in each preset.
4. `docs/assets/compose.py` (Pillow) scales each screenshot, puts a caption band under it with the
   words and the six steps, and writes the two images. It refuses a demo of more than 30 seconds
   and a file over 500 KB, the size that the pre-commit hook accepts.

The specs run in headless Chromium only, which Playwright mutes (`--mute-audio`, never a headed browser), and every context starts with the app's sound off (`soundOff`, BG-85), so nobody hears a demo being made.

The screenshots and the manifests stay in `frontend/readme-assets/` (git-ignored). Two runs on the
same code give the same pictures; the strip's bytes do not change, and the demo's can differ by a few pixels of anti-aliasing that Chromium paints differently from one process to the next. `make readme-assets ARGS="compose"` composes
again from the screenshots of the last run, and `ARGS="demo"` or `ARGS="themes"` runs one spec.
`README_SEED` changes the dice: the spec fails if the bot does not hit the guest in its first eight
turns, so a new seed is chosen by running it.

The ticket asked for a recording by Playwright, an encoder in a container and the screenshots from
the Linux image of the visual baselines. This machine has no Docker and no encoder, so the
animation is made of screenshots and the strip's fonts and anti-aliasing are those of the machine
that ran it (the BG-79 spec, Q002 and Q005). Playwright's own WebM of the demo is not kept.

## Shareable clips

`make clip` turns a game of an arena record, or a stretch of one, into a short vertical video for the
owner to post (BG-89): 1080 × 1920, 60 seconds at most, a title card, the real board playing each
move with the dice, the model's comment as a caption, and an end card with the result. It is
native, with no Docker, no key and no model, never part of `make check`, `make e2e` or a workflow,
and it uploads nothing. The page `.knowledge/03-ai/21-shareable-clips.md` has the format, the five
candidate stretches of the tournament's games and how to convert to MP4.

```bash
make clip RECORD=.knowledge/03-ai/extras/llm-tournament-2026-12/records/h2-haiku-opus/claude-haiku-5-5-vs-claude-opus-5-5-001.jsonl.gz \
  GAME=2 MOVES=39-48 VIEWER=black HOOK="Opus hits two checkers at once." NAME=double-hit
make clip ID=double-hit   # a candidate of .knowledge/03-ai/extras/shareable-clips/clips.json
make clips                # all of them, about a minute each
make clip-smoke           # 270 pixels wide, no video, about 20 seconds: the whole pipeline
uv run python backend/ai/scripts/clip_data.py RECORD --list   # the games of a record (--game N: its steps)
```

What happens, in order (`scripts/clip.ts`, arguments in `scripts/clip-args.ts`):

1. `backend/ai/scripts/clip_data.py` replays the record with the engine and writes
   `frontend/clips/<name>/clip.json`: the position after each checker move, the dice, the notation,
   the comment and how long each stays on the screen. Nothing works out a position twice (ADR-003).
2. The Vite dev server starts on port 3189 (`CLIP_DEV_PORT`), and `e2e/clip/boards.spec.ts` draws
   each frame on `dev/clip.html` (`src/dev/clip/`: the app's real `Board` in the Midnight theme, with
   the two points of the latest move outlined) and screenshots it at the clip's width.
3. `backend/ai/scripts/compose_clip.py` (Pillow) lays out each picture and writes the animated WebP,
   the cover (`poster.png`) and the pictures.
4. `e2e/clip/video.spec.ts` films the pictures with Playwright's own video recorder, in real time,
   to `<name>.webm` (VP9, 720 × 1280). `ARGS="--no-webm"` skips it.

Chromium only, headless, which Playwright mutes, with the app's sound off (`soundOff`, BG-85).
The outputs are in `frontend/clips/<name>/` (git-ignored: a clip is a few megabytes and the
pre-commit hook refuses files over 500 KB). MP4 needs ffmpeg, a global install that is the owner's
decision: the page above gives the one command.

## Game rules live on the server

The client never implements backgammon rules. After each roll the server sends a graph
of the legal moves. The UI walks that graph for clicks, drags, undo and confirm, then
submits the id of the chosen leaf. If the UI seems to need a rule, the server is
missing a field.

## Playing locally

Run the API and the frontend side by side, in two terminals, from the repository root:

```bash
make api   # the API on http://localhost:8000, with reload and the development settings
make dev   # the frontend on http://localhost:3000
```

Open <http://localhost:3000>: the landing page (see [The landing page](#the-landing-page)).
**Play a bot**, or **Play** in the header, opens <http://localhost:3000/play>: choose an
opponent and a format, and press **Start the game** (see
[The new game and the bot picker](#the-new-game-and-the-bot-picker)). The dev server (and `npm run preview`) forwards `/api` and `/ws` to the API, so
the page, its session cookie and its socket stay on port 3000, the origin the API's
`BG_ALLOWED_ORIGINS` admits in development. `BG_DEV_API_URL` points the proxy elsewhere,
such as `BG_DEV_API_URL=http://localhost:8001 npm run dev` (the Compose development stack points it at
the app's container).

- The API keeps everything in memory until M3: restarting it (and `make api` restarts on
  every backend change) forgets the guests and the matches. A room that was open then
  says "This match does not exist any more"; start a new game.
- In development, React's StrictMode mounts the room twice, so the browser's console
  warns once that a socket was closed before it opened. Production mounts once.

### The new game and the bot picker

The play page (BG-26, BG-68), at `/play` since BG-76, is `PlayPage`, which takes the page's `Preferences` and
reports the new match's id; `NewGameForm` is its form. **Opponent** is a labelled group of
native radios (TY720: the arrow keys, names and states come with the platform), built
from `GET /api/v1/bots`:

- **The list is data.** `BotPicker` lists the bots the server sends, in the server's order,
  each by its name, with its summary and, when it has one, its rating as the radio's
  description: `Rating 1459 (won 150 of 300 rated matches). Against PubEval: +0.19 points a
game (95% range +0.12 to +0.26).` One caption under the list says what the ratings
  are: relative, between these bots only, from N-point matches with the cube, from a
  1500 start, with the run's size. A bot is listed even when it is not available (it is
  disabled and says so), and the order never follows a rating. Nothing in the frontend
  names a bot or a model: the page never decides whether Claude exists, it shows what the
  catalogue lists (ADR-003's spirit), so a later model (the GPT models of BG-82) appears
  by itself.
- **Difficulty.** A bot whose entry lists `difficulties` (Claude's models, with the
  server's key, kill switch and daily budget allowing) reveals **Difficulty** (Easy,
  Medium, Hard) under its entry while it is selected, at the entry's `default_difficulty`
  until the guest chooses. The request always carries `difficulty`: the level in force,
  or `null` for a bot without levels and for hot-seat.
- **Hot-seat** is the last entry of the same group, after a separator, so the guest has
  one tab stop and one selection.
- **Loading and failure.** A skeleton while the list loads; if it fails, an alert with
  **Try again** (the list is never retried by itself, and never refetched when the window
  gets the focus, so it cannot change under the guest). Hot-seat can be chosen and
  started in both states. **Start the game** is off while no opponent is in force.
- **Refusals** are shown in an alert, in words. `BOT_UNAVAILABLE` (the bot was switched
  off, or the day's budget is spent) also asks for the list again, and the selection falls
  back to the first available bot; `LIMIT_REACHED` says there are too many matches in
  progress (a guest may have a few against bots, and one against Claude).
- **Memory.** After a match starts, the opponent, difficulty, format, length and Jacoby
  choice are saved in `Preferences.newGame` and restored on the next visit. A stored bot
  that the catalogue no longer lists, or lists as unavailable, falls back to the first
  available one (the first rung); a stored difficulty the bot does not offer falls back to
  its default. A refused start remembers nothing.
- **Structure.** The form owns what the guest chose in a reducer (`newGameReducer`, TY715)
  and derives the opponent in force from it and the catalogue at every render
  (`chosenOpponent`, TY713). `BotPicker`, `BotOption`, `DifficultyChoice` and
  `ScoringFields` take data and callbacks and know neither the request nor hot-seat
  (`extra` takes it). Since BG-71 they live in `src/shared/match-setup`, with the words of
  the ratings (`bot-text.ts`), `useBotCatalogue` and the length's check, because the arena
  page uses them too and a feature cannot import another feature.
- **Tests.** Testing Library with MSW serves the catalogue (`catalogueHandler`, with the
  builders of `src/test/bot-catalogue.ts`: the ladder, and the ladder with three Claude
  entries) and checks each state, the requests, the refusals, the memory and axe in jsdom.
  The stack spec `e2e/stack/bot-picker.spec.ts` checks it against a real server. The
  visual baselines the ticket asked for are not committed: they are made only in the Linux
  image (`make e2e-update`), which was off when this was written.

### The arena and the leaderboard

The arena (BG-71, FR-211, FR-312, FR-313, US-18, US-19) is where a guest makes two bots
play each other and watches. It has three pages, all of which start a guest session on first
use as every page does:

- **`/arena`** (`ArenaPage`). **White** and **Black** are two `BotPicker`s over the same
  catalogue (`GET /api/v1/bots`), each with its **Difficulty** where the bot has levels,
  beside the scoring fields (a match of 1 to 64 points, 1 by default, or a money game).
  **Start the match** posts `POST /api/v1/arena/matches` and opens the watch view. Any two
  available bots may meet, the same one twice included; White starts as the first
  available bot and Black as the second. Nothing is remembered. A refusal is said in an
  alert: `LIMIT_REACHED` (the arena is full, a match with a paid model is running, or the
  guest has one already) and `BOT_UNAVAILABLE` (which also asks for the catalogue again).
  Under the form, **Bot matches** lists the exhibitions of `GET /api/v1/arena/matches`
  with TanStack Query, which asks again every 5 s while the page is open and its tab is
  shown: **Playing now**, each with **Watch**, and **Finished recently**, each with
  **Replay**; it says so when nothing is running, and says when a paid model plays. The
  page knows no routes: the app gives it `links`.
- **`/arena/$matchId`** (`WatchRoom`), a game room with nothing to do. Its loader opens a
  guest session, reads the match over REST (anyone may read an exhibition) and opens a
  `WatchSession` on it; a match that is already over goes to its replay, and a match the
  guest plays in goes to its game room. The view shows the title, a **Watching** banner,
  the score with the Crawford badge, the player cards, the connection's status, the
  board from the fixed perspective the server sends (White at the bottom), the last
  event in words in a live region (`role="status"`, "Last move"), the **Moves** tab, and
  the same speed and sound settings as the room. It has no decision panel, no action bar,
  no notation field and no shortcut that acts. The animation queue is the room's, over the
  watcher's store, and respects reduced motion. When the match ends it says who won and
  links the replay. A match that cannot be watched (a game someone plays, from another
  browser) is refused by the server and the page says so plainly; close codes 4403, 4404
  and 4429 stop the connection with a message, 4426 offers a reload, and a drop reconnects
  with `hello` and the last `seq` (4401 renews the guest session first).
- **`/leaderboard`** (`LeaderboardPage`) ranks the bots of the catalogue by FIBS rating
  beside their rated matches and their points per game against PubEval with the 95%
  interval, as numbers and as a bar on one scale (`IntervalBar`, decoration for the eyes:
  the numbers beside it say the same). Rank follows the rating whatever the sorting. The
  columns sort by keyboard and pointer: each header is a button, the sorted column says
  its order in `aria-sort`, and a polite status announces it. A bot without a rating is
  listed last as "Not rated". Under the table: the report's date and how the numbers are
  made (relative, bots only, N-point matches with the cube, a 1500 start, the run's size;
  the PubEval column is measured in cubeless single money games with duplicated dice). On a
  phone the matches column gives way, and the table scrolls inside a focusable region if it
  must.

The watcher cannot act, by construction (TY600): `MatchLink` (`src/shared/ws`) holds the
socket's life (`hello` with the last `seq`, the close-code policy, the backoff), and
`WsClient` (a player's, with `send`) and `WatchClient` (a watcher's, with no `send`) read
its frames, the latter with `zWatcherMessage`. `WatchSession` has no `act` and no decision,
and its tests prove at the type level (`expectTypeOf`, `@ts-expect-error`) and at run time
that nothing is ever sent but `hello`.

Tests: Testing Library with MSW and the fake socket (`arena-fixtures.ts`, `watch-sessions.ts`,
`exhibitionsHandler`, `startExhibitionHandler`) cover the list, the form, a live match, a
finished one, the refusals, the close codes and the leaderboard's sorting, with axe in
jsdom; `e2e/stack/arena.spec.ts` runs it against a real server. The visual baselines the
ticket asked for are not committed (the Linux image was off when this was written).

### The landing page

The landing page (BG-76, FR-411, US-31) is the app's front door, at `/`. `LandingPage`
(`features/landing`) shows, in this reading order, a statement of what the project is,
three ways in (**Play a bot**, **Watch the arena**, **See the leaderboard**, links the app
builds as `LandingLinks`: the feature knows no routes), the links to the documentation and
the repository, and the **hero**: the game's own `Board`, read-only, replaying a recorded
match between two bots on a loop, in the guest's theme. It is a column beside the hero from
`lg` up, and above it on a phone.

- **The recording** is `src/features/landing/landing-match.json`: the replay endpoint's
  `MatchReplay` of a finished one-point match, TD 2-ply (White) against TD 0-ply (Black),
  88 frames, 50 KB (about 3 KB gzipped), one frame to a line (Prettier leaves it alone:
  `.prettierignore`). It lives in the feature and not in `src/fixtures` because that folder
  may never reach the bundle. `loadRecording` reads it with a dynamic `import()`, so it is
  a chunk of its own that the hero requests from an effect, after the first paint, through
  TanStack Query (`staleTime: Infinity`, no retry); `readReplay` (`shared/api`) parses it
  with the generated `zMatchReplay` and the replay mapper, as any replay. Until it arrives
  the hero is the opening board with a disabled button; if it cannot be read, the figure
  says so and the page goes on.
- **The player.** `HeroSession` is a local, read-only store with the fields the game
  room's `AnimationQueue` follows: `show(i)` applies the frame after the one shown as an
  event (the queue animates its dice and hops, at the guest's speed) and any other frame
  as a jump. `hero-player.ts` holds the pure parts (TY715): the reducer (`play`, `pause`,
  `tick`, looping from the last frame to the first), `dwellMs` (how long a frame stays: the
  animation the queue plays plus a beat, 4 s on the last position) and `stillIndex`. The
  clock is one timer per frame, through the app's `Scheduler`. The queue is built by the
  app's context without sounds (`animate(session, null, { silent: true })`): the hero never
  makes a noise.
- **Accessibility.** The board sits in an `inert` wrapper inside a `figure` named by its
  caption ("A recorded game of backgammon between TD 2-ply (White) and TD 0-ply (Black),
  replayed on a loop..."): the 27 buttons of a board that is not the visitor's add no tab
  stop, and the caption is the text alternative. It is static, so nothing is announced.
  **Pause the replay** / **Play the replay** is a native button (WCAG 2.2.2); nothing takes
  focus. With reduced motion the hero starts paused on a still position (the first play
  made after frame 24) and waits for **Play**; then every position stays 1.5 s and nothing
  moves between them.
- **Offline.** The route has no loader and the hero calls no server: with the API down the
  page opens and the hero plays; the ways in are links, and the pages they open say what
  failed.

**Recording it again.** `backend/server/scripts/record_landing_match.py` plays an
exhibition on the real server in memory (the composition root over an in-memory database,
`POST /api/v1/arena/matches` through FastAPI's test client, seeded dice, no pace, the two
bots deciding in-process at a fixed depth) and writes its replay. From the repository's
root, with the committed pair and seed (2; about half a minute):

```bash
uv run python backend/server/scripts/record_landing_match.py \
    --out frontend/src/features/landing/landing-match.json
```

`make record-landing` runs the same command (`ARGS="--check"` passes options).

`--seed`, `--white`, `--black` (`bot-td-0ply`, `bot-td-1ply` or `bot-td-2ply`: free bots
only) and `--length` change the match; `--check` records again and exits 1 if the file
differs, which tells that a bot, the engine or the protocol has changed the match. Run it
again, and commit the file, when the board or the bots change.

Tests: the reducer, `dwellMs`, `HeroSession` and the committed recording (schema,
numbering, a finished match of two bots, size); Testing Library with a manual clock for the
hero (it plays, loops, pauses by keyboard, waits with reduced motion, says what it is) and
the page (links, axe in jsdom in the six presets); `app/landing-routes.test.tsx` for the
route, offline; `e2e/stack/landing.spec.ts` in Chromium. The visual baselines the ticket
asked for (the first frame, reduced motion) are not committed: the Linux image was off
when this was written (BG-76 spec, Q012).

## App shell and routes

`src/app` is the composition root (TY712). `createAppContext(platform)` builds the
page's services once: a TanStack Query client, the API client bound to the page's
origin, and `GameSessions`, the registry of game sessions, whose sockets renew the guest
session when the server answers 4401. `main.tsx` passes `browserPlatform()` (the page's
location, the browser's WebSocket and timers); tests pass the fake socket and a manual
clock. `createAppRouter(context, history?)` builds the router over the same services,
and `App` renders the theme the player chose (see
[Preferences and settings](#preferences-and-settings); Classic Tournament when the system
is light and Midnight when dark, until they choose), `QueryClientProvider`,
`ApiClientProvider` and `RouterProvider`.

| Route                              | What it shows                                                                                                                  |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `/`                                | The landing page (`features/landing`): what the project is, three ways in, and the hero, a board that replays a recorded match |
| `/play`                            | The play page (`features/play`): the new-game form and its bot picker beside the board in the opening position                 |
| `/matches/$matchId`                | The game room (`features/game`), after its loader has loaded the guest and the match, and opened its session                   |
| `/history`                         | The guest's matches (`features/history`), newest first                                                                         |
| `/matches/$matchId/replay?frame=N` | A match's replay (`features/replay`), at the event numbered `N`                                                                |
| `/arena`                           | The arena (`features/arena`): two bot pickers, the format, and the live and recent matches between bots                        |
| `/arena/$matchId`                  | The watch view (`features/arena`), read-only and live, after its loader has opened a watcher session                           |
| `/leaderboard`                     | The bots ranked by rating, with their points per game against PubEval (`features/bots`)                                        |
| `/settings`                        | The settings page (`features/settings`): the theme picker, the animation speed and the sound                                   |
| `/settings/theme`                  | The theme editor (`features/settings`); `#theme=v1.…` in the address opens a shared theme                                      |
| anything else                      | "Page not found", with a link to a new game (`/play`)                                                                          |

- **Pages load on demand** (BG-77). Only the landing page, the frame and the error pages are in
  the first script: every other page, with the loader of the game room and the watch view, is a
  chunk (`lazyRouteComponent`) that the router fetches when its link is hovered, focused or
  followed (`defaultPreload: "intent"`; the room and the watch view do not preload, since
  their loaders open a session). The routes of the play page, the arena, the leaderboard and
  the replay also have a loader that starts the request their page will read, without waiting for
  it, so the data and the chunk arrive together; the catalogue's and the replay's options stay
  fresh for 5 s (`PREFETCH_GRACE_MS`) so that the page takes that answer instead of asking again.
  The sizes are held by [the size budget](#quality-budgets).
- **The guest session is created on first use**: starting a match or opening a room
  posts `/api/v1/guest-sessions` once, and TanStack Query keeps the user. A REST call
  refused with `NOT_AUTHENTICATED` renews it and runs once more.
- **The room's errors** have their own page: "No such match" (an unknown match, or an
  address whose id cannot be one, refused without a request), "Not your match" (403),
  and "The match could not be loaded" with **Try again**, which runs the loader again.
  Each offers a new game.
- **Features know no routes**: the play page reports the new match's id with
  `onStarted`, the room gets its session and its links ("New game", "Replay this
  match") from its route, and the history and replay pages get link builders (`links`)
  and, for the replay, the frame and its changes.

## Talking to the server

The wire is the generated contract (see [API client](#api-client)); everything that
arrives is parsed with its Zod schema and mapped to read-only, branded domain types in
`src/shared/match` (`MatchSnapshot`, `MatchState`, `MatchEvent`, `Decision` with its
`PlayGraph`…), so no component sees a wire DTO, and an invalid frame is reported, never
cast into shape.

### REST

`src/shared/api` holds the REST helpers of the slice: `startMatchAsGuest` and
`loadMatchAsGuest` (through `loadMatchOptions` and `queryClient.query`), on top of
`ensureGuest`, `renewGuest` and `withGuest`. Every failure is an `ApiError` whose
`failure` is `refused` (the server's `ErrorResponse`, with its code), `unreachable` or
`invalid-response`; `describeApiError` says it in a sentence, and `describeErrorCode`
gives every error code of the contract its own sentence. `loadBotCatalogue` and
`botCatalogueOptions` (BG-68) read `GET /api/v1/bots`, which needs no session, and map it to
`BotCatalogue` (`src/shared/match`): the mapper refuses a list with a repeated id, rungs out
of order, or a bot whose levels and default level disagree.

Hey API types the `queryFn` of its Query options as optional, which `queryClient.query`
and `useQuery` refuse under `exactOptionalPropertyTypes`: wrap generated options in
`definedQueryOptions(...)`. `fetchQuery` and `ensureQueryData` are deprecated in TanStack
Query 5.108; use `queryClient.query`.

### `WsClient`

`src/shared/ws/ws-client.ts` is the transport of one match's socket for a player (ADR-005,
the handshake page of the protocol chapter), over `MatchLink` (`match-link.ts`), which owns
the socket's life for it and for the watcher's `WatchClient` (BG-71, a client with no
`send`):

- `connect(signal)` opens `/ws/matches/{id}` on the page's host and keeps the connection
  until the signal aborts, which closes it with 1000. On every open it sends `hello` with
  the last applied `seq`, then the commands still unanswered.
- `send(command, turnId)` gives the command a UUIDv7 `cmd_id` (a generator on
  `crypto.getRandomValues`, checked against the contract's pattern) and resolves with
  its outcome: `applied` (with `duplicate`), `refused` (code and message) or `dropped`.
  It never rejects. A command stays pending until an `ack` or an `error` carries its id,
  and is sent again, with the same id, after every reconnect.
- `resync()` sends `hello` again; `on(type, listener, { signal })` listens to typed events
  (`opened`, `message`, `refusal`, `invalidFrame`); `store` is a Zustand vanilla store
  with the connection's status.
- The socket factory, the scheduler, the jitter's random source and the id source are
  injected, so its tests run without a network or real timers.

| Close code                                   | What the client does                                                                                  |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| 1013 (fell behind)                           | Reconnects at once                                                                                    |
| 4401 (no valid session)                      | Renews the guest session, then reconnects after the backoff                                           |
| 4403, 4404, 4426, 4429, 1009                 | Stops for good: not a player, no such match, outdated page, too many watchers (BG-71), frame too long |
| anything else (1000, 1001, 1006, 1011, 1012) | Reconnects after 500 ms doubling to 30 s, with equal jitter                                           |

The backoff starts again once a connection delivers a valid frame. A browser sees a
refused `Origin` as 1006, so a misconfigured origin shows as endless reconnections.

### `GameSession`

`src/shared/game-session/game-session.ts` holds one match's live state in a Zustand
vanilla store, read with `useSessionState(session, selector)`:

- **Order.** An `event` at `seq + 1` replaces the match with its `state` and becomes
  `lastEvent`; one at or below is ignored; one further on is a gap, which sends one
  `hello` until the catch-up answers. A `snapshot` replaces everything, even behind; a
  REST snapshot (`load`) is adopted only when newer.
- **Decisions.** A `decision_required` is pending only while its `turnId` is the current
  `seq`; an event or a new connection drops it (the server sends it again after `hello`).
- **Actions.** `act(command)` sends a command for the pending decision if the decision
  lists its type, once: `answering` holds the turn until the outcome arrives, so an `ack`
  that comes after the next decision does not block it.
- **Notices.** A refused command or an `error` frame becomes a notice with the code's
  sentence, then a resync; an unreadable frame becomes a notice with its issues, without
  a resync.
- **Commentary** (BG-69). `commentary` is one list of what the bots said, beside `log`: the
  lines of each event applied and of each snapshot taken, in `seq` order and once for each
  `(seq, author, kind)` (`mergeCommentary`, `src/shared/match/commentary.ts`), so lines that
  a snapshot carries and an event repeats, or a reconnect brings again, appear once. It is
  the only copy (TY713): the lines of one event, the latest notice of each seat and the
  words about a silent bot are functions of it. The room is not told what was said before
  the page opened: the REST snapshot carries no commentary, so earlier lines are in the
  replay (a `snapshot` that a catch-up sends carries the last 20, and they are listed).

`WatchSession` (BG-71, `watch-session.ts`) is the watcher's: the same order rules, and the
same `commentary`, over a `WatchClient`, with the welcome (players and perspective) and no
decision, no `answering` and no `act`; `useWatchState(session, selector)` reads it. The animation queue follows either
(`AnimatedSession`).

`GameSessions.open(snapshot)` returns the one session of a match and loads the snapshot
into it; `useConnectedSession(session)` connects it while a component is mounted.

## Game room

`src/features/game` is the room, on top of the session:

- the header: the match's title, the score with a **Crawford game** badge, one card per
  player (name, side and checker colour, pip count, presence, **To play** on the side
  that must decide) and the connection's status (why the server refused it, with
  **Reload the page** for an outdated page);
- the table: the board, the live region that says what each move did (**Move input**),
  the action bar (**Your decision**) and the keyboard shortcuts;
- the last event in words, the match's winner, and the tabs (`MatchTabs`,
  `src/shared/match-ui`): **Moves** lists the events applied since the page loaded or last
  resynchronised, and **Commentary** (BG-69, below) what the bots said, when a seat is held
  by a bot (chat joins them in M4).

The action bar offers only the actions the decision lists: **Roll the dice**,
**Double**, the answers to a double or a resignation, **Start the next game**, and
**Resign**, which shows the three levels. For a play it adds the dice left, **Undo**,
**Confirm the play** and **Type moves**.

### Commentary

`MatchTabs` is the game room's and the arena's watch view's tab list, built by hand to the
WAI-ARIA tabs pattern (no package: one tab stop on the selected tab, Left, Right, Home and
End move and select, the selected tab labels its panel). **Commentary** exists exactly when a
seat is held by a bot (`speakersOf(seats, catalogue)`), so hot-seat has no such tab. It is the
selected one at first when a bot comments (Claude), and Moves otherwise; the guest's choice
then holds.

- **A line** (`CommentaryLineItem`) shows its author, the bot's name and the seat's colour (the
  same bot may hold both seats of an exhibition), its kind (**Comment** from Claude,
  **Analysis** from a network bot, **Notice** from a seat that fell back to the heuristic bot)
  and its text. The text is model output and is rendered as a React text node, wrapped with
  `overflow-wrap: anywhere` so nothing overflows 390 px; it is never parsed as markup.
- **The newest in view.** While the guest is at the end of the list, the panel sets its own
  scroll offset when lines arrive (`useKeepEndInView`): an instant move, so reduced motion needs
  no case; it never calls `focus()` or `scrollIntoView`, so it cannot take the focus or move the
  page, and a guest who scrolled up to read is not pulled back.
- **A bot that does not comment.** Which bots comment is the server's to say: the catalogue's
  `commentary` field (`comment`, `analysis` or `none`, BG-69; `GET /api/v1/bots`), never a bot
  id in the sources. The routes read the catalogue (`useBotCatalogue`) and hand it to the room as
  `bots`; the panel says "Random does not comment on its plays." for a `none` bot, what to
  expect from a bot that talks before its first line, and nothing about a bot the catalogue does
  not list (Claude while its switch or budget hides it, or the list not yet loaded).
- **Notices.** The latest notice of each seat (`noticesOf`) is also a sentence under the
  connection's status, in the server's own words after the seat's colour (`BotNotices`).
- **The live region** (`CommentaryAnnouncer`, owned by the tabs, so it speaks whichever tab is
  shown): polite and atomic, visually hidden and always in the page. It announces a new line as
  `Claude Opus 5.5, comment: Hitting loose.`, at most once every 4 s; lines that wait are summed
  up (`3 new lines. Latest, ...`) so a bot with no pace cannot flood a screen reader, and lines
  present when the page opened are never announced (`useThrottledAnnouncement`, over the pure
  `pendingLines` and `waitBefore` in `announcement.ts`). **Announce new commentary to screen readers**
  (the settings page and the room's Settings, preference `announceCommentary`, on by default)
  turns it off, and back on from the lines then present.

### Move input

`src/domain/move` walks the legal-move graph of the roll (ADR-003); the room only
follows its edges and sends the reached leaf's play id when the play is confirmed:

- `MoveGraph` is an immutable walk: the movable checkers are the starts of the current
  node's edges; a destination is where chained moves of one checker lead (`13/7/6`);
  routes to one destination that end in different nodes (a hit on the way, another die
  to bear off) are offered as a choice; a node with a single edge, or a single reachable
  leaf, continues by itself (forced moves, announced, never sent before the confirm).
- The `move-input` reducer has four states, `idle`, `selected`, `dragging` and
  `choosing`, and turns presses, drags, Escape, undo and typed notation into steps of the
  walk. Undo goes back before the player's last move and the forced moves after it;
  forced moves at the start of the turn stay. The state belongs to its decision's turn:
  a new decision starts fresh.
- Presses (click, tap, Enter or Space on a point) pick up a checker and put it down.
  Drags use Pointer Events on the board's movable points, for mouse, pen and touch
  (`touch-action: none` on those points only); the checker follows the pointer, and a
  drop off the board puts it back. The board only reports presses and drops
  (`BoardInput`); what they mean is the reducer's.
- Typed notation is in the mover's numbering: `13/7 8/7`, `13/7/6`, `bar/22`, `6/off`,
  `13/7(2)`, with `*` optional. `13/6` works when it can be played one way only.

In hot-seat, the board turns to the side that must decide (or else to the side on
turn), so each player sees their home board at the bottom and their own numbering in the
points' names and in notation.

### Keyboard shortcuts

The board is one tab stop: arrow keys, Home and End move between the points, the bar and
the trays. The room's shortcuts work anywhere but in a text field, without Control, Meta
or Alt; each button names its key in `aria-keyshortcuts`, and the room lists them under
**Keyboard shortcuts**.

| Key            | Does                                                |
| -------------- | --------------------------------------------------- |
| Enter or Space | Pick up the focused point's checker, or put it down |
| Escape         | Put the checker back, or close the choices          |
| R              | Roll the dice                                       |
| D              | Double                                              |
| U              | Undo the last move                                  |
| C              | Confirm the play                                    |
| Q              | Show the resign levels                              |
| N              | Type moves                                          |

### Animation and sound

`src/shared/animation` holds `AnimationQueue`: one per room, built by the room's loader
and run by the room while it is shown. It follows the session's store and plays each
applied event in `seq` order:

- a roll (`dice_rolled`, `opening_rolled`): the dice tumble, 400 ms;
- an opponent's `play_made`: one step per move, each showing the position after that
  move (the server's moves drawn on its previous state, with `positionAfter`); the
  checker hops in 220 ms, and a move that hits takes 330 ms while the hit checker flies
  to the bar;
- anything else, and the plays of this page's own sides (already drawn by the player's
  moves): the event's state at once.

Every duration is multiplied by the speed: Slow × 1.5, Normal × 1, Fast × 0.5. A
snapshot, or more than three events waiting, jumps to the session's state, and once the
queue is empty the board shows exactly the session's state. While the queue plays, the
action bar waits and the board takes no input.

The board animates a step through its `motion` prop: it draws the new state, then flies
the checkers with the Web Animations API from where they were (stable checker ids,
ADR-007), in a layout effect so the new state never flashes. No animation library is
used.

`src/shared/audio`'s `SoundBoard` synthesises the dice, checker and hit sounds with the
Web Audio API (no audio files); features never touch Web Audio. Its context is created
on first use and resumed on the room's first press or key, as browsers require. The
queue's steps and the player's own moves play them.

**Settings and accessibility.** **Settings**, at the bottom of the room, holds the
animation speed (Slow, Normal, Fast) and **Sound effects**: the same controls as the
settings page, over the same preferences, kept in `localStorage` (see
[Preferences and settings](#preferences-and-settings)). When the system asks for reduced motion
(`prefers-reduced-motion: reduce`), every update is instant whatever the speed, and the
settings say so; each event still sounds once. Sound never carries information alone:
the **Last move** line and the **Moves** tab say what happened. The browser suite runs
with reduced motion.

## History and replay

A guest reviews its own games: the header's **History** link opens `/history`, and each
match there opens its replay. Both read BG-44's endpoints as the guest (the guest session
is created on first use and renewed once when the server no longer knows it) and parse
every body with the generated Zod schemas before `src/shared/match/history-mapping.ts`
turns them into read-only domain types (`MatchSummary`, `Replay`, `ReplayFrame`). Nothing
here works out a position: a replay frame carries the match as it stood after its event,
and the viewer draws it (ADR-003).

### History page

`src/features/history`: **Match history** lists the guest's matches (`GET
/api/v1/me/matches`), newest first, 20 at a time, through an infinite TanStack query that
follows each page's `next_cursor`; **Show older matches** asks for the next page and moves
the focus to its first match. A row says how the match is scored and against whom ("5-point
match against Random", "3-point match in hot-seat"), how it stands or ended from the
guest's side ("Won 3 to 1", "Lost 0 to 5", "In progress, 2 to 1"; in hot-seat the side that
won), when it started, and links to **Replay** and, while it is played, **Game room**. An
empty history says how to start a game. The page always says that the history belongs to
this browser: the guest is a cookie (ADR-010), so clearing it, or playing from another
browser, starts a new and empty history.

### Replay viewer

`src/features/replay`: the replay of a match (`GET /api/v1/matches/{id}/replay`, read page
by page into one `Replay`, 500 frames at a time, checked to number `version` frames
without a gap). It shows, for the event chosen:

- the title, the score with the **Crawford game** badge and the player cards, with the pip
  counts of the position shown (the room's own panels, shared in `src/shared/match-ui`);
- the board, read-only (no input, no animation), with the dice and the cube of that moment,
  the guest's seat at the bottom (White in hot-seat); a moment without a game (before the
  first game, while one waits for its opening roll) shows the opening set-up;
- the event in words in a live region, `Event 12 of 23: White played 13/7 8/7.`, followed
  where the chart has a point by `Your chance to win: 54%, gammon or better: 18%.`;
- the controls: a scrubber (a native range input named **Event**, valued `12 of 23`) and
  the buttons **Start**, **Previous game**, **Previous turn**, **Previous event**, **Next
  event**, **Next turn**, **Next game** and **End**. A button with nowhere to go is
  `aria-disabled`, not `disabled`, so the focus stays on it;
- the list of every event, each a button that jumps to it, the current one marked
  `aria-current="step"`; the list scrolls itself, never the page;
- the **commentary** of the event shown (BG-69), under the board: a section with the lines the
  bots said with that event (`ReplayCommentary`, the same lines as the room's), or "Nothing was
  said with this event."; a note for each bot that does not comment; nothing in a replay of
  hot-seat. It follows the scrubber, the keys and the chart. The lines are in a polite live
  region, so a screen reader hears them when the guest moves to an event that has some, and the
  list of events marks those events with a speech-bubble mark and, for a screen reader, ", with
  commentary";
- the **win-probability chart** (BG-70), when the server analysed the match (below).

A turn ends at its `play_made` or `turn_passed` event and a game starts at its
`game_started` event; stepping back from the middle of a turn or a game first reaches its
own start. `src/domain/replay` holds that navigation, over two marks per frame and no rule
of backgammon.

The event shown is the URL's: `?frame=12` is the event whose `seq` is 12. Every move
replaces the URL's entry (Back leaves the replay instead of rewinding it), and a link opens
the same moment; a missing or invalid `frame` means the first event, a too large one the
last. A match in progress shows its events so far, with a link to its game room. A match
that is not the guest's says so ("not played in this browser"), and a failure of the
network or the server offers **Try again**.

**Keyboard.** The keys work while the focus is on the controls or on the list of events,
not on the board, whose arrow keys move between its points; a key with Control, Alt or
Meta is the browser's. Each button names its key in `aria-keyshortcuts`, and the viewer
lists them under **Keyboard shortcuts**.

| Key                    | Does                    |
| ---------------------- | ----------------------- |
| Left, Right            | One event back, forward |
| Shift with Left, Right | One turn back, forward  |
| Page Up, Page Down     | One game back, forward  |
| Home, End              | The start, the end      |

Nothing moves on its own, so reduced motion needs no special case.

#### Win-probability chart

Every replay frame carries `analysis` (BG-64): the TD network's cubeless chances for both
sides in the position the frame shows, or `null` (no game on the board, or no network on
the server). `WinChart` draws the viewer's side's chance of a win (the guest's seat, White
in hot-seat) under the controls, in SVG, with no chart library, from the pure functions in
`src/domain/replay/win-chart.ts` (the series, its reduction, the scales and paths, the
facts of the summary):

- a solid line for the chance of a win and, under it, a dashed line over a lighter band for
  the chance of a gammon or better, one run per game (the line breaks between games: a
  game's last frame is exact, and the next starts near 50%); a frame without analysis is a
  gap, never a point;
- a dotted line and a label (`G1`, `G2`) at each game's start, a diamond on each double,
  and a cursor on the event shown, which moves with the scrubber because both read the one
  `?frame=` of the URL;
- a click on the chart asks the viewer for the nearest event, through the same callback as
  the scrubber, so the URL, the board and the list move together. The SVG is no control:
  it has no tab stop and no keys of its own. The viewer's keys also work while the focus
  is in the chart's section, whose only tab stop is the toggle **Show data table**;
- a long replay is reduced to at most 400 points (`MAX_CHART_POINTS`), the lowest and
  highest chance of each bucket and each game's ends kept, so no peak is lost; the summary
  and the chance at the event shown read the whole series;
- the text alternative names the image: `Over 2 games, your chance to win starts at 52%
(event 4), the biggest swing is from 60% to 35% (events 10 to 11), and it ends at 0%
(event 23).` (the end of a game, whose chance is its result, is no swing). The chance at
  the event shown is in the caption and in the live region, and the table lists the points
  drawn (event, game, chance to win, chance of a gammon or better, a note for a double and
  for the event shown);
- the caption says what the numbers are: the network's estimate for a single game, without
  the cube, not a solved position and not the match equity. A replay whose frames all carry
  `null` shows no chart and says why; the viewer works as before.

Colours are theme tokens (`ui.accent` for the win line, `ui.textMuted` for the gammon line,
the labels and the game starts, `ui.text` for the cursor and the diamonds), so it reads in
all six presets and a custom theme; the two series also differ in line style and band, and
a legend names each in words. Nothing animates.

## Testing the network edge

Tests fake only the network and the clock (TY741), with helpers in `src/test`:

- `mock-api.ts`: `setupMockApi(...handlers)` starts MSW for a test file, fails on
  unhandled requests, records every request (`calls()` gives `METHOD /path`), and comes
  with handlers for the guest session, starting and loading a match, the history
  (`historyHandler`, by pages and cursors), a replay (`replayHandler`, which pages the
  frames by `after` and `limit` as the API does), refusals and network errors. Paths
  are relative: MSW resolves them against jsdom's origin,
  `http://localhost:3000`, the origin the API client is bound to (Node's `fetch` needs
  absolute URLs).
- `fake-socket.ts`: a `FakeSocketServer` whose factory records each connection; a test
  opens a connection, delivers frames, drops it with a close code, and reads the frames
  the client sent.
- `manual-scheduler.ts`: a scheduler whose time moves only when a test advances it.
- `protocol-frames.ts`: frames built from the golden protocol fixtures, parsed with
  their schemas, with a new `seq`, `turn_id` or id. `replay-fixtures.ts` parses the
  recorded match (Alice's 23-event match against Random, its final snapshot and a page of
  her history), which the history and replay tests serve through MSW; `withAnalysis` adds
  illustrative network chances to its frames (the golden frames carry `analysis: null`), for
  the win-probability chart's tests.
- `axe.ts`: runs axe-core on a rendered tree, with the rules jsdom can judge (contrast and
  target size need a browser and are left to the manual run and the Playwright suite).
- `arena-fixtures.ts` and `watch-sessions.ts` (BG-71): the exhibitions and the watcher's
  welcome from the golden fixtures, and a `WatchSession` over the fake socket.
- `hero-feel.ts` (BG-76): the landing hero's animation queue on a manual clock, with the
  motion setting and the speed a test chooses.
- `render-app.tsx` renders a component with a fresh `QueryClient` (no retries), the API
  client and a theme; `game-sessions.ts` creates a session over the fake socket.
- `setup.ts` also replaces jsdom's `window.scrollTo`, which logs "not implemented" when
  the router scrolls after a navigation.

## API client

The server's Pydantic models are the only definition of the wire (ADR-006, BG-25).
`make gen-types`, from the repository root, exports them to `contracts/openapi.json`,
then runs `npm run gen:api`, which generates the client into
`src/shared/api/generated/` with `@hey-api/openapi-ts` (configured in
`openapi-ts.config.ts`):

| File                           | What it holds                                                                                     |
| ------------------------------ | ------------------------------------------------------------------------------------------------- |
| `types.gen.ts`                 | A type per schema and per operation; the message unions stay discriminated on `type`              |
| `zod.gen.ts`                   | A Zod schema per type (`zServerMessage`, `zClientMessage`, `zCommandId`, …) and per response      |
| `sdk.gen.ts`                   | `checkHealth`, `createGuestSession`, `readMe`, `startMatch`, `loadMatch`; responses parsed by Zod |
| `@tanstack/react-query.gen.ts` | Query options and keys for the reads, mutation options for the writes                             |
| `client.gen.ts`, `client/`     | The fetch client, bundled: no runtime package                                                     |

- **Never edit the folder by hand**, and commit it with the contract. `make check-types`
  (part of `make check`, and CI's "Contract drift" job) regenerates both into a
  temporary folder and fails when they differ. ESLint, Prettier and coverage leave the
  folder out.
- **The folder is a TypeScript project of its own**, `tsconfig.generated.json`: the
  bundled client does not satisfy `exactOptionalPropertyTypes`, so that project turns
  it off, and the app reads the project's declarations with every option on.
- **Values from the wire are parsed, never cast** (TY405, TZ103): `parseWire` from
  `src/shared/api` takes a generated schema and a value, and returns the value or its
  issues (`path: message`). The generated object schemas drop a field they do not know
  instead of refusing it, so a field that a newer server adds does not break an older
  page; a missing field, a wrong type or an unknown `type` is refused.
- **Ids are branded in `src/shared/api`, never in the folder** (TY107): `MatchId`,
  `UserId`, `CommandId`, `TurnId` and `PlayId`, whose guards (`isMatchId`, …) and
  mappers (`toMatchId`, …) use the generated schemas.
- **The session cookie** needs nothing from the client: the browser sends it on
  same-origin requests, so configure no `auth`. The app's client is
  `createApiClient(origin)`, bound to the page's origin; pass it to the SDK and the
  Query options as `{ client }` (see [Talking to the server](#talking-to-the-server)).
- **Vitest reads the golden protocol fixtures** (`contracts/fixtures/protocol-messages.json`,
  loaded by `src/fixtures/protocol-fixtures.ts`) with the generated schema each one
  names, and checks that copies broken on purpose are refused.

## Themes

Themes are data (BG-16, ADR-008). `src/domain/theme/` defines them, with Zod as its
only package; `src/shared/theme/` applies them.

- **`ThemeV1`** is a versioned Zod schema: `version: 1`, a `name`, the colour tokens
  below and a page background. Colours are hex only (`#rrggbb`, stored in lower case),
  and every object is closed. `parseTheme(json)` returns the frozen theme, or every
  issue with its field, such as
  `checkers.white.fill: expected a hex colour such as #1a2b3c, got "white"`.
- **Backgrounds** are `solid`, `gradient` (linear, 0 to 359 degrees, 2 to 5 colours),
  `pattern` (`dots`, `grid` or `stripes`, a 4 to 64 px tile, in an ink colour on a
  base colour) or `image` (the `felt` or `walnut` texture, tinted by a colour).
- **Checker markers.** Each side can carry a `dot`, `ring`, `cross` or `diamond`, so
  the sides differ by more than colour. The shape is not a colour, so components read
  it with `useTheme()`.
- **Presets.** `THEME_PRESETS` holds Classic Tournament, Walnut & Brass, Midnight,
  Nordic Minimal, Colour-blind Safe (Okabe–Ito orange and blue, with dot and cross
  markers) and High Contrast; `getThemePreset(id)` finds one, and
  `isThemePresetId(value)` checks a URL parameter.
- **Contrast.** `checkThemeContrast(theme, level)` measures text, controls, focus,
  points, checkers on every surface, dice, the cube, markers and whether the sides can
  be told apart. Every preset passes the `standard` level (text 4.5:1, graphics 3:1);
  High Contrast passes `enhanced` (7:1 for everything). The tests fail otherwise.
- **`ThemeProvider`** applies a theme to its children. It sets one CSS variable per
  token on the element it renders, paints the background (`--theme-background`), sets
  `color-scheme`, and provides `useTheme()`. Providers nest and can sit side by side,
  and a new theme re-themes the same element without a reload. Until players choose a
  theme, the app shows Classic Tournament when the system is light and Midnight when it
  is dark.
- **`ThemeV1` is frozen** from M3, when themes are stored and shared (ADR-008, decision
  7): `theme-v1-frozen.test.ts` holds stored V1 themes of every background kind, and
  fails if the schema stops accepting one. A change that would reject a stored theme
  needs a `ThemeV2` and a migration from V1.

### Preferences and settings

The player's choices live in the browser and nowhere else (BG-42, ADR-010: guests only).
`Preferences` (`src/shared/preferences`) is the one service that owns them, in a Zustand
vanilla store that components read with `usePreferences(preferences, selector)` and only
its methods change:

| State                | Holds                                                                                 | Changed by                  |
| -------------------- | ------------------------------------------------------------------------------------- | --------------------------- |
| `theme`              | A `ThemeChoice`: `system` (the default), a `preset` with its id, or `custom`          | `setTheme(choice)`          |
| `customTheme`        | The `ThemeV1` the player designed and saved, or `null`; kept while a preset is chosen | `saveCustomTheme(theme)`    |
| `speed`              | `slow`, `normal` or `fast` (BG-28)                                                    | `setSpeed(speed)`           |
| `sound`              | Whether the sound effects play (BG-28)                                                | `setSound(sound)`           |
| `announceCommentary` | Whether the room's live region announces what the bots say (BG-69), on by default     | `setAnnounceCommentary(on)` |
| `newGame`            | The last opponent, difficulty and format of a new game (BG-68)                        | `setNewGame(newGame)`       |

- **Storage.** After each change the state is written to `localStorage` under
  `bg.preferences.v1` as `{ version: 1, theme, customTheme, speed, sound, announceCommentary, newGame }`. Another
  browser, or a cleared site, starts from the defaults; nothing goes to the server. The
  older `bg.feel.v1` is not read.
- **Reading is parsing** (TY405). The envelope is read with Zod, the choice with
  `parseThemeChoice`, a saved theme with `parseTheme`, and each part falls back on its
  own: a theme that no longer parses, a preset that no longer exists or a `custom`
  choice without a theme means "follow the system", and the speed and sound stay. Text
  that is not JSON, another `version`, or a storage that throws on reading give the
  defaults; a storage that throws on writing leaves the change for this page.
- **`App`** resolves the theme to wear with `resolveThemeChoice(choice, customTheme,
scheme)` (`src/domain/theme`) and hands it to the `ThemeProvider`, so a change
  re-themes the page in place.
- **`/settings`** (`features/settings`): a radio group of "Match my system", the six
  presets and, once saved, "Your theme: <name>", each with a strip of its colours drawn
  in a nested `ThemeProvider` and a line about it, then the animation speed, the
  sound and the announcement of commentary (`FeelControls`, which the game room's own "Settings" shows too). The widgets
  are native (radios in fieldsets, TY720), so the arrow keys, names and states come
  with the platform.

### Theme editor

`/settings/theme` (BG-43, `features/settings`) is where a player designs a theme.

- **Start from** any preset, the saved theme or an imported one; the copy is named
  `<name> (custom)`. The name, every colour token by group (Interface, Board, Points,
  Checkers, Dice, Doubling cube), each side's marker shape and the page background
  (solid, gradient, pattern or texture, chosen by name: no URL and no CSS enters a
  theme) are edited with a hex field and the browser's colour picker.
- **The draft is a reducer** (`theme-draft.ts`, TY715). Every edit goes through
  `parseTheme`: a valid text replaces the colour; a refused one stays in the field, as
  typed, with a message that names the field, while the preview and the picker keep the
  last valid colour. Saving waits until no field is refused.
- **The preview** draws the board (checkers on points, on the bar and borne off, both
  dice, the cube) and a sample of the interface inside a nested `ThemeProvider`; the
  page keeps the player's own theme. It is inert (decorative): its caption says what it
  shows.
- **Contrast** lists each failing check of `checkThemeContrast`, at the standard or the
  enhanced level, with its ratio, the minimum it misses and the tokens involved.
  Warnings do not block saving.
- **Colour-blind simulation.** "Preview as" re-draws the preview through protanopia,
  deuteranopia, tritanopia or greyscale. `simulateTheme(theme, vision)` maps every
  colour token and background colour with Machado, Oliveira and Fernandes' matrices
  (2009, severity 1.0, applied to linear sRGB) or, for greyscale, the WCAG luminance,
  so the same board draws the simulation and a test checks it on known colours. It is an
  approximation of one common condition, not a verdict; the contrast panel stays on the
  real colours.
- **Save** calls `preferences.saveCustomTheme`, which applies the theme everywhere and
  keeps it in `localStorage`.
- **Export and import.** A theme leaves the browser as a JSON file (`Download JSON`) or
  a link, and enters through `parseTheme` like any untrusted data.

| Format | Shape                                                                                              | Bound                       |
| ------ | -------------------------------------------------------------------------------------------------- | --------------------------- |
| JSON   | The `ThemeV1` as indented JSON, `<name>.theme.json`                                                | 16,384 characters           |
| Link   | `<origin>/settings/theme#theme=v1.<payload>`; payload = compact JSON, UTF-8, base64url, no padding | 4,096 characters of payload |

The link carries the theme in the URL's fragment, which no server receives. An import
(a file, pasted JSON, a pasted link or a whole pasted address) that is too long, not
JSON, not base64url, not UTF-8, of another version, or not a valid theme is refused with
every failing field named, such as `checkers.white.fill expected a hex colour…`. The
tests check that the largest possible theme fits the bound. A future `ThemeV2` link
starts with `v2.`.

### Using the tokens

Never write a literal colour. In HTML, use the Tailwind colours, such as
`bg-ui-surface`, `text-ui-text-muted` or `border-ui-border`; Tailwind's default
palette is removed, so `bg-red-500` does not compile. In SVG, use `fill-points-odd` and
`stroke-checkers-white-edge`, or `style={{ fill: "var(--theme-points-odd)" }}`.

| Token                         | CSS variable                          | Tailwind colour               | Paints                                                    |
| ----------------------------- | ------------------------------------- | ----------------------------- | --------------------------------------------------------- |
| `ui.surface`                  | `--theme-ui-surface`                  | `ui-surface`                  | Panels and cards that hold text and controls              |
| `ui.text`                     | `--theme-ui-text`                     | `ui-text`                     | Text on UI surfaces                                       |
| `ui.textMuted`                | `--theme-ui-text-muted`               | `ui-text-muted`               | Secondary text on UI surfaces                             |
| `ui.accent`                   | `--theme-ui-accent`                   | `ui-accent`                   | Buttons, links and selected controls                      |
| `ui.onAccent`                 | `--theme-ui-on-accent`                | `ui-on-accent`                | Text and icons on the accent colour                       |
| `ui.border`                   | `--theme-ui-border`                   | `ui-border`                   | Borders and dividers, which are decorative                |
| `ui.focus`                    | `--theme-ui-focus`                    | `ui-focus`                    | Focus indicators, on surfaces and on the board            |
| `board.frame`                 | `--theme-board-frame`                 | `board-frame`                 | The frame around the board                                |
| `board.bed`                   | `--theme-board-bed`                   | `board-bed`                   | The playing surface under the points                      |
| `board.bar`                   | `--theme-board-bar`                   | `board-bar`                   | The bar between the outer and home fields                 |
| `board.tray`                  | `--theme-board-tray`                  | `board-tray`                  | The bear-off trays and the cube rail                      |
| `board.highlight`             | `--theme-board-highlight`             | `board-highlight`             | Highlighted points and places, such as legal destinations |
| `points.odd`                  | `--theme-points-odd`                  | `points-odd`                  | Odd-numbered points, counted from the viewer              |
| `points.even`                 | `--theme-points-even`                 | `points-even`                 | Even-numbered points, counted from the viewer             |
| `checkers.white.fill`         | `--theme-checkers-white-fill`         | `checkers-white-fill`         | White's checkers                                          |
| `checkers.white.edge`         | `--theme-checkers-white-edge`         | `checkers-white-edge`         | The rim of White's checkers                               |
| `checkers.white.marker.color` | `--theme-checkers-white-marker-color` | `checkers-white-marker-color` | The marker on White's checkers, if it has one             |
| `checkers.black.fill`         | `--theme-checkers-black-fill`         | `checkers-black-fill`         | Black's checkers                                          |
| `checkers.black.edge`         | `--theme-checkers-black-edge`         | `checkers-black-edge`         | The rim of Black's checkers                               |
| `checkers.black.marker.color` | `--theme-checkers-black-marker-color` | `checkers-black-marker-color` | The marker on Black's checkers, if it has one             |
| `dice.white.face`             | `--theme-dice-white-face`             | `dice-white-face`             | White's dice                                              |
| `dice.white.pip`              | `--theme-dice-white-pip`              | `dice-white-pip`              | The pips on White's dice                                  |
| `dice.white.edge`             | `--theme-dice-white-edge`             | `dice-white-edge`             | The outline of White's dice                               |
| `dice.black.face`             | `--theme-dice-black-face`             | `dice-black-face`             | Black's dice                                              |
| `dice.black.pip`              | `--theme-dice-black-pip`              | `dice-black-pip`              | The pips on Black's dice                                  |
| `dice.black.edge`             | `--theme-dice-black-edge`             | `dice-black-edge`             | The outline of Black's dice                               |
| `cube.face`                   | `--theme-cube-face`                   | `cube-face`                   | The doubling cube                                         |
| `cube.text`                   | `--theme-cube-text`                   | `cube-text`                   | The value on the doubling cube                            |
| `cube.edge`                   | `--theme-cube-edge`                   | `cube-edge`                   | The outline of the doubling cube                          |

The page background is `--theme-background`, a value for the CSS `background` property.

### Adding a token

1. Add the field to `THEME_V1_SCHEMA` (`theme-schema.ts`); the compiler then asks for
   it in the token table of `theme-tokens.ts`.
2. Add its line to `src/styles/theme.css`; `src/app/tailwind-theme.test.ts` fails until
   you do.
3. Give it a colour in every preset, add a contrast requirement if it carries meaning
   (`theme-contrast.ts`), and add it to the table above.
4. Themes are stored and shared from M3, so this is a new schema version with a
   migration from V1 (ADR-008): `theme-v1-frozen.test.ts` fails until it is one. Add the
   token to the editor's labels (`features/settings/token-labels.ts`; the compiler asks
   for it).
