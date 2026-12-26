import { useEffect } from "react";
import { useStore } from "zustand";

import type { ReadonlyStore } from "../store/readonly-store";
import type { ConnectionState, ConnectionStatus } from "../ws/match-link";
import type { GameSession, GameSessionState } from "./game-session";
import type { WatchSession, WatchState } from "./watch-session";

/** What the hooks need of a session: a connection to keep, and its status. */
interface Connected {
  readonly connection: ReadonlyStore<ConnectionState>;
  readonly connect: (signal: AbortSignal) => void;
}

/**
 * Reads a slice of a session's state, and re-renders when it changes (TY704, TY712).
 * Select primitives or stable references: a selector that builds a new object on every
 * call would re-render forever.
 *
 * @param session - The game room's session.
 * @param selector - Picks what the component renders.
 * @returns The selected slice.
 */
export function useSessionState<T>(
  session: GameSession,
  selector: (state: GameSessionState) => T,
): T {
  return useStore(session.store, selector);
}

/**
 * Reads a slice of a watcher's session, and re-renders when it changes (TY704, TY712).
 * Select primitives or stable references.
 *
 * @param session - The watch view's session.
 * @param selector - Picks what the component renders.
 * @returns The selected slice.
 */
export function useWatchState<T>(
  session: WatchSession,
  selector: (state: WatchState) => T,
): T {
  return useStore(session.store, selector);
}

/**
 * Reads the status of a session's connection.
 *
 * @param session - The game room's or the watch view's session.
 * @returns Where the connection stands.
 */
export function useConnectionStatus(session: Connected): ConnectionStatus {
  return useStore(session.connection, (state) => state.status);
}

/**
 * Keeps a session connected while the component is mounted (TY714): the effect
 * connects, and its clean-up aborts the connection, which closes the socket with 1000.
 *
 * @param session - The game room's or the watch view's session.
 */
export function useConnectedSession(session: Connected): void {
  useEffect(() => {
    const controller = new AbortController();
    session.connect(controller.signal);
    return () => {
      controller.abort();
    };
  }, [session]);
}
