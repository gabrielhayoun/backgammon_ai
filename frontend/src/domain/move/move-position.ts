import { BAR_PIP, type BoardPosition, createBoardPosition, type Side } from "../board";
import type { NotatedMove } from "./move-notation";

const OTHER: Readonly<Record<Side, Side>> = Object.freeze({
  white: "black",
  black: "white",
});

function take(counts: number[], pipNumber: number, what: string): void {
  const count = counts[pipNumber] ?? 0;
  if (count === 0) {
    throw new RangeError(`No checker to move: ${what}.`);
  }
  counts[pipNumber] = count - 1;
}

function put(counts: number[], pipNumber: number): void {
  counts[pipNumber] = (counts[pipNumber] ?? 0) + 1;
}

/**
 * Draws moves on a position, as the protocol describes them (ADR-003): each move takes
 * one of the mover's checkers from `from` to `to`, and a hit sends the opposing checker
 * on that point to its bar. It decides nothing: the moves come from the server's graph or
 * events, and a move that finds no checker is refused.
 *
 * @param position - The position before the moves.
 * @param side - The mover, whose numbering the moves use.
 * @param moves - The moves, in order.
 * @returns The position after them.
 * @throws RangeError when a move or a hit finds no checker to move.
 */
export function positionAfter(
  position: BoardPosition,
  side: Side,
  moves: readonly NotatedMove[],
): BoardPosition {
  const opponent = OTHER[side];
  const mine = [...position[side]];
  const theirs = [...position[opponent]];
  for (const move of moves) {
    take(mine, move.from, `${side} from ${String(move.from)}`);
    put(mine, move.to);
    if (move.hit) {
      // The mover's point `to` is the opponent's point `25 - to`.
      take(theirs, BAR_PIP - move.to, `${opponent} hit on ${String(move.to)}`);
      put(theirs, BAR_PIP);
    }
  }
  return createBoardPosition(
    side === "white" ? { white: mine, black: theirs } : { white: theirs, black: mine },
  );
}
