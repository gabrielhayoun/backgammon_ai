import type { ThemeV1 } from "../../domain/theme";
import { ThemeProvider } from "../../shared/theme";

/** Props of {@link ThemeStrip}. */
export interface ThemeStripProps {
  /** The theme to show; the strip is drawn in it, whatever theme the page wears. */
  readonly theme: ThemeV1;
}

/**
 * A strip of a theme's main colours: the frame, the bed, both kinds of points, both
 * sides' checkers and the accent. It is drawn inside a nested `ThemeProvider` with the
 * Tailwind colours of that theme, so no colour is written here (ADR-008). Decorative:
 * the theme is always named in text beside it.
 */
export function ThemeStrip({ theme }: ThemeStripProps) {
  return (
    <span aria-hidden="true" className="shrink-0">
      <ThemeProvider
        theme={theme}
        className="flex h-10 w-28 overflow-hidden rounded-lg border-2 border-ui-border"
      >
        <span className="w-3 bg-board-frame" />
        <span className="w-4 bg-board-bed" />
        <span className="w-3 bg-points-odd" />
        <span className="w-3 bg-points-even" />
        <span className="flex w-8 items-center justify-center gap-0.5 bg-board-bed">
          <span className="size-3 rounded-full border border-checkers-white-edge bg-checkers-white-fill" />
          <span className="size-3 rounded-full border border-checkers-black-edge bg-checkers-black-fill" />
        </span>
        <span className="w-3 bg-ui-accent" />
      </ThemeProvider>
    </span>
  );
}
