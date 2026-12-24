import { describe, expect, it } from "vitest";

import { isSide, SIDES } from "./side";

describe("SIDES", () => {
  it("lists white first, then black", () => {
    expect(SIDES).toEqual(["white", "black"]);
  });

  it("cannot be changed", () => {
    expect(Object.isFrozen(SIDES)).toBe(true);
  });
});

describe("isSide", () => {
  it.each(["white", "black"])("accepts %s", (value) => {
    expect(isSide(value)).toBe(true);
  });

  it.each([["White"], ["red"], [""], [0], [null], [undefined], [{}]])(
    "rejects %o",
    (value) => {
      expect(isSide(value)).toBe(false);
    },
  );
});
