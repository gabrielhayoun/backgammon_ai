import { decodeBase64Url, encodeBase64Url } from "./base64url";
import { parseTheme, type ThemeParseResult, type ThemeV1 } from "./theme-schema";

/** The longest theme JSON that is read, in characters; a pretty-printed theme is ~2.6 k. */
export const THEME_JSON_MAX_LENGTH = 16_384;

/** The longest link payload that is read, in characters; the largest theme needs ~2.3 k. */
export const THEME_LINK_MAX_LENGTH = 4_096;

/** The name of the URL fragment parameter that carries a theme: `#theme=v1.…`. */
export const THEME_LINK_PARAMETER = "theme";

/** What a link payload starts with: the `ThemeV1` format. A `ThemeV2` gets `v2.`. */
const LINK_VERSION_PREFIX = "v1.";

const ROOT = "theme";
const NOT_A_LINK = `is not a version 1 theme link (it starts with ${LINK_VERSION_PREFIX})`;

function refusal(message: string): ThemeParseResult {
  return { ok: false, issues: [{ path: ROOT, message }] };
}

function tooLong(limit: number): ThemeParseResult {
  return refusal(`is longer than ${String(limit)} characters`);
}

/**
 * Writes a theme as the JSON file a player exports: indented, ending with a new line.
 *
 * @param theme - A parsed theme.
 * @returns The text of the file.
 */
export function formatThemeJson(theme: ThemeV1): string {
  return `${JSON.stringify(theme, null, 2)}\n`;
}

/**
 * Reads a theme from JSON text, such as an imported file (TY405). The text is bounded
 * before it is parsed.
 *
 * @param text - The file's text.
 * @returns The theme, or every issue found, each naming its field; `theme` names the
 *   whole text when it is too long or not JSON.
 */
export function parseThemeJson(text: string): ThemeParseResult {
  if (text.length > THEME_JSON_MAX_LENGTH) {
    return tooLong(THEME_JSON_MAX_LENGTH);
  }
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return refusal("is not valid JSON");
  }
  return parseTheme(value);
}

/**
 * Writes a theme as the payload of a link: `v1.` and the theme's compact JSON, in UTF-8,
 * as URL-safe base64 (BG-43 Q003). The payload belongs in a URL fragment, which no
 * server ever receives.
 *
 * @param theme - A parsed theme.
 * @returns The payload, such as `v1.eyJ2ZXJzaW9uIjox…`.
 */
export function encodeThemeLink(theme: ThemeV1): string {
  return `${LINK_VERSION_PREFIX}${encodeBase64Url(new TextEncoder().encode(JSON.stringify(theme)))}`;
}

/**
 * Reads a theme from a link's payload (TY405). The payload is bounded before it is
 * decoded, and the theme it holds goes through `parseTheme`.
 *
 * @param value - The payload, such as `v1.eyJ2ZXJzaW9uIjox…`.
 * @returns The theme, or every issue found; `theme` names the whole payload when it is
 *   too long, of another version, not base64url, not UTF-8 or not JSON.
 */
export function decodeThemeLink(value: string): ThemeParseResult {
  if (!value.startsWith(LINK_VERSION_PREFIX)) {
    return refusal(NOT_A_LINK);
  }
  const payload = value.slice(LINK_VERSION_PREFIX.length);
  if (payload.length > THEME_LINK_MAX_LENGTH) {
    return tooLong(THEME_LINK_MAX_LENGTH);
  }
  const bytes = decodeBase64Url(payload);
  if (bytes === null) {
    return refusal("is not base64url text");
  }
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return refusal("does not hold UTF-8 text");
  }
  return parseThemeJson(text);
}

/**
 * Writes the URL fragment that opens a theme in the editor.
 *
 * @param theme - A parsed theme.
 * @returns For example `#theme=v1.eyJ2ZXJzaW9uIjox…`.
 */
export function themeLinkFragment(theme: ThemeV1): string {
  return `#${THEME_LINK_PARAMETER}=${encodeThemeLink(theme)}`;
}

/**
 * Reads the theme a URL fragment carries.
 *
 * @param hash - The fragment, with or without its `#`.
 * @returns `null` when the fragment has no `theme` parameter; otherwise the theme, or the
 *   issues that refuse it.
 */
export function themeFromHash(hash: string): ThemeParseResult | null {
  const value = new URLSearchParams(hash.replace(/^#/, "")).get(THEME_LINK_PARAMETER);
  return value === null ? null : decodeThemeLink(value);
}

/**
 * Reads a theme from text a player pasted: its JSON, a link's payload, the fragment, or
 * a whole address that ends with it.
 *
 * @param text - What was pasted, with any spaces around it.
 * @returns The theme, or every issue found, each naming its field.
 */
export function parseThemeImport(text: string): ThemeParseResult {
  const trimmed = text.trim();
  if (trimmed.startsWith("{")) {
    return parseThemeJson(trimmed);
  }
  const fragment = trimmed.slice(trimmed.indexOf("#") + 1);
  const fromHash = themeFromHash(fragment);
  if (fromHash !== null) {
    return fromHash;
  }
  return fragment.startsWith(LINK_VERSION_PREFIX)
    ? decodeThemeLink(fragment)
    : refusal("is neither a theme link nor theme JSON");
}
