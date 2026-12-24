import { describe, expect, it } from "vitest";

import { describeValue } from "./describe-value";

describe("describeValue", () => {
  it.each([
    { kind: "undefined", value: undefined, expected: "nothing" },
    { kind: "null", value: null, expected: "null" },
    { kind: "an array", value: ["#112233"], expected: "an array" },
    { kind: "a string", value: "red", expected: '"red"' },
    { kind: "a number", value: 12.5, expected: "12.5" },
    { kind: "a boolean", value: true, expected: "true" },
    { kind: "a bigint", value: 10n, expected: "10" },
    { kind: "an object", value: { color: "red" }, expected: "a value of type object" },
    { kind: "a symbol", value: Symbol("x"), expected: "a value of type symbol" },
  ])("describes $kind as $expected", ({ value, expected }) => {
    expect(describeValue(value)).toBe(expected);
  });
});
