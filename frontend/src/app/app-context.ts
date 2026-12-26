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
  type MatchId,
  renewGuest,
} from "../shared/api";
import { AnimationQueue } from "../shared/animation";
import { SoundBoard } from "../shared/audio";
import {
  type GameSessionState,
  GameSession,
  GameSessions,
  WatchSession,
} from "../shared/game-session";
import type { User } from "../shared/match";
import type { ReadonlyStore } from "../shared/store/readonly-store";
import {
  Preferences,
  type KeyValueStorage,
  prefersReducedMotion,
} from "../shared/preferences";
import {
  browserScheduler,
  createBrowserSocketFactory,
  matchSocketUrl,
  type PageLocation,
  type Scheduler,
  type SocketFactory,
  WatchClient,
  WsClient,
} from "../shared/ws";

/** What the app needs from the page it runs in. */
export interface AppPlatform {
  /** The page's location: its origin for REST, its scheme and host for the socket. */
  readonly location: PageLocation & { readonly origin: string };
  /** Opens the match sockets. */
  readonly socketFactory: SocketFactory;
  /** Waits between reconnections, and between the steps of an animation. */
  readonly scheduler: Scheduler;
  /** The reconnection jitter's source; `Math.random` when left out. */
  readonly random?: () => number;
  /** Makes command ids; UUIDv7 from the clock and Web Crypto when left out. */
  readonly createCommandId?: () => CommandId;
  /** Keeps the preferences (BG-28); they last for the page only when left out. */
  readonly storage?: KeyValueStorage | null;
  /** Whether the system asks for reduced motion now; never when left out. */
  readonly prefersReducedMotion?: () => boolean;
  /** Creates the audio context of the sounds; silence when left out. */
  readonly createAudioContext?: () => AudioContext | null;
}

/** What an animation queue follows: a player's session or a watcher's. */
export interface AnimatedSession {
  readonly store: ReadonlyStore<
    Pick<GameSessionState, "match" | "lastEvent" | "seats">
  >;
}

/** The page's services, which the router carries to every route. */
export interface AppContext {
  readonly queryClient: QueryClient;
  readonly api: ApiClient;
  /** One game session per match, for the page's lifetime. */
  readonly games: GameSessions;
  /** The animation speed and the sound, kept on this device (BG-28). */
  readonly preferences: Preferences;
  /** The page's sound effects. */
  readonly sounds: SoundBoard;
  /** Opens a watcher's session on a match of the arena (BG-71), not yet connected. */
  readonly watch: (matchId: MatchId) => WatchSession;
  /** Waits between the steps of an animation, and between the frames of a replay. */
  readonly scheduler: Scheduler;
  /** Whether the system asks for reduced motion now. */
  readonly reducedMotion: () => boolean;
  /**
   * Builds a room's animation queue over its session, for the user who plays; `null` for
   * a watcher, who plays no side, so every play is drawn. `silent` leaves the sounds out:
   * the landing page's hero (BG-76) is not a game, and never makes a noise.
   */
  readonly animate: (
    session: AnimatedSession,
    me: User | null,
    options?: { readonly silent?: boolean },
  ) => AnimationQueue;
}

function localStorageOrNull(): KeyValueStorage | null {
  try {
    return window.localStorage;
  } catch {
    // Storage blocked by the browser's settings.
    return null;
  }
}

function browserAudioContext(): AudioContext | null {
  return typeof AudioContext === "function" ? new AudioContext() : null;
}

/**
 * The browser as a platform.
 *
 * @returns The page's location, the browser's WebSocket, timers, `localStorage`,
 *   reduced-motion setting and Web Audio.
 */
export function browserPlatform(): AppPlatform {
  return {
    location: window.location,
    socketFactory: createBrowserSocketFactory(),
    scheduler: browserScheduler,
    storage: localStorageOrNull(),
    prefersReducedMotion,
    createAudioContext: browserAudioContext,
  };
}

/**
 * Builds the page's services.
 *
 * @param platform - What the page provides.
 * @returns The query client, the API client bound to the page's origin, the registry
 *   of game sessions and the factory of watcher sessions, whose sockets renew the guest
 *   session on 4401, the preferences, the sounds, and the factory of the rooms'
 *   animation queues.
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
  const watch = (matchId: MatchId): WatchSession =>
    new WatchSession({
      matchId,
      client: (lastSeq) =>
        new WatchClient({
          url: matchSocketUrl(platform.location, matchId),
          socketFactory: platform.socketFactory,
          scheduler: platform.scheduler,
          lastSeq,
          renewSession: () => renewGuest(queryClient, api),
          ...(random === undefined ? {} : { random }),
        }),
    });
  const preferences = new Preferences(platform.storage ?? null);
  const sounds = new SoundBoard({
    createContext: platform.createAudioContext ?? (() => null),
    enabled: () => preferences.store.getState().sound,
  });
  const reducedMotion = platform.prefersReducedMotion ?? (() => false);
  const animate = (
    session: AnimatedSession,
    me: User | null,
    options: { readonly silent?: boolean } = {},
  ) =>
    new AnimationQueue({
      session: session.store,
      scheduler: platform.scheduler,
      timing: () => ({
        speed: preferences.store.getState().speed,
        reducedMotion: reducedMotion(),
      }),
      ...(options.silent === true ? {} : { sounds }),
      // The plays of the user's own sides are drawn by their moves already.
      isOwnSide: (side) =>
        me !== null && session.store.getState().seats?.[side].id === me.id,
    });
  return {
    queryClient,
    api,
    games,
    watch,
    preferences,
    sounds,
    scheduler: platform.scheduler,
    reducedMotion,
    animate,
  };
}
