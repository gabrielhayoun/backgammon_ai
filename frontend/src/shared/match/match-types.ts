/**
 * The match as the client knows it: read-only domain types for everything the server
 * sends (TY107, TY300). They are built only by the mappers of `match-mapping.ts`, from
 * values the generated Zod schemas have parsed; no component ever sees a wire DTO. Ids
 * are branded, positions, dice and the cube use the board's own types, and the closed
 * sets are the contract's literal unions (TY109).
 *
 * @packageDocumentation
 */

import type { BoardPosition, CubeState, DieValue, Side } from "../../domain/board";
import type { CommandId, MatchId, PlayId, TurnId, UserId } from "../api/wire-ids";
import type {
  CommandType,
  CommentaryKind,
  CrawfordStatus,
  DecisionKind,
  Difficulty,
  DoubleResponse,
  ErrorCode,
  MatchResult,
  MatchStatus,
  Phase,
  PresenceStatus,
  UserKind,
  WinLevel,
} from "../api/generated/types.gen";

export type {
  CommandType,
  CommentaryKind,
  CrawfordStatus,
  DecisionKind,
  DoubleResponse,
  ErrorCode,
  MatchResult,
  MatchStatus,
  Phase,
  PresenceStatus,
  UserKind,
  WinLevel,
};

/** A user as others see them: a guest, an account or a bot. */
export interface User {
  readonly id: UserId;
  /** 1 to 64 characters, such as `Guest EDD7` or `Random`. */
  readonly displayName: string;
  readonly kind: UserKind;
}

/** Who sits on each side; in hot-seat, one user holds both seats. */
export type Seats = Readonly<Record<Side, User>>;

/** The points each side has won in the match. */
export type Score = Readonly<Record<Side, number>>;

/** Whether each seat's player is connected. */
export type Presence = Readonly<Record<Side, PresenceStatus>>;

/** How a match is played. */
export interface MatchSettings {
  /** The points to win, or `null` for a money session. */
  readonly length: number | null;
  /** Whether the Crawford rule applies (every match to points uses it). */
  readonly crawford: boolean;
  /** Whether gammons count only after a double (money sessions may choose it). */
  readonly jacoby: boolean;
  /** The highest value the cube may reach. */
  readonly maxCube: number;
  /** The variant's name, such as `standard`. */
  readonly variant: string;
}

/** One game in progress, or just ended. */
export interface GameState {
  /** Where every checker is, each side in its own pip numbers. */
  readonly position: BoardPosition;
  /** The side on turn; while an offer is pending, the side that made it. */
  readonly turn: Side;
  /** The doubling cube; its owner is `center` until someone takes a double. */
  readonly cube: CubeState;
  /** The dice to play, as rolled (after the opening roll: White's die, then Black's). */
  readonly dice: readonly [DieValue, DieValue] | null;
  /** GNU Backgammon's Position ID of the board, for export and bug reports. */
  readonly positionId: string;
}

/** The match as the server last described it; the client shows it as it is. */
export interface MatchState {
  readonly settings: MatchSettings;
  readonly phase: Phase;
  readonly score: Score;
  /** The current or last game, from 1; 0 before the first. */
  readonly gameNumber: number;
  readonly crawford: CrawfordStatus;
  /** `null` before the first game and while a new game waits for its opening roll. */
  readonly game: GameState | null;
  /** The level offered while a resignation is pending. */
  readonly resignation: WinLevel | null;
  /** The match's winner, once it is over. */
  readonly winner: Side | null;
}

/** The whole match at a point of its log. */
export interface MatchSnapshot {
  readonly matchId: MatchId;
  /** The last event folded into `state`. */
  readonly seq: number;
  readonly seats: Seats;
  readonly state: MatchState;
}

/** One checker moved by one die, in the mover's own pip numbers (25 the bar, 0 off). */
export interface CheckerMove {
  readonly from: number;
  readonly to: number;
  readonly die: DieValue;
  readonly hit: boolean;
}

/** What happened in the match: one variant per event of the match's log. */
export type MatchEvent =
  | {
      readonly type: "match_created";
      readonly settings: MatchSettings;
      readonly white: UserId;
      readonly black: UserId;
    }
  | {
      readonly type: "game_started";
      readonly number: number;
      /** The score before the game. */
      readonly score: Score;
      readonly crawford: CrawfordStatus;
    }
  | {
      readonly type: "opening_rolled";
      /** White's die, then Black's. */
      readonly dice: readonly [DieValue, DieValue];
      /** The side that starts, or `null` on a tie, which starts nothing. */
      readonly opener: Side | null;
    }
  | {
      readonly type: "dice_rolled";
      readonly side: Side;
      readonly dice: readonly [DieValue, DieValue];
    }
  | {
      readonly type: "play_made";
      readonly side: Side;
      /** The canonical play, up to four moves. */
      readonly moves: readonly CheckerMove[];
    }
  | {
      /**
       * `turn_passed`: the roll allowed no move; `cube_offered`: the side doubled;
       * `cube_taken` and `cube_dropped`: the side answered a double;
       * `resign_accepted` and `resign_rejected`: the side answered a resignation;
       * `match_forfeited`: the side gave the match up.
       */
      readonly type:
        | "turn_passed"
        | "cube_offered"
        | "cube_taken"
        | "cube_dropped"
        | "resign_accepted"
        | "resign_rejected"
        | "match_forfeited";
      readonly side: Side;
    }
  | { readonly type: "resign_offered"; readonly side: Side; readonly level: WinLevel }
  | {
      readonly type: "game_won";
      readonly winner: Side;
      readonly level: WinLevel;
      readonly points: number;
    }
  | { readonly type: "match_won"; readonly winner: Side };

/** One move from a node of the play graph, and the node it leads to. */
export interface GraphEdge {
  readonly from: number;
  readonly to: number;
  readonly die: DieValue;
  readonly hit: boolean;
  /** The id of the node the move leads to. */
  readonly target: number;
}

/** A partial way to play the roll: the dice still to play and the moves on. */
export interface GraphNode {
  readonly id: number;
  /** The dice still to play, the higher first; empty at a leaf. */
  readonly diceLeft: readonly DieValue[];
  /** A leaf's play id; `null` for every other node. */
  readonly playId: PlayId | null;
  readonly edges: readonly GraphEdge[];
}

/** A legal play: the id a `submit_play` sends, and its canonical moves. */
export interface LegalPlay {
  readonly id: PlayId;
  readonly moves: readonly CheckerMove[];
}

/** The legal-move graph of a roll (ADR-003): the client walks it and submits a leaf's id. */
export interface PlayGraph {
  /** Every node, in id order: the root (0) first, the leaves last. */
  readonly nodes: readonly GraphNode[];
  /** The legal plays, in play-id order. */
  readonly plays: readonly LegalPlay[];
}

interface DecisionBase {
  /** The decision's id, which the answering command echoes. */
  readonly turnId: TurnId;
  /** The side that must act; in hot-seat the same user acts for both sides. */
  readonly side: Side;
  /** The command types the side may send now, in the server's order. */
  readonly actions: readonly CommandType[];
  /** When the decision times out (ISO 8601 with an offset), if it does. */
  readonly deadline: string | null;
}

/** What the side owes now; only a play decision carries a graph. */
export type Decision =
  | (DecisionBase & { readonly kind: "play"; readonly graph: PlayGraph })
  | (DecisionBase & {
      readonly kind: Exclude<DecisionKind, "play">;
    });

/**
 * A line a bot said with an event of the match (BG-66, BG-69): Claude's comment on its
 * play, a network bot's analysis of the position its play leaves, or the seat's notice
 * that it fell back to the heuristic bot. The text is untrusted: it is shown as text and
 * never as markup (TZ103).
 */
export interface CommentaryLine {
  /** The event it was said with: the first event its command recorded. */
  readonly seq: number;
  /** The bot that said it; the same bot may hold both seats, so `side` names the seat. */
  readonly author: UserId;
  readonly side: Side;
  readonly kind: CommentaryKind;
  /** 1 to 200 characters of plain text, with no control characters. */
  readonly text: string;
}

/** A message of the match socket, once parsed and mapped. */
export type ServerMessage =
  | {
      readonly type: "snapshot";
      readonly snapshot: MatchSnapshot;
      /** The most recent lines, oldest first, some of which the client may hold. */
      readonly commentary: readonly CommentaryLine[];
    }
  | {
      readonly type: "event";
      readonly seq: number;
      readonly event: MatchEvent;
      /** The match after the event. */
      readonly state: MatchState;
      /** What the bot said with the event: up to three lines, all with its `seq`. */
      readonly commentary: readonly CommentaryLine[];
    }
  | { readonly type: "ack"; readonly cmdId: CommandId; readonly duplicate: boolean }
  | {
      readonly type: "error";
      /** The refused command; `null` when the frame had no readable id. */
      readonly cmdId: CommandId | null;
      readonly code: ErrorCode;
      /** The server's words, for logs and developers. */
      readonly message: string;
    }
  | { readonly type: "presence"; readonly presence: Presence }
  | { readonly type: "decision_required"; readonly decision: Decision };

/**
 * A message of a watcher's socket, once parsed and mapped (BG-67, BG-71): what a watcher
 * is told first (the players, and the side drawn at the bottom), then the match's
 * snapshots, events and presence, and the server's refusals. A watcher is never asked for
 * a decision and its commands are never acknowledged, so those two messages do not exist
 * here.
 */
export type WatcherMessage =
  | {
      readonly type: "welcome";
      readonly seats: Seats;
      /** The side drawn at the bottom of the board: the same for every watcher. */
      readonly perspective: Side;
    }
  | Extract<
      ServerMessage,
      { readonly type: "snapshot" | "event" | "error" | "presence" }
    >;

/** The messages about the match itself, as opposed to the answers to commands. */
export type MatchMessage = Extract<
  ServerMessage,
  { readonly type: "snapshot" | "event" | "presence" | "decision_required" }
>;

/** A game command, before it gets its `cmd_id` and `turn_id`. */
export type GameCommand =
  | { readonly type: "roll" }
  | { readonly type: "submit_play"; readonly playId: PlayId }
  | { readonly type: "offer_double" }
  | { readonly type: "respond_double"; readonly response: DoubleResponse }
  | { readonly type: "offer_resign"; readonly level: WinLevel }
  | { readonly type: "respond_resign"; readonly accept: boolean }
  | { readonly type: "ready" };

/** How a match is scored, as a history line says it: the length, and the Jacoby rule. */
export interface MatchFormat {
  /** The points to win, or `null` for a money session. */
  readonly length: number | null;
  /** Whether the Jacoby rule applies (money sessions only). */
  readonly jacoby: boolean;
}

/** One line of a guest's history (BG-44, BG-45). */
export interface MatchSummary {
  readonly matchId: MatchId;
  readonly seats: Seats;
  /** The user on the other side; `null` in hot-seat, where the guest plays both. */
  readonly opponent: User | null;
  readonly format: MatchFormat;
  /** The points each side has won so far. */
  readonly score: Score;
  readonly status: MatchStatus;
  /** The side that won, once the match is finished. */
  readonly winner: Side | null;
  /** Whether the guest won or lost; `null` in progress and in hot-seat. */
  readonly result: MatchResult | null;
  /** When the match was created (ISO 8601 with an offset). */
  readonly startedAt: string;
  /** When it ended, or `null` while it is played. */
  readonly finishedAt: string | null;
}

/** A page of a guest's history, newest first. */
export interface HistoryPage {
  readonly matches: readonly MatchSummary[];
  /** What to ask for the next, older page; `null` on the last. */
  readonly nextCursor: string | null;
}

/** One side's chances in a position, cubeless and for a single game (BG-64). */
export interface SideChances {
  /** The chance of a win, from 0 to 1. */
  readonly win: number;
  /** The chance of a gammon or better, from 0 to 1. */
  readonly gammon: number;
  /** The chance of a backgammon, from 0 to 1. */
  readonly backgammon: number;
  /** The cubeless equity, from -3 to 3. */
  readonly equity: number;
}

/**
 * The TD network's chances for both sides in the position of a frame (BG-64): an
 * estimate, not a solved position and not an equity with the cube.
 */
export type PositionAnalysis = Readonly<Record<Side, SideChances>>;

/** One step of a replay: an event of the match's log, and the match after it. */
export interface ReplayFrame {
  /** The event's position in the log, from 1 and without gaps. */
  readonly seq: number;
  readonly event: MatchEvent;
  /** The match after the event, to be shown as it is (ADR-003). */
  readonly state: MatchState;
  /** The network's chances in the position shown, or `null` when it has none (BG-64). */
  readonly analysis: PositionAnalysis | null;
  /** What a bot said with the event (BG-66): up to three lines, all with this `seq`. */
  readonly commentary: readonly CommentaryLine[];
}

/** A match's replay: who played, how, and every frame of its log. */
export interface Replay {
  readonly matchId: MatchId;
  readonly seats: Seats;
  readonly settings: MatchSettings;
  readonly status: MatchStatus;
  /** The `seq` of the match's last event: the number of frames. */
  readonly version: number;
  /** Every frame, in `seq` order: `frames[i].seq` is `i + 1`. */
  readonly frames: readonly ReplayFrame[];
}

/** One page of a replay, as the API serves it. */
export interface ReplayPage extends Replay {
  /** What to ask as `after` for the next page; `null` on the last. */
  readonly nextAfter: number | null;
}

/**
 * One exhibition of the arena (BG-67, BG-71): a match between two bots of the catalogue,
 * as the list says it. Both seats are bots, so the names are the catalogue's.
 */
export interface Exhibition {
  readonly matchId: MatchId;
  readonly seats: Seats;
  /** The level each seat plays at; `null` for the bot's default or a bot without levels. */
  readonly difficulties: Readonly<Record<Side, Difficulty | null>>;
  readonly format: MatchFormat;
  /** The points each side has won so far. */
  readonly score: Score;
  readonly status: MatchStatus;
  /** The side that won, once the exhibition is finished. */
  readonly winner: Side | null;
  /** Whether a paid model plays: the shared money cap and kill switch apply. */
  readonly paid: boolean;
  /** When it started (ISO 8601 with an offset). */
  readonly startedAt: string;
  /** When it ended, or `null` while it is played. */
  readonly finishedAt: string | null;
}
