import { useEffect } from "react";
import { useStore } from "zustand";

import type { ConnectionStatus } from "../ws/ws-client";
import type { GameSession, GameSessionState } from "./game-session";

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
 * Reads the status of a session's connection.
 *
 * @param session - The game room's session.
 * @returns Where the connection stands.
 */
export function useConnectionStatus(session: GameSession): ConnectionStatus {
  return useStore(session.connection, (state) => state.status);
}

/**
 * Keeps a session connected while the component is mounted (TY714): the effect
 * connects, and its clean-up aborts the connection, which closes the socket with 1000.
 *
 * @param session - The game room's session.
 */
export function useConnectedSession(session: GameSession): void {
  useEffect(() => {
    const controller = new AbortController();
    session.connect(controller.signal);
    return () => {
      controller.abort();
    };
  }, [session]);
}
