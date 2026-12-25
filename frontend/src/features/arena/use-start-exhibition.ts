import {
  type UseMutationResult,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import {
  type StartExhibitionRequest,
  startExhibitionAsGuest,
  useApiClient,
} from "../../shared/api";
import type { Exhibition } from "../../shared/match";

/**
 * Starts an exhibition as the guest (TY711): creates the guest session on first use, then
 * posts the request; the new exhibition is the mutation's data.
 *
 * @returns TanStack Query's mutation.
 */
export function useStartExhibition(): UseMutationResult<
  Exhibition,
  Error,
  StartExhibitionRequest
> {
  const queryClient = useQueryClient();
  const api = useApiClient();
  return useMutation({
    mutationFn: (request: StartExhibitionRequest) =>
      startExhibitionAsGuest(queryClient, api, request),
  });
}
