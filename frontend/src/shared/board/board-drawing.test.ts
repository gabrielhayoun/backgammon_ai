import { describe, expect, it } from "vitest";

import {
  BoardGeometry,
  type BoardPlace,
  centerOf,
  type DieValue,
  toCubeValue,
  toPointNumber,
} from "../../domain/board";
import { positionOf } from "../../test/builders/board";
import { roundRect, roundVec } from "../../test/geometry";
import {
  cubeFaceText,
  cubeFontSize,
  cubeRect,
  diceBounds,
  diceRects,
  diePipOffsets,
  DRAWING,
  insetRect,
  percentBox,
  slabRect,
  stackCapacity,
  stackCounts,
  trayCompartment,
} from "./board-drawing";

const UNIT_PX = 20;
const HOME_RIGHT = { viewer: "white", homeSide: "right" } as const;

describe("DRAWING", () => {
  it("keeps every part inside its slot of one checker diameter", () => {
    expect(DRAWING.checkerRadius + DRAWING.checkerRim / 2).toBeLessThan(0.5);
    expect(DRAWING.dieSize).toBeLessThan(1.4);
    expect(DRAWING.cubeSize).toBeLessThan(1.2);
  });

  it("cannot be changed", () => {
    expect(Object.isFrozen(DRAWING)).toBe(true);
  });
});

describe("diceRects", () => {
  it("puts two dice side by side, centred on the anchor", () => {
    const [first, second] = diceRects({ x: 11.7, y: 6 }, 1);

    expect(roundRect(first)).toEqual({ x: 10.7, y: 5.55, width: 0.9, height: 0.9 });
    expect(roundRect(second)).toEqual({ x: 11.8, y: 5.55, width: 0.9, height: 0.9 });
  });

  it("scales with the unit", () => {
    const [first] = diceRects({ x: 0, y: 0 }, UNIT_PX);

    expect(roundRect(first)).toEqual({ x: -20, y: -9, width: 18, height: 18 });
  });
});

describe("diceBounds", () => {
  it("covers both dice", () => {
    expect(roundRect(diceBounds({ x: 11.7, y: 6 }, 1))).toEqual({
      x: 10.7,
      y: 5.55,
      width: 2,
      height: 0.9,
    });
  });
});

describe("diePipOffsets", () => {
  it.each<[DieValue, readonly (readonly [number, number])[]]>([
    [1, [[0, 0]]],
    [
      2,
      [
        [1, -1],
        [-1, 1],
      ],
    ],
    [
      3,
      [
        [1, -1],
        [0, 0],
        [-1, 1],
      ],
    ],
    [
      4,
      [
        [-1, -1],
        [1, -1],
        [-1, 1],
        [1, 1],
      ],
    ],
    [
      5,
      [
        [-1, -1],
        [1, -1],
        [0, 0],
        [-1, 1],
        [1, 1],
      ],
    ],
    [
      6,
      [
        [-1, -1],
        [-1, 0],
        [-1, 1],
        [1, -1],
        [1, 0],
        [1, 1],
      ],
    ],
  ])("lays out the %i pips of a face", (value, offsets) => {
    expect(diePipOffsets(value).map(({ x, y }) => [x, y])).toEqual(offsets);
  });
});

describe("cubeRect", () => {
  it("centres a square on the anchor", () => {
    expect(roundRect(cubeRect({ x: 0.9, y: 6 }, 1))).toEqual({
      x: 0.45,
      y: 5.55,
      width: 0.9,
      height: 0.9,
    });
  });
});

describe("cubeFaceText", () => {
  it.each<[number, string]>([
    [1, "64"],
    [2, "2"],
    [64, "64"],
    [128, "128"],
    [4096, "4096"],
  ])("shows %i as %s", (value, text) => {
    expect(cubeFaceText(toCubeValue(value))).toBe(text);
  });
});

describe("cubeFontSize", () => {
  it.each<[string, number]>([
    ["2", 0.5],
    ["64", 0.5],
    ["128", 0.38],
    ["4096", 0.3],
  ])("sizes %s at %d D", (text, size) => {
    expect(cubeFontSize(text, UNIT_PX)).toBeCloseTo(size * UNIT_PX, 9);
  });
});

describe("stackCapacity", () => {
  it.each<[BoardPlace, number]>([
    [{ kind: "point", point: toPointNumber(6) }, 5],
    [{ kind: "bar", side: "white" }, 5],
    [{ kind: "off", side: "black" }, 15],
  ])("lets %o hold %i checkers before counting them", (place, capacity) => {
    expect(stackCapacity(place)).toBe(capacity);
  });
});

describe("stackCounts", () => {
  const geometry = new BoardGeometry(1, HOME_RIGHT);

  it("counts no stack of the opening position", () => {
    const opening = positionOf({
      white: { 6: 5, 8: 3, 13: 5, 24: 2 },
      black: { 6: 5, 8: 3, 13: 5, 24: 2 },
    });

    expect(stackCounts(geometry.layoutCheckers(opening))).toEqual([]);
  });

  it("counts each stack taller than its place holds, on its top checker", () => {
    const checkers = geometry.layoutCheckers(
      positionOf({ white: { 6: 11, 25: 6, 0: 15 }, black: { 13: 7, 0: 16 } }),
    );
    const centerOfChecker = (id: string) => {
      const checker = checkers.find((candidate) => candidate.id === id);
      if (checker === undefined) {
        throw new Error(`No checker has the id ${id}.`);
      }
      return roundVec(centerOf(checker.rect));
    };

    expect(
      stackCounts(checkers).map(({ id, count, center }) => [
        id,
        count,
        roundVec(center),
      ]),
    ).toEqual([
      ["white-6-10", 11, centerOfChecker("white-6-10")],
      ["white-25-5", 6, centerOfChecker("white-25-5")],
      ["black-0-15", 16, centerOfChecker("black-0-15")],
      ["black-13-6", 7, centerOfChecker("black-13-6")],
    ]);
  });
});

describe("trayCompartment", () => {
  const geometry = new BoardGeometry(1, HOME_RIGHT);

  it("shortens the viewer's half of the tray at the middle", () => {
    expect(roundRect(trayCompartment(geometry, "white"))).toEqual({
      x: 14.7,
      y: 6.05,
      width: 1.2,
      height: 5.65,
    });
  });

  it("shortens the opponent's half of the tray at the middle", () => {
    expect(roundRect(trayCompartment(geometry, "black"))).toEqual({
      x: 14.7,
      y: 0.3,
      width: 1.2,
      height: 5.65,
    });
  });
});

describe("insetRect and slabRect", () => {
  it("moves every edge inwards", () => {
    expect(insetRect({ x: 1, y: 2, width: 3, height: 4 }, 0.5)).toEqual({
      x: 1.5,
      y: 2.5,
      width: 2,
      height: 3,
    });
  });

  it("insets a tray slab so neighbouring slabs do not touch", () => {
    expect(
      roundRect(slabRect({ x: 14.8, y: 11.4, width: 1, height: 1 / 3 }, 1)),
    ).toEqual(roundRect({ x: 14.86, y: 11.43, width: 0.88, height: 1 / 3 - 0.06 }));
  });
});

describe("percentBox", () => {
  it("places a rectangle in percentages of the board", () => {
    const geometry = new BoardGeometry(1, HOME_RIGHT);
    const box = percentBox(geometry, {
      x: geometry.width / 2,
      y: geometry.height / 4,
      width: geometry.width / 8,
      height: geometry.height / 2,
    });

    expect(
      [box.left, box.top, box.width, box.height].map((value) =>
        value.endsWith("%") ? Number.parseFloat(value) : Number.NaN,
      ),
    ).toEqual([50, 25, 12.5, 50]);
  });
});
