import {
  BAR_PIP,
  type BoardGeometry,
  type BoardPosition,
  type CheckerId,
  checkerIdOf,
  countCheckers,
  type Side,
  type Vec2,
} from "../board";
import type { NotatedMove } from "./move-notation";

/**
 * A checker's flight for one move (BG-28): its id once the move is drawn, and the
 * centres it flies between, in the geometry's units.
 */
export interface CheckerFlight {
  readonly id: CheckerId;
  readonly from: Vec2;
  readonly to: Vec2;
  /** `hop` for the moving checker, `hit` for an opposing checker sent to the bar. */
  readonly kind: "hop" | "hit";
}

const OTHER: Readonly<Record<Side, Side>> = Object.freeze({
  white: "black",
  black: "white",
});

function flight(
  geometry: BoardGeometry,
  position: BoardPosition,
  side: Side,
  from: number,
  to: number,
  kind: CheckerFlight["kind"],
): CheckerFlight | undefined {
  const leaving = countCheckers(position, side, from);
  if (leaving === 0) {
    return undefined;
  }
  const arriving = countCheckers(position, side, to) + 1;
  return {
    id: checkerIdOf(side, to, arriving - 1),
    from: geometry.checkerCenter(geometry.placeOf(side, from), leaving - 1, leaving),
    to: geometry.checkerCenter(geometry.placeOf(side, to), arriving - 1, arriving),
    kind,
  };
}

/**
 * Finds what flies when a move is drawn (ADR-007's stable ids): the mover's checker from
 * the top of its stack to the top of its destination, and, for a hit, the opposing
 * checker from that point to its bar. Other checkers keep their ids and places.
 *
 * @param geometry - The board's layout, which gives the centres.
 * @param before - The position before the move.
 * @param side - The mover, whose numbering the move uses.
 * @param move - The move, from the server's events.
 * @returns The flights; none when the position has no checker to move.
 */
export function checkerFlights(
  geometry: BoardGeometry,
  before: BoardPosition,
  side: Side,
  move: NotatedMove,
): readonly CheckerFlight[] {
  const hop = flight(geometry, before, side, move.from, move.to, "hop");
  if (hop === undefined) {
    return [];
  }
  if (!move.hit) {
    return [hop];
  }
  const opponent = OTHER[side];
  // The mover's point `to` is the opponent's point `25 - to`.
  const hit = flight(geometry, before, opponent, BAR_PIP - move.to, BAR_PIP, "hit");
  return hit === undefined ? [hop] : [hop, hit];
}
