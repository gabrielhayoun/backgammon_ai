import type { CheckerMove } from "./match-types";

const BAR = 25;
const OFF = 0;

function place(pipNumber: number): string {
  if (pipNumber === BAR) {
    return "bar";
  }
  return pipNumber === OFF ? "off" : String(pipNumber);
}

/**
 * Writes one checker move in backgammon notation, in the mover's pip numbers: `13/7`,
 * `bar/22`, `6/off`, with `*` after a hit. Display only: the moves come from the
 * server, and nothing here decides what is legal (ADR-003).
 *
 * @param move - The move.
 * @returns Its notation.
 */
export function formatMove(move: CheckerMove): string {
  return `${place(move.from)}/${place(move.to)}${move.hit ? "*" : ""}`;
}

/**
 * Writes a play's moves in order, separated by spaces, such as `13/7 8/7`.
 *
 * @param moves - The play's moves.
 * @returns Their notation, or `no move` for an empty play.
 */
export function formatMoves(moves: readonly CheckerMove[]): string {
  return moves.length === 0 ? "no move" : moves.map(formatMove).join(" ");
}
