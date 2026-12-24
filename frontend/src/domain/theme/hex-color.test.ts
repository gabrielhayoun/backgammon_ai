import { describe, expect, it } from "vitest";

import { HEX_COLOR_SCHEMA, isHexColor, toHexColor } from "./hex-color";

const NOT_HEX_COLOURS: readonly unknown[] = [
  "red",
  "#fff",
  "#ffff",
  "#11223344",
  "#12345g",
  "112233",
  " #112233",
  "#112233 ",
  "rgb(0 0 0)",
  "hsl(0 0% 0%)",
  "var(--theme-ui-text)",
  'url("x.png")',
  "",
  0x112233,
  null,
  undefined,
  ["#112233"],
];

describe("isHexColor", () => {
  it.each(["#000000", "#ffffff", "#1a2b3c"])("accepts %s", (value) => {
    expect(isHexColor(value)).toBe(true);
  });

  it("rejects upper-case digits, which only toHexColor normalises", () => {
    expect(isHexColor("#1A2B3C")).toBe(false);
  });

  it.each(NOT_HEX_COLOURS)("rejects %j", (value) => {
    expect(isHexColor(value)).toBe(false);
  });
});

describe("toHexColor", () => {
  it.each([
    ["#1a2b3c", "#1a2b3c"],
    ["#1A2B3C", "#1a2b3c"],
    ["#FfFfFf", "#ffffff"],
  ])("turns %s into %s", (input, expected) => {
    expect(toHexColor(input)).toBe(expected);
  });

  it("throws a RangeError that quotes the value", () => {
    expect(() => toHexColor("teal")).toThrow(
      new RangeError('A hex colour looks like #1a2b3c, got "teal".'),
    );
  });
});

describe("HEX_COLOR_SCHEMA", () => {
  it("accepts six hex digits in any case and stores them in lower case", () => {
    expect(HEX_COLOR_SCHEMA.parse("#ABCDEF")).toBe("#abcdef");
  });

  it.each(["red", "#fff", "#11223344", " #112233"])(
    "rejects the string %j and quotes it",
    (value) => {
      const result = HEX_COLOR_SCHEMA.safeParse(value);

      expect(result.success).toBe(false);
      expect(result.error?.issues[0]?.message).toBe(
        `expected a hex colour such as #1a2b3c, got ${JSON.stringify(value)}`,
      );
    },
  );

  it.each([
    [12, "12"],
    [null, "null"],
    [["#112233"], "an array"],
  ])("rejects %j, which is not a string, and describes it as %s", (value, found) => {
    const result = HEX_COLOR_SCHEMA.safeParse(value);

    expect(result.error?.issues[0]?.message).toBe(
      `expected a hex colour such as #1a2b3c, got ${found}`,
    );
  });

  it("reports a missing colour as missing", () => {
    const result = HEX_COLOR_SCHEMA.safeParse(undefined);

    expect(result.error?.issues[0]?.message).toBe("is missing");
  });
});
