import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { replaceAt } from "../../test/json";
import {
  backgroundToCss,
  type BackgroundImageUrls,
  colorSchemeOf,
  toCssVariables,
} from "./theme-css";
import { parseTheme, type ThemeBackground, type ThemeV1 } from "./theme-schema";
import { COLOR_TOKENS } from "./theme-tokens";

const IMAGE_URLS: BackgroundImageUrls = {
  felt: "/textures/felt.svg",
  walnut: "/textures/walnut.svg",
};

function themeWith(path: readonly string[], value: unknown): ThemeV1 {
  const result = parseTheme(replaceAt(buildThemeInput(), path, value));
  if (!result.ok) {
    throw new Error(`Invalid test theme: ${JSON.stringify(result.issues)}`);
  }
  return result.theme;
}

function background(value: unknown): ThemeBackground {
  return themeWith(["background"], value).background;
}

describe("toCssVariables", () => {
  const theme = themeWith(["background"], { kind: "solid", color: "#d9d4c7" });
  const variables = toCssVariables(theme, IMAGE_URLS);

  it("sets one variable per colour token, valued with the token's colour", () => {
    for (const token of COLOR_TOKENS) {
      expect(variables[token.cssVariable]).toBe(token.read(theme));
    }
  });

  it("adds the page background and nothing else", () => {
    expect(variables["--theme-background"]).toBe("#d9d4c7");
    expect(Object.keys(variables)).toHaveLength(COLOR_TOKENS.length + 1);
  });

  it("returns a frozen record", () => {
    expect(Object.isFrozen(variables)).toBe(true);
  });
});

describe("backgroundToCss", () => {
  it.each([
    ["a solid colour", { kind: "solid", color: "#123456" }, "#123456"],
    [
      "a gradient",
      { kind: "gradient", angle: 135, stops: ["#aaaaaa", "#bbbbbb", "#cccccc"] },
      "linear-gradient(135deg, #aaaaaa, #bbbbbb, #cccccc)",
    ],
    [
      "dots",
      { kind: "pattern", pattern: "dots", color: "#eeeeee", ink: "#cccccc", size: 16 },
      "radial-gradient(circle, #cccccc 2px, transparent 3px) 0 0 / 16px 16px, #eeeeee",
    ],
    [
      "the smallest dots",
      { kind: "pattern", pattern: "dots", color: "#eeeeee", ink: "#cccccc", size: 4 },
      "radial-gradient(circle, #cccccc 0.5px, transparent 1.5px) 0 0 / 4px 4px, #eeeeee",
    ],
    [
      "a grid",
      { kind: "pattern", pattern: "grid", color: "#eeeeee", ink: "#cccccc", size: 24 },
      "linear-gradient(#cccccc 1px, transparent 1px) 0 0 / 24px 24px, " +
        "linear-gradient(90deg, #cccccc 1px, transparent 1px) 0 0 / 24px 24px, #eeeeee",
    ],
    [
      "stripes",
      {
        kind: "pattern",
        pattern: "stripes",
        color: "#eeeeee",
        ink: "#cccccc",
        size: 16,
      },
      "repeating-linear-gradient(45deg, #cccccc 0 4px, transparent 4px 16px), #eeeeee",
    ],
    [
      "the felt texture",
      { kind: "image", image: "felt", color: "#1f4d33" },
      'url("/textures/felt.svg"), #1f4d33',
    ],
    [
      "the walnut texture",
      { kind: "image", image: "walnut", color: "#5a3a22" },
      'url("/textures/walnut.svg"), #5a3a22',
    ],
  ])("draws %s", (_kind, value, expected) => {
    expect(backgroundToCss(background(value), IMAGE_URLS)).toBe(expected);
  });

  it("keeps quotes, backslashes and line breaks of an image URL inside url()", () => {
    const urls: BackgroundImageUrls = { felt: 'a"b\\c\nd', walnut: "" };

    expect(
      backgroundToCss(
        background({ kind: "image", image: "felt", color: "#000000" }),
        urls,
      ),
    ).toBe('url("a\\"b\\\\c\\a d"), #000000');
  });
});

describe("colorSchemeOf", () => {
  it.each([
    ["#ffffff", "light"],
    ["#161b2e", "dark"],
    ["#000000", "dark"],
    // Black and white text contrast equally on a luminance of about 0.179.
    ["#767676", "light"],
    ["#757575", "dark"],
  ])("calls a %s surface %s", (surface, scheme) => {
    expect(colorSchemeOf(themeWith(["ui", "surface"], surface))).toBe(scheme);
  });
});
