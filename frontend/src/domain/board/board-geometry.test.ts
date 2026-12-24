import { describe, expect, it } from "vitest";

import { OPENING_COUNTS, positionOf } from "../../test/builders/board";
import { isInside, roundRect, roundVec } from "../../test/geometry";
import {
  BOARD_PLACES,
  BOARD_PROPORTIONS,
  BoardGeometry,
  type BoardPlace,
  centerOf,
  type Orientation,
} from "./board-geometry";
import { POINT_NUMBERS, toPointNumber } from "./board-position";
import type { CubeOwner } from "./dice-and-cube";
import type { Side } from "./side";

const HOME_RIGHT: Orientation = { viewer: "white", homeSide: "right" };
const HOME_LEFT: Orientation = { viewer: "white", homeSide: "left" };
const point = toPointNumber;

function inDiameters(orientation: Orientation): BoardGeometry {
  return new BoardGeometry(1, orientation);
}

describe("BOARD_PROPORTIONS", () => {
  it("measures the board 16.2 by 12 checker diameters", () => {
    expect(BOARD_PROPORTIONS.width).toBeCloseTo(16.2, 9);
    expect(BOARD_PROPORTIONS.height).toBeCloseTo(12, 9);
  });

  it("adds up across and down", () => {
    const p = BOARD_PROPORTIONS;

    expect(2 * p.frame + p.cubeRail + 2 * p.quadrant + p.bar + p.tray).toBeCloseTo(
      p.width,
      9,
    );
    expect(2 * p.frame + 2 * p.pointLength + p.centerGap).toBeCloseTo(p.height, 9);
  });

  it("gives each of the six points of a quadrant one checker diameter", () => {
    expect(BOARD_PROPORTIONS.quadrant / 6).toBe(1);
  });

  it("cannot be changed", () => {
    expect(Object.isFrozen(BOARD_PROPORTIONS)).toBe(true);
  });
});

describe("BoardGeometry sizes", () => {
  it("measures in checker diameters with a unit of 1", () => {
    const geometry = new BoardGeometry(1, HOME_RIGHT);

    expect(geometry.width).toBeCloseTo(16.2, 9);
    expect(geometry.height).toBeCloseTo(12, 9);
  });

  it.each([162, 390, 800, 1620])("is %i px wide when built for that width", (width) => {
    const geometry = BoardGeometry.forWidth(width, HOME_RIGHT);

    expect(geometry.width).toBeCloseTo(width, 9);
    expect(geometry.unit).toBeCloseTo(width / 16.2, 9);
    expect(geometry.height).toBeCloseTo((width / 16.2) * 12, 9);
  });

  it.each<[string, { width: number; height: number }, number]>([
    ["a wide, short box", { width: 2000, height: 600 }, 50],
    ["a tall, narrow box", { width: 390, height: 844 }, 390 / 16.2],
    ["a box of the board's own shape", { width: 324, height: 240 }, 20],
  ])("fits into %s", (_case, box, unit) => {
    const geometry = BoardGeometry.fitInto(box, HOME_RIGHT);

    expect(geometry.unit).toBeCloseTo(unit, 9);
    expect(geometry.width).toBeLessThanOrEqual(box.width + 1e-9);
    expect(geometry.height).toBeLessThanOrEqual(box.height + 1e-9);
  });

  it("keeps the orientation it was built with, frozen", () => {
    const geometry = BoardGeometry.forWidth(390, { viewer: "black", homeSide: "left" });

    expect(geometry.orientation).toEqual({ viewer: "black", homeSide: "left" });
    expect(Object.isFrozen(geometry.orientation)).toBe(true);
  });

  it.each([0, -10, Number.NaN, Number.POSITIVE_INFINITY])(
    "rejects the width %d",
    (width) => {
      expect(() => BoardGeometry.forWidth(width, HOME_RIGHT)).toThrow(RangeError);
    },
  );

  it.each([
    { width: 0, height: 100 },
    { width: 100, height: -1 },
    { width: Number.NaN, height: 100 },
    { width: 100, height: Number.POSITIVE_INFINITY },
  ])("rejects the box %o", (box) => {
    expect(() => BoardGeometry.fitInto(box, HOME_RIGHT)).toThrow(RangeError);
  });

  it.each([0, -1, Number.NaN, Number.POSITIVE_INFINITY])(
    "rejects the unit %d",
    (unit) => {
      expect(() => new BoardGeometry(unit, HOME_RIGHT)).toThrow(RangeError);
    },
  );

  it("names the rejected value", () => {
    expect(() => BoardGeometry.forWidth(-10, HOME_RIGHT)).toThrow("-10");
  });
});

describe("BoardGeometry points", () => {
  it("keeps every point at least 24 px wide on a 390 px wide board", () => {
    const geometry = BoardGeometry.forWidth(390, HOME_RIGHT);

    for (const p of POINT_NUMBERS) {
      expect(geometry.pointRect(p).width).toBeGreaterThanOrEqual(24);
    }
  });

  it.each<[number, number, number]>([
    [1, 13.7, 1.5],
    [6, 8.7, 6.5],
    [7, 6.5, 8.7],
    [12, 1.5, 13.7],
  ])(
    "puts the viewer's point %i on the bottom row, at x = %d (home right) or %d (home left)",
    (p, xHomeRight, xHomeLeft) => {
      expect(roundRect(inDiameters(HOME_RIGHT).pointRect(point(p)))).toEqual({
        x: xHomeRight,
        y: 6.7,
        width: 1,
        height: 5,
      });
      expect(roundRect(inDiameters(HOME_LEFT).pointRect(point(p)))).toEqual({
        x: xHomeLeft,
        y: 6.7,
        width: 1,
        height: 5,
      });
    },
  );

  it.each<[number, number, number]>([
    [13, 1.5, 13.7],
    [18, 6.5, 8.7],
    [19, 8.7, 6.5],
    [24, 13.7, 1.5],
  ])(
    "puts the viewer's point %i on the top row, at x = %d (home right) or %d (home left)",
    (p, xHomeRight, xHomeLeft) => {
      expect(roundRect(inDiameters(HOME_RIGHT).pointRect(point(p)))).toEqual({
        x: xHomeRight,
        y: 0.3,
        width: 1,
        height: 5,
      });
      expect(roundRect(inDiameters(HOME_LEFT).pointRect(point(p)))).toEqual({
        x: xHomeLeft,
        y: 0.3,
        width: 1,
        height: 5,
      });
    },
  );

  it("scales every rectangle with the unit", () => {
    expect(roundRect(new BoardGeometry(10, HOME_RIGHT).pointRect(point(1)))).toEqual({
      x: 137,
      y: 67,
      width: 10,
      height: 50,
    });
  });

  it("numbers points from the viewer's side, whatever the viewer's colour", () => {
    const asWhite = inDiameters({ viewer: "white", homeSide: "right" });
    const asBlack = inDiameters({ viewer: "black", homeSide: "right" });

    for (const p of POINT_NUMBERS) {
      expect(asBlack.pointRect(p)).toEqual(asWhite.pointRect(p));
    }
  });

  it("draws a bottom point from its base on the frame up to its tip", () => {
    expect(inDiameters(HOME_RIGHT).pointTriangle(point(1)).map(roundVec)).toEqual([
      { x: 13.7, y: 11.7 },
      { x: 14.7, y: 11.7 },
      { x: 14.2, y: 6.7 },
    ]);
  });

  it("draws a top point from its base on the frame down to its tip", () => {
    expect(inDiameters(HOME_RIGHT).pointTriangle(point(13)).map(roundVec)).toEqual([
      { x: 1.5, y: 0.3 },
      { x: 2.5, y: 0.3 },
      { x: 2, y: 5.3 },
    ]);
  });

  it("lists a mirrored triangle's base corners from left to right", () => {
    expect(inDiameters(HOME_LEFT).pointTriangle(point(1)).map(roundVec)).toEqual([
      { x: 1.5, y: 11.7 },
      { x: 2.5, y: 11.7 },
      { x: 2, y: 6.7 },
    ]);
  });
});

describe("BoardGeometry bar, trays, cube rail and fields", () => {
  it("gives the viewer the bottom half of the bar and the opponent the top half", () => {
    const geometry = inDiameters(HOME_RIGHT);

    expect(roundRect(geometry.barRect("white"))).toEqual({
      x: 7.5,
      y: 6,
      width: 1.2,
      height: 5.7,
    });
    expect(roundRect(geometry.barRect("black"))).toEqual({
      x: 7.5,
      y: 0.3,
      width: 1.2,
      height: 5.7,
    });
  });

  it("gives the bottom halves to whichever side is the viewer", () => {
    const geometry = inDiameters({ viewer: "black", homeSide: "right" });

    expect(roundRect(geometry.barRect("black")).y).toBe(6);
    expect(roundRect(geometry.trayRect("black")).y).toBe(6);
    expect(roundRect(geometry.barRect("white")).y).toBe(0.3);
    expect(roundRect(geometry.trayRect("white")).y).toBe(0.3);
  });

  it.each<[Orientation, number]>([
    [HOME_RIGHT, 14.7],
    [HOME_LEFT, 0.3],
  ])("puts the trays on the home side (%o)", (orientation, x) => {
    const geometry = inDiameters(orientation);

    expect(roundRect(geometry.trayRect("white"))).toEqual({
      x,
      y: 6,
      width: 1.2,
      height: 5.7,
    });
    expect(roundRect(geometry.trayRect("black"))).toEqual({
      x,
      y: 0.3,
      width: 1.2,
      height: 5.7,
    });
  });

  it.each<[Orientation, number]>([
    [HOME_RIGHT, 0.3],
    [HOME_LEFT, 14.7],
  ])("puts the cube rail opposite the home side (%o)", (orientation, x) => {
    expect(roundRect(inDiameters(orientation).cubeRailRect())).toEqual({
      x,
      y: 0.3,
      width: 1.2,
      height: 11.4,
    });
  });

  it.each<[Orientation, number, number]>([
    [HOME_RIGHT, 8.7, 1.5],
    [HOME_LEFT, 1.5, 8.7],
  ])("places the home and outer fields (%o)", (orientation, homeX, outerX) => {
    const geometry = inDiameters(orientation);

    expect(roundRect(geometry.fieldRect("home"))).toEqual({
      x: homeX,
      y: 0.3,
      width: 6,
      height: 11.4,
    });
    expect(roundRect(geometry.fieldRect("outer"))).toEqual({
      x: outerX,
      y: 0.3,
      width: 6,
      height: 11.4,
    });
  });

  it.each([HOME_RIGHT, HOME_LEFT])(
    "keeps both home boards in the home field (%o)",
    (orientation) => {
      const geometry = inDiameters(orientation);
      const isHomeBoard = (p: number): boolean => p <= 6 || p >= 19;

      for (const p of POINT_NUMBERS) {
        const field = isHomeBoard(p) ? "home" : "outer";

        expect(isInside(geometry.pointRect(p), geometry.fieldRect(field))).toBe(true);
      }
    },
  );
});

describe("BoardGeometry places", () => {
  const geometry = inDiameters(HOME_RIGHT);

  it("lists the 24 points, then each side's bar, then each side's tray", () => {
    expect(BOARD_PLACES).toHaveLength(28);
    expect(BOARD_PLACES.slice(0, 24)).toEqual(
      POINT_NUMBERS.map((p) => ({ kind: "point", point: p })),
    );
    expect(BOARD_PLACES.slice(24)).toEqual([
      { kind: "bar", side: "white" },
      { kind: "bar", side: "black" },
      { kind: "off", side: "white" },
      { kind: "off", side: "black" },
    ]);
    expect(Object.isFrozen(BOARD_PLACES)).toBe(true);
  });

  it("finds the rectangle of any place", () => {
    expect(geometry.placeRect({ kind: "point", point: point(5) })).toEqual(
      geometry.pointRect(point(5)),
    );
    expect(geometry.placeRect({ kind: "bar", side: "black" })).toEqual(
      geometry.barRect("black"),
    );
    expect(geometry.placeRect({ kind: "off", side: "white" })).toEqual(
      geometry.trayRect("white"),
    );
  });

  it.each<[Side, Side, number, BoardPlace]>([
    ["white", "white", 6, { kind: "point", point: point(6) }],
    ["white", "black", 6, { kind: "point", point: point(19) }],
    ["black", "black", 6, { kind: "point", point: point(6) }],
    ["black", "white", 24, { kind: "point", point: point(1) }],
    ["white", "white", 0, { kind: "off", side: "white" }],
    ["white", "black", 25, { kind: "bar", side: "black" }],
  ])(
    "with %s as the viewer, finds %s's pip number %i at %o",
    (viewer, side, pip, expected) => {
      expect(inDiameters({ viewer, homeSide: "right" }).placeOf(side, pip)).toEqual(
        expected,
      );
    },
  );

  it.each([-1, 26, 2.5, Number.NaN])("rejects the pip number %d", (pip) => {
    expect(() => geometry.placeOf("white", pip)).toThrow(RangeError);
  });

  it("finds the center of a rectangle", () => {
    expect(centerOf({ x: 1, y: 2, width: 4, height: 6 })).toEqual({ x: 3, y: 5 });
  });
});

describe("BoardGeometry checkers", () => {
  const geometry = inDiameters(HOME_RIGHT);
  const onPoint = (p: number): BoardPlace => ({ kind: "point", point: point(p) });
  const centersY = (place: BoardPlace, stackSize: number): number[] =>
    Array.from(
      { length: stackSize },
      (_, index) => roundVec(geometry.checkerCenter(place, index, stackSize)).y,
    );

  it("stacks a bottom point's checkers one diameter apart, up from the frame", () => {
    expect(
      [0, 1, 2].map((index) => roundVec(geometry.checkerCenter(onPoint(1), index, 3))),
    ).toEqual([
      { x: 14.2, y: 11.2 },
      { x: 14.2, y: 10.2 },
      { x: 14.2, y: 9.2 },
    ]);
  });

  it("stacks a top point's checkers one diameter apart, down from the frame", () => {
    expect(centersY(onPoint(13), 3)).toEqual([0.8, 1.8, 2.8]);
  });

  it("draws a checker as a square one diameter wide around its center", () => {
    expect(roundRect(geometry.checkerRect(onPoint(1), 0, 1))).toEqual({
      x: 13.7,
      y: 10.7,
      width: 1,
      height: 1,
    });
  });

  it("fills a point exactly with five checkers", () => {
    expect(roundRect(geometry.checkerRect(onPoint(1), 4, 5))).toEqual({
      x: 13.7,
      y: 6.7,
      width: 1,
      height: 1,
    });
  });

  it("compresses a stack of six so that it still ends at the tip", () => {
    expect(centersY(onPoint(1), 6)).toEqual([11.2, 10.4, 9.6, 8.8, 8, 7.2]);
  });

  it("compresses fifteen checkers into the same length", () => {
    const ys = centersY(onPoint(24), 15);

    expect(ys[0]).toBe(0.8);
    expect(ys[14]).toBe(4.8);
  });

  it("stacks the viewer's bar checkers from the centre gap down to the frame", () => {
    const viewerBar: BoardPlace = { kind: "bar", side: "white" };

    expect(roundVec(geometry.checkerCenter(viewerBar, 0, 2))).toEqual({
      x: 8.1,
      y: 7.2,
    });
    expect(centersY(viewerBar, 5)).toEqual([7.2, 8.2, 9.2, 10.2, 11.2]);
  });

  it("stacks the opponent's bar checkers from the centre gap up to the frame", () => {
    expect(centersY({ kind: "bar", side: "black" }, 2)).toEqual([4.8, 3.8]);
  });

  it("lays borne-off checkers in the tray as slabs a third of a diameter thick", () => {
    const viewerTray: BoardPlace = { kind: "off", side: "white" };
    const first = geometry.checkerRect(viewerTray, 0, 15);
    const last = geometry.checkerRect(viewerTray, 14, 15);

    expect(roundRect(first)).toEqual(
      roundRect({ x: 14.8, y: 11.7 - 1 / 3, width: 1, height: 1 / 3 }),
    );
    expect(roundRect(last)).toEqual(
      roundRect({ x: 14.8, y: 6.7, width: 1, height: 1 / 3 }),
    );
  });

  it("lays the opponent's borne-off checkers from the top frame down", () => {
    const first = geometry.checkerRect({ kind: "off", side: "black" }, 0, 1);

    expect(roundRect(first)).toEqual(
      roundRect({ x: 14.8, y: 0.3, width: 1, height: 1 / 3 }),
    );
  });

  it("compresses more than fifteen slabs into the same length", () => {
    const last = geometry.checkerRect({ kind: "off", side: "white" }, 15, 16);

    expect(roundRect(last).y).toBe(6.7);
  });

  it.each<[number, number]>([
    [-1, 3],
    [3, 3],
    [1.5, 3],
    [0, 0],
    [0, 2.5],
    [Number.NaN, 3],
  ])("rejects stack index %d in a stack of %d", (stackIndex, stackSize) => {
    expect(() => geometry.checkerRect(onPoint(1), stackIndex, stackSize)).toThrow(
      RangeError,
    );
  });
});

describe("BoardGeometry.layoutCheckers", () => {
  const opening = positionOf({ white: OPENING_COUNTS, black: OPENING_COUNTS });

  it("places all 30 checkers of the opening position", () => {
    expect(inDiameters(HOME_RIGHT).layoutCheckers(opening)).toHaveLength(30);
  });

  it.each<[Side, Side, number[]]>([
    ["white", "white", [6, 8, 13, 24]],
    ["white", "black", [19, 17, 12, 1]],
    ["black", "black", [6, 8, 13, 24]],
    ["black", "white", [19, 17, 12, 1]],
  ])(
    "with %s as the viewer, puts %s's opening checkers on the viewer's points %o",
    (viewer, side, points) => {
      const checkers = inDiameters({ viewer, homeSide: "right" }).layoutCheckers(
        opening,
      );
      const occupied = new Set(
        checkers
          .filter((checker) => checker.side === side)
          .map((checker) => (checker.place.kind === "point" ? checker.place.point : 0)),
      );

      expect(occupied).toEqual(new Set(points));
    },
  );

  it("lists white first, by pip number, each stack from its base", () => {
    const geometry = inDiameters(HOME_RIGHT);
    const [first, second] = geometry.layoutCheckers(opening);

    expect(first).toEqual({
      id: "white-6-0",
      side: "white",
      place: { kind: "point", point: 6 },
      stackIndex: 0,
      stackSize: 5,
      rect: geometry.checkerRect({ kind: "point", point: point(6) }, 0, 5),
    });
    expect(second?.stackIndex).toBe(1);
  });

  it("places bar and borne-off checkers in their side's halves", () => {
    const geometry = inDiameters(HOME_RIGHT);
    const checkers = geometry.layoutCheckers(
      positionOf({ white: { 25: 1, 0: 14 }, black: { 25: 2, 0: 13 } }),
    );

    for (const checker of checkers) {
      expect(isInside(checker.rect, geometry.placeRect(checker.place))).toBe(true);
    }
    expect(checkers.filter((checker) => checker.place.kind === "bar")).toHaveLength(3);
  });
});

describe("BoardGeometry.hitTest", () => {
  it.each([HOME_RIGHT, HOME_LEFT])(
    "finds every place from its center (%o)",
    (orientation) => {
      const geometry = BoardGeometry.forWidth(390, orientation);

      for (const place of BOARD_PLACES) {
        expect(geometry.hitTest(centerOf(geometry.placeRect(place)))).toEqual(place);
      }
    },
  );

  it.each<[string, number, number]>([
    ["the frame", 0.1, 0.1],
    ["the centre gap", 4.5, 6],
    ["the cube rail", 0.9, 6],
    ["the left of the board", -1, 5],
    ["the right of the board", 20, 5],
  ])("finds nothing over %s", (_area, x, y) => {
    expect(inDiameters(HOME_RIGHT).hitTest({ x, y })).toBeUndefined();
  });

  it("gives a shared vertical edge to the place on its right", () => {
    expect(inDiameters(HOME_RIGHT).hitTest({ x: 2.5, y: 3 })).toEqual({
      kind: "point",
      point: 14,
    });
    expect(inDiameters(HOME_LEFT).hitTest({ x: 13.7, y: 3 })).toEqual({
      kind: "point",
      point: 13,
    });
  });

  it("gives a shared horizontal edge to the place below it", () => {
    expect(inDiameters(HOME_RIGHT).hitTest({ x: 8.1, y: 6 })).toEqual({
      kind: "bar",
      side: "white",
    });
  });
});

describe("BoardGeometry dice and cube", () => {
  it.each<[Orientation, Side, number]>([
    [HOME_RIGHT, "white", 11.7],
    [HOME_RIGHT, "black", 4.5],
    [HOME_LEFT, "white", 4.5],
    [HOME_LEFT, "black", 11.7],
    [{ viewer: "black", homeSide: "right" }, "black", 11.7],
  ])(
    "with %o, centers %s's dice at x = %d on the middle line",
    (orientation, roller, x) => {
      expect(roundVec(inDiameters(orientation).diceAnchor(roller))).toEqual({
        x,
        y: 6,
      });
    },
  );

  it.each<[CubeOwner, number]>([
    ["center", 6],
    ["white", 11.1],
    ["black", 0.9],
  ])("puts a cube owned by %s on the rail at y = %d", (owner, y) => {
    expect(roundVec(inDiameters(HOME_RIGHT).cubeAnchor(owner))).toEqual({ x: 0.9, y });
  });

  it("puts the cube on the other side when the home side is mirrored", () => {
    expect(roundVec(inDiameters(HOME_LEFT).cubeAnchor("center"))).toEqual({
      x: 15.3,
      y: 6,
    });
  });

  it("puts a cube owned by the viewer at the bottom, whatever the viewer's colour", () => {
    expect(
      roundVec(inDiameters({ viewer: "black", homeSide: "right" }).cubeAnchor("black")),
    ).toEqual({ x: 0.9, y: 11.1 });
  });
});

describe("BoardGeometry orientation changes", () => {
  it("mirrors the home side into a new geometry and leaves the original alone", () => {
    const original = BoardGeometry.forWidth(390, HOME_RIGHT);

    const mirrored = original.mirrored();

    expect(mirrored).not.toBe(original);
    expect(mirrored.orientation).toEqual({ viewer: "white", homeSide: "left" });
    expect(mirrored.unit).toBe(original.unit);
    expect(original.orientation).toEqual(HOME_RIGHT);
  });

  it("moves the viewer's ace point to the other corner when mirrored", () => {
    expect(roundRect(inDiameters(HOME_RIGHT).mirrored().pointRect(point(1)))).toEqual({
      x: 1.5,
      y: 6.7,
      width: 1,
      height: 5,
    });
  });

  it("comes back to the original layout when mirrored twice", () => {
    const original = BoardGeometry.forWidth(390, HOME_LEFT);

    const twice = original.mirrored().mirrored();

    expect(twice.orientation).toEqual(original.orientation);
    expect(twice.pointRect(point(1))).toEqual(original.pointRect(point(1)));
  });

  it("swaps the orientation at the same size", () => {
    const original = BoardGeometry.forWidth(800, HOME_RIGHT);
    const turned: Orientation = { viewer: "black", homeSide: "left" };

    const changed = original.withOrientation(turned);

    expect(changed.orientation).toEqual(turned);
    expect(changed.width).toBe(original.width);
    expect(original.orientation).toEqual(HOME_RIGHT);
  });
});
