# Spec: Preset picker and preferences in the browser

**File:** `.knowledge/artifacts/tickets/BG-42/spec.md`
**Task ID:** BG-42
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-42-preset-picker`, uncommitted, together with
BG-43; Q001, Q003 and Q004 are worth the owner's confirmation)

---

## Overview

- **Summary.** Remember each player's look and feel in the browser (FR-410, US-12, ADR-010:
  guests only, nothing on the server). One preferences service, a Zustand vanilla store
  kept in `localStorage`, owns the active theme, the animation speed and the sound. A new
  settings page offers the six presets, the speed and the sound; a change applies at once
  and survives a reload.
- **Problem.** Until now the app wore Classic Tournament or Midnight by the system's
  light or dark setting (BG-16 Q009), and only the speed and the sound were kept
  (`FeelPreferences`, BG-28). Players cannot choose a theme, and BG-43's editor has nowhere
  to save one.
- **Scope change (2026-12-24).** The ticket was "Preference sync and the preset picker".
  With no accounts there is no endpoint, no table and no upload: the store lives in the
  browser, and another browser starts from the default.

## Success Criteria

- **S001-CHOOSE-A-THEME**: on the settings page a player picks one of the six presets, or
  "Match my system"; the whole app re-themes at once, without a reload.
- **S002-SURVIVES-A-RELOAD**: the choice, the speed and the sound are still there after a
  reload; a new page with nothing stored shows BG-16's default (Classic Tournament when
  the system is light, Midnight when dark).
- **S003-NEVER-BROKEN**: a stored value that is not JSON, no longer parses, or names an
  unknown preset, and a storage that is blocked, missing or full, never break the page:
  the part that is wrong falls back to its default.
- **S004-FROZEN-V1**: a test fails if `ThemeV1` stops accepting a stored V1 theme
  (ADR-008, decision 7).
- **S005-GATES**: `src/shared` ≥ 90%, `src/features` ≥ 80%; `make check` green.

## Requirements Analysis

**Functional Requirements**
- **F001-PREFERENCES-SERVICE**: `Preferences` (`src/shared/preferences`) replaces
  `FeelPreferences`. Its Zustand vanilla store (TY712) holds `theme` (a
  `ThemeChoice`), `customTheme` (the player's saved `ThemeV1`, or `null`), `speed` and
  `sound`; only its methods `setTheme`, `saveCustomTheme`, `setSpeed` and `setSound`
  change it (Q002, Q003).
- **F002-STORAGE**: the state is kept in `localStorage` under `bg.preferences.v1` as
  `{ version: 1, theme, customTheme, speed, sound }`, written after each change (Q004).
- **F003-READ-WITH-ZOD**: what the storage holds is parsed (TY405): the envelope with
  Zod, the theme choice with `parseThemeChoice`, a stored custom theme with `parseTheme`.
  Each part falls back to its default on its own, so a bad theme keeps the player's
  speed and sound (S003).
- **F004-DEFAULT**: nothing stored means `{ kind: "system" }`, which resolves to
  `defaultThemePreset(scheme)` (ADR-008, decision 8).
- **F005-RESOLVE**: `resolveThemeChoice(choice, customTheme, scheme)` (`src/domain/theme`)
  gives the theme to wear: the preset, the saved custom theme, or the system's default;
  a `custom` choice with no saved theme means the default.
- **F006-APP-THEME**: `App` wears the resolved theme: it reads the choice and the saved
  theme from the store and the scheme from the system, so a change re-themes the same
  element in place (ADR-008, decision 4).
- **F007-SETTINGS-PAGE**: `/settings`, linked from the header as "Settings": the theme
  picker, the animation speed and the sound, with the reduced-motion note of BG-28.
- **F008-PRESET-PICKER**: a radio group "Theme" with "Match my system", the six presets
  and, once a custom theme is saved, "Your theme: <name>". Each option shows a strip of
  its colours drawn in its own theme and a one-line description; the selected one is
  checked. It works with the arrow keys and Tab like any native radio group (Q001).
- **F009-FEEL-CONTROLS**: the speed radios and the sound checkbox are one component,
  `FeelControls` (`src/shared/preferences`), used by the settings page and by the game
  room's own "Settings" disclosure, so the two cannot drift (Q006).
- **F010-FROZEN-V1**: a frozen stored V1 theme of every background kind, and the
  preset's JSON, must keep parsing, and `parseTheme` must still refuse the same bad
  values (S004, Q007).
- **F011-NOTHING-TO-THE-SERVER**: no endpoint, no table, no request: the page works with
  the API stopped.
- **F012-DOCS**: `frontend/README.md` (preferences, settings, storage key and the
  fallbacks); this ticket's spec and plan.

**Non-Functional Requirements**
- **N001-TYPES**: `ThemeChoice` is a discriminated union (TY106) with exhaustive
  switches (TY400); data is read-only (TY300); no assertions (TZ103).
- **N002-ACCESSIBILITY**: native radios and a checkbox in labelled fieldsets, visible
  focus, nothing shown by colour alone: the checked option is also marked by its radio
  (TY720, TY722, TY723); axe reports nothing on the page (BG-43 owns the browser scan).
- **N003-LAYERS**: `app` → `features` → `shared` → `domain`; the theme choice is pure
  data in `src/domain/theme`; the service and the controls are in `src/shared`; the page
  is in `src/features/settings`, which knows no route.
- **N004-COLOURS**: no literal colour: the strips use the Tailwind colours of a nested
  `ThemeProvider` (ADR-008).
- **N005-NO-NEW-PACKAGES**: native widgets only (Q001).

**Dependencies**
- **D001-BG-16**: `parseTheme`, the presets, `defaultThemePreset`, `ThemeProvider`.
- **D002-BG-26**: the router and the app shell; **D003-BG-28**: the speed and the sound
  that move into the service.

**Edge Cases**
- **E001-NOTHING-STORED**, **E002-NOT-JSON**, **E003-WRONG-VERSION**: the defaults.
- **E004-UNKNOWN-PRESET**: a stored `{ kind: "preset", id: "gone" }` means "system".
- **E005-OLD-CUSTOM-THEME**: a stored custom theme that no longer parses (a missing or
  misspelt field) is dropped; the choice falls back to "system".
- **E006-CUSTOM-WITHOUT-THEME**: a stored `custom` choice with no theme means "system".
- **E007-STORAGE-BLOCKED**: `localStorage` throws on read or write: the preferences work
  for this page only.
- **E008-STORAGE-FULL**: a write throws: the change holds for this page.
- **E009-LEGACY-KEY**: the old `bg.feel.v1` is not read (Q004).
- **E010-PICKED-A-PRESET-WITH-A-CUSTOM-THEME-SAVED**: the custom theme stays saved and
  listed (Q003).

**Out of Scope**
- The theme editor, import and export (BG-43); history (BG-45); syncing between tabs or
  browsers; any server storage (ADR-010).

## Technical Approach

- **Domain** (`src/domain/theme/theme-choice.ts`, pure): `ThemeChoice`,
  `SYSTEM_THEME_CHOICE`, `parseThemeChoice`, `resolveThemeChoice`.
- **Service** (`src/shared/preferences`): `preferences.ts` (the class and its reader),
  `use-preferences.ts` (`usePreferences(preferences, selector)`), `FeelControls.tsx`.
  `FeelPreferences`, `useFeel`, `Feel` and `DEFAULT_FEEL` are replaced.
- **Settings** (`src/features/settings`): `SettingsPage`, `PresetPicker`, with the preset
  descriptions in a pure module. The route supplies the link to the editor as children,
  as the game room gets its "New game" link.
- **App** (`src/app`): `createAppContext` builds `Preferences` from the platform's
  storage; `App` resolves the theme; the router adds `/settings`; the layout adds the
  link.
- No new packages (Q001).

### Related ADRs

- ADR-008 (themes are data, frozen from M3, the default), ADR-010 (guests only, browser
  storage), ADR-002 (layers).

### Code Quality Considerations (Coding Standards IDs)

- **TY405**: everything read from the storage is parsed. **TY712**: the store is
  vanilla and owned by the service, `ReadonlyStore` for readers. **TY106**, **TY400**,
  **TY107**, **TY300**, **TZ103**.
- **TY703**, **TY710**: no storage and no rule in a component; one owner per piece of
  state. **TY720** to **TY723**: native widgets, labels, keyboard.
- **Y113**/**Z113** (no speculative generality): no cross-tab sync, no legacy migration.
- **Avoids:** TZ410 (state synced by effects): the theme is derived from the store in
  render.

## Detailed Component Design

- **C001-THEME-CHOICE** (`src/domain/theme/theme-choice.ts`):
  - **A001-TYPE** `ThemeChoice = { kind: "system" } | { kind: "preset"; id: ThemePresetId } |
    { kind: "custom" }`; **A002-DEFAULT** `SYSTEM_THEME_CHOICE`.
  - **A003-PARSE** `parseThemeChoice(input: unknown): ThemeChoice | undefined` (a closed
    Zod union; `undefined` for anything else).
  - **A004-RESOLVE** `resolveThemeChoice(choice, customTheme, scheme): ThemeV1`.
- **C002-PREFERENCES** (`src/shared/preferences/preferences.ts`):
  - `PreferencesState { theme; customTheme; speed; sound }`, `DEFAULT_PREFERENCES`,
    `PREFERENCES_STORAGE_KEY`, `PREFERENCES_VERSION`, `KeyValueStorage`,
    `ANIMATION_SPEEDS`, `speedFactor`.
  - `class Preferences(storage | null)`: `store: ReadonlyStore<PreferencesState>`,
    `setTheme(choice)`, `saveCustomTheme(theme)` (saves it and chooses it), `setSpeed`,
    `setSound`; every change is written to the storage, a failure is ignored.
  - **L001-READ**: `getItem` → `JSON.parse` → envelope (`version` is 1) → each part parsed
    alone; any failure gives that part's default.
- **C003-USE-PREFERENCES** (`use-preferences.ts`): `usePreferences(preferences, selector)`
  over `useStore`.
- **C004-FEEL-CONTROLS** (`FeelControls.tsx`): the speed fieldset, the reduced-motion
  note, the sound checkbox; props `{ preferences }`.
- **C005-SETTINGS-PAGE** (`src/features/settings/SettingsPage.tsx`): heading, the theme
  section (picker, then `children`), the game-feel section (`FeelControls`). Props
  `{ preferences, children? }`.
- **C006-PRESET-PICKER** (`PresetPicker.tsx`): props `{ preferences }`; reads the choice
  and the saved theme; `onChange` calls `setTheme`.
- **C007-APP** (`App.tsx`): `resolveThemeChoice(choice, customTheme,
  usePreferredColorScheme())`.

## Data Model

- **M001-STORED**: `{ "version": 1, "theme": { "kind": "system" } | { "kind": "preset",
  "id": "midnight" } | { "kind": "custom" }, "customTheme": null | <ThemeV1>, "speed":
  "slow" | "normal" | "fast", "sound": boolean }`.
- **M002-STATE**: the same without `version`, parsed (`customTheme` is a frozen
  `ThemeV1`).

## Testing Strategy

**Unit**
- **U001-THEME-CHOICE**: `parseThemeChoice` (each kind, unknown kind, unknown preset,
  extra field, not an object), `resolveThemeChoice` (each kind, custom without a theme,
  scheme).
- **U002-PREFERENCES**: nothing stored, a stored preset, a stored custom theme, a stored
  theme that no longer parses (speed and sound kept), a wrong version, not JSON, a
  blocked read, a blocked and a full write; every setter writes the envelope;
  `saveCustomTheme` chooses it; choosing a preset keeps it.
- **U003-FROZEN-V1**: frozen theme literals of all four background kinds, one per kind,
  parse to exactly what is expected; the presets' JSON parses; the same bad values are
  refused with the same fields named.

**Integration** (Testing Library, by role and name)
- **I001-PICKER**: lists "Match my system" and the six presets, the checked one follows the
  store, choosing one changes the store; arrow keys move the choice; the saved custom
  theme is listed.
- **I002-SETTINGS-PAGE**: speed and sound change the store; the reduced-motion note.
- **I003-APP**: a stored preset is worn at start; choosing a preset on the page re-themes
  the page in place and writes the storage; a second app over the same storage wears it
  (the reload); the header link opens the page.
- **I004-ROOM**: the room's "Settings" disclosure still changes the speed and the sound
  (existing tests, through `FeelControls`).

**E2E**: BG-46 (UAT-17); BG-43's browser specs open the settings and the editor pages.

## Risk Assessment

- **R001-LOST-CUSTOM-THEME**: choosing a preset must not delete the player's theme:
  Q003. **R002-STORAGE-SHAPE-CHANGE**: a later version bumps `version` and migrates
  (the reader refuses unknown versions today). **R003-NAME-CLASH**: the room's
  "Settings" disclosure and the header's "Settings" link share a word; roles differ
  (summary and link) and the tests query by role.

## Open Questions

- **Q001-NO-REACT-ARIA**: the ticket asks for React Aria Components. **Decision:** no
  package: a native radio group in a fieldset is the semantic element (TY720; TY721
  keeps native controls for plain behaviour and BG-27 Q001 chose the same), it already
  gives arrow keys, names and states, and the PRD asks for no more. **Alternative:**
  `react-aria-components` (an accessible radio group, but about a dozen packages for a
  control the platform has). **Deviation** from the acceptance criterion's wording,
  not from its intent.
- **Q002-ONE-SERVICE**: **Decision:** one `Preferences` service for the theme, the
  speed and the sound (TY710), replacing `FeelPreferences`; the room's controls read
  the same store.
- **Q003-SAVED-CUSTOM-THEME**: **Decision:** the choice is `system`, a preset or
  `custom`, and the custom theme is kept beside it (`customTheme`), so choosing a
  preset does not delete a theme the player designed; "Your theme" stays listed.
  **Alternative:** the choice carries the theme (the ticket's literal wording), simpler
  but one click on a preset loses the theme unless it was exported.
- **Q004-STORAGE-KEY-AND-LEGACY**: **Decision:** a new key, `bg.preferences.v1`, with a
  `version` field; the old `bg.feel.v1` is neither read nor deleted. The game has not
  been released, so the only loss is the speed and the sound of a developer's browser.
- **Q005-DEFAULT-IS-A-CHOICE**: **Decision:** "Match my system" is a choice, the
  default, and is offered in the picker, so a player can go back to BG-16's behaviour.
- **Q006-SHARED-FEEL-CONTROLS**: **Decision:** the controls live in `src/shared`
  (features cannot import each other), so the room and the settings page share one.
- **Q007-FREEZE-TEST**: **Decision:** the test holds frozen JSON literals in the test
  file, not the presets (which may still be tuned): a failure says to add `ThemeV2`
  with a migration (ADR-008, decision 7).
- **Q008-NO-TAB-SYNC**: **Decision:** the store is read once when the page starts; two
  open tabs do not follow each other (the next load shows the last write).
