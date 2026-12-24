/**
 * The match on the client (BG-26): read-only domain types for everything the server
 * sends, the mappers that build them from values the generated Zod schemas have parsed,
 * the reader of the match socket's frames, the writers of the client's messages, and
 * the notation of moves for display. Nothing here decides what is legal (ADR-003).
 *
 * @packageDocumentation
 */

export { helloMessage, toClientMessage } from "./client-messages";
export {
  boardViewOf,
  toDecision,
  toMatchEvent,
  toMatchSnapshot,
  toMatchState,
  toPlayGraph,
  toServerMessage,
  toUser,
  viewerOf,
  WireMappingError,
} from "./match-mapping";
export type {
  CheckerMove,
  CommandType,
  CrawfordStatus,
  Decision,
  DecisionKind,
  DoubleResponse,
  ErrorCode,
  GameCommand,
  GameState,
  GraphEdge,
  GraphNode,
  LegalPlay,
  MatchEvent,
  MatchMessage,
  MatchSettings,
  MatchSnapshot,
  MatchState,
  Phase,
  PlayGraph,
  Presence,
  PresenceStatus,
  Score,
  Seats,
  ServerMessage,
  User,
  UserKind,
  WinLevel,
} from "./match-types";
export { formatMove, formatMoves } from "./notation";
export type { ServerFrameResult } from "./server-frame";
export { parseServerFrame } from "./server-frame";
