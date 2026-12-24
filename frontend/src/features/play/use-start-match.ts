import {
  type UseMutationResult,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import {
  type CreateMatchRequest,
  startMatchAsGuest,
  useApiClient,
} from "../../shared/api";
import type { MatchSnapshot } from "../../shared/match";

/**
 * Starts a match as the guest (TY711): creates the guest session on first use, then
 * posts the request; the snapshot of the new match is the mutation's data.
 *
 * @returns TanStack Query's mutation.
 */
export function useStartMatch(): UseMutationResult<
  MatchSnapshot,
  Error,
  CreateMatchRequest
> {
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    mutationFn: (request: CreateMatchRequest) =>
      startMatchAsGuest(queryClient, api, request),
  });
}
