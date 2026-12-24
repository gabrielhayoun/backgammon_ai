# Implementation Plan: Dev playground with visual baselines and accessibility scans

**File:** `.knowledge/artifacts/tickets/BG-17/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-17/spec.md`
**Task ID:** BG-17
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Completed (uncommitted; the commit points are squashed into a single BG-17
commit after review)

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; nothing is committed
**Last Updated:** 2026-12-24
**Completed Steps:** 16 / 16

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `test/BG-17-playground-visual-baselines`, created from `main` at `26cd069` (BG-15
  merged).
- `npm ci --prefix frontend` and `uv sync`, from the public registries.
- `@playwright/test` 1.65.2 and `@axe-core/playwright` 4.14.1, added exactly with
  `npm install --save-exact --save-dev --min-release-age=14`; the lockfile diff only adds
  them, `playwright` and `playwright-core` (spec D004).
- Playwright's browsers for macOS in the user cache
  (`npx --prefix frontend playwright install chromium firefox webkit`).
- Docker Desktop running; `mcr.microsoft.com/playwright:v1.65.2-noble` pulled for
  `linux/amd64`, which runs under emulation on this Apple Silicon Mac. Docker commands
  never mount host paths, never run privileged and never delete images or containers.
- Scratch work (screenshots) stays in the session's scratch directory, never in the
  repository.

**Open questions (from spec Q###)**
- All decided in the spec. Q002 (the `dev` and `fixtures` folders), Q006 (port 3100),
  Q008 (the baseline matrix), Q011 (the amd64 image) and Q012 (the threshold) need the
  owner's confirmation.

**Risks (from spec R###)**
- **R001-ARCHITECTURE-DRIFT**: same image and platform as CI; measured in P013.
- **R002-DEV-SERVER-RELOADS**: `optimizeDeps.entries` (P006).
- **R003-PLAYWRIGHT-UPGRADES**: the image tag follows the pin (P012); documented (P014).
- **R004-TARGET-SIZE**: board widths (P006), I005 (P009), axe (P010).
- **R005-REPOSITORY-GROWTH**: the matrix and CSS-scale shots (P011); size measured (P013).
- **R006-AXE-INCOMPLETE**: text on `ui.surface` (P006).
- **R007-EMULATION-SPEED**: measured in P013.

## 1. Implementation Strategy

- **The page first, test first (Y415).** Move the fixtures out of `src/test` and teach the
  lint the two new folders; write the build guard's tests, then the guard; write the
  selection's tests, then the parser; write the page's tests, then the page and its HTML
  entry; prove the production build is clean.
- **Then the browser suite, spec before support.** Configuration and support modules; the
  functional specs, then axe, then the visual specs and the inventory, each run natively
  as it lands (the visual ones are skipped there).
- **Then the Linux image.** Dockerfile, ignore file and make targets; generate the
  baselines with `make e2e-update`; run `make e2e-docker` twice and compare.
- **Last, the documents and the full validation.**
- **Constraints.** ADR-002 (production layering unchanged), ADR-007 and ADR-008 (the board
  and themes as they are), the frontend rules, `AGENTS.md` (no CI workflow change: BG-18).
- **No commits.** Everything stays uncommitted on `test/BG-17-playground-visual-baselines`;
  the commit points below are squashed into a single BG-17 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-17/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md`
  (BG-17; BG-18 runs the suite) and `EPIC-02-PLAYABLE-SLICE.md` (BG-30 extends it)
- Blueprint: Component 10 (Frontend SPA), Component 11 (Tooling, CI, Containers and Docs),
  Risk 10
- PRD: FR-412, SM-04, UAT-03
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-007-svg-board-html-overlay.md`,
  `ADR-008-theme-system.md`
- Specs it builds on: `.knowledge/artifacts/tickets/BG-14/spec.md` (Q008, fixture location),
  `.knowledge/artifacts/tickets/BG-15/spec.md` (E011, Q012), `.knowledge/artifacts/tickets/BG-16/spec.md`
  (Q008, Q009)
- Similar code: `frontend/src/app/App.tsx` (page layout on phones, the system preset),
  `frontend/src/main.tsx` (mounting), `frontend/src/test/fixtures/` (the loaders)

## 2. Requirements Traceability

- **F001-DEV-ONLY-PAGE**: P006
- **F002-URL-SELECTION**: P005
- **F003-EVERY-FIXTURE-IN-EVERY-PRESET**: P005 (catalogue), P006
- **F004-SELECTION-FORM**: P006
- **F005-PAGE-THEME**: P006
- **F006-BOARD-SIZE**: P006, P009 (I005)
- **F007-FIXTURES-FOR-TESTS-AND-DEV**: P003
- **F008-BUILD-GUARD**: P004, P007
- **F009-PLAYWRIGHT-CONFIG**: P008
- **F010-VISUAL-SPECS**: P011, P013
- **F011-AXE-SPEC**: P010
- **F012-FUNCTIONAL-SPECS**: P009
- **F013-BASELINE-INVENTORY**: P011
- **F014-LINUX-IMAGE**: P012
- **F015-MAKE-TARGETS**: P012
- **F016-TOOLING**: P004, P006, P008
- **F017-DOCUMENTATION**: P014
- **N001** to **N008**: P003 to P013 (reviewed at each checkpoint), P016
- **E001** to **E012**: U-tests in P005, P006; I-tests in P009 to P011; E009 and E010 by
  design (P008, P012)
- **S001** to **S008**: K001 to K005
- **Deferred**: the CI workflow (BG-18); games in browsers (BG-30); a router (BG-26)

## 2b. Testing Strategy (High-Level)

- Vitest first for everything that runs in the page or the build: the selection parser
  (example tables, TY605), the page (role and name queries, TY740), the guard's pure
  check (U010), the moved loaders (U011).
- Playwright specs are the tests of this ticket's browser work: each lands before or with
  the support code it needs and runs natively at once; the visual specs run in the image
  (P013).
- Checkpoints: K001 after the fixture move, K002 after the page and the guard, K003 after
  the native suite, K004 after the image runs, K005 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-INSTALL**: create the branch and install
  - **Purpose**: a branch on `main` with BG-15 and BG-16, the two new packages, browsers
    and the image
  - **What to do**: `git switch -c test/BG-17-playground-visual-baselines`; `npm ci`; `uv
    sync`; add the two packages (D004); install the browsers; pull the image (D005)
  - **Implements**: D004, D005
  - **Files affected**: **W003**, **W004**
  - **Code quality**: **Follows**: `AGENTS.md` (branch naming, public registries, exact pins)
  - **Dependencies**: none
  - **Validation**: `git log --oneline -2` shows BG-15's merge on top; the frontend suite
    passes before any change (1,131 tests in 41 files); `npx playwright --version` is
    1.65.2

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`, `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Fixtures, guard and playground

- [x] **P003-MOVE-FIXTURES**: the fixtures leave `src/test`
  - **Purpose**: a home both tests and dev pages may import (Q002)
  - **What to do**: `git mv` the stand-in file, both loaders and the golden test to
    `src/fixtures/`; shorten the golden glob path by one level; update the five test
    importers; add the `fixtures` element and its policies to `eslint.config.js` (test
    files and test utilities may import it; it may import `domain`)
  - **Interface/contract notes**: A003 unchanged
  - **Implements**: F007, C005, Q002
  - **Files affected**: **W005** to **W014**
  - **Code quality**: **Follows**: TY204, Z308; **Avoids**: TZ200
  - **Dependencies**: P002
  - **Validation**: U011; K001

- [x] **P004-BUILD-GUARD**: the production build refuses dev-only code
  - **Purpose**: S002's proof (Q003)
  - **What to do**: write `dev-only-guard.test.ts` (U010) first; then `findDevOnlyOutput`
    and `devOnlyGuard`; add the plugin to `vite.config.ts`, the folder to
    `tsconfig.node.json`, and its tests to the Vitest include
  - **Interface/contract notes**: A004; `DEV_ONLY_PATHS` = `src/dev/`, `src/fixtures/`,
    `../contracts/fixtures/` (L004)
  - **Implements**: F008, F016, C006, L004
  - **Files affected**: **W015** to **W018**
  - **Code quality**: **Follows**: TY101, TY302, Y300; **Avoids**: Z109
  - **Dependencies**: P003
  - **Validation**: U010; `npm --prefix frontend run test -- vite-plugins`

- [x] **P005-SELECTION**: the catalogue and the URL parser
  - **Purpose**: F002 as a pure, tested function
  - **What to do**: write `playground-selection.test.ts` (U001 to U004) first; then
    `playground-selection.ts`
  - **Interface/contract notes**: A001; M001, M003; L001; notices of E001 to E003
  - **Implements**: F002, F003 (catalogue), C003, M001, M003, V001, L001, Q004, E001 to
    E004
  - **Files affected**: **W019**, **W020**
  - **Code quality**: **Follows**: TY105, TY106, TY300, TY302, TY405, TY605; **Avoids**:
    TZ102, TZ103
  - **Dependencies**: P003
  - **Validation**: U001 to U004;
    `npm --prefix frontend run test -- src/dev`

- [x] **P006-PLAYGROUND-PAGE**: the page, its entry and its HTML
  - **Purpose**: S001
  - **What to do**: write `Playground.test.tsx` (U005 to U009) first; then
    `Playground.tsx`, `main.tsx` and `frontend/dev/playground.html`; add the `dev` element
    and its policy to `eslint.config.js`; in `vite.config.ts`, allow the dev server to
    read `../contracts/fixtures` and list both pages in `optimizeDeps.entries`
  - **Interface/contract notes**: A002; board label `<id> in <preset name>`; boards
    `w-full max-w-[405px]`, no side padding on phones (Q005); text on `ui.surface`
  - **Implements**: F001, F003 to F006, F016, C001, C002, C004, Q001, Q005, E005, E012
  - **Files affected**: **W014**, **W017**, **W021** to **W024**
  - **Code quality**: **Follows**: TY700, TY702, TY705, TY706, TY713, TY720, TY722,
    TY740; **Avoids**: TZ400, TZ410, TZ420
  - **Dependencies**: P004, P005
  - **Validation**: U005 to U009; `npm --prefix frontend run lint`; `npm run dev` and open
    `/dev/playground`

- [x] **P007-PRODUCTION-BUILD-PROOF**: the build is clean, and a leak fails it
  - **Purpose**: S002 shown on the real build (I008)
  - **What to do**: `npm --prefix frontend run build`; list `dist/` (one HTML page) and
    search it for the playground's heading and a golden id; import the playground from
    `src/main.tsx` for one build, check that it fails naming the module, restore the file
  - **Implements**: S002, I008, Q003
  - **Files affected**: none (the deliberate leak is reverted)
  - **Dependencies**: P006
  - **Validation**: K002

### Work Package: Browser suite

- [x] **P008-PLAYWRIGHT-SET-UP**: configuration, types, lint and support
  - **Purpose**: F009 and the tooling of F016
  - **What to do**: `playwright.config.ts` (Q006, Q007, Q009, Q010, Q017; the
    `*-fixtures.spec.ts` specs on Chromium only); `tsconfig.e2e.json` and its reference;
    `npm run e2e`; ESLint ignores `playwright-report` and `test-results`;
    `e2e/support/fixtures.ts` (Q015) and `e2e/support/playground.ts`
  - **Implements**: F009, F016, C007, C008 (part), Q006, Q007, Q015, E009
  - **Files affected**: **W003**, **W014**, **W025** to **W029**
  - **Code quality**: **Follows**: TY100, Y412; **Avoids**: Z301
  - **Dependencies**: P006
  - **Validation**: `npm --prefix frontend run typecheck`; `lint`;
    `npx --prefix frontend playwright test --list`

- [x] **P009-FUNCTIONAL-SPECS**: the playground in real browsers
  - **Purpose**: S001 and F012 on all four engines
  - **What to do**: `e2e/playground.spec.ts` (I004 to I006, every profile) and
    `e2e/playground-fixtures.spec.ts` (the 66-fixture list, Chromium); `expectBoards`
    asserts names board by board (Q018)
  - **Implements**: F012, F006, E001, E011, Q018
  - **Files affected**: **W029**, **W032**, **W049**
  - **Code quality**: **Follows**: Y406, Y410, TY603, TY740; **Avoids**: Z301, Z302
  - **Dependencies**: P008
  - **Validation**: `make e2e` (the new tests pass on the four profiles)

- [x] **P010-AXE-SPEC**: every preset scanned
  - **Purpose**: S005
  - **What to do**: `e2e/support/axe.ts` (default rules plus `target-size`);
    `e2e/accessibility.spec.ts` (drawing cases per preset and the default page, every
    profile) and `e2e/accessibility-fixtures.spec.ts` (every fixture per preset,
    Chromium) (I003, Q013); fix what axe finds in the page, or in a preset while keeping
    BG-16's contrast tests green, and record it
  - **Implements**: F011, N004, Q013, R004, R006
  - **Files affected**: **W033**, **W047**, **W048** (and the page or a preset if axe finds
    something)
  - **Code quality**: **Follows**: TY720, TY722, TY603
  - **Dependencies**: P009
  - **Validation**: `make e2e`

- [x] **P011-VISUAL-SPECS**: the matrix, the screenshots and the inventory
  - **Purpose**: S004's tests (baselines come in P013)
  - **What to do**: `e2e/support/visual-matrix.ts` (L002, V002), `e2e/support/visual.ts`
    (L003, Q009, Q010), `visual-presets.spec.ts` (I001), `visual-fixtures.spec.ts` (I002),
    `baselines.spec.ts` (I007, Q014)
  - **Implements**: F010, F013, M002, M004, Q008 to Q010, Q014, E006 to E008
  - **Files affected**: **W030**, **W031**, **W034** to **W036**
  - **Code quality**: **Follows**: Y404, Y410, Y412, TY603; **Avoids**: Z301, Z305
  - **Dependencies**: P008
  - **Validation**: K003 (`make e2e`: visual tests skipped with the message; the inventory
    test fails until P013, as expected)

### Work Package: Linux image and baselines

- [x] **P012-IMAGE-AND-TARGETS**: the Dockerfile, its ignore file and the make targets
  - **Purpose**: F014, F015
  - **What to do**: `frontend/e2e/Dockerfile` and `Dockerfile.dockerignore` (Q011);
    `make e2e`, `e2e-image`, `e2e-docker`, `e2e-update` (L005) with help texts
  - **Implements**: F014, F015, C010, C011, N007, Q011, E010
  - **Files affected**: **W037**, **W038**, **W040**
  - **Code quality**: **Follows**: Y300 (one place for the version: `package.json`)
  - **Dependencies**: P011
  - **Validation**: `make e2e-image` (context size checked in the build output)

- [x] **P013-BASELINES**: generate, measure and confirm the baselines
  - **Purpose**: S004, N002, N003
  - **What to do**: `make e2e-update`; count and measure the PNGs; look at a sample;
    `make e2e-docker` twice in a row; confirm two runs give identical pixels (Q012)
  - **Implements**: S004, N002, N003, Q012, R001, R007
  - **Files affected**: **W039**
  - **Dependencies**: P012
  - **Validation**: K004

### Work Package: Documentation and close-out

- [x] **P014-DOCUMENTATION**: how to run the suite and update the baselines
  - **Purpose**: S007
  - **What to do**: `frontend/README.md` (stack, scripts, layering table, fixtures,
    playground, browser suite and baselines); the daily-workflow page (targets, a section
    on the browser suite) and the setup page (browsers, Docker from M1), following
    `.claude/rules/knowledge-docs.md`; `AGENTS.md` (Playwright row, Docker, port 3100,
    Quick Reference); `.claude/rules/frontend.md` (dev and fixtures folders, e2e)
  - **Implements**: F017, S007
  - **Files affected**: **W042** to **W046**, **W050**
  - **Code quality**: **Follows**: Y304
  - **Dependencies**: P013
  - **Validation**: `make docs`; `npm --prefix frontend run format:check`

- [x] **P015-LOOK-AT-THE-PLAYGROUND**: screenshots for the reviewer
  - **Purpose**: the manual test of the ticket, recorded
  - **What to do**: 2 or 3 screenshots of the playground (desktop, all presets; phone, one
    preset; one fixture mirrored) saved in the session's scratch directory
  - **Implements**: S001
  - **Files affected**: none
  - **Dependencies**: P013
  - **Validation**: the screenshots show the page as designed

- [x] **P016-FULL-VALIDATION**: everything green, results recorded
  - **Purpose**: S008
  - **What to do**: run K005; fill in the implementation log
  - **Implements**: S008
  - **Files affected**: **W002**
  - **Dependencies**: P001 to P015
  - **Validation**: K005

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-17/spec.md` (create; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-17/plan.md` (create; P002, P016)
- [x] **W003**: `frontend/package.json` (modify; the two packages, `e2e` script; P001, P008)
- [x] **W004**: `frontend/package-lock.json` (modify; P001)
- [x] **W005**: `frontend/src/fixtures/board-positions.json` (move from `src/test/fixtures/`; P003)
- [x] **W006**: `frontend/src/fixtures/board-fixtures.ts` (move; P003)
- [x] **W007**: `frontend/src/fixtures/golden-fixtures.ts` (move; glob path; P003)
- [x] **W008**: `frontend/src/fixtures/golden-fixtures.test.ts` (move; P003)
- [x] **W009**: `frontend/src/domain/board/board-fixtures.integration.test.ts` (modify; import; P003)
- [x] **W010**: `frontend/src/domain/board/board-layout.integration.test.ts` (modify; import; P003)
- [x] **W011**: `frontend/src/shared/board/Board.test.tsx` (modify; import; P003)
- [x] **W012**: `frontend/src/shared/board/Board.drawing.test.tsx` (modify; import; P003)
- [x] **W013**: `frontend/src/shared/board/board.integration.test.tsx` (modify; imports; P003)
- [x] **W014**: `frontend/eslint.config.js` (modify; `fixtures` and `dev` elements, ignores;
  P003, P006, P008)
- [x] **W015**: `frontend/vite-plugins/dev-only-guard.ts` (create; C006; P004)
- [x] **W016**: `frontend/vite-plugins/dev-only-guard.test.ts` (create; U010; P004)
- [x] **W017**: `frontend/vite.config.ts` (modify; guard, Vitest include, `fs.allow`,
  `optimizeDeps.entries`; P004, P006)
- [x] **W018**: `frontend/tsconfig.node.json` (modify; the plugin folder; P004)
- [x] **W019**: `frontend/src/dev/playground/playground-selection.ts` (create; C003; P005)
- [x] **W020**: `frontend/src/dev/playground/playground-selection.test.ts` (create; U001 to
  U004; P005)
- [x] **W021**: `frontend/src/dev/playground/Playground.tsx` (create; C004; P006)
- [x] **W022**: `frontend/src/dev/playground/Playground.test.tsx` (create; U005 to U009; P006)
- [x] **W023**: `frontend/src/dev/playground/main.tsx` (create; C002; P006)
- [x] **W024**: `frontend/dev/playground.html` (create; C001; P006)
- [x] **W025**: `frontend/playwright.config.ts` (create; C007; P008)
- [x] **W026**: `frontend/tsconfig.e2e.json` (create; P008)
- [x] **W027**: `frontend/tsconfig.json` (modify; reference; P008)
- [x] **W028**: `frontend/e2e/support/fixtures.ts` (create; Q015; P008)
- [x] **W029**: `frontend/e2e/support/playground.ts` (create; P008)
- [x] **W030**: `frontend/e2e/support/visual-matrix.ts` (create; L002; P011)
- [x] **W031**: `frontend/e2e/support/visual.ts` (create; L003; P011)
- [x] **W032**: `frontend/e2e/playground.spec.ts` (create; I004 to I006; P009)
- [x] **W033**: `frontend/e2e/accessibility.spec.ts` (create; I003; P010)
- [x] **W034**: `frontend/e2e/visual-presets.spec.ts` (create; I001; P011)
- [x] **W035**: `frontend/e2e/visual-fixtures.spec.ts` (create; I002; P011)
- [x] **W036**: `frontend/e2e/baselines.spec.ts` (create; I007; P011)
- [x] **W037**: `frontend/e2e/Dockerfile` (create; C010; P012)
- [x] **W038**: `frontend/e2e/Dockerfile.dockerignore` (create; C010; P012)
- [x] **W039**: `frontend/e2e/__screenshots__/` (create; the baselines; P013)
- [x] **W040**: `Makefile` (modify; e2e targets; P012)
- [x] **W041**: `frontend/.gitignore` (check; `playwright-report` and `test-results` are
  already ignored; P008)
- [x] **W042**: `frontend/README.md` (modify; P014)
- [x] **W043**: `.knowledge/00-getting-started/03-daily-workflow.md` (modify; P014)
- [x] **W044**: `.knowledge/00-getting-started/01-setup.md` (modify; P014)
- [x] **W045**: `AGENTS.md` (modify; P014)
- [x] **W046**: `.claude/rules/frontend.md` (modify; P014)
- [x] **W047**: `frontend/e2e/support/axe.ts` (create; how the suite runs axe; P010)
- [x] **W048**: `frontend/e2e/accessibility-fixtures.spec.ts` (create; I003 on Chromium;
  P010)
- [x] **W049**: `frontend/e2e/playground-fixtures.spec.ts` (create; I004's full list on
  Chromium; P009)
- [x] **W050**: `.knowledge/00-getting-started/index.md` (modify; the daily-workflow
  description; P014)
- [x] **W051**: `frontend/src/dev/playground/PlaygroundForm.tsx` (create; C013, split from
  W021; P006)
- [x] **W052**: `frontend/src/dev/playground/PlaygroundForm.test.tsx` (create; U006, split
  from W022; P006)

## 5. Integration Points (G###) (Optional)

- **G001-BOARD-AND-THEMES-TO-PLAYGROUND**: the page renders BG-15's `Board` inside BG-16's
  `ThemeProvider`, one per board, with a distinct `label`. **Contract**: BG-15 A001,
  BG-16 A015. **Implemented in**: P006.
- **G002-PLAYGROUND-TO-BROWSER-SUITE**: the specs open the page's URLs and find boards by
  their labels. **Contract**: A001 (`boardLabel`), M003. **Implemented in**: P008 to P011.
- **G003-SUITE-TO-CI** (BG-18): `make e2e-docker` runs everything in the image and leaves
  `frontend/playwright-report` and `frontend/test-results` for upload; `make e2e-image`
  builds the image alone. **Implemented in**: P012.
- **G004-SUITE-TO-GAME-TESTS** (BG-30): new specs in `frontend/e2e/` reuse the projects, the
  determinism settings and the image; a second `webServer` entry starts the API.
  **Implemented in**: P008, P012.

## 6. Testing Checkpoints (K###)

- [x] **K001-FIXTURES-MOVED**: nothing broke when the fixtures moved
  - **After step**: P003
  - **Run**: `npm --prefix frontend run test:coverage`; `lint`; `typecheck`
  - **Validates**: U011; F007
- [x] **K002-PLAYGROUND-AND-GUARD**: the page works and the build stays clean
  - **After step**: P007
  - **Run**: `npm --prefix frontend run test:coverage`; `lint`; `typecheck`; `build`
  - **Validates**: U001 to U010, I008; S001, S002
- [x] **K003-NATIVE-SUITE**: the browser suite on this machine
  - **After step**: P011
  - **Run**: `make e2e`
  - **Validates**: I003 to I006 on four profiles; the visual tests skip with Q010's message
- [x] **K004-LINUX-SUITE**: the whole suite in the image, twice
  - **After step**: P013
  - **Run**: `make e2e-docker`, twice in a row
  - **Validates**: I001 to I007; S003, S004, S005, N002
- [x] **K005-FULL-VALIDATION**: everything CI runs, and more
  - **After step**: P016
  - **Run**: `npm --prefix frontend run lint`, `format:check`, `typecheck`,
    `test:coverage`, `build`; `make check`; `make docs`; `make e2e`; `make e2e-docker`;
    `uv run pre-commit run --files <every created or changed file>`
  - **Validates**: S008

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`test/BG-17-playground-visual-baselines`, and the commit points below are squashed into a
single BG-17 commit after review.

- [ ] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-17 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-17 spec and plan (BG-17)`
- [ ] **X002-PLAYGROUND**: the fixtures' new home, the build guard and the playground
  (squashed into a single BG-17 commit after review)
  - **After step**: P007
  - **Includes files**: W005 to W024, W051, W052
  - **Message template**: `feat(frontend): add the dev-only board playground (BG-17)`
- [ ] **X003-BROWSER-SUITE**: Playwright, the specs, the image and the baselines (squashed
  into a single BG-17 commit after review)
  - **After step**: P013
  - **Includes files**: W003, W004, W025 to W041, W047 to W049
  - **Message template**: `test(frontend): add Playwright visual baselines and axe scans (BG-17)`
- [ ] **X004-DOCUMENTATION**: the documents (squashed into a single BG-17 commit after
  review)
  - **After step**: P014
  - **Includes files**: W042 to W046, W050
  - **Message template**: `docs: document the browser suite and its baselines (BG-17)`

Suggested message for the single commit:
`test(frontend): add the board playground with visual baselines and axe scans (BG-17)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F017 (K001 to K004)
- Non-functional validation: N001 to N008 (K002 to K005, review)
- Edge cases: E001 to E012 (U-tests and I-tests in P005, P006, P009 to P011)
- Manual testing: `make dev`, open <http://localhost:3000/dev/playground>; pick fixtures and
  presets, `All fixtures` and `All presets`, Black at the bottom; check at phone and
  desktop widths
- Acceptance criteria: S001 to S008

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-17 changes on the branch
  (and move the fixtures back with `git mv`); after the squash commit, revert that single
  commit. The local image `backgammon-ai-e2e:<version>` can stay or be removed by the
  owner.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **axe scope split (Q013).** The spec first scanned the 66-board page on every profile. In
  the image, under amd64 emulation, those pages timed out or crashed the browsers, so the
  every-profile scans use the five drawing cases (every kind of board element) and the
  66-board scans run on Chromium only. The playground gained the `drawing-cases` and
  `goldens` values of `fixture` for this, which its form offers too. Every fixture is
  still scanned in every preset, once.
- **Chromium-only specs by name.** Every spec that walks all fixtures is named
  `*-fixtures.spec.ts` and runs on Chromium only (`visual-fixtures`,
  `accessibility-fixtures`, `playground-fixtures`); the spec first routed one file.
- **`target-size` turned on (Q013).** axe's defaults leave WCAG 2.2's target-size rule off;
  the suite enables it, which checks FR-401's 24 px on every profile.
- **Q016 to Q019 added while implementing**: the TLS-intercepting proxy (the certificate as
  a build secret), four workers in the image, no `evaluateAll` on role locators, and one
  retry when `CI` is set.
- **The form became its own component** (`PlaygroundForm`, W051, W052): a form test that
  rendered all 396 boards to check a select's first value timed out under coverage.
- **Native Firefox does not start on this Mac (R008).** Playwright's Firefox 159 build
  (1.65.2) exits with "Could not find profile folder" on macOS 27.2.1, also when started by
  hand with a fresh profile, and outside the session's sandbox. `make e2e` therefore
  passes here on Chromium, WebKit and the iPhone profile, and every Firefox test runs in
  the image.

## Lessons Learned

- A phone layout bug only showed in a real mobile browser: the longest fixture id in a
  select widened a 390 px page to 405 px, which `mobile-safari`'s width test caught
  (fixed with `grid-cols-1` and `min-w-0`).
- Mobile WebKit widens its layout viewport to the content instead of scrolling it, so a
  width assertion is the way to catch overflow on phones.
- In Playwright's Firefox, `evaluateAll` on a locator found by role crashes the page; the
  same call on a CSS locator works (bisected with a throwaway spec piped into a container
  through standard input, never written to the repository).
- Under amd64 emulation in an 8 GB Docker VM, seven parallel browsers starve the VM; four
  run cleanly (peak 6.2 GB). Even then, WebKit sometimes never opens a context (once in
  about five full runs): one retry in CI absorbs it, and the report marks it flaky.
- On a network that intercepts TLS, `npm ci` in a container needs the proxy's root
  certificate; passing its content as a BuildKit secret keeps TLS verified and the image
  clean.
- Rendering in the image is fully deterministic: all 186 baselines rendered again an hour
  later were byte-identical.

## Key Decisions and Deviations From Plan

- **Group values of `fixture`** (`drawing-cases`, `goldens`), unit-tested (U002, U004)
  and offered by the form (U006), with a test that no fixture id equals `all` or a group
  key.
- **`expectBoards`** checks a page's boards, in order, with `toHaveAccessibleName`, one board
  at a time (Q018).
- **The build guard reads the root from Vite's resolved config** (`configResolved`)
  instead of taking it as an argument.
- **`src/fixtures/**` is excluded from coverage**, like `src/test/**` before the move, so
  the measured scope of the gates does not change; `src/dev/**/main.tsx` is excluded like
  `src/main.tsx`.
- **`make clean`** also deletes `frontend/playwright-report` and `frontend/test-results`.
- **The empty folder `frontend/src/test/fixtures/`** is left after the moves: git does not
  track empty folders, and this environment does not allow deleting it (`rmdir` it).

## Validation Results

All commands ran on 2026-12-24 from the worktree, on the final tree.

| Command | Result |
|---|---|
| `npm --prefix frontend run lint` | Pass (no warnings) |
| `npm --prefix frontend run format:check` | Pass |
| `npm --prefix frontend run typecheck` | Pass (`tsconfig.e2e.json` included) |
| `npm --prefix frontend run test:coverage` | 1,184 tests in 45 files pass (1,131 in 41 before BG-17); the gates hold |
| `npm --prefix frontend run build` | Pass: one page, `index.html`; JS 349.77 kB as before BG-17; CSS 14.89 kB (13.32 kB before, Q003) |
| Deliberate leak (P007) | `import "./dev/playground/playground-selection"` in `src/main.tsx` fails `vite build`, naming 5 modules (the selection, both loaders, both fixture files); `src/main.tsx` restored |
| `make check` | Pass: backend 1,493 tests at 100%, frontend 1,184 tests, 170 context files valid |
| `make docs` | Pass (warnings as errors) |
| `make e2e` (this Mac) | Chromium, WebKit and `mobile-safari`: every test passes (50 passed, the 186 visual tests skipped with Q010's message); Firefox: its 13 browser tests cannot start the browser (R008) |
| `make e2e-update` | 186 baselines written in 2.3 minutes; 4,238,243 bytes (4.04 MB), 22 KB on average, the largest 41 KB |
| `make e2e-docker`, runs C and D | 249 of 249 passed twice in a row (8.5 and 8.7 minutes) |
| Re-render of every baseline in the image | 186 of 186 byte-identical to the committed files |
| `make e2e-docker`, run E | 248 passed; 1 iPhone test timed out because WebKit never opened its context (an emulation hang): Q019 added one retry when `CI` is set |
| `make e2e-docker`, runs F and G (final tree) | 249 of 249 passed twice in a row (8.6 and 8.7 minutes), no flaky test. A first start of G failed before any test, on a Docker store error (a missing parent snapshot); started again, it ran normally |
| `uv run pre-commit run --files <236 files>` | Every hook passes |

Baselines per profile: `chromium` 96 (1.69 MB), `firefox` 30 (0.71 MB), `webkit` 30
(0.63 MB), `mobile-safari` 30 (1.01 MB); 4.04 MB in all.

Screenshots for the reviewer (P015), in the session's scratch directory, not in the
repository: the desktop page with the opening in all six presets, the five drawing cases
from Black's side in Midnight, and `on-the-bar` in Colour-blind Safe on the iPhone.
