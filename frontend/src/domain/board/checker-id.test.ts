import { describe, expect, it } from "vitest";

import { OPENING_COUNTS, positionOf } from "../../test/builders/board";
import { BoardGeometry, type Orientation } from "./board-geometry";
import { checkerIdOf } from "./checker-id";
import type { Side } from "./side";

const HOME_RIGHT: Orientation = { viewer: "white", homeSide: "right" };
const ORIENTATIONS: readonly Orientation[] = [
  HOME_RIGHT,
  { viewer: "white", homeSide: "left" },
  { viewer: "black", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const WIDTHS_PX = [390, 1200];

function idsOf(geometry: BoardGeometry, ...args: Parameters<typeof positionOf>) {
  return geometry.layoutCheckers(positionOf(...args)).map((checker) => checker.id);
}

describe("checkerIdOf", () => {
  it.each<[string, Side, number, number]>([
    ["white-6-0", "white", 6, 0],
    ["black-25-2", "black", 25, 2],
    ["white-0-14", "white", 0, 14],
  ])("names %s after the side, the pip number and the rank", (id, side, pip, rank) => {
    expect(checkerIdOf(side, pip, rank)).toBe(id);
  });

  it.each<[number, number]>([
    [-1, 0],
    [26, 0],
    [2.5, 0],
    [Number.NaN, 0],
    [6, -1],
    [6, 1.5],
    [6, Number.POSITIVE_INFINITY],
  ])("rejects pip number %d with rank %d", (pip, rank) => {
    expect(() => checkerIdOf("white", pip, rank)).toThrow(
      new RangeError(
        `A checker id needs a pip number from 0 to 25 and a rank from 0 upwards, both whole numbers, got pip ${String(pip)} and rank ${String(rank)}.`,
      ),
    );
  });
});

describe("the ids of laid-out checkers", () => {
  const opening = { white: OPENING_COUNTS, black: OPENING_COUNTS };

  it("gives every checker its side, pip number and rank, from the stack's base", () => {
    const ids = idsOf(new BoardGeometry(1, HOME_RIGHT), opening);

    expect(ids.slice(0, 6)).toEqual([
      "white-6-0",
      "white-6-1",
      "white-6-2",
      "white-6-3",
      "white-6-4",
      "white-8-0",
    ]);
    expect(ids.at(-1)).toBe("black-24-1");
  });

  it("never gives two checkers of a position the same id", () => {
    const ids = idsOf(new BoardGeometry(1, HOME_RIGHT), {
      white: { 0: 3, 6: 7, 25: 2 },
      black: { 0: 15 },
    });

    expect(ids).toHaveLength(27);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it.each(
    ORIENTATIONS.flatMap((orientation) =>
      WIDTHS_PX.map(
        (width) => [orientation.viewer, orientation.homeSide, width] as const,
      ),
    ),
  )(
    "gives the same ids with %s at the bottom, home on the %s, %i px wide",
    (viewer, homeSide, width) => {
      const geometry = BoardGeometry.forWidth(width, { viewer, homeSide });

      expect(idsOf(geometry, opening)).toEqual(
        idsOf(new BoardGeometry(1, HOME_RIGHT), opening),
      );
    },
  );
});
