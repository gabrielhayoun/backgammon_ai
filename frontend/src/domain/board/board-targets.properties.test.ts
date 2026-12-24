import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { geometryArb, positionArb, sideArb } from "../../test/arbitraries/board";
import { isInside, overlaps } from "../../test/geometry";
import { BOARD_PLACES, centerOf, type Rect } from "./board-geometry";
import {
  BOARD_TARGETS,
  targetCounts,
  targetKey,
  targetOfPlace,
  targetRect,
} from "./board-targets";
import { SIDES } from "./side";

function inFrame(width: number, height: number, unit: number): Rect {
  const frame = 0.3 * unit;
  return { x: frame, y: frame, width: width - 2 * frame, height: height - 2 * frame };
}

describe("board target properties", () => {
  it("keeps every target inside the frame", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const frame = inFrame(geometry.width, geometry.height, geometry.unit);

        for (const target of BOARD_TARGETS) {
          expect(isInside(targetRect(geometry, target), frame)).toBe(true);
        }
      }),
    );
  });

  it("never overlaps two targets", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const rects = BOARD_TARGETS.map((target) => targetRect(geometry, target));

        rects.forEach((rect, index) => {
          for (const other of rects.slice(index + 1)) {
            expect(overlaps(rect, other)).toBe(false);
          }
        });
      }),
    );
  });

  it("puts every place inside its target, so a hit test leads to the target", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        for (const place of BOARD_PLACES) {
          const target = targetOfPlace(place);
          const hit = geometry.hitTest(centerOf(geometry.placeRect(place)));

          expect(
            isInside(geometry.placeRect(place), targetRect(geometry, target)),
          ).toBe(true);
          expect(hit === undefined ? undefined : targetKey(targetOfPlace(hit))).toBe(
            targetKey(target),
          );
        }
      }),
    );
  });

  it("counts every checker of a position exactly once", () => {
    fc.assert(
      fc.property(positionArb, sideArb, (position, viewer) => {
        for (const side of SIDES) {
          const counted = BOARD_TARGETS.reduce(
            (total, target) => total + targetCounts(position, viewer, target)[side],
            0,
          );

          expect(counted).toBe(position[side].reduce((sum, count) => sum + count, 0));
        }
      }),
    );
  });
});
