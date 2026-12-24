/**
 * The REST calls of the playable slice (BG-23), as a guest: the guest session is created
 * on first use, kept in TanStack Query's cache, and renewed when the server no longer
 * knows it; starting and loading a match go through it and return domain values. Every
 * failure leaves as an `ApiError`.
 *
 * @packageDocumentation
 */

import { type QueryClient, queryOptions } from "@tanstack/react-query";

import { toMatchSnapshot, toUser } from "../match/match-mapping";
import type { MatchSnapshot, User } from "../match/match-types";
import type { ApiClient } from "./api-client";
import { ApiError, toApiError } from "./api-error";
import { loadMatchOptions } from "./generated/@tanstack/react-query.gen";
import { createGuestSession, startMatch } from "./generated/sdk.gen";
import type { CreateMatchRequest } from "./generated/types.gen";
import { definedQueryOptions } from "./query-options";
import type { MatchId } from "./wire-ids";

/** The query key of the guest session. */
export const GUEST_SESSION_KEY = ["guest-session"] as const;

/** A result obtained as a guest, with the guest it was obtained as. */
export interface AsGuest<T> {
  readonly me: User;
  readonly value: T;
}

/**
 * The query of the guest session: it posts `/api/v1/guest-sessions`, which creates a
 * guest and sets the session cookie, or returns the user of a valid cookie (BG-23), and
 * keeps the user until renewed.
 *
 * @param api - The page's API client.
 * @returns Query options with an infinite stale time.
 */
export function guestSessionOptions(api: ApiClient) {
  return queryOptions({
    queryKey: GUEST_SESSION_KEY,
    queryFn: async ({ signal }) => {
      const { data } = await createGuestSession({
        client: api,
        signal,
        throwOnError: true,
      });
      return toUser(data);
    },
    staleTime: Number.POSITIVE_INFINITY,
  });
}

/**
 * The guest this page acts as, created on first use and cached afterwards.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @returns The guest.
 * @throws ApiError when the session cannot be created.
 */
export async function ensureGuest(
  queryClient: QueryClient,
  api: ApiClient,
): Promise<User> {
  try {
    return await queryClient.query(guestSessionOptions(api));
  } catch (error) {
    throw toApiError(error);
  }
}

/**
 * Starts a guest session again, after the server stopped knowing the last one (an
 * expired cookie, a restarted server); renewals made at the same time share a request.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @returns The new guest.
 * @throws ApiError when the session cannot be created.
 */
export async function renewGuest(
  queryClient: QueryClient,
  api: ApiClient,
): Promise<User> {
  try {
    return await queryClient.query({ ...guestSessionOptions(api), staleTime: 0 });
  } catch (error) {
    throw toApiError(error);
  }
}

function isNotAuthenticated(error: ApiError): boolean {
  return error.failure.kind === "refused" && error.failure.code === "NOT_AUTHENTICATED";
}

async function attempt<T>(call: () => Promise<T>): Promise<T> {
  try {
    return await call();
  } catch (error) {
    throw toApiError(error);
  }
}

/**
 * Runs a REST call as the guest: ensures the guest session first, and when the call is
 * refused with `NOT_AUTHENTICATED`, renews the session and runs it once more.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param call - The call; it may throw what the generated client throws.
 * @returns The call's result, with the guest it ran as.
 * @throws ApiError for every failure.
 */
export async function withGuest<T>(
  queryClient: QueryClient,
  api: ApiClient,
  call: () => Promise<T>,
): Promise<AsGuest<T>> {
  const me = await ensureGuest(queryClient, api);
  try {
    return { me, value: await attempt(call) };
  } catch (error) {
    if (!(error instanceof ApiError) || !isNotAuthenticated(error)) {
      throw error;
    }
  }
  const renewed = await renewGuest(queryClient, api);
  return { me: renewed, value: await attempt(call) };
}

/**
 * Starts a match as the guest (`POST /api/v1/matches`).
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param request - The opponent and the format.
 * @returns The new match's snapshot, between games.
 * @throws ApiError for every failure.
 */
export async function startMatchAsGuest(
  queryClient: QueryClient,
  api: ApiClient,
  request: CreateMatchRequest,
): Promise<MatchSnapshot> {
  const { value } = await withGuest(queryClient, api, async () => {
    const { data } = await startMatch({
      client: api,
      body: request,
      throwOnError: true,
    });
    return toMatchSnapshot(data);
  });
  return value;
}

/**
 * Loads a match as the guest (`GET /api/v1/matches/{id}`), through TanStack Query.
 *
 * @param queryClient - The page's query client.
 * @param api - The page's API client.
 * @param matchId - The match.
 * @returns The match as it stands, with the guest it was loaded as.
 * @throws ApiError for every failure, `FORBIDDEN` for a match without the guest.
 */
export async function loadMatchAsGuest(
  queryClient: QueryClient,
  api: ApiClient,
  matchId: MatchId,
): Promise<AsGuest<MatchSnapshot>> {
  return withGuest(queryClient, api, async () => {
    const snapshot = await queryClient.query(
      definedQueryOptions(
        loadMatchOptions({ client: api, path: { match_id: matchId } }),
      ),
    );
    return toMatchSnapshot(snapshot);
  });
}
