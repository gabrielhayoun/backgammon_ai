# Implementation Plan: SVG board with an HTML input overlay

**File:** `.knowledge/artifacts/tickets/BG-15/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-15/spec.md`
**Task ID:** BG-15
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed and committed (squashed into a single BG-15 commit after review)

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points were squashed
into a single BG-15 commit after review
**Last Updated:** 2026-12-24
**Completed Steps:** 17 / 17

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-15-svg-board-overlay`, created from `ft/BG-16-theme-presets` (PR #24, not
  merged yet) at `7e31992`, which sits on `main` with BG-13 and BG-14 merged.
- `npm ci --prefix frontend` (public npm registry); `uv sync` (PyPI) for `make check` and
  `make docs`.
- No new package is planned (spec D005, Q005). Any package added anyway is pinned
  exactly, comes from the public registry and is at least 14 days old
  (`--min-release-age=14`).
- Scratch work (probes, screenshot harness) stays in the session's scratch directory,
  never in the repository.

**Open questions (from spec Q###)**
- All decided in the spec. Q001 (27 targets), Q002 (no measuring), Q003 (checker ids),
  Q004 (keyboard model), Q010 (the `src/shared` gate) and Q015 (two-tone focus, added
  during P016) need the owner's confirmation.

**Risks (from spec R###)**
- **R001-TARGETS-VERSUS-PLACES**: `targetOfPlace` and U003, U005 (P004).
- **R002-COMPILER-BRANCHES**: Q010, measured in P012.
- **R003-SCREEN-READER-ARROWS**: numeric DOM order (P010).
- **R004-SUBPIXEL-ALIGNMENT**: one geometry for both layers (P009, P010); checked by eye in
  P016.
- **R005-STACKED-BRANCH**: BG-16 files are not changed.
- **R006-TAILWIND-CLASS-DETECTION**: literal classes, U011 and U021 (P008, P011).
- **R007-SUITE-DURATION**: measured in P011 and P017.

## 1. Implementation Strategy

- **Domain first, test first (Y415).** Checker ids, the 27 targets with their rectangles
  and counts, and the keyboard navigation, each with unit tests and fast-check properties
  written before the code; then the domain's public API.
- **Then the board, through its public component.** Drawing helpers, colour classes and
  names (pure, tested directly); then `Board` with its drawing, then its overlay, each
  driven by component tests that render `Board` inside a real `ThemeProvider`; then the
  integration tests over every fixture.
- **Then the app, the gate and the documents.** The home page preview, the `src/shared`
  gate, ADR-007 (with `.claude/skills/adr/SKILL.md`), the architecture list and the README.
- **Last, a look at the real thing.** Headless Chrome screenshots of the built app and of
  scratch renders of other fixtures, presets and orientations (in the scratch directory),
  and the point width measured at 390 px.
- **Constraints.** ADR-002 (pure `src/domain`; `shared` imports `domain` only), ADR-003 (no
  rules), ADR-007 (this ticket), ADR-008 (tokens only).
- **No commits.** Everything stays uncommitted on `ft/BG-15-svg-board-overlay` for the
  owner's review; the commit points below are squashed into a single BG-15 commit after
  review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-15/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-15; BG-17 for the playground);
  `EPIC-02-PLAYABLE-SLICE.md` (BG-27, BG-28)
- Blueprint: Technical Decisions > Decision 7 (SVG Board with an HTML Overlay); Component 10
  (Frontend SPA)
- PRD: FR-401, FR-412
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`,
  `ADR-008-theme-system.md`, `ADR-007-svg-board-html-overlay.md` (new)
- Specs it builds on: `.knowledge/artifacts/tickets/BG-14/spec.md` (geometry, Q002, Q004,
  Q006), `.knowledge/artifacts/tickets/BG-16/spec.md` (tokens, Q002, Q012)
- Similar code: `frontend/src/shared/theme/` (component and hook layout, tests through the
  real provider), `frontend/src/domain/board/` (brands, frozen constants, arbitraries)

## 2. Requirements Traceability

- **F001-BOARD-COMPONENT**: P009, P010, P011
- **F002-BOARD-VIEW**: P006
- **F003-ONE-GEOMETRY**: P008 (percentages), P009 (`viewBox`), P010 (overlay)
- **F004-DRAWING**: P008 (sizes, dice, cube, badges), P009
- **F005-STABLE-CHECKER-IDS**: P003, P009
- **F006-OVERLAY-TARGETS**: P004, P010
- **F007-ACCESSIBLE-NAMES**: P004 (counts), P008 (words), P010
- **F008-DICE-AND-CUBE**: P008, P010
- **F009-ROVING-FOCUS**: P010
- **F010-NAVIGATION-IN-THE-DOMAIN**: P005
- **F011-THEME-TOKENS**: P008, P009, P010
- **F012-APP-PREVIEW**: P013
- **F013-GOLDEN-FIXTURES-IN-TESTS**: P007
- **F014-SHARED-COVERAGE-GATE**: P012
- **F015-DOCUMENTATION**: P012 (gate lines), P014, P015
- **N001** to **N007**: P003 to P011 (lint and review at each checkpoint), P017
- **E001** to **E014**: U-tests and I-tests in P003 to P011 (see each step)
- **S001** to **S008**: K001 to K005
- **Deferred**: move input, selection and shortcuts (BG-27); ids that follow a moving
  checker and animation (BG-28, Q003); playground, baselines and axe (BG-17)

## 2b. Testing Strategy (High-Level)

- Every step starts with failing tests (Y415). Domain modules get example tables
  (TY605) and fast-check properties (Y414); pure helpers in `src/shared/board` are tested
  directly.
- Component tests render the public `Board` inside a real `ThemeProvider` (TY741), find
  buttons, images and the group by role and name, and act through `userEvent` (TY740).
  The drawing has no role, so it is found by its test id and inspected, as TY740's
  exception allows; nothing interactive is ever found that way.
- Integration tests render every stand-in and golden fixture, and generated positions.
- Checkpoints: K001 after the domain, K002 after the board, K003 after the app and the
  gate, K004 after the documents, K005 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install
  - **Purpose**: a branch with BG-13's rules, BG-14's geometry and BG-16's themes
  - **What to do**: `git switch -c ft/BG-15-svg-board-overlay ft/BG-16-theme-presets`;
    `npm ci --prefix frontend`; `uv sync`
  - **Implements**: D001 to D003
  - **Files affected**: none
  - **Code quality**: **Follows**: `AGENTS.md` (branch naming, public registries)
  - **Dependencies**: none
  - **Validation**: `git log --oneline -3` shows BG-16's commit on top; the frontend suite
    passes before any change (714 tests)

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Board domain (`src/domain/board`)

- [x] **P003-CHECKER-IDS**: stable ids for placed checkers
  - **Purpose**: key every drawn checker by a domain id that survives re-renders and other
    checkers' moves
  - **Interface/contract notes**: A003 `CheckerId` (brand), `checkerIdOf(side, pipNumber,
    stackIndex)` (RangeError for a pip outside 0 to 25 or a bad rank); `PlacedChecker.id`
    filled by `layoutCheckers` (L003, M004, V003)
  - **Implements**: F005, C002, M004, V003
  - **Files affected**: **W003**, **W004**, **W005**, **W006**, **W007**
  - **Code quality**: **Follows**: TY107, TY302, TY605, Y414; **Avoids**: TZ103, Z108
  - **Dependencies**: P002
  - **Validation**: U001, U002;
    `npm --prefix frontend run test -- src/domain/board`

- [x] **P004-BOARD-TARGETS**: the 27 targets, their rectangles and counts
  - **Purpose**: one list of what the overlay covers, placed by the geometry
  - **Interface/contract notes**: A004 `BoardTarget` (M002), `BoardTargetKey`,
    `BOARD_TARGETS` (DOM order), `targetKey`, `targetOfPlace`, `targetRect(geometry,
    target)` (L001), `targetCounts(position, viewer, target)`
  - **Implements**: F006, F007 (counts), C003, M002, V001, L001, Q001, S004
  - **Files affected**: **W008**, **W009**, **W010**
  - **Code quality**: **Follows**: TY105, TY106, TY108, TY301, TY400, TY605, Y414;
    **Avoids**: TZ107, Z108
  - **Dependencies**: P003
  - **Validation**: U003 to U006;
    `npm --prefix frontend run test -- src/domain/board/board-targets`

- [x] **P005-BOARD-NAVIGATION**: arrow-key movement over the targets
  - **Purpose**: "keyboard focus follows the board layout", as a pure function BG-27 reuses
  - **Interface/contract notes**: A005 `BoardRow`, `FocusCursor` (M003), `FocusMove`,
    `focusCursorAt(geometry, target, preferredRow?)`, `moveFocus(geometry, cursor, move)`
    (L002, V002)
  - **Implements**: F009 (movement), F010, C004, M003, V002, L002, Q004, E009, E012
  - **Files affected**: **W011**, **W012**, **W013**
  - **Code quality**: **Follows**: TY106, TY302, TY400, TY605, Y414; **Avoids**: TZ106
  - **Dependencies**: P004
  - **Validation**: U007, U008;
    `npm --prefix frontend run test -- src/domain/board/board-navigation`

- [x] **P006-DOMAIN-API**: `BoardView` and the public exports
  - **Purpose**: one import path for `src/shared`
  - **Interface/contract notes**: A002 `BoardView` (M001); named re-exports of P003 to
    P005 in `index.ts`, no `export *` (TY202, TZ203)
  - **Implements**: F002, C001, M001, N001
  - **Files affected**: **W014**, **W015**
  - **Code quality**: **Follows**: TY201, TY202, TY203; **Avoids**: TZ201, TZ203
  - **Dependencies**: P003 to P005
  - **Validation**: K001

### Work Package: Test support

- [x] **P007-TEST-SUPPORT**: the golden loader and a render helper
  - **Purpose**: render every golden fixture (S001) and the board inside a real provider
  - **Interface/contract notes**: `GOLDEN_FIXTURES` parsed through `parseBoardFixtures`
    (the only code that knows the golden file's path, loaded with Vite's glob import);
    `renderBoard(props, theme?)` and `boardElement(props, theme?)` wrap `Board` in
    `ThemeProvider` (written in `.ts` with `createElement`; created in P009, once `Board`
    existed)
  - **Implements**: F013, C014, Q012, T002
  - **Files affected**: **W016**, **W017**, **W018**
  - **Code quality**: **Follows**: TY405, TY741, Z308 (test code only under `src/test`);
    **Avoids**: TZ424
  - **Dependencies**: P006
  - **Validation**: I003; `npm --prefix frontend run lint`

### Work Package: Board UI (`src/shared/board`)

- [x] **P008-DRAWING-HELPERS-AND-NAMES**: sizes, dice, cube, badges, colours and words
  - **Purpose**: every drawing choice and every name in pure, tested functions
  - **Interface/contract notes**: A006 `describeTarget`, `describeDice`, `describeCube`,
    `sideName`, the keyboard hint (M006); A007 `DRAWING` (M005), `diceRects`,
    `diePipOffsets`, `cubeRect`, `cubeFaceText`, `cubeFontSize`, `stackCapacity`,
    `stackCounts` (L004), `percentBox` (L005), `focusMoveOfKey`; `board-colors.ts` with
    literal token classes (Q007)
  - **Implements**: F004, F007, F008, F011, C011, C012, M005, M006, L004, L005, Q006 to
    Q009, Q013, E002, E003, E006, E007
  - **Files affected**: **W019** to **W024**
  - **Code quality**: **Follows**: TY105, TY301, TY302, TY605, Y300; **Avoids**: Z113
  - **Dependencies**: P006
  - **Validation**: U009 to U012;
    `npm --prefix frontend run test -- src/shared/board`

- [x] **P009-BOARD-DRAWING**: `Board` with its SVG drawing and parts
  - **Purpose**: draw any view from the geometry, keyed by checker ids, in token colours
  - **What to do**: write U017 (drawing part), U018, U021, U022 and U025 against `Board`
    first; then `Board.tsx` (group, aspect ratio, hint), `BoardDrawing.tsx`,
    `Checker.tsx`, `Dice.tsx`, `DoublingCube.tsx`
  - **Interface/contract notes**: A001 (props table of C005); the drawing is
    `aria-hidden`, `data-testid="board-drawing"`, `viewBox` from a unit-1 geometry; markers
    from `useTheme()`; order L006
  - **Implements**: F001, F003, F004, F005, F011, C005 to C009, L006, Q002, Q003, Q014,
    E005, E006, E013
  - **Files affected**: **W025** to **W030**
  - **Code quality**: **Follows**: TY700, TY702, TY703, TY705, TY706, TY707, TY720,
    TY730, TY740; **Avoids**: TZ400, TZ401, TZ402, TZ403, TZ404, TZ420, TZ421, TZ423
  - **Dependencies**: P007, P008
  - **Validation**: U017, U018, U021, U022, U025;
    `npm --prefix frontend run test -- src/shared/board`

- [x] **P010-BOARD-OVERLAY**: the 27 buttons, the named images and the roving focus
  - **Purpose**: roles, names, focus and (later) input over the drawing
  - **What to do**: write U013 to U016, U019, U020 and U024 first; then
    `BoardOverlay.tsx` and its place in `Board`
  - **Interface/contract notes**: C010: native buttons in DOM order (dice and cube images
    first), `aria-label` from C011, tab stop in `useState<FocusCursor>` (point 1 first),
    `onFocus` keeps the bar's row, `onKeyDown` with `focusMoveOfKey` and `moveFocus`,
    `focus()` on the next button by its `useId`-based id inside the handler; four
    percentages per element (L005); `focus-visible` outline in `ui.focus`
  - **Implements**: F001, F003, F006 to F009, C010, Q001, Q004 to Q006, Q009, E004, E008
    to E012
  - **Files affected**: **W025**, **W026**, **W031**
  - **Code quality**: **Follows**: TY701, TY702, TY710, TY720, TY721, TY722, TY723,
    TY740; **Avoids**: TZ411, TZ413, TZ422, TZ423
  - **Dependencies**: P009
  - **Validation**: U013 to U016, U019, U020, U024;
    `npm --prefix frontend run test -- src/shared/board`

- [x] **P011-BOARD-API-AND-INTEGRATION**: the public `index.ts` and every fixture
  - **Purpose**: S001 on the real fixture sets, and one import path for the app
  - **What to do**: `src/shared/board/index.ts` (`Board`, `BoardProps`); I001 over the
    stand-ins (four orientations) and the goldens (two), presets in turn; I002 at 25 runs;
    time the suite (R007)
  - **Implements**: S001, S002, E001, E014
  - **Files affected**: **W032**, **W033**, **W034**
  - **Code quality**: **Follows**: TY201, TY202, Y414, Y411; **Avoids**: TZ201
  - **Dependencies**: P010
  - **Validation**: I001, I002; K002

- [x] **P012-SHARED-COVERAGE-GATE**: the `src/shared` gate
  - **Purpose**: S005, as Q010 decides
  - **What to do**: measure `src/shared` coverage; add `"src/shared/**"` thresholds to
    `vite.config.ts` (lines and functions at 90%; statements and branches reported, as
    Q010 decides); update `make help` and the daily-workflow page's coverage line;
    record the numbers in the implementation log
  - **Implements**: F014, F015 (gate lines), Q010, R002
  - **Files affected**: **W035**, **W036**, **W037**
  - **Code quality**: **Follows**: Y411; **Avoids**: Z300 (no tests written for the
    compiler's caches)
  - **Dependencies**: P011
  - **Validation**: `npm --prefix frontend run test:coverage`

### Work Package: The app

- [x] **P013-APP-PREVIEW**: the board on the home page
  - **Purpose**: S007: `make dev` shows the themed board
  - **What to do**: write U023 first; `App` keeps the heading and the system-derived
    preset, adds the preview line, the board (opening position, White at the bottom, home
    on the right) and the pip counts on a surface card; no side padding below 640 px
  - **Implements**: F012, C013, Q011
  - **Files affected**: **W038**, **W039**
  - **Code quality**: **Follows**: TY705, TY713, TY720; **Avoids**: TZ410, TZ420
  - **Dependencies**: P011
  - **Validation**: U023; K003

### Work Package: Documentation

- [x] **P014-ADR-007**: the SVG-plus-overlay ADR
  - **Purpose**: S006, ticket AC 6
  - **What to do**: write `ADR-007-svg-board-html-overlay.md` from
    `.claude/skills/adr/ADR-TEMPLATE.md`; move ADR-007 to "Accepted" in `architecture.md`;
    follow `.claude/rules/knowledge-docs.md` (one H1, no skipped levels, links only within
    the folder)
  - **Implements**: S006, F015
  - **Files affected**: **W040**, **W041**
  - **Code quality**: **Follows**: `.claude/skills/adr/SKILL.md`; cites TY720 to TY723,
    TY703, TY707, Y102
  - **Dependencies**: P013
  - **Validation**: `make docs`

- [x] **P015-FRONTEND-DOCS**: the README and the frontend rules
  - **Purpose**: the frontend docs page (DoD); BG-27 and BG-28 know where to plug in
  - **What to do**: a Board section in `frontend/README.md` (component, props, overlay,
    names, keyboard, sizing, colours, ids) and its coverage gates; the intro no longer
    says the board is coming; one bullet in `.claude/rules/frontend.md` on input through
    the overlay; Prettier on the README
  - **Implements**: F015, N007
  - **Files affected**: **W042**, **W043**
  - **Code quality**: **Follows**: Y304
  - **Dependencies**: P014
  - **Validation**: K004

### Work Package: Validation and close-out

- [x] **P016-VISUAL-CHECK**: look at the real board
  - **Purpose**: S004 and S007 checked in a browser; the visual sanity check the unit tests
    cannot give
  - **What to do**: build; serve the app; headless Chrome screenshots at 390 px and at a
    desktop width in light (Classic Tournament) and dark (Midnight) mode; scratch renders
    (outside the repository) of other fixtures in Colour-blind Safe and High Contrast with
    the home side on each side and Black at the bottom; measure the point buttons' width at
    390 px in Chrome
  - **Implements**: S004, S007, R004
  - **Files affected**: none (screenshots in the scratch directory)
  - **Dependencies**: P013
  - **Validation**: the screenshots show every part; point buttons at least 24 px wide

- [x] **P017-FULL-VALIDATION**: everything green, results recorded
  - **Purpose**: S008
  - **What to do**: run K005; fill in the implementation log
  - **Implements**: S005, S008
  - **Files affected**: **W002**
  - **Dependencies**: P001 to P016
  - **Validation**: K005

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-15/spec.md` (create; the spec; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-15/plan.md` (create; this plan; P002,
  P017)
- [x] **W003**: `frontend/src/domain/board/checker-id.ts` (create; C002; P003)
- [x] **W004**: `frontend/src/domain/board/checker-id.test.ts` (create; U001; P003)
- [x] **W005**: `frontend/src/domain/board/checker-id.properties.test.ts` (create; U002;
  P003)
- [x] **W006**: `frontend/src/domain/board/board-geometry.ts` (modify; `PlacedChecker.id`;
  P003)
- [x] **W007**: `frontend/src/domain/board/board-geometry.test.ts` (modify; the placed
  checker now has an id; P003)
- [x] **W008**: `frontend/src/domain/board/board-targets.ts` (create; C003; P004)
- [x] **W009**: `frontend/src/domain/board/board-targets.test.ts` (create; U003, U004,
  U006; P004)
- [x] **W010**: `frontend/src/domain/board/board-targets.properties.test.ts` (create; U005,
  U006; P004)
- [x] **W011**: `frontend/src/domain/board/board-navigation.ts` (create; C004; P005)
- [x] **W012**: `frontend/src/domain/board/board-navigation.test.ts` (create; U007; P005)
- [x] **W013**: `frontend/src/domain/board/board-navigation.properties.test.ts` (create;
  U008; P005)
- [x] **W014**: `frontend/src/domain/board/board-view.ts` (create; C001; P006)
- [x] **W015**: `frontend/src/domain/board/index.ts` (modify; exports; P006)
- [x] **W016**: `frontend/src/test/fixtures/golden-fixtures.ts` (create; F013; P007)
- [x] **W017**: `frontend/src/test/fixtures/golden-fixtures.test.ts` (create; I003; P007)
- [x] **W018**: `frontend/src/test/render-board.ts` (create; C014; P007)
- [x] **W019**: `frontend/src/shared/board/board-drawing.ts` (create; C012; P008)
- [x] **W020**: `frontend/src/shared/board/board-drawing.test.ts` (create; U010; P008)
- [x] **W021**: `frontend/src/shared/board/board-colors.ts` (create; C012; P008)
- [x] **W022**: `frontend/src/shared/board/board-colors.test.ts` (create; U011, U012;
  P008)
- [x] **W023**: `frontend/src/shared/board/board-labels.ts` (create; C011; P008)
- [x] **W024**: `frontend/src/shared/board/board-labels.test.ts` (create; U009; P008)
- [x] **W025**: `frontend/src/shared/board/Board.tsx` (create; C005; P009, P010)
- [x] **W026**: `frontend/src/shared/board/Board.test.tsx` (create; U013 to U016, U019,
  U020, U024 and the group of U017; P010)
- [x] **W027**: `frontend/src/shared/board/BoardDrawing.tsx` (create; C006; P009)
- [x] **W028**: `frontend/src/shared/board/Checker.tsx` (create; C007; P009)
- [x] **W029**: `frontend/src/shared/board/Dice.tsx` (create; C008; P009)
- [x] **W030**: `frontend/src/shared/board/DoublingCube.tsx` (create; C009; P009)
- [x] **W031**: `frontend/src/shared/board/BoardOverlay.tsx` (create; C010; P010)
- [x] **W032**: `frontend/src/shared/board/index.ts` (create; the public API; P011)
- [x] **W033**: `frontend/src/shared/board/board.integration.test.tsx` (create; I001;
  P011)
- [x] **W034**: `frontend/src/shared/board/board.properties.test.tsx` (create; I002; P011)
- [x] **W035**: `frontend/vite.config.ts` (modify; the `src/shared` gate; P012)
- [x] **W036**: `Makefile` (modify; the `test-frontend` help text; P012)
- [x] **W037**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify; the coverage
  line; P012)
- [x] **W038**: `frontend/src/app/App.tsx` (modify; C013; P013)
- [x] **W039**: `frontend/src/app/App.test.tsx` (modify; U023; P013)
- [x] **W040**: `.knowledge/artifacts/architecture/ADR-007-svg-board-html-overlay.md`
  (create; P014)
- [x] **W041**: `.knowledge/artifacts/architecture/architecture.md` (modify; ADR list;
  P014)
- [x] **W042**: `frontend/README.md` (modify; Board section, coverage gates; P015)
- [x] **W043**: `.claude/rules/frontend.md` (modify; input through the overlay; P015)
- [x] **W044**: `frontend/src/shared/board/Board.drawing.test.tsx` (create; U017, U018,
  U021, U022, U025 and the partial-update tests; P009, P011)
- [x] **W045**: `frontend/src/shared/board/board-keyboard.ts` (create; `focusMoveOfKey`
  and the keyboard hint, split from W019; P008)
- [x] **W046**: `frontend/src/shared/board/board-keyboard.test.ts` (create; U010's key
  mapping; P008)
- [x] **W047**: `frontend/src/test/color-classes.ts` (create; `colorClassIssues`, the
  check behind U011 and U021, kept with the test helpers; P008)
- [x] **W048**: `frontend/src/test/color-classes.test.ts` (create; the check's own
  cases; P008)

## 5. Integration Points (G###) (Optional)

- **G001-GEOMETRY-TO-BOTH-LAYERS**: one `BoardGeometry` drives the SVG and the overlay.
  **Connects**: BG-14's geometry → C006, C010. **Contract**: A004, A007 (L001, L005).
  **Implemented in**: P004, P008 to P010.
- **G002-THEME-TO-DRAWING**: token classes read the provider's variables; markers come
  from `useTheme()`. **Connects**: BG-16's `ThemeProvider` → C006 to C010. **Contract**:
  ADR-008. **Implemented in**: P008 to P010.
- **G003-BOARD-TO-MOVE-INPUT**: BG-27 adds handlers, selection and highlights on the
  overlay, and reuses `moveFocus` and `targetOfPlace` with `hitTest`. **Contract**: A001,
  A004, A005. **Implemented in**: P004, P005, P010 (consumed in BG-27).
- **G004-BOARD-TO-PLAYGROUND**: BG-17 renders `Board` for every fixture in every preset,
  each with its own `label`. **Contract**: A001. **Implemented in**: P011 (consumed in
  BG-17).

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN-GREEN**: the board domain additions are complete
  - **After step**: P006
  - **Run**: `npm --prefix frontend run test:coverage`; `npm --prefix frontend run lint`;
    `npm --prefix frontend run typecheck`
  - **Validates**: U001 to U008; S004
- [x] **K002-BOARD-GREEN**: the board renders every fixture
  - **After step**: P011
  - **Run**: `npm --prefix frontend run test:coverage`; `lint`; `typecheck`; `build`
  - **Validates**: U009 to U022, U024, U025, I001 to I003; S001 to S003
- [x] **K003-APP-AND-GATE**: the app shows the board and the gates hold
  - **After step**: P013
  - **Run**: `npm --prefix frontend run test:coverage`; `lint`; `typecheck`; `build`
  - **Validates**: U023; S005, S007
- [x] **K004-DOCS-BUILD**: the documents build
  - **After step**: P015
  - **Run**: `make docs`; `npm --prefix frontend run format:check`
  - **Validates**: S006
- [x] **K005-FULL-VALIDATION**: everything CI runs
  - **After step**: P017
  - **Run**: `npm --prefix frontend run lint`, `format:check`, `typecheck`,
    `test:coverage`, `build`; `make check`; `make docs`;
    `uv run pre-commit run --files <W001 to W048>`
  - **Validates**: S008

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-15-svg-board-overlay`, and the owner commits one commit per ticket after review.

- [x] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-15 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-15 spec and plan (BG-15)`
- [x] **X002-BOARD-DOMAIN**: checker ids, targets and navigation (squashed into a single
  BG-15 commit after review)
  - **After step**: P006
  - **Includes files**: W003 to W015
  - **Message template**: `feat(frontend): add board targets, keyboard navigation and checker ids (BG-15)`
- [x] **X003-BOARD-UI**: the board component, its tests and the gate (squashed into a
  single BG-15 commit after review)
  - **After step**: P012
  - **Includes files**: W016 to W037, W044 to W048
  - **Message template**: `feat(frontend): draw the SVG board with an HTML input overlay (BG-15)`
- [x] **X004-APP-AND-DOCS**: the home page, ADR-007 and the documentation (squashed into a
  single BG-15 commit after review)
  - **After step**: P015
  - **Includes files**: W038 to W043
  - **Message template**: `docs: add ADR-007 and document the board (BG-15)`

Suggested message for the single commit:
`feat(frontend): draw the SVG board with an HTML input overlay (BG-15)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F015 (K001 to K004)
- Non-functional validation: N001 to N007 (lint, coverage, review)
- Edge cases: E001 to E014 (the U-tests and I-tests listed in each step)
- Manual testing: `make dev`, open <http://localhost:3000> at phone and desktop widths, in
  light and dark mode; Tab into the board and move with the arrow keys, Home and End
- Acceptance criteria: S001 to S008

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-15 changes on the branch;
  after the squash commit, revert that single commit

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **Q015 added during P016.** The spec had a one-colour focus outline in `ui.focus`. The
  visual check showed it vanishing on Classic Tournament's bar (dark brown on dark
  brown), because ADR-008 checks the focus colour against the bed and the UI surface
  only. The indicator is now two-tone (`ui.focus` over `ui.surface`); Q015 and ADR-007
  record it.
- **Q010 narrowed.** The spec first gated lines, statements and functions. Measured, the
  React Compiler inflates statements as well as branches (`Checker.tsx`: 100% of lines,
  84% of statements), so the gate counts lines and functions only.
- **Test files split.** Drawing tests went to `Board.drawing.test.tsx` (W044) and the
  overlay tests stayed in `Board.test.tsx`; the key mapping went to its own module
  (W045, W046); the colour-class check is a test helper (W047, W048).

## Lessons Learned

- `eslint-plugin-boundaries` refuses a static import from outside `src`
  (`no-unknown-dependencies`); Vite's glob import loads `contracts/fixtures/` instead.
- jsdom keeps six significant digits in inline styles, so percentage positions are
  compared to a few thousandths of a percent.
- The trays meet on the board's middle line, and rounding there put them in both rows
  until the row test allowed a hundredth of a diameter (found by a fast-check property).
- Headless Chrome clamps `--window-size` to a minimum width; a 390 px viewport needs the
  DevTools protocol (`Emulation.setDeviceMetricsOverride`).
- A contrast table cannot cover every pair a component creates: looking at the real
  board found the focus indicator problem that no test could.

## Key Decisions and Deviations From Plan

- **`describeDice` takes rolled dice only** (`RolledDice`), so the overlay narrows the
  dice once and has no branch that cannot run.
- **The key handler starts from the focused button** in the tab stop's row
  (`focusCursorAt(geometry, target, tabStop.row)`), which needs no fallback branch.
- **Highlights are drawn once each, in the targets' order,** whatever the caller passes,
  so a repeated highlight cannot produce duplicate React keys.
- **Partial-update tests** (only the highlights change; only the home side changes; the
  same props again) check that memoised output is never stale, and reach the compiler's
  cache paths that behaviour can reach.
- **Scratch tooling** for P016 (a Vitest harness that renders static pages, and a
  DevTools-protocol screenshot script) lives in the session's scratch directory, never
  in the repository.

## Validation Results

All commands ran on 2026-12-24 from the worktree, on the final tree.

| Command | Result |
|---|---|
| `npm --prefix frontend run lint` | Pass (no warnings) |
| `npm --prefix frontend run format:check` | Pass |
| `npm --prefix frontend run typecheck` | Pass |
| `npm --prefix frontend run test:coverage` | 1,131 tests in 41 files pass in about 5 s (714 in 25 files before BG-15); the gates hold |
| `npm --prefix frontend run build` | Pass: JS 349.8 kB (108.1 kB gzipped), CSS 13.3 kB; every board class is in the CSS |
| `make check` | Pass: ruff, import contracts, deptry, mypy, 1,263 backend tests at 100%, ESLint, Prettier, `tsc`, the frontend suite with its gates, context validation |
| `make docs` | Pass (warnings as errors); ADR-007 is in the site |
| `uv run pre-commit run --files <W001 to W048>` | Every hook passes |

Coverage by folder (lines, statements, functions, branches):

| Folder | Lines | Statements | Functions | Branches |
|---|---|---|---|---|
| `src/domain/board` | 100% | 100% | 100% | 100% |
| `src/domain/theme` | 100% | 100% | 100% | 100% |
| `src/shared/board` | 99.58% | 93.92% | 100% | 79.27% |
| `src/shared/theme` | 100% | 94.12% | 100% | 82.61% |
| `src/shared` (gated: lines, functions) | 99.62% | 93.94% | 100% | 79.49% |

Visual check (P016), in headless Chrome driven through the DevTools protocol; the
screenshots are in the session's scratch directory, not in the repository:

- At a 390 px viewport the board is 390 px wide, every point button is 24.06 px wide, and
  the page does not scroll sideways (S004).
- The home page in Classic Tournament (light) and Midnight (dark), at 390 px and 1280 px.
- Every stand-in fixture in Colour-blind Safe with the home side on the left, and in High
  Contrast with Black at the bottom; goldens in Walnut & Brass and Nordic Minimal with
  highlights, the home side on the left and Black at the bottom.
- Real key presses: Tab then Up focuses point 24; Tab, six Lefts and Up focus the bar,
  whose two-tone indicator now shows in Classic Tournament (Q015).
