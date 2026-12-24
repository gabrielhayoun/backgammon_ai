import { describe, expect, it } from "vitest";

import { describeValue } from "./describe-value";

describe("describeValue", () => {
  it.each<[unknown, string]>([
    [undefined, "nothing"],
    [null, "null"],
    [[1, 2], "an array"],
    ["2", '"2"'],
    [-1, "-1"],
    [Number.NaN, "NaN"],
    [true, "true"],
    [10n, "10"],
    [{ a: 1 }, "a value of type object"],
    [() => 0, "a value of type function"],
  ])("describes %o as %s", (value, expected) => {
    expect(describeValue(value)).toBe(expected);
  });
});
