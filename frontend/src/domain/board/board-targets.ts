import type { BoardGeometry, BoardPlace, Rect } from "./board-geometry";
import {
  BAR_PIP,
  type BoardPosition,
  countCheckers,
  OFF_PIP,
  POINT_NUMBERS,
  type PointNumber,
  toOtherSidePoint,
} from "./board-position";
import { type Side, SIDES } from "./side";

/**
 * Something a player can point at on the board: a point, in the viewer's numbering, the
 * bar, or one side's bear-off tray. The board's input overlay has one button per target.
 *
 * The bar is one target although the geometry gives each side its own half: only the
 * side to move ever enters from it, as in the notation `bar/22`. The trays stay apart,
 * because each one is a different destination when one device plays both sides.
 */
export type BoardTarget =
  | { readonly kind: "point"; readonly point: PointNumber }
  | { readonly kind: "bar" }
  | { readonly kind: "off"; readonly side: Side };

/** The key of a target: `point-1` to `point-24`, `bar`, `off-white` or `off-black`. */
export type BoardTargetKey = `point-${string}` | "bar" | `off-${Side}`;

/** Each side's checkers on a target. */
export type TargetCounts = Readonly<Record<Side, number>>;

const BAR_TARGET: BoardTarget = Object.freeze({ kind: "bar" });

/**
 * The 27 targets, in the order the overlay lists them: the points from 1 to 24 (the
 * viewer's numbering), the bar, White's tray, then Black's tray.
 */
export const BOARD_TARGETS: readonly BoardTarget[] = Object.freeze([
  ...POINT_NUMBERS.map((point) => Object.freeze({ kind: "point", point } as const)),
  BAR_TARGET,
  ...SIDES.map((side) => Object.freeze({ kind: "off", side } as const)),
]);

/**
 * Names a target with a key that is unique among the 27, for React keys and element ids.
 *
 * @param target - Any target.
 * @returns `point-<n>`, `bar` or `off-<side>`.
 */
export function targetKey(target: BoardTarget): BoardTargetKey {
  switch (target.kind) {
    case "point":
      return `point-${String(target.point)}`;
    case "bar":
      return "bar";
    case "off":
      return `off-${target.side}`;
  }
}

/**
 * Finds the target that holds a place of the geometry, for example the place a pointer
 * is over (`hitTest`).
 *
 * @param place - A point, a half of the bar or a half of the tray.
 * @returns The same point, the bar for either half of it, or the side's tray.
 */
export function targetOfPlace(place: BoardPlace): BoardTarget {
  switch (place.kind) {
    case "point":
      return { kind: "point", point: place.point };
    case "bar":
      return BAR_TARGET;
    case "off":
      return { kind: "off", side: place.side };
  }
}

function boundingRect(a: Rect, b: Rect): Rect {
  const x = Math.min(a.x, b.x);
  const y = Math.min(a.y, b.y);
  return {
    x,
    y,
    width: Math.max(a.x + a.width, b.x + b.width) - x,
    height: Math.max(a.y + a.height, b.y + b.height) - y,
  };
}

/**
 * Finds the rectangle a target covers: a point's column from the frame to its tip, the
 * whole bar from frame to frame, or one side's half of the tray. The 27 rectangles never
 * overlap, and every place of the geometry lies inside its target's rectangle.
 *
 * @param geometry - The board's layout.
 * @param target - Any target.
 * @returns The target's rectangle, in the geometry's pixels.
 */
export function targetRect(geometry: BoardGeometry, target: BoardTarget): Rect {
  switch (target.kind) {
    case "point":
      return geometry.pointRect(target.point);
    case "bar":
      return boundingRect(geometry.barRect("white"), geometry.barRect("black"));
    case "off":
      return geometry.trayRect(target.side);
  }
}

/**
 * Counts each side's checkers on a target, for display. Points are in the viewer's
 * numbering: the viewer's point `p` is the other side's point `25 − p`. Counting involves
 * no rules.
 *
 * @param position - The position to read.
 * @param viewer - The side drawn at the bottom, whose numbering names the points.
 * @param target - Any target.
 * @returns White's and Black's checkers there; a tray holds only its own side's.
 */
export function targetCounts(
  position: BoardPosition,
  viewer: Side,
  target: BoardTarget,
): TargetCounts {
  const countFor = (side: Side): number => {
    switch (target.kind) {
      case "point":
        return countCheckers(
          position,
          side,
          side === viewer ? target.point : toOtherSidePoint(target.point),
        );
      case "bar":
        return countCheckers(position, side, BAR_PIP);
      case "off":
        return side === target.side ? countCheckers(position, side, OFF_PIP) : 0;
    }
  };
  return { white: countFor("white"), black: countFor("black") };
}
