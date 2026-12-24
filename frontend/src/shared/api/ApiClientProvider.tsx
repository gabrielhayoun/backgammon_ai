import type { ReactNode } from "react";

import type { ApiClient } from "./api-client";
import { ApiClientContext } from "./api-client-context";

/** Props of {@link ApiClientProvider}. */
export interface ApiClientProviderProps {
  /** The page's API client, created once by the composition root. */
  readonly client: ApiClient;
  readonly children: ReactNode;
}

/** Gives its subtree the page's API client, which `useApiClient()` returns. */
export function ApiClientProvider({ client, children }: ApiClientProviderProps) {
  return <ApiClientContext value={client}>{children}</ApiClientContext>;
}
