# Spec: BoardGeometry and shared board fixtures

**File:** `.knowledge/artifacts/tickets/BG-14/spec.md`
**Task ID:** BG-14
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-14-board-geometry`; Q001, Q011 and Q012 need the owner's confirmation)

---

## Overview

- **Summary.** Add the pure TypeScript board model the SVG board (BG-15) is drawn from:
  - `BoardGeometry`, an immutable class that lays out the frame, the 24 points, the bar,
    the bear-off trays, the cube rail, the checkers, the dice and the cube, measured in
    checker diameters and scaled to any board size;
  - a read-only position model with display pip counts;
  - a hand-written parser (schema) for board fixtures, and a hand-written stand-in fixture
    set used until BG-8 exports the GNU Backgammon golden positions.
- **Problem.** The board must look the same at every size, keep the viewer at the bottom,
  mirror the home side without CSS transforms, and stay usable on a 390 px phone (points
  at least 24 px wide, PRD FR-401). One geometry must drive both the drawing and the HTML
  input overlay (blueprint Decision 7), and the frontend must not implement game rules
  (ADR-003).
- **Goals.** A single, well-tested source of layout truth in `src/domain`; fixtures that
  cross the boundary only through a parser; fast-check properties for the layout
  invariants; `src/domain` coverage of at least 95%, enforced by `npm run test:coverage`.

## Success Criteria

- **S001-ANY-SIZE-LAYOUT**: `BoardGeometry` in `src/domain` computes the layout for any board
  size, in checker diameters (ticket AC 1).
- **S002-VIEWER-BOTTOM-MIRRORED-HOME**: the viewer's side is always at the bottom, and the
  home side is mirrored in the geometry, never by transforming the drawing (AC 2).
- **S003-24PX-AT-390PX**: every point is at least 24 px wide when the board is 390 px wide
  (AC 3, FR-401).
- **S004-DISPLAY-PIPS**: display pip counts are computed in `src/domain` from the position,
  with no rules logic (AC 4).
- **S005-PARSED-BRANDED-FIXTURES**: board fixtures are parsed with a schema at the boundary
  into read-only, branded domain types, and every fixture of the set parses (AC 5).
- **S006-LAYOUT-PROPERTIES**: fast-check properties pass: places never overlap, mirrored
  layouts are symmetric, checker stacks stay inside their place (AC 6).
- **S007-DOMAIN-COVERAGE**: `src/domain` coverage is at least 95% for lines, branches,
  functions and statements, and `npm run test:coverage` fails below it (AC 7).
- **S008-GREEN-VALIDATION**: `npm --prefix frontend run lint`, `format:check`, `typecheck`,
  `test`, `test:coverage`, `build` and `make lint-frontend typecheck-frontend
  test-frontend` all pass.

## Requirements Analysis

**Functional Requirements**

- **F001-PROPORTIONS-IN-DIAMETERS**: the layout is defined in checker diameters (D), in one
  frozen table (M007):

  | Part | Size (D) | Where (home side on the right) |
  |---|---|---|
  | Frame | 0.3 on all four sides | Around the board |
  | Cube rail | 1.2 wide | Left, opposite the home side |
  | Quadrant | 6 wide (six points, 1 D each) | Outer field left of the bar, home field right of it |
  | Bar | 1.2 wide | Between the quadrants |
  | Bear-off tray | 1.2 wide | Right, on the home side |
  | Point | 1 wide, 5 long | Hanging from the top frame or standing on the bottom frame |
  | Centre gap | 1.4 high | Between the top and bottom points |
  | **Board** | **16.2 × 12** | |

  The tray and the cube rail are 1.2 D instead of the 1.3 D of the build plan, so that
  S003 holds (Q001).
- **F002-SCALING**: a geometry is built for a size and returns pixels:
  `BoardGeometry.forWidth(width, orientation)`, `BoardGeometry.fitInto(box, orientation)`
  (largest board inside a box), or `new BoardGeometry(unit, orientation)` with an explicit
  number of pixels per checker diameter. `unit`, `width` and `height` are exposed (Q002).
- **F003-ORIENTATION**: an `Orientation` is `{ viewer, homeSide }`. The viewer's home board
  and outer board are always the bottom row; `homeSide` puts the home field, the bear-off
  tray and the viewer's dice on the left or the right, by mirroring every coordinate
  horizontally. `withOrientation()` and `mirrored()` return new geometries.
- **F004-PLACE-RECTS**: rectangles for each point (A008), the bar half where a side's hit
  checkers wait (A010), the tray half where a side's borne-off checkers go (A011), the cube
  rail (A012), the two playing fields (A013), and any `BoardPlace` (A014). `pointTriangle`
  gives the drawable triangle of a point (A009).
- **F005-SIDE-TO-PLACE**: `placeOf(side, pipNumber)` maps a side's GNU Backgammon pip
  number (0 = off, 1 to 24 = its points, 25 = bar) to a place; the geometry's point
  numbers are the viewer's (Q003).
- **F006-CHECKER-LAYOUT**: `checkerRect`, `checkerCenter` and `layoutCheckers` place every
  checker of a stack inside its place: up to 5 checkers 1 D apart on a point or the bar,
  up to 15 slabs in a tray, and evenly compressed stacks beyond that (Q004, L003).
- **F007-HIT-TEST**: `hitTest(at)` returns the place under a pixel position (a point, a bar
  half or a tray half), or `undefined` over the frame, the centre gap and the cube rail
  (Q006, L004).
- **F008-DICE-AND-CUBE-ANCHORS**: `diceAnchor(roller)` is the centre of the dice pair, over
  the roller's half of the board; `cubeAnchor(owner)` is the centre of the cube on the cube
  rail, in the middle when centred and at its owner's end otherwise (Q005).
- **F009-TOUCH-WIDTH**: at a board width of 390 px every point is at least 24 px wide, and
  wider boards keep points at least that wide.
- **F010-DISPLAY-PIP-COUNT**: `countPips(position, side)` is the sum, over the side's pip
  numbers 1 to 25, of pip number times checker count. It is display-only and contains no
  legality logic.
- **F011-POSITION-MODEL**: read-only, branded domain types: `PointNumber`, `BoardPosition`
  (two arrays of 26 counts, GNU Backgammon style), `DiceState`, `CubeState` (`CubeValue`,
  `CubeOwner`), `FixtureId`.
- **F012-FIXTURE-PARSER**: `parseBoardFixtures(raw: unknown)` validates the fixture file
  format v1 (M011) and returns either the fixtures or the first issue, with the failing
  field's path (Q009).
- **F013-STAND-IN-FIXTURES**: a hand-written fixture set, marked as a stand-in for the BG-8
  goldens: the opening position, a bear-off, checkers on the bar, a stacked point with more
  than 5 checkers, and a finished bear-off with all 15 checkers in the tray (Q007, Q008).
- **F014-COVERAGE-GATE**: `vite.config.ts` sets 95% thresholds for `src/domain/**`;
  `npm run test:coverage` enforces them and `npm run test` stays coverage-free (Q011).

**Non-Functional Requirements**

- **N001-PURE-DOMAIN**: `src/domain` imports nothing from other layers (eslint-plugin-
  boundaries, TY204), and uses neither React, the DOM nor I/O (ADR-002).
- **N002-IMMUTABILITY**: readonly fields and types everywhere (TY300); shared constants and
  positions are frozen; methods return new values and never mutate their inputs (TY302,
  TY303).
- **N003-TYPE-SAFETY**: strict TypeScript (TY100); no `any`, no non-null assertion, and no
  `as` on external data (TZ100, TZ102, TZ103); brands are created through type guards
  (TY107, TY404); unions are handled with exhaustive switches (TY106, TY400).
- **N004-NO-RULES**: no legality logic in TypeScript (ADR-003). Validation checks only the
  shape of the data the drawing depends on (Q010).
- **N005-FAST-TESTS**: the whole frontend unit suite, properties included, runs in a few
  seconds (Y411); properties use fast-check's default of 100 runs.
- **N006-DOCUMENTED**: TSDoc on every exported class, function, type and constant; the
  frontend README explains the board domain, the fixture stand-in and the coverage gate.

**Dependencies**

- **D001-FAST-CHECK**: `fast-check` 4.11.0, dev-only, pinned exactly, published more than 14
  days ago (installed with `--min-release-age=14`; it brings `pure-rand` 8.4.2).
- **D002-FRONTEND-SCAFFOLD**: BG-5's Vite, Vitest, ESLint (boundaries) and TypeScript set-up.
- **D003-BG-8-GOLDENS**: BG-8 exports the golden positions to `contracts/fixtures/`. Until
  then the stand-in set of F013 is used; the swap is described in Q008.
- **D004-BG-11-POSITION-IDS**: fixtures will carry GNU Backgammon Position IDs; the parser
  ignores fields it does not know, so they can be added without a change here.
- **D005-BG-25-CONTRACT-GENERATION**: decides whether fixtures join the generated contract
  (generated Zod schemas); the hand-written parser is the stand-in (Q009).
- **D006-BG-15-CONSUMER**: the SVG board and its overlay of 27 buttons consume this API;
  BG-13's React rules do not apply here, since this ticket has no React code.

**Edge Cases**

- **E001-STACK-BEYOND-FIVE**: 6 to 15 (or more) checkers on one point are compressed evenly so
  that the stack still ends at the point's tip.
- **E002-FULL-TRAY**: 15 borne-off checkers fill a tray half exactly; more are compressed.
- **E003-BAR-STACKS**: several checkers of each side on the bar stack outwards from the centre
  gap, in their own half, without touching the other side's half.
- **E004-SHARED-EDGES**: a pixel on the edge between two places belongs to the place whose
  left or top edge it is (half-open rectangles); the frame, the centre gap and the cube rail
  hit nothing.
- **E005-INVALID-SIZES**: zero, negative, `NaN` or infinite widths, boxes and units are
  rejected with a `RangeError`.
- **E006-NO-CHECKERS-LEFT**: a side with every checker borne off has a pip count of 0 and
  draws only tray slabs.
- **E007-UNKNOWN-FIXTURE-FIELDS**: fields the format does not define (for example BG-8's
  expected plays or BG-11's Position IDs) are ignored.
- **E008-PHONE-WIDTH**: a 390 px wide board keeps points at least 24 px wide.
- **E009-HEIGHT-LIMITED-BOX**: `fitInto` with a wide, short box is limited by the height.
- **E010-INVALID-ARGUMENTS**: point numbers outside 1 to 24, pip numbers outside 0 to 25 and
  stack indexes outside the stack throw a `RangeError` naming the value.

**Out of Scope**

- Drawing the board, the overlay of 27 buttons and ADR-007 (BG-15); theme tokens (BG-16);
  the dev playground and visual baselines (BG-17).
- Move input, the legal-move graph and any legality logic (BG-27, ADR-003).
- The GNU Backgammon Position ID codec (BG-11) and the real goldens in `contracts/fixtures/`
  (BG-8).
- Wiring `npm run test:coverage` into `make test-frontend` or CI, and the Sphinx frontend
  page (Q011, Q012).

## Technical Approach

- **Canonical layout, then mirror and scale (L001).** Every place is computed once in
  checker diameters for the home-on-the-right layout. A mirrored orientation maps
  `x → width − x − w`; the result is then multiplied by `unit`. Because the mirror is part
  of the geometry, the drawing never needs a CSS transform (S002), and both layers (SVG and
  HTML overlay) read the same numbers.
- **Viewer-relative points.** The geometry numbers points from the viewer's side (point 1
  is the viewer's ace point, bottom row, home side). `placeOf` converts a side's pip number
  into a place: the viewer's pip `p` is point `p`, the opponent's pip `p` is point `25 − p`.
- **Stack lanes (L003).** Points, bar halves and tray halves are lanes 5 D long with a fixed
  capacity (5 checkers, or 15 tray slabs). Up to the capacity, checkers sit one slot apart
  from the lane's origin; beyond it the spacing shrinks so that the last checker ends at
  the end of the lane.
- **No rules.** Pip counts sum pip numbers; validation checks only shapes (Q010).
- **Fixtures.** A JSON file in the format of M011 is imported by a loader in `src/test`, which
  parses it with `parseBoardFixtures` from `src/domain/board`. The loader is the only place
  that knows the file's location.
- **Libraries.** `fast-check` for properties. No runtime dependency is added: the parser
  is hand-written (Q009).

### Related ADRs

- `ADR-002-layering-and-package-boundaries.md`: `src/domain` uses neither React nor I/O, and
  the boundaries plugin enforces the import direction.
- `ADR-003-legal-move-graph.md`: no rules code in TypeScript; pip counts are display-only.
- `ADR-006-contract-codegen.md`: shared golden fixtures in `contracts/fixtures/`, parsed by
  Vitest; generated Zod schemas arrive with BG-25.
- ADR-007 (SVG board with an HTML overlay) is written in BG-15; this spec provides the
  geometry it relies on and needs no new ADR.

### Code Quality Considerations (Coding Standards IDs)

- **TypeScript:** TY100 (strict), TY101 (explicit return types on exports), TY105 (`as
  const` tables), TY106 and TY400 (`BoardPlace`, `DiceState` and the parse result are
  discriminated unions with exhaustive switches), TY107 (`PointNumber`, `BoardPosition`,
  `CubeValue`, `FixtureId`), TY109 (string unions, no enums), TY201 (named exports only),
  TY202 (one explicit barrel for the board package), TY203 (type-only imports), TY204
  (domain imports nothing), TY300 to TY303 (readonly data, frozen constants, pure methods
  returning new values), TY401 and TY403 (`RangeError` for programmer errors, a result
  union for expected parse failures), TY404 and TY405 (type guards; validation at the
  fixture boundary), TY602, TY603 and TY605 (AAA, descriptive names, `it.each`).
- **Anti-patterns avoided:** TZ100, TZ102, TZ103 (no `any`, `!` or unchecked `as`), TZ107
  (unions instead of optional-field bags), TZ201 and TZ203 (no wildcard re-exports).
- **General:** Y100 (one responsibility per module), Y102 (layout in the domain, drawing in
  BG-15), Y300 and Y313 (expressive names), Y314 and Z400 (no magic numbers: one
  proportions table), Y404 and Y407 (parametrised tests with realistic positions), Y411
  (fast tests), Y414 (property tests), Y415 (test first); avoids Z108 (places, not raw
  indexes, in the API), Z113 (no speculative options), Z300 (black-box tests), Z304 (edge
  cases), Z308 (fixtures live in `src/test`, not in production code).

## Detailed Component Design

- **C001-SIDE** (`src/domain/board/side.ts`): the two sides.
  - **A001-SIDE-API**: `type Side = "white" | "black"`; `SIDES` (frozen, white first);
    `isSide(value: unknown): value is Side`.
  - **Follows:** TY105, TY109, TY404. **Avoids:** TZ106.

- **C002-BOARD-POSITION** (`src/domain/board/board-position.ts`): point numbers, positions
  and pip counts.
  - **A002-POINT-NUMBER**: `isPointNumber(value: unknown): value is PointNumber`;
    `toPointNumber(n: number): PointNumber` (throws `RangeError` outside 1 to 24);
    `toOtherSidePoint(point)` (`25 − point`: the same point in the other side's
    numbering); `POINT_NUMBERS` (1 to 24, frozen).
  - **A003-BOARD-POSITION**: `findPositionIssue(input: BoardPositionInput)` returns the
    first `{ path, message }` that breaks V001 to V003, or `undefined`;
    `createBoardPosition(input)` copies, freezes and brands a position through a private
    assertion function (`asserts input is BoardPosition`), and throws
    `RangeError("<path>: <message>")` otherwise. Constants `OFF_PIP = 0`, `BAR_PIP = 25`,
    `PIP_NUMBER_COUNT = 26`.
  - **A004-COUNT-CHECKERS**: `countCheckers(position, side, pipNumber): number`; throws
    `RangeError` outside 0 to 25.
  - **A005-COUNT-PIPS**: `countPips(position, side): number` (F010).
  - Messages describe the faulty value with the internal helper `describeValue`
    (`describe-value.ts`, shared with C005): `got -1`, `got "2"`, `got nothing`.
  - **Follows:** TY107, TY300, TY302, TY404, Y301. **Avoids:** TZ103, Z108.

- **C003-DICE-AND-CUBE** (`src/domain/board/dice-and-cube.ts`): what the board shows besides
  checkers.
  - **A006-DICE-AND-CUBE-API**: `DieValue` (1 to 6) and `isDieValue`; `DiceState` (M004) and
    `NO_DICE`; `CubeValue`, `isCubeValue` and `toCubeValue` (a power of two, at least 1;
    the latter throws `RangeError` otherwise); `CubeOwner` (`Side | "center"`) and
    `isCubeOwner`; `CubeState` (M005) and `CENTERED_CUBE`.
  - **Follows:** TY105, TY106, TY107. **Avoids:** TZ107.

- **C004-BOARD-GEOMETRY** (`src/domain/board/board-geometry.ts`): the layout.
  - **A007-CONSTRUCTION**: `new BoardGeometry(unit, orientation)`,
    `BoardGeometry.forWidth(width, orientation)`, `BoardGeometry.fitInto(box, orientation)`;
    readonly `unit`, `width`, `height` (pixels) and `orientation`;
    `withOrientation(orientation)` and `mirrored()` return new geometries. Invalid sizes
    throw `RangeError` (E005).
  - **A008-POINT-RECT**: `pointRect(point: PointNumber): Rect`, the 1 D × 5 D column of a
    point.
  - **A009-POINT-TRIANGLE**: `pointTriangle(point): readonly [Vec2, Vec2, Vec2]`, the base
    corners from left to right on the frame, then the tip towards the centre gap.
  - **A010-BAR-RECT**: `barRect(side): Rect`, the half of the bar where `side`'s hit
    checkers wait: the viewer's is the bottom half.
  - **A011-TRAY-RECT**: `trayRect(side): Rect`, the half of the tray where `side`'s
    borne-off checkers go: the viewer's is the bottom half.
  - **A012-CUBE-RAIL-RECT**: `cubeRailRect(): Rect`.
  - **A013-FIELD-RECT**: `fieldRect(field: "home" | "outer"): Rect`, the playing surface on
    the home side or the outer side of the bar (points and centre gap).
  - **A014-PLACE-RECT**: `placeRect(place: BoardPlace): Rect`, dispatching on the union.
  - **A015-PLACE-OF**: `placeOf(side, pipNumber): BoardPlace` (F005).
  - **A016-CHECKER-RECT**: `checkerRect(place, stackIndex, stackSize): Rect`: a 1 D square
    on points and the bar, a 1 D × ⅓ D slab in a tray; `stackIndex` 0 is at the lane's
    origin. `checkerCenter(place, stackIndex, stackSize): Vec2` is its centre.
  - **A017-LAYOUT-CHECKERS**: `layoutCheckers(position): readonly PlacedChecker[]`, every
    checker of a position, white first, by pip number, then stack index.
  - **A018-HIT-TEST**: `hitTest(at: Vec2): BoardPlace | undefined` (F007).
  - **A019-ANCHORS**: `diceAnchor(roller: Side): Vec2`; `cubeAnchor(owner: CubeOwner): Vec2`.
  - **A020-GEOMETRY-HELPERS**: `BOARD_PROPORTIONS` (M007), `BOARD_PLACES` (the 28 places:
    points 1 to 24, then the bar and the tray of each side), `centerOf(rect): Vec2`.
  - **L001-CANONICAL-THEN-MIRROR**: compute in D for the home-right layout; if `homeSide`
    is `left`, map `x → 16.2 − x − w` (points: `x → 16.2 − x`); multiply by `unit`.
  - **L002-POINT-COLUMN**: column `k` from the left is `p − 13` for points 13 to 24 (top
    row) and `12 − p` for points 1 to 12 (bottom row); `x = 1.5 + k` for `k < 6`, else
    `x = 8.7 + (k − 6)`; top-row points start at `y = 0.3`, bottom-row points at `y = 6.7`.
  - **L003-STACK-LANES**: a lane has an origin, a direction, a length of 5 D, a capacity
    `c` (5, or 15 in a tray) and a slot of `5 / c`. Checker `i` of `n` is centred at
    `slot / 2 + i × s` from the origin, with `s = slot` when `n ≤ c` and
    `s = (5 − slot) / (n − 1)` otherwise. Point lanes start at the frame and run to the
    tip; bar lanes start at the centre gap (0.7 D from the middle) and run to the frame;
    tray lanes start at the frame and run towards the middle.
  - **L004-HIT-TEST**: test the 28 place rectangles in screen space with half-open
    containment (`x ≤ px < x + w`, same for y); they never overlap, so at most one matches.
  - **L005-FIT**: `unit = width / 16.2` for `forWidth`; `unit = min(width / 16.2,
    height / 12)` for `fitInto`.
  - **Error handling:** `RangeError` with the offending value for invalid sizes, point
    numbers, pip numbers and stack indexes (programmer errors, E005, E010).
  - **Follows:** Y100, Y102, Y314, TY101, TY106, TY300, TY302, TY303, TY400.
    **Avoids:** Z102, Z108, Z113, Z400, TZ109.

- **C005-FIXTURE-PARSER** (`src/domain/board/board-fixtures.ts`): the boundary.
  - **A021-PARSE-BOARD-FIXTURES**: `parseBoardFixtures(raw: unknown): FixtureParseResult`;
    `formatFixtureIssue(issue): string` (`"<path>: <message>"`); constants
    `BOARD_FIXTURE_FORMAT = "backgammon-board-fixtures"` and `BOARD_FIXTURE_VERSION = 1`;
    `isFixtureId`.
  - Recursive-descent readers per object (file, fixture, checkers, dice, cube). Each reader
    throws a private error carrying the path; the public function catches it and returns
    `{ ok: false, issue }`, so callers never see an exception for bad data (TY403, TY402).
  - **Follows:** TY403, TY404, TY405. **Avoids:** TZ100, TZ103.

- **C006-PUBLIC-API** (`src/domain/board/index.ts`): named re-exports of A001 to A021 and
  their types; no `export *` (TY202, TZ203).

- **C007-TEST-FIXTURE-LOADER** (`src/test/fixtures/`): `board-positions.json` (the stand-in
  set) and `board-fixtures.ts`, which exports `RAW_BOARD_FIXTURES`, the parsed
  `BOARD_FIXTURES` (throwing on an invalid file) and `boardFixture(id)`. Only test files may
  import `src/test` (eslint-plugin-boundaries), which keeps fixtures out of production code
  (Z308).

- **C008-TEST-ARBITRARIES** (`src/test/arbitraries/board.ts`): fast-check arbitraries for
  sides, orientations, board widths, geometries, point numbers, places, positions, dice and
  cubes, shared by the property tests and reusable by BG-15 and BG-27 (Y412).

- **C009-COVERAGE-GATE** (`frontend/vite.config.ts`): `coverage.thresholds["src/domain/**"]`
  at 95 for lines, branches, functions and statements (F014).

## Data Model

- **M001-SIDE**: `"white" | "black"`. Theme-neutral colour names are for the theme (BG-16);
  sides keep the conventional names (Q003).
- **M002-POINT-NUMBER**: `number & brand`, an integer from 1 to 24 (V009). In geometry calls
  it is the viewer's numbering; in a position it is the side's own numbering.
- **M003-BOARD-POSITION**: `Readonly<Record<Side, readonly number[]>> & brand`. Each array has
  26 entries indexed by the side's pip numbers: 0 = borne off, 1 to 24 = points, 25 = bar
  (GNU Backgammon style, matching the engine's 2 × 26 counts). Frozen.
  - **V001-TWENTY-SIX-COUNTS**: each side has exactly 26 entries.
  - **V002-NON-NEGATIVE-INTEGERS**: every entry is a non-negative safe integer.
  - **V003-NO-SHARED-POINT**: for every pip `p` from 1 to 24, white's `p` and black's
    `25 − p` are not both occupied (they are the same physical point).
- **M004-DICE-STATE**: `{ kind: "none" } | { kind: "rolled"; roller: Side; values:
  readonly [DieValue, DieValue] }`.
  - **V004-DIE-VALUES**: each value is an integer from 1 to 6.
- **M005-CUBE-STATE**: `{ value: CubeValue; owner: CubeOwner }`; absent in a fixture means
  `CENTERED_CUBE` (value 1, owner `"center"`).
  - **V005-CUBE-VALUE**: an integer power of two, at least 1.
  - **V006-CUBE-OWNER**: `"center"`, `"white"` or `"black"`.
- **M006-ORIENTATION**: `{ viewer: Side; homeSide: "left" | "right" }`, frozen inside the
  geometry.
- **M007-PROPORTIONS**: `BOARD_PROPORTIONS`, the frozen table of F001 (`frame`, `cubeRail`,
  `quadrant`, `bar`, `tray`, `pointLength`, `centerGap`, `width`, `height`, plus the lane
  capacities `stackCapacity` = 5 and `trayCapacity` = 15).
- **M008-GEOMETRY-VALUES**: `Vec2 { x, y }`, `Size { width, height }`, `Rect { x, y, width,
  height }`, all readonly numbers in pixels.
- **M009-BOARD-PLACE**: `{ kind: "point"; point: PointNumber } | { kind: "bar"; side: Side } |
  { kind: "off"; side: Side }`.
- **M010-PLACED-CHECKER**: `{ side, place, stackIndex, stackSize, rect }`.
- **M011-FIXTURE-FILE-V1**: the JSON format shared with BG-8 until its spec fixes the final
  one:

  ```json
  {
    "format": "backgammon-board-fixtures",
    "version": 1,
    "note": "Why this file exists (ignored by the parser)",
    "fixtures": [
      {
        "id": "opening",
        "description": "The starting position, before the opening roll.",
        "checkers": { "white": [26 counts], "black": [26 counts] },
        "dice": { "roller": "white", "values": [3, 1] },
        "cube": { "value": 2, "owner": "black" }
      }
    ]
  }
  ```

  - **V007-FILE-HEADER**: `format` and `version` match exactly; `fixtures` is a non-empty
    array.
  - **V008-FIXTURE-FIELDS**: `id` is kebab-case (`^[a-z0-9]+(-[a-z0-9]+)*$`) and unique;
    `description` is a non-empty string; `checkers` holds `white` and `black` (V001 to
    V003); `dice` and `cube` are optional (V004 to V006). Unknown fields are ignored (E007).
- **M012-BOARD-FIXTURE**: `{ id: FixtureId; description; position: BoardPosition; dice:
  DiceState; cube: CubeState }`, frozen.
- **M013-FIXTURE-PARSE-RESULT**: `{ ok: true; fixtures: readonly BoardFixture[] } | { ok:
  false; issue: { path: string; message: string } }`. Paths look like
  `fixtures[2].checkers.white[7]`.
- **V009-POINT-NUMBER-RANGE**: integers from 1 to 24.
- **V010-GEOMETRY-ARGUMENTS**: `unit`, widths and box sides are finite and positive; pip
  numbers are integers from 0 to 25; `stackSize` is a positive integer and `stackIndex` an
  integer below it.

## Testing Strategy

Tests are written first (Y415), next to the code, and query behaviour only through the
public API (Z300). Property tests use fast-check through `fc.assert` inside Vitest.

**Unit Test Scenarios**

- **U001-SIDES**: `SIDES` lists white then black; `isSide` accepts only the two names
  (C001).
- **U002-POINT-NUMBERS**: `toPointNumber` accepts 1 to 24 and throws a `RangeError` for 0, 25,
  1.5 and `NaN`; `POINT_NUMBERS` lists 1 to 24 (V009, E010).
- **U003-POSITION-VALIDATION**: parametrised: wrong length, negative, fractional or
  non-numeric counts and a shared point are rejected with the path named; a valid position
  is frozen and equal to its input (V001 to V003).
- **U004-CHECKERS-AT**: counts by pip number; out-of-range pip numbers throw (A004).
- **U005-PIP-COUNTS**: the opening is 167 for each side; a bar checker counts 25; borne-off
  checkers count 0; the fixture positions give their hand-computed counts (F010, E006).
- **U006-DICE-AND-CUBE-GUARDS**: `isDieValue`, `isCubeValue` and `isCubeOwner` accept only
  their values; `NO_DICE` and `CENTERED_CUBE` are frozen (C003).
- **U007-SCALING**: at several widths (`it.each`), `unit = width / 16.2`, `height = unit ×
  12`; `fitInto` is limited by width or by height (E009); invalid sizes throw (E005).
- **U008-24PX-AT-390PX**: every point of a 390 px board is at least 24 px wide (S003, E008).
- **U009-POINT-RECTS**: known rectangles for points 1, 6, 7, 12, 13, 18, 19 and 24 with the
  home side on the right and on the left; points 1 to 12 are on the bottom row (F004,
  L002).
- **U010-POINT-TRIANGLES**: base on the frame, tip 5 D towards the centre gap (A009).
- **U011-BAR-TRAY-RAIL-FIELDS**: the viewer's bar and tray halves are at the bottom, the
  opponent's at the top; the tray is on the home side and the cube rail on the other; the
  fields cover the points of their side of the bar (A010 to A013).
- **U012-PLACE-OF**: the viewer's pip `p` is point `p`, the opponent's is `25 − p`; 0 is off
  and 25 is the bar; invalid pip numbers throw (F005, E010).
- **U013-CHECKER-STACKS**: on a point, checkers sit 1 D apart from the frame; a sixth
  checker compresses the stack so the last one ends at the tip; bar stacks start at the
  centre gap; tray slabs start at the frame, 15 fill the lane (E001 to E003); invalid stack
  indexes throw (E010).
- **U014-LAYOUT-CHECKERS**: the opening lays out 30 checkers in the expected places for both
  viewers (A017).
- **U015-HIT-TEST**: place centres hit their place; the frame, the centre gap and the cube
  rail hit nothing; a shared edge belongs to the place on its right or below (E004).
- **U016-ANCHORS**: the viewer's dice are over the home field, the opponent's over the outer
  field, both on the board's horizontal centre line; the cube is in the middle of the rail
  when centred and at its owner's end otherwise, mirrored with the home side (F008).
- **U017-ORIENTATION**: `withOrientation` and `mirrored` return new geometries and leave the
  original unchanged; `mirrored` flips only the home side (F003, N002).
- **U018-PARSER-ACCEPTS**: a minimal valid file parses; absent dice and cube take their
  defaults; unknown fields are ignored; parsed values are frozen (F012, E007).
- **U019-PARSER-REJECTS**: parametrised over every rule V001 to V008: the result is
  `ok: false` with the failing path and a readable message (F012).
- **U020-PROPERTY-NO-OVERLAP**: for any width and orientation, the 28 places and the cube
  rail never overlap and lie inside the frame (S006).
- **U021-PROPERTY-MIRROR-SYMMETRY**: the mirrored geometry is the horizontal mirror image of
  the original for every place, triangle, checker and anchor; mirroring twice is the
  identity (S002, S006).
- **U022-PROPERTY-STACKS-INSIDE**: for any position, width and orientation, every laid-out
  checker lies inside its place, and the checkers of a stack move away from the lane's
  origin without sharing a centre (S006).
- **U023-PROPERTY-HIT-TEST**: every place's centre hits that place; any pixel either hits the
  one place that contains it or nothing (F007).
- **U024-PROPERTY-VIEWER-SWAP**: swapping the viewer and the colours of a position draws the
  same picture: the viewer's checkers are always at the bottom (S002).
- **U025-PROPERTY-SCALE**: a geometry at width `w` is the geometry at 100 px scaled by
  `w / 100` (S001).
- **U026-PROPERTY-TOUCH-WIDTH**: any board at least 390 px wide keeps points at least 24 px
  wide (F009).
- **U027-PROPERTY-PIP-METAMORPHIC**: moving one checker from pip `a` to pip `b < a` lowers
  that side's pip count by `a − b` and leaves the other side's unchanged (F010).
- **U028-PROPERTY-PARSER-ROUND-TRIP**: any valid position, dice and cube, written in format v1
  and parsed back, gives equal values (F012).

**Integration Test Scenarios**

- **I001-EVERY-FIXTURE-PARSES**: the stand-in file parses through the public API; it holds
  the opening, a bear-off, checkers on the bar, a point with more than 5 checkers and a
  finished bear-off, with the expected pip counts (S005, F013).
- **I002-FIXTURES-LAYOUT**: every fixture lays out in all four orientations, at 390 px and
  1,200 px, with each checker inside its place and dice and cube anchors on the board
  (S001, S002).
- **I003-COVERAGE-GATE**: `npm run test:coverage` passes with `src/domain` at or above 95%
  for all four metrics, and fails when the threshold is not met (S007).

**Test Data Requirements**

- **T001-STAND-IN-FIXTURES**: `frontend/src/test/fixtures/board-positions.json`, format v1,
  five fixtures with hand-checked counts (15 checkers per side) and pip counts.
- **T002-ARBITRARIES**: C008; positions draw, for each physical point, no owner or one owner
  with 1 to 15 checkers, plus 0 to 15 checkers on each bar and in each tray.
- **T003-INVALID-SAMPLES**: inline, minimal invalid documents in the parser tests, one per
  rule.

## Risk Assessment

- **R001-FORMAT-DRIFT-WITH-BG-8**: BG-8 may export a different shape. Impact: medium;
  probability: medium. Mitigation: a versioned header, one parser module, unknown fields
  ignored, and the loader as the only place that knows the path (Q007, Q008). Related:
  F012, F013.
- **R002-THIN-24PX-MARGIN**: 390 / 16.2 = 24.07 px leaves 0.3% of slack. Impact: high on
  phones; probability: low. Mitigation: U008 and U026 fail as soon as a proportion grows.
  Related: F001, F009.
- **R003-GATE-NOT-IN-CI**: CI and `make test-frontend` run `npm run test`, without coverage.
  Impact: the 95% gate is only enforced by hand until wired in; probability: high.
  Mitigation: Q011 names the follow-up. Related: F014.
- **R004-FLOATING-POINT**: decimal proportions are not exact in binary. Impact: low.
  Mitigation: tests compare with a tolerance; hit tests use half-open rectangles. Related:
  L004, U015.
- **R005-RULES-CREEP**: validation could drift into rules (for example checker totals).
  Impact: medium (ADR-003). Mitigation: Q010 lists what is checked and why. Related: N004.

## Open Questions

All questions were decided while writing this spec (non-interactive run). Q001, Q011 and
Q012 need the owner's confirmation.

### Q001-PROPORTIONS-VERSUS-24PX
**Question:** the build plan's proportions (16.4 D × 12 D, with 1.3 D tray and cube rail)
give 390 / 16.4 = 23.78 px points at 390 px, below the 24 px of FR-401. Which proportion
gives way?

**Decision:** the bear-off tray and the cube rail are 1.2 D wide, like the bar. The board is
16.2 D × 12 D, so a 390 px board has 24.07 px points. Every other proportion is kept.

**Rationale:** the smallest change that meets the requirement: the height (12 D), the frame,
the bar, the points and the centre gap are unchanged, and the three side columns share one
width. A tray of 1.2 D still holds 1 D wide checkers with 0.1 D to spare on each side.
Alternatives were a thinner frame (0.2 D, which also changes the height) or a compact
layout for phones (two layouts to keep in sync).

**Impact:** `BOARD_PROPORTIONS` holds the values; U008 and U026 fail if they grow back.
Needs the owner's confirmation.

### Q002-UNITS-AND-SCALE
**Question:** does the geometry return checker diameters or pixels?

**Decision:** the layout is defined in checker diameters, and a geometry is built for a size
(`forWidth`, `fitInto` or an explicit `unit`); its methods return pixels. With `unit = 1`
they return diameters.

**Rationale:** the ticket asks for "geometry at several sizes", and pixel results make the
24 px rule and the overlay's absolute positioning direct. The SVG can still use a viewBox of
`0 0 width height`.

**Impact:** BG-15 builds a geometry from the measured board width (or the box it must fit
into) and uses the same instance for the SVG and the overlay.

### Q003-SIDES-AND-POINT-NUMBERING
**Question:** how are sides named, and whose numbering do geometry calls use?

**Decision:** sides are `"white"` and `"black"`. Geometry calls use the viewer's point
numbers (1 = the viewer's ace point); positions keep each side's own pip numbers, and
`placeOf(side, pipNumber)` converts between them.

**Rationale:** the overlay and the drawing label points from the viewer's side; positions
follow the engine's per-side 2 × 26 counts, so "flipping perspective is a swap". The colour
of each side's checkers is a theme concern (BG-16).

**Impact:** if BG-7 names its sides differently, the fixture parser maps the names; the
domain types stay.

### Q004-STACKS-BEYOND-FIVE
**Question:** where do the sixth and later checkers of a point go, and how are borne-off
checkers drawn?

**Decision:** stacks are compressed evenly inside the 5 D lane once they exceed 5 checkers
(L003), so every checker keeps a distinct, visible position. In a tray, borne-off checkers
are slabs 1 D wide and ⅓ D thick; 15 fill the lane, and more are compressed the same way.

**Rationale:** the AC requires stacks to stay inside their point; distinct positions keep
stable checker ids and animations simple (BG-15, M2). A count badge on tall stacks is a
drawing choice left to BG-15.

**Impact:** checker positions depend on the stack size beyond the capacity; U013 and U022
pin the rule.

### Q005-BAR-TRAY-DICE-AND-CUBE-PLACEMENT
**Question:** where do the bar checkers, the trays, the dice and the cube go for each side?

**Decision:** everything that belongs to the viewer is in the bottom half: the bottom half
of the bar (stacks grow from the centre gap towards the frame) and of the tray (slabs grow
from the frame towards the middle). The viewer's dice are centred over the home field, the
opponent's over the outer field, on the horizontal centre line. The cube rail is opposite
the tray; the cube sits in the middle of the rail when centred, and in a rail-wide square at
its owner's end otherwise. The whole layout, dice and cube included, mirrors with the home
side.

**Rationale:** "the viewer at the bottom" applied consistently; a full mirror makes
"mirrored layouts are symmetric" hold for every element.

**Impact:** U011, U016 and U021 pin these positions; an offered cube (M2) can be added to the
cube owner union later.

### Q006-HIT-AREAS
**Question:** which areas does `hitTest` report?

**Decision:** the 24 point columns (1 D × 5 D), the two bar halves and the two tray halves,
as half-open rectangles. The frame, the centre gap and the cube rail report nothing.

**Rationale:** these are the places a checker can be, and they match the overlay buttons of
BG-15 one to one. Wider drop zones, if needed, belong to the input work of BG-27.

**Impact:** `hitTest` and `placeRect` always agree (U023).

### Q007-FIXTURE-FORMAT
**Question:** what format do the board fixtures use before BG-8 fixes the golden format?

**Decision:** format v1 (M011): a header (`format`, `version`, an ignored `note`) and a list
of fixtures, each with an `id`, a `description`, the two sides' 26 counts (GNU Backgammon
pip numbers: 0 = off, 25 = bar), and optional `dice` and `cube`. Fields the parser does not
know are ignored.

**Rationale:** it mirrors the engine's 2 × 26 counts, so BG-8 can export it as is; ignoring
unknown fields lets the goldens add their expected plays and Position IDs without breaking
the client.

**Impact:** if BG-8 chooses another shape, only `board-fixtures.ts` and the data file
change; the domain types and the geometry do not.

### Q008-FIXTURE-LOCATION-AND-SWAP
**Question:** where does the stand-in set live, given that `contracts/fixtures/` does not
exist yet and this ticket changes only `frontend/`?

**Decision:** `frontend/src/test/fixtures/board-positions.json`, loaded and parsed by
`frontend/src/test/fixtures/board-fixtures.ts`. The file's `note` and the loader's TSDoc
mark it as a stand-in. When BG-8 lands: point the loader's import at the exported golden
file (or replace the JSON with it), adapt the parser only if the format differs, and delete
the stand-in.

**Rationale:** `src/test` may be imported only by test files, so fixtures never reach
production code (Z308), and the loader is the single place that knows the path.

**Impact:** BG-15's component tests can import the same loader; BG-17's playground (not a
test file) will load `contracts/fixtures/` itself through `parseBoardFixtures`.

### Q009-SCHEMA-WITHOUT-ZOD
**Question:** which schema library validates the fixtures?

**Decision:** a hand-written parser in `src/domain/board/board-fixtures.ts` that returns a
result union, with no new runtime dependency.

**Rationale:** the ticket says the fixture schema is written by hand until BG-25; Zod is not
a dependency yet, and BG-25 decides whether fixtures join the generated Zod contract.

**Impact:** about 200 lines of parser with full branch coverage; replaceable by generated
schemas later without touching the domain types.

### Q010-VALIDATION-SCOPE
**Question:** which invariants may the client check without implementing rules?

**Decision:** only the shape the drawing depends on: 26 non-negative integer counts per side,
no physical point held by both sides, dice from 1 to 6, a cube value that is a power of two
and a known cube owner. No checker totals (variants differ), no legality, no "whose turn".

**Rationale:** ADR-003 keeps rules on the server; these checks only catch malformed data at
the boundary (TY405).

**Impact:** a fixture with, say, 14 white checkers still parses; the engine's goldens are
the authority on legal positions.

### Q011-COVERAGE-GATE-WIRING
**Question:** how is the 95% gate for `src/domain` enforced?

**Decision:** `vite.config.ts` sets the thresholds and `npm run test:coverage` fails below
them; `npm run test` stays fast and coverage-free.

**Rationale:** the Makefile and CI are outside this ticket's write scope, and changing CI
needs the owner's approval (`AGENTS.md`).

**Impact:** until `make test-frontend` (or CI) runs `npm run test:coverage`, the gate is
enforced locally only. Follow-up for the owner: run the coverage script in
`make test-frontend` or in the CI frontend job.

### Q012-DOCUMENTATION-SCOPE
**Question:** the Definition of Done asks for "the frontend docs page"; which page?

**Decision:** TSDoc on every export and a "Board domain" section in `frontend/README.md`.
The Sphinx site has no frontend page yet, and `docs/` and the `.knowledge` chapters are not
changed by this ticket.

**Rationale:** another ticket is editing the docs and knowledge files on a parallel branch;
the README sits with the code and is in scope.

**Impact:** follow-up for the owner: mirror the README section into a frontend page of the
docs site when it exists.
