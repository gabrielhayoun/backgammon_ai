import type { ThemeV1 } from "./theme-schema";

/** Where a field sits in a theme: its keys and list indexes, such as `["ui", "text"]`. */
export type ThemePath = readonly (string | number)[];

const ROOT_PATH = "theme";

/**
 * Writes a field's path the way theme issues do: keys joined by dots, list indexes in
 * brackets, and `theme` for the root.
 *
 * @param path - The keys and indexes from the root of the theme.
 * @returns For example `checkers.white.fill` or `background.stops[1]`.
 */
export function formatThemePath(path: readonly PropertyKey[]): string {
  const text = path
    .map((key, index) =>
      typeof key === "number"
        ? `[${String(key)}]`
        : `${index === 0 ? "" : "."}${String(key)}`,
    )
    .join("");
  return text === "" ? ROOT_PATH : text;
}

/**
 * Copies a theme as plain, editable JSON data. Whatever is built from it must go back
 * through `parseTheme` before it is used as a theme.
 *
 * @param theme - A parsed theme.
 * @returns The theme's JSON value.
 */
export function themeToJson(theme: ThemeV1): unknown {
  // A parsed theme is plain data: a JSON round trip is an exact copy.
  const copy: unknown = JSON.parse(JSON.stringify(theme));
  return copy;
}

function isRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Replaces one field of a theme's JSON, without touching the value it was given.
 *
 * @param node - A theme as JSON, such as {@link themeToJson} returns.
 * @param path - The field's keys and indexes, such as `["checkers", "white", "fill"]`.
 * @param value - The new value, as untrusted as any text typed into a form.
 * @returns The JSON with that field replaced, or unchanged when the path leads nowhere.
 *   It is not yet a theme: parse it with `parseTheme`.
 */
export function setJsonField(node: unknown, path: ThemePath, value: unknown): unknown {
  const [head, ...rest] = path;
  if (head === undefined) {
    return value;
  }
  if (Array.isArray(node) && typeof head === "number") {
    return node.map((item: unknown, index) =>
      index === head ? setJsonField(item, rest, value) : item,
    );
  }
  if (isRecord(node) && typeof head === "string" && Object.hasOwn(node, head)) {
    return { ...node, [head]: setJsonField(node[head], rest, value) };
  }
  // The path leads nowhere in this theme: nothing to replace.
  return node;
}

/**
 * Replaces one field of a theme, without touching the theme itself.
 *
 * @param theme - A parsed theme.
 * @param path - The field's keys and indexes, such as `["checkers", "white", "fill"]`.
 * @param value - The new value, as untrusted as any text typed into a form.
 * @returns The theme as JSON with that field replaced, or unchanged when the path leads
 *   nowhere. The result is not yet a theme: parse it with `parseTheme`.
 */
export function setThemeField(
  theme: ThemeV1,
  path: ThemePath,
  value: unknown,
): unknown {
  return setJsonField(themeToJson(theme), path, value);
}
