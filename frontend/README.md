# Backgammon AI: frontend

The browser client of the backgammon platform. For now its home page shows the themed
board in the opening position (see [Board](#board)), on top of the tooling, the board's
domain model (see [Board domain](#board-domain)) and the themes (see [Themes](#themes)).
Playing arrives in milestone M2.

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

Tests render two sets of positions, each through its own loader in `src/test/fixtures/`,
the only code that knows where the files live:

- `golden-fixtures.ts` loads the engine's 61 golden positions (BG-8) from
  `contracts/fixtures/golden-positions.json`, with Vite's glob import, since
  `eslint-plugin-boundaries` refuses imports from outside `src`.
- `board-fixtures.ts` loads `board-positions.json`, a hand-written set kept for the
  drawing cases the goldens do not cover: every cube owner, checkers of both sides on
  the bar at once, and a full tray.

### Coverage gates

`npm run test:coverage` enforces the thresholds in `vite.config.ts`: `src/domain` at
least 95% for lines, branches, functions and statements, and `src/shared` at least 90%
for lines and functions. The React Compiler adds memo-cache statements and branches to
components that no behaviour can reach, so they are reported for `src/shared` but not
gated. `npm run test` skips coverage to stay fast.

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
  `board.integration.test.tsx` renders every stand-in and golden fixture.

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
