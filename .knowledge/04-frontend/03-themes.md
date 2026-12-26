# Themes

A theme is data. The decision is ADR-008 (the theme system, in the Architecture chapter); this page says what a theme holds, how it is applied, chosen, designed and shared.

## What a theme is

`src/domain/theme/` defines themes with Zod as its only package; `src/shared/theme/` applies them.

- **`ThemeV1`** is a versioned, closed schema: a `name`, colour tokens in six groups (the interface, the board, the points, the checkers, the dice, the doubling cube) and a page background. Colours are hex only. `parseTheme(json)` returns the frozen theme, or every issue with its field, such as `checkers.white.fill: expected a hex colour such as #1a2b3c, got "white"`. A theme enters the app only through `parseTheme`.
- **Backgrounds** are solid, a linear gradient of two to five colours, a pattern (dots, grid or stripes in an ink colour on a base colour) or an image (the `felt` or `walnut` texture, tinted). A theme holds no URL and no CSS.
- **Checker markers.** Each side may carry a dot, ring, cross or diamond, so the sides differ by more than colour.
- **Presets.** Classic Tournament, Walnut & Brass, Midnight, Nordic Minimal, Colour-blind Safe (Okabe and Ito's orange and blue, with dot and cross markers) and High Contrast. Until a guest chooses, the app shows Classic Tournament when the system is light and Midnight when it is dark.
- **Contrast.** `checkThemeContrast(theme, level)` measures text, controls, focus, points, checkers on every surface, dice, the cube, markers and whether the sides can be told apart. Every preset passes the standard level (text 4.5:1, graphics 3:1) and High Contrast passes the enhanced level (7:1 for everything); a test fails otherwise.
- **`ThemeV1` is frozen.** Themes are stored and shared, so a test holds stored V1 themes of every background kind and fails if the schema stops accepting one. A change that would reject a stored theme needs a `ThemeV2` and a migration.

## Applying a theme

`ThemeProvider` sets one CSS variable per token on the element it renders, paints the background, sets `color-scheme` and provides `useTheme()`. Providers nest and sit side by side, so the settings page can show each preset's strip of colours in a provider of its own, and a new theme re-themes the same element without a reload.

**Never write a literal colour.** In HTML use the Tailwind colours mapped from the tokens (`bg-ui-surface`, `text-ui-text-muted`, `border-ui-border`); Tailwind's default palette is removed, so `bg-red-500` does not compile. In SVG use `fill-points-odd` or `var(--theme-points-odd)`. The variable of a token is `--theme-` followed by its path in kebab case, such as `--theme-checkers-white-fill`.

## Choosing a theme

`Preferences` (`src/shared/preferences`) is the one service that owns a guest's choices, in a Zustand vanilla store: the theme choice (`system`, a preset or `custom`), the saved custom theme, the animation speed, the sound, whether the room announces commentary, and the last new-game form.

- **Storage.** After each change the state is written to the browser's `localStorage` under `bg.preferences.v1`. Another browser, or a cleared site, starts from the defaults; nothing goes to the server (ADR-010: guests only).
- **Reading is parsing.** The envelope is read with Zod and each part falls back on its own: a theme that no longer parses, a preset that no longer exists or a `custom` choice without a theme means "follow the system", while the speed and sound stay. Text that is not JSON, another version, or a storage that throws gives the defaults.
- **`/settings`** offers "Match my system", the six presets and, once saved, "Your theme", each with a strip of its colours, then the speed, the sound and the announcement of commentary. The widgets are native radios in fieldsets, so names, states and arrow keys come with the platform.

## The theme editor

`/settings/theme` is where a guest designs a theme.

- **Start from** any preset, the saved theme or an imported one; the copy is named `<name> (custom)`. Every colour token is edited by group with a hex field and the browser's colour picker, with each side's marker and the background.
- **The draft is a reducer.** Every edit goes through `parseTheme`: a valid text replaces the colour; a refused one stays in the field as typed, with a message that names the field, while the preview keeps the last valid colour. Saving waits until no field is refused.
- **The preview** draws the board, both dice, the cube and a sample of the interface inside a nested `ThemeProvider`; it is decorative, and the page keeps the guest's own theme.
- **Contrast** lists each failing check at the standard or enhanced level, with its ratio, the minimum it misses and the tokens involved. Warnings do not block saving.
- **Colour-blind simulation.** "Preview as" redraws the preview through protanopia, deuteranopia, tritanopia or greyscale, with Machado, Oliveira and Fernandes' matrices (2009, severity 1.0) applied to linear sRGB. It approximates one common condition and is not a verdict; the contrast panel stays on the real colours.
- **Export and import.** A theme leaves the browser as a JSON file (at most 16,384 characters) or as a link, `/settings/theme#theme=v1.<payload>`, whose payload is compact JSON in base64url (at most 4,096 characters). The payload is in the URL's fragment, which no server receives. An import enters through `parseTheme` like any untrusted data and is refused with every failing field named.

## Adding a token

1. Add the field to the schema; the compiler then asks for it in the token table.
2. Add its line to `src/styles/theme.css`; a test fails until you do.
3. Give it a colour in every preset, and a contrast requirement if it carries meaning.
4. Because themes are stored and shared, this is a new schema version with a migration from V1; the frozen-theme test fails until it is one. Add the token to the editor's labels.
