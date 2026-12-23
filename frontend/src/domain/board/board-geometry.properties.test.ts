import fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  boardWidthArb,
  geometryArb,
  homeSideArb,
  orientationArb,
  placeArb,
  positionArb,
} from "../../test/arbitraries/board";
import {
  expectCloseRect,
  expectCloseVec,
  isInside,
  isOnRect,
  isWellInside,
  mirrorRect,
  mirrorVec,
  overlaps,
  scaleRect,
} from "../../test/geometry";
import { BOARD_PLACES, BoardGeometry, centerOf, type Rect } from "./board-geometry";
import { createBoardPosition, POINT_NUMBERS } from "./board-position";
import type { CubeOwner } from "./dice-and-cube";
import { SIDES } from "./side";

const CUBE_OWNERS: readonly CubeOwner[] = ["center", "white", "black"];
const MIN_POINT_WIDTH_PX = 24;
const PHONE_WIDTH_PX = 390;

function innerFrame(geometry: BoardGeometry): Rect {
  const frame = 0.3 * geometry.unit;
  return {
    x: frame,
    y: frame,
    width: geometry.width - 2 * frame,
    height: geometry.height - 2 * frame,
  };
}

describe("BoardGeometry properties", () => {
  it("never overlaps two places, or a place and the cube rail", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const rects = [
          ...BOARD_PLACES.map((place) => geometry.placeRect(place)),
          geometry.cubeRailRect(),
        ];

        rects.forEach((rect, index) => {
          for (const other of rects.slice(index + 1)) {
            expect(overlaps(rect, other)).toBe(false);
          }
        });
      }),
    );
  });

  it("keeps every place and the cube rail inside the frame", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const frame = innerFrame(geometry);

        for (const place of BOARD_PLACES) {
          expect(isInside(geometry.placeRect(place), frame)).toBe(true);
        }
        expect(isInside(geometry.cubeRailRect(), frame)).toBe(true);
      }),
    );
  });

  it("mirrors every place, field, triangle and anchor across the middle", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const mirrored = geometry.mirrored();
        const width = geometry.width;

        for (const place of BOARD_PLACES) {
          expectCloseRect(
            mirrored.placeRect(place),
            mirrorRect(geometry.placeRect(place), width),
          );
        }
        expectCloseRect(
          mirrored.cubeRailRect(),
          mirrorRect(geometry.cubeRailRect(), width),
        );
        expectCloseRect(
          mirrored.fieldRect("home"),
          mirrorRect(geometry.fieldRect("home"), width),
        );
        expectCloseRect(
          mirrored.fieldRect("outer"),
          mirrorRect(geometry.fieldRect("outer"), width),
        );
        for (const point of POINT_NUMBERS) {
          const [left, right, tip] = geometry.pointTriangle(point);
          const [mirroredLeft, mirroredRight, mirroredTip] =
            mirrored.pointTriangle(point);

          expectCloseVec(mirroredLeft, mirrorVec(right, width));
          expectCloseVec(mirroredRight, mirrorVec(left, width));
          expectCloseVec(mirroredTip, mirrorVec(tip, width));
        }
        for (const side of SIDES) {
          expectCloseVec(
            mirrored.diceAnchor(side),
            mirrorVec(geometry.diceAnchor(side), width),
          );
        }
        for (const owner of CUBE_OWNERS) {
          expectCloseVec(
            mirrored.cubeAnchor(owner),
            mirrorVec(geometry.cubeAnchor(owner), width),
          );
        }
      }),
    );
  });

  it("mirrors every checker of any position", () => {
    fc.assert(
      fc.property(geometryArb, positionArb, (geometry, position) => {
        const original = geometry.layoutCheckers(position);
        const mirrored = geometry.mirrored().layoutCheckers(position);

        expect(mirrored).toHaveLength(original.length);
        original.forEach((checker, index) => {
          const image = mirrored[index];

          expect(image?.place).toEqual(checker.place);
          if (image !== undefined) {
            expectCloseRect(image.rect, mirrorRect(checker.rect, geometry.width));
          }
        });
      }),
    );
  });

  it("comes back to exactly the same layout when mirrored twice", () => {
    fc.assert(
      fc.property(geometryArb, (geometry) => {
        const twice = geometry.mirrored().mirrored();

        expect(twice.orientation).toEqual(geometry.orientation);
        for (const place of BOARD_PLACES) {
          expect(twice.placeRect(place)).toEqual(geometry.placeRect(place));
        }
        for (const side of SIDES) {
          expect(twice.diceAnchor(side)).toEqual(geometry.diceAnchor(side));
        }
      }),
    );
  });

  it("keeps every checker of any position inside its place", () => {
    fc.assert(
      fc.property(geometryArb, positionArb, (geometry, position) => {
        for (const checker of geometry.layoutCheckers(position)) {
          expect(isInside(checker.rect, geometry.placeRect(checker.place))).toBe(true);
        }
      }),
    );
  });

  it("keeps stacks of any height inside their place, each checker further from the base", () => {
    fc.assert(
      fc.property(
        geometryArb,
        placeArb,
        fc.integer({ min: 1, max: 40 }),
        (geometry, place, stackSize) => {
          const rect = geometry.placeRect(place);
          const base = geometry.checkerCenter(place, 0, stackSize);
          const distanceFromBase = (stackIndex: number): number =>
            Math.abs(geometry.checkerCenter(place, stackIndex, stackSize).y - base.y);

          for (let stackIndex = 0; stackIndex < stackSize; stackIndex += 1) {
            expect(
              isInside(geometry.checkerRect(place, stackIndex, stackSize), rect),
            ).toBe(true);
            if (stackIndex > 0) {
              expect(distanceFromBase(stackIndex)).toBeGreaterThan(
                distanceFromBase(stackIndex - 1),
              );
            }
          }
        },
      ),
    );
  });

  it("finds every place from its center", () => {
    fc.assert(
      fc.property(geometryArb, placeArb, (geometry, place) => {
        expect(geometry.hitTest(centerOf(geometry.placeRect(place)))).toEqual(place);
      }),
    );
  });

  it("finds the place under any position, or nothing when no place is there", () => {
    fc.assert(
      fc.property(
        geometryArb,
        fc.double({ min: -0.1, max: 1.1, noNaN: true }),
        fc.double({ min: -0.1, max: 1.1, noNaN: true }),
        (geometry, across, down) => {
          const at = { x: across * geometry.width, y: down * geometry.height };
          const hit = geometry.hitTest(at);

          if (hit === undefined) {
            const covering = BOARD_PLACES.filter((place) =>
              isWellInside(geometry.placeRect(place), at),
            );
            expect(covering).toEqual([]);
          } else {
            expect(isOnRect(geometry.placeRect(hit), at)).toBe(true);
          }
        },
      ),
    );
  });

  it("draws the viewer's checkers in the same places whichever colour they play", () => {
    fc.assert(
      fc.property(
        boardWidthArb,
        homeSideArb,
        positionArb,
        (width, homeSide, position) => {
          const asWhite = BoardGeometry.forWidth(width, { viewer: "white", homeSide });
          const asBlack = BoardGeometry.forWidth(width, { viewer: "black", homeSide });
          const swapped = createBoardPosition({
            white: position.black,
            black: position.white,
          });
          const rectsOf = (
            geometry: BoardGeometry,
            side: "white" | "black",
            from: typeof position,
          ) =>
            geometry
              .layoutCheckers(from)
              .filter((checker) => checker.side === side)
              .map((checker) => checker.rect);

          expect(rectsOf(asBlack, "black", swapped)).toEqual(
            rectsOf(asWhite, "white", position),
          );
          expect(rectsOf(asBlack, "white", swapped)).toEqual(
            rectsOf(asWhite, "black", position),
          );
          expect(asBlack.diceAnchor("black")).toEqual(asWhite.diceAnchor("white"));
          expect(asBlack.cubeAnchor("black")).toEqual(asWhite.cubeAnchor("white"));
        },
      ),
    );
  });

  it("scales the whole layout with the board's width", () => {
    fc.assert(
      fc.property(boardWidthArb, orientationArb, (width, orientation) => {
        const reference = BoardGeometry.forWidth(100, orientation);
        const scaled = BoardGeometry.forWidth(width, orientation);
        const factor = width / 100;

        for (const place of BOARD_PLACES) {
          expectCloseRect(
            scaled.placeRect(place),
            scaleRect(reference.placeRect(place), factor),
          );
        }
        expectCloseRect(
          scaled.cubeRailRect(),
          scaleRect(reference.cubeRailRect(), factor),
        );
      }),
    );
  });

  it("keeps points at least 24 px wide on any board at least 390 px wide", () => {
    fc.assert(
      fc.property(
        fc.double({ min: PHONE_WIDTH_PX, max: 4000, noNaN: true }),
        orientationArb,
        (width, orientation) => {
          const geometry = BoardGeometry.forWidth(width, orientation);

          for (const point of POINT_NUMBERS) {
            expect(geometry.pointRect(point).width).toBeGreaterThanOrEqual(
              MIN_POINT_WIDTH_PX,
            );
          }
        },
      ),
    );
  });
});
