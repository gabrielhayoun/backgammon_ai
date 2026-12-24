import { describeValue } from "./describe-value";
import { type Side, SIDES } from "./side";

declare const pointNumberBrand: unique symbol;

/**
 * A point of the board, numbered 1 to 24. A position counts each side's checkers in that
 * side's own numbering; `BoardGeometry` numbers points from the viewer's side.
 */
export type PointNumber = number & { readonly [pointNumberBrand]: true };

const FIRST_POINT = 1;
const LAST_POINT = 24;

/** Pip number of a side's borne-off checkers. */
export const OFF_PIP = 0;

/** Pip number of a side's checkers on the bar: they are 25 pips from home. */
export const BAR_PIP = 25;

/** Counts per side: one for each pip number from {@link OFF_PIP} to {@link BAR_PIP}. */
export const PIP_NUMBER_COUNT = BAR_PIP + 1;

/** A point's two numbers, one from each side, always add up to this. */
const POINT_NUMBER_SUM = FIRST_POINT + LAST_POINT;

/**
 * Tells whether a value is a point number: an integer from 1 to 24.
 *
 * @param value - Any value.
 * @returns `true` when `value` can be used as a {@link PointNumber}.
 */
export function isPointNumber(value: unknown): value is PointNumber {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= FIRST_POINT &&
    value <= LAST_POINT
  );
}

/**
 * Brands a number as a point number.
 *
 * @param value - An integer from 1 to 24.
 * @returns The same number, typed as a {@link PointNumber}.
 * @throws RangeError when `value` is not an integer from 1 to 24.
 */
export function toPointNumber(value: number): PointNumber {
  if (!isPointNumber(value)) {
    throw new RangeError(
      `A point number is an integer from 1 to 24, got ${String(value)}.`,
    );
  }
  return value;
}

/**
 * Renumbers a point from the other side's point of view: white's point `p` is black's
 * point `25 − p`. This is numbering only, not a rule of play.
 *
 * @param point - A point in one side's numbering.
 * @returns The same point in the other side's numbering.
 */
export function toOtherSidePoint(point: PointNumber): PointNumber {
  return toPointNumber(POINT_NUMBER_SUM - point);
}

/** The 24 point numbers, in ascending order. */
export const POINT_NUMBERS: readonly PointNumber[] = Object.freeze(
  Array.from({ length: LAST_POINT }, (_, index) => toPointNumber(index + FIRST_POINT)),
);

declare const boardPositionBrand: unique symbol;

/**
 * Where every checker is, as GNU Backgammon-style counts: for each side, 26 counts
 * indexed by that side's pip numbers (0 = borne off, 1 to 24 = its points, 25 = the bar).
 * Values of this type are validated and frozen; create them with
 * {@link createBoardPosition}.
 */
export type BoardPosition = Readonly<Record<Side, readonly number[]>> & {
  readonly [boardPositionBrand]: true;
};

/** Unvalidated per-side counts, as read from a fixture or another boundary. */
export type BoardPositionInput = Readonly<Record<Side, readonly unknown[]>>;

/** The first problem found in a position: where it is, and what was expected. */
export interface PositionIssue {
  /** The faulty field, such as `white` or `black[7]`. */
  readonly path: string;
  /** What was expected there, and what was found. */
  readonly message: string;
}

function isCheckerCount(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function isOccupied(count: unknown): boolean {
  return typeof count === "number" && count > 0;
}

function findCountsIssue(
  side: Side,
  counts: readonly unknown[],
): PositionIssue | undefined {
  if (counts.length !== PIP_NUMBER_COUNT) {
    return {
      path: side,
      message: `expected ${String(PIP_NUMBER_COUNT)} checker counts (pip numbers 0 to 25), got ${String(counts.length)}`,
    };
  }
  const faultyPip = counts.findIndex((count) => !isCheckerCount(count));
  if (faultyPip === -1) {
    return undefined;
  }
  return {
    path: `${side}[${String(faultyPip)}]`,
    message: `expected a non-negative integer, got ${describeValue(counts[faultyPip])}`,
  };
}

function findSharedPoint(input: BoardPositionInput): PositionIssue | undefined {
  const shared = POINT_NUMBERS.find(
    (point) =>
      isOccupied(input.white[point]) &&
      isOccupied(input.black[toOtherSidePoint(point)]),
  );
  if (shared === undefined) {
    return undefined;
  }
  return {
    path: `white[${String(shared)}]`,
    message: `white's point ${String(shared)} is black's point ${String(toOtherSidePoint(shared))}, and both sides have checkers on it`,
  };
}

/**
 * Finds the first reason why per-side counts are not a valid position: a side without
 * exactly 26 counts, a count that is not a non-negative integer, or a point that both
 * sides occupy. Checker totals and legality are not checked: the server decides those.
 *
 * @param input - Unvalidated per-side counts.
 * @returns The first issue found, or `undefined` when the counts form a valid position.
 */
export function findPositionIssue(
  input: BoardPositionInput,
): PositionIssue | undefined {
  for (const side of SIDES) {
    const issue = findCountsIssue(side, input[side]);
    if (issue !== undefined) {
      return issue;
    }
  }
  return findSharedPoint(input);
}

function assertBoardPosition(
  input: BoardPositionInput,
): asserts input is BoardPosition {
  const issue = findPositionIssue(input);
  if (issue !== undefined) {
    throw new RangeError(`${issue.path}: ${issue.message}`);
  }
}

/**
 * Validates per-side counts and returns them as a frozen, branded position.
 *
 * @param input - 26 counts per side, indexed by that side's pip numbers.
 * @returns A frozen copy of the counts, typed as a {@link BoardPosition}.
 * @throws RangeError naming the faulty field when {@link findPositionIssue} finds one.
 */
export function createBoardPosition(input: BoardPositionInput): BoardPosition {
  const copy = Object.freeze({
    white: Object.freeze([...input.white]),
    black: Object.freeze([...input.black]),
  });
  assertBoardPosition(copy);
  return copy;
}

/**
 * Counts one side's checkers at one of its pip numbers.
 *
 * @param position - The position to read.
 * @param side - Whose checkers to count.
 * @param pipNumber - The side's pip number: 0 (off), 1 to 24 (a point) or 25 (bar).
 * @returns The number of that side's checkers there.
 * @throws RangeError when `pipNumber` is not an integer from 0 to 25.
 */
export function countCheckers(
  position: BoardPosition,
  side: Side,
  pipNumber: number,
): number {
  const count = position[side][pipNumber];
  if (count === undefined) {
    throw new RangeError(
      `A pip number is an integer from 0 (off) to 25 (bar), got ${String(pipNumber)}.`,
    );
  }
  return count;
}

/**
 * Counts the pips one side still has to move to bear off every checker, for display: the
 * sum of pip number times checker count, where a checker on the bar is 25 pips away and a
 * borne-off checker 0. It involves no rules.
 *
 * @param position - The position to read.
 * @param side - Whose pips to count.
 * @returns The side's pip count.
 */
export function countPips(position: BoardPosition, side: Side): number {
  return position[side].reduce(
    (total, count, pipNumber) => total + pipNumber * count,
    0,
  );
}
