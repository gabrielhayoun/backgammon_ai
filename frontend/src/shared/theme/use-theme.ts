import { use } from "react";

import type { ThemeV1 } from "../../domain/theme";
import { ThemeContext } from "./theme-context";

/**
 * Reads the theme of the nearest `ThemeProvider`. Colours are better read from the CSS
 * variables the provider sets; use this for the rest, such as the checker marker shapes.
 *
 * @returns The active theme.
 * @throws Error when no `ThemeProvider` is above the calling component.
 */
export function useTheme(): ThemeV1 {
  const theme = use(ThemeContext);
  if (theme === undefined) {
    throw new Error("useTheme() needs a ThemeProvider above it.");
  }
  return theme;
}
