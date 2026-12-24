import { describe, expect, it } from "vitest";

import {
  type BoardTarget,
  type CubeState,
  type TargetCounts,
  toCubeValue,
  toPointNumber,
} from "../../domain/board";
import {
  describeCube,
  describeDice,
  describeTarget,
  markHighlighted,
  type RolledDice,
  sideName,
} from "./board-labels";

function pointTarget(value: number): BoardTarget {
  return { kind: "point", point: toPointNumber(value) };
}

function counts(white: number, black: number): TargetCounts {
  return { white, black };
}

describe("sideName", () => {
  it("names the sides White and Black", () => {
    expect([sideName("white"), sideName("black")]).toEqual(["White", "Black"]);
  });
});

describe("describeTarget", () => {
  it.each<[BoardTarget, TargetCounts, string]>([
    [pointTarget(13), counts(5, 0), "Point 13: 5 White checkers"],
    [pointTarget(6), counts(0, 1), "Point 6: 1 Black checker"],
    [pointTarget(7), counts(0, 0), "Point 7: empty"],
    [{ kind: "bar" }, counts(2, 1), "Bar: 2 White checkers and 1 Black checker"],
    [{ kind: "bar" }, counts(0, 1), "Bar: 1 Black checker"],
    [{ kind: "bar" }, counts(1, 0), "Bar: 1 White checker"],
    [{ kind: "bar" }, counts(0, 0), "Bar: empty"],
    [
      { kind: "off", side: "white" },
      counts(6, 0),
      "White's tray: 6 checkers borne off",
    ],
    [{ kind: "off", side: "black" }, counts(0, 1), "Black's tray: 1 checker borne off"],
    [{ kind: "off", side: "white" }, counts(0, 0), "White's tray: empty"],
  ])("names %o holding %o %s", (target, held, name) => {
    expect(describeTarget(target, held)).toBe(name);
  });
});

describe("markHighlighted", () => {
  it("adds the highlight to the end of a name", () => {
    expect(markHighlighted("Point 7: empty")).toBe("Point 7: empty, highlighted");
  });
});

describe("describeDice", () => {
  it.each<[RolledDice, string]>([
    [{ kind: "rolled", roller: "white", values: [6, 4] }, "White's dice: 6 and 4"],
    [{ kind: "rolled", roller: "black", values: [3, 3] }, "Black's dice: 3 and 3"],
  ])("names %o %s", (dice, name) => {
    expect(describeDice(dice)).toBe(name);
  });
});

describe("describeCube", () => {
  it.each<[CubeState, string]>([
    [{ value: toCubeValue(1), owner: "center" }, "Doubling cube: 1, in the middle"],
    [{ value: toCubeValue(2), owner: "black" }, "Doubling cube: 2, owned by Black"],
    [{ value: toCubeValue(128), owner: "white" }, "Doubling cube: 128, owned by White"],
  ])("names %o %s, with its true value", (cube, name) => {
    expect(describeCube(cube)).toBe(name);
  });
});
