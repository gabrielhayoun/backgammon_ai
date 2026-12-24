import type { Side } from "./side";

declare const checkerIdBrand: unique symbol;

/**
 * The id of a checker of a position: its side, its pip number in that side's own
 * numbering (0 = borne off, 1 to 24 = a point, 25 = the bar) and its rank from the base
 * of its stack, joined by dashes, such as `white-6-0` or `black-25-1`.
 *
 * The same position always gives the same ids, whatever the orientation or the size of
 * the board. A stack gains and loses checkers at its top, so a checker keeps its id while
 * it stays on its place, whatever other checkers do. Following a checker that moves needs
 * the move itself, which the event stream has (BG-28).
 */
export type CheckerId = string & { readonly [checkerIdBrand]: true };

const CHECKER_ID_PATTERN =
  /^(?:white|black)-(?:[0-9]|1[0-9]|2[0-5])-(?:0|[1-9][0-9]*)$/;

function isCheckerId(value: string): value is CheckerId {
  return CHECKER_ID_PATTERN.test(value);
}

/**
 * Builds the id of a checker.
 *
 * @param side - Whose checker it is.
 * @param pipNumber - Where it is, in its side's numbering: 0 (off) to 25 (bar).
 * @param stackIndex - Its rank in its stack; 0 is the checker at the base.
 * @returns The id, such as `white-6-0`.
 * @throws RangeError when the pip number is not a whole number from 0 to 25, or the rank
 *   not a whole number from 0 upwards.
 */
export function checkerIdOf(
  side: Side,
  pipNumber: number,
  stackIndex: number,
): CheckerId {
  const id = `${side}-${String(pipNumber)}-${String(stackIndex)}`;
  if (!isCheckerId(id)) {
    throw new RangeError(
      `A checker id needs a pip number from 0 to 25 and a rank from 0 upwards, both whole numbers, got pip ${String(pipNumber)} and rank ${String(stackIndex)}.`,
    );
  }
  return id;
}
