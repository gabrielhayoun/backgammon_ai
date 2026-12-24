# Spec: Theme editor with preview, contrast warnings and colour-blind simulation

**File:** `.knowledge/artifacts/tickets/BG-43/spec.md`
**Task ID:** BG-43
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-42-preset-picker`, uncommitted, after BG-42; Q001
to Q005 are worth the owner's confirmation)

---

## Overview

- **Summary.** Let players design their own theme (FR-409, UF-07). The editor starts from
  a preset, edits every colour token by group and the page background, shows a live board
  preview in the edited theme, lists the contrast warnings, re-draws the preview through a
  colour-blind simulation, and saves the theme in the browser through BG-42's preferences
  service. A theme leaves the browser only as a JSON file or a link that the player
  shares (ADR-010).
- **Problem.** The six presets cannot suit everyone (a particular colour-blindness, a
  wood the player likes, a low-vision need), and ADR-008 made themes data precisely so
  that players could write and share them. A theme that players write is untrusted data:
  every theme that enters goes through `parseTheme`.
- **Scope change (2026-12-24).** A saved theme lives in `localStorage`; sharing is a file
  or a link, never the server.

## Success Criteria

- **S001-EDIT-AND-SEE**: starting from any preset, a player changes a colour with a hex
  field or a colour picker and the preview re-draws at once; an invalid value names its
  field and leaves the preview on the last valid colour.
- **S002-WARNINGS**: the contrast panel lists each failing requirement of
  `checkThemeContrast` with its ratio, the minimum it misses and the tokens involved; a
  theme with warnings can still be saved.
- **S003-SIMULATION**: the preview can be seen as protanopia, deuteranopia, tritanopia or
  greyscale, by a pure transform tested on known colours.
- **S004-EXCHANGE**: a theme exports as a JSON file and as a link, and imports from a
  file, pasted JSON or a pasted or opened link; a malformed or oversize theme is refused
  with its failing field named; an opened link in a fresh browser shows the theme.
- **S005-SAVE**: Save applies the theme everywhere and survives a reload; nothing goes to
  the server.
- **S006-ACCESSIBLE**: everything works from the keyboard, every control has a label,
  axe reports no violation on the settings page and the editor in four browsers; a visual
  baseline of the editor's preview is committed.
- **S007-GATES**: `src/domain` ≥ 95%, `src/features` ≥ 80%; `make check` green.

## Requirements Analysis

**Functional Requirements**
- **F001-COLOUR-VISION** (`src/domain/theme/color-vision.ts`): `COLOR_VISIONS`
  (`protanopia`, `deuteranopia`, `tritanopia`, `greyscale`), `simulateColor(color,
  vision)` and `simulateTheme(theme, vision)`, which maps every colour token and every
  colour of the background through the transform; markers and shapes stay (Q002).
- **F002-DRAFT-REDUCER** (`src/domain/theme/theme-draft.ts`, TY715): `ThemeDraft` holds
  the starting theme, the current valid theme and the text of every edited field, with
  its message when the schema refuses it; `themeDraftReducer` handles `edit`,
  `set-background-kind`, `add-stop`, `remove-stop`, `load` and `reset` exhaustively. An
  edit goes through `parseTheme`: valid, it replaces the theme; invalid, it records the
  text and the message under the field's path and keeps the theme (Q001). The text is
  kept for valid edits too, so a name typed as `My ` keeps its trailing space while the
  theme holds it trimmed.
- **F003-EXCHANGE** (`src/domain/theme/theme-exchange.ts`): `formatThemeJson`,
  `parseThemeJson`, `encodeThemeLink`, `decodeThemeLink`, `themeFromHash` and
  `parseThemeImport`; every import returns a `ThemeParseResult` whose issues name the
  field (Q003).
- **F004-LINK-FORMAT**: `/settings/theme#theme=v1.<payload>`, the payload the theme's
  compact JSON in UTF-8, in base64url; at most 4,096 characters; the JSON file at most
  16,384 characters. The fragment never reaches a server (Q003).
- **F005-EDITOR-PAGE**: `/settings/theme`, linked from the settings page. A "Start from"
  list (the six presets, and "Your saved theme" when there is one), the name, one fieldset
  per token group (UI chrome, board, points, checkers, dice, cube) with a hex field and a
  colour picker per token, the marker shape of each side, and the background: its kind
  (solid, gradient, pattern, image) and the fields of that kind (Q007).
- **F006-LIVE-PREVIEW**: a board in the draft's theme, inside a nested `ThemeProvider`,
  with checkers on points, on the bar and borne off, both sides' dice and the cube; the
  page itself keeps the player's theme (ADR-008). The preview is decorative and inert
  (Q005).
- **F007-CONTRAST-PANEL**: the draft's `checkThemeContrast` at the chosen level
  (standard or enhanced): a count, the failing checks (description, ratio, minimum,
  tokens) and, in a disclosure, the passing ones (Q004).
- **F008-SIMULATION-SWITCH**: "Preview as": Normal vision and the four simulations; the
  preview draws the simulated theme, the contrast panel always judges the real one.
- **F009-SAVE**: Save calls `preferences.saveCustomTheme(draft.theme)`; disabled, with
  the invalid fields named, while any field is invalid; a status line says it saved.
  Warnings do not block it (Q004).
- **F010-EXPORT**: "Download JSON" saves `<name>.theme.json`; "Copy link" copies the link,
  which is also shown in a read-only field so it can be selected by hand.
- **F011-IMPORT**: a file input and a paste area with "Import": the text may be the JSON
  or a link; a valid theme becomes the draft (not saved until Save); a refused one is
  listed, one line per failing field.
- **F012-OPEN-A-LINK**: opening `/settings/theme#theme=…` starts the editor from that
  theme, saying so; a refused link shows its issues and starts from the usual theme.
- **F013-RESET**: "Reset" returns the draft to its starting theme.
- **F014-BROWSER-SPECS**: Playwright: axe on the settings page and the editor on four
  profiles; a keyboard-only edit; an exported link opened in a fresh browser context;
  a visual baseline of the preview (Q008).
- **F015-DOCS**: `frontend/README.md` (the editor, the link format, the simulation), the
  root README's feature line, this spec and plan.

**Non-Functional Requirements**
- **N001-PURE-DOMAIN**: the simulation, the draft reducer, the link and JSON codecs are
  pure TypeScript in `src/domain/theme`, with Zod as its only package.
- **N002-NO-FREE-CSS**: nothing but hex colours, enums and bounded numbers enters a
  theme (ADR-008): every edit and every import is parsed by the one schema.
- **N003-ACCESSIBLE-NAMES** (TY722): each hex field is labelled by its token's name, its
  picker by the same name and "colour picker", each error is tied to its field
  (`aria-invalid`, `aria-describedby`) and names it; a warning is text ("Fails:"), never
  colour alone.
- **N004-KEYBOARD** (TY723): native inputs, selects, radios and buttons in a logical
  order, with the theme's visible focus ring.
- **N005-LAYERS**: pure code in `src/domain`; the browser's file download and clipboard
  in `src/shared/platform`; the editor in `src/features/settings`; routes in `src/app`.
- **N006-NO-NEW-PACKAGES**: the platform's `<input type="color">`, `Blob`,
  `TextEncoder` and clipboard (Q006).
- **N007-PERFORMANCE**: an edit re-parses the theme and re-draws one board: well under a
  frame on a phone (the schema is small); no debouncing.

**Dependencies**
- **D001-BG-42**: `Preferences`, `ThemeChoice`, the settings page and the router entry.
- **D002-BG-16**: `parseTheme`, `COLOR_TOKENS`, `checkThemeContrast`, `ThemeProvider`.
- **D003-BG-15**, **D004-BG-17**: the board and the browser suite's set-up.

**Edge Cases**
- **E001-INVALID-HEX**: `#12`, `red`, `rgb(0 0 0)`, a missing `#`: the field shows the
  text typed, the message and `aria-invalid`; the preview and the picker keep the last
  valid colour.
- **E002-UPPER-CASE-HEX**: accepted and stored in lower case.
- **E003-EMPTY-NAME**, **E004-LONG-NAME**: refused with `name: expected a name of 1 to 40
  characters`.
- **E005-NUMBER-FIELDS**: the gradient angle (0 to 359) and the pattern size (4 to 64): a
  non-integer or out-of-range text is refused naming `background.angle` or
  `background.size`.
- **E006-STOP-BOUNDS**: a gradient keeps 2 to 5 stops; the buttons are disabled at the
  bounds.
- **E007-KIND-SWITCH**: changing the background kind seeds the new kind from the current
  background's base colour; fields typed invalid under `background` are cleared.
- **E008-OVERSIZE**: JSON over 16,384 characters or a link payload over 4,096 is refused
  before parsing; text that is not JSON, a link that is not base64url, bytes that are
  not UTF-8, a link of another version are refused with an issue at `theme`.
- **E009-UNKNOWN-FIELDS**: a field that `ThemeV1` does not have is refused, naming it.
- **E010-PASTE-A-WHOLE-URL**: pasting `https://host/settings/theme#theme=v1.…` works as
  pasting the payload.
- **E011-STORAGE-BLOCKED**: Save still applies the theme for the page (BG-42 E007).
- **E012-CLIPBOARD-DENIED**: Copy link says it could not copy; the read-only field is
  still there.
- **E013-GREYSCALE-AND-WHITE**: white, black and greys stay as they are under every
  simulation (each matrix row sums to 1).

**Out of Scope**
- Sharing through the server, a theme gallery, undo history beyond Reset, editing the
  contrast of the simulated colours, texture upload (textures are chosen by id,
  ADR-008), editing the presets themselves, any change to `ThemeV1`.

## Technical Approach

- **Domain first** (`src/domain/theme`): `srgb.ts` (the sRGB transfer functions that
  `contrast.ts` already needed, shared), `theme-paths.ts` (path formatting and an
  immutable set over the theme's JSON), `color-vision.ts`, `theme-draft.ts`,
  `theme-exchange.ts`, `theme-choice.ts` (BG-42).
- **Platform helpers** (`src/shared/platform`): `downloadTextFile`, `copyText`.
- **Editor** (`src/features/settings`): `ThemeEditorPage` owns the draft with
  `useReducer` (TY715), the simulation switch and the import state; its parts
  (`ColorField`, `TokenGroups`, `BackgroundFields`, `PreviewPanel`, `ContrastPanel`,
  `ExchangePanel`) take values and callbacks. Words (labels, descriptions of the
  tokens) live in a pure module.
- **App** (`src/app`): the route `/settings/theme`, which reads the URL's fragment with
  `themeFromHash` and passes the result and the link's base address.
- No new packages.

### Related ADRs

- ADR-008 (data, closed schema, hex only, scoped variables, nested providers, contrast
  in code, V1 frozen), ADR-010 (browser storage, sharing as file or link), ADR-007 (the
  board), ADR-002 (layers).

### Code Quality Considerations (Coding Standards IDs)

- **TY106**, **TY400**: actions and choices as unions with exhaustive switches.
- **TY302**: edits return new themes. **TY405**: every theme that enters is parsed.
  **TY715**: the draft is a pure reducer in `src/domain`, used through `useReducer`.
- **TY721**, **TY722**, **TY723**: native widgets (Q006), names, roles, states, keyboard.
- **TZ103**: no assertions; **Y414**: a failing import reports every field.
- **Avoids:** TZ410 (no effect copies props to state: the editor is keyed by its
  starting theme), TZ420 (no rules in components: colour maths in the domain).

## Detailed Component Design

- **C001-SRGB** (`srgb.ts`): `toLinearChannels(color)`, `fromLinearChannels(rgb)`;
  `relativeLuminance` uses them.
- **C002-THEME-PATHS** (`theme-paths.ts`): `ThemePath = readonly (string | number)[]`,
  `formatThemePath(path)` (the format `ThemeIssue.path` has, moved here from
  `theme-schema.ts`), `setThemeField(theme, path, value): unknown` (the theme's JSON
  with one field replaced).
- **C003-COLOUR-VISION** (`color-vision.ts`): Machado, Oliveira and Fernandes (2009),
  severity 1.0, applied to linear sRGB and clamped; greyscale is the relative
  luminance as a grey. **A001-SIMULATE-COLOR**, **A002-SIMULATE-THEME** (every
  `COLOR_TOKEN` and the background's colours set into the theme's JSON, then
  `parseTheme`).
- **C004-DRAFT** (`theme-draft.ts`): `ThemeDraft { initial; theme; fields }`,
  `FieldText { text; message }`, `startThemeDraft(theme)`,
  `themeDraftReducer(state, action)`, `fieldOf`, `isDraftSaveable`, `isDraftDirty`,
  `deriveCustomTheme(theme)` (a copy named "<name> (custom)", cut to 40 characters),
  `defaultBackground(kind, theme)`. `base64url.ts` holds the codec of the link's payload
  and `isBackgroundKind` (in `theme-schema.ts`) guards a select's value.
- **C005-EXCHANGE** (`theme-exchange.ts`): **A003-JSON** `formatThemeJson`,
  `parseThemeJson`; **A004-LINK** `encodeThemeLink`, `decodeThemeLink`,
  `themeLinkFragment`, `themeFromHash`; **A005-IMPORT** `parseThemeImport(text)` (a link
  when the text holds `theme=` or starts with `v1.`, otherwise JSON); the bounds as
  constants.
- **C006-PLATFORM** (`src/shared/platform`): `downloadTextFile(filename, text)` (a
  `Blob`, an object URL, a click on a detached anchor, revoked at once),
  `copyText(text): Promise<boolean>`.
- **C007-EDITOR** (`src/features/settings`):
  - `ThemeEditorPage` `{ preferences, shareBase, imported }`: reducer, simulation,
    import notices; keyed by the route on the fragment.
  - `ColorField` `{ label, value, field, onChange }`: a hex field and a picker;
    `TextInput` and `SelectInput` (`FormFields.tsx`) are the same for names, numbers
    and lists; the shared classes are in `styles.ts`.
  - `TokenGroups` (the six token fieldsets, with each side's marker shape in the
    checkers group) and `BackgroundFields`.
  - `PreviewPanel` `{ theme, vision, onVisionChange }`: the "Preview as" radios and the
    inert board in a nested provider.
  - `ContrastPanel` `{ theme }`: the level radios, the count, the failures, the passes.
  - `ExchangePanel` `{ theme, shareBase, onImport }`.
  - Pure modules: `token-labels.ts` (a label per token, exhaustive over `ColorTokenId`),
    `preview-board.ts` (the preview's position, dice and cube).
- **C008-ROUTE** (`src/app/ThemeEditorRoute.tsx`): reads `location.hash`, the saved
  theme and the origin.

## Data Model

- **M001-DRAFT**: `{ initial: ThemeV1; theme: ThemeV1; fields: Record<path, { text;
  message: string | null }> }`.
- **M002-ACTIONS**: `edit { path, text }`, `set-background-kind { kind }`, `add-stop`,
  `remove-stop { index }`, `load { theme }`, `reset`.
- **M003-LINK**: `theme=v1.` + base64url(UTF-8(compact JSON of the parsed theme)).
- **M004-MATRICES**: three 3×3 matrices, one per dichromacy, each row summing to 1.

## Testing Strategy

**Unit**
- **U001-SRGB**: round trips; luminance unchanged by the refactor (the contrast suite).
- **U002-COLOUR-VISION**: known colours per mode (red, green, blue, yellow, an orange and
  a blue of the Okabe–Ito palette) against values computed independently; white, black
  and greys fixed; a greyscale result is grey and keeps the luminance within rounding;
  `simulateTheme` maps every token and every background colour, keeps names, shapes
  and the version, and leaves the original untouched (property).
- **U003-DRAFT**: each action, valid and invalid edits, upper case, number fields,
  stop bounds, kind switches (seeded from the base colour), `load`, `reset`,
  `isDraftSaveable`, `isDraftDirty`, `deriveCustomTheme` for every preset.
- **U004-EXCHANGE**: JSON round trip; refusals (not JSON, oversize, unknown field,
  invalid colour, missing field); link round trip (fast-check over every valid theme,
  with the largest possible one under the bound); refusals (bad prefix, bad base64url,
  bad UTF-8, oversize, another version); `themeFromHash` with and without the
  parameter; `parseThemeImport` for JSON, a payload and a whole URL.
- **U005-PLATFORM**: `downloadTextFile` and `copyText` against stubs of the platform.

**Integration** (Testing Library, by role and name)
- **I001-EDIT**: change a hex field and the preview's theme changes; an invalid value
  names its field and keeps the preview; the picker edits too.
- **I002-WARNINGS**: a low-contrast edit lists the failing pair with ratio, minimum and
  tokens; the level switch changes the minimum; a passing theme says so.
- **I003-SIMULATION**: choosing Protanopia changes the preview's colours, not the page's.
- **I004-SAVE**: Save writes the store and the storage, the page re-themes in place, the
  status says so; it is disabled while a field is invalid and names it.
- **I005-EXCHANGE**: Download JSON, Copy link (the clipboard), import of JSON, of a link,
  of a file, and the refusals with the field named.
- **I006-OPEN-A-LINK**: the route with a fragment starts from the theme, and with a bad
  one lists the issues.
- **I007-START-FROM**, **I008-BACKGROUND-KINDS**, **I009-RESET**.

**E2E** (`frontend/e2e`)
- **E2E001-AXE**: the settings page and the editor, on four profiles.
- **E2E002-KEYBOARD**: Tab to a field, type a colour, see the preview change, Save.
- **E2E003-LINK**: export the link, open it in a new context, see the theme.
- **E2E004-VISUAL**: the preview's box in an edited theme and in a simulation, on
  Chromium, in the Linux image.

## Risk Assessment

- **R001-JSDOM-COLOUR-PICKER**: jsdom has `<input type="color">` (value sanitised to
  lower-case hex); the native picker UI is checked only in the browsers. Mitigation: the
  hex field carries the logic.
- **R002-LINK-LENGTH**: some chat apps cut very long URLs; the link is about 2 to 3 kB.
  Mitigation: the JSON file is the reliable route, and the bound is tested for the
  largest theme.
- **R003-SIMULATION-ACCURACY**: a simulation is an approximation of a spectrum of
  conditions. Mitigation: the docs call it an aid, not a verdict; the contrast panel
  stays on the real colours.
- **R004-LOSS-OF-DRAFT**: a draft is lost on reload before Save. Accepted (Q009).

## Open Questions

- **Q001-DRAFT-VALIDITY**: how does an editor with free text stay valid? **Decision:** the
  draft keeps the last valid theme and, per field, the text typed and its message;
  every edit is parsed by `parseTheme`, so the editor has no second validator. Save
  waits until no field is invalid.
- **Q002-SIMULATE-THE-THEME**: **Decision:** transform the theme's colours and draw
  again (a CSS or SVG filter over the page would also tint the editor's own controls,
  and could not be tested). Machado et al. 2009 at severity 1.0 in linear sRGB; greyscale
  from the WCAG luminance. **Alternative:** a Brettel or Viénot matrix; Machado's is the
  standard, with a known table.
- **Q003-LINK-ENCODING**: **Decision:** the compact JSON in UTF-8 as base64url after
  `v1.`, in the fragment parameter `theme`; no compression (the link is about 2 kB and
  the code stays synchronous and pure); bounds 4,096 characters of payload and 16,384 of
  JSON, tested against the largest theme. A future `ThemeV2` gets a `v2.` prefix.
  **Alternatives:** `CompressionStream` (asynchronous, shorter by about half), a
  positional colour list (shortest, but breaks on every token change).
- **Q004-WARNINGS-DO-NOT-BLOCK**: **Decision:** a theme with contrast warnings can be
  saved, with the warnings shown: the player may want a low-contrast look, and
  ADR-008 makes contrast advice, not law, for user themes. A theme with an invalid
  field cannot be saved.
- **Q005-INERT-PREVIEW**: **Decision:** the preview board is `inert`: it is a picture,
  and 27 buttons would clutter the tab order; its `figcaption` says what it shows and in
  which theme.
- **Q006-NATIVE-WIDGETS** (see BG-42 Q001): **Decision:** the platform's colour input
  beside a hex field instead of React Aria's colour pickers (which add a colour library
  for a control the platform has, and the hex field is the accessible, precise path).
- **Q007-ROUTE-AND-START-FROM**: **Decision:** a page of its own, `/settings/theme`,
  reachable from the settings page; "Start from" replaces the draft with the chosen
  theme (under "<name> (custom)"), and Reset returns to the start.
- **Q008-BASELINES**: **Decision:** two baselines on Chromium only, of the preview's box
  (Classic Tournament edited, and the same under deuteranopia), added to the visual
  matrix and its exact-files check; no page screenshot, whose text and layout change
  with every label. The other profiles run axe and the behaviour specs.
- **Q009-NO-DRAFT-PERSISTENCE**: **Decision:** the draft lives in the page; only Save
  writes the store (Z113).
- **Q010-ONE-CUSTOM-THEME**: **Decision:** the browser keeps one custom theme (BG-42
  Q003); more are kept as files or links.
