/**
 * Applying themes in React (BG-16, ADR-008): the provider that turns a `ThemeV1` into
 * CSS variables for its subtree, the hook that reads the active theme, and the hook that
 * follows the system's light or dark setting.
 *
 * @packageDocumentation
 */

export type { ThemeProviderProps } from "./ThemeProvider";
export { ThemeProvider } from "./ThemeProvider";
export { usePreferredColorScheme } from "./use-preferred-color-scheme";
export { useTheme } from "./use-theme";
