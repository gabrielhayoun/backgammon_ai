/**
 * The arena's REST calls (BG-71), over BG-67's endpoints: the live and recent
 * exhibitions, and the start of one. Each call runs as the guest (the guest session is
 * created on first use and renewed once when the server no longer knows it), the
 * generated SDK's Zod validators read every body, the mappers check what a schema cannot,
 * and every failure leaves as an `ApiError`.
 *
 * @packageDocumentation
 */

import { type QueryClient, queryOptions } from "@tanstack/react-query";

import { toExhibition, toExhibitions } from "../match/arena-mapping";
import type { Exhibition } from "../match/match-types";
import type { ApiClient } from "./api-client";
import { listExhibitions, startExhibition } from "./generated/sdk.gen";
import type { StartExhibitionRequest } from "./generated/types.gen";
import { withGuest } from "./guest-session";

export type { StartExhibitionRequest };

/** The query key of the arena's list. */
export const EXHIBITIONS_KEY = ["exhibitions"] as const;

/** How often the arena's list asks again while it is open, in milliseconds. */
export const EXHIBITIONS_REFRESH_MS = 5000;

/**
 * Loads the live and the recent exhibitions (`GET /api/v1/arena/matches`).
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param signal - Cancels the request.
 * @returns The exhibitions, newest first.
 * @throws ApiError for every failure.
 */
export async function loadExhibitions(
  queryClient: QueryClient,
  api: ApiClient,
  signal?: AbortSignal,
): Promise<readonly Exhibition[]> {
  const { value } = await withGuest(queryClient, api, async () => {
    const { data } = await listExhibitions({
      client: api,
      throwOnError: true,
      ...(signal === undefined ? {} : { signal }),
    });
    return toExhibitions(data);
  });
  return value;
}

/**
 * The Query options of the arena's list: it asks again every `refreshMs` while the page
 * is open and its tab is shown (TanStack Query pauses the interval in a hidden tab), so a
 * match that starts or ends elsewhere appears without a click. It does not retry, because
 * the page offers "Try again".
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param refreshMs - The refresh interval; {@link EXHIBITIONS_REFRESH_MS} when left out.
 * @returns Options for `useQuery`.
 */
export function exhibitionsQueryOptions(
  queryClient: QueryClient,
  api: ApiClient,
  refreshMs: number = EXHIBITIONS_REFRESH_MS,
) {
  return queryOptions({
    queryKey: EXHIBITIONS_KEY,
    queryFn: ({ signal }) => loadExhibitions(queryClient, api, signal),
    refetchInterval: refreshMs,
    retry: false,
  });
}

/**
 * Starts an exhibition as the guest (`POST /api/v1/arena/matches`).
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param request - The two bots, their levels and the format.
 * @returns The new exhibition, in progress.
 * @throws ApiError for every failure: `BOT_UNAVAILABLE` (a bot, or a paid one while the
 *   kill switch is on or the budget is spent) and `LIMIT_REACHED` (the arena is full, a
 *   paid exhibition is running, or the guest already has one) are refusals the page says.
 */
export async function startExhibitionAsGuest(
  queryClient: QueryClient,
  api: ApiClient,
  request: StartExhibitionRequest,
): Promise<Exhibition> {
  const { value } = await withGuest(queryClient, api, async () => {
    const { data } = await startExhibition({
      client: api,
      body: request,
      throwOnError: true,
    });
    return toExhibition(data);
  });
  return value;
}
