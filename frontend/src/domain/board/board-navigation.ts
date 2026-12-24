import { type BoardGeometry, centerOf } from "./board-geometry";
import {
  BOARD_TARGETS,
  type BoardTarget,
  targetKey,
  targetRect,
} from "./board-targets";

/** One of the board's two rows of targets, as the viewer sees them. */
export type BoardRow = "top" | "bottom";

/**
 * Where keyboard focus is: a target and the row it is reached in. The row matters for the
 * bar only, which stands in both rows: Left and Right from the bar stay in the row the
 * focus came from.
 */
export interface FocusCursor {
  readonly target: BoardTarget;
  readonly row: BoardRow;
}

/** The moves of keyboard focus over the board, one per key of the overlay. */
export const FOCUS_MOVES = Object.freeze([
  "left",
  "right",
  "up",
  "down",
  "rowStart",
  "rowEnd",
] as const);

/**
 * A move of keyboard focus: to the neighbour on the left or the right in the row, to the
 * other row (`up`, `down`), or to the first or last target of the row.
 */
export type FocusMove = (typeof FOCUS_MOVES)[number];

function otherRow(row: BoardRow): BoardRow {
  return row === "top" ? "bottom" : "top";
}

/** A hundredth of a checker diameter: far above rounding noise, far below any part. */
const ROW_TOLERANCE = 0.01;

function isInRow(geometry: BoardGeometry, target: BoardTarget, row: BoardRow): boolean {
  // A target is in the top row when it starts above the middle line, in the bottom row
  // when it ends below it; the bar does both. The trays meet on the middle line, so the
  // comparison allows for rounding.
  const rect = targetRect(geometry, target);
  const middle = geometry.height / 2;
  const tolerance = ROW_TOLERANCE * geometry.unit;
  return row === "top"
    ? rect.y < middle - tolerance
    : rect.y + rect.height > middle + tolerance;
}

function centerXOf(geometry: BoardGeometry, target: BoardTarget): number {
  return centerOf(targetRect(geometry, target)).x;
}

function rowTargets(geometry: BoardGeometry, row: BoardRow): readonly BoardTarget[] {
  return BOARD_TARGETS.filter((target) => isInRow(geometry, target, row)).toSorted(
    (a, b) => centerXOf(geometry, a) - centerXOf(geometry, b),
  );
}

/**
 * Puts the focus on a target, in a row that holds it.
 *
 * @param geometry - The board's layout.
 * @param target - The target to focus.
 * @param preferredRow - The row to use when the target stands in both (the bar);
 *   `bottom`, the viewer's side, by default.
 * @returns A cursor on the target, in the preferred row if it holds the target, otherwise
 *   in the other one.
 */
export function focusCursorAt(
  geometry: BoardGeometry,
  target: BoardTarget,
  preferredRow: BoardRow = "bottom",
): FocusCursor {
  const row = isInRow(geometry, target, preferredRow)
    ? preferredRow
    : otherRow(preferredRow);
  return { target, row };
}

function neighbour(
  targets: readonly BoardTarget[],
  index: number,
  start: FocusCursor,
): FocusCursor {
  // Past either end of the row there is no neighbour, and the focus stays.
  const target = targets[index];
  return target === undefined ? start : { target, row: start.row };
}

function firstOf(targets: readonly BoardTarget[]): BoardTarget {
  return targets.reduce((first) => first);
}

function lastOf(targets: readonly BoardTarget[]): BoardTarget {
  return targets.reduce((_previous, current) => current);
}

function nearestInRow(
  geometry: BoardGeometry,
  from: BoardTarget,
  row: BoardRow,
): BoardTarget {
  const x = centerXOf(geometry, from);
  return rowTargets(geometry, row).reduce((best, candidate) =>
    Math.abs(centerXOf(geometry, candidate) - x) <
    Math.abs(centerXOf(geometry, best) - x)
      ? candidate
      : best,
  );
}

function verticalMove(
  geometry: BoardGeometry,
  start: FocusCursor,
  row: BoardRow,
): FocusCursor {
  if (start.row === row) {
    return start;
  }
  return { target: nearestInRow(geometry, start.target, row), row };
}

/**
 * Moves keyboard focus over the board the way it is laid out, for the overlay's arrow
 * keys. The targets form two rows ordered from left to right; the bar stands in both.
 * Left and Right go to the neighbour in the row and stop at its ends; Up and Down go to
 * the other row, in the same column (the bar stays the bar and changes row); `rowStart`
 * and `rowEnd` go to the ends of the row. Mirroring the board mirrors the moves.
 *
 * @param geometry - The board's layout.
 * @param cursor - Where the focus is; a row that does not hold the target (after the
 *   viewer changes) is corrected first.
 * @param move - Where to go.
 * @returns The new cursor, always in a row that holds its target.
 */
export function moveFocus(
  geometry: BoardGeometry,
  cursor: FocusCursor,
  move: FocusMove,
): FocusCursor {
  const start = focusCursorAt(geometry, cursor.target, cursor.row);
  const row = rowTargets(geometry, start.row);
  const index = row.findIndex(
    (target) => targetKey(target) === targetKey(start.target),
  );
  switch (move) {
    case "left":
      return neighbour(row, index - 1, start);
    case "right":
      return neighbour(row, index + 1, start);
    case "rowStart":
      return { target: firstOf(row), row: start.row };
    case "rowEnd":
      return { target: lastOf(row), row: start.row };
    case "up":
      return verticalMove(geometry, start, "top");
    case "down":
      return verticalMove(geometry, start, "bottom");
  }
}
