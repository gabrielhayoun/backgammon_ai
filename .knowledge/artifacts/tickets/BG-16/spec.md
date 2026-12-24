# Spec: Theme tokens, ThemeV1 schema and six presets

**File:** `.knowledge/artifacts/tickets/BG-16/spec.md`
**Task ID:** BG-16
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-16-theme-presets`, uncommitted; Q001, Q006, Q008,
Q009, Q011 and Q012 need the owner's confirmation)

---

## Overview

- **Summary.** Build the theme system that ADR-008 records:
  - 29 colour tokens in six groups (UI, board, points, checkers, dice, cube) plus the
    page background, each exposed as a `--theme-*` CSS variable;
  - `ThemeV1`, a versioned, closed Zod schema that accepts hex colours only and
    backgrounds of kind solid, gradient, pattern or preset image, and names the failing
    field when it rejects a theme;
  - the six presets (Classic Tournament, Walnut & Brass, Midnight, Nordic Minimal,
    Colour-blind Safe, High Contrast), with WCAG contrast checks that every preset passes;
  - a `ThemeProvider` that applies a theme to the subtree it wraps, and Tailwind v4
    reading the same variables;
  - the app shell themed with a default preset that follows the system colour scheme.
- **Problem.** The SVG board (BG-15) must take every colour from theme tokens; the dev
  playground (BG-17) renders every fixture in every preset side by side; the M3 theme
  editor, import, export and persistence need themes that are plain, validated data. Free
  CSS cannot be validated, and colours hard-coded per theme cannot support user themes
  (blueprint Decision 8). PRD: FR-402, FR-403; FR-412 (axe clean on every preset).
- **Goals.** One source of truth for theme data in `src/domain/theme`, pure and fully
  tested (unit and fast-check properties); a thin React layer in `src/shared/theme` that
  turns a theme into CSS variables; presets that are accessible by construction.

## Success Criteria

- **S001-VERSIONED-HEX-SCHEMA**: `ThemeV1` is a versioned Zod schema that accepts hex
  colours only, and backgrounds of kind solid, gradient, pattern or preset image; an
  invalid theme is rejected with the failing field named (ticket AC 1).
- **S002-TOKENS-AS-CSS-VARIABLES**: every colour token maps to one `--theme-*` CSS
  variable, set by the theme provider and read by the board (BG-15) and by Tailwind v4
  through `@theme inline` (AC 2).
- **S003-SIX-VALID-PRESETS**: the six presets validate against the schema (AC 3).
- **S004-LIVE-SWITCHING**: switching the theme re-themes everything inside the provider in
  place, without a reload or a remount (AC 4).
- **S005-ADR-008**: ADR-008 (theme system) is written, accepted, listed in
  `architecture.md` and built into the docs site (AC 5).
- **S006-ACCESSIBLE-PRESETS**: every preset meets the standard contrast level (text
  4.5:1, graphics 3:1) and High Contrast meets the enhanced level (7:1 for every check).
- **S007-PROPERTIES-AND-COVERAGE**: fast-check properties pass (generated valid themes
  round-trip through JSON; any non-hex colour is rejected at its own path), and
  `src/domain` coverage is at least 95%, enforced by `npm run test:coverage`.
- **S008-GREEN-VALIDATION**: `npm --prefix frontend run lint`, `format:check`,
  `typecheck`, `test:coverage` and `build`, `make check`, `make docs` and `pre-commit` on
  every changed file all pass.

## Requirements Analysis

**Functional Requirements**

- **F001-HEX-COLOURS**: a colour is `#` followed by exactly six hex digits, in any case,
  and is stored in lower case (`HexColor`, M001). Colour names, 3, 4 or 8 digit forms,
  `rgb()`, `hsl()`, `var()`, `url()` and padding are rejected (Q003).
- **F002-THEME-V1-SHAPE**: a theme has `version: 1`, a `name` (1 to 40 characters once
  trimmed), the colour groups of M002 and a background (M003). Every object is closed:
  an unknown field is an error (Q004).
- **F003-BACKGROUND-KINDS**: `solid` (one colour), `gradient` (a linear gradient: an angle
  from 0 to 359 degrees and 2 to 5 evenly spaced colours), `pattern` (`dots`, `grid` or
  `stripes`, drawn in an ink colour on a base colour, with a tile size of 4 to 64 px) and
  `image` (a built-in texture, `felt` or `walnut`, tinted by a base colour) (Q005).
- **F004-PARSE-WITH-ISSUES**: `parseTheme(input: unknown)` returns
  `{ ok: true, theme }` or `{ ok: false, issues }`; every issue has the path of the faulty
  field (`checkers.white.fill`, `background.stops[1]`, `theme` for the root) and a message
  that says what was expected and what was found. `formatThemeIssue` prints one line.
- **F005-COLOR-TOKENS**: `COLOR_TOKENS` lists the 29 colour tokens of M005 in a fixed
  order, each with its id, group, CSS variable, Tailwind colour name and description, and
  a typed accessor; `cssVariableOf(id)` gives a token's variable (Q002).
- **F006-CSS-VARIABLES**: `toCssVariables(theme, imageUrls)` returns one variable per
  colour token, valued with the token's colour, plus `--theme-background`, valued with the
  CSS `background` value of the theme's background (L001).
- **F007-COLOR-SCHEME**: `colorSchemeOf(theme)` is `dark` when the UI surface is dark (its
  relative luminance is below 0.179, where black and white text contrast equally) and
  `light` otherwise.
- **F008-CONTRAST-MATHS**: `relativeLuminance` and `contrastRatio` implement WCAG 2.x
  (L002).
- **F009-CONTRAST-CHECKS**: `checkThemeContrast(theme, level)` measures the requirements of
  L003 and returns, for each, the tokens involved, the measured ratio, the minimum for the
  level and whether it passes (Q007).
- **F010-PRESETS**: `THEME_PRESETS` holds the six presets in display order, each with a
  kebab-case id, its `ThemeV1` (whose name is the display name) and the contrast level it
  guarantees; `getThemePreset(id)` and `isThemePresetId(value)` look them up (Q011).
- **F011-DEFAULT-PRESET**: `defaultThemePreset(scheme)` is Classic Tournament for a light
  colour scheme and Midnight for a dark one.
- **F012-THEME-PROVIDER**: `ThemeProvider` renders one element that carries the theme's
  variables, `background: var(--theme-background)`, the derived `color-scheme` and the
  token text colour, wraps its children, and accepts an optional `className` for layout.
  Providers nest; the innermost theme wins inside it (Q008).
- **F013-USE-THEME**: `useTheme()` returns the theme of the nearest provider, for what CSS
  variables cannot carry (the checker marker shapes); it throws outside a provider (Q010).
- **F014-PREFERRED-COLOR-SCHEME**: `usePreferredColorScheme()` returns `light` or `dark`
  from `(prefers-color-scheme: dark)` and re-renders when the system setting changes.
- **F015-APP-SHELL**: `App` wraps the page in a `ThemeProvider` with
  `defaultThemePreset(usePreferredColorScheme())`, so the shell re-themes in place when
  the system switches between light and dark; the landing text sits on a UI surface card
  (Q009).
- **F016-TAILWIND-V4**: Tailwind v4 runs through `@tailwindcss/vite`; `src/styles/theme.css`
  maps every token to a Tailwind colour with `@theme inline` (`bg-ui-surface`,
  `text-ui-text-muted`, `fill-points-odd`, `stroke-checkers-white-edge`) and removes the
  default palette, so a colour that is not a token does not compile (Q001).
- **F017-TEXTURES**: two SVG textures, `felt` and `walnut`, are translucent, tileable and
  tinted by the background colour underneath; the shared layer maps texture ids to asset
  URLs (C010).
- **F018-COVERAGE-GATE**: `vite.config.ts` sets 95% thresholds for `src/domain/**` (lines,
  branches, functions, statements), with the same text as BG-14 (Q012).
- **F019-DOCUMENTATION**: ADR-008; `architecture.md` lists it as accepted; the frontend
  README gains a Themes section with the token table; `.claude/rules/frontend.md` says
  colours come from tokens; `AGENTS.md` names Tailwind v4 and Zod 4; `index.html` uses the
  default presets' page colours for `theme-color`.

**Non-Functional Requirements**

- **N001-PURE-DOMAIN**: `src/domain/theme` has no React, DOM or I/O; it depends only on
  Zod (ADR-002, TY204, TY705).
- **N002-IMMUTABILITY**: parsed themes and presets are deeply frozen (Zod `readonly()`);
  every type is read-only (TY300, TY301); functions return new values (TY302, TY303).
- **N003-TYPE-SAFETY**: strict TypeScript; no `any`, no non-null assertion, no `as` on
  data (TZ100, TZ102, TZ103); `HexColor` is a brand created only through a type guard or
  the schema (TY107, TY404); unions are handled exhaustively (TY106, TY400).
- **N004-SAFE-CSS**: only validated hex colours, numbers from bounded integers and fixed
  keywords reach CSS. Texture URLs come from the app's own assets, chosen by id, and are
  quoted and escaped; no user-supplied string is ever written into CSS.
- **N005-ACCESSIBLE**: presets meet the contrast levels of S006; sides stay
  distinguishable without colour in the Colour-blind Safe preset (markers, TY722).
- **N006-FAST-TESTS**: the frontend suite, properties included, runs in seconds; property
  tests use fast-check's default of 100 runs (Y411).
- **N007-DOCUMENTED**: TSDoc on every export; ADR-008 and the README explain how to use and
  extend the theme system.

**Dependencies**

- **D001-ZOD**: `zod` 4.6.7, runtime, pinned exactly, released more than 14 days ago
  (Q013).
- **D002-FAST-CHECK**: `fast-check` 4.11.0, dev-only, the version BG-14 pins.
- **D003-TAILWIND**: `tailwindcss` and `@tailwindcss/vite` 4.3.5, dev-only (build time);
  the plugin declares Vite 8 support.
- **D004-BG-13-REACT-RULES**: the TY7xx and TZ4xx IDs this spec cites.
- **D005-BG-14-NAMES**: the board's side names (`white`, `black`) and parts (points, bar,
  trays, cube rail) name the tokens; BG-14's code is not on this branch and not imported.
- **D006-BG-15-BOARD**: draws the board from these tokens and writes ADR-007.
- **D007-BG-17-PLAYGROUND**: renders every fixture in every preset with one provider per
  cell, takes the preset ids from the URL (`isThemePresetId`), and runs axe and visual
  baselines.
- **D008-M3-EDITOR-AND-PREFERENCES**: the editor, contrast warnings, colour-blind
  simulation, import and export, and persistence reuse `parseTheme`, `COLOR_TOKENS` and
  `checkThemeContrast`.

**Edge Cases**

- **E001-UPPERCASE-HEX**: `#1A2B3C` is accepted and stored as `#1a2b3c`.
- **E002-OTHER-COLOUR-FORMS**: `#fff`, `#ffff`, `#11223344`, `red`, `rgb(0 0 0)`,
  `var(--x)`, ` #112233` and non-strings are rejected at the colour's path.
- **E003-UNKNOWN-FIELD**: an extra field anywhere is rejected, named by its full path
  (`ui.glow`).
- **E004-MISSING-FIELD**: a missing field is named and reported as missing.
- **E005-OTHER-VERSION**: `version: 2` or a missing version is rejected at `version`.
- **E006-NOT-AN-OBJECT**: a string, an array or `null` is rejected at the root (`theme`).
- **E007-GRADIENT-STOPS**: 1 or 6 stops are rejected; a bad stop is named by its index.
- **E008-NUMBERS-OUT-OF-RANGE**: an angle of 360 or 12.5 and a pattern size of 3 or 65 are
  rejected.
- **E009-UNKNOWN-KINDS**: an unknown background kind, pattern or texture is rejected at
  that field.
- **E010-NAME-BOUNDS**: an empty or all-space name and a 41-character name are rejected;
  surrounding spaces are trimmed.
- **E011-NESTED-PROVIDERS**: an inner provider's variables override the outer ones for its
  subtree only.
- **E012-SCHEME-CHANGE**: a change of the system colour scheme re-renders the shell with
  the other default preset on the same element.
- **E013-USE-THEME-OUTSIDE-PROVIDER**: `useTheme()` without a provider throws an error that
  says so.
- **E014-URL-ESCAPING**: a texture URL containing `"`, `\` or a line break stays inside its
  `url("…")`.
- **E015-NO-MARKER**: a side whose marker shape is `none` has no marker contrast check.

**Out of Scope**

- The theme editor, contrast warnings in the UI, the colour-blind simulation, import and
  export as JSON or a link, and persistence (M3: FR-409, FR-410).
- A preset picker in the app (the M3 settings, built with React Aria per TY721; the BG-17
  playground switches presets through its URL).
- The SVG board, its overlay and ADR-007 (BG-15); the playground, visual baselines and axe
  scans (BG-17).
- A `ThemeV2` and migrations; radial gradients, more patterns or more textures.

## Technical Approach

- **Data first (ADR-008).** A theme is a `ThemeV1` value, parsed by one Zod schema in
  `src/domain/theme`. Presets go through the same schema when their module loads, so a
  preset that does not validate fails every test that imports it.
- **Tokens as variables.** `COLOR_TOKENS` is the single list of colour tokens; the CSS
  variable name is derived from the token id (`ui.textMuted` → `--theme-ui-text-muted`).
  `toCssVariables` produces the variables, and `ThemeProvider` sets them inline on the
  element it renders, so themes are scoped to a subtree: the playground can show six
  presets side by side and the M3 editor can preview a theme inside the settings page.
- **Tailwind reads the same variables.** `@theme inline` in `src/styles/theme.css` maps
  `--color-<token>` to `var(--theme-<token>)`. `inline` makes utilities use the variable
  directly, so they resolve against the nearest provider. A unit test keeps the mapping
  and `COLOR_TOKENS` in step.
- **Backgrounds (L001).** One CSS `background` value per theme, in `--theme-background`:
  a colour, a `linear-gradient`, layered gradients for patterns, or a texture `url()` over
  the base colour.
- **Contrast (L002, L003).** WCAG 2.x maths in the domain; the requirements are data, so
  the M3 editor can show the same checks as warnings. Tests prove every preset passes.
- **Default theme.** Until preferences exist (M3), the shell derives its preset from the
  system colour scheme with `useSyncExternalStore` (TY713, TY714); nothing is stored.
- **Libraries.** Zod 4 (runtime), Tailwind v4 (build), fast-check (tests). No state
  library: there is no theme state to share yet (Q009).

### Related ADRs

- `ADR-008-theme-system.md` (new): the theme system this spec implements.
- `ADR-002-layering-and-package-boundaries.md`: `src/domain` is pure; imports flow
  `app` → `shared` → `domain`.
- `ADR-006-contract-codegen.md`: Zod validates data at the boundary; generated schemas
  will use Zod 4 too.
- ADR-007 (SVG board with an HTML overlay, BG-15) consumes the tokens.

### Code Quality Considerations (Coding Standards IDs)

- **Domain** (`src/domain/theme`): TY100, TY101, TY105, TY106, TY107, TY108, TY109, TY300,
  TY301, TY302, TY303, TY400, TY403, TY404, TY405; Y100, Y300, Y312, Y314; avoid TZ100,
  TZ102, TZ103, TZ106, TZ107, TZ203, Z113.
- **React** (`src/shared/theme`, `src/app`): TY700 (function components, `.tsx` files
  export components only), TY701, TY702 (pure render: variables computed from props),
  TY703 (CSS mapping lives in the domain), TY705 (provider in `shared`, shell in `app`),
  TY706 (readonly props, `children`), TY710 and TY713 (no stored theme state; the preset is
  derived), TY714 (`useSyncExternalStore` for the media query, no effect), TY720, TY722,
  TY730, TY731; avoid TZ400, TZ404, TZ410, TZ421.
- **Tests**: Y415 (test first), Y414 and Y404 (fast-check and parametrised tests), TY602,
  TY603, TY605, TY740 (role and name queries; the theme root, which has no role or name, is
  found by test id, as TY740 allows), TY741 (`matchMedia` is a platform shim in
  `src/test/setup.ts`); avoid Z300, Z303, TZ423, TZ424.

## Detailed Component Design

- **C001-HEX-COLOR** (`src/domain/theme/hex-color.ts`): the colour value type.
  - **A001-IS-HEX-COLOR**: `isHexColor(value: unknown): value is HexColor`, true for
    `#` and six lower-case hex digits.
  - **A002-TO-HEX-COLOR**: `toHexColor(value: string): HexColor` lower-cases, then
    checks; throws a `RangeError` naming the value otherwise.
  - **A003-HEX-COLOR-SCHEMA**: `HEX_COLOR_SCHEMA`, the Zod schema for one colour (F001).
  - **Follows:** TY107, TY404. **Avoids:** TZ103.
- **C002-THEME-SCHEMA** (`theme-schema.ts`): the versioned schema and its parser.
  - **A004-THEME-V1-SCHEMA**: `THEME_V1_SCHEMA`, built from closed, read-only objects;
    `ThemeV1` is its output type and `ThemeV1Input` its input type (the JSON shape).
  - **A005-PARSE-THEME**: `parseTheme(input: unknown): ThemeParseResult` (M006). Zod issues
    become `ThemeIssue`s: the path is joined with dots and `[index]`; an unknown-field issue
    becomes one issue per field; a missing field reads "is missing".
  - **A006-FORMAT-THEME-ISSUE**: `formatThemeIssue(issue): string`, `<path>: <message>`.
  - Constants: `THEME_V1_VERSION`, `THEME_NAME_MAX_LENGTH`, `MARKER_SHAPES`,
    `BACKGROUND_PATTERNS`, `BACKGROUND_IMAGES`, `GRADIENT_ANGLE`, `GRADIENT_STOP_COUNT`,
    `PATTERN_SIZE` (bounds as frozen objects).
  - **Follows:** TY105, TY106, TY403, TY405. **Avoids:** TZ107.
- **C003-COLOR-TOKENS** (`theme-tokens.ts`): the token catalogue.
  - **A007-COLOR-TOKENS**: `COLOR_TOKENS: readonly ColorToken[]` (M005); `ColorTokenId` is
    a template-literal union derived from `ThemeV1`, so a misspelt id fails to compile
    (TY108).
  - **A008-CSS-VARIABLE-OF**: `cssVariableOf(id: ColorTokenId): ThemeCssVariable`.
  - `BACKGROUND_CSS_VARIABLE` is `--theme-background`.
- **C004-THEME-CSS** (`theme-css.ts`): from a theme to CSS.
  - **A009-TO-CSS-VARIABLES**: `toCssVariables(theme, imageUrls)` (F006).
  - **A010-BACKGROUND-TO-CSS**: `backgroundToCss(background, imageUrls): string` (L001).
  - **A011-COLOR-SCHEME-OF**: `colorSchemeOf(theme): ColorScheme` (F007).
  - `BackgroundImageUrls` is a read-only record from texture id to URL, injected by the
    caller so the domain does no I/O (Y103).
- **C005-CONTRAST** (`contrast.ts`): WCAG maths.
  - **A012-RELATIVE-LUMINANCE**: `relativeLuminance(color: HexColor): number`, 0 to 1.
  - **A013-CONTRAST-RATIO**: `contrastRatio(a: HexColor, b: HexColor): number`, 1 to 21,
    unrounded (WCAG forbids rounding up to pass).
- **C006-THEME-CONTRAST** (`theme-contrast.ts`): the requirements.
  - **A014-CHECK-THEME-CONTRAST**: `checkThemeContrast(theme, level)` (L003, M007).
  - `CONTRAST_MINIMUMS`: `standard` is text 4.5 and graphics 3; `enhanced` is 7 for both.
- **C007-THEME-PRESETS** (`theme-presets.ts`): the six presets.
  - **A015-THEME-PRESETS**: `THEME_PRESETS: readonly ThemePreset[]` (M008).
  - **A016-GET-THEME-PRESET**: `getThemePreset(id: ThemePresetId): ThemePreset`.
  - **A017-IS-THEME-PRESET-ID**: `isThemePresetId(value: unknown): value is ThemePresetId`.
  - **A018-DEFAULT-THEME-PRESET**: `defaultThemePreset(scheme: ColorScheme): ThemePreset`.
  - Each preset is written as `ThemeV1Input` (compile-time shape check) and parsed when
    the module loads; an invalid preset throws an error naming the preset and the field.
- **C008-THEME-PROVIDER** (`src/shared/theme/ThemeProvider.tsx`, `theme-context.ts`,
  `use-theme.ts`).
  - **A019-THEME-PROVIDER**: `ThemeProvider({ theme, className?, children })`: provides the
    theme through context and renders
    `<div data-testid="theme-root" className="text-ui-text …" style={…}>`, where the style
    is `toCssVariables(theme, BACKGROUND_IMAGE_URLS)` plus
    `background: var(--theme-background)` and `colorScheme`. Pure render; the React
    Compiler memoises the style.
  - **A020-USE-THEME**: `useTheme(): ThemeV1`; throws `Error("useTheme() needs a
    ThemeProvider above it.")` outside a provider.
  - **Follows:** TY700, TY702, TY703, TY706, TY730. **Avoids:** TZ400, TZ404.
- **C009-PREFERRED-COLOR-SCHEME** (`use-preferred-color-scheme.ts`).
  - **A021-USE-PREFERRED-COLOR-SCHEME**: `usePreferredColorScheme(): ColorScheme`, with
    `useSyncExternalStore` over `matchMedia("(prefers-color-scheme: dark)")`; module-level
    `subscribe` and `getSnapshot` keep the subscription stable (TY714).
- **C010-BACKGROUND-IMAGES** (`src/shared/theme/background-images.ts`,
  `src/shared/theme/textures/felt.svg`, `walnut.svg`): `BACKGROUND_IMAGE_URLS` maps each
  texture id to its Vite asset URL. Textures are grey-scale `feTurbulence` noise with a low
  alpha and `stitchTiles="stitch"`, so they tile and take the base colour underneath.
- **C011-APP-SHELL** (`src/app/App.tsx`): derives the preset from the system colour scheme
  and renders the landing text on a `bg-ui-surface` card with a `border-ui-border` border.
- **C012-TAILWIND-THEME** (`vite.config.ts`, `src/styles/global.css`,
  `src/styles/theme.css`): the Vite plugin; `@import "tailwindcss"` and the theme mapping;
  the base styles move into `@layer base`, and the old fixed colours and the dark-mode media
  query go, since the active theme now supplies the colours.

**L001-BACKGROUND-CSS**: `solid` → the colour. `gradient` → `linear-gradient(<angle>deg,
<stops…>)`. `pattern` with size `s`, ink `i` and base `c`: `dots` →
`radial-gradient(circle, i <s/8>px, transparent <s/8 + 1>px) 0 0 / <s>px <s>px, c`;
`grid` → two 1 px `linear-gradient` lines (0 and 90 degrees) on an `s` tile, then `c`;
`stripes` → `repeating-linear-gradient(45deg, i 0 <s/4>px, transparent <s/4>px <s>px), c`.
`image` → `url("<escaped URL>"), c`. The switches are exhaustive (TY400).

**L002-WCAG-LUMINANCE-AND-CONTRAST**: each sRGB channel `c = v / 255` is linearised as
`c / 12.92` when `c ≤ 0.04045`, else `((c + 0.055) / 1.055) ^ 2.4`;
`L = 0.2126 R + 0.7152 G + 0.0722 B`; the ratio is `(L1 + 0.05) / (L2 + 0.05)` with
`L1 ≥ L2`.

**L003-CONTRAST-REQUIREMENTS**: two categories, text and graphic. When a check lists
several foreground tokens (a fill and its rim), the best of them counts: an outline with
enough contrast makes a shape visible (WCAG 1.4.11).

| Check | Category | Foreground | Background |
|---|---|---|---|
| UI text | text | `ui.text` | `ui.surface` |
| Muted UI text | text | `ui.textMuted` | `ui.surface` |
| Text on the accent | text | `ui.onAccent` | `ui.accent` |
| Cube value | text | `cube.text` | `cube.face` |
| Pips, per side | text | `dice.<side>.pip` | `dice.<side>.face` |
| Accent | graphic | `ui.accent` | `ui.surface` |
| Focus on surfaces | graphic | `ui.focus` | `ui.surface` |
| Focus on the board | graphic | `ui.focus` | `board.bed` |
| Odd points, even points | graphic | `points.odd`, `points.even` | `board.bed` |
| Highlight | graphic | `board.highlight` | `board.bed` |
| Checkers, per side and surface | graphic | `checkers.<side>.fill` or `.edge` | `points.odd`, `points.even`, `board.bed`, `board.bar`, `board.tray` |
| Dice, per side | graphic | `dice.<side>.face` or `.edge` | `board.bed` |
| Cube | graphic | `cube.face` or `cube.edge` | `board.tray` (trays and cube rail) |
| Marker, per side with a marker | graphic | `checkers.<side>.marker.color` | `checkers.<side>.fill` |
| Sides apart | graphic | `checkers.white.fill` | `checkers.black.fill` |

"Sides apart" also passes when the two sides' marker shapes differ, so the sides can be
told apart by shape alone (TY722). That makes 28 checks when both sides carry markers and
26 when neither does.

## Data Model

- **M001-HEX-COLOR**: `HexColor`, a string branded by a unique symbol (as BG-14 brands its
  values): `#` and six lower-case hex digits. **V001-HEX-ONLY**: F001.
- **M002-THEME-V1**: the theme. Every object is closed (V003) and read-only.

  | Field | Type | Notes |
  |---|---|---|
  | `version` | `1` | V002 |
  | `name` | string | 1 to 40 characters after trimming (V004) |
  | `ui` | `surface`, `text`, `textMuted`, `accent`, `onAccent`, `border`, `focus` | colours |
  | `board` | `frame`, `bed`, `bar`, `tray`, `highlight` | colours; `tray` also colours the cube rail |
  | `points` | `odd`, `even` | colours, by the viewer's point numbers |
  | `checkers.white`, `checkers.black` | `fill`, `edge`, `marker` (M004) | colours |
  | `dice.white`, `dice.black` | `face`, `pip`, `edge` | colours |
  | `cube` | `face`, `text`, `edge` | colours |
  | `background` | M003 | |

- **M003-THEME-BACKGROUND**: a discriminated union on `kind` (TY106):
  `{ kind: "solid", color }`, `{ kind: "gradient", angle, stops }`,
  `{ kind: "pattern", pattern, color, ink, size }`, `{ kind: "image", image, color }`.
  **V005-BACKGROUND-BOUNDS**: integer angle 0 to 359; 2 to 5 stops; integer size 4 to 64;
  `pattern` in `dots | grid | stripes`; `image` in `felt | walnut`.
- **M004-CHECKER-MARKER**: `{ shape, color }`, `shape` in
  `none | dot | ring | cross | diamond`. The board draws the shape in `color` on every
  checker of the side; `none` draws nothing (Q006).
- **M005-COLOR-TOKEN**: `{ id, group, cssVariable, tailwindColor, description, read }`.
  The 29 ids, in order: `ui.surface`, `ui.text`, `ui.textMuted`, `ui.accent`,
  `ui.onAccent`, `ui.border`, `ui.focus`; `board.frame`, `board.bed`, `board.bar`,
  `board.tray`, `board.highlight`; `points.odd`, `points.even`; `checkers.white.fill`,
  `checkers.white.edge`, `checkers.white.marker.color`, and the same for `black`;
  `dice.white.face`, `dice.white.pip`, `dice.white.edge`, and the same for `black`;
  `cube.face`, `cube.text`, `cube.edge`. **V006-TOKEN-NAMES**: the CSS variable is
  `--theme-` plus the id with dots as dashes and camel case as kebab case; the Tailwind
  colour is the same without the prefix; both are unique.
- **M006-THEME-PARSE-RESULT**: `{ ok: true; theme: ThemeV1 }` or
  `{ ok: false; issues: readonly [ThemeIssue, ...ThemeIssue[]] }`;
  `ThemeIssue = { path: string; message: string }` (TY403).
- **M007-CONTRAST-CHECK**: `{ id, category, description, foreground, background, ratio,
  minimum, passes }`; `foreground` and `background` are token ids, so the M3 editor can
  point at the fields to change.
- **M008-THEME-PRESET**: `{ id: ThemePresetId; theme: ThemeV1; contrastLevel }`; ids
  `classic-tournament`, `walnut-and-brass`, `midnight`, `nordic-minimal`,
  `colour-blind-safe`, `high-contrast`.

## Testing Strategy

**Unit Test Scenarios**

- **U001-HEX-ACCEPTS-AND-NORMALISES**: six-digit colours in any case are accepted and
  lower-cased (F001, E001).
- **U002-HEX-REJECTS-OTHER-FORMS**: parametrised over the values of E002 (F001).
- **U003-SCHEMA-ACCEPTS-PRESETS**: every preset, as JSON, parses back to itself (S003).
- **U004-SCHEMA-REJECTS-NON-HEX-PER-TOKEN**: for every token of `COLOR_TOKENS` and several
  non-hex values, parsing fails with one issue at the token's path (S001, F004).
- **U005-SCHEMA-STRUCTURE-ERRORS**: unknown fields, missing fields, other versions,
  non-objects and name bounds are named (E003 to E006, E010).
- **U006-SCHEMA-BACKGROUNDS**: each background kind parses; stop counts, ranges and
  unknown kinds, patterns and textures are rejected at their paths (F003, E007 to E009).
- **U007-PARSED-THEME-FROZEN**: a parsed theme and its nested objects are frozen (N002).
- **U008-TOKEN-CATALOGUE**: 29 unique ids in order; variables and Tailwind names follow
  V006; each accessor reads the value at its id's path; the ids cover every colour of a
  theme (F005).
- **U009-CSS-VARIABLES**: one variable per token plus the background, valued from the
  theme (F006).
- **U010-BACKGROUND-CSS**: the exact CSS of each kind and pattern, and URL escaping (L001,
  E014).
- **U011-COLOR-SCHEME**: light and dark surfaces, and the threshold (F007).
- **U012-CONTRAST-MATHS**: black on white is 21, a colour on itself is 1, `#777777` on
  white is about 4.48, and the ratio is symmetric (F008).
- **U013-CONTRAST-CHECKS**: on hand-made themes, a failing pair is reported with its
  tokens; a rim rescues a fill; markers make "sides apart" pass and get their own check;
  the enhanced level uses 7 (F009, E015).
- **U014-PRESETS**: six presets in display order with their names; ids are unique;
  `getThemePreset`, `isThemePresetId` and `defaultThemePreset` (F010, F011).
- **U015-PRESETS-MEET-THEIR-LEVEL**: every check passes at each preset's level; High
  Contrast is `enhanced`, the others `standard` (S006).
- **U016-PROVIDER-SETS-VARIABLES**: the theme root carries every variable, the background
  and the colour scheme; `className` is applied (F012).
- **U017-PROVIDER-SWITCHES-IN-PLACE**: re-rendering with another theme changes the
  variables on the same element, and text typed into a field inside survives (S004).
- **U018-NESTED-PROVIDERS**: the inner theme applies inside it, the outer one outside
  (E011).
- **U019-USE-THEME**: a component inside reads the theme; outside, `useTheme` throws
  (F013, E013).
- **U020-PREFERRED-COLOR-SCHEME**: `light` by default, `dark` when the media query
  matches, and it follows changes (F014).
- **U021-APP-SHELL**: the heading renders; Classic Tournament in light mode; switching the
  system to dark re-themes the same element with Midnight (F015, E012).

**Integration Test Scenarios**

- **I001-PROPERTY-JSON-ROUND-TRIP**: fast-check: any valid theme survives
  `JSON.stringify` then `parseTheme` unchanged (S007).
- **I002-PROPERTY-NON-HEX-REJECTED-AT-PATH**: fast-check: replacing any one colour of a
  valid theme with a non-hex string fails at exactly that token's path (S001).
- **I003-PROPERTY-CSS-VARIABLES**: fast-check: for any valid theme, the variables hold
  exactly the theme's colours and nothing but hex colours (N004).
- **I004-PROPERTY-CONTRAST**: fast-check: ratios lie in [1, 21], are symmetric, and black
  and white bound every colour (F008).
- **I005-EVERY-PRESET-THROUGH-THE-PROVIDER**: each preset rendered through `ThemeProvider`
  sets every token's variable to the preset's colour (S002, S003).
- **I006-TAILWIND-MAPPING**: `src/styles/theme.css` maps exactly the tokens of
  `COLOR_TOKENS` to their variables, inside `@theme inline`, after removing the default
  palette (F016).
- **I007-BUILD**: `npm run build` compiles the Tailwind utilities the shell uses, and only
  token colours (F016, manual check of `dist`).

**Test Data Requirements**

- **T001-THEME-ARBITRARIES**: `src/test/arbitraries/theme.ts`: hex colours, valid themes
  (every background kind, marker shapes, names) and non-hex strings.
- **T002-MATCH-MEDIA-SHIM**: `src/test/match-media.ts`, installed by `src/test/setup.ts`:
  a `matchMedia` that knows `prefers-color-scheme`, can be switched, and is reset after
  each test (TY741).
- **T003-PRESETS**: the six presets serve as realistic valid themes.

## Risk Assessment

- **R001-TAILWIND-BASE-STYLES**: Tailwind's preflight resets element styles. Impact: low.
  Probability: certain. Mitigation: the shell styles itself with utilities, and the base
  styles sit in `@layer base` so utilities can override them.
- **R002-THIN-CONTRAST-MARGINS**: some graphic checks pass with little margin (Midnight's
  points at about 3.07). Impact: medium (a tweak could break axe). Mitigation: U015 fails
  the build on any regression.
- **R003-PORTALS-OUTSIDE-THE-THEME**: overlays rendered in a portal at `document.body`
  would sit outside the theme root and lose its variables. Impact: medium (M2 dialogs).
  Mitigation: ADR-008 says overlays render inside the theme root (React Aria's portal
  container); no portal exists yet.
- **R004-PARALLEL-BRANCHES**: BG-14 and BG-15 also touch `package.json`, the lockfile,
  `vite.config.ts` and the frontend README. Impact: low. Mitigation: the same pinned
  `fast-check` and the same coverage block as BG-14; a lockfile conflict is resolved by
  re-running `npm install`.
- **R005-SCHEMA-FREEZE**: once themes are stored (M3), changing a token means a ThemeV2 and
  a migration. Impact: medium. Mitigation: the token set covers BG-15 and BG-27
  (highlight); ADR-008 states the versioning rule.
- **R006-PRESET-DRIFT**: a preset edited without checking contrast. Mitigation: U015 and
  the module-load parse.

## Open Questions

All questions were decided while writing this spec (non-interactive run). Q001, Q006,
Q008, Q009, Q011 and Q012 need the owner's confirmation.

### Q001-TAILWIND-NOW

**Question:** Should BG-16 install Tailwind v4, or leave it to BG-15's overlay?

**Decision:** Install `tailwindcss` and `@tailwindcss/vite` 4.3.5 now (dev dependencies),
map every token in `src/styles/theme.css` with `@theme inline`, and remove the default
palette (`--color-*: initial`).

**Rationale:** the acceptance criteria say the tokens map onto CSS variables used by
Tailwind v4, and blueprint Decision 8 is "CSS-variable tokens … with Tailwind v4 reading
the variables". Removing the default palette turns "every colour comes from a token"
(BG-15's criterion) into something the build enforces.

**Impact:** BG-15 finds Tailwind ready; `bg-red-500` and other palette classes generate
nothing. `fill-*` and `stroke-*` utilities work for the SVG board.

### Q002-TOKEN-SET-AND-NAMES

**Question:** Which tokens, and how are they named?

**Decision:** the 29 colours of M005. No token for point numbers (the 0.3 D frame is too
narrow for text at phone size); `board.highlight` is included for BG-15's optional
highlights and BG-27; the trays and the cube rail share `board.tray`. CSS variables are
`--theme-<id in kebab case>`, Tailwind colours the same without `--theme-`. The token
groups name the sides `white` and `black`, like BG-14's `Side`; once BG-14 merges, the
theme can reuse that type.

**Rationale:** the set covers everything the board and the shell draw, and nothing
speculative (Z113). Names derived mechanically from the schema path are predictable for
the board code and the M3 editor.

**Impact:** a new token later means a schema change (Q004).

### Q003-HEX-FORMAT

**Question:** Which hex forms are accepted?

**Decision:** only `#rrggbb`, in any case, stored in lower case.

**Rationale:** "hex colours only" (FR-403). Alpha would make contrast depend on what lies
underneath, and shorthand adds forms without adding colours. `<input type="color">`
produces exactly this form, which suits the M3 editor.

**Impact:** imported themes with `#fff` are rejected with the field named.

### Q004-CLOSED-AND-VERSIONED

**Question:** Are unknown fields tolerated, and when does the version change?

**Decision:** every object is closed; `version` is the literal `1`. A change that would
reject or reinterpret a stored V1 theme (adding, removing or renaming a token) creates
`ThemeV2` with a migration from V1; widening an enum (a new texture or pattern) stays in
V1. V1 is frozen from the first release that stores or shares themes (M3); until then it
may still change in place.

**Rationale:** blueprint Decision 8: "adding a token needs a schema version". A closed
schema names stray or misspelt fields instead of ignoring them, and keeps arbitrary data
out of the theme.

**Impact:** ADR-008 records the rule; `parseTheme` will dispatch on `version` when V2
exists.

### Q005-BACKGROUNDS

**Question:** What do the four background kinds hold?

**Decision:** M003 and L001. Textures are app assets chosen by id, translucent, and
tinted by the theme's base colour; patterns are CSS gradients drawn from two colours and
a size.

**Rationale:** no URL or free CSS ever enters a theme (N004), one texture serves any
colour, and patterns need no image at all.

**Impact:** two SVG textures ship with the app; more can be added in V1 (Q004).

### Q006-CHECKER-MARKERS

**Question:** How does the Colour-blind Safe preset tell the sides apart without colour?

**Decision:** each side has a marker `{ shape, color }`; the board draws the shape on every
checker of that side. Colour-blind Safe uses a black dot on orange and a white cross on
blue; the other presets use `none`. The shape is not a colour, so the board reads it with
`useTheme()`.

**Rationale:** Okabe–Ito orange and blue differ in hue for every common colour-vision
deficiency, but their contrast is only 2.3:1; a shape makes the side readable even
without colour (TY722).

**Impact:** BG-15 draws the marker shapes.

### Q007-CONTRAST-REQUIREMENTS

**Question:** Which contrast checks must presets pass?

**Decision:** L003, at two levels: `standard` (text 4.5:1, graphics 3:1, WCAG 1.4.3 and
1.4.11) for every preset, and `enhanced` (7:1 for every check) for High Contrast. Ratios
are compared unrounded.

**Rationale:** the ticket asks only that presets pass axe (BG-17), but axe cannot judge
the SVG drawing; these checks cover the board as well, and the M3 editor will show the
same checks as warnings.

**Impact:** a preset change that breaks a check fails U015.

### Q008-SCOPED-PROVIDER

**Question:** Do the variables go on `:root` or on an element?

**Decision:** on the element `ThemeProvider` renders, together with `background` and
`color-scheme`; it accepts `className` for layout.

**Rationale:** the playground shows six presets at once and the M3 editor previews a
theme inside a page that has another one; scoped variables allow both, and nested
providers just work.

**Impact:** overlays rendered in portals must render inside a theme root (R003).

### Q009-ACTIVE-THEME-IN-M1

**Question:** Where does the active theme live until preferences persist (M3)?

**Decision:** nowhere: the shell derives it from the system colour scheme (Classic
Tournament when light, Midnight when dark) with `usePreferredColorScheme`. No preset
picker and no store yet.

**Rationale:** it keeps the current light and dark behaviour of the shell. A picker is a
settings control that TY721 builds with React Aria Components, which belong with the M3
settings, and the playground (BG-17) already switches presets. A Zustand store (TY712)
arrives with the preferences service that owns the stored choice. Switching the system
colour scheme demonstrates S004 in the real app.

**Impact:** M3 adds the player's choice on top of this default.

### Q010-THEME-CONTEXT

**Question:** How do components read what CSS cannot carry?

**Decision:** `ThemeProvider` also provides the theme through React context, read with
`useTheme()`, which throws outside a provider.

**Rationale:** the theme changes rarely, and the marker shape is a rendering choice, not a
style; failing loudly outside a provider catches a missing provider at once.

**Impact:** components that use `useTheme()` are tested inside a provider.

### Q011-PRESET-PALETTES

**Question:** What do the six presets look like?

**Decision:**

| Preset | Look | Page background |
|---|---|---|
| Classic Tournament | Green felt bed, ivory and black points, ivory and black checkers, dark leather frame | `felt` texture on deep green |
| Walnut & Brass | Dark walnut bed, brass and cream points, ivory and walnut checkers with brass rims, brass cube | `walnut` texture on brown |
| Midnight | Navy bed, periwinkle and violet points, pearl and burnt-amber checkers | Navy gradient |
| Nordic Minimal | Pale grey bed, slate and sage points, white and charcoal checkers | Light dot pattern |
| Colour-blind Safe | Okabe–Ito: orange (dot) and blue (cross) checkers, grey points, vermillion highlight, yellow cube | Light grey |
| High Contrast | Black bed, white and yellow points, white and black checkers with opposite rims | Black |

**Rationale:** each preset is distinct and passes its level (U015); the measured minimums
are in the plan's validation results.

**Impact:** BG-17's visual baselines record these colours.

### Q012-COVERAGE-GATE

**Question:** Is the `src/domain` 95% gate enforced on this branch?

**Decision:** yes: the same `thresholds` block as BG-14 in `vite.config.ts`, with the same
text so the two branches merge cleanly. `make test-frontend` is left alone: BG-14 switches
it to `test:coverage`. The `src/shared` gate (90% in `AGENTS.md`) is not added yet: the new
`src/shared/theme` code reaches 100% of lines and functions and 94% of statements, but 83%
of branches, because the React Compiler adds memo-cache branches that no behaviour can
reach (when every prop is unchanged, the compiled parent reuses the cached element and
React skips the provider).

**Rationale:** the gate must hold for the new domain code too. A branch gate on compiled
components needs a decision first: gate `src/shared` on lines, statements and functions,
or exclude the compiler's branches.

**Impact:** `npm run test:coverage` fails below 95% in `src/domain`. The owner decides how
the `src/shared` gate counts branches (it joins when the board lands, BG-15).

### Q013-ZOD-IN-THE-DOMAIN

**Question:** Classic `zod` or `zod/mini`, and may the domain depend on it?

**Decision:** classic `zod` 4.6.7, imported by `src/domain/theme`.

**Rationale:** the ticket asks for a Zod schema; Zod is pure (no I/O), so ADR-002's rule
for `src/domain` holds. The classic API reads better than the mini one and matches the
schemas Hey API will generate (ADR-006).

**Impact:** measured on the production build, Zod is about 86 kB of the 325 kB of
minified JavaScript (React DOM is 206 kB). Worth revisiting with `zod/mini` if the
performance budgets of M6 need it; the generated client (BG-25) brings Zod in anyway.

### Q014-BOARD-INTEGRATION-TEST

**Question:** The ticket's integration test renders the board with each preset, but the
board is BG-15. What does BG-16 test?

**Decision:** I005 renders every preset through the provider; BG-15 renders the board
inside it, and BG-17 renders every fixture in every preset with axe and visual baselines.

**Rationale:** BG-16 must not wait for BG-15 (they are parallel tickets).

**Impact:** the board-level check lands with BG-15 and BG-17.
