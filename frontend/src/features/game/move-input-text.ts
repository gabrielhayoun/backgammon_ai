/**
 * The words of the move input (BG-27): what each action did, for the live region, and
 * the dice left. Pure functions of the input's state (TY703); points are named in the
 * mover's numbering, which is the board's (the board turns to the side that moves).
 *
 * @packageDocumentation
 */

import type { DieValue } from "../../domain/board";
import {
  formatMoves,
  formatRoute,
  type InputOutcome,
  type MoveInputState,
  type NotationError,
  type Route,
} from "../../domain/move";

const BAR = 25;
const OFF = 0;

/**
 * Names a place for people, in the mover's numbering.
 *
 * @param pip - 0 (off), 1 to 24 or 25 (bar).
 * @returns Such as `point 13`, `the bar` or `off the board`.
 */
export function placeName(pip: number): string {
  if (pip === BAR) {
    return "the bar";
  }
  return pip === OFF ? "off the board" : `point ${String(pip)}`;
}

function destinationWords(pip: number): string {
  return pip === OFF ? "off the board" : `to ${placeName(pip)}`;
}

function capitalised(text: string): string {
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
}

/**
 * Lists words as people do: `a`, `a or b`, `a, b or c`.
 *
 * @param words - The items.
 * @param last - The word before the last item.
 * @returns The list.
 */
function listed(words: readonly string[], last: string): string {
  if (words.length <= 1) {
    return words.join("");
  }
  return `${words.slice(0, -1).join(", ")} ${last} ${words.at(-1) ?? ""}`;
}

/**
 * Says which dice are still to play, or that the play is complete.
 *
 * @param dice - The dice left at the walk's node, highest first.
 * @returns Such as `To play: 6 and 1.`
 */
export function diceLeftText(dice: readonly DieValue[]): string {
  if (dice.length === 0) {
    return "The play is complete: confirm it, or undo.";
  }
  return `To play: ${listed(dice.map(String), "and")}.`;
}

function selectedText(source: number, destinations: readonly number[]): string {
  const points = destinations.filter((pip) => pip !== OFF).map(placeName);
  const off = destinations.includes(OFF) ? ["off the board"] : [];
  const where =
    points.length === 0
      ? "go off the board"
      : `go to ${listed([...points, ...off], "or")}`;
  return `${capitalised(placeName(source))} picked up: it can ${where}.`;
}

function outcomeText(outcome: InputOutcome): string {
  switch (outcome.kind) {
    case "forced":
      return `Forced: ${formatMoves(outcome.moves)}.`;
    case "selected":
      return selectedText(outcome.source, outcome.destinations);
    case "deselected":
      return "Checker put back.";
    case "moved": {
      const forced =
        outcome.forced.length === 0 ? "" : ` Forced: ${formatMoves(outcome.forced)}.`;
      return `Moved ${formatMoves(outcome.moves)}.${forced}`;
    }
    case "choose":
      return `${capitalised(placeName(outcome.source))} to ${placeName(outcome.to)} can be played more than one way: choose one.`;
    case "undone":
      return `Undone: ${formatMoves(outcome.moves)}.`;
    case "not-movable":
      return outcome.pip === null
        ? "No checker can move from there."
        : `No checker can move from ${placeName(outcome.pip)}.`;
    case "not-a-destination":
      return outcome.pip === null
        ? "That checker cannot go there: it was put back."
        : `That checker cannot go ${destinationWords(outcome.pip)}: it was put back.`;
  }
}

function changesTheWalk(outcome: InputOutcome): boolean {
  return (
    outcome.kind === "forced" || outcome.kind === "moved" || outcome.kind === "undone"
  );
}

/**
 * Names a route of the move choice: its path and the dice it uses.
 *
 * @param route - A route of a destination.
 * @returns Such as `13/9*\/7, using 4 and 2` or `3/off, using 6`.
 */
export function routeText(route: Route): string {
  const dice = route.edges.map((edge) => String(edge.die));
  return `${formatRoute(route.edges)}, using ${listed(dice, "and")}`;
}

/**
 * Says why typed notation was refused, and how to write it.
 *
 * @param error - The refusal of `resolveNotation`.
 * @returns One sentence.
 */
export function notationErrorText(error: NotationError): string {
  switch (error.kind) {
    case "syntax":
      return error.text === ""
        ? "Type a move first, such as 13/7 8/7."
        : `${error.text} is not a move: write moves such as 13/7 8/7.`;
    case "illegal":
      return `${error.text} cannot be played now.`;
    case "ambiguous": {
      const [route] = error.routes;
      const example =
        route === undefined ? "" : `, such as ${formatRoute(route.edges)}`;
      return `${error.text} can be played more than one way: write the points on the way${example}.`;
    }
  }
}

/**
 * Says what the last action of the move input did, and, when it changed the walk,
 * what is left to play.
 *
 * @param state - The move input.
 * @returns One or two sentences; empty before any action.
 */
export function describeInput<P>(state: MoveInputState<P>): string {
  const { outcome } = state;
  if (outcome === null) {
    return "";
  }
  const text = outcomeText(outcome);
  return changesTheWalk(outcome)
    ? `${text} ${diceLeftText(state.walk.node.diceLeft)}`
    : text;
}
