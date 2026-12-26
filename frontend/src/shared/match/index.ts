/**
 * The match on the client (BG-26): read-only domain types for everything the server
 * sends, the mappers that build them from values the generated Zod schemas have parsed,
 * the reader of the match socket's frames, the writers of the client's messages, and
 * the notation of moves for display. Nothing here decides what is legal (ADR-003).
 *
 * @packageDocumentation
 */

export { toExhibition, toExhibitions } from "./arena-mapping";
export { toBotCatalogue } from "./bot-mapping";
export type {
  BotCatalogue,
  BotCommentary,
  BotEntry,
  BotRating,
  Difficulty,
  PubEvalRecord,
  RatingsRun,
} from "./bot-types";
export { helloMessage, toClientMessage } from "./client-messages";
export type { CommentarySpeaker, Talk } from "./commentary";
export { linesAt, mergeCommentary, noticesOf, speakersOf } from "./commentary";
export {
  toHistoryPage,
  toMatchSummary,
  toReplayFrame,
  toReplayPage,
} from "./history-mapping";
export {
  boardViewOf,
  toDecision,
  toEventCommentary,
  toMatchEvent,
  toMatchSnapshot,
  toMatchState,
  toPlayGraph,
  toServerMessage,
  toSnapshotCommentary,
  toUser,
  toWatcherMessage,
  viewerOf,
  WireMappingError,
} from "./match-mapping";
export type {
  CheckerMove,
  CommandType,
  CommentaryKind,
  CommentaryLine,
  CrawfordStatus,
  Decision,
  Exhibition,
  DecisionKind,
  DoubleResponse,
  ErrorCode,
  GameCommand,
  GameState,
  GraphEdge,
  GraphNode,
  HistoryPage,
  LegalPlay,
  MatchEvent,
  MatchFormat,
  MatchMessage,
  MatchResult,
  MatchSettings,
  MatchSnapshot,
  MatchState,
  MatchStatus,
  MatchSummary,
  Phase,
  PlayGraph,
  PositionAnalysis,
  Presence,
  PresenceStatus,
  Replay,
  ReplayFrame,
  ReplayPage,
  Score,
  Seats,
  ServerMessage,
  SideChances,
  User,
  UserKind,
  WatcherMessage,
  WinLevel,
} from "./match-types";
export { formatMove, formatMoves } from "./notation";
export type {
  FrameResult,
  ServerFrameResult,
  WatcherFrameResult,
} from "./server-frame";
export { parseServerFrame, parseWatcherFrame } from "./server-frame";
