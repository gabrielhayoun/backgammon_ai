/**
 * The live match (BG-26): `GameSession`, which applies snapshots and events in `seq`
 * order and holds the pending decision in a Zustand vanilla store; the registry that
 * keeps one session per match; and the hooks that connect a session and read its stores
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
export { GameSessions } from "./game-sessions";
export {
  useConnectedSession,
  useConnectionStatus,
  useSessionState,
} from "./use-game-session";
