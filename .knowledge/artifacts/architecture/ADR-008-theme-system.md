# ADR-008: Theme system

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (where the theme code lives), [ADR-006](ADR-006-contract-codegen.md) (Zod at the boundaries); ADR-007, SVG board with an HTML overlay (planned, BG-15), draws the board from these tokens

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-16/spec.md`, `.knowledge/artifacts/tickets/BG-16/plan.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 8)

## Context

Players pick one of six presets: Classic Tournament, Walnut & Brass, Midnight, Nordic Minimal, Colour-blind Safe and High Contrast (FR-402). From M3 they can also design their own theme with a live preview, import and export it as JSON or a link, and keep it in their preferences (FR-409, FR-410). Every preset must pass axe (FR-412), and the platform promises colour-blind-safe and high-contrast themes.

The board is an SVG drawing with an HTML overlay for input (ADR-007, planned); the rest of the interface uses Tailwind v4. A dev playground shows every board fixture in every preset side by side, and the M3 editor previews a theme inside a settings page that wears another one.

A theme that players write and share is untrusted data. Free CSS cannot be validated and can inject anything into the page; CSS written per theme cannot support user themes (blueprint Decision 8).

## Decision

1. **Themes are data.** A theme is a `ThemeV1` value, validated by one Zod schema in `frontend/src/domain/theme/`. The built-in presets are written in the same JSON format and go through the same schema.
2. **Hex colours only, in a closed, versioned schema.** Every colour is `#rrggbb` (any case on input, stored in lower case). Every object is closed, so an unknown field is an error, and `version` is `1`. A rejected theme comes back with every faulty field named, such as `checkers.white.fill`.
3. **Tokens.** A theme has 29 colour tokens in six groups (UI chrome, board, points, checkers, dice, cube) and a page background. The background is a solid colour, a linear gradient, a pattern (dots, grid or stripes, drawn with CSS gradients) or a built-in texture tinted by a theme colour. Textures are chosen by id: no URL and no free CSS ever enters a theme. Each side's checkers can carry a marker shape, so the sides can differ by more than colour.
4. **CSS variables, scoped to a subtree.** Each token becomes a `--theme-<group>-<name>` variable, and the background becomes `--theme-background`. A `ThemeProvider` sets them inline on the element it renders, together with the background and the theme's `color-scheme`, and provides the theme to `useTheme()` for what CSS cannot carry, such as the marker shapes. Providers nest and can sit side by side; a new theme re-themes the same element in place.
5. **The board and Tailwind read the variables.** The SVG board uses `var(--theme-…)` directly or through Tailwind's `fill-*` and `stroke-*` utilities. Tailwind v4 maps every token to a colour with `@theme inline` in `frontend/src/styles/theme.css`, and Tailwind's default palette is removed, so a colour that is not a token does not compile.
6. **Contrast is checked in code.** WCAG 2.x requirements cover text, controls, focus indicators, points, checkers on every surface they stand on, dice, the cube, markers, and telling the sides apart (by contrast or by marker shape). Every preset passes the standard level (text 4.5:1, graphics 3:1); High Contrast passes the enhanced level (7:1 for everything). Unit tests enforce it, the M3 editor shows the same checks as warnings, and the playground runs axe (BG-17).
7. **Versioning.** A change that would reject or reinterpret a stored theme (adding, removing or renaming a token) creates `ThemeV2` with a migration from V1. Widening an enum, such as a new texture or pattern, stays in V1. V1 is frozen from the first release that stores or shares themes (M3); until then it may still change in place.
8. **The default theme.** Until players can choose (M3), the app shows Classic Tournament when the system is light and Midnight when it is dark.

## Rationale

- **Data over code.** Only option C of the blueprint lets players make, validate, export and share themes. Hard-coded CSS per theme cannot represent a user theme, and free user CSS can neither be validated nor made safe.
- **Hex only.** One colour form is the simplest thing to validate, it is what `<input type="color">` produces, and contrast can only be computed for opaque colours.
- **A closed schema.** A misspelt or stray field is reported instead of silently ignored, and nothing arbitrary can ride along in a stored theme.
- **Scoped variables rather than `:root`.** Variables on `:root` allow one theme per page; scoping them to the provider's element makes the playground's side-by-side presets and the editor's preview possible, and nesting comes free.
- **`@theme inline` rather than compiled variants.** Tailwind variants per theme (`data-theme` selectors generated at build time) cannot express a theme that only exists at runtime. Mapping Tailwind colours to the variables keeps one source of truth, and `inline` makes each utility resolve against the nearest provider.
- **Zod rather than a hand-written parser.** The schema is the type (`z.output`), issue paths come for free, and the generated contract code will use Zod as well (ADR-006).
- **Contrast in the domain.** axe can judge text on solid colours but not the SVG drawing; requirements expressed as data serve the tests now and the editor's warnings later.
- **Alternatives considered:**
  - *CSS-in-JS with a runtime theme object:* another runtime dependency, and Tailwind could not read the theme.
  - *Colours in OKLCH or with alpha:* richer, but the PRD asks for hex, and translucent colours make contrast depend on what lies beneath.
  - *Themes as partial overrides of a base theme:* smaller files, but a theme would then depend on defaults that can change underneath it.

## Consequences

### Positive

- Themes are plain JSON: validated, exported, shared and stored as they are.
- Any number of themes can live on one page, and switching a theme re-themes in place, without a reload.
- One list of tokens feeds the board, Tailwind, the docs and the editor, and a test keeps Tailwind's mapping in step with it.
- The accessibility of every preset is proven by tests, the board included.

### Negative

- Once themes are stored (M3), adding a token needs a new schema version and a migration.
- Overlays rendered in a portal outside the theme root lose the variables; dialogs and popovers must render inside it (for example through React Aria's portal container).
- Tailwind's default palette is gone, so every new colour needs a token first.
- The classic Zod API adds about 86 kB of minified JavaScript to the bundle; `zod/mini` is the fallback if the performance budgets of M6 need it.

### Neutral

- The presets live in code and are reviewed like code; their contrast is part of the test suite.
- The standard level is WCAG AA. Only High Contrast reaches 7:1 everywhere.

## Related Guidelines

**Guidelines (Y###, TY###) - what to follow:**

- **TY405-VALIDATE-BOUNDARIES**: imported and stored themes go through `parseTheme` before use.
- **TY107-BRANDED-TYPES**: `HexColor` is a brand, so only validated colours reach CSS.
- **TY106-DISCRIMINATED-UNIONS**: the background kinds are a union on `kind`.
- **TY722-NAMES-ROLES-AND-STATES**: state is never shown by colour alone, hence the checker markers.
- **TY705-LAYERED-REACT-CODE**: the theme data is pure TypeScript in `src/domain`; the provider lives in `src/shared`.
- **Y102-SEPARATION-OF-CONCERNS**: what a theme is (domain) is kept apart from how it is applied (React and CSS).

**Anti-patterns (Z###, TZ###) - what to avoid:**

- **TZ103-UNSAFE-TYPE-ASSERTION**: themes are parsed, never cast.
- **Z113-SPECULATIVE-GENERALITY**: the tokens cover what the board and the shell draw, nothing more.

## References

- `frontend/README.md` (the token table) and `frontend/src/domain/theme/`
- [WCAG 2.2: Contrast (Minimum), Non-text Contrast and Contrast (Enhanced)](https://www.w3.org/TR/WCAG22/#contrast-minimum)
- [Okabe and Ito: Color Universal Design](https://jfly.uni-koeln.de/color/)
- [Tailwind CSS: theme variables](https://tailwindcss.com/docs/theme)
