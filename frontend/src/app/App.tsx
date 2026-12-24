import { defaultThemePreset } from "../domain/theme";
import { ThemeProvider, usePreferredColorScheme } from "../shared/theme";

export function App() {
  // Until players choose a theme (M3), the preset follows the system's light or dark
  // setting, and switching it re-themes the page in place.
  const preset = defaultThemePreset(usePreferredColorScheme());

  return (
    <ThemeProvider theme={preset.theme} className="min-h-dvh">
      <main className="grid min-h-dvh place-content-center p-6">
        <div className="grid gap-2 rounded-2xl border border-ui-border bg-ui-surface px-8 py-6 text-center">
          <h1 className="text-[length:clamp(2rem,6vw,3.5rem)] leading-[1.1] font-bold">
            Backgammon AI
          </h1>
          <p className="text-ui-text-muted">The board is coming in milestone M1.</p>
        </div>
      </main>
    </ThemeProvider>
  );
}
