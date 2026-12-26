/**
 * Mappers from the wire's parsed values to the match's domain types (ADR-006, TY107):
 * camel-case names, branded ids, and the board's own values for positions and the cube.
 * They take values the generated Zod schemas have already parsed, and check what the
 * schemas cannot express: a decision carries a graph exactly when it is a play decision,
 * a graph can be walked to a leaf (BG-27), a board has no point held by both sides, and a
 * cube shows a power of two. A failure
 * is a {@link WireMappingError} naming the faulty field, never a value cast into shape.
 *
 * @packageDocumentation
 */

import {
  type BoardView,
  createBoardPosition,
  type CubeState,
  NO_DICE,
  type Side,
  toCubeValue,
} from "../../domain/board";
import { checkMoveGraph } from "../../domain/move";
import {
  toCommandId,
  toMatchId,
  toPlayId,
  toTurnId,
  toUserId,
  type UserId,
} from "../api/wire-ids";
import type {
  CheckerMoveView,
  CommentaryView,
  CubeView,
  DecisionRequiredMessage,
  GameView,
  MatchEvent as WireMatchEvent,
  MatchSnapshot as WireMatchSnapshot,
  MatchView,
  PlayGraphView,
  ServerMessage as WireServerMessage,
  SettingsView,
  UserView,
  WatcherMessage as WireWatcherMessage,
} from "../api/generated/types.gen";
import type {
  CheckerMove,
  CommentaryLine,
  Decision,
  GameState,
  MatchEvent,
  MatchSettings,
  MatchSnapshot,
  MatchState,
  PlayGraph,
  Seats,
  ServerMessage,
  User,
  WatcherMessage,
} from "./match-types";

/** A parsed wire value that does not make a domain value: the field, and why. */
export class WireMappingError extends RangeError {
  /** The faulty field, written as `parseWire` writes paths: `state.game.board`. */
  readonly path: string;
  /** What was wrong with it. */
  readonly detail: string;

  constructor(path: string, detail: string) {
    super(`${path}: ${detail}`);
    this.name = "WireMappingError";
    this.path = path;
    this.detail = detail;
  }
}

function joinPath(key: string, path: string): string {
  return path.startsWith("[") ? `${key}${path}` : `${key}.${path}`;
}

/**
 * Runs a mapping of the field `key`, so that a failure inside it names its full path; a
 * `RangeError` from the domain (a position, a cube value, an id) fails at `key`.
 */
export function within<T>(key: string, map: () => T): T {
  try {
    return map();
  } catch (error) {
    if (error instanceof WireMappingError) {
      throw new WireMappingError(joinPath(key, error.path), error.detail);
    }
    if (error instanceof RangeError) {
      throw new WireMappingError(key, error.message);
    }
    throw error;
  }
}

/**
 * Maps a user.
 *
 * @param user - A `UserView` from the wire.
 * @returns The user, with a branded id.
 */
export function toUser(user: UserView): User {
  return { id: toUserId(user.id), displayName: user.display_name, kind: user.kind };
}

export function toSettings(settings: SettingsView): MatchSettings {
  return {
    length: settings.length,
    crawford: settings.crawford,
    jacoby: settings.jacoby,
    maxCube: settings.max_cube,
    variant: settings.variant,
  };
}

function toCube(cube: CubeView): CubeState {
  return {
    value: within("value", () => toCubeValue(cube.value)),
    owner: cube.owner ?? "center",
  };
}

function toGameState(game: GameView): GameState {
  return {
    position: within("board", () =>
      createBoardPosition({ white: game.board.white, black: game.board.black }),
    ),
    turn: game.turn,
    cube: within("cube", () => toCube(game.cube)),
    dice: game.dice,
    positionId: game.position_id,
  };
}

/**
 * Maps a match view.
 *
 * @param state - A `MatchView` from the wire.
 * @returns The match's state.
 * @throws WireMappingError when its game's board or cube is not a valid value.
 */
export function toMatchState(state: MatchView): MatchState {
  const { game } = state;
  return {
    settings: toSettings(state.settings),
    phase: state.phase,
    score: { white: state.score.white, black: state.score.black },
    gameNumber: state.game_number,
    crawford: state.crawford,
    game: game === null ? null : within("game", () => toGameState(game)),
    resignation: state.resignation,
    winner: state.winner,
  };
}

/**
 * Maps a match snapshot, as REST and the `snapshot` message carry it.
 *
 * @param snapshot - A `MatchSnapshot` from the wire.
 * @returns The snapshot, with branded ids.
 * @throws WireMappingError when its state is not a valid value.
 */
export function toMatchSnapshot(snapshot: WireMatchSnapshot): MatchSnapshot {
  const seats: Seats = {
    white: toUser(snapshot.seats.white),
    black: toUser(snapshot.seats.black),
  };
  return {
    matchId: toMatchId(snapshot.match_id),
    seq: snapshot.seq,
    seats,
    state: within("state", () => toMatchState(snapshot.state)),
  };
}

function toMove(move: CheckerMoveView): CheckerMove {
  return { from: move.from, to: move.to, die: move.die, hit: move.hit };
}

/**
 * Maps a match event.
 *
 * @param event - A `MatchEvent` from the wire.
 * @returns The event, with camel-case fields and branded ids.
 */
export function toMatchEvent(event: WireMatchEvent): MatchEvent {
  switch (event.type) {
    case "match_created":
      return {
        type: event.type,
        settings: toSettings(event.settings),
        white: toUserId(event.white),
        black: toUserId(event.black),
      };
    case "game_started":
      return {
        type: event.type,
        number: event.number,
        score: { white: event.score.white, black: event.score.black },
        crawford: event.crawford,
      };
    case "opening_rolled":
      return { type: event.type, dice: event.dice, opener: event.opener };
    case "dice_rolled":
      return { type: event.type, side: event.side, dice: event.dice };
    case "play_made":
      return { type: event.type, side: event.side, moves: event.moves.map(toMove) };
    case "turn_passed":
    case "cube_offered":
    case "cube_taken":
    case "cube_dropped":
    case "resign_accepted":
    case "resign_rejected":
    case "match_forfeited":
      return { type: event.type, side: event.side };
    case "resign_offered":
      return { type: event.type, side: event.side, level: event.level };
    case "game_won":
      return {
        type: event.type,
        winner: event.winner,
        level: event.level,
        points: event.points,
      };
    case "match_won":
      return { type: event.type, winner: event.winner };
  }
}

/**
 * Maps a legal-move graph, and checks that it can be walked (`checkMoveGraph`): nodes in
 * id order, edges to later nodes, leaves exactly at the nodes without edges.
 *
 * @param graph - A `PlayGraphView` from the wire.
 * @returns The graph, with branded play ids.
 * @throws RangeError naming the faulty node.
 */
export function toPlayGraph(graph: PlayGraphView): PlayGraph {
  const mapped: PlayGraph = {
    nodes: graph.nodes.map((node) => ({
      id: node.id,
      diceLeft: node.dice_left,
      playId: node.play_id === null ? null : toPlayId(node.play_id),
      edges: node.edges.map((edge) => ({
        from: edge.from,
        to: edge.to,
        die: edge.die,
        hit: edge.hit,
        target: edge.target,
      })),
    })),
    plays: graph.plays.map((play) => ({
      id: toPlayId(play.id),
      moves: play.moves.map(toMove),
    })),
  };
  checkMoveGraph(mapped);
  return mapped;
}

/**
 * Maps a decision, and checks that a graph comes exactly with a play decision.
 *
 * @param message - A `decision_required` message from the wire.
 * @returns The decision.
 * @throws WireMappingError at `graph` when the graph does not match the kind.
 */
export function toDecision(message: DecisionRequiredMessage): Decision {
  const base = {
    turnId: toTurnId(message.turn_id),
    side: message.side,
    actions: message.actions,
    deadline: message.deadline,
  };
  const { graph } = message;
  if (message.kind === "play") {
    if (graph === null) {
      throw new WireMappingError(
        "graph",
        "a play decision carries the graph of its roll",
      );
    }
    return { ...base, kind: "play", graph: within("graph", () => toPlayGraph(graph)) };
  }
  if (graph !== null) {
    throw new WireMappingError("graph", `a ${message.kind} decision carries no graph`);
  }
  return { ...base, kind: message.kind };
}

function toCommentaryLine(line: CommentaryView): CommentaryLine {
  return {
    seq: line.seq,
    author: toUserId(line.author),
    side: line.side,
    kind: line.kind,
    text: line.text,
  };
}

/**
 * Maps the lines a bot said with one event (an `event` message's, a replay frame's): each
 * is said with the event's own `seq`, which the schema cannot say.
 *
 * @param lines - The wire's `CommentaryView` values.
 * @param seq - The event's `seq`.
 * @returns The lines, in the server's order.
 * @throws WireMappingError at `commentary[i].seq` for a line of another event, or at
 *   `commentary[i].author` for an id that is not one.
 */
export function toEventCommentary(
  lines: readonly CommentaryView[],
  seq: number,
): readonly CommentaryLine[] {
  return lines.map((line, index) =>
    within(`commentary[${String(index)}]`, () => {
      if (line.seq !== seq) {
        throw new WireMappingError(
          "seq",
          `a line is said with its event, ${String(seq)}, not ${String(line.seq)}`,
        );
      }
      return toCommentaryLine(line);
    }),
  );
}

/**
 * Maps the recent lines a `snapshot` message carries: each was said with an event the
 * snapshot already holds.
 *
 * @param lines - The wire's `CommentaryView` values, oldest first.
 * @param seq - The snapshot's `seq`.
 * @returns The lines, in the server's order.
 * @throws WireMappingError at `commentary[i].seq` for a line of a later event.
 */
export function toSnapshotCommentary(
  lines: readonly CommentaryView[],
  seq: number,
): readonly CommentaryLine[] {
  return lines.map((line, index) =>
    within(`commentary[${String(index)}]`, () => {
      if (line.seq > seq) {
        throw new WireMappingError(
          "seq",
          `a line of event ${String(line.seq)} is later than the snapshot's ${String(seq)}`,
        );
      }
      return toCommentaryLine(line);
    }),
  );
}

/** The messages that both kinds of socket carry: the match's stream and the refusals. */
type StreamType = "snapshot" | "event" | "error" | "presence";

function toStreamMessage(
  message: Extract<WireServerMessage, { readonly type: StreamType }>,
): Extract<ServerMessage, { readonly type: StreamType }> {
  switch (message.type) {
    case "snapshot":
      return {
        type: message.type,
        snapshot: within("snapshot", () => toMatchSnapshot(message.snapshot)),
        commentary: toSnapshotCommentary(message.commentary, message.snapshot.seq),
      };
    case "event":
      return {
        type: message.type,
        seq: message.seq,
        event: within("event", () => toMatchEvent(message.event)),
        state: within("state", () => toMatchState(message.state)),
        commentary: toEventCommentary(message.commentary, message.seq),
      };
    case "error":
      return {
        type: message.type,
        cmdId: message.cmd_id === null ? null : toCommandId(message.cmd_id),
        code: message.code,
        message: message.message,
      };
    case "presence":
      return {
        type: message.type,
        presence: { white: message.white, black: message.black },
      };
  }
}

/**
 * Maps a server message.
 *
 * @param message - A message `zServerMessage` has parsed.
 * @returns The domain message.
 * @throws WireMappingError naming the faulty field.
 */
export function toServerMessage(message: WireServerMessage): ServerMessage {
  switch (message.type) {
    case "ack":
      return {
        type: message.type,
        cmdId: toCommandId(message.cmd_id),
        duplicate: message.duplicate,
      };
    case "decision_required":
      return { type: message.type, decision: toDecision(message) };
    case "snapshot":
    case "event":
    case "error":
    case "presence":
      return toStreamMessage(message);
  }
}

/**
 * Maps a message of a watcher's socket (BG-71): the welcome, which names the players
 * and the side drawn at the bottom, and the messages a player's socket also carries.
 *
 * @param message - A `WatcherMessage` from the wire.
 * @returns The domain message.
 * @throws WireMappingError naming the faulty field.
 */
export function toWatcherMessage(message: WireWatcherMessage): WatcherMessage {
  if (message.type === "welcome") {
    return {
      type: message.type,
      seats: { white: toUser(message.white), black: toUser(message.black) },
      perspective: message.perspective,
    };
  }
  return toStreamMessage(message);
}

/**
 * What the board shows of a game: its position, its dice (drawn on the half of the side
 * on turn, which rolled them) and its cube.
 *
 * @param game - A game of the match.
 * @returns The board's view.
 */
export function boardViewOf(game: GameState): BoardView {
  return {
    position: game.position,
    dice:
      game.dice === null
        ? NO_DICE
        : { kind: "rolled", roller: game.turn, values: game.dice },
    cube: game.cube,
  };
}

/**
 * The side drawn at the bottom of the board for a user: the seat they hold; White when
 * they hold both (hot-seat, until BG-27 decides its orientation) or neither.
 *
 * @param seats - The match's seats.
 * @param userId - The viewer's user id.
 * @returns The viewer's side.
 */
export function viewerOf(seats: Seats, userId: UserId): Side {
  return seats.black.id === userId && seats.white.id !== userId ? "black" : "white";
}
