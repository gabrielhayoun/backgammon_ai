# Backgammon AI: frontend

The browser client of the backgammon platform. For now it is a skeleton: a landing
placeholder, the tooling, and the board's domain model (see [Board domain](#board-domain)).
The board itself is drawn in milestone M1.

## Stack

- React 19 with React Compiler (Babel plugin, run through `@rolldown/plugin-babel`)
- TypeScript 6, strict (`noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `erasableSyntaxOnly`, …)
- Vite 8: dev server and preview on <http://localhost:3000>
- Vitest 5 with jsdom, Testing Library and `@vitest/coverage-v8`; fast-check for
  property tests
- ESLint 9 (typescript-eslint `strictTypeChecked`, react-hooks, react-refresh,
  jsx-a11y `strict`, boundaries) and Prettier (88 columns)
- Tailwind CSS 4 through `@tailwindcss/vite`, with the theme tokens as its only colours
  (see [Themes](#themes))
- Zod 4 for runtime validation, starting with the theme schema
- npm, Node 24 (see `.node-version` at the repository root)

## Scripts

Run them from `frontend/`, after `npm ci`.

| Script                  | What it does                        |
| ----------------------- | ----------------------------------- |
| `npm run dev`           | Start the dev server on port 3000   |
| `npm run build`         | Type-check, then build to `dist/`   |
| `npm run preview`       | Serve `dist/` on port 3000          |
| `npm run lint`          | ESLint, failing on any warning      |
| `npm run format`        | Format every file with Prettier     |
| `npm run format:check`  | Check formatting without writing    |
| `npm run typecheck`     | `tsc -b`, no emit                   |
| `npm run test`          | Run the unit tests once             |
| `npm run test:watch`    | Run the unit tests in watch mode    |
| `npm run test:coverage` | Run the unit tests with V8 coverage |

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

`src/main.tsx` only mounts the app and loads the global styles. Default exports are
not allowed in `src/`.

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

`src/test/fixtures/board-positions.json` is a hand-written **stand-in** for the GNU
Backgammon golden positions that BG-8 will export to `contracts/fixtures/`: the opening,
a bear-off, checkers on the bar, a tall stack and a finished bear-off. Tests load it
through `src/test/fixtures/board-fixtures.ts`, the only code that knows where the file
lives. To swap in the goldens, import the golden file there, adapt `parseBoardFixtures`
only if its format differs, and delete the stand-in.

### Coverage gates

`npm run test:coverage` enforces the thresholds in `vite.config.ts`: `src/domain` at
least 95% for lines, branches, functions and statements. `npm run test` skips coverage
to stay fast.

## Game rules live on the server

The client never implements backgammon rules. After each roll the server sends a graph
of the legal moves. The UI walks that graph for clicks, drags, undo and confirm, then
submits the id of the chosen leaf. If the UI seems to need a rule, the server is
missing a field.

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
