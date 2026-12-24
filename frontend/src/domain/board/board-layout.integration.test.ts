import { describe, expect, it } from "vitest";

import { BOARD_FIXTURES } from "../../test/fixtures/board-fixtures";
import { isInside, isOnRect } from "../../test/geometry";
import { BoardGeometry, type Orientation, type Rect, SIDES } from "./index";

const ORIENTATIONS: readonly Orientation[] = [
  { viewer: "white", homeSide: "right" },
  { viewer: "white", homeSide: "left" },
  { viewer: "black", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const WIDTHS_PX = [390, 1200];

const cases = BOARD_FIXTURES.flatMap((fixture) =>
  ORIENTATIONS.flatMap((orientation) =>
    WIDTHS_PX.map(
      (width) =>
        [fixture.id, orientation.viewer, orientation.homeSide, width, fixture] as const,
    ),
  ),
);

function boardRect(geometry: BoardGeometry): Rect {
  return { x: 0, y: 0, width: geometry.width, height: geometry.height };
}

describe("every board fixture, laid out on the board", () => {
  it.each(cases)(
    "%s with %s at the bottom, home on the %s, %i px wide",
    (_id, viewer, homeSide, width, fixture) => {
      const geometry = BoardGeometry.forWidth(width, { viewer, homeSide });
      const checkers = geometry.layoutCheckers(fixture.position);
      const board = boardRect(geometry);

      expect(checkers).toHaveLength(30);
      for (const checker of checkers) {
        expect(isInside(checker.rect, geometry.placeRect(checker.place))).toBe(true);
      }
      for (const side of SIDES) {
        expect(isOnRect(board, geometry.diceAnchor(side))).toBe(true);
      }
      expect(isOnRect(board, geometry.cubeAnchor(fixture.cube.owner))).toBe(true);
    },
  );
});
