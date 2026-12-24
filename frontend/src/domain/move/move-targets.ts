import {
  BAR_PIP,
  type BoardTarget,
  OFF_PIP,
  type Side,
  toOtherSidePoint,
  toPointNumber,
} from "../board";

/**
 * Finds the board target of a pip number of the mover's: the bar, the mover's tray or a
 * point, in the viewer's numbering, as the board's overlay names it.
 *
 * @param pip - 0 (off), 1 to 24 or 25 (bar), in the mover's numbering.
 * @param mover - The side whose numbering `pip` is in.
 * @param viewer - The side drawn at the bottom.
 * @returns The target.
 * @throws RangeError when `pip` is not a whole number from 0 to 25.
 */
export function targetOfPip(pip: number, mover: Side, viewer: Side): BoardTarget {
  if (pip === BAR_PIP) {
    return { kind: "bar" };
  }
  if (pip === OFF_PIP) {
    return { kind: "off", side: mover };
  }
  const point = toPointNumber(pip);
  return { kind: "point", point: mover === viewer ? point : toOtherSidePoint(point) };
}

/**
 * Finds the mover's pip number of a board target.
 *
 * @param target - A target of the overlay, in the viewer's numbering.
 * @param mover - The side whose numbering to use.
 * @param viewer - The side drawn at the bottom.
 * @returns 25 for the bar, 0 for the mover's tray, the point in the mover's numbering, or
 *   `null` for the other side's tray, which the mover never uses.
 */
export function pipOfTarget(
  target: BoardTarget,
  mover: Side,
  viewer: Side,
): number | null {
  switch (target.kind) {
    case "bar":
      return BAR_PIP;
    case "off":
      return target.side === mover ? OFF_PIP : null;
    case "point":
      return mover === viewer ? target.point : toOtherSidePoint(target.point);
  }
}
