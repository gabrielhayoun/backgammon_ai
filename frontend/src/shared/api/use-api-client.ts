import { use } from "react";

import type { ApiClient } from "./api-client";
import { ApiClientContext } from "./api-client-context";

/**
 * Reads the page's API client.
 *
 * @returns The client of the nearest `ApiClientProvider`.
 * @throws Error outside an `ApiClientProvider`.
 */
export function useApiClient(): ApiClient {
  const client = use(ApiClientContext);
  if (client === null) {
    throw new Error("useApiClient needs an ApiClientProvider above it.");
  }
  return client;
}
