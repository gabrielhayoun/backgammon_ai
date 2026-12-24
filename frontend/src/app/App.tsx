import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";

import { defaultThemePreset } from "../domain/theme";
import { ApiClientProvider } from "../shared/api";
import { ThemeProvider, usePreferredColorScheme } from "../shared/theme";
import type { AppContext } from "./app-context";
import type { AppRouter } from "./router";

/** Props of {@link App}. */
export interface AppProps {
  /** The page's services, built once by `createAppContext`. */
  readonly context: AppContext;
  /** The router, built once over the same services by `createAppRouter`. */
  readonly router: AppRouter;
}

/**
 * The app: the theme (which follows the system's light or dark setting until players
 * choose one in M3), TanStack Query, the API client, and the routes. Its services and its
 * router are built outside React and passed in (TZ421).
 */
export function App({ context, router }: AppProps) {
  const preset = defaultThemePreset(usePreferredColorScheme());
  return (
    <ThemeProvider theme={preset.theme} className="min-h-dvh">
      <QueryClientProvider client={context.queryClient}>
        <ApiClientProvider client={context.api}>
          <RouterProvider router={router} />
        </ApiClientProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
