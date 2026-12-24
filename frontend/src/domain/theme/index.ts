/**
 * The theme domain (BG-16, ADR-008): the `ThemeV1` schema and its parser, hex colours,
 * the colour tokens and their CSS variables, WCAG contrast checks and the six presets.
 * Pure TypeScript: no React, no DOM, no I/O.
 *
 * @packageDocumentation
 */

export { contrastRatio, relativeLuminance } from "./contrast";
export type { HexColor } from "./hex-color";
export { HEX_COLOR_SCHEMA, isHexColor, toHexColor } from "./hex-color";
export type { ContrastCategory, ContrastCheck, ContrastLevel } from "./theme-contrast";
export {
  CONTRAST_LEVELS,
  CONTRAST_MINIMUMS,
  checkThemeContrast,
} from "./theme-contrast";
export type { BackgroundImageUrls, ColorScheme } from "./theme-css";
export { backgroundToCss, colorSchemeOf, toCssVariables } from "./theme-css";
export type { ThemePreset, ThemePresetId } from "./theme-presets";
export {
  defaultThemePreset,
  getThemePreset,
  isThemePresetId,
  THEME_PRESET_IDS,
  THEME_PRESETS,
} from "./theme-presets";
export type {
  BackgroundImage,
  BackgroundPattern,
  MarkerShape,
  ThemeBackground,
  ThemeIssue,
  ThemeParseResult,
  ThemeV1,
  ThemeV1Input,
} from "./theme-schema";
export {
  BACKGROUND_IMAGES,
  BACKGROUND_KINDS,
  BACKGROUND_PATTERNS,
  formatThemeIssue,
  GRADIENT_ANGLE,
  GRADIENT_STOP_COUNT,
  InvalidThemeError,
  MARKER_SHAPES,
  parseTheme,
  parseThemeOrThrow,
  PATTERN_SIZE,
  THEME_NAME_MAX_LENGTH,
  THEME_V1_SCHEMA,
  THEME_V1_VERSION,
} from "./theme-schema";
export type {
  ColorToken,
  ColorTokenGroup,
  ColorTokenId,
  ThemeCssVariable,
} from "./theme-tokens";
export {
  BACKGROUND_CSS_VARIABLE,
  COLOR_TOKEN_GROUPS,
  COLOR_TOKENS,
  cssVariableOf,
  isColorTokenId,
  readColor,
} from "./theme-tokens";
