import { describe, expect, it } from "vitest";

import {
  CENTERED_CUBE,
  isCubeOwner,
  isCubeValue,
  isDieValue,
  NO_DICE,
  toCubeValue,
} from "./dice-and-cube";

describe("isDieValue", () => {
  it.each([1, 2, 3, 4, 5, 6])("accepts %i", (value) => {
    expect(isDieValue(value)).toBe(true);
  });

  it.each([[0], [7], [2.5], ["3"], [null]])("rejects %o", (value) => {
    expect(isDieValue(value)).toBe(false);
  });
});

describe("isCubeValue", () => {
  it.each([1, 2, 4, 8, 64, 4096])("accepts the power of two %i", (value) => {
    expect(isCubeValue(value)).toBe(true);
  });

  it.each([[0], [-2], [3], [6], [0.5], [Number.POSITIVE_INFINITY], ["2"]])(
    "rejects %o",
    (value) => {
      expect(isCubeValue(value)).toBe(false);
    },
  );
});

describe("toCubeValue", () => {
  it("brands a power of two as a cube value", () => {
    expect(toCubeValue(16)).toBe(16);
  });

  it("throws a RangeError naming a value that is not a power of two", () => {
    expect(() => toCubeValue(3)).toThrow(
      new RangeError("A cube value is a power of two from 1 upwards, got 3."),
    );
  });
});

describe("isCubeOwner", () => {
  it.each(["center", "white", "black"])("accepts %s", (value) => {
    expect(isCubeOwner(value)).toBe(true);
  });

  it.each([["centre"], ["middle"], [null]])("rejects %o", (value) => {
    expect(isCubeOwner(value)).toBe(false);
  });
});

describe("defaults", () => {
  it("shows no dice by default", () => {
    expect(NO_DICE).toEqual({ kind: "none" });
    expect(Object.isFrozen(NO_DICE)).toBe(true);
  });

  it("starts the cube in the center at 1", () => {
    expect(CENTERED_CUBE).toEqual({ value: 1, owner: "center" });
    expect(Object.isFrozen(CENTERED_CUBE)).toBe(true);
  });
});
