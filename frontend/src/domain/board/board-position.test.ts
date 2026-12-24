import { describe, expect, it } from "vitest";

import { checkerCounts, OPENING_COUNTS, positionOf } from "../../test/builders/board";
import {
  type BoardPositionInput,
  countCheckers,
  countPips,
  createBoardPosition,
  findPositionIssue,
  isPointNumber,
  POINT_NUMBERS,
  toOtherSidePoint,
  toPointNumber,
} from "./board-position";

describe("toPointNumber", () => {
  it.each([1, 13, 24])("brands %i as a point number", (value) => {
    expect(toPointNumber(value)).toBe(value);
  });

  it.each([0, 25, -3, 1.5, Number.NaN, Number.POSITIVE_INFINITY])(
    "throws a RangeError for %d",
    (value) => {
      expect(() => toPointNumber(value)).toThrow(RangeError);
    },
  );

  it("names the rejected value in the error", () => {
    expect(() => toPointNumber(25)).toThrow("25");
  });
});

describe("isPointNumber", () => {
  it.each([["1"], [null], [undefined], [{}]])("rejects the non-number %o", (value) => {
    expect(isPointNumber(value)).toBe(false);
  });
});

describe("toOtherSidePoint", () => {
  it.each([
    [1, 24],
    [6, 19],
    [13, 12],
    [24, 1],
  ])("numbers point %i as %i from the other side", (point, expected) => {
    expect(toOtherSidePoint(toPointNumber(point))).toBe(expected);
  });
});

describe("POINT_NUMBERS", () => {
  it("lists the points 1 to 24 in order", () => {
    expect(POINT_NUMBERS).toEqual(Array.from({ length: 24 }, (_, index) => index + 1));
  });

  it("cannot be changed", () => {
    expect(Object.isFrozen(POINT_NUMBERS)).toBe(true);
  });
});

describe("createBoardPosition", () => {
  const opening = checkerCounts(OPENING_COUNTS);

  it("keeps the counts of a valid position", () => {
    const position = createBoardPosition({ white: opening, black: opening });

    expect(position).toEqual({ white: opening, black: opening });
  });

  it("returns a frozen copy that later changes to the input cannot reach", () => {
    const white = checkerCounts(OPENING_COUNTS);

    const position = createBoardPosition({ white, black: opening });
    white[6] = 0;

    expect(Object.isFrozen(position)).toBe(true);
    expect(Object.isFrozen(position.white)).toBe(true);
    expect(Object.isFrozen(position.black)).toBe(true);
    expect(countCheckers(position, "white", 6)).toBe(5);
  });

  it("explains in the error which count is wrong", () => {
    const white = checkerCounts({ ...OPENING_COUNTS, 3: -1 });

    expect(() => createBoardPosition({ white, black: opening })).toThrow(
      new RangeError("white[3]: expected a non-negative integer, got -1"),
    );
  });
});

describe("findPositionIssue", () => {
  const opening = checkerCounts(OPENING_COUNTS);
  const withEntry = (index: number, value: unknown): unknown[] =>
    opening.map((count, pip) => (pip === index ? value : count));

  it("finds nothing wrong with a valid position", () => {
    expect(findPositionIssue({ white: opening, black: opening })).toBeUndefined();
  });

  it.each<[string, BoardPositionInput, string, string]>([
    [
      "too few counts",
      { white: opening.slice(1), black: opening },
      "white",
      "expected 26 checker counts (pip numbers 0 to 25), got 25",
    ],
    [
      "too many counts",
      { white: opening, black: [...opening, 0] },
      "black",
      "expected 26 checker counts (pip numbers 0 to 25), got 27",
    ],
    [
      "a negative count",
      { white: withEntry(3, -1), black: opening },
      "white[3]",
      "expected a non-negative integer, got -1",
    ],
    [
      "a fractional count",
      { white: opening, black: withEntry(10, 1.5) },
      "black[10]",
      "expected a non-negative integer, got 1.5",
    ],
    [
      "a count that is not a number",
      { white: withEntry(0, "2"), black: opening },
      "white[0]",
      'expected a non-negative integer, got "2"',
    ],
    [
      "an infinite count",
      { white: withEntry(7, Number.POSITIVE_INFINITY), black: opening },
      "white[7]",
      "expected a non-negative integer, got Infinity",
    ],
    [
      "a missing count",
      { white: withEntry(25, undefined), black: opening },
      "white[25]",
      "expected a non-negative integer, got nothing",
    ],
    [
      "both sides on one point",
      {
        white: checkerCounts({ 6: 1 }),
        black: checkerCounts({ 19: 1 }),
      },
      "white[6]",
      "white's point 6 is black's point 19, and both sides have checkers on it",
    ],
  ])("reports %s", (_case, input, path, message) => {
    expect(findPositionIssue(input)).toEqual({ path, message });
  });
});

describe("countCheckers", () => {
  const position = positionOf({ white: { ...OPENING_COUNTS, 25: 2 }, black: { 0: 4 } });

  it.each<[string, "white" | "black", number, number]>([
    ["a point", "white", 6, 5],
    ["an empty point", "white", 7, 0],
    ["the bar", "white", 25, 2],
    ["the borne-off checkers", "black", 0, 4],
  ])("counts the checkers on %s", (_place, side, pip, expected) => {
    expect(countCheckers(position, side, pip)).toBe(expected);
  });

  it.each([-1, 26, 1.5, Number.NaN])("throws a RangeError for pip number %d", (pip) => {
    expect(() => countCheckers(position, "white", pip)).toThrow(RangeError);
  });
});

describe("countPips", () => {
  it("counts 167 pips for each side in the opening position", () => {
    const opening = positionOf({ white: OPENING_COUNTS, black: OPENING_COUNTS });

    expect(countPips(opening, "white")).toBe(167);
    expect(countPips(opening, "black")).toBe(167);
  });

  it("counts a checker on the bar as 25 pips", () => {
    expect(countPips(positionOf({ white: { 25: 1 } }), "white")).toBe(25);
  });

  it("counts borne-off checkers as 0 pips", () => {
    expect(countPips(positionOf({ black: { 0: 15 } }), "black")).toBe(0);
  });

  it("adds pip number times count over every point", () => {
    const bearOff = positionOf({ white: { 0: 6, 1: 2, 2: 2, 3: 1, 4: 2, 5: 1, 6: 1 } });

    expect(countPips(bearOff, "white")).toBe(28);
  });

  it("counts only the requested side", () => {
    const position = positionOf({ white: { 24: 1 }, black: { 24: 1, 2: 1 } });

    expect(countPips(position, "white")).toBe(24);
    expect(countPips(position, "black")).toBe(26);
  });
});
