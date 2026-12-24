/**
 * The composition root (Y103, TY712): every service of the page is built here, once,
 * from what the page provides, and reaches the routes through the router's context and
 * the components through React context. `main.tsx` passes the browser; tests pass the
 * fake socket, a manual clock and the test origin.
 *
 * @packageDocumentation
 */

import { QueryClient } from "@tanstack/react-query";

import {
  type ApiClient,
  type CommandId,
  createApiClient,
  renewGuest,
} from "../shared/api";
import { GameSession, GameSessions } from "../shared/game-session";
import {
  browserScheduler,
  createBrowserSocketFactory,
  matchSocketUrl,
  type PageLocation,
  type Scheduler,
  type SocketFactory,
  WsClient,
} from "../shared/ws";

/** What the app needs from the page it runs in. */
export interface AppPlatform {
  /** The page's location: its origin for REST, its scheme and host for the socket. */
  readonly location: PageLocation & { readonly origin: string };
  /** Opens the match sockets. */
  readonly socketFactory: SocketFactory;
  /** Waits between reconnections. */
  readonly scheduler: Scheduler;
  /** The reconnection jitter's source; `Math.random` when left out. */
  readonly random?: () => number;
  /** Makes command ids; UUIDv7 from the clock and Web Crypto when left out. */
  readonly createCommandId?: () => CommandId;
}

/** The page's services, which the router carries to every route. */
export interface AppContext {
  readonly queryClient: QueryClient;
  readonly api: ApiClient;
  /** One game session per match, for the page's lifetime. */
  readonly games: GameSessions;
}

/**
 * The browser as a platform.
 *
 * @returns The page's location, the browser's WebSocket and timers.
 */
export function browserPlatform(): AppPlatform {
  return {
    location: window.location,
    socketFactory: createBrowserSocketFactory(),
    scheduler: browserScheduler,
  };
}

/**
 * Builds the page's services.
 *
 * @param platform - What the page provides.
 * @returns The query client, the API client bound to the page's origin, and the
 *   registry of game sessions, whose sockets renew the guest session on 4401.
 */
export function createAppContext(platform: AppPlatform): AppContext {
  const queryClient = new QueryClient();
  const api = createApiClient(platform.location.origin);
  const { random, createCommandId } = platform;
  const games = new GameSessions(
    (matchId) =>
      new GameSession({
        matchId,
        client: (lastSeq) =>
          new WsClient({
            url: matchSocketUrl(platform.location, matchId),
            socketFactory: platform.socketFactory,
            scheduler: platform.scheduler,
            lastSeq,
            renewSession: () => renewGuest(queryClient, api),
            ...(random === undefined ? {} : { random }),
            ...(createCommandId === undefined ? {} : { createCommandId }),
          }),
      }),
  );
  return { queryClient, api, games };
}
