import { describe, expect, it } from "vitest";

import {
  BoardGeometry,
  centerOf,
  targetRect,
  toPointNumber,
  type BoardTarget,
} from "../../domain/board";
import { positionOf } from "../../test/builders/board";
import { boardPointOf, isDragDistance, liftedChecker, targetAt } from "./board-pointer";

const GEOMETRY = new BoardGeometry(1, { viewer: "white", homeSide: "right" });
const SCALE = 40;
const RECT = {
  left: 100,
  top: 50,
  width: GEOMETRY.width * SCALE,
  height: GEOMETRY.height * SCALE,
};

describe("boardPointOf", () => {
  it("turns a pointer's page position into the board's units", () => {
    const point = boardPointOf(100 + 2 * SCALE, 50 + 3 * SCALE, RECT, GEOMETRY);

    expect(point?.x).toBeCloseTo(2);
    expect(point?.y).toBeCloseTo(3);
  });

  it("finds no point on a board that has no size yet", () => {
    expect(
      boardPointOf(10, 10, { left: 0, top: 0, width: 0, height: 0 }, GEOMETRY),
    ).toBeNull();
  });
});

describe("targetAt", () => {
  it.each<BoardTarget>([
    { kind: "point", point: toPointNumber(13) },
    { kind: "bar" },
    { kind: "off", side: "black" },
  ])("finds the target under a point: %o", (target) => {
    expect(targetAt(GEOMETRY, centerOf(targetRect(GEOMETRY, target)))).toEqual(target);
  });

  it("finds nothing over the frame or without a point", () => {
    expect(targetAt(GEOMETRY, { x: -1, y: -1 })).toBeNull();
    expect(targetAt(GEOMETRY, null)).toBeNull();
  });
});

describe("isDragDistance", () => {
  it("starts a drag from 5 pixels in any direction", () => {
    expect(isDragDistance({ x: 0, y: 0 }, { x: 3, y: 3 })).toBe(false);
    expect(isDragDistance({ x: 0, y: 0 }, { x: 3, y: 4 })).toBe(true);
    expect(isDragDistance({ x: 10, y: 10 }, { x: 10, y: 4 })).toBe(true);
  });
});

describe("liftedChecker", () => {
  const checkers = GEOMETRY.layoutCheckers(
    positionOf({ white: { 13: 3, 25: 1 }, black: { 25: 2 } }),
  );

  it("finds the top checker of a side's stack on a target", () => {
    expect(
      liftedChecker(checkers, "white", { kind: "point", point: toPointNumber(13) })?.id,
    ).toBe("white-13-2");
    expect(liftedChecker(checkers, "black", { kind: "bar" })?.id).toBe("black-25-1");
  });

  it("finds none where the side has no checker", () => {
    expect(
      liftedChecker(checkers, "black", { kind: "point", point: toPointNumber(13) }),
    ).toBeUndefined();
  });
});
