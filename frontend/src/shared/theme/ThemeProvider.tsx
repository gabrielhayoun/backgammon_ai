import type { CSSProperties, ReactNode } from "react";

import {
  BACKGROUND_CSS_VARIABLE,
  colorSchemeOf,
  type ThemeV1,
  toCssVariables,
} from "../../domain/theme";
import { BACKGROUND_IMAGE_URLS } from "./background-images";
import { ThemeContext } from "./theme-context";

/** Props of {@link ThemeProvider}. */
export interface ThemeProviderProps {
  /** The theme to apply to everything inside. */
  readonly theme: ThemeV1;
  /** Extra classes for the element the provider renders, such as `min-h-dvh`. */
  readonly className?: string;
  readonly children: ReactNode;
}

const ROOT_CLASS = "text-ui-text";

/**
 * Applies a theme to its children (ADR-008). It renders one element that carries a
 * `--theme-*` variable per colour token, paints the theme's background, and sets the
 * text colour and `color-scheme`; the SVG board and Tailwind's theme colours read those
 * variables. It also provides the theme to `useTheme()`. Providers can be nested or
 * placed side by side, and a new `theme` re-themes the same element in place.
 */
export function ThemeProvider({ theme, className, children }: ThemeProviderProps) {
  const style: CSSProperties = {
    ...toCssVariables(theme, BACKGROUND_IMAGE_URLS),
    background: `var(${BACKGROUND_CSS_VARIABLE})`,
    colorScheme: colorSchemeOf(theme),
  };

  return (
    <ThemeContext value={theme}>
      <div
        data-testid="theme-root"
        className={className === undefined ? ROOT_CLASS : `${ROOT_CLASS} ${className}`}
        style={style}
      >
        {children}
      </div>
    </ThemeContext>
  );
}
