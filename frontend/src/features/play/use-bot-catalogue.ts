import { useQuery } from "@tanstack/react-query";

import {
  botCatalogueOptions,
  describeApiError,
  toApiError,
  useApiClient,
} from "../../shared/api";
import type { BotCatalogue } from "../../shared/match";
import type { CatalogueView } from "./BotPicker";

/** The catalogue as the page uses it. */
export interface BotCatalogueState {
  /** What the picker shows. */
  readonly view: CatalogueView;
  /** The list, or `null` while it is loading or failed. */
  readonly catalogue: BotCatalogue | null;
  /** Asks the server again, keeping the list shown until the answer comes. */
  readonly refresh: () => void;
}

/**
 * Reads the bot catalogue (TY711). A failure with no list to show is the `failed` view,
 * with its retry; a refetch that fails while a list is shown keeps the list.
 *
 * @returns The view, the list and a way to ask again.
 */
export function useBotCatalogue(): BotCatalogueState {
  const api = useApiClient();
  const query = useQuery(botCatalogueOptions(api));
  const refresh = (): void => {
    void query.refetch();
  };
  const catalogue = query.data ?? null;
  if (catalogue !== null) {
    return { view: { status: "ready", catalogue }, catalogue, refresh };
  }
  // A failed query stays failed while it is asked again: that is loading.
  if (query.isError && !query.isFetching) {
    return {
      view: {
        status: "failed",
        message: describeApiError(toApiError(query.error)),
        onRetry: refresh,
      },
      catalogue,
      refresh,
    };
  }
  return { view: { status: "loading" }, catalogue, refresh };
}
