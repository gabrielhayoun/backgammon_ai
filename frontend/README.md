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
