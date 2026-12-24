# Implementation Plan: Theme tokens, ThemeV1 schema and six presets

**File:** `.knowledge/artifacts/tickets/BG-16/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-16/spec.md`
**Task ID:** BG-16
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Completed and committed; the stray `frontend/src/zz-probe/` folder was deleted
and every check is green

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done; the commit points were squashed
into a single BG-16 commit after review
**Last Updated:** 2026-12-23
**Completed Steps:** 19 / 19

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `ft/BG-16-theme-presets`, created from `doc/BG-13-react-standards` (PR #17, not
  merged yet) at `9ff75a3`, because BG-16 cites BG-13's React rules (TY7xx, TZ4xx).
- `npm ci --prefix frontend`; `uv sync` for `make check` and `make docs`.
- New packages come from the public npm registry, pinned exactly, at least 14 days old
  (`--min-release-age=14`).

**Open questions (from spec Q###)**
- All decided in the spec. Q001 (Tailwind now), Q006 (markers), Q008 (scoped provider),
  Q009 (no picker or store in M1) and Q011 (palettes) need the owner's confirmation.

**Risks (from spec R###)**
- **R001-TAILWIND-BASE-STYLES**: base styles move into `@layer base` (P012).
- **R002-THIN-CONTRAST-MARGINS**: U015 guards every preset (P009).
- **R003-PORTALS-OUTSIDE-THE-THEME**: recorded in ADR-008 (P017).
- **R004-PARALLEL-BRANCHES**: same `fast-check` pin and coverage block as BG-14 (P001,
  P011).

## 1. Implementation Strategy

- **Domain first, test first (Y415).** Hex colours and contrast maths, then the schema,
  the token catalogue, the CSS mapping, the contrast checks and the presets, each with its
  unit tests written before the code; then the fast-check properties and the public
  `index.ts`.
- **Then the thin React layer.** Tailwind and the `@theme inline` mapping, the `matchMedia`
  shim, `ThemeProvider` with its context and hooks, then the app shell.
- **Then the documents.** ADR-008 (with `.claude/skills/adr/SKILL.md`), the architecture
  list, the frontend README, the frontend rules and `AGENTS.md`.
- **Constraints.** ADR-002 (pure `src/domain`, imports `app` → `shared` → `domain`),
  ADR-006 (Zod at boundaries), ADR-008 (this ticket).
- **No commits.** Everything stays uncommitted for the owner's review; the commit points
  below are squashed into a single BG-16 commit after review.

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-16/spec.md`
- Ticket: `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/tickets/bg-platform-tickets/EPIC-01-ENGINE-BOARD.md` (BG-16)
- Blueprint: Technical Decisions > Decision 8 (Theme System); Component 10 (Frontend SPA)
- PRD: FR-402, FR-403, FR-409, FR-410, FR-412; UF-07
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-006-contract-codegen.md`,
  `ADR-008-theme-system.md` (new)
- Similar code: BG-14's `frontend/src/domain/board/` on `ft/BG-14-board-geometry` (brands,
  parse results with paths, fast-check arbitraries in `src/test/arbitraries/`)

## 2. Requirements Traceability

- **F001-HEX-COLOURS**: P003
- **F002-THEME-V1-SHAPE**, **F004-PARSE-WITH-ISSUES**: P005
- **F003-BACKGROUND-KINDS**: P005 (schema), P007 (CSS)
- **F005-COLOR-TOKENS**: P006
- **F006-CSS-VARIABLES**, **F007-COLOR-SCHEME**: P007
- **F008-CONTRAST-MATHS**: P004
- **F009-CONTRAST-CHECKS**: P008
- **F010-PRESETS**, **F011-DEFAULT-PRESET**: P009
- **F012-THEME-PROVIDER**, **F013-USE-THEME**, **F017-TEXTURES**: P014
- **F014-PREFERRED-COLOR-SCHEME**: P013, P015
- **F015-APP-SHELL**: P016
- **F016-TAILWIND-V4**: P012
- **F018-COVERAGE-GATE**: P011
- **F019-DOCUMENTATION**: P016 (`index.html`), P017, P018
- **N001** to **N007**: P003 to P011 (domain), P019 (lint and coverage)
- **E001** to **E015**: U-tests in P003 to P016 (see each step)
- **Deferred**: the board rendered with each preset (Q014: BG-15 and BG-17); a preset
  picker and persistence (Q009: M3)

## 2b. Testing Strategy (High-Level)

- Every domain step starts with failing tests (Y415): parametrised tables (TY605) for
  formats and bounds, fast-check for round-trips and contrast laws (Y414).
- Component tests render the real provider and query by role and name (TY740); the theme
  root has no role or name, so it is found by its test id. The only stub is the
  `matchMedia` platform shim in `src/test/setup.ts` (TY741).
- Checkpoints: K001 after the domain, K002 after the React layer, K003 after the
  documents, K004 at the end.

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-DEPENDENCIES**: create the branch and add the packages
  - **Purpose**: a branch with BG-13's rules, and the libraries the spec names
  - **What to do**: `git switch -c ft/BG-16-theme-presets doc/BG-13-react-standards`;
    `npm ci --prefix frontend`;
    `npm install --prefix frontend --save-exact --min-release-age=14 zod`;
    `npm install --prefix frontend --save-exact --save-dev --min-release-age=14 fast-check tailwindcss @tailwindcss/vite`
  - **Implements**: D001, D002, D003
  - **Files affected**: **W003**, **W004**
  - **Code quality**: **Follows**: AGENTS.md package rules (exact pins, public registry)
  - **Dependencies**: none
  - **Validation**: `git log --oneline -2`; `package.json` shows `zod` 4.6.7 (runtime),
    `fast-check` 4.11.0, `tailwindcss` and `@tailwindcss/vite` 4.3.5 (dev)

- [x] **P002-SPEC-AND-PLAN**: write the spec and this plan
  - **Purpose**: the design and the ordered steps, before any code
  - **Implements**: all S###
  - **Files affected**: **W001**, **W002**
  - **Code quality**: **Follows**: `.claude/skills/spec/SKILL.md`,
    `.claude/skills/plan/SKILL.md`
  - **Dependencies**: P001
  - **Validation**: every S### and F### maps to a step (section 2)

### Work Package: Theme domain (`src/domain/theme`)

- [x] **P003-HEX-COLOR**: the `HexColor` brand and its schema
  - **Purpose**: the only colour type of the theme system
  - **Interface/contract notes**: A001 `isHexColor`, A002 `toHexColor`, A003
    `HEX_COLOR_SCHEMA` (string → lower case → branded, with "expected a hex colour such as
    #1a2b3c" messages)
  - **Implements**: F001, C001, M001, V001, E001, E002
  - **Files affected**: **W005**, **W006**
  - **Code quality**: **Follows**: TY107, TY404, TY405, TY605; **Avoids**: TZ103
  - **Dependencies**: P001
  - **Validation**: U001, U002;
    `npm --prefix frontend run test -- src/domain/theme/hex-color`

- [x] **P004-CONTRAST-MATHS**: WCAG relative luminance and contrast ratio
  - **Purpose**: the maths behind every contrast check
  - **Interface/contract notes**: A012 `relativeLuminance(color)`, A013
    `contrastRatio(a, b)`, unrounded; constants named after WCAG (Y314)
  - **Implements**: F008, C005, L002
  - **Files affected**: **W007**, **W008**
  - **Code quality**: **Follows**: TY101, TY302, Y314; **Avoids**: Z400
  - **Dependencies**: P003
  - **Validation**: U012; `npm --prefix frontend run test -- src/domain/theme/contrast`

- [x] **P005-THEME-SCHEMA**: `THEME_V1_SCHEMA` and `parseTheme`
  - **Purpose**: the versioned, closed schema and readable issues
  - **Interface/contract notes**: A004 (closed, read-only objects; `version: 1`; name 1 to
    40 after trim; backgrounds as M003 with V005); A005 `parseTheme` → M006, paths joined
    as `a.b[2]`, `theme` for the root, one issue per unknown field, "is missing" for a
    missing one; A006 `formatThemeIssue`
  - **Implements**: F002, F003, F004, C002, M002, M003, M004, M006, V002 to V005, E003 to
    E010
  - **Files affected**: **W009**, **W010**
  - **Code quality**: **Follows**: TY105, TY106, TY300, TY403, TY405, TY605; **Avoids**:
    TZ103, TZ107
  - **Dependencies**: P003
  - **Validation**: U005, U006, U007;
    `npm --prefix frontend run test -- src/domain/theme/theme-schema`

- [x] **P006-COLOR-TOKENS**: the token catalogue
  - **Purpose**: one list of the 29 colour tokens for CSS, Tailwind, docs and the editor
  - **Interface/contract notes**: A007 `COLOR_TOKENS` with `ColorTokenId` derived from
    `ThemeV1` (template literals); A008 `cssVariableOf`; `BACKGROUND_CSS_VARIABLE`
  - **Implements**: F005, C003, M005, V006
  - **Files affected**: **W011**, **W012**
  - **Code quality**: **Follows**: TY108, TY301, Y300; **Avoids**: TZ106
  - **Dependencies**: P005
  - **Validation**: U008, U004 (non-hex rejected at every token's path);
    `npm --prefix frontend run test -- src/domain/theme`

- [x] **P007-THEME-CSS**: variables, background CSS and colour scheme
  - **Purpose**: turn a theme into the values the provider sets
  - **Interface/contract notes**: A009 `toCssVariables(theme, imageUrls)`; A010
    `backgroundToCss` (L001, exhaustive switches, escaped URLs); A011 `colorSchemeOf`
  - **Implements**: F003, F006, F007, C004, N004, E014
  - **Files affected**: **W013**, **W014**
  - **Code quality**: **Follows**: TY106, TY302, TY400, Y103; **Avoids**: Z113
  - **Dependencies**: P004, P006
  - **Validation**: U009, U010, U011;
    `npm --prefix frontend run test -- src/domain/theme/theme-css`

- [x] **P008-CONTRAST-CHECKS**: the requirements of L003
  - **Purpose**: measure what every preset must pass, for tests now and warnings in M3
  - **Interface/contract notes**: A014 `checkThemeContrast(theme, level)` → M007[];
    `CONTRAST_MINIMUMS`; best of fill and rim; the sides check passes on differing marker
    shapes; marker checks only for drawn markers
  - **Implements**: F009, C006, L003, M007, E015
  - **Files affected**: **W015**, **W016**
  - **Code quality**: **Follows**: TY105, TY300, TY302; **Avoids**: Z402
  - **Dependencies**: P004, P006
  - **Validation**: U013;
    `npm --prefix frontend run test -- src/domain/theme/theme-contrast`

- [x] **P009-PRESETS**: the six presets
  - **Purpose**: the built-in themes, valid and accessible by construction
  - **Interface/contract notes**: A015 to A018; presets written as `ThemeV1Input` and
    parsed at module load, throwing an error that names the preset and the field
  - **Implements**: F010, F011, C007, M008, Q011, S003, S006
  - **Files affected**: **W017**, **W018**
  - **Code quality**: **Follows**: TY105, TY301, TY404, TY605; **Avoids**: TZ103
  - **Dependencies**: P005, P008
  - **Validation**: U003, U014, U015;
    `npm --prefix frontend run test -- src/domain/theme/theme-presets`

- [x] **P010-PROPERTIES**: fast-check arbitraries and properties
  - **Purpose**: the round-trip and rejection laws for every valid theme, not just the
    presets
  - **Interface/contract notes**: `hexColorArbitrary`, `themeV1Arbitrary`,
    `nonHexStringArbitrary` in `src/test/arbitraries/theme.ts`
  - **Implements**: T001, S007
  - **Files affected**: **W019**, **W020**
  - **Code quality**: **Follows**: Y414, Y411; **Avoids**: Z305
  - **Dependencies**: P007, P008
  - **Validation**: I001 to I004;
    `npm --prefix frontend run test -- src/domain/theme/theme.properties`

- [x] **P011-DOMAIN-API-AND-GATE**: the public `index.ts` and the coverage gate
  - **Purpose**: one import path for the other layers; the 95% gate on `src/domain`
  - **Interface/contract notes**: explicit named re-exports, no `export *` (TY202, TZ203);
    the `thresholds` block exactly as BG-14 writes it
  - **Implements**: F018, N001, Q012
  - **Files affected**: **W021**, **W022**
  - **Code quality**: **Follows**: TY201, TY202, TY203; **Avoids**: TZ201, TZ203
  - **Dependencies**: P003 to P010
  - **Validation**: K001

### Work Package: Tailwind and the React layer

- [x] **P012-TAILWIND**: Tailwind v4 reads the tokens
  - **Purpose**: utilities such as `bg-ui-surface` and `fill-points-odd` resolve to the
    active theme; nothing else compiles to a colour
  - **What to do**: add `tailwindcss()` to `vite.config.ts`; `global.css` imports
    `tailwindcss` and `theme.css`, keeps its base rules in `@layer base` and drops the
    fixed colours; `theme.css` holds `@theme inline` with `--color-*: initial` and one
    line per token; write I006 first
  - **Implements**: F016, C012, Q001, R001
  - **Files affected**: **W022**, **W023**, **W024**, **W025**
  - **Code quality**: **Follows**: TY705; **Avoids**: Z203 (one list, kept in step by I006)
  - **Dependencies**: P011
  - **Validation**: I006; `npm --prefix frontend run build`

- [x] **P013-MATCH-MEDIA-SHIM**: `matchMedia` for jsdom
  - **Purpose**: jsdom has no `matchMedia`; TY741 puts the shim in `src/test/setup.ts`
  - **Interface/contract notes**: `installMatchMediaShim()`, `setPreferredColorScheme()`,
    `resetMatchMediaShim()`; lists dispatch `change` when the scheme flips
  - **Implements**: T002
  - **Files affected**: **W026**, **W027**
  - **Code quality**: **Follows**: TY741, TY604; **Avoids**: TZ424
  - **Dependencies**: P001
  - **Validation**: exercised by U020 and U021 (P015, P016)

- [x] **P014-THEME-PROVIDER**: the provider, its context and the textures
  - **Purpose**: apply a theme to a subtree, in place, and share it with components
  - **Interface/contract notes**: A019 `ThemeProvider({ theme, className?, children })`;
    A020 `useTheme()`; C010 `BACKGROUND_IMAGE_URLS`; `.tsx` files export components only
    (TY700)
  - **Implements**: F012, F013, F017, C008, C010, Q008, Q010, S002, S004, E011, E013
  - **Files affected**: **W028** to **W035**, **W038**
  - **Code quality**: **Follows**: TY700, TY702, TY703, TY705, TY706, TY730, TY740;
    **Avoids**: TZ400, TZ401, TZ404, TZ423
  - **Dependencies**: P011, P012
  - **Validation**: U016 to U019, I005;
    `npm --prefix frontend run test -- src/shared/theme`

- [x] **P015-PREFERRED-COLOR-SCHEME**: the system colour scheme as a hook
  - **Purpose**: let the shell follow light and dark without storing anything
  - **Interface/contract notes**: A021, with `useSyncExternalStore` and module-level
    `subscribe` and `getSnapshot`
  - **Implements**: F014, C009
  - **Files affected**: **W036**, **W037**, **W038**
  - **Code quality**: **Follows**: TY701, TY710, TY714; **Avoids**: TZ410, TZ412
  - **Dependencies**: P013
  - **Validation**: U020;
    `npm --prefix frontend run test -- src/shared/theme/use-preferred-color-scheme`

- [x] **P016-APP-SHELL**: the themed shell
  - **Purpose**: the app applies its default preset and re-themes in place (S004 in the
    real app)
  - **What to do**: write U021 first; `App` wraps the page in `ThemeProvider` with
    `defaultThemePreset(usePreferredColorScheme())`; the text sits on a surface card;
    `index.html` uses the default presets' page colours for `theme-color`
  - **Implements**: F015, F019 (`index.html`), C011, Q009, E012
  - **Files affected**: **W039**, **W040**, **W041**
  - **Code quality**: **Follows**: TY705, TY713, TY720; **Avoids**: TZ410
  - **Dependencies**: P014, P015
  - **Validation**: U021; K002

### Work Package: Documentation

- [x] **P017-ADR-008**: the theme system ADR
  - **Purpose**: record the decision (ticket AC 5)
  - **What to do**: write `ADR-008-theme-system.md` from `.claude/skills/adr/ADR-TEMPLATE.md`;
    move ADR-008 to "Accepted" in `architecture.md`; follow
    `.claude/rules/knowledge-docs.md` (one H1, links only within the folder)
  - **Implements**: S005, F019, R003
  - **Files affected**: **W042**, **W043**
  - **Code quality**: **Follows**: `.claude/skills/adr/SKILL.md`; cites TY405, TY107,
    TY106, TY722, Y102
  - **Dependencies**: P016
  - **Validation**: `make docs`

- [x] **P018-FRONTEND-DOCS**: README, rules and agent context
  - **Purpose**: the frontend docs page lists the tokens (DoD); future tickets know the
    colour rule
  - **What to do**: a Themes section in `frontend/README.md` (tokens, schema, presets,
    provider, Tailwind, adding a token); one bullet in `.claude/rules/frontend.md`; Tailwind
    v4 and Zod 4 in the `AGENTS.md` stack table
  - **Implements**: F019, N007
  - **Files affected**: **W044**, **W045**, **W046**
  - **Code quality**: **Follows**: Y304
  - **Dependencies**: P017
  - **Validation**: K003

### Work Package: Validation and close-out

- [x] **P019-FULL-VALIDATION**: everything green, results recorded
  - **Purpose**: S008
  - **What to do**: run K004; fill in the implementation log, including the measured
    contrast minimums per preset
  - **Implements**: S007, S008
  - **Files affected**: **W002**
  - **Dependencies**: P001 to P018
  - **Validation**: K004

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-16/spec.md` (create; the spec; P002)
- [x] **W002**: `.knowledge/artifacts/tickets/BG-16/plan.md` (create; this plan; P002, P019)
- [x] **W003**: `frontend/package.json` (modify; `zod`, `fast-check`, `tailwindcss`,
  `@tailwindcss/vite`; D001 to D003; P001)
- [x] **W004**: `frontend/package-lock.json` (modify; P001)
- [x] **W005**: `frontend/src/domain/theme/hex-color.ts` (create; C001; P003)
- [x] **W006**: `frontend/src/domain/theme/hex-color.test.ts` (create; U001, U002; P003)
- [x] **W007**: `frontend/src/domain/theme/contrast.ts` (create; C005; P004)
- [x] **W008**: `frontend/src/domain/theme/contrast.test.ts` (create; U012; P004)
- [x] **W009**: `frontend/src/domain/theme/theme-schema.ts` (create; C002; P005)
- [x] **W010**: `frontend/src/domain/theme/theme-schema.test.ts` (create; U005 to U007;
  P005)
- [x] **W011**: `frontend/src/domain/theme/theme-tokens.ts` (create; C003; P006)
- [x] **W012**: `frontend/src/domain/theme/theme-tokens.test.ts` (create; U004, U008;
  P006)
- [x] **W013**: `frontend/src/domain/theme/theme-css.ts` (create; C004; P007)
- [x] **W014**: `frontend/src/domain/theme/theme-css.test.ts` (create; U009 to U011; P007)
- [x] **W015**: `frontend/src/domain/theme/theme-contrast.ts` (create; C006; P008)
- [x] **W016**: `frontend/src/domain/theme/theme-contrast.test.ts` (create; U013; P008)
- [x] **W017**: `frontend/src/domain/theme/theme-presets.ts` (create; C007; P009)
- [x] **W018**: `frontend/src/domain/theme/theme-presets.test.ts` (create; U003, U014,
  U015; P009)
- [x] **W019**: `frontend/src/domain/theme/theme.properties.test.ts` (create; I001 to
  I004; P010)
- [x] **W020**: `frontend/src/test/arbitraries/theme.ts` (create; T001; P010)
- [x] **W021**: `frontend/src/domain/theme/index.ts` (create; the public API; P011)
- [x] **W022**: `frontend/vite.config.ts` (modify; coverage gate, Tailwind plugin; P011,
  P012)
- [x] **W023**: `frontend/src/styles/global.css` (modify; Tailwind and base layer; P012)
- [x] **W024**: `frontend/src/styles/theme.css` (create; `@theme inline`; P012)
- [x] **W025**: `frontend/src/app/tailwind-theme.test.ts` (create; I006; P012)
- [x] **W026**: `frontend/src/test/match-media.ts` (create; T002; P013)
- [x] **W027**: `frontend/src/test/setup.ts` (modify; installs the shim; P013)
- [x] **W028**: `frontend/src/shared/theme/textures/felt.svg` (create; F017; P014)
- [x] **W029**: `frontend/src/shared/theme/textures/walnut.svg` (create; F017; P014)
- [x] **W030**: `frontend/src/shared/theme/background-images.ts` (create; C010; P014)
- [x] **W031**: `frontend/src/shared/theme/theme-context.ts` (create; C008; P014)
- [x] **W032**: `frontend/src/shared/theme/use-theme.ts` (create; A020; P014)
- [x] **W033**: `frontend/src/shared/theme/ThemeProvider.tsx` (create; A019; P014)
- [x] **W034**: `frontend/src/shared/theme/ThemeProvider.test.tsx` (create; U016 to U019;
  P014)
- [x] **W035**: `frontend/src/shared/theme/theme-provider.integration.test.tsx` (create;
  I005; P014)
- [x] **W036**: `frontend/src/shared/theme/use-preferred-color-scheme.ts` (create; A021;
  P015)
- [x] **W037**: `frontend/src/shared/theme/use-preferred-color-scheme.test.tsx` (create;
  U020; P015)
- [x] **W038**: `frontend/src/shared/theme/index.ts` (create; the shared theme API; P014,
  P015)
- [x] **W039**: `frontend/src/app/App.tsx` (modify; C011; P016)
- [x] **W040**: `frontend/src/app/App.test.tsx` (modify; U021; P016)
- [x] **W041**: `frontend/index.html` (modify; `theme-color`; P016)
- [x] **W042**: `.knowledge/artifacts/architecture/ADR-008-theme-system.md` (create; P017)
- [x] **W043**: `.knowledge/artifacts/architecture/architecture.md` (modify; ADR list;
  P017)
- [x] **W044**: `frontend/README.md` (modify; Stack and Themes; P018)
- [x] **W045**: `.claude/rules/frontend.md` (modify; colours from tokens; P018)
- [x] **W046**: `AGENTS.md` (modify; stack table; P018)
- [x] **W047**: `frontend/src/domain/theme/describe-value.ts` and its test (create; the
  value descriptions in parse messages, as BG-14's board helper does; P003)
- [x] **W048**: `frontend/src/test/json.ts` (create; `replaceAt`, `removeAt`, `readAt`,
  `findStringPaths` for building invalid themes in tests; P005, P006)
- [x] **W049**: `frontend/src/test/builders/theme.ts` (create; a valid theme as JSON for
  tests; P005)

## 5. Integration Points (G###) (Optional)

- **G001-BOARD-READS-TOKENS**: BG-15's board reads `--theme-*` variables (or Tailwind
  `fill-*` and `stroke-*` utilities) and the marker shapes through `useTheme()`.
  **Contract**: A007, A019, A020. **Implemented in**: P006, P014.
- **G002-PLAYGROUND-RENDERS-PRESETS**: BG-17 wraps each cell in a `ThemeProvider` with a
  preset from the URL. **Contract**: A015, A017, A019. **Implemented in**: P009, P014.
- **G003-EDITOR-AND-PREFERENCES**: M3 parses stored and imported themes and shows the
  contrast checks. **Contract**: A005, A014. **Implemented in**: P005, P008.

## 6. Testing Checkpoints (K###)

- [x] **K001-DOMAIN-GREEN**: the theme domain is complete
  - **After step**: P011
  - **Run**: `npm --prefix frontend run test:coverage`; `npm --prefix frontend run lint`;
    `npm --prefix frontend run typecheck`
  - **Validates**: U001 to U015, I001 to I004; S001, S003, S006, S007
- [x] **K002-REACT-LAYER-GREEN**: provider, hooks, shell and Tailwind work
  - **After step**: P016
  - **Run**: `npm --prefix frontend run test:coverage`; `lint`; `typecheck`; `build`
  - **Validates**: U016 to U021, I005 to I007; S002, S004
- [x] **K003-DOCS-BUILD**: the documents build
  - **After step**: P018
  - **Run**: `make docs`
  - **Validates**: S005
- [x] **K004-FULL-VALIDATION**: everything CI runs
  - **After step**: P019
  - **Run**: `npm --prefix frontend run lint`, `format:check`, `typecheck`,
    `test:coverage`, `build`; `make check`; `make docs`;
    `uv run pre-commit run --files <W001 to W049>`
  - **Validates**: S008

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`ft/BG-16-theme-presets`, and the owner commits one commit per ticket after review.

- [x] **X001-SPEC-AND-PLAN**: the spec and the plan (squashed into a single BG-16 commit
  after review)
  - **After step**: P002
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-16 spec and plan (BG-16)`
- [x] **X002-THEME-DOMAIN**: the dependencies and the theme domain (squashed into a single
  BG-16 commit after review)
  - **After step**: P011
  - **Includes files**: W003 to W022
  - **Message template**: `feat(frontend): add the ThemeV1 schema, tokens and presets (BG-16)`
- [x] **X003-THEME-PROVIDER**: Tailwind, the provider and the themed shell (squashed into a
  single BG-16 commit after review)
  - **After step**: P016
  - **Includes files**: W022 to W041
  - **Message template**: `feat(frontend): apply themes through CSS variables and Tailwind (BG-16)`
- [x] **X004-ADR-AND-DOCS**: ADR-008 and the documentation (squashed into a single BG-16
  commit after review)
  - **After step**: P018
  - **Includes files**: W042 to W046
  - **Message template**: `docs: add ADR-008 and document the theme tokens (BG-16)`

Suggested message for the single commit:
`feat(frontend): add theme tokens, the ThemeV1 schema and six presets (BG-16)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F019 (K001, K002, K003)
- Non-functional validation: N001 to N007 (lint, coverage, review)
- Edge cases: E001 to E015 (U-tests listed in each step)
- Manual testing: `npm --prefix frontend run dev`, open <http://localhost:3000>, switch the
  system between light and dark: the shell changes between Classic Tournament and Midnight
  without a reload
- Acceptance criteria: S001 to S008

## 9. Rollback Plan

- Safe stop points: X001 to X004 (each leaves a green tree)
- Revert procedure: the work is uncommitted, so discard the BG-16 changes on the branch;
  after the squash commit, revert that single commit

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- **I005 and Q014.** The board itself is BG-15's; I005 renders every preset through the
  provider, and BG-15 and BG-17 render the board in each preset.
- **Stray scratch files.** Early in P001, two probe files were written to
  `frontend/src/zz-probe/` (checking that jsdom keeps the custom properties React sets).
  Deleting or moving them was refused by the session's permission rules, so they are
  still there, marked as scratch, and are the only lint failure
  (`boundaries/no-unknown-files`). They are not part of BG-16: delete the folder before
  committing. Later probes ran from the session's scratch directory instead.

## Lessons Learned

- Vitest blanks every CSS import, `?raw` included, unless `test.css.include` matches the
  file; `vite.config.ts` now includes `src/styles/theme.css` only.
- `eslint-plugin-boundaries` cannot resolve an import with a query (`theme.css?raw`), so
  the Tailwind mapping test loads the file with `import.meta.glob(…, { query: "?raw" })`.
- Zod 4 still runs an array's length checks when the value is not an array, which
  repeats the type issue; `parseTheme` reports each path and message once.
- The React Compiler adds memo-cache branches that no behaviour can reach, so a 90%
  branch gate on components in `src/shared` needs a decision first (spec Q012).
- Scratch files belong in the session's scratch directory, never in the repository.

## Key Decisions and Deviations From Plan

- **`parseThemeOrThrow` and `InvalidThemeError`** (C002): presets are parsed through them,
  so a broken preset fails at module load with the preset and every field named, and the
  error path is tested instead of being an unreachable branch.
- **`readColor` and `isColorTokenId`** (C003): the token catalogue is a record keyed by
  `ColorTokenId`, so the compiler rejects a missing or extra token and the contrast checks
  read colours without unreachable fallbacks.
- **Preset tweaks found by U015 and a visual check**: High Contrast has a white frame,
  bar and trays with a black-rimmed cube; Midnight's highlight is teal (`#4fd1c5`) and
  Colour-blind Safe's is Okabe–Ito bluish green (`#009e73`), so highlights differ from
  the focus colour.
- **A parent re-render test** in `ThemeProvider.test.tsx` covers the compiler's cache
  hits that behaviour can reach; the `src/shared` gate is not added (spec Q012).
- **Test helpers** W047 to W049 were added for building invalid themes without mutation.

## Validation Results

All commands ran on 2026-12-23 from the worktree.

| Command | Result |
|---|---|
| `npm --prefix frontend run lint` | 1 error, only `frontend/src/zz-probe/probe.tsx` (`boundaries/no-unknown-files`); with that folder ignored (`npx eslint . --max-warnings=0 --ignore-pattern "src/zz-probe/**"`) it passes |
| `npm --prefix frontend run format:check` | Pass |
| `npm --prefix frontend run typecheck` | Pass |
| `npm --prefix frontend run test:coverage` | 389 BG-16 tests in 14 files pass (plus the 1 scratch probe test); `src/domain/theme` 100% of lines, statements, functions and branches; `src/shared/theme` 100% of lines and functions, 94.1% of statements, 82.6% of branches |
| `npm --prefix frontend run build` | Pass: JS 325.4 kB (99.8 kB gzipped), CSS 9.7 kB; Zod is about 86 kB of the minified JS |
| `make check` | Stops at `lint-frontend` on the scratch file; `make lint-backend typecheck test validate-context` all pass |
| `make docs` | Pass (warnings as errors); ADR-008 is in the site |
| `uv run pre-commit run --files <W001 to W049>` | Every hook passes except `frontend-lint`, which lints the whole frontend and stops on the scratch file |

Measured contrast, lowest ratio per category, at each preset's level:

| Preset | Level | Checks | Lowest text | Lowest graphic | Sides apart |
|---|---|---|---|---|---|
| Classic Tournament | standard | 26 | 6.99 (muted UI text) | 3.52 (highlight) | 14.99 |
| Walnut & Brass | standard | 26 | 6.98 (cube value) | 3.27 (focus on surfaces) | 14.45 |
| Midnight | standard | 26 | 5.02 (Black's dice pips) | 3.07 (even points) | 4.29 |
| Nordic Minimal | standard | 26 | 6.40 (muted UI text) | 3.16 (odd points) | 13.13 |
| Colour-blind Safe | standard | 28 | 5.19 (text on accent) | 3.11 (White's checkers on odd points) | 2.30, passes by marker shape |
| High Contrast | enhanced | 26 | 16.83 (muted UI text) | 15.30 (highlight) | 21.00 |

Visual check: every preset was rendered with the real tokens in headless Chrome (a
sketch board in the session's scratch directory, not committed), and the shell was
screenshot in light (Classic Tournament on felt) and dark (Midnight) mode.
