# Spec: SVG board with an HTML input overlay

**File:** `.knowledge/artifacts/tickets/BG-15/spec.md`
**Task ID:** BG-15
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-15-svg-board-overlay`, uncommitted; Q001, Q002,
Q003, Q004, Q010 and Q015 need the owner's confirmation)

---

## Overview

- **Summary.** Draw the backgammon board and expose it to every kind of user:
  - a `Board` component in `src/shared/board/` that renders any position view (the
    checkers, the dice and the cube) from one `BoardGeometry`: the frame, the two fields,
    the bar, the cube rail, the bear-off trays, the 24 points, the checkers (with the
    theme's markers and a count on tall stacks), the dice and the doubling cube;
  - an SVG drawing that is hidden from assistive technology, under an HTML overlay of 27
    native buttons (24 points, the bar and the two trays) and two named images (the dice
    and the cube), positioned from the same geometry;
  - one tab stop for the whole board, with arrow keys that follow the board's layout;
  - colours from the theme tokens only (ADR-008), never a literal colour;
  - ADR-007, which records the SVG-plus-overlay decision;
  - the home page shows the themed board in the opening position, so `make dev` shows it.
- **Problem.** The board must be crisp at any size, follow the active theme, keep the
  viewer at the bottom, stay usable on a 390 px phone (points at least 24 px wide), and be
  operable and testable through roles and names. Canvas has no DOM semantics, and focus
  inside SVG behaves differently from browser to browser (blueprint Decision 7). The
  client must not implement rules (ADR-003): the board only shows a position, and BG-27
  adds move input on top of it. PRD: FR-401, FR-412.
- **Goals.** A stateless, compiler-friendly board in `src/shared` whose every number comes
  from `src/domain` (geometry, targets, keyboard navigation); tests that query the overlay
  by role and name and check the drawing against the geometry; an API that leaves room
  for highlights, selection and pointer input (BG-27) and animation (BG-28).

## Success Criteria

- **S001-RENDERS-ANY-FIXTURE**: `Board` renders every board fixture (the five stand-ins of
  BG-14 and the 61 engine goldens of BG-8) from `BoardGeometry`, in every orientation, and
  every checker keeps a stable id (ticket AC 1).
- **S002-NAMED-OVERLAY**: an HTML overlay of 27 buttons sits over the drawing; each button
  has the `button` role and a name that says what the place holds; keyboard focus follows
  the board's layout (AC 2).
- **S003-TOKEN-COLOURS**: every colour comes from a theme token, through the Tailwind
  colours mapped from the `--theme-*` variables; none is hard-coded, and a test fails if
  one is (AC 3).
- **S004-390PX**: a 390 px wide board has points at least 24 px wide (AC 4, FR-401).
- **S005-TESTS-AND-GATES**: component tests query by role and name; `src/domain` stays at
  95% or more, and `src/shared` gets its 90% gate (AC 5, Q010).
- **S006-ADR-007**: ADR-007 (SVG board with an HTML overlay) is written, accepted, listed
  in `architecture.md` and built into the docs site (AC 6).
- **S007-VISIBLE-IN-THE-APP**: `make dev` shows the themed board in the opening position,
  in the preset that follows the system's light or dark setting.
- **S008-GREEN-VALIDATION**: `npm --prefix frontend run lint`, `format:check`,
  `typecheck`, `test:coverage` and `build`, `make check`, `make docs` and `pre-commit` on
  every changed file all pass.

## Requirements Analysis

**Functional Requirements**

- **F001-BOARD-COMPONENT**: `Board` (A001) takes a read-only `BoardView` (the position,
  the dice and the cube), the viewer's side, an optional home side (right by default),
  optional highlights and an optional accessible name. It holds no game state, renders the
  same output for the same props, and must sit inside a `ThemeProvider`.
- **F002-BOARD-VIEW**: `BoardView` (M001) is the domain's read-only view of what the board
  shows. A `BoardFixture` is one, so a fixture can be passed as it is.
- **F003-ONE-GEOMETRY**: one `BoardGeometry` in board units (one unit per checker
  diameter) drives both layers: the SVG's `viewBox` is the board's size, and each overlay
  element is placed in percentages of it (L005). The board fills its container's width
  and keeps its proportions (16.2 × 12), so a 390 px wide board has points 24.07 px wide
  (Q002).
- **F004-DRAWING**: the SVG draws, in this order (L006, M005): the frame; the outer and
  home fields (the bed); the bar; the cube rail; the two tray compartments; the 24 point
  triangles, odd and even by the viewer's numbering; the checkers, as discs on points and
  on the bar and as slabs in the trays, with the side's marker shape on discs; a count
  badge on the top checker of every stack taller than its place holds (L004); the
  highlights; the roller's two dice; the doubling cube with its face value (Q008).
- **F005-STABLE-CHECKER-IDS**: every placed checker has an id made of its side, its pip
  number in its side's numbering and its rank from the base of its stack, such as
  `white-6-0` (L003). The same position always gives the same ids, whatever the
  orientation or the size; a checker that stays on its place keeps its id when other
  checkers move; the drawing keys checkers by these ids (TY707, Q003).
- **F006-OVERLAY-TARGETS**: the overlay has one native `button` per target (M002): the 24
  points in the viewer's numbering, the bar (both halves) and each side's tray, 27 in all,
  each exactly over its target's rectangle (L001, Q001).
- **F007-ACCESSIBLE-NAMES**: each button's name says what the target holds, in the words
  of M006 (`Point 13: 5 White checkers`, `Bar: 2 White checkers and 1 Black checker`,
  `Black's tray: empty`); a highlighted target's name ends with `, highlighted` (Q009,
  Q013).
- **F008-DICE-AND-CUBE**: the dice, when rolled, and the cube are named images in the
  overlay, over their drawings: `White's dice: 6 and 4`, `Doubling cube: 2, owned by
  Black` (Q006).
- **F009-ROVING-FOCUS**: the 27 buttons form one tab stop. Arrow keys move the focus to the
  neighbouring target in the board's layout, Home and End to the ends of the row, and the
  focused button becomes the tab stop, whether it was reached by key, by pointer or by
  script (L002, Q004).
- **F010-NAVIGATION-IN-THE-DOMAIN**: the layout navigation is a pure function of the
  geometry in `src/domain` (A005), so BG-27's keyboard play reuses it.
- **F011-THEME-TOKENS**: colours come only from the token classes of C012 (`fill-points-odd`,
  `stroke-checkers-white-edge`, `focus-visible:outline-ui-focus`); marker shapes come from
  `useTheme()`, since they are not colours.
- **F012-APP-PREVIEW**: the home page shows the heading, one line on what the page is, the
  board in the opening position (White at the bottom, home on the right, cube in the
  middle, no dice) and both pip counts, in the preset that follows the system (Q011).
- **F013-GOLDEN-FIXTURES-IN-TESTS**: a test loader reads `contracts/fixtures/golden-positions.json`
  through `parseBoardFixtures`, next to the stand-in loader (Q012).
- **F014-SHARED-COVERAGE-GATE**: `vite.config.ts` adds a 90% gate for `src/shared/**`
  (Q010).
- **F015-DOCUMENTATION**: ADR-007; `architecture.md` lists it as accepted; a Board section
  in `frontend/README.md` (the frontend docs page) and its coverage gates; the coverage
  line of the daily-workflow page and of `make help`; TSDoc on every export.

**Non-Functional Requirements**

- **N001-PURE-DOMAIN**: the new domain modules use neither React, the DOM nor I/O
  (ADR-002, TY705); `src/shared/board` imports only `src/domain` and `src/shared/theme`.
- **N002-NO-RULES**: the board shows what it is given. Counting checkers per place is
  display data; which checkers may move, and where, comes from the server's graph in BG-27
  as highlights and handlers (ADR-003, TY703, TZ420).
- **N003-ACCESSIBLE**: the drawing is `aria-hidden` and holds nothing focusable; every
  button has a role and a name; the focus indicator is visible on every part of the board:
  a `ui.focus` outline over a `ui.surface` band, two colours ADR-008 keeps 3:1 apart
  (Q015); state is never shown by colour alone (highlights add an outline and a word; the
  sides differ by marker where the preset says so) (TY720 to TY723).
- **N004-COMPILER-FRIENDLY**: pure renders, no refs read during render, no effects, no
  manual memoisation, no `react-hooks` findings (TY702, TY730, TY731).
- **N005-TYPE-SAFETY**: strict TypeScript, readonly props named after their component,
  optional props declared optional, discriminated unions handled exhaustively, no `any`,
  no non-null assertion and no `as` on data (TY100, TY106, TY400, TY706, TZ100, TZ102,
  TZ103).
- **N006-FAST-TESTS**: the whole frontend suite stays within seconds; properties use
  fast-check's default 100 runs, fewer for rendering properties (Y411).
- **N007-DOCUMENTED**: TSDoc on every export; the README explains the component, the
  overlay, the keyboard and the colours.

**Dependencies**

- **D001-BG-14-GEOMETRY**: `BoardGeometry`, `BoardPlace`, `layoutCheckers`, the anchors and
  `BOARD_PROPORTIONS`; this ticket adds an `id` to `PlacedChecker` (C002).
- **D002-BG-16-THEMES**: the tokens, the Tailwind colours, `ThemeProvider` and `useTheme`;
  BG-16 is PR #24, not merged yet, so this branch starts from `ft/BG-16-theme-presets`.
- **D003-BG-13-REACT-RULES**: the TY7xx and TZ4xx IDs cited here.
- **D004-BG-8-GOLDENS**: `contracts/fixtures/golden-positions.json`, in the same board
  fixture format (version 1).
- **D005-NO-NEW-PACKAGES**: React 19, Tailwind 4, Testing Library and fast-check are
  enough; React Aria Components is not added (Q005).
- **D006-BG-17-PLAYGROUND**: renders this board for every fixture in every preset, with
  visual baselines and axe, at phone and desktop sizes.
- **D007-BG-27-MOVE-INPUT**: adds selection, press and drag handlers, legal destinations as
  highlights and keyboard shortcuts on top of the overlay and the navigation.
- **D008-BG-28-ANIMATION**: makes checker ids follow a moving checker from its event
  stream and animates the checkers it keys by them.

**Edge Cases**

- **E001-EMPTY-BOARD**: a position with no checkers renders; every name says `empty`.
- **E002-TALL-STACKS**: 6 to 15 checkers on a point or a bar half are compressed by the
  geometry and get a count badge; the name gives the count.
- **E003-FULL-TRAY**: 15 slabs fill a tray without a badge; more than 15 get one.
- **E004-BOTH-SIDES-ON-THE-BAR**: the bar's name lists both sides, White first.
- **E005-NO-DICE**: no dice are drawn and no dice image exists.
- **E006-DOUBLES**: a double shows two dice of the same value.
- **E007-CUBE-VALUES**: value 1 shows 64 on the face, like a real cube; 2 to 64 show the
  value; 128 to 4096 show the value in a smaller font; the name always gives the true
  value.
- **E008-BLACK-AT-THE-BOTTOM**: with Black as the viewer, names use Black's numbering
  (Black's 6-point is `Point 6`).
- **E009-HOME-ON-THE-LEFT**: the layout is mirrored, and Left and Right follow the mirrored
  layout.
- **E010-NEW-PROPS-KEEP-FOCUS**: a new position, preset or orientation keeps the same
  buttons and the same tab stop; focus is not lost.
- **E011-SEVERAL-BOARDS**: boards side by side (the playground) keep separate tab stops and
  distinct element ids, and can be told apart by their names.
- **E012-ROW-ENDS**: an arrow key at the end of a row keeps the focus where it is.
- **E013-NO-THEME-PROVIDER**: without a `ThemeProvider`, rendering throws the error of
  `useTheme()`.
- **E014-UNUSUAL-TOTALS**: any valid `BoardPosition`, whatever its checker totals, renders.

**Out of Scope**

- Move input: selecting a checker, pressing a destination, dragging, forced moves, undo and
  confirm, keyboard shortcuts and announcements (BG-27).
- Animation, reduced motion for moves and sound (BG-28); ids that follow a moving checker
  (Q003).
- The dev playground, visual baselines and axe scans (BG-17).
- A preset picker or orientation controls in the app (M3 settings; BG-16 left the picker
  out of the app, and BG-17's playground takes presets from its URL).
- Point numbers on the frame (BG-16 Q002: the frame is too narrow for text on a phone);
  the names carry the numbers.
- Pip counts on the board itself: BG-27's player cards show them; the M1 home page prints
  them under the board.
- An offered cube (in the middle of the opponent's side) and a cubeless board (M2, with
  the match state).

## Technical Approach

- **Domain first.** Everything the board computes is pure TypeScript in
  `src/domain/board`: checker ids (C002), the 27 targets and their rectangles and counts
  (C003), and the keyboard navigation over them (C004). Each module is written test first
  (Y415), with fast-check properties for the layout laws (Y414).
- **One geometry, two layers.** `Board` builds `new BoardGeometry(1, { viewer, homeSide })`.
  The SVG uses it directly (`viewBox="0 0 16.2 12"`); the overlay turns its rectangles
  into percentages. The container keeps the aspect ratio with CSS, so the board scales
  without measuring anything: no `ResizeObserver`, no effect and no state for its size
  (Q002).
- **Drawing.** Small components draw each part (`Checker`, `Dice`, `DoublingCube`, C007 to
  C009) from geometry values; the sizes that are drawing choices (radii, die size, badge
  size) live in one table (M005) in `board-drawing.ts`. The board is drawn in its
  orientation by the geometry, never by an SVG or CSS transform (BG-14 F003).
- **Overlay.** Native buttons, absolutely positioned; names from pure functions
  (C011); one `useState` for the roving tab stop; `onKeyDown` moves the focus with the
  domain's `moveFocus` and `focus()` on the next button, found by its `useId`-based id
  inside the handler (TY723, TY702).
- **Colours.** Literal Tailwind token classes, gathered in `board-colors.ts` so that
  Tailwind's scanner sees them and a test can check each against `COLOR_TOKENS` (Q007).
  The count badge uses `ui.surface` and `ui.text`, whose contrast every preset guarantees.
- **The app.** The shell keeps deriving the preset from the system colour scheme and
  shows the board in the opening position, with the pip counts on a surface card.
- **Libraries.** None added (Q005).

### Related ADRs

- `ADR-007-svg-board-html-overlay.md` (new): the decision this spec implements.
- `ADR-002-layering-and-package-boundaries.md`: the board UI lives in `src/shared`; its
  computations in `src/domain`.
- `ADR-003-legal-move-graph.md`: the board holds no rules; BG-27 feeds it from the graph.
- `ADR-008-theme-system.md`: the tokens, the scoped variables, `useTheme()` for the marker
  shapes, and the contrast checks the drawing relies on.

### Code Quality Considerations (Coding Standards IDs)

- **Domain** (`src/domain/board`): TY100, TY101, TY105, TY106, TY107, TY108, TY300, TY301,
  TY302, TY303, TY400, TY404; Y100, Y102, Y300, Y414; avoid TZ102, TZ103, TZ106, TZ107,
  Z108, Z113.
- **React** (`src/shared/board`, `src/app`): TY700 (named function components, `.tsx`
  files export components only), TY701, TY702 (pure render), TY703 (geometry, targets,
  counts and navigation stay in the domain), TY705 (board UI in `shared`), TY706
  (`BoardProps` readonly, optional props optional), TY707 (checkers keyed by id, targets
  by key, die pips by index on a static face), TY710 (the tab stop is the overlay's own
  state), TY713 (everything else derived during render), TY720 to TY723 (native buttons,
  named, one tab stop, visible focus), TY730, TY731; avoid TZ400, TZ401, TZ402, TZ403,
  TZ404, TZ410, TZ411, TZ420, TZ422.
- **Tests**: Y415 (test first), Y414 and Y404, TY602, TY603, TY605, TY740 (role and name
  queries, `userEvent`; the drawing, which has no role, is found by its test id, as
  TY740's exception allows), TY741 (real `ThemeProvider`, no mocks); avoid Z300, Z303,
  TZ423, TZ424.

## Detailed Component Design

- **C001-BOARD-VIEW** (`src/domain/board/board-view.ts`): the type the board renders.
  - **A002-BOARD-VIEW**: `BoardView` (M001).
- **C002-CHECKER-IDS** (`src/domain/board/checker-id.ts`, `board-geometry.ts`).
  - **A003-CHECKER-ID**: `CheckerId`, a branded string (TY107);
    `checkerIdOf(side, pipNumber, stackIndex): CheckerId` builds `<side>-<pip>-<rank>` and
    throws a `RangeError` for a pip number outside 0 to 25 or a negative or fractional
    rank. `PlacedChecker` gains `readonly id: CheckerId`, filled by `layoutCheckers`.
  - **Follows:** TY107, TY302. **Avoids:** TZ103, Z108.
- **C003-BOARD-TARGETS** (`src/domain/board/board-targets.ts`): what the overlay covers.
  - **A004-BOARD-TARGETS**: `BoardTarget` (M002); `BOARD_TARGETS`, the 27 targets in DOM
    order (points 1 to 24, the bar, White's tray, Black's tray); `targetKey(target)`;
    `targetOfPlace(place)` (a bar half maps to the bar); `targetRect(geometry, target)`
    (L001); `targetCounts(position, viewer, target)`, each side's checkers on the target,
    for display.
  - **Follows:** TY105, TY106, TY108, TY301, TY400. **Avoids:** TZ107, Z108.
- **C004-BOARD-NAVIGATION** (`src/domain/board/board-navigation.ts`): keyboard movement
  over the targets.
  - **A005-NAVIGATION**: `BoardRow` (`top` or `bottom`); `FocusCursor` (M003);
    `FocusMove` (`left`, `right`, `up`, `down`, `rowStart`, `rowEnd`);
    `focusCursorAt(geometry, target, preferredRow?)`; `moveFocus(geometry, cursor, move)`
    (L002).
  - **Follows:** TY106, TY302, TY400, Y414. **Avoids:** TZ106.
- **C005-BOARD** (`src/shared/board/Board.tsx`): the public component.
  - **A001-BOARD**: `Board(props: BoardProps)` with

    | Prop | Type | Default | Meaning |
    |---|---|---|---|
    | `view` | `BoardView` | required | The checkers, the dice and the cube |
    | `viewer` | `Side` | required | Whose side is drawn at the bottom |
    | `homeSide` | `HomeSide` | `"right"` | Where the viewer's home board and tray are |
    | `highlights` | `readonly BoardTarget[]` | none | Targets to outline and name as highlighted (BG-27: legal destinations) |
    | `label` | `string` | `"Backgammon board"` | The board's accessible name |

    It renders `<div role="group" aria-label aria-describedby>` with the board's aspect
    ratio, the drawing (C006), the overlay (C010) and a hidden keyboard hint
    (`Arrow keys move between the points, the bar and the trays.`).
  - **Follows:** TY700, TY702, TY705, TY706, TY720. **Avoids:** TZ400, TZ421.
- **C006-BOARD-DRAWING** (`BoardDrawing.tsx`): the SVG, `aria-hidden="true"`,
  `data-testid="board-drawing"`, `viewBox` from the geometry, filling the container. It
  draws the parts of F004 in the order of L006 and the count badges of L004. It reads the
  marker shapes with `useTheme()`.
  - **Follows:** TY702, TY707, TY720. **Avoids:** TZ402, TZ403, TZ422.
- **C007-CHECKER** (`Checker.tsx`): one checker: a disc with its rim and marker, or a slab
  in a tray; each checker is a `<g data-checker={id}>`.
- **C008-DICE** (`Dice.tsx`): the roller's two dice, side by side and centred on the
  geometry's dice anchor; each die a rounded square with pips (M005).
- **C009-DOUBLING-CUBE** (`DoublingCube.tsx`): a rounded square centred on the cube anchor,
  with its face text (Q008).
- **C010-BOARD-OVERLAY** (`BoardOverlay.tsx`): the dice and cube images and the 27 buttons.
  - Each button: `type="button"`, `aria-label` from C011, `tabIndex` 0 for the tab stop and
    −1 otherwise, an `id` built from `useId()` and the target key, a style of four
    percentages (L005), and a two-tone `focus-visible` indicator (Q015). No `onClick` yet.
  - State: `useState<FocusCursor>` for the tab stop, initially at point 1. `onFocus` makes
    the focused target the tab stop and keeps the bar's row when the bar already is the
    tab stop; `onKeyDown` maps the key (A007), calls `moveFocus` from the focused target
    in the tab stop's row, prevents the default scroll, stores the new cursor and focuses
    its button.
  - **Follows:** TY701, TY702, TY710, TY714 (no effect needed), TY721 (plain buttons,
    Q005), TY722, TY723. **Avoids:** TZ411, TZ422.
- **C011-BOARD-LABELS** (`board-labels.ts`): the words.
  - **A006-LABELS**: `describeTarget(target, counts)`, `markHighlighted(name)`,
    `describeDice(dice)` for rolled dice (`RolledDice`), `describeCube(cube)`,
    `sideName(side)` and `DEFAULT_BOARD_LABEL` (M006).
- **C012-DRAWING-HELPERS** (`board-drawing.ts`, `board-keyboard.ts`, `board-colors.ts`):
  drawing choices, keys and colours.
  - **A007-DRAWING-HELPERS**: `DRAWING` (M005); `diceRects(anchor, unit)` and
    `diceBounds(anchor, unit)`; `diePipOffsets(value)`; `cubeRect(anchor, unit)`;
    `cubeFaceText(value)` and `cubeFontSize(text, unit)`; `stackCapacity(place)` and
    `stackCounts(checkers)` (L004); `trayCompartment(geometry, side)`, `slabRect` and
    `insetRect`; `percentBox(geometry, rect)` (L005); in `board-keyboard.ts`,
    `focusMoveOfKey(key)` and `BOARD_KEYBOARD_HINT`.
  - `board-colors.ts`: every colour class the board uses, by part and side, as literals.
- **C013-APP-PREVIEW** (`src/app/App.tsx`): the opening position as a `BoardView`
  (display data for the M1 page, not a rule; positions come from the server from M2), the
  board and the pip counts.
- **C014-TEST-SUPPORT** (`src/test/fixtures/golden-fixtures.ts`, `src/test/render-board.ts`):
  `GOLDEN_FIXTURES` (parsed goldens) and `renderBoard(props, theme?)`, which renders the
  board inside a real `ThemeProvider` (TY741).

**L001-TARGET-RECTS**: a point's target is its column, `pointRect(point)` (1 D by 5 D,
from the frame to the tip); the bar's target is the bounding rectangle of both bar halves,
the whole bar from frame to frame; a tray's target is that side's tray half,
`trayRect(side)`. The 27 rectangles never overlap, and each of BG-14's 28 places lies
inside its target.

**L002-SPATIAL-NAVIGATION**: the targets form two rows. The top row holds every target whose
rectangle starts above the board's middle line, the bottom row every target whose
rectangle ends below it, each ordered by the x of its centre; the bar is in both rows.
With the home side on the right and White at the bottom, the bottom row reads 12 … 7, the
bar, 6 … 1, White's tray, and the top row 13 … 18, the bar, 19 … 24, Black's tray.

| Move | Keys | Result |
|---|---|---|
| `left`, `right` | ArrowLeft, ArrowRight | The previous or next target of the cursor's row; at an end, no change |
| `up`, `down` | ArrowUp, ArrowDown | The target of the other row nearest in x (13 over 12, a tray over the other); the bar stays the bar and changes row; no change when already in that row |
| `rowStart`, `rowEnd` | Home, End | The first or last target of the cursor's row |

A cursor is a target and a row, because the bar belongs to both rows: entering the bar
from the top row and pressing Right leads to 19, from the bottom row to 6. A cursor whose
row does not hold its target (after the viewer changes) is first moved to a row that does.

**L003-CHECKER-IDS**: `layoutCheckers` lists checkers by side, pip number and rank; each
gets `checkerIdOf(side, pipNumber, stackIndex)`. Ranks count from the base, and a stack
loses or gains checkers at its top, so moving a checker changes no other checker's id.
Following the moved checker itself needs the move, which only the event stream has
(BG-28).

**L004-STACK-COUNTS**: a point or a bar half holds `BOARD_PROPORTIONS.stackCapacity` (5)
checkers before the geometry compresses its stack, and a tray `trayCapacity` (15) slabs.
For every stack larger than that, a badge on its top checker (the highest rank) shows the
stack's size.

**L005-OVERLAY-PLACEMENT**: for a rectangle `r` of a geometry `g`: `left = r.x / g.width`,
`top = r.y / g.height`, `width = r.width / g.width`, `height = r.height / g.height`, each
as a CSS percentage of the board's box. The SVG's `viewBox` is `0 0 g.width g.height`, so
both layers scale together.

**L006-DRAWING-ORDER**: frame (rounded) → outer and home fields (`board.bed`) → bar
(`board.bar`) → cube rail and the two tray compartments (`board.tray`, a thin frame-coloured
gap between the compartments) → points (`points.odd`, `points.even`) → checkers (by id)
→ count badges → highlights → dice → cube. Highlights come after the checkers so that a
checker never hides them.

## Data Model

- **M001-BOARD-VIEW**: `{ position: BoardPosition; dice: DiceState; cube: CubeState }`,
  read-only. The domain types are BG-14's; a `BoardFixture` has these fields and more.
- **M002-BOARD-TARGET**: a discriminated union on `kind` (TY106):
  `{ kind: "point"; point: PointNumber }` (the viewer's numbering), `{ kind: "bar" }`,
  `{ kind: "off"; side: Side }`. **V001-TARGET-KEYS**: `targetKey` gives `point-<n>`,
  `bar`, `off-white`, `off-black`; the 27 keys are unique and `BoardTargetKey` is their
  template-literal type (TY108).
- **M003-FOCUS-CURSOR**: `{ target: BoardTarget; row: BoardRow }`. **V002-CURSOR-ROW**:
  `moveFocus` always returns a cursor whose row holds its target.
- **M004-CHECKER-ID**: `<side>-<pip>-<rank>`: `white` or `black`, a pip number from 0
  (borne off) to 25 (bar) in that side's numbering, and a rank from 0. **V003-ID-PARTS**:
  `checkerIdOf` rejects a pip number or a rank outside those ranges.
- **M005-DRAWING-SIZES**: drawing choices, in checker diameters (D), in `DRAWING`:

  | Part | Size |
  |---|---|
  | Frame | corner radius 0.2 |
  | Tray compartments | a 0.1 gap between them |
  | Checker disc | radius 0.46, rim 0.05 |
  | Slab (tray) | 0.88 by the slot minus 0.06, corner 0.06, rim 0.04 |
  | Markers | dot radius 0.13; ring radius 0.22, line 0.06; cross arms 0.2, line 0.08; diamond half-diagonal 0.2 |
  | Count badge | radius 0.3, rim 0.04, text 0.34 bold |
  | Die | 0.9 square, corner 0.14, edge 0.04, 0.2 apart; pips radius 0.085, 0.24 from the centre |
  | Cube | 0.9 square, corner 0.12, edge 0.05; text 0.5 (1 or 2 digits), 0.38 (3), 0.3 (4) |
  | Highlight | outline 0.1 wide, inside the target |

- **M006-ACCESSIBLE-NAMES**: sides are named `White` and `Black`.

  | Target or part | Contents | Name |
  |---|---|---|
  | Point | `n` checkers of one side | `Point 13: 5 White checkers`, `Point 6: 1 Black checker` |
  | Point | none | `Point 7: empty` |
  | Bar | checkers of one or both sides | `Bar: 2 White checkers and 1 Black checker`, `Bar: 1 Black checker` |
  | Bar | none | `Bar: empty` |
  | Tray | `n` borne off | `White's tray: 6 checkers borne off`, `Black's tray: 1 checker borne off` |
  | Tray | none | `White's tray: empty` |
  | Any target, highlighted | | the name, then `, highlighted` |
  | Dice | rolled | `White's dice: 6 and 4` |
  | Cube | in the middle | `Doubling cube: 1, in the middle` |
  | Cube | owned | `Doubling cube: 2, owned by Black` |
  | Board | default | `Backgammon board`, described by the keyboard hint |

## Testing Strategy

**Unit Test Scenarios**

- **U001-CHECKER-IDS**: `checkerIdOf` builds `<side>-<pip>-<rank>` and rejects bad parts;
  `layoutCheckers` gives every checker its id; ids are unique in a position and the same
  for every orientation and size (F005, V003).
- **U002-CHECKER-IDS-STABLE**: fast-check: moving one checker between two places changes
  no other checker's id (F005, L003).
- **U003-TARGET-LIST**: 27 targets in DOM order with unique keys; `targetOfPlace` maps each
  of the 28 places (F006, V001).
- **U004-TARGET-RECTS**: points match `pointRect`; the bar spans both halves, frame to
  frame; trays match `trayRect`; at 390 px every point target is at least 24 px wide, in
  every orientation (L001, S004).
- **U005-TARGET-PROPERTIES**: fast-check, any geometry: targets stay inside the board and
  never overlap; every place lies inside its target; `hitTest` at a place's centre leads
  back to its target (L001).
- **U006-TARGET-COUNTS**: counts on points for both viewers, on the bar and in the trays;
  fast-check: summed over the targets, each side's counts equal its checkers (F007).
- **U007-NAVIGATION-EXAMPLES**: the moves of L002 with the home side on the right and on the
  left: from point 1, Left, Right and Up; through the bar from either row; Home and End;
  row ends (F009, E009, E012).
- **U008-NAVIGATION-PROPERTIES**: fast-check, any geometry and cursor: Right undoes Left
  and Up undoes Down when they moved; every target is reachable from every cursor;
  mirroring the geometry swaps Left and Right; results satisfy V002 (F010).
- **U009-LABELS**: every row of M006, singular and plural, empty, highlighted (F007, F008).
- **U010-DRAWING-HELPERS**: die faces 1 to 6; dice rectangles side by side around the
  anchor; cube face text and font size (E007); stack capacities and badges (L004, E002,
  E003); percentages (L005); key mapping (A007).
- **U011-COLOUR-CLASSES**: every class in `board-colors.ts` is a token colour of
  `COLOR_TOKENS` (S003).
- **U012-NO-COLOUR-LITERALS**: the board's source files hold no hex, `rgb()`, `hsl()` or
  named colour literals (S003).
- **U013-OVERLAY-BUTTONS**: the opening position with White at the bottom: 27 buttons by
  role, in DOM order, with names such as `Point 6: 5 White checkers` and `Bar: empty`
  (S002, F006, F007).
- **U014-NAMES-FOLLOW-THE-VIEW**: the stand-in fixtures: both sides on the bar, a stack of
  11, 15 borne off, the dice and the cube owners (E002 to E007).
- **U015-BLACK-AT-THE-BOTTOM**: names use Black's numbering (E008).
- **U016-ROVING-FOCUS**: Tab enters at Point 1 and the next Tab leaves the board; the arrow
  keys, Home and End move the focus as L002 says, home side right and left; the bar keeps
  its row; a clicked button becomes the tab stop; new props keep the focus (F009, E009,
  E010, E012).
- **U017-DRAWING-HIDDEN**: the drawing is `aria-hidden` with nothing focusable inside; the
  group is named and described by the hint (N003).
- **U018-DRAWING-FROM-THE-GEOMETRY**: one drawn checker per checker, keyed by id, at the
  geometry's centre; slabs in the trays; triangles at `pointTriangle`; badges on tall
  stacks; outlines on highlighted targets (F003, F004, F005).
- **U019-OVERLAY-OVER-THE-DRAWING**: each button's box is its target's rectangle in
  percentages (L005).
- **U020-HIGHLIGHTS**: highlighted targets' names end with `, highlighted`, and only theirs
  (Q009).
- **U021-TOKEN-CLASSES-IN-THE-DOM**: a rendered board uses only token colour classes and
  sets no colour attribute or style (S003).
- **U022-MARKERS**: Colour-blind Safe draws a dot on White's discs and a cross on Black's;
  Classic Tournament draws none (F011).
- **U023-APP-PREVIEW**: the page heading, the board in the opening position, the pip
  counts, and the existing theme tests (F012, S007).
- **U024-SEVERAL-BOARDS**: two boards on a page have distinct names and separate tab stops
  (E011).
- **U025-NO-THEME-PROVIDER**: rendering without a provider throws (E013).

**Integration Test Scenarios**

- **I001-EVERY-FIXTURE-RENDERS**: every stand-in fixture in the four orientations and every
  golden in two (White at the bottom, home right; Black at the bottom, home left), with the
  presets in turn: 27 named buttons whose names agree with `targetCounts`, one drawn
  checker per checker at its geometry centre, and dice and cube images as the fixture says
  (S001).
- **I002-ANY-POSITION-RENDERS**: fast-check, 25 runs: any generated position, dice, cube and
  orientation renders 27 buttons and every checker (E001, E014).
- **I003-GOLDENS-PARSE**: the golden file parses into 61 fixtures (F013).

**Test Data Requirements**

- **T001-STAND-IN-FIXTURES**: `src/test/fixtures/board-positions.json` (BG-14): the opening,
  a bear-off, both bars, a tall stack, a full tray, every cube owner.
- **T002-GOLDEN-FIXTURES**: `contracts/fixtures/golden-positions.json` (BG-8), loaded by
  C014.
- **T003-ARBITRARIES**: `src/test/arbitraries/board.ts` (BG-14): positions, dice, cubes,
  orientations and geometries.
- **T004-PRESETS**: the six presets of BG-16.

## Risk Assessment

- **R001-TARGETS-VERSUS-PLACES**: BG-14 lays out 28 places (two bar halves) and its Q006
  expected the buttons to match them one to one, while the ticket asks for 27 buttons.
  Impact: low. Mitigation: `targetOfPlace` maps the places to the targets, and every place
  lies inside its target (U003, U005); Q001 records the choice.
- **R002-COMPILER-BRANCHES**: the React Compiler adds memo-cache branches that behaviour
  cannot reach, which lowers branch coverage of components (BG-16 Q012). Impact: medium
  (the `src/shared` gate). Mitigation: Q010.
- **R003-SCREEN-READER-ARROWS**: in browse mode, screen readers keep the arrow keys for
  themselves. Impact: low. Mitigation: every button stays in the accessibility tree in
  numeric order, so browse mode reads them all; the arrow keys work in focus mode.
- **R004-SUBPIXEL-ALIGNMENT**: percentages and the `viewBox` round differently. Impact: low
  (a focus outline off by a fraction of a pixel). Mitigation: both come from the same
  numbers; BG-17's visual baselines watch the result.
- **R005-STACKED-BRANCH**: this branch starts from BG-16's unmerged branch. Impact: low.
  Mitigation: rebase on `main` once PR #24 merges; the BG-16 files are not changed here.
- **R006-TAILWIND-CLASS-DETECTION**: Tailwind only generates classes it finds written out
  in the sources. Impact: medium (an invisible part). Mitigation: every colour class is a
  literal in `board-colors.ts` or a component; U011 and U021 check them against the tokens.
- **R007-SUITE-DURATION**: 66 fixtures rendered in several orientations. Impact: low.
  Mitigation: goldens in two orientations, the rendering property at 25 runs.

## Open Questions

All questions were decided while writing this spec (non-interactive run), except Q015,
decided during the visual check. Q001, Q002, Q003, Q004, Q010 and Q015 need the owner's
confirmation.

### Q001-27-TARGETS

**Question:** Which 27 buttons? BG-14 has 28 places (each side's half of the bar and of the
tray), and its Q006 expected the buttons to match them one to one.

**Decision:** 24 points, one bar and two trays, as the ticket says ("points, bar, bear-off
trays"). The bar's button covers both halves, from frame to frame; each tray keeps its own
button.

**Rationale:** the ticket's count and wording; the bar is one strip on a real board, and in
notation it is one place (`bar/22`): only the side to move can enter from it, so one
button is enough for input (BG-27). The trays are two compartments, and each is a
different destination when one device plays both sides (hot-seat).

**Impact:** `targetOfPlace` turns BG-14's bar halves into the bar target (for `hitTest` in
BG-27); the bar's name lists both sides; the bar sits in both rows of the keyboard layout
(Q004). Splitting the bar later would add one target and remove the row memory.

### Q002-SIZE-WITHOUT-MEASURING

**Question:** How does the board get its size? BG-14 Q002 expected BG-15 to build a
geometry from the measured width.

**Decision:** the board fills its container's width and keeps its proportions with CSS
`aspect-ratio`; one geometry in board units (`unit = 1`) gives the SVG `viewBox` and the
overlay's percentages. Nothing is measured.

**Rationale:** the ticket asks for stateless rendering; measuring needs a
`ResizeObserver`, an effect and state, renders twice, and gives jsdom a width of zero. The
`viewBox` and the percentages are exact at every size, and the 24 px rule follows from
the proportions (390 / 16.2 = 24.07).

**Impact:** a page must give the board the whole width of a 390 px phone (the home page
does). Pointer input (BG-27) converts client coordinates with the board's bounding box
inside the event handler, then calls `hitTest`.

### Q003-CHECKER-IDS

**Question:** What makes a checker id stable without state?

**Decision:** `<side>-<pip>-<rank>`, from the position alone (L003).

**Rationale:** a stateless board cannot know which checker moved. Ranks from the base
keep the id of every checker that stays on its place; ordinal ids (`white-1` to
`white-15`) would shift along the board whenever one checker moves. TY707 asks for ids
that follow the checker so that a hop animates the right one: that needs the move, which
BG-28's animation queue has from the event stream.

**Impact:** BG-28 maps these ids to identities that follow moves (or passes its own ids
in) when it animates; until then, React reuses the elements of the checkers that did not
move.

### Q004-KEYBOARD-MODEL

**Question:** What does "keyboard focus follows the board layout" mean in practice?

**Decision:** one tab stop for the 27 buttons, initially point 1; arrow keys move in space
(L002), Home and End go to the ends of the row, the ends do not wrap, and the focused
button becomes the tab stop. The DOM order is numeric: points 1 to 24, the bar, White's
tray, Black's tray (after the dice and cube images).

**Rationale:** TY723 asks for one tab stop and arrow keys that follow the layout; the
spatial rule holds for both home sides without special cases. The numeric order reads
well with a screen reader's virtual cursor and on a touch screen, where the visual order
would jump between the rows.

**Impact:** BG-27 adds selection, shortcuts and announcements without changing the
movement. The overlay is a `group`; a composite role (a layout grid) can come with BG-27
if keyboard play needs it.

### Q005-NO-REACT-ARIA-YET

**Question:** Should the overlay use React Aria Components (the ticket says "where they
fit")?

**Decision:** no; native `button` elements, and no new package.

**Rationale:** in BG-15 the buttons have no press behaviour, and TY721 lets a plain button
stay native. React Aria has no two-dimensional roving focus for absolutely placed
buttons (its `Toolbar` moves along one axis), so the navigation would be ours anyway.

**Impact:** BG-27 decides whether `Button` or `ToggleButton` (`isSelected` for the selected
checker) replaces the native buttons when it adds press, drag and selection.

### Q006-DICE-AND-CUBE-SEMANTICS

**Question:** How do the dice and the cube reach assistive technology, since the drawing is
hidden?

**Decision:** as `role="img"` elements of the overlay, named (M006) and placed over their
drawings; not buttons, so the overlay keeps 27 buttons.

**Rationale:** a touch screen reader finds them where they are drawn, and tests find them
by role and name. Doubling and rolling are actions of BG-27's action bar, not of the
board.

**Impact:** none for the 27 buttons; BG-27 may announce dice through the live region as
well.

### Q007-COLOURS-AS-TAILWIND-CLASSES

**Question:** CSS variables in `style`, or Tailwind classes?

**Decision:** Tailwind's token colours (`fill-points-odd`, `stroke-cube-edge`,
`focus-visible:outline-ui-focus`), written as literals in `board-colors.ts` and the
components.

**Rationale:** the README and ADR-008 allow both; classes keep the theme's single mapping
(`src/styles/theme.css`), are visible in the DOM for tests, and a colour that is not a
token generates nothing because the default palette is removed.

**Impact:** U011 and U021 check every class against `COLOR_TOKENS`.

### Q008-CUBE-FACE

**Question:** What does the cube show at value 1?

**Decision:** 64, as a real cube and GNU Backgammon do; from 2 to 64 the value, and above
64 the value in a smaller font. The cube's name always says the true value.

**Rationale:** players recognise a centred cube by its 64; nothing is lost for screen
readers, since the name gives the value.

**Impact:** `cubeFaceText` and `cubeFontSize` (U010).

### Q009-HIGHLIGHTS

**Question:** How are highlights drawn and exposed before BG-27 gives them a meaning?

**Decision:** an outline of the target in `board.highlight` (which ADR-008 checks against
the bed), drawn over the checkers, and `, highlighted` at the end of the button's name.

**Rationale:** state never by colour alone (TY722): the outline adds a shape and the name
adds a word. BG-27 can replace the word with its meaning (a legal destination).

**Impact:** `highlights` is optional; BG-15's pages pass none.

### Q010-SHARED-COVERAGE-GATE

**Question:** How does the `src/shared` gate count branches, given the React Compiler's
memo branches (BG-16 Q012 left this to BG-15)?

**Decision:** `src/shared/**` gets a 90% gate on lines and functions. Statements and
branches are reported but not gated. The measured numbers are recorded in the plan.

**Rationale:** the compiler adds both statements and branches: each memo cache has a
"same inputs" path that runs only when a component renders again with unchanged props,
and React skips such renders (a checker only re-renders with a new checker object).
Measured on this branch, `Checker.tsx` has every line covered but 84% of its statements
and 58% of its branches. Lines and functions measure what the tests reach of the code we
write; reaching the rest would take tests written for the compiler's output, which TY740
and Z300 rule out. Tests of real partial updates (only the highlights change, only the
home side changes) do cover the cache paths behaviour can reach, and guard against stale
memoised output.

**Impact:** `npm run test:coverage` fails below 90% of lines or functions in
`src/shared`; the README, the daily-workflow page and `make help` say so.

### Q011-APP-PREVIEW

**Question:** What does the home page show in M1?

**Decision:** the heading, one line saying the page previews the board and that playing
arrives in M2, the board in the opening position (White at the bottom, home on the right,
cube in the middle, no dice) and both pip counts on a surface card. The preset keeps
following the system's light or dark setting; no picker.

**Rationale:** the user can run `make dev` and see the board, honestly, with no move
input; BG-16 left a preset picker out of the app, and BG-17's playground shows every
fixture in every preset.

**Impact:** the page gives the board the full width of a phone (no side padding below
640 px), so points keep 24 px at 390 px.

### Q012-GOLDENS-IN-TESTS

**Question:** BG-14 planned to swap the stand-in fixtures for the goldens once BG-8
landed. Swap, or add?

**Decision:** add a second loader for the goldens and keep the stand-ins; the board tests
render both sets.

**Rationale:** the goldens cover the move-generation cases (61 positions with dice, stacks
of up to 14), but not every drawing case: no cube owner, no full tray, never both sides
on the bar at once. The stand-ins exist for exactly those, and BG-17's baselines will use
both.

**Impact:** `src/test/fixtures/golden-fixtures.ts` is the only code that knows the golden
file's path; the stand-in note stays.

### Q013-NAMES

**Question:** Whose numbering and which side names do the button names use?

**Decision:** the viewer's numbering (point 1 is the viewer's ace point), as BG-14's
geometry does, and the side names `White` and `Black` (TY722's example wording).

**Rationale:** the names must match what a sighted player sees from the bottom, and the
side names identify sides whatever colour the preset paints them.

**Impact:** with Black at the bottom, `Point 6` is Black's 6-point; BG-27's notation uses
the same numbering for the side to move.

### Q014-TRAY-DRAWING

**Question:** How are borne-off checkers drawn?

**Decision:** as slabs, from BG-14's slab rectangles, in the side's colours, without
markers; each side's compartment is drawn apart from the other.

**Rationale:** a slab a third of a diameter thick is too thin for a marker at phone size;
the compartment (top for the opponent, bottom for the viewer) and the tray's name already
say whose checkers they are.

**Impact:** markers appear on discs only (U022).

### Q015-FOCUS-INDICATOR

**Question:** Which colours does the overlay's focus indicator use? (Found during the
visual check: Classic Tournament's `ui.focus` is dark brown, like its bar, so a focused
bar was nearly invisible.)

**Decision:** two tones, inside the target: a 3 px outline in `ui.focus` on the outer edge,
over a 5 px inset band in `ui.surface`.

**Rationale:** ADR-008 checks `ui.focus` against the bed and the UI surface, not against
the bar, the trays or the frame. Every preset keeps `ui.focus` and `ui.surface` at least
3:1 apart, so wherever one of them blends into the board the other stands out (the
two-colour technique for focus on unknown backgrounds, WCAG 2.2 Focus Appearance). Both
stay inside the target, so a neighbouring button never covers them.

**Impact:** `BOARD_COLORS.focusRing` and `focusBand`; ADR-007 records the two tones; no
token or contrast check changes.
