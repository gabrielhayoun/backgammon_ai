import { type HexColor, toHexColor } from "./hex-color";
import {
  formatThemePath,
  setJsonField,
  type ThemePath,
  themeToJson,
} from "./theme-paths";
import {
  type BackgroundKind,
  parseTheme,
  parseThemeOrThrow,
  THEME_NAME_MAX_LENGTH,
  type ThemeBackground,
  type ThemeV1,
} from "./theme-schema";

/** What a form field holds: the text as typed, and why it is refused, if it is. */
export interface FieldText {
  /** The text in the field, as the player typed it (upper case, trailing spaces...). */
  readonly text: string;
  /** What the schema says about the text, naming what was expected; `null` when valid. */
  readonly message: string | null;
}

/**
 * The theme editor's state (BG-43, TY715): the theme the draft started from, the current
 * theme, which is always valid, and the text of every field that was edited. A text that
 * the schema refuses never reaches `theme`: it waits in `fields`, with its message, while
 * the theme keeps the last valid value.
 */
export interface ThemeDraft {
  readonly initial: ThemeV1;
  readonly theme: ThemeV1;
  /** Edited fields by their path, in the format of {@link formatThemePath}. */
  readonly fields: Readonly<Record<string, FieldText>>;
}

/** What can happen in the editor. */
export type ThemeDraftAction =
  /** A field's text changed; `path` is, for example, `["ui", "text"]`. */
  | { readonly type: "edit"; readonly path: ThemePath; readonly text: string }
  /** Another kind of page background, seeded from the current one's base colour. */
  | { readonly type: "set-background-kind"; readonly kind: BackgroundKind }
  /** A gradient gets one more stop, a copy of its last. */
  | { readonly type: "add-stop" }
  | { readonly type: "remove-stop"; readonly index: number }
  /** Start again from another theme, such as a preset or an imported one. */
  | { readonly type: "load"; readonly theme: ThemeV1 }
  /** Back to the theme the draft started from. */
  | { readonly type: "reset" };

const CUSTOM_SUFFIX = " (custom)";
const BACKGROUND_PREFIX = "background";
const STOPS_PREFIX = "background.stops";
const NUMBER_FIELDS: ReadonlySet<string> = new Set([
  "background.angle",
  "background.size",
]);
const DEFAULT_ANGLE = 135;
const DEFAULT_PATTERN_SIZE = 16;

/**
 * Starts a draft.
 *
 * @param theme - The theme to edit.
 * @returns A draft with nothing edited.
 */
export function startThemeDraft(theme: ThemeV1): ThemeDraft {
  return { initial: theme, theme, fields: {} };
}

/**
 * Reads a field's state.
 *
 * @param draft - The draft.
 * @param path - The field's path, such as `["ui", "text"]`.
 * @returns The text typed there and its message, or `undefined` when it was not edited.
 */
export function fieldOf(draft: ThemeDraft, path: ThemePath): FieldText | undefined {
  return draft.fields[formatThemePath(path)];
}

/**
 * Tells whether the draft can be saved: no edited field holds a refused text.
 *
 * @param draft - The draft.
 * @returns `true` when every field is valid.
 */
export function isDraftSaveable(draft: ThemeDraft): boolean {
  return Object.values(draft.fields).every((field) => field.message === null);
}

/**
 * Tells whether the draft differs from the theme it started from.
 *
 * @param draft - The draft.
 * @returns `true` when the current theme is not the starting theme.
 */
export function isDraftDirty(draft: ThemeDraft): boolean {
  return JSON.stringify(draft.theme) !== JSON.stringify(draft.initial);
}

function baseColor(background: ThemeBackground): HexColor {
  switch (background.kind) {
    case "solid":
    case "pattern":
    case "image":
      return background.color;
    case "gradient":
      return background.stops[0] ?? toHexColor("#000000");
  }
}

/**
 * Makes a background of a kind, seeded from a theme's own colours: the current
 * background's base colour, the board's bed and frame.
 *
 * @param kind - The kind of background.
 * @param theme - The theme the background is for.
 * @returns A background that the schema accepts.
 */
export function defaultBackground(
  kind: BackgroundKind,
  theme: ThemeV1,
): ThemeBackground {
  const color = baseColor(theme.background);
  switch (kind) {
    case "solid":
      return { kind, color };
    case "gradient":
      return { kind, angle: DEFAULT_ANGLE, stops: [color, theme.board.bed] };
    case "pattern":
      return {
        kind,
        pattern: "dots",
        color,
        ink: theme.board.frame,
        size: DEFAULT_PATTERN_SIZE,
      };
    case "image":
      return { kind, image: "felt", color };
  }
}

/**
 * Makes a copy of a theme under a name that says it is the player's own, so a preset's
 * name is not used for an edited theme.
 *
 * @param theme - Any theme, such as a preset.
 * @returns The theme named `<name> (custom)`, cut to the name limit; a theme that is
 *   already named so is returned as it is.
 */
export function deriveCustomTheme(theme: ThemeV1): ThemeV1 {
  if (theme.name.endsWith(CUSTOM_SUFFIX)) {
    return theme;
  }
  const room = THEME_NAME_MAX_LENGTH - CUSTOM_SUFFIX.length;
  const name = `${theme.name.slice(0, room).trimEnd()}${CUSTOM_SUFFIX}`;
  return parseThemeOrThrow(
    setJsonField(themeToJson(theme), ["name"], name),
    "the custom copy of a theme",
  );
}

function withoutFields(
  fields: ThemeDraft["fields"],
  prefix: string,
): ThemeDraft["fields"] {
  return Object.fromEntries(
    Object.entries(fields).filter(([path]) => !path.startsWith(prefix)),
  );
}

function fieldValue(key: string, text: string): unknown {
  // The two number fields are typed as text; anything else is not a number to the schema.
  return NUMBER_FIELDS.has(key) && text.trim() !== "" ? Number(text) : text;
}

function edit(state: ThemeDraft, path: ThemePath, text: string): ThemeDraft {
  const key = formatThemePath(path);
  const result = parseTheme(
    setJsonField(themeToJson(state.theme), path, fieldValue(key, text)),
  );
  if (result.ok) {
    return {
      ...state,
      theme: result.theme,
      fields: { ...state.fields, [key]: { text, message: null } },
    };
  }
  const issue = result.issues.find((candidate) => candidate.path === key);
  const message = (issue ?? result.issues[0])?.message ?? "is not valid";
  return { ...state, fields: { ...state.fields, [key]: { text, message } } };
}

function setBackground(state: ThemeDraft, background: unknown): ThemeDraft {
  const result = parseTheme(
    setJsonField(themeToJson(state.theme), ["background"], background),
  );
  return result.ok
    ? {
        ...state,
        theme: result.theme,
        fields: withoutFields(state.fields, BACKGROUND_PREFIX),
      }
    : state;
}

function withStops(state: ThemeDraft, stops: readonly HexColor[]): ThemeDraft {
  const result = parseTheme(
    setJsonField(themeToJson(state.theme), ["background", "stops"], stops),
  );
  // Out of bounds (fewer than two stops or more than five): nothing changes.
  return result.ok
    ? {
        ...state,
        theme: result.theme,
        fields: withoutFields(state.fields, STOPS_PREFIX),
      }
    : state;
}

/**
 * The editor's reducer (TY715): a pure transition from a draft and an action to the next
 * draft. Every edit goes through `parseTheme`, so the editor has no second validator.
 *
 * @param state - The current draft.
 * @param action - What happened.
 * @returns The next draft; the same draft when the action changes nothing.
 */
export function themeDraftReducer(
  state: ThemeDraft,
  action: ThemeDraftAction,
): ThemeDraft {
  switch (action.type) {
    case "edit":
      return edit(state, action.path, action.text);
    case "set-background-kind":
      return action.kind === state.theme.background.kind
        ? state
        : setBackground(state, defaultBackground(action.kind, state.theme));
    case "add-stop": {
      const { background } = state.theme;
      const last = background.kind === "gradient" ? background.stops.at(-1) : undefined;
      return background.kind === "gradient" && last !== undefined
        ? withStops(state, [...background.stops, last])
        : state;
    }
    case "remove-stop": {
      const { background } = state.theme;
      if (background.kind !== "gradient" || action.index >= background.stops.length) {
        return state;
      }
      return withStops(
        state,
        background.stops.filter((_, index) => index !== action.index),
      );
    }
    case "load":
      return startThemeDraft(action.theme);
    case "reset":
      return startThemeDraft(state.initial);
  }
}
