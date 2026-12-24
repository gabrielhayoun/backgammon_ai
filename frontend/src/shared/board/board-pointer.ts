import {
  type BoardGeometry,
  type BoardTarget,
  type PlacedChecker,
  type Side,
  targetKey,
  targetOfPlace,
  type Vec2,
} from "../../domain/board";

/** How far, in CSS pixels, a pointer moves before a press becomes a drag. */
export const DRAG_DISTANCE = 5;

/** Where the board sits on the page, as `getBoundingClientRect` says. */
export interface PageRect {
  readonly left: number;
  readonly top: number;
  readonly width: number;
  readonly height: number;
}

/**
 * Turns a pointer's position on the page into the board's units: the board keeps its
 * proportions, so one scale fits both axes.
 *
 * @param clientX - The pointer's `clientX`.
 * @param clientY - The pointer's `clientY`.
 * @param rect - The board's rectangle on the page.
 * @param geometry - The board's layout.
 * @returns The point in the geometry's units, or `null` while the board has no size.
 */
export function boardPointOf(
  clientX: number,
  clientY: number,
  rect: PageRect,
  geometry: BoardGeometry,
): Vec2 | null {
  if (rect.width <= 0 || rect.height <= 0) {
    return null;
  }
  const scale = geometry.width / rect.width;
  return { x: (clientX - rect.left) * scale, y: (clientY - rect.top) * scale };
}

/**
 * Finds the target under a point of the board.
 *
 * @param geometry - The board's layout.
 * @param at - A point in the geometry's units, or `null`.
 * @returns The point, the bar or a tray there, or `null` over the frame, the gap, the
 *   cube rail, outside the board, or without a point.
 */
export function targetAt(geometry: BoardGeometry, at: Vec2 | null): BoardTarget | null {
  const place = at === null ? undefined : geometry.hitTest(at);
  return place === undefined ? null : targetOfPlace(place);
}

/**
 * Tells whether a pointer moved far enough from where it went down to drag.
 *
 * @param from - Where it went down, in CSS pixels.
 * @param to - Where it is now.
 * @returns `true` from {@link DRAG_DISTANCE} pixels on.
 */
export function isDragDistance(from: Vec2, to: Vec2): boolean {
  return Math.hypot(to.x - from.x, to.y - from.y) >= DRAG_DISTANCE;
}

/**
 * Finds the checker a drag lifts: the top of a side's stack on a target.
 *
 * @param checkers - The position's checkers, as `layoutCheckers` places them.
 * @param side - Whose checker is lifted.
 * @param target - Where it is lifted from.
 * @returns The top checker, or `undefined` when the side has none there.
 */
export function liftedChecker(
  checkers: readonly PlacedChecker[],
  side: Side,
  target: BoardTarget,
): PlacedChecker | undefined {
  const key = targetKey(target);
  return checkers.find(
    (checker) =>
      checker.side === side &&
      checker.stackIndex === checker.stackSize - 1 &&
      targetKey(targetOfPlace(checker.place)) === key,
  );
}
