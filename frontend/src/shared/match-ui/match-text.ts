/**
 * The words of a match (BG-26, shared since BG-45): titles, the score, the Crawford badge,
 * the event lines and the match's outcome, as pure functions of the match's state. The
 * game room, the history and the replay say the same things in the same words. They
 * describe what the server sent; none of them decides what is legal (ADR-003).
 *
 * @packageDocumentation
 */

import type { Side } from "../../domain/board";
import {
  formatMoves,
  type MatchEvent,
  type MatchFormat,
  type MatchState,
  type Seats,
  type WinLevel,
} from "../match";

/** The sides' names in sentences. */
export const SIDE_NAMES: Readonly<Record<Side, string>> = Object.freeze({
  white: "White",
  black: "Black",
});

/**
 * The other side.
 *
 * @param side - A side.
 * @returns Its opponent.
 */
export function opponentOf(side: Side): Side {
  return side === "white" ? "black" : "white";
}

/** What a resignation is of, after "offers to resign". */
export const RESIGNATIONS: Readonly<Record<WinLevel, string>> = Object.freeze({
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
 * How a match is scored, in a few words.
 *
 * @param format - The match's length and Jacoby rule (a `MatchSettings` has both).
 * @returns Such as `5-point match`, `Money game` or `Money game with the Jacoby rule`.
 */
export function formatName(format: MatchFormat): string {
  if (format.length !== null) {
    return `${String(format.length)}-point match`;
  }
  return format.jacoby ? "Money game with the Jacoby rule" : "Money game";
}

/**
 * The room's title: the format, and who plays.
 *
 * @param settings - The match's settings.
 * @param seats - Who sits on each side.
 * @returns Such as `5-point match: Alice (White) against Random (Black)`.
 */
export function matchTitle(settings: MatchFormat, seats: Seats): string {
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

function points(count: number): string {
  return count === 1 ? "1 point" : `${String(count)} points`;
}

/**
 * Says what an event did, for the line under the board and the list of moves.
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
