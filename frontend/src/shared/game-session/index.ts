/**
 * The live match (BG-26): `GameSession`, which applies snapshots and events in `seq`
 * order and holds the pending decision in a Zustand vanilla store; the registry that
 * keeps one session per match; `WatchSession` (BG-71), the watcher's, which has no
 * decision and no way to act; and the hooks that connect a session and read its stores
 * in React.
 *
 * @packageDocumentation
 */

export type {
  AppliedEvent,
  GameSessionOptions,
  GameSessionState,
  SessionNotice,
} from "./game-session";
export { GameSession } from "./game-session";
export type { WatchSessionOptions, WatchState } from "./watch-session";
export { WatchSession } from "./watch-session";
export { GameSessions } from "./game-sessions";
export {
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
  useWatchState,
} from "./use-game-session";
