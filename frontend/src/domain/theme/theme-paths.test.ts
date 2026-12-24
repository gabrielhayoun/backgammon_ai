import { describe, expect, it } from "vitest";

import { buildThemeInput } from "../../test/builders/theme";
import { formatThemePath, setThemeField, themeToJson } from "./theme-paths";
import { parseTheme, parseThemeOrThrow } from "./theme-schema";

const THEME = parseThemeOrThrow(buildThemeInput(), "the test theme");

describe("formatThemePath", () => {
  it.each([
    [[], "theme"],
    [["name"], "name"],
    [["ui", "text"], "ui.text"],
    [["checkers", "white", "marker", "color"], "checkers.white.marker.color"],
    [["background", "stops", 1], "background.stops[1]"],
  ] as const)("writes %j as %s", (path, text) => {
    expect(formatThemePath(path)).toBe(text);
  });

  it("writes the same path as the issues of parseTheme", () => {
    const result = parseTheme(
      setThemeField(THEME, ["checkers", "white", "fill"], "red"),
    );

    expect(!result.ok && result.issues.map((issue) => issue.path)).toEqual([
      formatThemePath(["checkers", "white", "fill"]),
    ]);
  });
});

describe("themeToJson", () => {
  it("copies the theme as plain data, which can be edited", () => {
    const json = themeToJson(THEME);

    expect(json).toEqual(buildThemeInput());
    expect(Object.isFrozen(json)).toBe(false);
  });
});

describe("setThemeField", () => {
  it("replaces one field and leaves the rest", () => {
    const edited = setThemeField(THEME, ["ui", "text"], "#abcdef");

    expect(edited).toEqual({
      ...buildThemeInput(),
      ui: { ...buildThemeInput().ui, text: "#abcdef" },
    });
  });

  it("does not touch the theme it started from", () => {
    setThemeField(THEME, ["points", "odd"], "#000000");

    expect(THEME.points.odd).toBe("#7a1f1f");
  });

  it("replaces a nested field of a side", () => {
    const edited = setThemeField(
      THEME,
      ["checkers", "black", "marker", "shape"],
      "cross",
    );

    expect(parseTheme(edited)).toMatchObject({
      ok: true,
      theme: { checkers: { black: { marker: { shape: "cross" } } } },
    });
  });

  it("replaces one entry of a list", () => {
    const gradient = parseThemeOrThrow(
      {
        ...buildThemeInput(),
        background: { kind: "gradient", angle: 0, stops: ["#111111", "#222222"] },
      },
      "a gradient theme",
    );

    const edited = setThemeField(gradient, ["background", "stops", 1], "#333333");

    expect(parseTheme(edited)).toMatchObject({
      ok: true,
      theme: { background: { stops: ["#111111", "#333333"] } },
    });
  });

  it("leaves the theme as it is when the path leads nowhere", () => {
    expect(setThemeField(THEME, ["ui", "text", "deeper"], "x")).toEqual(
      buildThemeInput(),
    );
    expect(setThemeField(THEME, ["nowhere", "text"], "x")).toEqual(buildThemeInput());
    expect(setThemeField(THEME, ["ui", 0], "x")).toEqual(buildThemeInput());
  });
});
