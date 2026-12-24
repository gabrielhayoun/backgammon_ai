import { relativeLuminance } from "./contrast";
import type { BackgroundImage, ThemeBackground, ThemeV1 } from "./theme-schema";
import {
  BACKGROUND_CSS_VARIABLE,
  COLOR_TOKENS,
  type ThemeCssVariable,
} from "./theme-tokens";

/**
 * Where each built-in texture is served from. The shared layer passes the app's asset
 * URLs, so the domain itself does no I/O.
 */
export type BackgroundImageUrls = Readonly<Record<BackgroundImage, string>>;

/** Whether a theme is light or dark, for the CSS `color-scheme` of native controls. */
export type ColorScheme = "light" | "dark";

// Relative luminance on which black and white text contrast equally:
// (L + 0.05) / 0.05 = 1.05 / (L + 0.05), so L = sqrt(1.05 × 0.05) − 0.05, about 0.179.
const MID_LUMINANCE = Math.sqrt(1.05 * 0.05) - 0.05;

// A pattern's dots have a radius of one eighth of the tile, and its stripes are a quarter
// of the tile wide; edges fade over one pixel.
const DOT_RADIUS_PER_TILE = 1 / 8;
const STRIPE_WIDTH_PER_TILE = 1 / 4;
const EDGE_FADE_PX = 1;
const GRID_LINE_PX = 1;

function px(value: number): string {
  return `${String(value)}px`;
}

function tile(size: number): string {
  return `0 0 / ${px(size)} ${px(size)}`;
}

function cssString(value: string): string {
  // CSS string escapes: a backslash before `"` and `\`, hex escapes for line breaks.
  const escaped = value
    .replace(/["\\]/g, (character) => `\\${character}`)
    .replace(/[\n\r\f]/g, (character) => `\\${character.charCodeAt(0).toString(16)} `);
  return `"${escaped}"`;
}

type PatternBackground = Extract<ThemeBackground, { readonly kind: "pattern" }>;

function patternToCss({ pattern, color, ink, size }: PatternBackground): string {
  switch (pattern) {
    case "dots": {
      const radius = size * DOT_RADIUS_PER_TILE;
      const dot = `${ink} ${px(radius)}, transparent ${px(radius + EDGE_FADE_PX)}`;
      return `radial-gradient(circle, ${dot}) ${tile(size)}, ${color}`;
    }
    case "grid": {
      const line = `${ink} ${px(GRID_LINE_PX)}, transparent ${px(GRID_LINE_PX)}`;
      return `linear-gradient(${line}) ${tile(size)}, linear-gradient(90deg, ${line}) ${tile(size)}, ${color}`;
    }
    case "stripes": {
      const width = px(size * STRIPE_WIDTH_PER_TILE);
      const stripe = `${ink} 0 ${width}, transparent ${width} ${px(size)}`;
      return `repeating-linear-gradient(45deg, ${stripe}), ${color}`;
    }
  }
}

/**
 * Writes a theme's page background as a CSS `background` value: a colour, a linear
 * gradient, a pattern of gradients over a base colour, or a texture over a base colour.
 * Only validated colours, bounded numbers and fixed keywords reach the CSS, plus the
 * texture URL, which is quoted and escaped.
 *
 * @param background - A parsed theme background.
 * @param imageUrls - The URL of each built-in texture.
 * @returns A value for the CSS `background` property.
 */
export function backgroundToCss(
  background: ThemeBackground,
  imageUrls: BackgroundImageUrls,
): string {
  switch (background.kind) {
    case "solid":
      return background.color;
    case "gradient":
      return `linear-gradient(${String(background.angle)}deg, ${background.stops.join(", ")})`;
    case "pattern":
      return patternToCss(background);
    case "image":
      return `url(${cssString(imageUrls[background.image])}), ${background.color}`;
  }
}

/**
 * Lists the CSS variables that apply a theme: one per colour token, valued with the
 * token's colour, and `--theme-background`, valued with the page background.
 *
 * @param theme - A parsed theme.
 * @param imageUrls - The URL of each built-in texture.
 * @returns A frozen record from variable name to value.
 */
export function toCssVariables(
  theme: ThemeV1,
  imageUrls: BackgroundImageUrls,
): Readonly<Record<ThemeCssVariable, string>> {
  return Object.freeze(
    Object.fromEntries([
      ...COLOR_TOKENS.map((token) => [token.cssVariable, token.read(theme)] as const),
      [BACKGROUND_CSS_VARIABLE, backgroundToCss(theme.background, imageUrls)] as const,
    ]),
  );
}

/**
 * Tells whether a theme is light or dark, from its UI surface: dark when white text would
 * contrast with the surface more than black text does.
 *
 * @param theme - A parsed theme.
 * @returns `dark` or `light`.
 */
export function colorSchemeOf(theme: ThemeV1): ColorScheme {
  return relativeLuminance(theme.ui.surface) < MID_LUMINANCE ? "dark" : "light";
}
