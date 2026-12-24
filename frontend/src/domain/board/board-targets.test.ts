import { describe, expect, it } from "vitest";

import { OPENING_COUNTS, positionOf } from "../../test/builders/board";
import { roundRect } from "../../test/geometry";
import { BOARD_PLACES, BoardGeometry, type Orientation } from "./board-geometry";
import { POINT_NUMBERS, toPointNumber } from "./board-position";
import {
  BOARD_TARGETS,
  type BoardTarget,
  targetCounts,
  targetKey,
  targetOfPlace,
  targetRect,
} from "./board-targets";
import type { Side } from "./side";

const HOME_RIGHT: Orientation = { viewer: "white", homeSide: "right" };
const HOME_LEFT: Orientation = { viewer: "white", homeSide: "left" };
const ORIENTATIONS: readonly Orientation[] = [
  HOME_RIGHT,
  HOME_LEFT,
  { viewer: "black", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const point = toPointNumber;
const PHONE_WIDTH_PX = 390;
const MIN_POINT_WIDTH_PX = 24;

function pointTarget(value: number): BoardTarget {
  return { kind: "point", point: point(value) };
}

describe("BOARD_TARGETS", () => {
  it("lists 27 targets: the points from 1 to 24, the bar, then each side's tray", () => {
    expect(BOARD_TARGETS.map(targetKey)).toEqual([
      ...POINT_NUMBERS.map((value) => `point-${String(value)}`),
      "bar",
      "off-white",
      "off-black",
    ]);
  });

  it("gives every target its own key", () => {
    const keys = BOARD_TARGETS.map(targetKey);

    expect(new Set(keys).size).toBe(27);
  });

  it("cannot be changed", () => {
    expect(Object.isFrozen(BOARD_TARGETS)).toBe(true);
    expect(BOARD_TARGETS.every((target) => Object.isFrozen(target))).toBe(true);
  });
});

describe("targetKey", () => {
  it.each<[BoardTarget, string]>([
    [pointTarget(1), "point-1"],
    [pointTarget(24), "point-24"],
    [{ kind: "bar" }, "bar"],
    [{ kind: "off", side: "white" }, "off-white"],
    [{ kind: "off", side: "black" }, "off-black"],
  ])("names %o %s", (target, key) => {
    expect(targetKey(target)).toBe(key);
  });
});

describe("targetOfPlace", () => {
  it("keeps points as they are", () => {
    expect(targetOfPlace({ kind: "point", point: point(13) })).toEqual(pointTarget(13));
  });

  it.each<Side>(["white", "black"])("maps %s's half of the bar to the bar", (side) => {
    expect(targetOfPlace({ kind: "bar", side })).toEqual({ kind: "bar" });
  });

  it.each<Side>(["white", "black"])(
    "maps %s's half of the tray to its tray",
    (side) => {
      expect(targetOfPlace({ kind: "off", side })).toEqual({ kind: "off", side });
    },
  );

  it("covers every target from the 28 places", () => {
    const keys = new Set(BOARD_PLACES.map((place) => targetKey(targetOfPlace(place))));

    expect(keys).toEqual(new Set(BOARD_TARGETS.map(targetKey)));
  });
});

describe("targetRect", () => {
  const geometry = new BoardGeometry(1, HOME_RIGHT);

  it("covers a point's column, from the frame to its tip", () => {
    expect(targetRect(geometry, pointTarget(13))).toEqual(
      geometry.pointRect(point(13)),
    );
    expect(targetRect(geometry, pointTarget(1))).toEqual(geometry.pointRect(point(1)));
  });

  it("covers the whole bar, both halves, from frame to frame", () => {
    expect(roundRect(targetRect(geometry, { kind: "bar" }))).toEqual({
      x: 7.5,
      y: 0.3,
      width: 1.2,
      height: 11.4,
    });
  });

  it("mirrors the bar with the home side", () => {
    const mirrored = new BoardGeometry(1, HOME_LEFT);

    expect(roundRect(targetRect(mirrored, { kind: "bar" }))).toEqual({
      x: 7.5,
      y: 0.3,
      width: 1.2,
      height: 11.4,
    });
  });

  it.each<Side>(["white", "black"])("covers %s's half of the tray", (side) => {
    expect(targetRect(geometry, { kind: "off", side })).toEqual(
      geometry.trayRect(side),
    );
  });

  it.each(
    ORIENTATIONS.map(
      (orientation) => [orientation.viewer, orientation.homeSide, orientation] as const,
    ),
  )(
    "keeps every target at least 24 px wide at 390 px, %s at the bottom, home %s",
    (_viewer, _homeSide, orientation) => {
      const phone = BoardGeometry.forWidth(PHONE_WIDTH_PX, orientation);

      for (const target of BOARD_TARGETS) {
        const rect = targetRect(phone, target);
        expect(rect.width).toBeGreaterThanOrEqual(MIN_POINT_WIDTH_PX);
        expect(rect.height).toBeGreaterThanOrEqual(MIN_POINT_WIDTH_PX);
      }
    },
  );
});

describe("targetCounts", () => {
  const opening = positionOf({ white: OPENING_COUNTS, black: OPENING_COUNTS });

  it.each<[Side, number, Readonly<Record<Side, number>>]>([
    ["white", 6, { white: 5, black: 0 }],
    ["white", 19, { white: 0, black: 5 }],
    ["white", 7, { white: 0, black: 0 }],
    ["white", 24, { white: 2, black: 0 }],
    ["black", 6, { white: 0, black: 5 }],
    ["black", 19, { white: 5, black: 0 }],
    ["black", 1, { white: 2, black: 0 }],
  ])(
    "counts, with %s at the bottom, the checkers on point %i of the opening",
    (viewer, value, counts) => {
      expect(targetCounts(opening, viewer, pointTarget(value))).toEqual(counts);
    },
  );

  const scattered = positionOf({
    white: { 0: 6, 25: 2, 6: 7 },
    black: { 0: 1, 25: 1, 20: 13 },
  });

  it.each<Side>(["white", "black"])(
    "counts both sides on the bar, whoever is at the bottom (%s)",
    (viewer) => {
      expect(targetCounts(scattered, viewer, { kind: "bar" })).toEqual({
        white: 2,
        black: 1,
      });
    },
  );

  it.each<[Side, Readonly<Record<Side, number>>]>([
    ["white", { white: 6, black: 0 }],
    ["black", { white: 0, black: 1 }],
  ])("counts only %s's borne-off checkers in its tray", (side, counts) => {
    expect(targetCounts(scattered, "white", { kind: "off", side })).toEqual(counts);
  });
});
