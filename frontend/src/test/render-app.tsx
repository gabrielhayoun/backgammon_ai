/**
 * Renders a component as the app does (TY741): with a fresh `QueryClient` without
 * retries, the page's API client bound to the test origin, and a theme. Only the network
 * edge is faked, with MSW (`mock-api.ts`) and the fake socket (`fake-socket.ts`).
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactNode } from "react";

import { getThemePreset } from "../domain/theme";
import { type ApiClient, ApiClientProvider, createApiClient } from "../shared/api";
import { ThemeProvider } from "../shared/theme";
import { TEST_ORIGIN } from "./mock-api";

/**
 * A query client for one test: no retries, so a refusal shows at once.
 *
 * @returns A new client.
 */
export function testQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

/** What {@link renderWithProviders} returns besides Testing Library's result. */
export interface ProvidersResult extends RenderResult {
  readonly queryClient: QueryClient;
  readonly api: ApiClient;
}

/**
 * Renders a component inside the app's providers.
 *
 * @param ui - The component.
 * @returns Testing Library's result, with the query client and the API client used.
 */
export function renderWithProviders(ui: ReactNode): ProvidersResult {
  const queryClient = testQueryClient();
  const api = createApiClient(TEST_ORIGIN);
  const result = render(
    <QueryClientProvider client={queryClient}>
      <ApiClientProvider client={api}>
        <ThemeProvider theme={getThemePreset("classic-tournament").theme}>
          {ui}
        </ThemeProvider>
      </ApiClientProvider>
    </QueryClientProvider>,
  );
  return { ...result, queryClient, api };
}
