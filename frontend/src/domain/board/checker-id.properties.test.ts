import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { geometryArb, orientationArb, positionArb } from "../../test/arbitraries/board";
import { BoardGeometry, type BoardPlace } from "./board-geometry";
import {
  BAR_PIP,
  type BoardPosition,
  createBoardPosition,
  OFF_PIP,
  PIP_NUMBER_COUNT,
} from "./board-position";
import { type Side, SIDES } from "./side";

/** One checker of `side` moved from one of its pip numbers to another. */
interface OneCheckerMove {
  readonly before: BoardPosition;
  readonly after: BoardPosition;
  readonly side: Side;
  readonly from: number;
  /** Checkers of `side` on `from` before the move. */
  readonly fromCount: number;
  readonly to: number;
  /** Checkers of `side` on `to` before the move. */
  readonly toCount: number;
}

function otherSide(side: Side): Side {
  return side === "white" ? "black" : "white";
}

function totalCheckers(position: BoardPosition): number {
  return SIDES.reduce(
    (total, side) => total + position[side].reduce((sum, count) => sum + count, 0),
    0,
  );
}

function withMove(
  position: BoardPosition,
  side: Side,
  from: number,
  to: number,
): BoardPosition {
  const counts = position[side].map((count, pip) =>
    pip === from ? count - 1 : pip === to ? count + 1 : count,
  );
  return side === "white"
    ? createBoardPosition({ white: counts, black: position.black })
    : createBoardPosition({ white: position.white, black: counts });
}

/** A side's pip numbers its checkers can go to: off, the bar, or a point the other side leaves free. */
function freeDestinations(position: BoardPosition, side: Side, from: number): number[] {
  const opponent = position[otherSide(side)];
  return Array.from({ length: PIP_NUMBER_COUNT }, (_, pip) => pip).filter(
    (to) =>
      to !== from && (to === OFF_PIP || to === BAR_PIP || opponent[BAR_PIP - to] === 0),
  );
}

/** Any position with one checker moved somewhere it may stand. */
const oneCheckerMoveArb: fc.Arbitrary<OneCheckerMove> = positionArb
  .filter((position) => totalCheckers(position) > 0)
  .chain((before) => {
    const sources = SIDES.flatMap((side) =>
      before[side].flatMap((count, pip) =>
        count > 0 ? [{ side, from: pip, fromCount: count }] : [],
      ),
    );
    return fc.constantFrom(...sources).chain(({ side, from, fromCount }) =>
      fc.constantFrom(...freeDestinations(before, side, from)).map((to) => ({
        before,
        after: withMove(before, side, from, to),
        side,
        from,
        fromCount,
        to,
        toCount: before[side][to] ?? 0,
      })),
    );
  });

function placesById(
  geometry: BoardGeometry,
  position: BoardPosition,
): ReadonlyMap<string, BoardPlace> {
  return new Map(
    geometry.layoutCheckers(position).map((checker) => [checker.id, checker.place]),
  );
}

describe("checker id properties", () => {
  it("gives every checker of any position its own id", () => {
    fc.assert(
      fc.property(geometryArb, positionArb, (geometry, position) => {
        const ids = geometry.layoutCheckers(position).map((checker) => checker.id);

        expect(ids).toHaveLength(totalCheckers(position));
        expect(new Set(ids).size).toBe(ids.length);
      }),
    );
  });

  it("gives the same ids whatever the size or the orientation", () => {
    fc.assert(
      fc.property(
        geometryArb,
        orientationArb,
        positionArb,
        (geometry, orientation, position) => {
          const other = BoardGeometry.forWidth(geometry.width * 1.5, orientation);

          expect(other.layoutCheckers(position).map((checker) => checker.id)).toEqual(
            geometry.layoutCheckers(position).map((checker) => checker.id),
          );
        },
      ),
    );
  });

  it("changes only the moved checker's id when one checker moves", () => {
    fc.assert(
      fc.property(geometryArb, oneCheckerMoveArb, (geometry, move) => {
        const before = placesById(geometry, move.before);
        const after = placesById(geometry, move.after);
        const gone = [...before.keys()].filter((id) => !after.has(id));
        const added = [...after.keys()].filter((id) => !before.has(id));

        expect(gone).toEqual([
          `${move.side}-${String(move.from)}-${String(move.fromCount - 1)}`,
        ]);
        expect(added).toEqual([
          `${move.side}-${String(move.to)}-${String(move.toCount)}`,
        ]);
        for (const [id, place] of after) {
          if (before.has(id)) {
            expect(place).toEqual(before.get(id));
          }
        }
      }),
    );
  });
});
