# Implementation Plan: BoardGeometry and shared board fixtures

**File:** `.knowledge/artifacts/tickets/BG-14/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-14/spec.md`
**Task ID:** BG-14
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Completed; at the user's request the commit points X001 to X007 were squashed into a single BG-14 commit

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done and green; at the user's request
the commit points X001 to X007 were squashed into a single commit on `ft/BG-14-board-geometry`.
**Last Updated:** 2026-12-23
**Completed Steps:** 16 / 16

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-14-board-geometry` exists in its own worktree, based on the commit that holds
  the BG-5 frontend scaffold.
- `npm ci --prefix frontend` has run; `fast-check` is installed as an exact, dev-only
  dependency (P001).

**Open questions (from spec Q###)**
- All twelve were decided in the spec. **Q001-PROPORTIONS-VERSUS-24PX**,
  **Q011-COVERAGE-GATE-WIRING** and **Q012-DOCUMENTATION-SCOPE** need the owner's
  confirmation; none blocks implementation.

**Risks (from spec R###)**
- **R001-FORMAT-DRIFT-WITH-BG-8**: keep the parser and the loader the only format-aware code
  (P006, P007).
- **R002-THIN-24PX-MARGIN**: U008 and U026 guard it (P008, P013).
- **R003-GATE-NOT-IN-CI**: reported to the owner (Q011); enforced by
  `npm run test:coverage` (P002, P016).
- **R004-FLOATING-POINT**: tolerance helpers in the tests; half-open hit tests (P011).
- **R005-RULES-CREEP**: validation limited to Q010 (P004, P006).

## 1. Implementation Strategy

- **Sequencing:** tooling → position model → fixture parser and stand-in set → geometry
  (scale, places, checkers, hit test and anchors, orientation) → properties and public API →
  documentation → full validation. Each step writes its tests first (Y415), watches them
  fail, then implements.
- **Constraints:** ADR-002 (`src/domain` imports nothing, no React, no I/O), ADR-003 (no
  rules), ADR-006 (fixtures parsed by Vitest). Only `frontend/**` and
  `.knowledge/artifacts/tickets/BG-14/**` change.
- **Critical path:** P003 → P004 → P006 → P007 and P003 → P008 → P009 → P010 → P011 → P012
  → P013 → P014. The parser (P006) and the geometry (P008 onwards) only share the position
  model, so they could run in parallel.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-14/spec.md`
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`,
  `ADR-006-contract-codegen.md`
- Ticket: `EPIC-01-ENGINE-BOARD.md`, section BG-14 (BG-15 to BG-17 for the consumers)
- Blueprint: Component 10 (Frontend SPA), Decision 7; PRD FR-401
- Existing code: `frontend/src/app/App.tsx` and its test (style), `frontend/eslint.config.js`
  (boundaries), `frontend/vite.config.ts` (Vitest)

## 2. Requirements Traceability

- **F001-PROPORTIONS-IN-DIAMETERS**: `BOARD_PROPORTIONS` (P008).
- **F002-SCALING**: constructor, `forWidth`, `fitInto` (P008).
- **F003-ORIENTATION**: canonical layout then mirror; `withOrientation`, `mirrored` (P009,
  P012).
- **F004-PLACE-RECTS**: point, triangle, bar, tray, rail, field and place rectangles (P009).
- **F005-SIDE-TO-PLACE**: `placeOf` (P009).
- **F006-CHECKER-LAYOUT**: `checkerRect`, `checkerCenter`, `layoutCheckers` (P010).
- **F007-HIT-TEST**: `hitTest` (P011).
- **F008-DICE-AND-CUBE-ANCHORS**: `diceAnchor`, `cubeAnchor` (P011).
- **F009-TOUCH-WIDTH**: U008 (P008) and U026 (P013).
- **F010-DISPLAY-PIP-COUNT**: `pipCount` (P004), U027 (P013).
- **F011-POSITION-MODEL**: P003, P004, P005.
- **F012-FIXTURE-PARSER**: P006; round trip U028 (P013).
- **F013-STAND-IN-FIXTURES**: P007.
- **F014-COVERAGE-GATE**: P002, checked in P016.
- **N001 to N006**: lint (boundaries) in every checkpoint; immutability and type-safety tests
  in P003 to P012; TSDoc and README in P015.
- **E001 to E010**: P004 (E006, E010), P006 (E007), P008 (E005, E008, E009), P009 (E010),
  P010 (E001 to E003, E010), P011 (E004).
- **Deferred:** wiring the gate into `make test-frontend` or CI (Q011); the Sphinx frontend
  page (Q012).

## 2b. Testing Strategy (High-Level)

- **TDD:** every P### step from P003 starts with its U### tests, run red, then green.
- **Unit tests** pin the exact numbers (rectangles, anchors, pip counts) on a few
  hand-checked cases; **fast-check properties** cover every size, orientation and position
  (U020 to U028); **integration tests** run the stand-in fixtures through the parser and the
  geometry (I001, I002).
- **Checkpoints** sit after the position model (K001), the fixtures (K002), the geometry
  (K003), the properties (K004) and at the end (K005), where the coverage gate is checked.

## 3. Implementation Steps (P###)

### Work Package: Tooling

- [x] **P001-ADD-FAST-CHECK**: add the property-testing library.
  - **Purpose**: make fast-check available to Vitest (D001).
  - **What to do**: `npm install --prefix frontend --save-dev --save-exact
    --min-release-age=14 fast-check`; check that the version is exact and older than 14 days.
  - **Implements**: D001
  - **Files affected**:
    - **W001**: `frontend/package.json` (modify)
    - **W002**: `frontend/package-lock.json` (modify)
  - **Code quality**:
    - **Follows**: Y414
    - **Avoids**: unpinned or fresh releases
  - **Dependencies**: none
  - **Validation**: `npm --prefix frontend ls fast-check`

- [x] **P002-DOMAIN-COVERAGE-GATE**: enforce 95% coverage on `src/domain`.
  - **Purpose**: S007 and F014.
  - **What to do**: add `coverage.thresholds["src/domain/**"]` (lines, branches, functions,
    statements at 95) to `vite.config.ts`; leave the `test` script without coverage.
  - **Interface/contract notes**: only `npm run test:coverage` applies the thresholds.
  - **Implements**: F014, C009
  - **Files affected**:
    - **W003**: `frontend/vite.config.ts` (modify)
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z305 (coverage stays out of the fast loop)
  - **Dependencies**: none
  - **Validation**: I003 in P016 (`npm --prefix frontend run test:coverage`)

### Work Package: Position model

- [x] **P003-SIDES-AND-POINT-NUMBERS**: the two sides and branded point numbers.
  - **Purpose**: the vocabulary every other module uses (M001, M002).
  - **What to do**: write U001 and U002; implement `side.ts` (`Side`, `SIDES`, `isSide`)
    and the point-number part of `board-position.ts` (`isPointNumber`, `pointNumber`,
    `POINT_NUMBERS`).
  - **Interface/contract notes**: A001, A002; V009.
  - **Implements**: F011, C001, C002, M001, M002, E010
  - **Files affected**:
    - **W004**: `frontend/src/domain/board/side.ts` (create)
    - **W005**: `frontend/src/domain/board/side.test.ts` (create)
    - **W006**: `frontend/src/domain/board/board-position.ts` (create)
    - **W007**: `frontend/src/domain/board/board-position.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY105, TY107, TY109, TY404, TY605
    - **Avoids**: TZ103, TZ106
  - **Dependencies**: P001
  - **Validation**: U001, U002 —
    `npm --prefix frontend run test -- src/domain/board/side src/domain/board/board-position`

- [x] **P004-BOARD-POSITION-AND-PIPS**: validated, frozen positions and display pip counts.
  - **Purpose**: the read-only, branded position (M003) and F010.
  - **What to do**: write U003, U004 and U005 (non-fixture cases); implement
    `positionIssue`, `isBoardPosition`, `boardPosition`, `checkersAt`, `pipCount`.
  - **Interface/contract notes**: A003 to A005; V001 to V003; errors are
    `RangeError("<path>: <message>")`.
  - **Implements**: F010, F011, M003, E006, E010
  - **Files affected**:
    - **W006**: `frontend/src/domain/board/board-position.ts` (modify)
    - **W007**: `frontend/src/domain/board/board-position.test.ts` (modify)
  - **Code quality**:
    - **Follows**: TY107, TY300, TY302, TY401, TY404, TY605
    - **Avoids**: TZ103, Z108, ADR-003 rules logic
  - **Dependencies**: P003
  - **Validation**: U003 to U005 — `npm --prefix frontend run test -- src/domain/board`

- [x] **P005-DICE-AND-CUBE**: dice and cube state.
  - **Purpose**: M004 and M005.
  - **What to do**: write U006; implement `dice-and-cube.ts` (`DieValue`, `isDieValue`,
    `DiceState`, `NO_DICE`, `CubeValue`, `isCubeValue`, `CubeOwner`, `isCubeOwner`,
    `CubeState`, `CENTERED_CUBE`).
  - **Interface/contract notes**: A006; V004 to V006.
  - **Implements**: F011, C003, M004, M005
  - **Files affected**:
    - **W008**: `frontend/src/domain/board/dice-and-cube.ts` (create)
    - **W009**: `frontend/src/domain/board/dice-and-cube.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY105, TY106, TY107, TY300
    - **Avoids**: TZ107
  - **Dependencies**: P003
  - **Validation**: U006 — `npm --prefix frontend run test -- src/domain/board`

### Work Package: Fixtures

- [x] **P006-FIXTURE-PARSER**: the hand-written schema for format v1.
  - **Purpose**: S005 and F012: parse at the boundary into branded, frozen values.
  - **What to do**: write U018 and U019 (one rejected document per rule); implement
    `board-fixtures.ts` (`BOARD_FIXTURE_FORMAT`, `BOARD_FIXTURE_VERSION`, `isFixtureId`,
    `parseBoardFixtures`, `formatFixtureIssue`, the `BoardFixture` and result types).
  - **Interface/contract notes**: A021; M011 to M013; V007 and V008; unknown fields ignored;
    paths such as `fixtures[2].checkers.white[7]`.
  - **Implements**: F012, C005, M011, M012, M013, E007
  - **Files affected**:
    - **W010**: `frontend/src/domain/board/board-fixtures.ts` (create)
    - **W011**: `frontend/src/domain/board/board-fixtures.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY402, TY403, TY404, TY405, TY605
    - **Avoids**: TZ100, TZ103, Z304
  - **Dependencies**: P004, P005
  - **Validation**: U018, U019 —
    `npm --prefix frontend run test -- src/domain/board/board-fixtures`

- [x] **P007-STAND-IN-FIXTURES**: the hand-written set and its loader.
  - **Purpose**: F013 and I001.
  - **What to do**: write I001; add `board-positions.json` (opening, bear-off, on the bar,
    tall stack, all borne off) with hand-checked counts and pip counts; add the loader
    (`RAW_BOARD_FIXTURES`, `BOARD_FIXTURES`, `boardFixture`), marked as a stand-in for the
    BG-8 goldens; add the fixture cases of U005.
  - **Interface/contract notes**: the loader is the only code that knows the file path
    (Q008).
  - **Implements**: F013, C007, T001
  - **Files affected**:
    - **W012**: `frontend/src/test/fixtures/board-positions.json` (create)
    - **W013**: `frontend/src/test/fixtures/board-fixtures.ts` (create)
    - **W014**: `frontend/src/domain/board/board-fixtures.integration.test.ts` (create)
    - **W007**: `frontend/src/domain/board/board-position.test.ts` (modify)
  - **Code quality**:
    - **Follows**: Y403, Y407, TY405
    - **Avoids**: Z308
  - **Dependencies**: P006
  - **Validation**: I001, U005 — `npm --prefix frontend run test -- src/domain/board`

### Work Package: Geometry

- [x] **P008-GEOMETRY-SCALE**: proportions, construction and the 24 px rule.
  - **Purpose**: S001, S003, F001, F002, F009.
  - **What to do**: write U007 and U008; implement `BOARD_PROPORTIONS`, the geometry types
    (`Vec2`, `Size`, `Rect`, `HomeSide`, `Orientation`), the constructor, `forWidth` and
    `fitInto`.
  - **Interface/contract notes**: A007, L005; M006 to M008; V010.
  - **Implements**: F001, F002, F009, C004, E005, E008, E009
  - **Files affected**:
    - **W015**: `frontend/src/domain/board/board-geometry.ts` (create)
    - **W016**: `frontend/src/domain/board/board-geometry.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY101, TY300, TY301, Y314
    - **Avoids**: Z400, Z113
  - **Dependencies**: P003
  - **Validation**: U007, U008 —
    `npm --prefix frontend run test -- src/domain/board/board-geometry`

- [x] **P009-GEOMETRY-PLACES**: rectangles of every place, mirrored with the home side.
  - **Purpose**: S002, F003, F004, F005.
  - **What to do**: write U009 to U012; implement the canonical layout and the mirror (L001,
    L002), `pointRect`, `pointTriangle`, `barRect`, `trayRect`, `cubeRailRect`,
    `fieldRect`, `placeRect`, `placeOf`, `BOARD_PLACES`, `rectCenter`.
  - **Interface/contract notes**: A008 to A015, A020; M009.
  - **Implements**: F003, F004, F005, E010
  - **Files affected**:
    - **W015**: `frontend/src/domain/board/board-geometry.ts` (modify)
    - **W016**: `frontend/src/domain/board/board-geometry.test.ts` (modify)
  - **Code quality**:
    - **Follows**: TY106, TY400, TY302, Y102
    - **Avoids**: Z108, Z400
  - **Dependencies**: P008
  - **Validation**: U009 to U012 —
    `npm --prefix frontend run test -- src/domain/board/board-geometry`

- [x] **P010-GEOMETRY-CHECKERS**: stack lanes and checker layout.
  - **Purpose**: F006 and the "stacks stay inside" half of S006.
  - **What to do**: write U013 and U014; implement the lanes (L003), `checkerRect`,
    `checkerCenter`, `layoutCheckers` and `PlacedChecker`.
  - **Interface/contract notes**: A016, A017; M010; V010.
  - **Implements**: F006, E001, E002, E003, E010
  - **Files affected**:
    - **W015**: `frontend/src/domain/board/board-geometry.ts` (modify)
    - **W016**: `frontend/src/domain/board/board-geometry.test.ts` (modify)
  - **Code quality**:
    - **Follows**: TY302, TY303, Y314
    - **Avoids**: Z400, Z401
  - **Dependencies**: P004, P009
  - **Validation**: U013, U014 —
    `npm --prefix frontend run test -- src/domain/board/board-geometry`

- [x] **P011-GEOMETRY-HIT-TEST-AND-ANCHORS**: pointer lookup, dice and cube.
  - **Purpose**: F007 and F008.
  - **What to do**: write U015 and U016; implement `hitTest` (L004), `diceAnchor` and
    `cubeAnchor`.
  - **Interface/contract notes**: A018, A019.
  - **Implements**: F007, F008, E004
  - **Files affected**:
    - **W015**: `frontend/src/domain/board/board-geometry.ts` (modify)
    - **W016**: `frontend/src/domain/board/board-geometry.test.ts` (modify)
  - **Code quality**:
    - **Follows**: TY106, TY400, TY605
    - **Avoids**: Z304
  - **Dependencies**: P005, P009
  - **Validation**: U015, U016 —
    `npm --prefix frontend run test -- src/domain/board/board-geometry`

- [x] **P012-GEOMETRY-ORIENTATION**: new geometries for a new orientation.
  - **Purpose**: F003 and N002.
  - **What to do**: write U017; implement `withOrientation` and `mirrored`.
  - **Interface/contract notes**: A007.
  - **Implements**: F003, N002
  - **Files affected**:
    - **W015**: `frontend/src/domain/board/board-geometry.ts` (modify)
    - **W016**: `frontend/src/domain/board/board-geometry.test.ts` (modify)
  - **Code quality**:
    - **Follows**: TY300, TY303
    - **Avoids**: Z207
  - **Dependencies**: P009
  - **Validation**: U017 — `npm --prefix frontend run test -- src/domain/board`

### Work Package: Properties and public API

- [x] **P013-ARBITRARIES-AND-PROPERTIES**: fast-check properties for the board domain.
  - **Purpose**: S006 and Y414.
  - **What to do**: add the arbitraries (C008); write U020 to U026 for the geometry, U027 for
    pip counts and U028 for the parser round trip; fix anything they find.
  - **Implements**: S006, F006, F007, F009, F010, F012, T002
  - **Files affected**:
    - **W017**: `frontend/src/test/arbitraries/board.ts` (create)
    - **W018**: `frontend/src/domain/board/board-geometry.properties.test.ts` (create)
    - **W019**: `frontend/src/domain/board/board-position.properties.test.ts` (create)
  - **Code quality**:
    - **Follows**: Y412, Y414, TY602, TY603
    - **Avoids**: Z300, Z305
  - **Dependencies**: P007, P012
  - **Validation**: U020 to U028 — `npm --prefix frontend run test -- src/domain/board`

- [x] **P014-PUBLIC-API-AND-LAYOUT-INTEGRATION**: one entry point and the fixtures on the
  board.
  - **Purpose**: C006 and I002.
  - **What to do**: write I002 against the barrel; add `index.ts` with named re-exports
    only.
  - **Implements**: C006, S001, S002
  - **Files affected**:
    - **W020**: `frontend/src/domain/board/index.ts` (create)
    - **W021**: `frontend/src/domain/board/board-layout.integration.test.ts` (create)
  - **Code quality**:
    - **Follows**: TY201, TY202, TY203
    - **Avoids**: TZ201, TZ203
  - **Dependencies**: P007, P012
  - **Validation**: I002 — `npm --prefix frontend run test -- src/domain/board`

### Work Package: Documentation and validation

- [x] **P015-DOCUMENTATION**: TSDoc and the frontend README.
  - **Purpose**: N006 and the DoD's documentation item (Q012).
  - **What to do**: check that every export has TSDoc; add a "Board domain" section to
    `frontend/README.md` (geometry and proportions, orientation, positions and pips, the
    fixture stand-in and how to swap it, the coverage gate) and update the
    `test:coverage` row.
  - **Implements**: N006
  - **Files affected**:
    - **W022**: `frontend/README.md` (modify)
  - **Code quality**:
    - **Follows**: Y304, Y313
    - **Avoids**: stale documentation
  - **Dependencies**: P014
  - **Validation**: `npm --prefix frontend run format:check`

- [x] **P016-FINAL-VALIDATION**: everything green, gate included.
  - **Purpose**: S007, S008, I003.
  - **What to do**: run the commands of K005; confirm the gate fails when the threshold is
    raised above the measured coverage, then restore it.
  - **Implements**: S007, S008, I003
  - **Files affected**: none
  - **Code quality**:
    - **Follows**: Y416
    - **Avoids**: Z309
  - **Dependencies**: P001 to P015
  - **Validation**: K005

## 4. File Change Summary (W###)

- [x] **W001**: `frontend/package.json`
  - **Action**: Modify
  - **Purpose**: `fast-check` 4.11.0 as an exact dev dependency
  - **Related specs**: D001
  - **Modified in steps**: P001
- [x] **W002**: `frontend/package-lock.json`
  - **Action**: Modify
  - **Purpose**: lock `fast-check` and `pure-rand`
  - **Related specs**: D001
  - **Modified in steps**: P001
- [x] **W003**: `frontend/vite.config.ts`
  - **Action**: Modify
  - **Purpose**: coverage thresholds for `src/domain/**`
  - **Related specs**: F014, C009
  - **Modified in steps**: P002
- [x] **W004**: `frontend/src/domain/board/side.ts`
  - **Action**: Create
  - **Purpose**: `Side`, `SIDES`, `isSide`
  - **Related specs**: C001, M001, A001
  - **Modified in steps**: P003
- [x] **W005**: `frontend/src/domain/board/side.test.ts`
  - **Action**: Create
  - **Purpose**: U001
  - **Related specs**: C001
  - **Modified in steps**: P003
- [x] **W006**: `frontend/src/domain/board/board-position.ts`
  - **Action**: Create
  - **Purpose**: point numbers, positions, pip counts
  - **Related specs**: C002, M002, M003, A002 to A005
  - **Modified in steps**: P003, P004
- [x] **W007**: `frontend/src/domain/board/board-position.test.ts`
  - **Action**: Create
  - **Purpose**: U002 to U005
  - **Related specs**: C002
  - **Modified in steps**: P003, P004, P007
- [x] **W008**: `frontend/src/domain/board/dice-and-cube.ts`
  - **Action**: Create
  - **Purpose**: dice and cube state
  - **Related specs**: C003, M004, M005, A006
  - **Modified in steps**: P005
- [x] **W009**: `frontend/src/domain/board/dice-and-cube.test.ts`
  - **Action**: Create
  - **Purpose**: U006
  - **Related specs**: C003
  - **Modified in steps**: P005
- [x] **W010**: `frontend/src/domain/board/board-fixtures.ts`
  - **Action**: Create
  - **Purpose**: the fixture parser (format v1)
  - **Related specs**: C005, M011 to M013, A021
  - **Modified in steps**: P006
- [x] **W011**: `frontend/src/domain/board/board-fixtures.test.ts`
  - **Action**: Create
  - **Purpose**: U018, U019
  - **Related specs**: C005
  - **Modified in steps**: P006
- [x] **W012**: `frontend/src/test/fixtures/board-positions.json`
  - **Action**: Create
  - **Purpose**: the stand-in fixture set
  - **Related specs**: F013, T001
  - **Modified in steps**: P007
- [x] **W013**: `frontend/src/test/fixtures/board-fixtures.ts`
  - **Action**: Create
  - **Purpose**: load and parse the stand-in set for tests
  - **Related specs**: C007
  - **Modified in steps**: P007
- [x] **W014**: `frontend/src/domain/board/board-fixtures.integration.test.ts`
  - **Action**: Create
  - **Purpose**: I001
  - **Related specs**: S005, F013
  - **Modified in steps**: P007
- [x] **W015**: `frontend/src/domain/board/board-geometry.ts`
  - **Action**: Create
  - **Purpose**: `BoardGeometry` and its types
  - **Related specs**: C004, A007 to A020, L001 to L005, M006 to M010
  - **Modified in steps**: P008 to P012
- [x] **W016**: `frontend/src/domain/board/board-geometry.test.ts`
  - **Action**: Create
  - **Purpose**: U007 to U017
  - **Related specs**: C004
  - **Modified in steps**: P008 to P012
- [x] **W017**: `frontend/src/test/arbitraries/board.ts`
  - **Action**: Create
  - **Purpose**: fast-check arbitraries
  - **Related specs**: C008, T002
  - **Modified in steps**: P013
- [x] **W018**: `frontend/src/domain/board/board-geometry.properties.test.ts`
  - **Action**: Create
  - **Purpose**: U020 to U026
  - **Related specs**: S006
  - **Modified in steps**: P013
- [x] **W019**: `frontend/src/domain/board/board-position.properties.test.ts`
  - **Action**: Create
  - **Purpose**: U027 (U028 moved to W029, next to the parser)
  - **Related specs**: F010
  - **Modified in steps**: P013
- [x] **W020**: `frontend/src/domain/board/index.ts`
  - **Action**: Create
  - **Purpose**: the board package's public API
  - **Related specs**: C006
  - **Modified in steps**: P014
- [x] **W021**: `frontend/src/domain/board/board-layout.integration.test.ts`
  - **Action**: Create
  - **Purpose**: I002
  - **Related specs**: S001, S002
  - **Modified in steps**: P014
- [x] **W022**: `frontend/README.md`
  - **Action**: Modify
  - **Purpose**: the "Board domain" section and the coverage script
  - **Related specs**: N006, Q012
  - **Modified in steps**: P015
- [x] **W023**: `.knowledge/artifacts/tickets/BG-14/spec.md`
  - **Action**: Create
  - **Purpose**: the ticket spec
  - **Related specs**: all
  - **Modified in steps**: before P001
- [x] **W024**: `.knowledge/artifacts/tickets/BG-14/plan.md`
  - **Action**: Create
  - **Purpose**: this plan and its log
  - **Related specs**: all
  - **Modified in steps**: every step
- [x] **W025**: `frontend/src/domain/board/describe-value.ts` (added during P004)
  - **Action**: Create
  - **Purpose**: internal helper that describes a faulty value in validation messages
  - **Related specs**: C002, C005
  - **Modified in steps**: P004
- [x] **W026**: `frontend/src/domain/board/describe-value.test.ts` (added during P004)
  - **Action**: Create
  - **Purpose**: one parametrised test per kind of value
  - **Related specs**: C002, C005
  - **Modified in steps**: P004
- [x] **W027**: `frontend/src/test/builders/board.ts` (added during P004)
  - **Action**: Create
  - **Purpose**: test builders: sparse counts to 26 counts, `positionOf`, `OPENING_COUNTS`
  - **Related specs**: Y412
  - **Modified in steps**: P004
- [x] **W028**: `frontend/src/test/geometry.ts` (added during P008)
  - **Action**: Create
  - **Purpose**: geometry test helpers: rounding, containment, overlap, mirroring,
    scaling and close-equality assertions
  - **Related specs**: Y412, R004
  - **Modified in steps**: P008, P013
- [x] **W029**: `frontend/src/domain/board/board-fixtures.properties.test.ts` (added
  during P013)
  - **Action**: Create
  - **Purpose**: U028, next to the parser it tests
  - **Related specs**: F012
  - **Modified in steps**: P013

## 5. Integration Points (G###) (Optional)

- **G001-FIXTURES-TO-GEOMETRY**: positions parsed from fixtures are laid out by the geometry.
  - **Connects**: C005, C007 → C004
  - **Contract**: A017, A021
  - **Implemented in**: P007, P010, P014
- **G002-GEOMETRY-TO-BOARD-UI**: BG-15 draws the SVG and places the overlay from one
  geometry.
  - **Connects**: C004 → BG-15
  - **Contract**: A007 to A020
  - **Implemented in**: P008 to P014 (consumed in BG-15)

## 6. Testing Checkpoints (K###)

- [x] **K001-POSITION-MODEL**: the position model is green.
  - **After step**: P005
  - **Run**: `npm --prefix frontend run test`, `npm --prefix frontend run typecheck`,
    `npm --prefix frontend run lint`
  - **Validates**: U001 to U006
- [x] **K002-FIXTURES**: the parser and the stand-in set are green.
  - **After step**: P007
  - **Run**: the K001 commands
  - **Validates**: U018, U019, I001
- [x] **K003-GEOMETRY**: the geometry is green.
  - **After step**: P012
  - **Run**: the K001 commands
  - **Validates**: U007 to U017
- [x] **K004-PROPERTIES-AND-API**: properties and integration are green.
  - **After step**: P014
  - **Run**: the K001 commands and `npm --prefix frontend run test:coverage`
  - **Validates**: U020 to U028, I002, S006
- [x] **K005-FULL-VALIDATION**: everything the ticket and the repository ask for.
  - **After step**: P016
  - **Run**: `npm --prefix frontend run lint`, `format:check`, `typecheck`, `test`,
    `test:coverage`, `build`; `make lint-frontend typecheck-frontend test-frontend`
  - **Validates**: S007, S008, I003

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-14-board-geometry`.

- [x] **X001-SPEC-AND-PLAN**: the ticket's spec and plan (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P016
  - **Includes files**: W023, W024
  - **Message template**: `docs: add the BG-14 spec and plan (BG-14)`
- [x] **X002-TOOLING**: fast-check and the coverage gate (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P002
  - **Includes files**: W001, W002, W003
  - **Message template**: `build: add fast-check and a 95% coverage gate for src/domain (BG-14)`
- [x] **X003-POSITION-MODEL**: sides, point numbers, positions, pips, dice and cube (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P005
  - **Includes files**: W004 to W009, W025 to W027
  - **Message template**: `feat: add the board position model with display pip counts (BG-14)`
- [x] **X004-FIXTURES**: the fixture parser and the stand-in set (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P007
  - **Includes files**: W010 to W014
  - **Message template**: `feat: parse board fixtures and add a stand-in fixture set (BG-14)`
- [x] **X005-GEOMETRY**: `BoardGeometry`, the barrel and the layout integration test
  (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P014
  - **Includes files**: W015, W016, W020, W021, W028
  - **Message template**: `feat: add BoardGeometry measured in checker diameters (BG-14)`
- [x] **X006-PROPERTIES**: arbitraries and fast-check properties (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P014 (after X005: the arbitraries build geometries)
  - **Includes files**: W017, W018, W019, W029
  - **Message template**: `test: add fast-check properties for the board domain (BG-14)`
- [x] **X007-README**: the frontend README (squashed into the single BG-14 commit, as the user chose)
  - **After step**: P015
  - **Includes files**: W022
  - **Message template**: `docs: document the board domain in the frontend README (BG-14)`

## 8. Final Validation & Acceptance

- Functional validation: F001 to F014 (U001 to U028, I001, I002)
- Non-functional validation: N001 (lint boundaries), N002 and N003 (U017, type checks,
  lint), N004 (code review against Q010), N005 (suite time), N006 (P015)
- Edge cases: E001 to E010 (U002, U003, U004, U007, U008, U012, U013, U015, U018)
- Manual testing steps: none (no UI in this ticket)
- Acceptance criteria: S001 to S008 (K005)

## 9. Rollback Plan

- Safe stop points: X002 to X007, once committed.
- Revert procedure: nothing outside `frontend/` and this ticket folder changes, and nothing
  imports the new code yet; reverting the commits (or discarding the uncommitted changes)
  restores the previous state. `npm ci --prefix frontend` then drops fast-check.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- No requirement was dropped: F001 to F014, N001 to N006, E001 to E010 and S001 to S008
  are all implemented and tested.
- **U008** (24 px at 390 px) is tested in P009, not P008: it needs `pointRect`, which
  arrives in P009.
- **U005**'s fixture cases (hand-computed pip counts of the stand-in set) live in the
  integration test W014, next to the other fixture checks, not in W007.
- **U028** lives in `board-fixtures.properties.test.ts` (W029), next to the parser.
- Wiring the gate into `make test-frontend` or CI (Q011) and the Sphinx frontend page
  (Q012) stay open for the owner, as the spec says.

## Lessons Learned

- typescript-eslint's `strict-type-checked` rejects numbers in template literals: wrap
  them in `String()`.
- An assertion function (`asserts input is BoardPosition`) brands validated data without
  a cast and without an unreachable branch, which keeps branch coverage honest.
- Vitest 5's text coverage report hides fully covered files; the `json-summary` reporter
  gives per-file numbers.
- Prettier re-pads a whole Markdown table when its widest cell changes; keep edited cells
  within the existing column width to keep the diff small.
- Properties that pass on the first run still need a mutation check: disabling stack
  compression made 2 properties fail, and breaking the mirror made 6 fail.

## Key Decisions and Deviations From Plan

- **Base commit.** The worktree was created from `main` (`4994abd`), which has no
  frontend, knowledge base or skills. Before any change, the new, empty branch
  `ft/BG-14-board-geometry` was re-pointed (`git switch -C`) to `85f2155`, the head of
  `conf/BG-1-foundations` and the commit the main checkout's `ft/BG-7-engine-value-objects`
  is on. No commit was made.
- **Names.** Functions start with a verb (Y301): `toPointNumber`, `toOtherSidePoint`,
  `createBoardPosition`, `findPositionIssue`, `countCheckers`, `countPips`, `toCubeValue`,
  `centerOf`. The spec's A### entries were updated to match.
- **Extra files** W025 to W029 (a message helper shared by two validators, test builders,
  geometry test helpers, and the parser's property test), listed in section 4.
- **Probe files.** A toolchain check (does TypeScript 6 resolve a JSON import from
  `src/test`, and does the boundaries plugin accept it?) left
  `frontend/src/test/probe.ts` and `frontend/src/test/probe.json`. Deleting untracked files
  needs approval (`AGENTS.md`) and the deletion was refused, so they are still there; they
  pass every check, belong to no commit, and should be deleted before committing.
- **Proportions.** The tray and the cube rail are 1.2 D instead of 1.3 D (spec Q001), so the
  board is 16.2 D wide and keeps 24.07 px points at 390 px.

## Validation Results

- **Per step:** each P### step ran red first (missing module or method), then green;
  lint and `tsc -b` after each step; K001 (101 tests), K002 (161), K003 (271), K004 (326,
  coverage).
- **K005, from the worktree root, all exit 0:** `npm --prefix frontend run lint`,
  `format:check`, `typecheck`, `test` (12 files, 326 tests, about 1.4 s), `test:coverage`,
  `build`; `make lint-frontend typecheck-frontend test-frontend`.
- **Coverage:** every file of `src/domain` at 100% lines, branches, functions and
  statements; whole frontend 99.66% statements and 99.4% branches (the React Compiler
  output of `App.tsx`).
- **I003, the gate bites:** with the domain function threshold temporarily at 100 and one
  untested domain function added, `npm run test:coverage` exited 1 with
  `Coverage for functions (98.87%) does not meet "src/domain/**" threshold (100%)`; both
  edits were reverted.
- **Mutation checks:** no stack compression made 2 properties fail; no mirroring made 6
  fail; both reverted, suite green again.
- **Extra:** `uv sync --locked` and `make check` (backend, frontend, context validation)
  pass in the worktree.
