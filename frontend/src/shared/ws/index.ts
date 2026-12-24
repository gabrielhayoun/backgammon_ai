/**
 * The match socket's client (BG-26, ADR-005): `WsClient`, which connects, says `hello`,
 * reconnects by close code, numbers commands with UUIDv7 ids and resends the unanswered
 * ones, and reads every frame with the generated schemas; and the seams it is built on
 * (the socket factory and the scheduler), which tests replace.
 *
 * @packageDocumentation
 */

export type { RefusalReason } from "./close-codes";
export { randomCommandId } from "./command-id";
export type { Scheduler } from "./scheduler";
export { browserScheduler } from "./scheduler";
export type {
  MatchSocket,
  PageLocation,
  SocketFactory,
  SocketHandlers,
} from "./socket";
export { createBrowserSocketFactory, matchSocketUrl } from "./socket";
export type {
  CommandOutcome,
  ConnectionState,
  ConnectionStatus,
  InvalidFrame,
  Refusal,
  WsClientEvents,
  WsClientOptions,
} from "./ws-client";
export { WsClient } from "./ws-client";
