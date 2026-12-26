/**
 * The guest's history and the replay of a match (BG-45), over BG-44's endpoints: each
 * call runs as the guest (the guest session is created on first use and renewed once
 * when the server no longer knows it), and returns domain values. The generated SDK's
 * Zod validators read every body, the mappers check what a schema cannot, and every
 * failure leaves as an `ApiError`.
 *
 * @packageDocumentation
 */

import {
  infiniteQueryOptions,
  type QueryClient,
  queryOptions,
} from "@tanstack/react-query";

import { toHistoryPage, toReplayPage } from "../match/history-mapping";
import { WireMappingError } from "../match/match-mapping";
import type {
  HistoryPage,
  Replay,
  ReplayFrame,
  ReplayPage,
} from "../match/match-types";
import type { ApiClient } from "./api-client";
import { listMyMatches, replayMatch } from "./generated/sdk.gen";
import { type AsGuest, withGuest } from "./guest-session";
import { PREFETCH_GRACE_MS } from "./query-options";
import type { MatchId } from "./wire-ids";

/** How many matches a page of the history asks for. */
export const HISTORY_PAGE_SIZE = 20;

/** How many frames a page of a replay asks for: the most the API serves. */
export const REPLAY_PAGE_SIZE = 500;

/**
 * The most pages a replay is read in, a bound on a faulty server that always has more
 * (Q003): 200 pages of 500 frames are 100,000 events, far beyond any match.
 */
export const MAX_REPLAY_PAGES = 200;

/** The query key of the history. */
export const HISTORY_KEY = ["history"] as const;

/**
 * The query key of a match's replay.
 *
 * @param matchId - The match.
 * @returns The key.
 */
export function replayKey(matchId: MatchId) {
  return ["replay", matchId] as const;
}

function withSignal(signal: AbortSignal | undefined): { signal?: AbortSignal } {
  return signal === undefined ? {} : { signal };
}

/**
 * Loads one page of the guest's history (`GET /api/v1/me/matches`).
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param cursor - The previous page's `nextCursor`, or `null` for the first page.
 * @param signal - Cancels the request.
 * @returns The page, newest first.
 * @throws ApiError for every failure.
 */
export async function loadHistoryPage(
  queryClient: QueryClient,
  api: ApiClient,
  cursor: string | null,
  signal?: AbortSignal,
): Promise<HistoryPage> {
  const { value } = await withGuest(queryClient, api, async () => {
    const { data } = await listMyMatches({
      client: api,
      query: { limit: HISTORY_PAGE_SIZE, ...(cursor === null ? {} : { cursor }) },
      throwOnError: true,
      ...withSignal(signal),
    });
    return toHistoryPage(data);
  });
  return value;
}

/**
 * The Query options of the history: an infinite query whose pages follow each other by
 * their cursors. It does not retry, because a refusal will not change by itself; the
 * page offers "Try again".
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @returns Options for `useInfiniteQuery`.
 */
export function historyQueryOptions(queryClient: QueryClient, api: ApiClient) {
  return infiniteQueryOptions({
    queryKey: HISTORY_KEY,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      loadHistoryPage(queryClient, api, pageParam, signal),
    getNextPageParam: (last: HistoryPage) => last.nextCursor,
    retry: false,
  });
}

async function readReplay(
  api: ApiClient,
  matchId: MatchId,
  signal: AbortSignal | undefined,
): Promise<Replay> {
  const frames: ReplayFrame[] = [];
  let after = 0;
  for (let pages = 0; pages < MAX_REPLAY_PAGES; pages += 1) {
    const { data } = await replayMatch({
      client: api,
      path: { match_id: matchId },
      query: { after, limit: REPLAY_PAGE_SIZE },
      throwOnError: true,
      ...withSignal(signal),
    });
    const page: ReplayPage = toReplayPage(data, after);
    frames.push(...page.frames);
    if (page.nextAfter === null) {
      if (frames.length !== page.version) {
        throw new WireMappingError(
          "version",
          `the replay has ${String(frames.length)} frames, but its version is ${String(page.version)}`,
        );
      }
      return {
        matchId: page.matchId,
        seats: page.seats,
        settings: page.settings,
        status: page.status,
        version: page.version,
        frames,
      };
    }
    after = page.nextAfter;
  }
  throw new WireMappingError(
    "next_after",
    `the replay has more than ${String(MAX_REPLAY_PAGES)} pages`,
  );
}

/**
 * Loads a match's whole replay as the guest, page by page (`GET
 * /api/v1/matches/{id}/replay`, `after` the last frame it has): the viewer needs the
 * length to scrub over it (Q003). The header (status, version) is the last page's, the
 * freshest for a match in progress, and the frames are checked to number `version`.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param matchId - The match.
 * @param signal - Cancels the requests.
 * @returns The replay, with the guest it was read as.
 * @throws ApiError for every failure: `FORBIDDEN` for a match without the guest,
 *   `NOT_FOUND` for an unknown one, `invalid-response` for frames that do not add up.
 */
export async function loadReplayAsGuest(
  queryClient: QueryClient,
  api: ApiClient,
  matchId: MatchId,
  signal?: AbortSignal,
): Promise<AsGuest<Replay>> {
  return withGuest(queryClient, api, () => readReplay(api, matchId, signal));
}

/**
 * The Query options of a match's replay. A replay is read once per visit to the page:
 * it is not refetched when the window gets the focus, and it does not retry (a refusal
 * will not change by itself). A route's loader starts the request while the page's chunk
 * downloads (BG-77), and the page, a moment later, takes its answer instead of asking again.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param matchId - The match.
 * @returns Options for `useQuery`.
 */
export function replayQueryOptions(
  queryClient: QueryClient,
  api: ApiClient,
  matchId: MatchId,
) {
  return queryOptions({
    queryKey: replayKey(matchId),
    queryFn: ({ signal }) => loadReplayAsGuest(queryClient, api, matchId, signal),
    staleTime: PREFETCH_GRACE_MS,
    retry: false,
    refetchOnWindowFocus: false,
  });
}
