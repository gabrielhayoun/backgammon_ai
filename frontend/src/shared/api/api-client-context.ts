import { createContext } from "react";

import type { ApiClient } from "./api-client";

/**
 * The API client of the page, which the composition root creates once (TY712); `null`
 * outside an {@link ApiClientProvider}.
 */
export const ApiClientContext = createContext<ApiClient | null>(null);
