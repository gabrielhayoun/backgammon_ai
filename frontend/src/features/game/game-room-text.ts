/**
 * The words of the game room (BG-26): prompts, buttons and connection statuses, as pure
 * functions of the session's state (TY703, TY713). The words of the match itself
 * (titles, score, event lines) are shared with the history and the replay, in
 * `shared/match-ui`. They describe what the server sent; none of them decides what is
 * legal (ADR-003).
 *
 * @packageDocumentation
 */

import {
  type CommandType,
  type Decision,
  type GameCommand,
  type MatchState,
} from "../../shared/match";
import { opponentOf, RESIGNATIONS, SIDE_NAMES } from "../../shared/match-ui";
import type { ConnectionStatus } from "../../shared/ws";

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
        case "limit-reached":
          return "The server has too many connections for now. Try again in a minute.";
        case "outdated":
          return "This page is out of date. Reload it to keep playing.";
        case "frame-too-large":
          return "The connection failed because of an error in this page. Reload it to keep playing.";
      }
  }
}
