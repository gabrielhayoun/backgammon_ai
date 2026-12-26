# The Board

How the board is modelled and drawn. The decision behind it is ADR-007 (an SVG board with an HTML overlay, in the Architecture chapter); the rules of what may move are the server's, never the board's.

## The model

`src/domain/board/` is pure TypeScript, with no rules in it.

- **`BoardGeometry`** lays the board out in checker diameters (D) and returns pixels for one size. It gives the rectangles of the points, the bar, the trays, the cube rail and the fields, where every checker goes, `hitTest` for pointer input, and the dice and cube anchors. One instance drives both the drawing and the input overlay.
- **Orientation** is the viewer's side and the home side. The viewer is always at the bottom, and the home side is mirrored in the geometry, never with a CSS transform.
- **Positions** use GNU Backgammon-style counts: 26 for each side, indexed by that side's own pip numbers (0 is borne off, 25 is the bar).
- **Checker ids** name a checker after its side, its pip number and its rank from the base of its stack, such as `white-6-0`. The same position always gives the same ids, which is what lets an animation fly a checker from where it was.
- **Targets** are what the overlay covers: the 24 points, the bar and each side's tray. `moveFocus` moves a keyboard cursor over them as the board is laid out.

| Part | Size in checker diameters |
|---|---|
| Frame | 0.3 on each side |
| Cube rail | 1.2 wide, opposite the home side |
| Quadrant | 6 wide: six points of 1 each |
| Bar | 1.2 wide |
| Bear-off tray | 1.2 wide, on the home side |
| Point | 1 wide, 5 long |
| Whole board | 16.2 by 12 |

A board 390 px wide has points 24.07 px wide, which meets the requirement of at least 24 px (FR-401).

## The drawing

`Board` in `src/shared/board/` takes a `view` (the position, the dice and the cube), the `viewer`, an optional `homeSide`, `highlights` and a `label`. It must render inside a `ThemeProvider`.

- **Two layers, one geometry.** An SVG, hidden from assistive technology, draws the board. An HTML overlay puts 27 native buttons (the 24 points, the bar and the two trays) and named images of the dice and the cube exactly over it. The geometry at unit size is both the SVG's `viewBox` and the overlay's percentages, so the board fills its container, keeps its proportions and measures nothing.
- **Names.** A button says what its target holds, in the viewer's numbering: `Point 13: 5 White checkers`, `Bar: 2 White checkers and 1 Black checker`, `White's tray: 6 checkers borne off`. A highlighted target ends with `, highlighted`; during input, a movable one ends with `, can move` and the selected one with `, selected`. The dice and the cube are images with names such as `White's dice: 6 and 4` and `Doubling cube: 2, owned by Black`.
- **Shapes.** Discs with the theme's marker shape on points and on the bar, slabs in the trays, a count on stacks taller than five, the roller's dice over its half, the cube on its rail.
- **Colours.** Every colour is a theme token class, gathered in one file; a test fails on a class that is not a token and on any literal colour in the board's sources.
- **Input.** With an `input`, the overlay reports presses and drags of one side's checkers and the drawing outlines the selection; the legal destinations from the server's graph arrive as `highlights`. Without it, as in the playground, the board is read-only. What a press means is the move-input reducer's business (see `04-move-input.md`).
- **Motion.** A `motion` prop animates one step: the board draws the new state, then flies the checkers with the Web Animations API from where they were, in a layout effect so the new state never flashes. No animation library is used.

## Fixtures and the playground

Tests and the dev playground draw two sets of positions: the engine's 61 golden positions from `contracts/fixtures/golden-positions.json`, and five hand-written drawing cases (every cube owner, both sides on the bar at once, a full tray). A loader in `src/fixtures/` is the only code that knows where the files live.

`make dev` then <http://localhost:3000/dev/playground> shows any fixture in any preset, with the choice held in the URL (`fixture`, `preset`, `viewer`, `home`). The page is a second HTML entry that only the dev server serves, and `vite build` fails if anything under `src/dev`, `src/fixtures` or `contracts/fixtures` reaches the production bundle.

The browser suite draws the drawing cases in the six presets on four browser profiles, and the whole set of 66 fixtures on Chromium. Screenshots are compared in the Linux image only (`make e2e-docker`), and axe scans every preset.
