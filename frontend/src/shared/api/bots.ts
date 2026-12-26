/**
 * The built-in bot catalogue (BG-68), over BG-63's `GET /api/v1/bots`: the call needs no
 * session, so it is not a guest's call; the generated SDK's Zod validator reads the body,
 * the mapper checks what a schema cannot, and every failure leaves as an `ApiError`.
 *
 * @packageDocumentation
 */

import { queryOptions } from "@tanstack/react-query";

import { toBotCatalogue } from "../match/bot-mapping";
import type { BotCatalogue } from "../match/bot-types";
import type { ApiClient } from "./api-client";
import { toApiError } from "./api-error";
import { listBots } from "./generated/sdk.gen";
import { PREFETCH_GRACE_MS } from "./query-options";

/** The query key of the catalogue. */
export const BOT_CATALOGUE_KEY = ["bot-catalogue"] as const;

/**
 * Loads the catalogue.
 *
 * @param api - The page's API client.
 * @param signal - Cancels the request.
 * @returns The bots in the server's order, with the ratings' run.
 * @throws ApiError for every failure: `unreachable`, or `invalid-response` for an answer
 *   the contract does not describe or a list that is not in order.
 */
export async function loadBotCatalogue(
  api: ApiClient,
  signal?: AbortSignal,
): Promise<BotCatalogue> {
  try {
    const { data } = await listBots({
      client: api,
      throwOnError: true,
      ...(signal === undefined ? {} : { signal }),
    });
    return toBotCatalogue(data);
  } catch (error) {
    throw toApiError(error);
  }
}

/**
 * The Query options of the catalogue. It is stale after a few seconds, so that each visit
 * to the page asks again (a bot's availability changes with the operator's switch and
 * budget) while a route's loader and the page it opens, a moment apart, share one request
 * (BG-77); it does not retry, because the page offers "Try again", and it is not refetched when the window
 * gets the focus, so that the list never changes under a guest who is choosing (spec Q012).
 *
 * @param api - The page's API client.
 * @returns Options for `useQuery`.
 */
export function botCatalogueOptions(api: ApiClient) {
  return queryOptions({
    queryKey: BOT_CATALOGUE_KEY,
    queryFn: ({ signal }) => loadBotCatalogue(api, signal),
    staleTime: PREFETCH_GRACE_MS,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
