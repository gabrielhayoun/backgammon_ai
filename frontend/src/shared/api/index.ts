/**
 * The wire contract on the client (BG-25, ADR-006): reading values from the wire with
 * the generated Zod schemas, and the branded ids they carry (TY107); the protocol
 * version, the sentences of the error codes and REST failures (BG-26), the guest's
 * history and replays (BG-45), the bot catalogue (BG-68), and the arena (BG-71). The generated
 * client itself, in `generated/` (the SDK, the Zod schemas, the TanStack Query options),
 * is regenerated with `make gen-types` and never edited by hand; generated DTOs become
 * domain types in `src/shared`, never inside that folder.
 *
 * @packageDocumentation
 */

export type { StartExhibitionRequest } from "./arena";
export {
  EXHIBITIONS_KEY,
  EXHIBITIONS_REFRESH_MS,
  exhibitionsQueryOptions,
  loadExhibitions,
  startExhibitionAsGuest,
} from "./arena";
export type { ApiClient } from "./api-client";
export { createApiClient } from "./api-client";
export type { ApiFailure } from "./api-error";
export { ApiError, describeApiError, toApiError } from "./api-error";
export type { ApiClientProviderProps } from "./ApiClientProvider";
export { ApiClientProvider } from "./ApiClientProvider";
export { describeErrorCode } from "./error-messages";
export { BOT_CATALOGUE_KEY, botCatalogueOptions, loadBotCatalogue } from "./bots";
export type { CreateMatchRequest } from "./generated/types.gen";
export type { AsGuest } from "./guest-session";
export {
  ensureGuest,
  GUEST_SESSION_KEY,
  guestSessionOptions,
  loadMatchAsGuest,
  renewGuest,
  startMatchAsGuest,
  withGuest,
} from "./guest-session";
export {
  HISTORY_KEY,
  HISTORY_PAGE_SIZE,
  historyQueryOptions,
  loadHistoryPage,
  loadReplayAsGuest,
  MAX_REPLAY_PAGES,
  REPLAY_PAGE_SIZE,
  replayKey,
  replayQueryOptions,
} from "./history";
export { PROTOCOL_VERSION } from "./protocol-version";
export { readReplay } from "./recorded-replay";
export { definedQueryOptions } from "./query-options";
export { useApiClient } from "./use-api-client";

export type { WireIssue, WireParseResult } from "./wire";
export { formatWireIssue, parseWire } from "./wire";
export type { CommandId, MatchId, PlayId, TurnId, UserId } from "./wire-ids";
export {
  isCommandId,
  isMatchId,
  isPlayId,
  isTurnId,
  isUserId,
  toCommandId,
  toMatchId,
  toPlayId,
  toTurnId,
  toUserId,
} from "./wire-ids";
