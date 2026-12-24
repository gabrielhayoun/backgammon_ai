# Backgammon AI: frontend

The browser client of the backgammon platform. For now its home page shows the themed
board in the opening position (see [Board](#board)), on top of the tooling, the board's
domain model (see [Board domain](#board-domain)) and the themes (see [Themes](#themes)).
A dev-only playground shows every board fixture in every preset (see
[Dev playground](#dev-playground)), and a Playwright suite watches it in four browsers
(see [Browser tests](#browser-tests)). Playing arrives in milestone M2.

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
- `@hey-api/openapi-ts` (pinned exactly) for the API client generated from
  `contracts/openapi.json`: SDK, Zod schemas and TanStack Query 5 options (see
  [API client](#api-client))
- npm, Node 24 (see `.node-version` at the repository root)

## Scripts

Run them from `frontend/`, after `npm ci`.

| Script                  | What it does                                                |
| ----------------------- | ----------------------------------------------------------- |
| `npm run dev`           | Start the dev server on port 3000                           |
| `npm run build`         | Type-check, then build to `dist/`                           |
| `npm run preview`       | Serve `dist/` on port 3000                                  |
| `npm run lint`          | ESLint, failing on any warning                              |
| `npm run format`        | Format every file with Prettier                             |
| `npm run format:check`  | Check formatting without writing                            |
| `npm run typecheck`     | `tsc -b`, no emit                                           |
| `npm run test`          | Run the unit tests once                                     |
| `npm run test:watch`    | Run the unit tests in watch mode                            |
| `npm run test:coverage` | Run the unit tests with V8 coverage                         |
| `npm run e2e`           | Run the browser suite (see [Browser tests](#browser-tests)) |
| `npm run gen:api`       | Regenerate the API client (see [API client](#api-client))   |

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

`src/main.tsx` only mounts the app and loads the global styles. Default exports are
not allowed in `src/`. `src/fixtures` (the board fixtures) and `src/dev` (dev-only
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
least 95% for lines, branches, functions and statements, and `src/shared` at least 90%
for lines and functions. The React Compiler adds memo-cache statements and branches to
components that no behaviour can reach, so they are reported for `src/shared` but not
gated. The generated API client is left out. `npm run test` skips coverage to stay
fast.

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
- **No rules.** The board draws what it is given. Move input (BG-27) adds handlers to the
  overlay's buttons and passes the legal destinations from the server's graph as
  `highlights`.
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

| Spec                             | What it checks                                                                                                                      |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `playground.spec.ts`             | The playground: what the URL selects, the form, the fallbacks, points at least 24 px wide, the arrow keys on a board                |
| `accessibility.spec.ts`          | axe on every preset (with the drawing cases) and on the default page: no violations, with axe's default rules plus `target-size`    |
| `visual-presets.spec.ts`         | Screenshots of the 5 drawing cases in the 6 presets                                                                                 |
| `baselines.spec.ts`              | Each profile's baseline folder holds exactly the files of the matrix                                                                |
| `playground-fixtures.spec.ts`    | Chromium only: the page with all 66 fixtures lists them in catalogue order                                                          |
| `accessibility-fixtures.spec.ts` | Chromium only: axe on every preset with all 66 fixtures                                                                             |
| `visual-fixtures.spec.ts`        | Chromium only: screenshots of the 61 goldens in Classic Tournament, and of the drawing cases from Black's side in Colour-blind Safe |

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
  goldens in Classic Tournament on Chromium, and the 5 drawing cases from Black's side,
  home left, in Colour-blind Safe on Chromium: 186 PNGs, 4.0 MB (22 KB each on average).
  The BG-17 spec (Q008) explains why the goldens are not shot in every preset.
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

## Game rules live on the server

The client never implements backgammon rules. After each roll the server sends a graph
of the legal moves. The UI walks that graph for clicks, drags, undo and confirm, then
submits the id of the chosen leaf. If the UI seems to need a rule, the server is
missing a field.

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
  same-origin requests, so configure no `auth`.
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
  theme (M3), the app shows Classic Tournament when the system is light and Midnight
  when it is dark.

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
4. Once themes are stored (M3), this is a new schema version with a migration from V1
   (ADR-008).
