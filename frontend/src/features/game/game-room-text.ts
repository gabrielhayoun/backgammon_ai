/**
 * The words of the game room (BG-26): titles, prompts, event lines and connection
 * statuses, as pure functions of the session's state (TY703, TY713). They describe what
 * the server sent; none of them decides what is legal (ADR-003).
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import {
  type CommandType,
  type Decision,
  formatMoves,
  type GameCommand,
  type MatchEvent,
  type MatchSettings,
  type MatchState,
  type Seats,
  type WinLevel,
} from "../../shared/match";
import type { ConnectionStatus } from "../../shared/ws";

/** The sides' names in the room's sentences. */
export const SIDE_NAMES: Readonly<Record<Side, string>> = Object.freeze({
  white: "White",
  black: "Black",
});

function opponentOf(side: Side): Side {
  return side === "white" ? "black" : "white";
}

function formatName(settings: MatchSettings): string {
  if (settings.length !== null) {
    return `${String(settings.length)}-point match`;
  }
  return settings.jacoby ? "Money game with the Jacoby rule" : "Money game";
}

/**
 * The room's title: the format, and who plays.
 *
 * @param settings - The match's settings.
 * @param seats - Who sits on each side.
 * @returns Such as `5-point match: Alice (White) against Random (Black)`.
 */
export function matchTitle(settings: MatchSettings, seats: Seats): string {
  if (seats.white.id === seats.black.id) {
    return `${formatName(settings)}, in hot-seat`;
  }
  return `${formatName(settings)}: ${seats.white.displayName} (White) against ${seats.black.displayName} (Black)`;
}

/**
 * The score, with the match's length.
 *
 * @param match - The match's state.
 * @returns Such as `Score: White 1, Black 3, playing to 5`.
 */
export function scoreText(match: MatchState): string {
  const { score, settings } = match;
  const base = `Score: White ${String(score.white)}, Black ${String(score.black)}`;
  const length =
    settings.length === null ? "" : `, playing to ${String(settings.length)}`;
  return `${base}${length}`;
}

/**
 * The Crawford badge's words, during the Crawford game only.
 *
 * @param match - The match's state.
 * @returns `Crawford game: no doubling`, or `null` in any other game.
 */
export function crawfordText(match: MatchState): string | null {
  return match.crawford === "crawford" ? "Crawford game: no doubling" : null;
}

const RESIGNATIONS: Readonly<Record<WinLevel, string>> = Object.freeze({
  single: "a single game",
  gammon: "a gammon",
  backgammon: "a backgammon",
});

const WINS: Readonly<Record<WinLevel, string>> = Object.freeze({
  single: "the game",
  gammon: "a gammon",
  backgammon: "a backgammon",
});

/**
 * What the pending decision asks, of the side that owes it.
 *
 * @param decision - The pending decision.
 * @param match - The match's state, for the level of a resignation.
 * @returns One or two sentences.
 */
export function decisionPrompt(decision: Decision, match: MatchState | null): string {
  const side = SIDE_NAMES[decision.side];
  const opponent = SIDE_NAMES[opponentOf(decision.side)];
  switch (decision.kind) {
    case "turn":
      return decision.actions.includes("offer_double")
        ? `${side} to play: roll the dice, or double first.`
        : `${side} to play: roll the dice.`;
    case "play":
      return `${side} to play: move the checkers, then confirm the play.`;
    case "double":
      return `${side}: ${opponent} doubles. Take or drop?`;
    case "resignation": {
      const level = match?.resignation;
      const offer =
        level === null || level === undefined ? "" : ` ${RESIGNATIONS[level]}`;
      return `${side}: ${opponent} offers to resign${offer}. Accept or reject?`;
    }
    case "next_game":
      return `${side}: ready for the next game?`;
  }
}

/** A button of the decision panel: its name and the command it sends. */
export interface ActionButton {
  readonly label: string;
  readonly command: GameCommand;
}

function buttonsOf(action: CommandType): readonly ActionButton[] {
  switch (action) {
    case "roll":
      return [{ label: "Roll the dice", command: { type: "roll" } }];
    case "submit_play":
      // A play is chosen in the graph, not with a button of its own.
      return [];
    case "offer_double":
      return [{ label: "Double", command: { type: "offer_double" } }];
    case "respond_double":
      return [
        { label: "Take the double", command: { type: action, response: "take" } },
        { label: "Drop the double", command: { type: action, response: "drop" } },
      ];
    case "offer_resign":
      return (["single", "gammon", "backgammon"] as const).map((level) => ({
        label: `Resign ${RESIGNATIONS[level]}`,
        command: { type: action, level },
      }));
    case "respond_resign":
      return [
        { label: "Accept the resignation", command: { type: action, accept: true } },
        { label: "Reject the resignation", command: { type: action, accept: false } },
      ];
    case "ready":
      return [{ label: "Start the next game", command: { type: "ready" } }];
  }
}

/**
 * The buttons for the actions a decision lists, in its order, without the play.
 *
 * @param actions - The decision's `actions`.
 * @returns One button per command, two or three for the answers and the levels.
 */
export function actionsOf(actions: readonly CommandType[]): readonly ActionButton[] {
  return actions.flatMap(buttonsOf);
}

function points(count: number): string {
  return count === 1 ? "1 point" : `${String(count)} points`;
}

/**
 * Says what an event did, for the line under the board.
 *
 * @param event - An applied event.
 * @returns One or two sentences.
 */
export function describeEvent(event: MatchEvent): string {
  switch (event.type) {
    case "match_created":
      return "The match was created.";
    case "game_started":
      return event.crawford === "crawford"
        ? `Game ${String(event.number)} started: the Crawford game.`
        : `Game ${String(event.number)} started.`;
    case "opening_rolled": {
      const [white, black] = event.dice;
      return event.opener === null
        ? `Opening roll: ${String(white)} and ${String(black)}, a tie. Rolling again.`
        : `Opening roll: White ${String(white)}, Black ${String(black)}. ${SIDE_NAMES[event.opener]} moves first.`;
    }
    case "dice_rolled":
      return `${SIDE_NAMES[event.side]} rolled ${String(event.dice[0])} and ${String(event.dice[1])}.`;
    case "play_made":
      return `${SIDE_NAMES[event.side]} played ${formatMoves(event.moves)}.`;
    case "turn_passed":
      return `${SIDE_NAMES[event.side]} cannot move.`;
    case "cube_offered":
      return `${SIDE_NAMES[event.side]} doubles.`;
    case "cube_taken":
      return `${SIDE_NAMES[event.side]} takes the double.`;
    case "cube_dropped":
      return `${SIDE_NAMES[event.side]} drops the double.`;
    case "resign_offered":
      return `${SIDE_NAMES[event.side]} offers to resign ${RESIGNATIONS[event.level]}.`;
    case "resign_accepted":
      return `${SIDE_NAMES[event.side]} accepts the resignation.`;
    case "resign_rejected":
      return `${SIDE_NAMES[event.side]} rejects the resignation.`;
    case "game_won":
      return `${SIDE_NAMES[event.winner]} wins ${WINS[event.level]}: ${points(event.points)}.`;
    case "match_won":
      return `${SIDE_NAMES[event.winner]} wins the match.`;
    case "match_forfeited":
      return `${SIDE_NAMES[event.side]} forfeits the match.`;
  }
}

/**
 * Says where the connection stands.
 *
 * @param status - The connection's status.
 * @returns One or two sentences.
 */
export function connectionText(status: ConnectionStatus): string {
  switch (status.kind) {
    case "idle":
      return "Not connected.";
    case "connecting":
      return status.attempt === 0 ? "Connecting to the match…" : "Reconnecting…";
    case "open":
      return "Connected.";
    case "waiting":
      return `Connection lost. Reconnecting (attempt ${String(status.attempt)})…`;
    case "renewing-session":
      return "Your session expired. Signing you in again…";
    case "closed":
      return "Disconnected.";
    case "refused":
      switch (status.reason) {
        case "forbidden":
          return "You are not playing in this match.";
        case "not-found":
          return "This match does not exist any more: the server may have restarted.";
        case "outdated":
          return "This page is out of date. Reload it to keep playing.";
        case "frame-too-large":
          return "The connection failed because of an error in this page. Reload it to keep playing.";
      }
  }
}

/**
 * Says who won the match, once it is over.
 *
 * @param match - The match's state.
 * @returns Such as `Black won the match, 5 to 2.`, or `null` while it goes on.
 */
export function outcomeText(match: MatchState): string | null {
  if (match.phase !== "match_over" || match.winner === null) {
    return null;
  }
  const winner = match.winner;
  const loser = opponentOf(winner);
  return `${SIDE_NAMES[winner]} won the match, ${String(match.score[winner])} to ${String(match.score[loser])}.`;
}
